#!/usr/bin/env python3
"""SoundSticks 5 双模高级 UI 主题与 QSS 样式定义

支持：
1. 经典黑曜暗黑主题 (Dark Obsidian Acrylic)：
   - 主色调: #08090C ~ #141720
   - 烟熏黑曜晶石透光质感、磨砂半透微晶卡片、1px 微弱白光倒角高光边框
   - 冰蓝与青绿流光点缀 (#06B6D4, #10B981)
2. 奢华冰川晶白亮色主题 (Light Crystal Platinum)：
   - 主色调: #F1F5F9 ~ #F8FAFC (柔和微晶铂金浅白，绝非刺眼廉价白底)
   - 剔透双层微晶玻璃卡片 (rgba(255, 255, 255, 0.85))、纳米级浅灰倒角边框
   - 深邃暗岩文字排版 (#0F172A)，极致清晰对比与长时间视力舒适度
   - 湛蓝与翡翠流光点缀 (#0284C7, #10B981)

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import sys

# ==================== 1. 黑曜暗黑主题调色板常量 ====================
BG_DARK = "#08090C"
BG_CARD = "rgba(22, 25, 33, 0.75)"
BG_CARD_HOVER = "rgba(34, 40, 52, 0.85)"
BG_INPUT = "rgba(14, 16, 22, 0.8)"

BORDER_SUBTLE = "rgba(255, 255, 255, 0.07)"
BORDER_HOVER = "rgba(255, 255, 255, 0.18)"
BORDER_ACCENT = "#06B6D4"

TEXT_PRIMARY = "#F8FAFC"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"

ACCENT_CYAN = "#06B6D4"
ACCENT_GREEN = "#10B981"
ACCENT_PURPLE = "#EC4899"
ACCENT_AMBER = "#F59E0B"
ACCENT_RED = "#EF4444"

# ==================== 2. 冰川晶白亮色主题调色板常量 ====================
BG_LIGHT = "#F1F5F9"
BG_CARD_LIGHT = "rgba(255, 255, 255, 0.85)"
BG_CARD_HOVER_LIGHT = "rgba(255, 255, 255, 0.98)"
BG_INPUT_LIGHT = "rgba(255, 255, 255, 0.92)"

BORDER_SUBTLE_LIGHT = "rgba(0, 0, 0, 0.08)"
BORDER_HOVER_LIGHT = "rgba(0, 0, 0, 0.18)"
BORDER_ACCENT_LIGHT = "#0284C7"

TEXT_PRIMARY_LIGHT = "#0F172A"
TEXT_SECONDARY_LIGHT = "#475569"
TEXT_MUTED_LIGHT = "#94A3B8"

ACCENT_BLUE_LIGHT = "#0284C7"


def is_system_in_dark_mode() -> bool:
    """检测 Windows 操作系统当前是否处于暗色模式 (Dark Theme)"""
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.CloseKey(key)
            return val == 0
        except Exception:
            pass
    return True


# ==================== 3. 统一 Windows 11 暗黑磨砂 QSS 样式表 ====================
DARK_ACRYLIC_STYLESHEET = f"""
QMainWindow {{
    background-color: transparent;
    color: {TEXT_PRIMARY};
    font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "HarmonyOS Sans SC", sans-serif;
}}

/* 顶层无边框一体化窗口外壳 (黑曜晶石透光倒角) */
QWidget#RootWidget {{
    background-color: {BG_DARK};
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
}}

QWidget {{
    color: {TEXT_PRIMARY};
    font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "HarmonyOS Sans SC", sans-serif;
}}

/* 磨砂卡片容器 */
QFrame.Card {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 12px;
}}

QFrame.Card:hover {{
    border: 1px solid {BORDER_HOVER};
}}

/* 标签文字 */
QLabel {{
    background: transparent;
    color: {TEXT_PRIMARY};
}}

QLabel.Secondary {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
}}

QLabel.Title {{
    font-size: 16px;
    font-weight: 600;
    color: {TEXT_PRIMARY};
}}

/* 按钮通用样式 */
QPushButton {{
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
    padding: 7px 16px;
    font-size: 13px;
    font-weight: 500;
    color: {TEXT_PRIMARY};
}}

QPushButton:hover {{
    background-color: rgba(255, 255, 255, 0.12);
    border: 1px solid {BORDER_HOVER};
}}

QPushButton:pressed {{
    background-color: rgba(255, 255, 255, 0.04);
}}

