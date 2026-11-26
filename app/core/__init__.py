"""Core Engine for SoundSticks 5 Companion: BLE, Wallpaper Extraction, and Color Mapping"""

from app.core.ble_manager import BleManager, SpeakerState
from app.core.color_mapper import MappingResult, map_color_to_theme
from app.core.wallpaper_engine import WallpaperColorEngine, SamplingZone, SAMPLING_ZONE_CN
from app.core.sync_service import WallpaperSyncService
from app.core.autostart import (
    is_autostart_enabled,
    set_autostart_enabled,
    get_autostart_command,
)

from app.core.preset_manager import PresetManager, UserPreset, FACTORY_DEFAULTS

__all__ = [
    "BleManager",
    "SpeakerState",
    "WallpaperSyncService",
    "WallpaperColorEngine",
    "SamplingZone",
    "SAMPLING_ZONE_CN",
    "MappingResult",
    "map_color_to_theme",
    "is_autostart_enabled",
    "set_autostart_enabled",
    "get_autostart_command",
    "PresetManager",
    "UserPreset",
    "FACTORY_DEFAULTS",
]
