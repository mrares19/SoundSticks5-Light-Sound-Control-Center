#!/usr/bin/env python3
"""壁纸自适应灯光后台同步服务 (Wallpaper Ambient Sync Service)

支持：
- 周期性采样壁纸色彩 (默认 2.5 秒)
- 多采样区域调度 (四周边缘、中心、全屏、顶部、底部、自定义框选)
- 防抖与死区过滤 (Deadzone Filter)：壁纸微小色差不重复触发蓝牙写入
- 异步非阻塞任务调度与事件广播 (供 UI 与系统托盘更新状态)

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import asyncio
from typing import Callable, Optional, Tuple, List

from app.core.ble_manager import BleManager
from app.core.color_mapper import MappingResult, map_color_to_theme
from app.core.wallpaper_engine import WallpaperColorEngine, SamplingZone


class WallpaperSyncService:
    """壁纸自适应后台同步服务"""

    def __init__(
        self,
        ble_manager: BleManager,
        color_engine: Optional[WallpaperColorEngine] = None,
        interval_seconds: float = 2.5,
        interval: Optional[float] = None,
        zone: SamplingZone = SamplingZone.PERIMETER,
        margin_pct: float = 0.25,
        custom_box: Optional[Tuple[float, float, float, float]] = None,
        deadzone_delta: int = 3,
    ):
        self.ble_manager = ble_manager
        self.color_engine = color_engine or WallpaperColorEngine()
        self.interval_seconds = interval if interval is not None else interval_seconds
        self.zone = zone
        self.margin_pct = margin_pct
        self.custom_box = custom_box
        self.deadzone_delta = deadzone_delta

        self.is_enabled = False
        self.is_running = False
        self._task: Optional[asyncio.Task] = None

        self._last_theme_id: Optional[int] = None
        self._last_color_val: Optional[int] = None
        self._last_result: Optional[MappingResult] = None

        # 变动监听器
        self._sync_listeners: List[Callable[[MappingResult], None]] = []
        self._status_listeners: List[Callable[[bool], None]] = []

    def add_sync_listener(self, callback: Callable[[MappingResult], None]):
        """注册壁纸同步变动监听器 (供 UI 刷新色卡显示)"""
        if callback not in self._sync_listeners:
            self._sync_listeners.append(callback)

    def remove_sync_listener(self, callback: Callable[[MappingResult], None]):
        if callback in self._sync_listeners:
            self._sync_listeners.remove(callback)

    def add_status_listener(self, callback: Callable[[bool], None]):
        """注册壁纸同步开关变动监听器 (供 UI 与托盘菜单双向同步状态)"""
        if callback not in self._status_listeners:
            self._status_listeners.append(callback)

    def remove_status_listener(self, callback: Callable[[bool], None]):
        if callback in self._status_listeners:
            self._status_listeners.remove(callback)

    def _notify_sync(self, result: MappingResult):
        for cb in self._sync_listeners:
            try:
                cb(result)
            except Exception:
                pass

    def _notify_status(self, is_enabled: bool):
        for cb in self._status_listeners:
            try:
                cb(is_enabled)
            except Exception:
                pass

    def set_enabled(self, enabled: bool):
        """开启或关闭壁纸自适应跟随"""
        if enabled:
            self.start()
            # 开启自适应跟随时，立即刷新灯效跟随当前壁纸
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self.trigger_once(force=True))
            except RuntimeError:
                pass
        else:
            self.stop()

    def set_zone(
        self,
        zone: SamplingZone | str,
        margin_pct: float = 0.25,
        custom_box: Optional[Tuple[float, float, float, float]] = None,
    ):
        """动态更新采样区域与方位"""
        self.zone = zone if isinstance(zone, SamplingZone) else SamplingZone(zone)
        self.margin_pct = margin_pct
        self.custom_box = custom_box
        # 强制重置上一次决策记录，促成立即刷新
        self._last_theme_id = None
        self._last_color_val = None

    def start(self):
        """启动后台同步任务"""
        self.is_enabled = True
        # 强制重置上一次决策记录，确保开启后即刻刷新
        self._last_theme_id = None
        self._last_color_val = None
        if not self.is_running:
            self.is_running = True
            self._task = asyncio.create_task(self._sync_loop())
        self._notify_status(True)

    def stop(self):
        """停止后台同步任务"""
        self.is_enabled = False
        self.is_running = False
        self._last_theme_id = None
        self._last_color_val = None
        if self._task and not self._task.done():
            self._task.cancel()
            self._task = None
        self._notify_status(False)

    async def trigger_once(self, force: bool = False) -> Optional[MappingResult]:
        """单次立即执行分析与同步，返回决策结果
        
        参数:
            force: 若为 True，即便当前自适应未开启也强制将决策结果发送给音箱；
                   若为 False (默认)，仅更新色卡预览，只有在开启跟随状态下才下发音箱。
        """
        rgb = self.color_engine.extract_dominant_color(
            zone=self.zone,
            margin_pct=self.margin_pct,
            custom_box=self.custom_box,
        )
        result = map_color_to_theme(*rgb)
        self._last_result = result
        self._notify_sync(result)

        # 仅在开启跟随状态下 (或 force=True) 才真正向音箱下发硬件指令
        is_conn = self.ble_manager.is_connected or getattr(self.ble_manager.state, "connected", False)
        if (self.is_enabled or force) and is_conn:
            await self.ble_manager.set_color(result.theme_name, result.color_value)
            self._last_theme_id = result.theme_id
            self._last_color_val = result.color_value

        return result

    async def _sync_loop(self):
        """后台轮询循环"""
        while self.is_running:
            try:
                is_conn = self.ble_manager.is_connected or getattr(self.ble_manager.state, "connected", False)
                if self.is_enabled and is_conn:
                    # 1. 提取当前壁纸主色
                    rgb = self.color_engine.extract_dominant_color(
                        zone=self.zone,
                        margin_pct=self.margin_pct,
                        custom_box=self.custom_box,
                    )
                    # 2. 映射为音箱控制参数
                    result = map_color_to_theme(*rgb)
                    self._last_result = result
                    self._notify_sync(result)

                    # 3. 差分与死区过滤：同时核对上一次同步记录与音箱当前物理状态
                    speaker_theme = getattr(self.ble_manager.state, "theme_id", None)
                    speaker_color = getattr(self.ble_manager.state, "theme_color", None)

                    theme_changed = (self._last_theme_id != result.theme_id) or (
                        speaker_theme is not None and speaker_theme != result.theme_id
                    )
                    color_changed = (
                        self._last_color_val is None
                        or abs(self._last_color_val - result.color_value) >= self.deadzone_delta
                        or (
                            speaker_color is not None
                            and abs(speaker_color - result.color_value) >= self.deadzone_delta
                        )
                    )

                    if theme_changed or color_changed:
                        await self.ble_manager.set_color(result.theme_name, result.color_value)
                        self._last_theme_id = result.theme_id
                        self._last_color_val = result.color_value

            except asyncio.CancelledError:
                break
            except Exception:
                pass

            await asyncio.sleep(self.interval_seconds)