QPushButton:disabled {{
    background-color: rgba(255, 255, 255, 0.02);
    border: 1px solid rgba(255, 255, 255, 0.04);
    color: #475569;
}}

/* 主题卡片按钮由 ThemeCardButton 自定义高保真绘制，样式表重置透明 */
ThemeCardButton, QPushButton.ThemeCard {{
    background: transparent;
    border: none;
    outline: none;
    padding: 0px;
    min-height: 76px;
}}

/* 发光高亮主按钮 */
QPushButton.Primary {{
    background-color: {ACCENT_CYAN};
    color: #031726;
    border: none;
    font-weight: 600;
}}

QPushButton.Primary:hover {{
    background-color: #22D3EE;
}}

QPushButton.Primary:disabled {{
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid rgba(255, 255, 255, 0.04);
    color: #475569;
}}

/* 现代纤细滑动条 */
QSlider::groove:horizontal {{
    height: 6px;
    background: rgba(255, 255, 255, 0.1);
    border-radius: 3px;
}}

QSlider::groove:horizontal:disabled {{
    height: 4px;
    background: rgba(255, 255, 255, 0.04);
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 {ACCENT_CYAN});
    border-radius: 3px;
}}

QSlider::sub-page:horizontal:disabled {{
    background: transparent;
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid {ACCENT_CYAN};
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}}

QSlider::handle:horizontal:hover {{
    background: #E0F2FE;
    width: 18px;
    height: 18px;
    margin: -6px 0;
    border-radius: 9px;
}}

QSlider::handle:horizontal:disabled {{
    background: #181C26;
    border: 1px solid rgba(255, 255, 255, 0.1);
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}}

/* 下拉菜单 */
QComboBox {{
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 13px;
    color: {TEXT_PRIMARY};
}}

QComboBox:hover {{
    border: 1px solid {BORDER_HOVER};
}}

QComboBox:disabled {{
    background-color: rgba(255, 255, 255, 0.02);
    border: 1px solid rgba(255, 255, 255, 0.04);
    color: #475569;
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: #12151D;
    border: 1px solid {BORDER_HOVER};
    border-radius: 8px;
    selection-background-color: rgba(6, 182, 212, 0.25);
    selection-color: #FFFFFF;
    padding: 4px;
}}

/* 滚动条 */
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: rgba(255, 255, 255, 0.2);
    border-radius: 3px;
    min-height: 20px;
}}

QScrollBar::handle:vertical:hover {{
    background: rgba(255, 255, 255, 0.35);
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* 右键与托盘菜单 */
QMenu {{
    background-color: #12151D;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 8px;
    padding: 6px 4px;
}}

QMenu::item {{
    padding: 6px 24px 6px 20px;
    border-radius: 4px;
    font-size: 12px;
    color: #F8FAFC;
}}

QMenu::item:selected {{
    background-color: rgba(6, 182, 212, 0.22);
    color: #38BDF8;
}}

QMenu::item:disabled {{
    color: #64748B;
}}

QMenu::separator {{
    height: 1px;
    background: rgba(255, 255, 255, 0.08);
    margin: 4px 8px;
}}

QMenu::indicator {{
    width: 14px;
    height: 14px;
    margin-left: 6px;
}}

/* 悬停提示框 */
QToolTip {{
    background-color: #0F172A;
    color: #94A3B8;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 4px;
    padding: 3px 7px;
    font-size: 11px;
}}
"""


# ==================== 4. 奢华冰川晶白亮色 QSS 样式表 ====================
LIGHT_CRYSTAL_STYLESHEET = f"""
QMainWindow {{
    background-color: transparent;
    color: {TEXT_PRIMARY_LIGHT};
    font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "HarmonyOS Sans SC", sans-serif;
}}

/* 顶层无边框一体化窗口外壳 (冰川微晶透光白倒角) */
QWidget#RootWidget {{
    background-color: {BG_LIGHT};
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 12px;
}}

QWidget {{
    color: {TEXT_PRIMARY_LIGHT};
    font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "HarmonyOS Sans SC", sans-serif;
}}

/* 磨砂白晶卡片容器 */
QFrame.Card {{
    background-color: {BG_CARD_LIGHT};
    border: 1px solid {BORDER_SUBTLE_LIGHT};
    border-radius: 12px;
}}

QFrame.Card:hover {{
    border: 1px solid {BORDER_HOVER_LIGHT};
}}

