#!/usr/bin/env python3
"""SoundSticks 5 异步 BLE 管理器

封装 Bleak 连接生命周期、自动重连、RPA 轮换自愈、状态缓存、
乐观更新（消除操作延迟）以及对外部观察者（UI 信号/回调）的事件广播。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import sys
import asyncio
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, List

logger = logging.getLogger("SS5.BleManager")

# 引入 tools 协议栈
if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", sys.executable)).resolve()
else:
    ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bleak import BleakClient, BleakScanner

from ss5_protocol import (
    COMMAND_UUID,
    CONTROL_SERVICE_UUID,
    NOTIFY_UUID,
    READ_ONLY_QUERIES,
    decode_frame,
    ProtocolError,
)
from ss5_actions import (
    THEMES,
    THEME_NAMES_BY_ID,
    SPEEDS,
    AUTO_OFF_SECONDS,
    build_light,
    build_brightness,
    build_speed,
    build_volume,
    build_theme,
    build_color,
    build_color_reset,
    build_media_action,
    build_feedback_tone,
    build_auto_off,
    build_rename,
    build_eq_reset,
    build_eq_write,
)

DEVICE_NAME = "SoundSticks 5"

THEME_CN = {
    0x10: "碧波荡漾",
    0x11: "极光幻境",
    0x12: "落英缤纷",
    0x13: "旭日东升",
    0x14: "雪夜炉火",
    0x15: "静谧时光",
}

SPEED_CN = {1: "慢速", 2: "中速", 3: "快速"}


@dataclass
class SpeakerState:
    """音箱实时物理状态数据类"""
    connected: bool = False
    device_address: Optional[str] = None
    device_name: Optional[str] = None
    light_on: Optional[bool] = None
    brightness: Optional[int] = None
    speed: Optional[int] = None
    theme_id: Optional[int] = 0x11
    theme_name: str = "aurora"
    theme_cn: str = "极光幻境"
    theme_color: Optional[int] = 50
    theme_colors: dict[int, int] = field(default_factory=lambda: {
        0x10: 54, 0x11: 50, 0x12: 75, 0x13: 60, 0x14: 72, 0x15: 0
    })
    volume: Optional[int] = None
    playback_state: Optional[int] = None  # 1: 暂停/空闲, 2: 播放中
    track_title: str = ""
    track_artist: str = ""
    feedback_tone: Optional[bool] = None
    auto_off_config: Optional[int] = None
    auto_off_remain: Optional[int] = None
    eq_gains: list[float] = field(default_factory=lambda: [0.0] * 7)


class BleManager:
    """音箱 BLE 单例/核心控制器"""

    def __init__(self, target_address: Optional[str] = None):
        self.target_address = target_address
        self.client: Optional[BleakClient] = None
        self.state = SpeakerState()
        self._state_listeners: List[Callable[[SpeakerState], None]] = []
        self._conn_listeners: List[Callable[[bool], None]] = []
        self._is_connecting = False
        self._auto_reconnect = True
        self._reconnect_task: Optional[asyncio.Task] = None
        self._query_light_task: Optional[asyncio.Task] = None
        self._query_media_task: Optional[asyncio.Task] = None
        self.keep_awake: bool = True
        self._keep_awake_task: Optional[asyncio.Task] = None

    @property
    def is_connected(self) -> bool:
        return bool(self.client and self.client.is_connected)

    def add_state_listener(self, callback: Callable[[SpeakerState], None]):
        """注册状态变动监听器 (供 UI 绑定)"""
        if callback not in self._state_listeners:
            self._state_listeners.append(callback)

    def remove_state_listener(self, callback: Callable[[SpeakerState], None]):
        if callback in self._state_listeners:
            self._state_listeners.remove(callback)

    def add_connection_listener(self, callback: Callable[[bool], None]):
        """注册连接状态变动监听器"""
        if callback not in self._conn_listeners:
            self._conn_listeners.append(callback)

    def remove_connection_listener(self, callback: Callable[[bool], None]):
        if callback in self._conn_listeners:
            self._conn_listeners.remove(callback)

    def _notify_state_change(self):
        for listener in self._state_listeners:
            try:
                listener(self.state)
            except Exception:
                pass

    def _notify_conn_change(self, is_connected: bool):
        self.state.connected = is_connected
        for listener in self._conn_listeners:
            try:
                listener(is_connected)
            except Exception:
                pass
        self._notify_state_change()

    def _notification_handler(self, sender, data: bytearray):
        """处理来自音箱的 GATT Notification"""
        raw = bytes(data)
        try:
            frame = decode_frame(raw, allow_trailing=True)
        except ProtocolError:
            return

        changed = False

        # 1. 灯光状态帧 (CMD 0x32)
        if frame.command == 0x32:
            for tlv in frame.tlvs():
                if tlv.tag == 0x99 and len(tlv.value) >= 1:
                    new_val = (tlv.value[0] == 1)
                    if self.state.light_on != new_val:
                        self.state.light_on = new_val
                        changed = True
                elif tlv.tag == 0x45 and len(tlv.value) >= 1:
                    if self.state.brightness != tlv.value[0]:
                        self.state.brightness = tlv.value[0]
                        changed = True
                elif tlv.tag == 0x4D and len(tlv.value) >= 1:
                    if self.state.speed != tlv.value[0]:
                        self.state.speed = tlv.value[0]
                        changed = True
                elif tlv.tag == 0x4F and len(tlv.value) >= 1:
                    tid = tlv.value[0]
                    if self.state.theme_id != tid:
                        self.state.theme_id = tid
                        self.state.theme_name = THEME_NAMES_BY_ID.get(tid, "aurora")
                        self.state.theme_cn = THEME_CN.get(tid, "极光幻境")
                        if tid in self.state.theme_colors:
                            self.state.theme_color = self.state.theme_colors[tid]
                        changed = True
                elif tlv.tag == 0x4C and len(tlv.value) >= 2:
                    tid = tlv.value[0]
                    col = tlv.value[1]
                    self.state.theme_colors[tid] = col
                    # 关键修复：仅当该 0x4C 记录匹配当前主题 ID 时才覆盖当前主题色彩
                    # 避免灯光上报末尾的 0x15 (静谧时光, 值为 0) 将用户调节的色彩清零
                    if tid == self.state.theme_id:
                        if self.state.theme_color != col:
                            self.state.theme_color = col
                            changed = True

        # 2. 媒体与音量帧 (CMD 0x42)
        elif frame.command == 0x42:
            for tlv in frame.tlvs():
                if tlv.tag == 0x41 and len(tlv.value) >= 1:
                    if self.state.playback_state != tlv.value[0]:
                        self.state.playback_state = tlv.value[0]
                        changed = True
                elif tlv.tag == 0x42 and len(tlv.value) >= 1:
                    if self.state.volume != tlv.value[0]:
                        self.state.volume = tlv.value[0]
                        changed = True
                elif tlv.tag == 0x44:
                    title = tlv.value.decode("utf-8", errors="replace")
                    if self.state.track_title != title:
                        self.state.track_title = title
                        changed = True
                elif tlv.tag == 0x45:
                    artist = tlv.value.decode("utf-8", errors="replace")
                    if self.state.track_artist != artist:
                        self.state.track_artist = artist
                        changed = True

        # 3. 按键提示音状态帧 (CMD 0xF2)
        elif frame.command == 0xF2 and len(frame.data) >= 1:
            tone = (frame.data[0] == 1)
            if self.state.feedback_tone != tone:
                self.state.feedback_tone = tone
                changed = True

        # 4. 自动休眠倒计时帧 (CMD 0xB9)
        elif frame.command == 0xB9 and len(frame.data) >= 4:
            import struct
            cfg_s, rem_s = struct.unpack("<HH", frame.data[:4])
            if self.state.auto_off_config != cfg_s or self.state.auto_off_remain != rem_s:
                self.state.auto_off_config = cfg_s
                self.state.auto_off_remain = rem_s
                changed = True

        if changed:
            self._notify_state_change()

    async def scan_and_find_device(self, timeout: float = 6.0):
        """执行带 RPA 轮换自适应与控制服务匹配的扫描"""
        if self.target_address:
            dev = await BleakScanner.find_device_by_address(self.target_address, timeout=4.0)
            if dev:
                return dev

        # 优先按名称直查
        dev = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=3.0)
        if dev:
            return dev

        # 深入广播扫描
        found = await BleakScanner.discover(timeout=timeout, return_adv=True)
        ctrl_uuid_clean = CONTROL_SERVICE_UUID.replace("-", "").lower()

        for d, adv in found.values():
            d_name = (adv.local_name or d.name or "").strip().lower()
            adv_uuids = [u.replace("-", "").lower() for u in (adv.service_uuids or [])]
            if "soundsticks" in d_name or "harman" in d_name:
                return d
            if ctrl_uuid_clean in adv_uuids:
                return d

        return None

    def _disconnected_callback(self, client: BleakClient):
        """断开连接回调"""
        self._notify_conn_change(False)
        if self._auto_reconnect:
            self._trigger_reconnect()

    def _trigger_reconnect(self):
        if self._reconnect_task and not self._reconnect_task.done():
            return
        self._reconnect_task = asyncio.create_task(self._reconnect_loop())

    async def _reconnect_loop(self):
        """后台静默重连任务"""
        while self._auto_reconnect and not self.is_connected:
            await asyncio.sleep(4.0)
            try:
                await self.connect()
                if self.is_connected:
                    break
            except Exception:
                pass

    async def ensure_connected(self) -> bool:
        """确保建立连接"""
        if self.is_connected:
            return True
        return await self.connect()

    async def connect(self) -> bool:
        """建立连接并完成订阅与状态初始化"""
        if self._is_connecting or self.is_connected:
            return self.is_connected

        self._is_connecting = True
        try:
            device = await self.scan_and_find_device()
            if not device:
                self._is_connecting = False
                return False

            self.client = BleakClient(device, disconnected_callback=self._disconnected_callback)
            await self.client.connect()

            if not self.client.is_connected:
                self._is_connecting = False
                return False

            self.state.device_address = device.address
            self.state.device_name = device.name or "SoundSticks 5"

            # 订阅通知通道
            try:
                await self.client.start_notify(NOTIFY_UUID, self._notification_handler)
            except Exception:
                pass

            self._notify_conn_change(True)

            # 发送只读查询初始化本地状态
            await self.refresh_status()

            # 根据保持常开状态下发硬件休眠策略
            if self.keep_awake:
                try:
                    await self.set_auto_off("never")
                    self.set_keep_awake(True)
                except Exception:
                    pass
            else:
                try:
                    await self.set_auto_off("10m")
                except Exception:
                    pass

            self._is_connecting = False
            return True

        except Exception:
            self._is_connecting = False
            return False

    async def disconnect(self):
        """安全断开连接"""
        self._auto_reconnect = False
        if self._keep_awake_task and not self._keep_awake_task.done():
            self._keep_awake_task.cancel()
            self._keep_awake_task = None

        if self.client and self.client.is_connected:
            # 若未开启常开，断开连接前确保硬件激活10分钟自动休眠倒计时
            if not self.keep_awake:
                try:
                    await self.set_auto_off("10m")
                    await asyncio.sleep(0.06)
                except Exception:
                    pass
            try:
                await self.client.stop_notify(NOTIFY_UUID)
            except Exception:
                pass
            try:
                await self.client.disconnect()
            except Exception:
                pass

        self._notify_conn_change(False)

    async def send_command(self, cmd_bytes: bytes) -> bool:
        """底层写入并返回执行状态"""
        if not self.is_connected or not self.client:
            return False
        try:
            await self.client.write_gatt_char(COMMAND_UUID, cmd_bytes, response=False)
            return True
        except Exception:
            return False

    # ---------------- 业务控制命令 (乐观更新 + 自动回查) ----------------

    async def set_light(self, enabled: bool) -> bool:
        """开关灯控制"""
        success = await self.send_command(build_light(enabled))
        if success:
            self.state.light_on = enabled
            self._notify_state_change()
            await self._query_light_delayed()
        return success

    async def set_theme(self, theme_name: str) -> bool:
        """切换灯效主题"""
        theme_id, default_color = THEMES.get(theme_name, (0x11, 50))
        success = await self.send_command(build_theme(theme_name))
        if success:
            self.state.theme_id = theme_id
            self.state.theme_name = theme_name
            self.state.theme_cn = THEME_CN.get(theme_id, theme_name)
            saved_color = self.state.theme_colors.get(theme_id, default_color)
            self.state.theme_color = saved_color
            self.state.light_on = True
            self._notify_state_change()
            await self._query_light_delayed(0.15)
        return success

    async def set_color(self, theme_name: str, color_val: int) -> bool:
        """设置当前主题的细颗粒度色彩 (0..100)"""
        theme_id, _ = THEMES.get(theme_name, (0x11, 50))
        cmd = build_color(theme_name, color_val)
        success = await self.send_command(cmd)
        if success:
            self.state.theme_id = theme_id
            self.state.theme_name = theme_name
            self.state.theme_cn = THEME_CN.get(theme_id, theme_name)
            self.state.theme_color = color_val
            self.state.theme_colors[theme_id] = color_val
            self._notify_state_change()
            await self._query_light_delayed(0.15)
        return success

    async def reset_color(self, theme_name: str) -> bool:
        """恢复指定主题的出厂默认色彩"""
        theme_id, default_color = THEMES.get(theme_name, (0x11, 50))
        success = await self.send_command(build_color_reset(theme_name))
        if success:
            self.state.theme_color = default_color
            self.state.theme_colors[theme_id] = default_color
            self._notify_state_change()
            await self._query_light_delayed(0.15)
        return success

    async def reset_to_presets(self) -> bool:
        """一键恢复官方全套预设 (音量、灯效、EQ、各主题默认色彩等)"""
        # 1. 恢复音量预设 (25%)
        await self.set_volume(25)
        await asyncio.sleep(0.04)

        # 2. 全量重置 EQ 均衡器至出厂全零快照 (7 段 0.0 dB)
        await self.send_command(build_eq_reset())
        self.state.eq_gains = [0.0] * 7
        await asyncio.sleep(0.04)

        # 3. 恢复全局亮度 (80%) 与动效速度 (中速 2)
        await self.set_brightness(80)
        await asyncio.sleep(0.04)
        await self.set_speed("medium")
        await asyncio.sleep(0.04)

        # 4. 确保开灯状态
        await self.set_light(True)
        await asyncio.sleep(0.04)

        # 5. 官方各主题默认色彩字典
        default_theme_colors = {
            "ocean": 54,
            "aurora": 50,
            "blossom": 75,
            "sunrise": 60,
            "fireplace": 72,
            "static": 0,
        }

        # 逐个向音箱下发官方出厂色彩重置协议指令 (Tag 0x50)
        for t_name in default_theme_colors:
            try:
                await self.send_command(build_color_reset(t_name))
                await asyncio.sleep(0.03)
            except Exception:
                pass

        # 更新内部各主题色彩缓存表
        for t_name, d_col in default_theme_colors.items():
            t_id, _ = THEMES.get(t_name, (0x11, 50))
            self.state.theme_colors[t_id] = d_col

        # 6. 当前主题恢复为其默认色彩
        curr_theme = self.state.theme_name or "aurora"
        curr_id, def_color = THEMES.get(curr_theme, (0x11, 50))
        self.state.theme_color = def_color
        await self.set_color(curr_theme, def_color)

        self._notify_state_change()
        return True

    async def set_brightness(self, level: int) -> bool:
        """调节全局亮度 (0..100)"""
        success = await self.send_command(build_brightness(level))
        if success:
            self.state.brightness = level
            if level > 0:
                self.state.light_on = True
            self._notify_state_change()
            await self._query_light_delayed(0.15)
        return success

    async def set_speed(self, speed_val: str | int) -> bool:
        """调节动效流动速度 (low/medium/high 或 1/2/3)"""
        spd_num = SPEEDS.get(str(speed_val).lower(), int(speed_val) if str(speed_val).isdigit() else 2)
        success = await self.send_command(build_speed(speed_val))
        if success:
            self.state.speed = spd_num
            self._notify_state_change()
            await self._query_light_delayed(0.15)
        return success

    async def set_volume(self, level: int) -> bool:
        """调节绝对硬件音量 (0..100)"""
        success = await self.send_command(build_volume(level))
        if success:
            self.state.volume = level
            self._notify_state_change()
            await self._query_media_delayed(0.15)
        return success

    async def set_eq_gains(self, gains: Sequence[float]) -> bool:
        """设置 7 段硬件 EQ 增益 (dB) 并下发 0xE3 协议快照"""
        if len(gains) != 7:
            return False
        success = await self.send_command(build_eq_write(gains))
        if success:
            self.state.eq_gains = [float(g) for g in gains]
            self._notify_state_change()
        return success

    async def reset_eq(self) -> bool:
        """重置 7 段 EQ 为全 0.0 dB 出厂平直响应"""
        return await self.set_eq_gains([0.0] * 7)

    async def media_action(self, action: str) -> bool:
        """媒体播放控制 ('play', 'pause', 'previous', 'next')"""
        success = await self.send_command(build_media_action(action))
        if success:
            if action.lower() == "play":
                self.state.playback_state = 2
            elif action.lower() == "pause":
                self.state.playback_state = 1
            self._notify_state_change()
            await self._query_media_delayed(0.15)
        return success

    async def set_feedback_tone(self, enabled: bool) -> bool:
        """提示音开关"""
        success = await self.send_command(build_feedback_tone(enabled))
        if success:
            self.state.feedback_tone = enabled
            self._notify_state_change()
        return success

    async def set_auto_off(self, duration: str | int) -> bool:
        """自动休眠配置"""
        seconds = AUTO_OFF_SECONDS.get(str(duration).lower(), int(duration) if str(duration).isdigit() else 0)
        success = await self.send_command(build_auto_off(duration))
        if success:
            self.state.auto_off_config = seconds
            self.state.auto_off_remain = seconds
            self._notify_state_change()
        return success

    async def refresh_status(self):
        """刷新音箱全量状态"""
        if not self.is_connected or not self.client:
            return
        for key in ["aggregate", "light", "auto-off", "feedback-tone"]:
            try:
                await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES[key], response=False)
                await asyncio.sleep(0.12)
            except Exception:
                pass

    async def _query_light_delayed(self, delay: float = 0.15):
        """防抖异步回查灯光状态，防止连续拖动滑块时高频查询塞满蓝牙信道"""
        if self._query_light_task and not self._query_light_task.done():
            self._query_light_task.cancel()
        self._query_light_task = asyncio.create_task(self._do_query_light(delay))

    async def _do_query_light(self, delay: float):
        try:
            await asyncio.sleep(delay)
            if self.is_connected and self.client:
                await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    async def _query_media_delayed(self, delay: float = 0.15):
        """防抖异步回查媒体/音量状态"""
        if self._query_media_task and not self._query_media_task.done():
            self._query_media_task.cancel()
        self._query_media_task = asyncio.create_task(self._do_query_media(delay))

    async def _do_query_media(self, delay: float):
        try:
            await asyncio.sleep(delay)
            if self.is_connected and self.client:
                await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

    def set_keep_awake(self, enabled: bool):
        """配置是否保持音响常开不熄灭 (永不自动休眠并维持灯光常驻)"""
        self.keep_awake = enabled
        if enabled:
            if self._keep_awake_task is None or self._keep_awake_task.done():
                try:
                    loop = asyncio.get_running_loop()
                    self._keep_awake_task = loop.create_task(self._keep_awake_loop())
                except RuntimeError:
                    pass
            if self.is_connected:
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(self.set_auto_off("never"))
                except RuntimeError:
                    pass
        else:
            if self._keep_awake_task and not self._keep_awake_task.done():
                self._keep_awake_task.cancel()
                self._keep_awake_task = None
            # 关键：当用户取消常开时，立即向音箱硬件下发 10 分钟自动休眠指令恢复休眠倒计时
            if self.is_connected:
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(self.set_auto_off("10m"))
                except RuntimeError:
                    pass

    async def _keep_awake_loop(self):
        """保持常开保活循环：周期性向音箱下发永不休眠心跳并确保灯光开启"""
        logger.info("已启动音响防休眠与常开保活后台任务 (Keep-Awake Active)")
        while self.keep_awake:
            try:
                await asyncio.sleep(60.0)
                if self.is_connected and self.keep_awake:
                    # 1. 周期下发永不休眠指令 (0xBA, 0秒)
                    await self.set_auto_off("never")
                    # 2. 检查灯光，若关闭则唤醒保持点亮
                    if not self.state.light_on:
                        await self.set_light(True)
                    # 3. 轻量级状态回查维持 BLE GATT 信道活跃
                    await self._query_light_delayed(0.0)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.debug(f"Keep-awake heartbeat error: {exc}")

    # 别名支持
    query_state = refresh_status
