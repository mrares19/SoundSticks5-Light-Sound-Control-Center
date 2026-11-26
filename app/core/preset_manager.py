#!/usr/bin/env python3
r"""SoundStick 5 个性化预设管理模块 (User Preset & Preference Manager)

功能：
1. 存储与加载用户自定义预设 (User Preset)：
   - 自适应跟随开启状态 (sync_enabled)
   - 7 段硬件 EQ 增益曲线与预设名称 (eq_gains, eq_preset_name)
   - 音箱硬件音量 (volume)
   - 全局灯效亮度 (brightness)
   - 动效流动速度 (speed)
   - 灯效主题与细粒度色彩 (theme_name, theme_color)
   - 音乐演播室音频律动灵敏度 (sensitivity)
   - 保持音响一直开启与否 (keep_awake: 防休眠 & 灯光常驻)
   - 软件启动后默认自动应用我的预设 (auto_apply_on_startup)
2. 持久化存储在 %LOCALAPPDATA%\SoundStick 5 声光控制中心\user_preset.json
3. 一键应用预设 (Apply Preset) 与恢复出厂默认值 (Factory Reset)

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.ble_manager import BleManager
    from app.core.sync_service import WallpaperSyncService

logger = logging.getLogger("SS5.PresetManager")


@dataclass
class UserPreset:
    """用户个性化预设数据结构"""
    sync_enabled: bool = False
    eq_gains: list[float] = field(default_factory=lambda: [0.0] * 7)
    eq_preset_name: str = "平直 (Flat)"
    volume: int = 40
    brightness: int = 80
    speed: int = 2
    theme_name: str = "aurora"
    theme_color: int = 50
    sensitivity: int = 160
    keep_awake: bool = True
    auto_apply_on_startup: bool = True
    ui_theme_mode: str = "system"  # "system", "dark", "light"
    saved_time: str = ""


# 官方出厂默认预设基准
FACTORY_DEFAULTS = UserPreset(
    sync_enabled=False,
    eq_gains=[0.0] * 7,
    eq_preset_name="平直 (Flat)",
    volume=40,
    brightness=80,
    speed=2,
    theme_name="aurora",
    theme_color=50,
    sensitivity=160,
    keep_awake=True,
    auto_apply_on_startup=True,
    ui_theme_mode="system",
    saved_time="出厂默认",
)


def get_preset_storage_path() -> Path:
    """获取用户预设 JSON 存储路径"""
    appdata = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or os.path.expanduser("~")
    base_dir = Path(appdata) / "SoundStick 5 声光控制中心"
    try:
        base_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return base_dir / "user_preset.json"


class PresetManager:
    """用户个性化预设单例管理器"""

    _instance: Optional[PresetManager] = None

    def __new__(cls) -> PresetManager:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._preset = cls._instance._load_from_disk()
        return cls._instance

    @property
    def current_preset(self) -> UserPreset:
        return self._preset

    def _load_from_disk(self) -> UserPreset:
        """从磁盘加载用户保存的个性化预设"""
        path = get_preset_storage_path()
        if not path.is_file():
            logger.info("未检测到用户自定义预设文件，初始化为出厂推荐配置。")
            return UserPreset(
                sync_enabled=False,
                eq_gains=[0.0] * 7,
                eq_preset_name="平直 (Flat)",
                volume=40,
                brightness=80,
                speed=2,
                theme_name="aurora",
                theme_color=50,
                sensitivity=160,
                keep_awake=True,
                auto_apply_on_startup=True,
                saved_time="",
            )

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            gains = data.get("eq_gains", [0.0] * 7)
            if not isinstance(gains, list) or len(gains) != 7:
                gains = [0.0] * 7
            gains = [float(g) for g in gains]

            return UserPreset(
                sync_enabled=bool(data.get("sync_enabled", False)),
                eq_gains=gains,
                eq_preset_name=str(data.get("eq_preset_name", "平直 (Flat)")),
                volume=max(0, min(100, int(data.get("volume", 40)))),
                brightness=max(0, min(100, int(data.get("brightness", 80)))),
                speed=max(1, min(3, int(data.get("speed", 2)))),
                theme_name=str(data.get("theme_name", "aurora")).lower(),
                theme_color=max(0, min(100, int(data.get("theme_color", 50)))),
                sensitivity=max(80, min(220, int(data.get("sensitivity", 160)))),
                keep_awake=bool(data.get("keep_awake", True)),
                auto_apply_on_startup=bool(data.get("auto_apply_on_startup", True)),
                ui_theme_mode=str(data.get("ui_theme_mode", "system")),
                saved_time=str(data.get("saved_time", "")),
            )
        except Exception as exc:
            logger.warning(f"读取用户预设失败 ({exc})，使用默认配置。")
            return UserPreset()

    def save_preset(self, preset: UserPreset) -> bool:
        """保存用户当前配置到磁盘"""
        preset.saved_time = time.strftime("%Y-%m-%d %H:%M:%S")
        self._preset = preset
        path = get_preset_storage_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(asdict(preset), f, ensure_ascii=False, indent=2)
            logger.info(f"用户个性化预设已成功保存至: {path}")
            return True
        except Exception as exc:
            logger.error(f"保存用户预设至磁盘失败: {exc}")
            return False

    def _save_to_disk_raw(self) -> bool:
        """静默持久化当前内存对象到磁盘，保留原有的 saved_time 时间戳"""
        path = get_preset_storage_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(asdict(self._preset), f, ensure_ascii=False, indent=2)
            return True
        except Exception as exc:
            logger.error(f"静默保存配置失败: {exc}")
            return False

    def update_auto_apply(self, enabled: bool) -> bool:
        """仅更新开机自动载入开关状态，不改变预设保存时间"""
        self._preset.auto_apply_on_startup = enabled
        return self._save_to_disk_raw()

    def update_keep_awake(self, enabled: bool) -> bool:
        """仅更新保持常开开关状态，不改变预设保存时间"""
        self._preset.keep_awake = enabled
        return self._save_to_disk_raw()

    def update_ui_theme_mode(self, mode: str) -> bool:
        """仅更新 UI 界面暗亮主题模式配置，不改变预设保存时间"""
        self._preset.ui_theme_mode = mode
        return self._save_to_disk_raw()

    async def apply_preset(
        self,
        preset: UserPreset,
        ble_manager: BleManager,
        sync_service: WallpaperSyncService,
        studio_page: Optional[object] = None,
    ) -> bool:
        """一键将指定预设应用至硬件音箱与后台服务"""
        if not ble_manager.is_connected:
            logger.warning("音箱尚未连接，仅将预设同步至本地缓存。")
            # 即使音箱未连接，也可预先同步壁纸跟随开关和演播室灵敏度
            sync_service.set_enabled(preset.sync_enabled)
            if studio_page and hasattr(studio_page, "_on_sens_preset_clicked"):
                try:
                    studio_page._on_sens_preset_clicked(preset.sensitivity)
                except Exception:
                    pass
            return False

        logger.info(f"正在应用预设 (自适应={preset.sync_enabled}, 音量={preset.volume}, 亮度={preset.brightness})...")

        # 2. 全局亮度与流动速度
        await ble_manager.set_brightness(preset.brightness)
        await ble_manager.set_speed(preset.speed)

        # 3. 硬件音量
        await ble_manager.set_volume(preset.volume)

        # 4. 7 段 EQ
        if preset.eq_gains and len(preset.eq_gains) == 7:
            await ble_manager.set_eq_gains(preset.eq_gains)

        # 5. 壁纸自适应跟随开关
        sync_service.set_enabled(preset.sync_enabled)

        # 6. 若未开壁纸自适应，则应用选定的主题与细粒度色彩
        if not preset.sync_enabled:
            theme = preset.theme_name or "aurora"
            await ble_manager.set_theme(theme)
            await ble_manager.set_color(theme, preset.theme_color)

        # 7. 演播室灵敏度
        if studio_page and hasattr(studio_page, "_on_sens_preset_clicked"):
            try:
                studio_page._on_sens_preset_clicked(preset.sensitivity)
            except Exception:
                pass

        logger.info("预设参数已全部下发至硬件与系统。")
        return True