/* 标签文字 */
QLabel {{
    background: transparent;
    color: {TEXT_PRIMARY_LIGHT};
}}

QLabel.Secondary {{
    color: {TEXT_SECONDARY_LIGHT};
    font-size: 12px;
}}

QLabel.Title {{
    font-size: 16px;
    font-weight: 600;
    color: {TEXT_PRIMARY_LIGHT};
}}

/* 按钮通用样式 */
QPushButton {{
    background-color: rgba(0, 0, 0, 0.04);
    border: 1px solid {BORDER_SUBTLE_LIGHT};
    border-radius: 8px;
    padding: 7px 16px;
    font-size: 13px;
    font-weight: 500;
    color: {TEXT_PRIMARY_LIGHT};
}}

QPushButton:hover {{
    background-color: rgba(0, 0, 0, 0.08);
    border: 1px solid {BORDER_HOVER_LIGHT};
}}

QPushButton:pressed {{
    background-color: rgba(0, 0, 0, 0.12);
}}

QPushButton:disabled {{
    background-color: rgba(0, 0, 0, 0.02);
    border: 1px solid rgba(0, 0, 0, 0.04);
    color: #94A3B8;
}}

ThemeCardButton, QPushButton.ThemeCard {{
    background: transparent;
    border: none;
    outline: none;
    padding: 0px;
    min-height: 76px;
}}

QPushButton.Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #0EA5E9);
    color: #FFFFFF;
    border: none;
    font-weight: 600;
}}

QPushButton.Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0369A1, stop:1 #0284C7);
}}

QPushButton.Primary:disabled {{
    background-color: rgba(0, 0, 0, 0.04);
    border: 1px solid rgba(0, 0, 0, 0.05);
    color: #94A3B8;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: rgba(0, 0, 0, 0.09);
    border-radius: 3px;
}}

QSlider::groove:horizontal:disabled {{
    height: 4px;
    background: rgba(0, 0, 0, 0.04);
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #0EA5E9);
    border-radius: 3px;
}}

QSlider::sub-page:horizontal:disabled {{
    background: transparent;
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid #0284C7;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}}

QSlider::handle:horizontal:hover {{
    background: #F0F9FF;
    width: 18px;
    height: 18px;
    margin: -6px 0;
    border-radius: 9px;
}}

QSlider::handle:horizontal:disabled {{
    background: #CBD5E1;
    border: 1px solid rgba(0, 0, 0, 0.1);
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}}

QComboBox {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER_SUBTLE_LIGHT};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 13px;
    color: {TEXT_PRIMARY_LIGHT};
}}

QComboBox:hover {{
    border: 1px solid {BORDER_HOVER_LIGHT};
}}

QComboBox:disabled {{
    background-color: rgba(0, 0, 0, 0.02);
    border: 1px solid rgba(0, 0, 0, 0.04);
    color: #94A3B8;
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: #FFFFFF;
    border: 1px solid {BORDER_HOVER_LIGHT};
    border-radius: 8px;
    selection-background-color: rgba(2, 132, 199, 0.15);
    selection-color: #0284C7;
    padding: 4px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 0;
}}

QScrollBar::handle:vertical {{
    background: rgba(0, 0, 0, 0.15);
    border-radius: 3px;
    min-height: 20px;
}}

QScrollBar::handle:vertical:hover {{
    background: rgba(0, 0, 0, 0.30);
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QMenu {{
    background-color: #FFFFFF;
    border: 1px solid rgba(0, 0, 0, 0.12);
    border-radius: 8px;
    padding: 6px 4px;
}}

QMenu::item {{
    padding: 6px 24px 6px 20px;
    border-radius: 4px;
    font-size: 12px;
    color: {TEXT_PRIMARY_LIGHT};
}}

QMenu::item:selected {{
    background-color: rgba(2, 132, 199, 0.15);
    color: #0284C7;
}}

QMenu::item:disabled {{
    color: #94A3B8;
}}

QMenu::separator {{
    height: 1px;
    background: rgba(0, 0, 0, 0.08);
    margin: 4px 8px;
}}

QMenu::indicator {{
    width: 14px;
    height: 14px;
    margin-left: 6px;
}}

QToolTip {{
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid rgba(0, 0, 0, 0.15);
    border-radius: 4px;
    padding: 3px 7px;
    font-size: 11px;
}}
"""
