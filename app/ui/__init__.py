#!/usr/bin/env python3
"""SoundSticks 5 UI 模块包导出

SPDX-License-Identifier: Apache-2.0
"""

from app.ui.theme import (
    DARK_ACRYLIC_STYLESHEET,
    BG_DARK,
    BG_CARD,
    ACCENT_CYAN,
    ACCENT_GREEN,
    ACCENT_PURPLE,
    ACCENT_AMBER,
    ACCENT_RED,
)
from app.ui.animated_dome import AnimatedDomeWidget
from app.ui.main_window import MainWindow
from app.ui.tray_icon import AppTrayIcon

__all__ = [
    "DARK_ACRYLIC_STYLESHEET",
    "BG_DARK",
    "BG_CARD",
    "ACCENT_CYAN",
    "ACCENT_GREEN",
    "ACCENT_PURPLE",
    "ACCENT_AMBER",
    "ACCENT_RED",
    "AnimatedDomeWidget",
    "MainWindow",
    "AppTrayIcon",
]
