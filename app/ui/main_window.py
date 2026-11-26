#!/usr/bin/env python3
"""SoundSticks 5 黑色水晶版主控制面板 (PySide6 MainWindow)

整合：
- 黑色水晶5 烟熏黑透磨砂玻璃视觉
- 左侧中央光穹数字孪生 (AnimatedDomeWidget) 60fps 动效联动
- 6 大官方主题即按即切
- 0-100 细粒度色彩滑块、全局亮度滑块、三档流转速度切换
- Wallpaper Engine 智能取色联动配置（支持四周边缘、中心、方位及多屏选择）
- 媒体控制与绝对硬件音量滑块
- 最小化至系统托盘 (A+C 架构)

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import sys
import asyncio
from typing import Optional

from PySide6.QtCore import (
    Qt,
    Signal,
    QObject,
    QTimer,
    QRectF,
    QPoint,
    QPointF,
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QEvent,
)
from PySide6.QtGui import (
    QIcon,
    QColor,
    QFont,
    QPixmap,
    QPainter,
    QLinearGradient,
    QRadialGradient,
    QPen,
    QPainterPath,
    QBrush,
)
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QSlider,
    QComboBox,
    QFrame,
    QScrollArea,
    QStackedWidget,
    QCheckBox,
    QApplication,
    QMenu,
)

from app.core import (
    BleManager,
    SpeakerState,
    WallpaperSyncService,
    SamplingZone,
    SAMPLING_ZONE_CN,
    MappingResult,
    PresetManager,
    UserPreset,
    FACTORY_DEFAULTS,
)
from app.ui.theme import (
    DARK_ACRYLIC_STYLESHEET,
    LIGHT_CRYSTAL_STYLESHEET,
    is_system_in_dark_mode,
)
from app.ui.animated_dome import AnimatedDomeWidget
from app.ui.audio_studio_page import AudioStudioPage


def apply_windows_frameless_effects(window: QMainWindow, is_dark: bool = True):
    """为 Windows 10/11 无边框沉浸式窗口挂载系统级圆角裁切与柔光投射阴影 (DWM Hardware Shadow & Corners)"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(window.winId())
        dwm = ctypes.windll.dwmapi

        # 1. 沉浸式暗黑/浅色模式属性 (Win11/Win10 20H1+: 20, 兼容 Win10 1903/1909: 19)
        val = ctypes.c_int(1 if is_dark else 0)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))

        # 2. Windows 11 原生圆角裁切 (DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2)
        corner_val = ctypes.c_int(2)
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner_val), ctypes.sizeof(corner_val))

        # 3. 启用 Windows 原生 DWM 柔光投射阴影 (消除无边框窗口边界黏连)
        class MARGINS(ctypes.Structure):
            _fields_ = [
                ("cxLeftWidth", ctypes.c_int),
                ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int),
                ("cyBottomHeight", ctypes.c_int),
            ]

        margins = MARGINS(1, 1, 1, 1)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except Exception:
        pass


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]

    class WINDOWPOS(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("hwndInsertAfter", wintypes.HWND),
            ("x", ctypes.c_int),
            ("y", ctypes.c_int),
            ("cx", ctypes.c_int),
            ("cy", ctypes.c_int),
            ("flags", wintypes.UINT),
        ]


def create_ambient_prism_pixmap(size: int = 24, active: bool = True, is_light: bool = False) -> QPixmap:
    """绘制黑曜微晶光谱折射棱镜图标 (经典荧光三棱镜，支持暗黑黑曜与浅色冰川双模质感)"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

    # 1. 外部烟熏微晶卡片基座
    bg_rect = QRectF(1.0, 1.0, size - 2.0, size - 2.0)
    base_grad = QLinearGradient(0, 0, size, size)
    if is_light:
        if active:
            base_grad.setColorAt(0.0, QColor("#FFFFFF"))
            base_grad.setColorAt(1.0, QColor("#E2E8F0"))
            border_color = QColor(2, 132, 199, 130)
        else:
            base_grad.setColorAt(0.0, QColor("#F8FAFC"))
            base_grad.setColorAt(1.0, QColor("#E2E8F0"))
            border_color = QColor(0, 0, 0, 25)
    else:
        if active:
            base_grad.setColorAt(0.0, QColor("#1C2333"))
            base_grad.setColorAt(1.0, QColor("#0B0E14"))
            border_color = QColor(6, 182, 212, 120)
        else:
            base_grad.setColorAt(0.0, QColor("#12151D"))
            base_grad.setColorAt(1.0, QColor("#08090C"))
            border_color = QColor(255, 255, 255, 18)

    painter.setBrush(base_grad)
    painter.setPen(QPen(border_color, 1.0))
    painter.drawRoundedRect(bg_rect, 6.0, 6.0)

    # 2. 内部多光谱色散光带棱镜 (荧光渐变三角形棱镜)
    cx, cy = size / 2.0, size / 2.0
    path = QPainterPath()
    path.moveTo(cx, cy - 5.5)
    path.lineTo(cx + 6.0, cy + 4.5)
    path.lineTo(cx - 6.0, cy + 4.5)
    path.closeSubpath()

    prism_grad = QLinearGradient(cx - 6.0, cy + 4.5, cx + 6.0, cy - 5.5)
    if active:
        prism_grad.setColorAt(0.0, QColor("#38BDF8"))  # 冰晶蓝
        prism_grad.setColorAt(0.5, QColor("#34D399"))  # 翡翠绿
        prism_grad.setColorAt(1.0, QColor("#FBBF24"))  # 晨曦金
        stroke_color = QColor(255, 255, 255, 180) if not is_light else QColor(2, 132, 199, 200)
    else:
        if is_light:
            prism_grad.setColorAt(0.0, QColor("#CBD5E1"))
            prism_grad.setColorAt(0.5, QColor("#94A3B8"))
            prism_grad.setColorAt(1.0, QColor("#64748B"))
            stroke_color = QColor(0, 0, 0, 40)
        else:
            prism_grad.setColorAt(0.0, QColor("#334155"))  # 休眠暗石
            prism_grad.setColorAt(0.5, QColor("#1E293B"))
            prism_grad.setColorAt(1.0, QColor("#0F172A"))
            stroke_color = QColor(255, 255, 255, 30)

    painter.setBrush(prism_grad)
    painter.setPen(QPen(stroke_color, 1.0))
    painter.drawPath(path)

    # 3. 顶部折射晶石微光光斑
    if active:
        painter.setBrush(QColor(255, 255, 255, 240))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy - 5.5), 1.2, 1.2)

    painter.end()
    return pix


def create_theme_icon(size: int = 18, is_dark: bool = True) -> QIcon:
    """绘制高定简约双模主题图标 (极简明暗微晶对比圆环)"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)

    cx, cy = size / 2.0, size / 2.0
    r = size / 2.0 - 2.0

    # 外部圆环轮廓
    ring_color = QColor("#0F172A" if not is_dark else "#F8FAFC")
    painter.setPen(QPen(ring_color, 1.4))
    painter.setBrush(Qt.NoBrush)
    painter.drawEllipse(QPointF(cx, cy), r, r)

    # 左半圆填充 (阴阳/明暗晶体对分)
    path = QPainterPath()
    path.moveTo(cx, cy - r)
    path.arcTo(cx - r, cy - r, r * 2.0, r * 2.0, 90, 180)
    path.closeSubpath()

    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(ring_color))
    painter.drawPath(path)

    painter.end()
    return QIcon(pix)


def create_preset_capsule_pixmap(size: int = 28, active: bool = True, is_light: bool = False) -> QPixmap:
    """绘制微晶预设记忆芯片图标 (支持暗黑黑曜与浅色冰川双模质感)"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

    # 1. 外部基座矩形
    bg_rect = QRectF(1.0, 1.0, size - 2.0, size - 2.0)
    base_grad = QLinearGradient(0, 0, size, size)
    if is_light:
        if active:
            base_grad.setColorAt(0.0, QColor("#FFFFFF"))
            base_grad.setColorAt(1.0, QColor("#E2E8F0"))
            border_color = QColor(2, 132, 199, 130)
        else:
            base_grad.setColorAt(0.0, QColor("#F8FAFC"))
            base_grad.setColorAt(1.0, QColor("#E2E8F0"))
            border_color = QColor(0, 0, 0, 25)
    else:
        if active:
            base_grad.setColorAt(0.0, QColor("#1E2433"))
            base_grad.setColorAt(1.0, QColor("#0B0E14"))
            border_color = QColor(56, 189, 248, 130)
        else:
            base_grad.setColorAt(0.0, QColor("#12151D"))
            base_grad.setColorAt(1.0, QColor("#08090C"))
            border_color = QColor(255, 255, 255, 18)

    painter.setBrush(base_grad)
    painter.setPen(QPen(border_color, 1.0))
    painter.drawRoundedRect(bg_rect, 6.0, 6.0)

    # 2. 内部几何：微晶预设菱形徽标
    cx, cy = size / 2.0, size / 2.0
    path = QPainterPath()
    path.moveTo(cx, cy - 6.0)
    path.lineTo(cx + 5.5, cy)
    path.lineTo(cx, cy + 6.0)
    path.lineTo(cx - 5.5, cy)
    path.closeSubpath()

    core_grad = QLinearGradient(cx - 5.5, cy - 6.0, cx + 5.5, cy + 6.0)
    if active:
        core_grad.setColorAt(0.0, QColor("#38BDF8"))  # 冰晶天蓝
        core_grad.setColorAt(1.0, QColor("#818CF8"))  # 极光靛蓝
        core_stroke = QColor(255, 255, 255, 200)
    else:
        core_grad.setColorAt(0.0, QColor("#94A3B8" if is_light else "#334155"))
        core_grad.setColorAt(1.0, QColor("#CBD5E1" if is_light else "#1E293B"))
        core_stroke = QColor(0, 0, 0, 35) if is_light else QColor(255, 255, 255, 30)

    painter.setBrush(core_grad)
    painter.setPen(QPen(core_stroke, 1.0))
    painter.drawPath(path)

    # 3. 中心微晶聚焦点
    if active:
        painter.setBrush(QColor(255, 255, 255, 240))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 1.5, 1.5)
    else:
        painter.setBrush(QColor(148, 163, 184, 180) if is_light else QColor(100, 116, 139, 180))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), 1.2, 1.2)

    painter.end()
    return pix


class ThemeCardButton(QPushButton):
    """具有微晶光晕绽放动画 (Micro-crystal Radial Light Bloom) 的黑曜磨砂主题卡片按钮

    声学美学特性：
    1. 平常态：深邃烟熏黑曜石基座 (#12161E)，左侧内嵌微晶原石圆点 (3.5px)，含微光折射高光点；
    2. 选中态（光晕绽放）：
       - 微晶圆点呼吸放大至 5.0px，向外舒展 9.5px 软羽化霓虹光晕；
       - 圆点充当光学点光源，向整卡内部激发出柔和的径向辉光涟漪 (QRadialGradient)；
       - 卡片倒角边框由静谧灰过渡为该主题专属的高定光色；
       - 核心文字（13px #F8FAFC 极白标题与 11px #94A3B8 描述）位于深色矩阵之上，辉光透明度经过精密光学校准 (最大 25%)，确保文字绝对清晰、零遮挡。
    """

    def __init__(
        self,
        theme_key: str,
        theme_name: str,
        theme_desc: str,
        accent_color_hex: str,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.theme_key = theme_key
        self.theme_name = theme_name
        self.theme_desc = theme_desc
        self.accent_color = QColor(accent_color_hex)
        self._is_active = False
        self._bloom_progress = 0.0
        self._is_hovered = False
        self._is_light = False

        self.setMinimumHeight(76)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none; outline: none;")

        # 布局：左侧预留 40px 空间用于绽放的微晶发光圆点，文字右置
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 13, 14, 13)
        layout.setSpacing(4)

        self.lbl_title = QLabel(theme_name, self)
        self.lbl_title.setStyleSheet("QLabel { font-weight: 600; color: #F8FAFC; background: transparent; } QLabel:disabled { color: #64748B; }")
        self.lbl_title.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.lbl_desc = QLabel(theme_desc, self)
        self.lbl_desc.setStyleSheet("QLabel { color: #94A3B8; background: transparent; } QLabel:disabled { color: #475569; }")
        self.lbl_desc.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        f_title = self.lbl_title.font()
        f_title.setPixelSize(14)
        self.lbl_title.setFont(f_title)

        f_desc = self.lbl_desc.font()
        f_desc.setPixelSize(12)
        self.lbl_desc.setFont(f_desc)

        layout.addWidget(self.lbl_title)
        layout.addWidget(self.lbl_desc)

        # 径向光晕绽放缓动动画 (320ms OutCubic)
        self._anim = QPropertyAnimation(self, b"bloom_progress")
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def set_light_theme(self, is_light: bool):
        """动态切换卡片内文字与质感以契合暗黑黑曜/冰川晶白双模 UI"""
        self._is_light = is_light
        if is_light:
            self.lbl_title.setStyleSheet("QLabel { font-weight: 600; color: #0F172A; background: transparent; } QLabel:disabled { color: #94A3B8; }")
            self.lbl_desc.setStyleSheet("QLabel { color: #475569; background: transparent; } QLabel:disabled { color: #94A3B8; }")
        else:
            self.lbl_title.setStyleSheet("QLabel { font-weight: 600; color: #F8FAFC; background: transparent; } QLabel:disabled { color: #64748B; }")
            self.lbl_desc.setStyleSheet("QLabel { color: #94A3B8; background: transparent; } QLabel:disabled { color: #475569; }")
        self.update()

    def get_bloom_progress(self) -> float:
        return self._bloom_progress

    def set_bloom_progress(self, val: float):
        self._bloom_progress = val
        self.update()

    bloom_progress = Property(float, get_bloom_progress, set_bloom_progress)

    def set_active(self, active: bool, animate: bool = True):
        self.setProperty("active", "true" if active else "false")
        target_val = 1.0 if active else 0.0

        if not animate:
            self._is_active = active
            self._anim.stop()
            self._bloom_progress = target_val
            self.update()
            return

        if self._is_active == active and self._anim.state() == QPropertyAnimation.Running:
            return
        if self._is_active == active and self._bloom_progress == target_val:
            return

        self._is_active = active
        self._anim.stop()
        self._anim.setStartValue(self._bloom_progress)
        self._anim.setEndValue(target_val)
        self._anim.start()

    def update_scale(self, scale: float):
        """保持官方主题卡片统一字体与紧凑美学，不随窗口缩放放大字体"""
        pass

    def changeEvent(self, event):
        if event.type() == QEvent.EnabledChange:
            if not self.isEnabled():
                self.setCursor(Qt.ArrowCursor)
            else:
                self.setCursor(Qt.PointingHandCursor)
            self.update()
        super().changeEvent(event)

    def enterEvent(self, event):
        if self.isEnabled():
            self._is_hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isEnabled():
            self._is_hovered = False
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        scale = getattr(self, "_scale", 1.0)
        rect = QRectF(self.rect())
        card_rect = rect.adjusted(1.0, 1.0, -1.0, -1.0)
        radius = 10.0 * scale
        is_enabled = self.isEnabled()
        p = self._bloom_progress if is_enabled else 0.0

        # 1. 裁剪圆角矩形
        clip_path = QPainterPath()
        clip_path.addRoundedRect(card_rect, radius, radius)
        painter.save()
        painter.setClipPath(clip_path)

        # 2. 绘制基座背景 (支持黑曜暗黑 / 冰川白微晶)
        if not is_enabled:
            base_bg = QColor(238, 242, 246, 220) if self._is_light else QColor(11, 14, 20, 200)
        else:
            if self._is_light:
                base_bg = QColor(255, 255, 255, 240) if not self._is_hovered else QColor(255, 255, 255, 255)
            else:
                base_bg = QColor(18, 22, 30, 220) if not self._is_hovered else QColor(26, 32, 45, 235)
        painter.fillRect(rect, base_bg)

        # 3. 绘制微晶径向光晕绽放 (Radial Light Bloom - 仅在线启用时有效)
        # 点光源位于微晶圆点坐标
        dot_cx = 19.0 * scale
        dot_cy = self.height() / 2.0

        if is_enabled and p > 0.001:
            bloom_r = (45.0 + 220.0 * p) * scale
            bloom_grad = QRadialGradient(dot_cx, dot_cy, bloom_r)

            c_core = QColor(self.accent_color)
            c_core.setAlpha(int(62 * p))

            c_mid = QColor(self.accent_color)
            c_mid.setAlpha(int(28 * p))

            c_outer = QColor(self.accent_color)
            c_outer.setAlpha(0)

            bloom_grad.setColorAt(0.0, c_core)
            bloom_grad.setColorAt(0.45, c_mid)
            bloom_grad.setColorAt(1.0, c_outer)

            painter.fillRect(rect, bloom_grad)

            # 微弱的全局色彩润饰层 (使整卡具有通透的水晶材质感，最大 5% 不透明度)
            subtle_wash = QColor(self.accent_color)
            subtle_wash.setAlpha(int(14 * p))
            painter.fillRect(rect, subtle_wash)

        painter.restore()

        # 4. 绘制主题专属霓虹倒角边框 (动态色彩与透明度插值，光影对齐)
        if not is_enabled:
            border_pen = QPen(QColor(0, 0, 0, 24) if self._is_light else QColor(255, 255, 255, 14), 1.0)
        else:
            if self._is_light:
                # 冰晶白主题：平常态使用清爽墨灰/天蓝边框，选中时过渡至主题专属高定霓虹
                start_r, start_g, start_b = (2, 132, 199) if self._is_hovered else (15, 23, 42)
                start_a = 140 if self._is_hovered else 30
                end_r, end_g, end_b = self.accent_color.red(), self.accent_color.green(), self.accent_color.blue()
                end_a = 210
            else:
                # 黑曜石主题：平常态使用微光白银/天蓝边框，选中时过渡至专属霓虹
                start_r, start_g, start_b = (56, 189, 248) if self._is_hovered else (255, 255, 255)
                start_a = 60 if self._is_hovered else 22
                end_r, end_g, end_b = self.accent_color.red(), self.accent_color.green(), self.accent_color.blue()
                end_a = 200

            cr = int(start_r * (1.0 - p) + end_r * p)
            cg = int(start_g * (1.0 - p) + end_g * p)
            cb = int(start_b * (1.0 - p) + end_b * p)
            ca = int(start_a * (1.0 - p) + end_a * p)
            border_pen = QPen(QColor(cr, cg, cb, ca), 1.3 if p > 0.05 else 1.0)

        painter.setPen(border_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(card_rect, radius, radius)

        # 5. 绘制微晶发光圆点 (Micro-Crystal Dot)
        dot_r = 3.5 * scale
        if not is_enabled:
            dormant_dot = QColor(self.accent_color)
            dormant_dot.setAlpha(55)
            painter.setBrush(dormant_dot)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(dot_cx, dot_cy), dot_r, dot_r)
        else:
            # 激活时外层软光晕 (Radius: 4.0 -> 10.0px)
            if p > 0.05:
                halo_r = (4.0 + 6.0 * p) * scale
                halo_color = QColor(self.accent_color)
                halo_color.setAlpha(int(75 * p))
                painter.setBrush(halo_color)
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPointF(dot_cx, dot_cy), halo_r, halo_r)

            # 晶核 (Radius: 4.0 -> 5.5px)
            core_r = (4.0 + 1.5 * p) * scale
            dot_grad = QRadialGradient(dot_cx - 1.0 * scale, dot_cy - 1.0 * scale, core_r)
            c_dot_center = self.accent_color.lighter(135 if p > 0.1 else 115)
            c_dot_center.setAlpha(255)
            dot_grad.setColorAt(0.0, c_dot_center)
            dot_grad.setColorAt(0.85, self.accent_color)
            dot_grad.setColorAt(1.0, self.accent_color.darker(110))

            painter.setBrush(dot_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(dot_cx, dot_cy), core_r, core_r)

            # 纳米晶面镜面反光点 (Specular Glint)
            glint_pt = QPointF(dot_cx - 1.1 * scale, dot_cy - 1.1 * scale)
            glint_r = (1.2 + 0.4 * p) * scale
            painter.setBrush(QColor(255, 255, 255, int(180 + 75 * p)))
            painter.drawEllipse(glint_pt, glint_r, glint_r)

        painter.end()


class BridgeSignals(QObject):
    """用于从异步线程安全桥接到 Qt GUI 线程的信号总线"""
    state_updated = Signal(object)        # SpeakerState
    sync_updated = Signal(object)         # MappingResult
    sync_status_updated = Signal(bool)    # bool (is_enabled)
    connection_updated = Signal(bool)     # bool


class DraggableHeaderBar(QFrame):
    """支持全局拖拽移动与双击最大化/还原窗口的沉浸式顶部标题栏"""

    def __init__(self, window: QMainWindow, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.window = window
        self._drag_pos: Optional[QPoint] = None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.window.isMaximized():
                self.window.showNormal()
            else:
                self.window.showMaximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.window.windowHandle()
            if handle and hasattr(handle, "startSystemMove"):
                handle.startSystemMove()
            else:
                self._drag_pos = event.globalPosition().toPoint() - self.window.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos is not None:
            self.window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


DEFAULT_WINDOW_WIDTH = 1080
DEFAULT_WINDOW_HEIGHT = 780
WINDOW_ASPECT_RATIO = DEFAULT_WINDOW_WIDTH / DEFAULT_WINDOW_HEIGHT

# 黄金基准最小尺寸限制 (1080x780 为官方标准尺寸，严防控件挤压与重叠)
MIN_WINDOW_WIDTH = DEFAULT_WINDOW_WIDTH
MIN_WINDOW_HEIGHT = DEFAULT_WINDOW_HEIGHT

MAX_WINDOW_WIDTH = 1920
MAX_WINDOW_HEIGHT = int(MAX_WINDOW_WIDTH / WINDOW_ASPECT_RATIO)  # 1386


class MainWindow(QMainWindow):
    """主控制台窗口"""

    def __init__(
        self,
        ble_manager: BleManager,
        sync_service: WallpaperSyncService,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.ble = ble_manager
        self.sync = sync_service

        self.setWindowTitle("SoundStick 5 声光控制中心")
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.setMaximumSize(MAX_WINDOW_WIDTH, MAX_WINDOW_HEIGHT)

        # 启用无边框一体化窗口，消除系统原生冗余标题栏与默认图标
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(DARK_ACRYLIC_STYLESHEET)
        apply_windows_frameless_effects(self)

        self._drag_pos: Optional[QPoint] = None

        # 内部状态标志，防止滑块回调与网络推送互相打架
        self._updating_from_state = False

        # 滑块防抖节流定时器与缓冲值 (40ms 硬件节流，保障蓝牙带宽与拖动丝滑)
        self._color_timer = QTimer(self)
        self._color_timer.setSingleShot(True)
        self._color_timer.setInterval(40)
        self._color_timer.timeout.connect(self._flush_color_cmd)
        self._pending_color: Optional[int] = None

        self._bri_timer = QTimer(self)
        self._bri_timer.setSingleShot(True)
        self._bri_timer.setInterval(40)
        self._bri_timer.timeout.connect(self._flush_bri_cmd)
        self._pending_bri: Optional[int] = None

        self._volume_timer = QTimer(self)
        self._volume_timer.setSingleShot(True)
        self._volume_timer.setInterval(40)
        self._volume_timer.timeout.connect(self._flush_volume_cmd)
        self._pending_volume: Optional[int] = None

        # Qt 线程桥接信号
        self.signals = BridgeSignals()
        self.signals.state_updated.connect(self._on_state_updated_gui)
        self.signals.sync_updated.connect(self._on_sync_updated_gui)
        self.signals.sync_status_updated.connect(self._on_sync_status_gui)
        self.signals.connection_updated.connect(self._on_connection_updated_gui)

        # 绑定核心管理器回调
        self.ble.add_state_listener(self._on_ble_state_change)
        self.ble.add_connection_listener(self._on_ble_conn_change)
        self.sync.add_sync_listener(self._on_sync_update)
        self.sync.add_status_listener(self._on_sync_status_change)

        # 预设与常开配置管理器
        self.preset_mgr = PresetManager()
        self._has_auto_applied_preset = False
        self.ble.set_keep_awake(self.preset_mgr.current_preset.keep_awake)

        self._init_ui()

        # 初始化应用 UI 主题 (跟随用户上次预设或 Windows 系统)
        saved_theme_mode = getattr(self.preset_mgr.current_preset, "ui_theme_mode", "system")
        self._apply_ui_theme(saved_theme_mode)

        # 监听 Windows 操作系统外观暗亮模式切换
        app_inst = QApplication.instance()
        if app_inst:
            hints = app_inst.styleHints()
            if hasattr(hints, "colorSchemeChanged"):
                hints.colorSchemeChanged.connect(self._on_system_color_scheme_changed)

        # 根据初始连接状态设定交互控件活跃度与缺省状态
        if not self.ble.is_connected:
            self._apply_disconnected_state()
        else:
            self._apply_connected_state(self.ble.state)

    def _init_ui(self):
        root_widget = QWidget(self)
        root_widget.setObjectName("RootWidget")
        self.setCentralWidget(root_widget)
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 页面栈容器：Page 0 原控制中心，Page 1 音乐演播室与调音台
        self.stacked_widget = QStackedWidget(root_widget)
        root_layout.addWidget(self.stacked_widget)

        # Page 0: 原控制中心 (Control Center)
        self.page_control = QWidget()
        self.page_control.setObjectName("ControlCenterPage")
        main_layout = QVBoxLayout(self.page_control)
        main_layout.setContentsMargins(22, 14, 22, 14)
        main_layout.setSpacing(14)

        # 1. 顶部标题与连接栏 (沉浸式首行视觉主体)
        header_frame = self._build_header_bar()
        main_layout.addWidget(header_frame)

        # 2. 中间主体分栏 (左侧光穹 + 右侧配置区)
        body_layout = QHBoxLayout()
        body_layout.setSpacing(22)

        left_panel = self._build_left_dome_panel()
        body_layout.addWidget(left_panel, stretch=5)

        right_panel = self._build_right_controls_panel()
        body_layout.addWidget(right_panel, stretch=7)

        main_layout.addLayout(body_layout)
        self.stacked_widget.addWidget(self.page_control)

        # Page 1: 音乐演播室与调音台 (Audio Studio)
        self.page_studio = AudioStudioPage(self.ble, self, self)
        self.page_studio.back_requested.connect(self._switch_to_control_center)
        self.stacked_widget.addWidget(self.page_studio)

        # 连接左侧水晶光穹点击信号，进入音乐演播室
        self.dome_widget.clicked.connect(self._switch_to_studio)

    def _switch_to_studio(self):
        """从主控制中心平滑切换至音乐演播室"""
        if not self.ble.is_connected and not self.slider_color.isEnabled():
            return
        self.stacked_widget.setCurrentIndex(1)

        # 100% 同步当前主控制中心正在生效的主题与细粒度色彩、亮度与速度
        theme_name = getattr(self.dome_widget, "current_theme", self.ble.state.theme_name or "aurora")
        color_val = self.slider_color.value() if self.slider_color.isEnabled() else getattr(self.dome_widget, "color_value", 50)
        bri = self.slider_bri.value() if self.slider_bri.isEnabled() else 80
        spd = getattr(self.dome_widget, "speed_level", 2)

        self.page_studio.sync_theme_and_color(theme_name, color_val, bri, spd)

        # 确保演播室反应式声学光穹与当前窗口缩放因子完全对齐
        scale = max(0.95, min(2.0, self.width() / float(DEFAULT_WINDOW_WIDTH)))
        if hasattr(self.page_studio, "update_scale"):
            self.page_studio.update_scale(scale)

        self.page_studio.start_studio()

    def _switch_to_control_center(self):
        """从音乐演播室平滑返回主控制中心"""
        self.page_studio.stop_studio()
        self.stacked_widget.setCurrentIndex(0)

    def _build_header_bar(self) -> QFrame:
        bar = DraggableHeaderBar(self)
        bar.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 4)

        # 左侧品牌与连接标记
        title_box = QHBoxLayout()
        title_box.setSpacing(12)

        self.status_dot = QLabel()
        self.status_dot.setFixedSize(11, 11)
        self.status_dot.setStyleSheet("border-radius: 5.5px; background-color: #64748B;")
        self.status_dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.lbl_main_title = QLabel("HARMAN / KARDON SOUNDSTICKS 5")
        self.lbl_main_title.setStyleSheet("font-weight: 700; font-size: 14px; letter-spacing: 1.5px; color: #E2E8F0;")
        self.lbl_main_title.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.conn_badge = QLabel("未连接")
        self.conn_badge.setStyleSheet(
            "background-color: rgba(255,255,255,0.08); color: #94A3B8; font-size: 12px; padding: 3px 10px; border-radius: 5px;"
        )
        self.conn_badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        title_box.addWidget(self.status_dot)
        title_box.addWidget(self.lbl_main_title)
        title_box.addWidget(self.conn_badge)
        layout.addLayout(title_box)

        layout.addStretch()

        # 右侧操作按钮
        self.btn_connect = QPushButton("连接音箱")
        self.btn_connect.setFixedWidth(108)
        self.btn_connect.setFixedHeight(32)
        self.btn_connect.clicked.connect(self._on_btn_connect_clicked)
        layout.addWidget(self.btn_connect)

        self.btn_reset_defaults = QPushButton("恢复预设")
        self.btn_reset_defaults.setFixedWidth(98)
        self.btn_reset_defaults.setFixedHeight(32)
        self.btn_reset_defaults.clicked.connect(self._on_btn_reset_defaults_clicked)
        self.btn_refresh = self.btn_reset_defaults  # 保持属性兼容
        layout.addWidget(self.btn_reset_defaults)

        self.btn_studio = QPushButton("音乐演播室 ⤢")
        self.btn_studio.setFixedWidth(116)
        self.btn_studio.setFixedHeight(32)
        self.btn_studio.setCursor(Qt.PointingHandCursor)
        self.btn_studio.setStyleSheet("""
            QPushButton {
                background: rgba(56, 189, 248, 0.12);
                color: #38BDF8;
                font-size: 13px;
                font-weight: 600;
                padding: 4px 10px;
                border-radius: 6px;
                border: 1px solid rgba(56, 189, 248, 0.35);
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.25);
                border-color: #38BDF8;
                color: #FFFFFF;
            }
        """)
        self.btn_studio.clicked.connect(self._switch_to_studio)
        layout.addWidget(self.btn_studio)

        # UI 主题切换简约图标按键 (黑曜石 / 冰晶白 / 跟随系统，杜绝 Emoji 与顶栏拥挤挤压)
        self.btn_theme = QPushButton()
        self.btn_theme.setObjectName("BtnTheme")
        self.btn_theme.setFixedSize(32, 32)
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.setToolTip("")  # 彻底移除悬停提示框

        # 构建高定主题常驻弹出菜单 (杜绝因局部变量被回收或模态阻塞导致的无响应)
        self.theme_menu = QMenu(self)
        self.theme_menu.setObjectName("ThemeMenu")
        self.act_theme_system = self.theme_menu.addAction("跟随系统")
        self.act_theme_dark = self.theme_menu.addAction("黑曜石")
        self.act_theme_light = self.theme_menu.addAction("冰晶白")
        for act in (self.act_theme_system, self.act_theme_dark, self.act_theme_light):
            act.setCheckable(True)

        self.act_theme_system.triggered.connect(lambda: self._set_theme_mode("system"))
        self.act_theme_dark.triggered.connect(lambda: self._set_theme_mode("dark"))
        self.act_theme_light.triggered.connect(lambda: self._set_theme_mode("light"))

        self.theme_menu.aboutToShow.connect(self._on_theme_menu_about_to_show)
        self.btn_theme.setMenu(self.theme_menu)
        self.btn_theme.clicked.connect(self._show_theme_popup_menu)
        layout.addWidget(self.btn_theme)

        # 细分界线
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setFixedSize(1, 16)
        sep.setStyleSheet("background-color: rgba(255, 255, 255, 0.12); border: none;")
        layout.addSpacing(6)
        layout.addWidget(sep)
        layout.addSpacing(4)

        # 窗口控制按钮 (最小化、最大化/还原、关闭)
        self.btn_min = QPushButton("—")
        self.btn_min.setFixedSize(30, 30)
        self.btn_min.setCursor(Qt.PointingHandCursor)
        self.btn_min.setToolTip("最小化")
        self.btn_min.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94A3B8;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 700;
                padding: 0;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.1);
                color: #F8FAFC;
            }
        """)
        self.btn_min.clicked.connect(self.showMinimized)
        layout.addWidget(self.btn_min)

        self.btn_max = QPushButton("☐")
        self.btn_max.setFixedSize(30, 30)
        self.btn_max.setCursor(Qt.PointingHandCursor)
        self.btn_max.setToolTip("最大化")
        self.btn_max.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94A3B8;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 700;
                padding: 0;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.1);
                color: #F8FAFC;
            }
        """)
        self.btn_max.clicked.connect(self._toggle_maximize)
        layout.addWidget(self.btn_max)

        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedSize(30, 30)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setToolTip("关闭")
        self.btn_close.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #94A3B8;
                border: none;
                border-radius: 6px;
                font-size: 14px;
                font-weight: 500;
                padding: 0;
            }
            QPushButton:hover {
                background: #DC2626;
                color: #FFFFFF;
            }
        """)
        self.btn_close.clicked.connect(self.close)
        layout.addWidget(self.btn_close)

        return bar

    def _build_left_dome_panel(self) -> QFrame:
        panel = QFrame()
        panel.setProperty("class", "Card")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel("水晶光穹实时渲染 (LIVE DOME)")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 12px; font-weight: 600; letter-spacing: 1px; color: #94A3B8;")
        layout.addWidget(title)

        # 动态光穹 Canvas 组件 (自适应等比弹性伸展)
        self.dome_widget = AnimatedDomeWidget(self)
        self.dome_widget.setFixedHeight(275)
        layout.addWidget(self.dome_widget)

        # 主题与色彩值显示
        self.lbl_dome_theme = QLabel("极光幻境")
        self.lbl_dome_theme.setAlignment(Qt.AlignCenter)
        self.lbl_dome_theme.setStyleSheet("font-size: 18px; font-weight: 700; color: #FFFFFF;")
        layout.addWidget(self.lbl_dome_theme)

        self.lbl_dome_detail = QLabel("AURORA · 色彩值 50 · 动效流畅")
        self.lbl_dome_detail.setAlignment(Qt.AlignCenter)
        self.lbl_dome_detail.setStyleSheet("font-size: 12px; color: #94A3B8; font-family: Consolas, monospace;")
        layout.addWidget(self.lbl_dome_detail)

        layout.addSpacing(6)

        # 开关灯大按钮
        self.btn_toggle_light = QPushButton("关灯 (当前: 开)")
        self.btn_toggle_light.setFixedHeight(38)
        self.btn_toggle_light.clicked.connect(self._on_toggle_light_clicked)
        layout.addWidget(self.btn_toggle_light)

        layout.addStretch()

        # 底部快捷音量条
        vol_box = QVBoxLayout()
        vol_box.setSpacing(6)
        vol_header = QHBoxLayout()
        self.lbl_vol_title = QLabel("硬件音量 (Volume)")
        self.lbl_vol_title.setStyleSheet("font-size: 12px; font-weight: 500; color: #94A3B8;")
        self.lbl_vol_val = QLabel("25%")
        self.lbl_vol_val.setStyleSheet("font-size: 13px; font-weight: 600; color: #06B6D4; font-family: monospace;")
        vol_header.addWidget(self.lbl_vol_title)
        vol_header.addStretch()
        vol_header.addWidget(self.lbl_vol_val)
        vol_box.addLayout(vol_header)

        self.slider_volume = QSlider(Qt.Horizontal)
        self.slider_volume.setRange(0, 100)
        self.slider_volume.setValue(25)
        self.slider_volume.valueChanged.connect(self._on_volume_slider_changed)
        self.slider_volume.sliderReleased.connect(self._on_volume_slider_released)
        vol_box.addWidget(self.slider_volume)

        layout.addLayout(vol_box)

        return panel

    def _build_right_controls_panel(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # 1. 官方主题选择网格 (6 预设)
        theme_card = QFrame()
        theme_card.setProperty("class", "Card")
        tc_layout = QVBoxLayout(theme_card)
        tc_layout.setContentsMargins(16, 14, 16, 14)
        tc_layout.setSpacing(10)

        tc_title = QLabel("官方灯效主题 (6 预设)")
        tc_title.setStyleSheet("font-size: 13px; font-weight: 600; letter-spacing: 1px; color: #94A3B8;")
        tc_layout.addWidget(tc_title)

        grid = QGridLayout()
        grid.setSpacing(10)

        themes_meta = [
            ("ocean", "碧波荡漾", "湛蓝水波流转", "#7DD3FC", 0, 0),
            ("aurora", "极光幻境", "翡翠极光浮动", "#6EE7B7", 0, 1),
            ("blossom", "落英缤纷", "紫粉落樱浪漫", "#F472B6", 0, 2),
            ("sunrise", "旭日东升", "暖阳晨曦破晓", "#FCD34D", 1, 0),
            ("fireplace", "雪夜炉火", "温润余烬跳动", "#FA5252", 1, 1),
            ("static", "静谧时光", "纯粹宁静白晕", "#E2E8F0", 1, 2),
        ]

        self.theme_buttons = {}
        for key, name, desc, color, r, c in themes_meta:
            btn = ThemeCardButton(key, name, desc, color, parent=theme_card)
            btn.clicked.connect(lambda checked=False, k=key: self._on_select_theme(k))
            self.theme_buttons[key] = btn
            grid.addWidget(btn, r, c)

        tc_layout.addLayout(grid)
        layout.addWidget(theme_card)

        # 2. 精细调节滑条 (色彩微调、亮度、速度)
        self.slider_card = QFrame()
        self.slider_card.setProperty("class", "Card")
        sc_layout = QVBoxLayout(self.slider_card)
        sc_layout.setContentsMargins(16, 14, 16, 14)
        sc_layout.setSpacing(12)

        # 细粒度色彩
        c_head = QHBoxLayout()
        self.lbl_color_title = QLabel("当前主题细粒度色彩 (Color Value)")
        self.lbl_color_title.setStyleSheet("font-size: 13px; font-weight: 500; color: #F8FAFC;")
        c_head.addWidget(self.lbl_color_title)
        self.lbl_color_val = QLabel("50")
        self.lbl_color_val.setStyleSheet("color: #06B6D4; font-size: 14px; font-weight: 600; font-family: monospace;")
        c_head.addStretch()
        c_head.addWidget(self.lbl_color_val)
        sc_layout.addLayout(c_head)

        self.slider_color = QSlider(Qt.Horizontal)
        self.slider_color.setRange(0, 100)
        self.slider_color.setValue(50)
        self.slider_color.valueChanged.connect(self._on_color_slider_changed)
        self.slider_color.sliderReleased.connect(self._on_color_slider_released)
        sc_layout.addWidget(self.slider_color)

        # 亮度
        b_head = QHBoxLayout()
        self.lbl_bri_title = QLabel("全局亮度 (Brightness)")
        self.lbl_bri_title.setStyleSheet("font-size: 13px; font-weight: 500; color: #F8FAFC;")
        b_head.addWidget(self.lbl_bri_title)
        self.lbl_bri_val = QLabel("80%")
        self.lbl_bri_val.setStyleSheet("color: #06B6D4; font-size: 14px; font-weight: 600; font-family: monospace;")
        b_head.addStretch()
        b_head.addWidget(self.lbl_bri_val)
        sc_layout.addLayout(b_head)

        self.slider_bri = QSlider(Qt.Horizontal)
        self.slider_bri.setRange(0, 100)
        self.slider_bri.setValue(80)
        self.slider_bri.valueChanged.connect(self._on_bri_slider_changed)
        self.slider_bri.sliderReleased.connect(self._on_bri_slider_released)
        sc_layout.addWidget(self.slider_bri)

        # 速度切换
        spd_box = QHBoxLayout()
        self.lbl_spd_title = QLabel("动效流转速度")
        self.lbl_spd_title.setStyleSheet("font-size: 13px; font-weight: 500; color: #F8FAFC;")
        spd_box.addWidget(self.lbl_spd_title)
        spd_box.addStretch()

        self.btn_spd_low = QPushButton("慢速")
        self.btn_spd_med = QPushButton("中速")
        self.btn_spd_high = QPushButton("快速")
        for b in [self.btn_spd_low, self.btn_spd_med, self.btn_spd_high]:
            b.setFixedWidth(64)
            b.setFixedHeight(32)

        self.btn_spd_low.clicked.connect(lambda: self._on_speed_changed("low"))
        self.btn_spd_med.clicked.connect(lambda: self._on_speed_changed("medium"))
        self.btn_spd_high.clicked.connect(lambda: self._on_speed_changed("high"))

        spd_box.addWidget(self.btn_spd_low)
        spd_box.addWidget(self.btn_spd_med)
        spd_box.addWidget(self.btn_spd_high)
        sc_layout.addLayout(spd_box)

        layout.addWidget(self.slider_card)

        # 3. Wallpaper Engine 智能自适应联动配置卡片
        self.sync_card = QFrame()
        self.sync_card.setProperty("class", "Card")
        self.sync_card.setStyleSheet("QFrame.Card { border: 1px solid rgba(6, 182, 212, 0.3); }")
        yc_layout = QVBoxLayout(self.sync_card)
        yc_layout.setContentsMargins(16, 14, 16, 14)
        yc_layout.setSpacing(10)

        sync_top = QHBoxLayout()
        sync_top.setSpacing(10)

        self.sync_icon = QLabel()
        self.sync_icon.setFixedSize(28, 28)
        self.sync_icon.setPixmap(create_ambient_prism_pixmap(28, active=False))

        self.lbl_sync_title = QLabel("Wallpaper Engine 自适应流光")
        self.lbl_sync_title.setStyleSheet("font-size: 14px; font-weight: 600; color: #FFFFFF;")

        sync_top.addWidget(self.sync_icon)
        sync_top.addWidget(self.lbl_sync_title)
        sync_top.addStretch()

        self.btn_sync_toggle = QPushButton("自适应跟随: 开启" if self.sync.is_enabled else "自适应跟随: 关闭")
        if self.sync.is_enabled:
            self.btn_sync_toggle.setProperty("class", "Primary")
        self.btn_sync_toggle.setFixedWidth(145)
        self.btn_sync_toggle.setFixedHeight(32)
        self.btn_sync_toggle.clicked.connect(self._on_sync_toggle_clicked)
        sync_top.addWidget(self.btn_sync_toggle)

        yc_layout.addLayout(sync_top)

        # 区域模式选择与色卡预览
        sync_bottom = QHBoxLayout()
        sync_bottom.setSpacing(12)

        self.lbl_zone_title = QLabel("取色方位模式:")
        self.lbl_zone_title.setStyleSheet("color: #94A3B8; font-size: 13px;")
        sync_bottom.addWidget(self.lbl_zone_title)

        self.combo_zone = QComboBox()
        for z in [
            SamplingZone.PERIMETER,
            SamplingZone.FULL,
            SamplingZone.CENTER,
            SamplingZone.TOP,
            SamplingZone.BOTTOM,
            SamplingZone.LEFT,
            SamplingZone.RIGHT,
        ]:
            self.combo_zone.addItem(SAMPLING_ZONE_CN[z], z.value)
        self.combo_zone.currentIndexChanged.connect(self._on_zone_combo_changed)
        sync_bottom.addWidget(self.combo_zone, stretch=1)

        # 色卡指示方块
        self.color_swatch = QLabel()
        self.color_swatch.setFixedSize(26, 26)
        self.color_swatch.setStyleSheet("background-color: #10B981; border-radius: 4px; border: 1px solid rgba(255,255,255,0.3);")
        sync_bottom.addWidget(self.color_swatch)

        self.lbl_sync_hex = QLabel("#10B981")
        self.lbl_sync_hex.setStyleSheet("font-family: monospace; font-size: 13px; font-weight: 600; color: #E2E8F0;")
        sync_bottom.addWidget(self.lbl_sync_hex)

        yc_layout.addLayout(sync_bottom)
        layout.addWidget(self.sync_card)

        # 4. 我的个性化预设与设备电源策略卡片 (紧凑精致，最小改动)
        self.preset_card = self._build_preset_card()
        layout.addWidget(self.preset_card)

        layout.addStretch()
        return container

    def _build_preset_card(self) -> QWidget:
        self.preset_card = QFrame()
        self.preset_card.setProperty("class", "Card")
        self.preset_card.setStyleSheet("QFrame.Card { background-color: rgba(22, 25, 33, 0.75); border: 1px solid rgba(56, 189, 248, 0.28); border-radius: 10px; }")
        layout = QVBoxLayout(self.preset_card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        # 第 1 行：微晶图标、标题、预设状态
        top_box = QHBoxLayout()
        top_box.setSpacing(10)

        self.preset_icon = QLabel()
        self.preset_icon.setFixedSize(28, 28)
        self.preset_icon.setPixmap(create_preset_capsule_pixmap(28, active=False))
        top_box.addWidget(self.preset_icon)

        self.lbl_preset_title = QLabel("个性化预设")
        self.lbl_preset_title.setStyleSheet("font-size: 14px; font-weight: 600; color: #FFFFFF;")
        top_box.addWidget(self.lbl_preset_title)

        top_box.addStretch()

        self.lbl_preset_saved_time = QLabel("默认配置" if not self.preset_mgr.current_preset.saved_time else f"已保存: {self.preset_mgr.current_preset.saved_time}")
        self.lbl_preset_saved_time.setStyleSheet("font-size: 12px; color: #94A3B8; font-family: monospace;")
        top_box.addWidget(self.lbl_preset_saved_time)
        layout.addLayout(top_box)

        # 第 2 行：策略选项与操作按钮
        bottom_box = QHBoxLayout()
        bottom_box.setSpacing(16)

        self.cb_keep_awake = QCheckBox("保持常开 (防休眠)")
        self.cb_keep_awake.setChecked(self.preset_mgr.current_preset.keep_awake)
        self.cb_keep_awake.setCursor(Qt.PointingHandCursor)
        self.cb_keep_awake.toggled.connect(self._on_keep_awake_toggled)
        bottom_box.addWidget(self.cb_keep_awake)

        self.cb_auto_apply = QCheckBox("启动自动载入预设")
        self.cb_auto_apply.setChecked(self.preset_mgr.current_preset.auto_apply_on_startup)
        self.cb_auto_apply.setCursor(Qt.PointingHandCursor)
        self.cb_auto_apply.toggled.connect(self._on_auto_apply_toggled)
        bottom_box.addWidget(self.cb_auto_apply)

        bottom_box.addStretch()

        self.btn_card_save = QPushButton("保存预设")
        self.btn_card_save.setFixedHeight(28)
        self.btn_card_save.setCursor(Qt.PointingHandCursor)
        self.btn_card_save.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.06);
                color: #E2E8F0;
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 6px;
                font-size: 12px;
                font-weight: 500;
                padding: 3px 14px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.12);
                border-color: rgba(255, 255, 255, 0.22);
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background: rgba(255, 255, 255, 0.04);
            }
            QPushButton:disabled {
                background: rgba(255, 255, 255, 0.02);
                border: 1px solid rgba(255, 255, 255, 0.04);
                color: #475569;
            }
        """)
        self.btn_card_save.clicked.connect(self._on_btn_save_preset_clicked)
        self.btn_save_preset = self.btn_card_save
        bottom_box.addWidget(self.btn_card_save)

        self.btn_card_apply = QPushButton("载入预设")
        self.btn_card_apply.setFixedHeight(28)
        self.btn_card_apply.setCursor(Qt.PointingHandCursor)
        self.btn_card_apply.setStyleSheet("""
            QPushButton {
                background: rgba(56, 189, 248, 0.10);
                color: #38BDF8;
                border: 1px solid rgba(56, 189, 248, 0.28);
                border-radius: 6px;
                font-size: 12px;
                font-weight: 600;
                padding: 3px 14px;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.20);
                border-color: #38BDF8;
                color: #FFFFFF;
            }
            QPushButton:pressed {
                background: rgba(56, 189, 248, 0.06);
            }
            QPushButton:disabled {
                background: rgba(255, 255, 255, 0.02);
                border: 1px solid rgba(255, 255, 255, 0.04);
                color: #475569;
            }
        """)
        self.btn_card_apply.clicked.connect(self._on_btn_apply_preset_clicked)
        self.btn_apply_preset = self.btn_card_apply
        bottom_box.addWidget(self.btn_card_apply)

        layout.addLayout(bottom_box)

        # 细分界线 (细腻的微晶分割线)
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Plain)
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: rgba(255, 255, 255, 0.06); border: none;")
        layout.addWidget(sep)

        # 状态矩阵网格 (2 行 3 列，排版通透、呼吸感强、不紧凑)
        status_grid = QGridLayout()
        status_grid.setContentsMargins(0, 4, 0, 0)
        status_grid.setHorizontalSpacing(20)
        status_grid.setVerticalSpacing(8)

        self.lbl_stat_sync = QLabel()
        self.lbl_stat_eq = QLabel()
        self.lbl_stat_vol = QLabel()
        self.lbl_stat_bri = QLabel()
        self.lbl_stat_sens = QLabel()
        self.lbl_stat_awake = QLabel()

        for lbl in [self.lbl_stat_sync, self.lbl_stat_eq, self.lbl_stat_vol,
                    self.lbl_stat_bri, self.lbl_stat_sens, self.lbl_stat_awake]:
            lbl.setStyleSheet("font-size: 11px;")

        status_grid.addWidget(self.lbl_stat_sync, 0, 0)
        status_grid.addWidget(self.lbl_stat_eq, 0, 1)
        status_grid.addWidget(self.lbl_stat_vol, 0, 2)
        status_grid.addWidget(self.lbl_stat_bri, 1, 0)
        status_grid.addWidget(self.lbl_stat_sens, 1, 1)
        status_grid.addWidget(self.lbl_stat_awake, 1, 2)

        layout.addLayout(status_grid)
        self._update_preset_details_label()

        return self.preset_card

    def _update_preset_details_label(self, force_connected: Optional[bool] = None):
        p = self.preset_mgr.current_preset
        if hasattr(self, "lbl_preset_saved_time"):
            self.lbl_preset_saved_time.setText("默认配置" if not p.saved_time else f"已保存: {p.saved_time}")

        if not hasattr(self, "lbl_stat_sync"):
            return

        if force_connected is not None:
            is_conn = force_connected
        else:
            is_conn = getattr(self, "ble", None) and getattr(self.ble, "is_connected", False)
        is_dark = getattr(self, "_is_dark_theme", True)
        dim = not is_conn
        awake_active = getattr(self.ble, "keep_awake", False)

        if is_dark:
            key_col = "#475569" if dim else "#94A3B8"
            val_col = "#475569" if dim else "#F8FAFC"
            sync_col = "#475569" if dim else ("#34D399" if p.sync_enabled else "#94A3B8")
            awake_col = "#475569" if dim else ("#38BDF8" if awake_active else "#94A3B8")
        else:
            key_col = "#94A3B8" if dim else "#475569"
            val_col = "#94A3B8" if dim else "#0F172A"
            sync_col = "#94A3B8" if dim else ("#059669" if p.sync_enabled else "#475569")
            awake_col = "#94A3B8" if dim else ("#0284C7" if awake_active else "#475569")

        sync_txt = "开启" if p.sync_enabled else "关闭"
        awake_txt = "常驻开启" if awake_active else "自动休眠"
        eq_name = p.eq_preset_name or "平直"

        self.lbl_stat_sync.setText(f"<span style='color:{key_col};'>自适应跟随:</span> <b style='color:{sync_col};'>{sync_txt}</b>")
        self.lbl_stat_eq.setText(f"<span style='color:{key_col};'>调音均衡器:</span> <b style='color:{val_col};'>{eq_name}</b>")
        self.lbl_stat_vol.setText(f"<span style='color:{key_col};'>预设音量:</span> <b style='color:{val_col};'>{p.volume}%</b>")
        self.lbl_stat_bri.setText(f"<span style='color:{key_col};'>全局亮度:</span> <b style='color:{val_col};'>{p.brightness}%</b>")
        self.lbl_stat_sens.setText(f"<span style='color:{key_col};'>律动灵敏度:</span> <b style='color:{val_col};'>{p.sensitivity}%</b>")
        self.lbl_stat_awake.setText(f"<span style='color:{key_col};'>电源策略:</span> <b style='color:{awake_col};'>{awake_txt}</b>")

    def _on_keep_awake_toggled(self, checked: bool):
        self.ble.set_keep_awake(checked)
        self.preset_mgr.update_keep_awake(checked)
        if self.ble.is_connected:
            if checked:
                asyncio.create_task(self.ble.set_auto_off("never"))
                asyncio.create_task(self.ble.set_light(True))
            else:
                asyncio.create_task(self.ble.set_auto_off("10m"))
        self._update_preset_details_label()

    def _on_auto_apply_toggled(self, checked: bool):
        self.preset_mgr.update_auto_apply(checked)

    def _on_btn_save_preset_clicked(self):
        theme = getattr(self.dome_widget, "current_theme", self.ble.state.theme_name or "aurora")
        col_val = self.slider_color.value() if self.slider_color.isEnabled() else (self.ble.state.theme_color or 50)
        bri_val = self.slider_bri.value() if self.slider_bri.isEnabled() else (self.ble.state.brightness or 80)
        vol_val = self.slider_volume.value() if hasattr(self, "slider_volume") else (self.ble.state.volume or 40)
        spd_val = getattr(self.dome_widget, "speed_level", self.ble.state.speed or 2)
        awake = self.cb_keep_awake.isChecked() if hasattr(self, "cb_keep_awake") else self.ble.keep_awake
        auto_apply = self.cb_auto_apply.isChecked() if hasattr(self, "cb_auto_apply") else True
        sync_on = self.sync.is_enabled

        # EQ 增益与名称
        gains = list(self.ble.state.eq_gains) if self.ble.state.eq_gains else [0.0] * 7
        eq_name = "自定义"
        if hasattr(self, "page_studio") and self.page_studio:
            from app.ui.audio_studio_page import SS5_EQ_PRESETS
            for k, info in SS5_EQ_PRESETS.items():
                if all(abs(g - pg) < 0.15 for g, pg in zip(gains, info["gains"])):
                    eq_name = info["name"]
                    break
            sens_val = getattr(self.page_studio, "slider_sens", None)
            sens = sens_val.value() if sens_val else 160
        else:
            sens = 160

        new_preset = UserPreset(
            sync_enabled=sync_on,
            eq_gains=gains,
            eq_preset_name=eq_name,
            volume=vol_val,
            brightness=bri_val,
            speed=spd_val,
            theme_name=theme,
            theme_color=col_val,
            sensitivity=sens,
            keep_awake=awake,
            auto_apply_on_startup=auto_apply,
        )

        ok = self.preset_mgr.save_preset(new_preset)
        self._update_preset_details_label()

        if ok:
            if hasattr(self, "btn_card_save"):
                self.btn_card_save.setText("✓ 已保存")

            async def _restore_btn():
                await asyncio.sleep(2.0)
                if hasattr(self, "btn_card_save"):
                    self.btn_card_save.setText("保存预设")
            asyncio.create_task(_restore_btn())

    def _on_btn_apply_preset_clicked(self):
        if not self.ble.is_connected:
            return
        asyncio.create_task(self._do_apply_preset(self.preset_mgr.current_preset))

    async def _do_apply_preset(self, preset: UserPreset):
        if not self.ble.is_connected:
            return

        if hasattr(self, "btn_card_apply"):
            self.btn_card_apply.setEnabled(False)
            self.btn_card_apply.setText("正在应用...")

        try:
            await self.preset_mgr.apply_preset(
                preset=preset,
                ble_manager=self.ble,
                sync_service=self.sync,
                studio_page=getattr(self, "page_studio", None),
            )

            # 同步更新 UI 控件
            self._updating_from_state = True
            try:
                self.slider_bri.setValue(preset.brightness)
                self.lbl_bri_val.setText(f"{preset.brightness}%")
                self.slider_color.setValue(preset.theme_color)
                self.lbl_color_val.setText(str(preset.theme_color))
                self.slider_volume.setValue(preset.volume)
                self.lbl_vol_val.setText(f"{preset.volume}%")
                self.dome_widget.set_speed(preset.speed)
                self._update_speed_buttons_ui(preset.speed)

                if hasattr(self, "cb_auto_apply"):
                    self.cb_auto_apply.setChecked(preset.auto_apply_on_startup)

                # 更新主题指示
                THEME_CN_MAP = {"ocean": "碧波荡漾", "aurora": "极光幻境", "blossom": "落英缤纷", "sunrise": "旭日东升", "fireplace": "雪夜炉火", "static": "静谧时光"}
                if not preset.sync_enabled:
                    self._set_active_theme_ui(preset.theme_name, animate=True)
                    self.dome_widget.set_theme(preset.theme_name, preset.theme_color)
                    self.lbl_dome_theme.setText(THEME_CN_MAP.get(preset.theme_name, preset.theme_name))
                else:
                    self._set_active_theme_ui(None, animate=False)

                # 同步演播室
                if hasattr(self, "page_studio") and self.page_studio:
                    self.page_studio._sync_eq_sliders_from_gains(preset.eq_gains)
                    self.page_studio._on_sens_preset_clicked(preset.sensitivity)

                # 同步自适应跟随按钮文字
                self.btn_sync_toggle.setText("自适应跟随: 开启" if preset.sync_enabled else "自适应跟随: 关闭")
                self.btn_sync_toggle.setProperty("class", "Primary" if preset.sync_enabled else "")
                self.btn_sync_toggle.style().unpolish(self.btn_sync_toggle)
                self.btn_sync_toggle.style().polish(self.btn_sync_toggle)
                self.slider_color.setEnabled(not preset.sync_enabled)

                self._update_preset_details_label()
            finally:
                self._updating_from_state = False

            if hasattr(self, "btn_card_apply"):
                self.btn_card_apply.setText("✓ 已载入")

            await asyncio.sleep(2.0)
        finally:
            if hasattr(self, "btn_card_apply"):
                self.btn_card_apply.setText("载入预设")
                self.btn_card_apply.setEnabled(self.ble.is_connected)

    # ---------------- 业务事件处理与槽函数 ----------------

    def _on_btn_connect_clicked(self):
        if self.ble.is_connected:
            asyncio.create_task(self.ble.disconnect())
        else:
            self.btn_connect.setEnabled(False)
            self.btn_connect.setText("正在连接...")
            asyncio.create_task(self._do_connect())

    async def _do_connect(self):
        success = await self.ble.connect()
        self.btn_connect.setEnabled(True)
        if not success:
            self.btn_connect.setText("重试连接")

    def _on_toggle_light_clicked(self):
        curr = self.ble.state.light_on
        target = not curr if curr is not None else True
        asyncio.create_task(self.ble.set_light(target))

    def _on_btn_reset_defaults_clicked(self):
        if not self.ble.is_connected and not self.btn_reset_defaults.isEnabled():
            return

        # 1. 若当前开启了壁纸自适应跟随，主动关闭（避免刚恢复预设又被壁纸自动修改色彩）
        if self.sync.is_enabled:
            self.sync.set_enabled(False)

        # 2. 异步执行恢复预设
        asyncio.create_task(self._do_reset_presets())

    async def _do_reset_presets(self):
        self.btn_reset_defaults.setEnabled(False)
        self.btn_reset_defaults.setText("正在恢复...")
        try:
            await self.ble.reset_to_presets()
            self.btn_reset_defaults.setText("已恢复预设")
            await asyncio.sleep(1.2)
        except Exception:
            pass
        finally:
            self.btn_reset_defaults.setText("恢复预设")
            is_conn = getattr(self.ble, "is_connected", False) or getattr(self.ble.state, "connected", False) or self.slider_color.isEnabled()
            self.btn_reset_defaults.setEnabled(is_conn)

    def _on_select_theme(self, theme_key: str):
        if not self.ble.is_connected and not self.slider_color.isEnabled():
            return

        # 手动选择灯效主题时，自动关闭壁纸自适应跟随
        if self.sync.is_enabled:
            self.sync.set_enabled(False)

        self._set_active_theme_ui(theme_key, animate=True)
        cur_col = self.slider_color.value()
        self.dome_widget.set_theme(theme_key, cur_col)
        if hasattr(self, "page_studio"):
            spd = getattr(self.dome_widget, "speed_level", 2)
            self.page_studio.sync_theme_and_color(theme_key, cur_col, self.slider_bri.value(), spd)
        try:
            asyncio.create_task(self.ble.set_theme(theme_key))
        except RuntimeError:
            pass

    def _set_active_theme_ui(self, active_key: Optional[str], animate: bool = True):
        for k, btn in self.theme_buttons.items():
            is_active = (k == active_key) if active_key else False
            btn.set_active(is_active, animate=animate)

    def _set_controls_enabled(self, enabled: bool):
        """统一切换音箱相关硬件控制交互控件的激活/休眠状态"""
        self.btn_reset_defaults.setEnabled(enabled)
        self.btn_refresh.setEnabled(enabled)
        self.btn_toggle_light.setEnabled(enabled)
        self.slider_volume.setEnabled(enabled)
        self.dome_widget.set_connected(enabled)

        for btn in self.theme_buttons.values():
            btn.setEnabled(enabled)

        self.slider_color.setEnabled(enabled)
        self.slider_bri.setEnabled(enabled)
        self.btn_spd_low.setEnabled(enabled)
        self.btn_spd_med.setEnabled(enabled)
        self.btn_spd_high.setEnabled(enabled)

        # 第三控制块：自适应流光控件禁用/启用
        self.btn_sync_toggle.setEnabled(enabled)
        self.combo_zone.setEnabled(enabled)
        if hasattr(self, "btn_studio"):
            self.btn_studio.setEnabled(enabled)

        # 第四控制块：预设卡片相关控件启用/禁用 (未连接状态下统一置灰禁用)
        if hasattr(self, "cb_keep_awake"):
            self.cb_keep_awake.setEnabled(enabled)
        if hasattr(self, "cb_auto_apply"):
            self.cb_auto_apply.setEnabled(enabled)
        if hasattr(self, "btn_card_save"):
            self.btn_card_save.setEnabled(enabled)
        if hasattr(self, "btn_card_apply"):
            self.btn_card_apply.setEnabled(enabled)

    def _update_dimmed_styles(self, enabled: bool):
        """统一刷新控制面板在已连接/未连接下的视觉明暗与对比度 (双模自适应)"""
        is_dark = getattr(self, "_is_dark_theme", True)
        is_light = not is_dark

        # 1. 左侧快捷音量区
        if enabled:
            self.lbl_vol_title.setStyleSheet("font-size: 12px; font-weight: 500; color: #94A3B8;" if is_dark else "font-size: 12px; font-weight: 500; color: #475569;")
        else:
            self.lbl_vol_title.setStyleSheet("font-size: 12px; font-weight: 500; color: #475569;" if is_dark else "font-size: 12px; font-weight: 500; color: #94A3B8;")

        # 2. 第二控制块：滑条卡片与标题
        if enabled:
            if is_dark:
                self.slider_card.setStyleSheet("QFrame.Card { background-color: rgba(22, 25, 33, 0.75); border: 1px solid rgba(255, 255, 255, 0.07); }")
            else:
                self.slider_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.85); border: 1px solid rgba(0, 0, 0, 0.08); }")
            lbl_c = "#F8FAFC" if is_dark else "#0F172A"
            self.lbl_color_title.setStyleSheet(f"color: {lbl_c}; font-size: 13px; font-weight: 500;")
            self.lbl_bri_title.setStyleSheet(f"color: {lbl_c}; font-size: 13px; font-weight: 500;")
            self.lbl_spd_title.setStyleSheet(f"color: {lbl_c}; font-size: 13px; font-weight: 500;")
        else:
            if is_dark:
                self.slider_card.setStyleSheet("QFrame.Card { background-color: rgba(14, 17, 24, 0.5); border: 1px solid rgba(255, 255, 255, 0.03); }")
            else:
                self.slider_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.55); border: 1px solid rgba(0, 0, 0, 0.04); }")
            dim_c = "#475569" if is_dark else "#94A3B8"
            self.lbl_color_title.setStyleSheet(f"color: {dim_c}; font-size: 13px; font-weight: 500;")
            self.lbl_bri_title.setStyleSheet(f"color: {dim_c}; font-size: 13px; font-weight: 500;")
            self.lbl_spd_title.setStyleSheet(f"color: {dim_c}; font-size: 13px; font-weight: 500;")

        # 3. 第三控制块：自适应流光卡片与标题
        if enabled:
            if is_dark:
                self.sync_card.setStyleSheet("QFrame.Card { background-color: rgba(22, 25, 33, 0.75); border: 1px solid rgba(6, 182, 212, 0.3); }")
            else:
                self.sync_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.85); border: 1px solid rgba(2, 132, 199, 0.3); }")
            self.lbl_sync_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {'#FFFFFF' if is_dark else '#0F172A'};")
            self.lbl_zone_title.setStyleSheet(f"color: {'#94A3B8' if is_dark else '#475569'}; font-size: 13px;")
            self.lbl_sync_hex.setStyleSheet(f"color: {'#94A3B8' if is_dark else '#475569'}; font-size: 13px; font-family: monospace;")
            hex_color = getattr(self, "_last_sync_color", "#10B981")
            self.color_swatch.setStyleSheet(
                f"background-color: {hex_color}; border-radius: 4px; border: 1px solid rgba(255,255,255,0.3);"
            )
            self.sync_icon.setPixmap(create_ambient_prism_pixmap(28, active=True, is_light=is_light))
        else:
            if is_dark:
                self.sync_card.setStyleSheet("QFrame.Card { background-color: rgba(14, 17, 24, 0.5); border: 1px solid rgba(255, 255, 255, 0.03); }")
            else:
                self.sync_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.55); border: 1px solid rgba(0, 0, 0, 0.04); }")
            self.lbl_sync_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {'#475569' if is_dark else '#94A3B8'};")
            self.lbl_zone_title.setStyleSheet(f"color: {'#475569' if is_dark else '#94A3B8'}; font-size: 13px;")
            self.lbl_sync_hex.setStyleSheet(f"color: {'#475569' if is_dark else '#94A3B8'}; font-size: 13px; font-family: monospace;")
            self.color_swatch.setStyleSheet("background-color: #1E293B; border-radius: 4px; border: 1px solid rgba(255,255,255,0.06);" if is_dark else "background-color: #CBD5E1; border-radius: 4px; border: 1px solid rgba(0,0,0,0.06);")
            self.sync_icon.setPixmap(create_ambient_prism_pixmap(28, active=False, is_light=is_light))

        # 4. 演播室导航按钮视觉明暗 (黑曜石 / 冰晶白双模)
        if hasattr(self, "btn_studio"):
            if enabled:
                if is_dark:
                    self.btn_studio.setStyleSheet("""
                        QPushButton {
                            background: rgba(56, 189, 248, 0.12);
                            color: #38BDF8;
                            font-size: 13px;
                            font-weight: 600;
                            padding: 4px 10px;
                            border-radius: 6px;
                            border: 1px solid rgba(56, 189, 248, 0.35);
                        }
                        QPushButton:hover {
                            background: rgba(56, 189, 248, 0.25);
                            border-color: #38BDF8;
                            color: #FFFFFF;
                        }
                    """)
                else:
                    self.btn_studio.setStyleSheet("""
                        QPushButton {
                            background: rgba(2, 132, 199, 0.12);
                            color: #0284C7;
                            font-size: 13px;
                            font-weight: 600;
                            padding: 4px 10px;
                            border-radius: 6px;
                            border: 1px solid rgba(2, 132, 199, 0.35);
                        }
                        QPushButton:hover {
                            background: rgba(2, 132, 199, 0.22);
                            border-color: #0284C7;
                            color: #0369A1;
                        }
                    """)
            else:
                self.btn_studio.setStyleSheet(f"""
                    QPushButton {{
                        background: {'rgba(255, 255, 255, 0.04)' if is_dark else 'rgba(0, 0, 0, 0.04)'};
                        color: {'#475569' if is_dark else '#94A3B8'};
                        font-size: 13px;
                        font-weight: 600;
                        padding: 4px 10px;
                        border-radius: 6px;
                        border: 1px solid {'rgba(255, 255, 255, 0.06)' if is_dark else 'rgba(0, 0, 0, 0.06)'};
                    }}
                """)

        # 5. 第四控制块：个性化预设卡片与标题视觉明暗
        if hasattr(self, "preset_card") and hasattr(self, "preset_icon"):
            cb_style = f"""
                QCheckBox {{
                    color: {'#F8FAFC' if is_dark else '#0F172A'};
                    font-size: 12px;
                    font-weight: 500;
                    spacing: 6px;
                }}
                QCheckBox::indicator {{
                    width: 14px;
                    height: 14px;
                    border-radius: 3px;
                    border: 1px solid {'rgba(255, 255, 255, 0.28)' if is_dark else 'rgba(0, 0, 0, 0.28)'};
                    background: {'rgba(0, 0, 0, 0.35)' if is_dark else 'rgba(255, 255, 255, 0.95)'};
                }}
                QCheckBox::indicator:checked {{
                    background: {'#0284C7' if not is_dark else '#0284C7'};
                    border-color: #38BDF8;
                }}
            """
            if enabled:
                if is_dark:
                    self.preset_card.setStyleSheet("QFrame.Card { background-color: rgba(22, 25, 33, 0.75); border: 1px solid rgba(56, 189, 248, 0.28); }")
                else:
                    self.preset_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.85); border: 1px solid rgba(2, 132, 199, 0.28); }")
                self.lbl_preset_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {'#FFFFFF' if is_dark else '#0F172A'};")
                self.lbl_preset_saved_time.setStyleSheet(f"font-size: 12px; color: {'#94A3B8' if is_dark else '#64748B'}; font-family: monospace;")
                self.preset_icon.setPixmap(create_preset_capsule_pixmap(28, active=True, is_light=is_light))
                self.cb_keep_awake.setStyleSheet(cb_style)
                self.cb_auto_apply.setStyleSheet(cb_style)
            else:
                if is_dark:
                    self.preset_card.setStyleSheet("QFrame.Card { background-color: rgba(14, 17, 24, 0.5); border: 1px solid rgba(255, 255, 255, 0.03); }")
                else:
                    self.preset_card.setStyleSheet("QFrame.Card { background-color: rgba(255, 255, 255, 0.55); border: 1px solid rgba(0, 0, 0, 0.04); }")
                # 统一未激活状态标题与时间颜色 (黑曜石模式下与上方模块完全一致，统一为 #475569；冰晶白统一为 #94A3B8)
                self.lbl_preset_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {'#475569' if is_dark else '#94A3B8'};")
                self.preset_icon.setPixmap(create_preset_capsule_pixmap(28, active=False, is_light=is_light))
                cb_dim_style = f"""
                    QCheckBox {{
                        color: {'#475569' if is_dark else '#94A3B8'};
                        font-size: 12px;
                        font-weight: 500;
                        spacing: 6px;
                    }}
                    QCheckBox::indicator {{
                        width: 14px;
                        height: 14px;
                        border-radius: 3px;
                        border: 1px solid {'rgba(255, 255, 255, 0.08)' if is_dark else 'rgba(0, 0, 0, 0.10)'};
                        background: {'rgba(0, 0, 0, 0.2)' if is_dark else 'rgba(0, 0, 0, 0.04)'};
                    }}
                    QCheckBox::indicator:checked {{
                        background: {'#1E293B' if is_dark else '#CBD5E1'};
                        border-color: {'#334155' if is_dark else '#94A3B8'};
                    }}
                """
                self.cb_keep_awake.setStyleSheet(cb_dim_style)
                self.cb_auto_apply.setStyleSheet(cb_dim_style)

        # 6. 保存预设与载入预设按钮双模边框与配色 (激活/未激活状态严格协调统一)
        if hasattr(self, "btn_card_save") and hasattr(self, "btn_card_apply"):
            if enabled:
                if is_dark:
                    self.btn_card_save.setStyleSheet("""
                        QPushButton {
                            background: rgba(255, 255, 255, 0.06);
                            color: #E2E8F0;
                            border: 1px solid rgba(255, 255, 255, 0.14);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 500;
                            padding: 3px 14px;
                        }
                        QPushButton:hover {
                            background: rgba(255, 255, 255, 0.14);
                            border-color: rgba(255, 255, 255, 0.30);
                            color: #FFFFFF;
                        }
                        QPushButton:disabled {
                            background: rgba(255, 255, 255, 0.02);
                            border: 1px solid rgba(255, 255, 255, 0.04);
                            color: #475569;
                        }
                    """)
                    self.btn_card_apply.setStyleSheet("""
                        QPushButton {
                            background: rgba(56, 189, 248, 0.10);
                            color: #38BDF8;
                            border: 1px solid rgba(56, 189, 248, 0.30);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 600;
                            padding: 3px 14px;
                        }
                        QPushButton:hover {
                            background: rgba(56, 189, 248, 0.22);
                            border-color: #38BDF8;
                            color: #FFFFFF;
                        }
                        QPushButton:disabled {
                            background: rgba(255, 255, 255, 0.02);
                            border: 1px solid rgba(255, 255, 255, 0.04);
                            color: #475569;
                        }
                    """)
                else:
                    self.btn_card_save.setStyleSheet("""
                        QPushButton {
                            background: rgba(0, 0, 0, 0.05);
                            color: #0F172A;
                            border: 1px solid rgba(0, 0, 0, 0.18);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 500;
                            padding: 3px 14px;
                        }
                        QPushButton:hover {
                            background: rgba(0, 0, 0, 0.09);
                            border-color: rgba(0, 0, 0, 0.35);
                            color: #000000;
                        }
                        QPushButton:disabled {
                            background: rgba(0, 0, 0, 0.02);
                            border: 1px solid rgba(0, 0, 0, 0.06);
                            color: #94A3B8;
                        }
                    """)
                    self.btn_card_apply.setStyleSheet("""
                        QPushButton {
                            background: rgba(2, 132, 199, 0.10);
                            color: #0284C7;
                            border: 1px solid rgba(2, 132, 199, 0.35);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 600;
                            padding: 3px 14px;
                        }
                        QPushButton:hover {
                            background: rgba(2, 132, 199, 0.20);
                            border-color: #0284C7;
                            color: #0369A1;
                        }
                        QPushButton:disabled {
                            background: rgba(0, 0, 0, 0.02);
                            border: 1px solid rgba(0, 0, 0, 0.06);
                            color: #94A3B8;
                        }
                    """)
            else:
                # 未激活状态：按钮低调暗淡，与上方禁用滑条与自适应卡片协调统一
                if is_dark:
                    dim_btn_save = """
                        QPushButton {
                            background: rgba(255, 255, 255, 0.02);
                            color: #475569;
                            border: 1px solid rgba(255, 255, 255, 0.04);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 500;
                            padding: 3px 14px;
                        }
                    """
                    dim_btn_apply = """
                        QPushButton {
                            background: rgba(56, 189, 248, 0.03);
                            color: #475569;
                            border: 1px solid rgba(56, 189, 248, 0.08);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 600;
                            padding: 3px 14px;
                        }
                    """
                else:
                    dim_btn_save = """
                        QPushButton {
                            background: rgba(0, 0, 0, 0.02);
                            color: #94A3B8;
                            border: 1px solid rgba(0, 0, 0, 0.06);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 500;
                            padding: 3px 14px;
                        }
                    """
                    dim_btn_apply = """
                        QPushButton {
                            background: rgba(2, 132, 199, 0.03);
                            color: #94A3B8;
                            border: 1px solid rgba(2, 132, 199, 0.08);
                            border-radius: 6px;
                            font-size: 12px;
                            font-weight: 600;
                            padding: 3px 14px;
                        }
                    """
                self.btn_card_save.setStyleSheet(dim_btn_save)
                self.btn_card_apply.setStyleSheet(dim_btn_apply)

        # 统一刷新预设详情状态文字颜色 (连接时高亮活力色，未连接时全局统一变灰)
        self._update_preset_details_label(force_connected=enabled)

    def _apply_disconnected_state(self):
        """置入未连接缺省/清空态"""
        self._set_controls_enabled(False)

        # 若当前位于演播室页面，平滑退回主控制中心
        if hasattr(self, "stacked_widget") and self.stacked_widget.currentIndex() == 1:
            self._switch_to_control_center()
        if hasattr(self, "page_studio"):
            self.page_studio.update_speaker_state(self.ble.state)

        # 默认关闭壁纸自适应跟随服务
        if self.sync.is_enabled:
            self.sync.set_enabled(False)
        self.btn_sync_toggle.setText("自适应跟随: 关闭")
        self.btn_sync_toggle.setProperty("class", "")
        self.btn_sync_toggle.style().unpolish(self.btn_sync_toggle)
        self.btn_sync_toggle.style().polish(self.btn_sync_toggle)

        # 取消所有待发送的防抖指令定时器
        self._color_timer.stop()
        self._bri_timer.stop()
        self._volume_timer.stop()
        self._pending_color = None
        self._pending_bri = None
        self._pending_volume = None

        # 取消所有主题卡片的激活绽放动效
        self._set_active_theme_ui(None, animate=False)

        # 左侧光穹与描述清空/缺省
        self.lbl_dome_theme.setText("未连接音箱")
        self.lbl_dome_theme.setStyleSheet("font-size: 16px; font-weight: 700; color: #64748B;")
        self.lbl_dome_detail.setText("等待设备连接 · 动效已静止")
        self.lbl_dome_detail.setStyleSheet("font-size: 11px; color: #475569; font-family: Consolas, monospace;")
        self.btn_toggle_light.setText("灯光控制 (未连接)")

        # 滑块全部归零，标签显示缺省横杠
        self._updating_from_state = True
        try:
            self.slider_color.setValue(0)
            self.slider_bri.setValue(0)
            self.slider_volume.setValue(0)
        finally:
            self._updating_from_state = False

        self.lbl_vol_val.setText("--")
        self.lbl_vol_val.setStyleSheet("font-size: 11px; font-weight: 600; color: #475569; font-family: monospace;")
        self.lbl_color_val.setText("--")
        self.lbl_color_val.setStyleSheet("color: #475569; font-weight: 600; font-family: monospace;")
        self.lbl_bri_val.setText("--")
        self.lbl_bri_val.setStyleSheet("color: #475569; font-weight: 600; font-family: monospace;")

        # 更新卡片与标题文字暗淡样式
        self._update_dimmed_styles(enabled=False)
        self._update_speed_buttons_ui(2)

    def _apply_connected_state(self, state: SpeakerState):
        """置入已连接在线激活态"""
        self._set_controls_enabled(True)
        self.lbl_dome_theme.setStyleSheet("font-size: 16px; font-weight: 700; color: #FFFFFF;")
        self.lbl_dome_detail.setStyleSheet("font-size: 11px; color: #94A3B8; font-family: Consolas, monospace;")

        # 刷新所有组件的高亮样式
        self._update_dimmed_styles(enabled=True)

        # 更新主题指示与光穹主题
        if state.theme_name:
            self._set_active_theme_ui(state.theme_name, animate=False)
            self.lbl_dome_theme.setText(state.theme_cn or "极光幻境")
            col_v = state.theme_color if state.theme_color is not None else (self.slider_color.value() if self.slider_color.isEnabled() else 50)
            self.dome_widget.set_theme(state.theme_name, col_v)

        # 恢复滑块位置并同步数值标签 (防抖防抽搐：若正在拖拽则保留用户操作)
        self._updating_from_state = True
        try:
            col = state.theme_color if state.theme_color is not None else 50
            bri = state.brightness if state.brightness is not None else 80
            vol = state.volume if state.volume is not None else 25

            if not self.slider_color.isSliderDown():
                self.slider_color.setValue(col)
                self.lbl_color_val.setText(str(col))
                self.lbl_color_val.setStyleSheet("color: #06B6D4; font-weight: 600; font-family: monospace;")

            if not self.slider_bri.isSliderDown():
                self.slider_bri.setValue(bri)
                self.lbl_bri_val.setText(f"{bri}%")
                self.lbl_bri_val.setStyleSheet("color: #06B6D4; font-weight: 600; font-family: monospace;")

            if not self.slider_volume.isSliderDown():
                self.slider_volume.setValue(vol)
                self.lbl_vol_val.setText(f"{vol}%")
                self.lbl_vol_val.setStyleSheet("font-size: 11px; font-weight: 600; color: #06B6D4; font-family: monospace;")

            spd = state.speed if state.speed is not None else 2
            self.dome_widget.set_speed(spd)
            self._update_speed_buttons_ui(spd)
        finally:
            self._updating_from_state = False

        if hasattr(self, "page_studio"):
            self.page_studio.update_speaker_state(state)

        # 首次连接时若勾选了启动自动应用预设，则自动触发应用预设
        if not self._has_auto_applied_preset:
            self._has_auto_applied_preset = True
            if self.preset_mgr.current_preset.auto_apply_on_startup:
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(self._do_apply_preset(self.preset_mgr.current_preset))
                except RuntimeError:
                    pass

    def _on_color_slider_changed(self, val: int):
        self.lbl_color_val.setText(str(val))
        self.dome_widget.set_color_value(val)
        if hasattr(self, "page_studio") and hasattr(self.page_studio, "visualizer_dome"):
            self.page_studio.visualizer_dome.set_color_value(val)
        if not self._updating_from_state:
            is_conn = (getattr(self.ble, "is_connected", False) or getattr(self.ble.state, "connected", False) or self.slider_color.isEnabled())
            if hasattr(self, "lbl_dome_detail") and getattr(self, "ble", None) and is_conn and self.ble.state.theme_name:
                self.lbl_dome_detail.setText(f"{self.ble.state.theme_name.upper()} · 色彩值 {val} · 动效流畅")
            self._pending_color = val
            if not self._color_timer.isActive():
                self._color_timer.start()

    def _on_color_slider_released(self):
        val = self.slider_color.value()
        self._pending_color = val
        self._color_timer.stop()
        self._flush_color_cmd()

    def _flush_color_cmd(self):
        if self._pending_color is not None:
            curr_theme = self.ble.state.theme_name or "aurora"
            val = self._pending_color
            self._pending_color = None
            asyncio.create_task(self.ble.set_color(curr_theme, val))

    def _on_bri_slider_changed(self, val: int):
        self.lbl_bri_val.setText(f"{val}%")
        self.dome_widget.set_brightness(val)
        if not self._updating_from_state:
            self._pending_bri = val
            if not self._bri_timer.isActive():
                self._bri_timer.start()

    def _on_bri_slider_released(self):
        val = self.slider_bri.value()
        self._pending_bri = val
        self._bri_timer.stop()
        self._flush_bri_cmd()

    def _flush_bri_cmd(self):
        if self._pending_bri is not None:
            val = self._pending_bri
            self._pending_bri = None
            asyncio.create_task(self.ble.set_brightness(val))

    def _update_speed_buttons_ui(self, speed_val: int | str):
        lvl = 2
        if isinstance(speed_val, str):
            lvl = {"low": 1, "medium": 2, "high": 3}.get(speed_val.lower(), 2)
        elif isinstance(speed_val, int):
            lvl = speed_val

        self.btn_spd_low.setProperty("class", "Primary" if lvl == 1 else "")
        self.btn_spd_med.setProperty("class", "Primary" if lvl == 2 else "")
        self.btn_spd_high.setProperty("class", "Primary" if lvl == 3 else "")
        for b in [self.btn_spd_low, self.btn_spd_med, self.btn_spd_high]:
            b.style().unpolish(b)
            b.style().polish(b)

    def _on_speed_changed(self, spd_str: str):
        self.dome_widget.set_speed(spd_str)
        self._update_speed_buttons_ui(spd_str)
        asyncio.create_task(self.ble.set_speed(spd_str))

    def _on_volume_slider_changed(self, val: int):
        self.lbl_vol_val.setText(f"{val}%")
        if not self._updating_from_state:
            self._pending_volume = val
            if not self._volume_timer.isActive():
                self._volume_timer.start()

    def _on_volume_slider_released(self):
        val = self.slider_volume.value()
        self._pending_volume = val
        self._volume_timer.stop()
        self._flush_volume_cmd()

    def _flush_volume_cmd(self):
        if self._pending_volume is not None:
            val = self._pending_volume
            self._pending_volume = None
            asyncio.create_task(self.ble.set_volume(val))

    def _on_sync_toggle_clicked(self):
        if not self.ble.is_connected and not self.btn_sync_toggle.isEnabled():
            return
        new_state = not self.sync.is_enabled
        self.sync.set_enabled(new_state)
        if new_state:
            asyncio.create_task(self.sync.trigger_once(force=True))

    def _on_zone_combo_changed(self, index: int):
        if not self.ble.is_connected and not self.combo_zone.isEnabled():
            return
        zone_val = self.combo_zone.currentData()
        if zone_val:
            self.sync.set_zone(zone_val)
            # 未开启自适应跟随时 force=False，仅刷新界面色卡预览，绝不主动干扰音箱硬件
            asyncio.create_task(self.sync.trigger_once(force=False))

    # ---------------- 信号与状态分发 ----------------

    def _on_ble_state_change(self, state: SpeakerState):
        self.signals.state_updated.emit(state)

    def _on_ble_conn_change(self, is_connected: bool):
        self.signals.connection_updated.emit(is_connected)

    def _on_sync_update(self, result: MappingResult):
        self.signals.sync_updated.emit(result)

    def _on_sync_status_change(self, is_enabled: bool):
        self.signals.sync_status_updated.emit(is_enabled)

    def _on_sync_status_gui(self, is_enabled: bool):
        if is_enabled:
            self.btn_sync_toggle.setText("自适应跟随: 开启")
            self.btn_sync_toggle.setProperty("class", "Primary")
        else:
            self.btn_sync_toggle.setText("自适应跟随: 关闭")
            self.btn_sync_toggle.setProperty("class", "")
        self.btn_sync_toggle.style().unpolish(self.btn_sync_toggle)
        self.btn_sync_toggle.style().polish(self.btn_sync_toggle)

    def _on_connection_updated_gui(self, is_connected: bool):
        if is_connected:
            self.status_dot.setStyleSheet("border-radius: 5px; background-color: #10B981; box-shadow: 0 0 8px #10b981;")
            self.conn_badge.setText(f"已连接 ({self.ble.state.device_address or 'BLE'})")
            self.conn_badge.setStyleSheet("background-color: rgba(16,185,129,0.15); color: #34D399; font-size: 11px; padding: 2px 8px; border-radius: 4px;")
            self.btn_connect.setText("断开连接")
            self._apply_connected_state(self.ble.state)
            self._on_state_updated_gui(self.ble.state)
        else:
            self.status_dot.setStyleSheet("border-radius: 5px; background-color: #64748B;")
            self.conn_badge.setText("未连接")
            self.conn_badge.setStyleSheet("background-color: rgba(255,255,255,0.08); color: #94A3B8; font-size: 11px; padding: 2px 8px; border-radius: 4px;")
            self.btn_connect.setText("连接音箱")
            self._apply_disconnected_state()

    def _on_state_updated_gui(self, state: SpeakerState):
        self._updating_from_state = True
        try:
            # 状态更新若明确指示连接状态，自动同步激活/休眠
            if state.connected:
                if not self.slider_color.isEnabled():
                    self._apply_connected_state(state)
            elif state.connected is False:
                if self.slider_color.isEnabled():
                    self._apply_disconnected_state()
                return

            # 更新左侧光穹组件
            if state.light_on is not None:
                self.dome_widget.set_light(state.light_on)
                self.btn_toggle_light.setText("关灯 (当前: 开)" if state.light_on else "开灯 (当前: 关)")

            if state.theme_name:
                cur_color = state.theme_color if state.theme_color is not None else 50
                self.dome_widget.set_theme(state.theme_name, cur_color)
                self.lbl_dome_theme.setText(state.theme_cn or "极光幻境")
                self.lbl_dome_detail.setText(f"{state.theme_name.upper()} · 色彩值 {cur_color} · 动效流畅")

                # 更新卡片高亮选中态与微晶光晕绽放动画
                self._set_active_theme_ui(state.theme_name, animate=True)

            # 核心防抖防抽搐保护：若用户正在按住拖拽滑块 (isSliderDown)，严禁被后台状态或回查通知强行拉扯
            if state.brightness is not None:
                if not self.slider_bri.isSliderDown():
                    self.slider_bri.setValue(state.brightness)
                    self.lbl_bri_val.setText(f"{state.brightness}%")
                    self.dome_widget.set_brightness(state.brightness)

            if state.theme_color is not None:
                if not self.slider_color.isSliderDown():
                    self.slider_color.setValue(state.theme_color)
                    self.lbl_color_val.setText(str(state.theme_color))
                    self.dome_widget.set_color_value(state.theme_color)

            if state.volume is not None:
                if not self.slider_volume.isSliderDown():
                    self.slider_volume.setValue(state.volume)
                    self.lbl_vol_val.setText(f"{state.volume}%")

            if state.speed is not None:
                self.dome_widget.set_speed(state.speed)
                self._update_speed_buttons_ui(state.speed)

        finally:
            self._updating_from_state = False

        if hasattr(self, "page_studio"):
            self.page_studio.update_speaker_state(state)

    def _on_sync_updated_gui(self, result: MappingResult):
        self.color_swatch.setStyleSheet(
            f"background-color: {result.hex_color}; border-radius: 4px; border: 1px solid rgba(255,255,255,0.3);"
        )
        self.lbl_sync_hex.setText(result.hex_color)

    def showEvent(self, event):
        super().showEvent(event)
        apply_windows_frameless_effects(self, is_dark=getattr(self, "_is_dark_theme", True))
        if hasattr(self, "page_studio") and hasattr(self, "stacked_widget") and self.stacked_widget.currentIndex() == 1:
            self.page_studio.start_studio()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "page_studio") and hasattr(self, "stacked_widget") and self.stacked_widget.currentIndex() == 1:
            self.page_studio.stop_studio()

    def _on_theme_menu_about_to_show(self):
        """弹出主题菜单前更新勾选状态与明暗对比度 QSS"""
        cur_mode = getattr(self.preset_mgr.current_preset, "ui_theme_mode", "system")
        if hasattr(self, "act_theme_system"):
            self.act_theme_system.setChecked(cur_mode == "system")
            self.act_theme_dark.setChecked(cur_mode == "dark")
            self.act_theme_light.setChecked(cur_mode == "light")

        is_dark = getattr(self, "_is_dark_theme", True)
        if hasattr(self, "theme_menu"):
            if is_dark:
                self.theme_menu.setStyleSheet("""
                    QMenu {
                        background-color: #161B26;
                        border: 1px solid rgba(255, 255, 255, 0.18);
                        border-radius: 8px;
                        padding: 6px;
                    }
                    QMenu::item {
                        background: transparent;
                        color: #F8FAFC;
                        font-size: 13px;
                        font-weight: 500;
                        padding: 7px 24px 7px 18px;
                        border-radius: 5px;
                    }
                    QMenu::item:selected {
                        background-color: rgba(56, 189, 248, 0.20);
                        color: #38BDF8;
                    }
                """)
            else:
                self.theme_menu.setStyleSheet("""
                    QMenu {
                        background-color: #FFFFFF;
                        border: 1px solid rgba(0, 0, 0, 0.16);
                        border-radius: 8px;
                        padding: 6px;
                    }
                    QMenu::item {
                        background: transparent;
                        color: #0F172A;
                        font-size: 13px;
                        font-weight: 500;
                        padding: 7px 24px 7px 18px;
                        border-radius: 5px;
                    }
                    QMenu::item:selected {
                        background-color: rgba(2, 132, 199, 0.12);
                        color: #0284C7;
                    }
                """)

    def _show_theme_popup_menu(self):
        """弹出高级简约主题切换菜单 (跟随系统 / 黑曜石 / 冰晶白)"""
        if not hasattr(self, "theme_menu") or not hasattr(self, "btn_theme"):
            return
        self._on_theme_menu_about_to_show()
        menu_w = max(130, self.theme_menu.sizeHint().width())
        btn_pos = self.btn_theme.mapToGlobal(QPoint(self.btn_theme.width() - menu_w, self.btn_theme.height() + 4))
        self.theme_menu.popup(btn_pos)

    def _set_theme_mode(self, mode: str):
        """设置当前 UI 主题模式并持久化"""
        self.preset_mgr.update_ui_theme_mode(mode)
        self._apply_ui_theme(mode)

    def _on_system_color_scheme_changed(self):
        """Windows 系统全局深浅色模式切换时响应"""
        cur_mode = getattr(self.preset_mgr.current_preset, "ui_theme_mode", "system")
        if cur_mode == "system":
            self._apply_ui_theme("system")

    def _apply_ui_theme(self, mode: str):
        """应用 UI 界面主题 (黑曜石 / 冰晶白 / 跟随系统)"""
        if mode == "system":
            is_dark = is_system_in_dark_mode()
        elif mode == "light":
            is_dark = False
        else:
            is_dark = True

        self._is_dark_theme = is_dark
        is_light = not is_dark

        # 1. 切换窗口整体 QSS
        self.setStyleSheet(DARK_ACRYLIC_STYLESHEET if is_dark else LIGHT_CRYSTAL_STYLESHEET)

        # 2. 更新 Windows 10/11 原生 DWM 框架模式
        apply_windows_frameless_effects(self, is_dark=is_dark)

        # 3. 更新 6 张官方主题卡片内部颜色与文字
        if hasattr(self, "theme_buttons"):
            for btn in self.theme_buttons.values():
                if hasattr(btn, "set_light_theme"):
                    btn.set_light_theme(is_light)

        # 4. 更新顶部标题栏文字与图标质感
        t_primary = "#FFFFFF" if is_dark else "#0F172A"
        t_title = "#E2E8F0" if is_dark else "#0F172A"
        t_sec = "#94A3B8" if is_dark else "#475569"

        if hasattr(self, "lbl_main_title"):
            self.lbl_main_title.setStyleSheet(f"font-weight: 700; font-size: 14px; letter-spacing: 1.5px; color: {t_title};")
        if hasattr(self, "btn_theme"):
            self.btn_theme.setIcon(create_theme_icon(18, is_dark=is_dark))
            self.btn_theme.setStyleSheet(f"""
                QPushButton {{
                    background: {'rgba(255, 255, 255, 0.08)' if is_dark else 'rgba(0, 0, 0, 0.05)'};
                    border: 1px solid {'rgba(255, 255, 255, 0.12)' if is_dark else 'rgba(0, 0, 0, 0.12)'};
                    border-radius: 6px;
                    padding: 0px;
                }}
                QPushButton:hover {{
                    background: {'rgba(56, 189, 248, 0.20)' if is_dark else 'rgba(2, 132, 199, 0.15)'};
                    border-color: {'#38BDF8' if is_dark else '#0284C7'};
                }}
                QPushButton::menu-indicator {{
                    image: none;
                    width: 0px;
                }}
            """)
        if hasattr(self, "btn_min"):
            self.btn_min.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {t_sec};
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: {'rgba(255, 255, 255, 0.1)' if is_dark else 'rgba(0, 0, 0, 0.08)'};
                    color: {t_primary};
                }}
            """)
        if hasattr(self, "btn_max"):
            self.btn_max.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {t_sec};
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: {'rgba(255, 255, 255, 0.1)' if is_dark else 'rgba(0, 0, 0, 0.08)'};
                    color: {t_primary};
                }}
            """)

        # 5. 更新控制卡片文字与微晶图标
        if hasattr(self, "lbl_dome_theme"):
            self.lbl_dome_theme.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {t_primary};")
        if hasattr(self, "lbl_color_title"):
            self.lbl_color_title.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {t_primary};")
        if hasattr(self, "lbl_bri_title"):
            self.lbl_bri_title.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {t_primary};")
        if hasattr(self, "lbl_spd_title"):
            self.lbl_spd_title.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {t_primary};")
        if hasattr(self, "lbl_sync_title"):
            self.lbl_sync_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {t_primary};")
        if hasattr(self, "lbl_preset_title"):
            self.lbl_preset_title.setStyleSheet(f"font-size: 14px; font-weight: 600; color: {t_primary};")

        # 核心：更新左侧动态光穹底色 (黑曜石 / 冰晶白)
        if hasattr(self, "dome_widget") and hasattr(self.dome_widget, "set_ui_theme"):
            self.dome_widget.set_ui_theme(is_dark)

        # 核心：彻底刷新各个卡片、滑块与勾选框的明暗视觉 (解决切换黑曜石时卡片变白、文字过淡问题)
        is_conn = getattr(self.ble, "is_connected", False)
        self._update_dimmed_styles(is_conn)
        self._update_preset_details_label()

        if hasattr(self, "preset_icon"):
            self.preset_icon.setPixmap(create_preset_capsule_pixmap(28, active=is_conn, is_light=is_light))
        if hasattr(self, "sync_icon"):
            is_sync_on = getattr(self.sync, "is_enabled", False)
            self.sync_icon.setPixmap(create_ambient_prism_pixmap(28, active=is_sync_on, is_light=is_light))

        # 6. 同步至演播室页面
        if hasattr(self, "page_studio") and hasattr(self.page_studio, "set_ui_theme"):
            self.page_studio.set_ui_theme(is_dark)

        self.update()

    def _toggle_maximize(self):
        """切换最大化 / 还原窗口状态"""
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            is_max = self.isMaximized()
            if hasattr(self, "btn_max"):
                self.btn_max.setText("❐" if is_max else "☐")
                self.btn_max.setToolTip("向下还原" if is_max else "最大化")
            if hasattr(self, "page_studio") and hasattr(self.page_studio, "btn_max"):
                self.page_studio.btn_max.setText("❐" if is_max else "☐")
                self.page_studio.btn_max.setToolTip("向下还原" if is_max else "最大化")
        super().changeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_ui_proportions()

    def _update_ui_proportions(self):
        """根据当前窗口尺寸动态等比例伸缩核心 UI 视觉组件 (演播室反应式声学光穹等)"""
        scale = max(1.0, min(2.0, self.width() / float(DEFAULT_WINDOW_WIDTH)))

        # 1. 动态自适应水晶光穹渲染高度 (加 2px 阈值防抖，杜绝微抖动触发冗余重排)
        if hasattr(self, "dome_widget"):
            dome_h = int(275 * scale)
            if abs(self.dome_widget.height() - dome_h) >= 2:
                self.dome_widget.setFixedHeight(dome_h)

        # 2. 演播室反应式声学光穹长宽等比动态伸缩
        if hasattr(self, "page_studio") and hasattr(self.page_studio, "update_scale"):
            self.page_studio.update_scale(scale)

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                msg = wintypes.MSG.from_address(message.__int__())

                # 1. WM_ERASEBKGND (0x0014): 阻止 Windows 默认背景画刷清空客户区，消除缩小时白闪
                if msg.message == 0x0014:
                    return True, 1

                # 2. WM_WINDOWPOSCHANGING (0x0046): 注入 SWP_NOCOPYBITS，彻底消除 Windows 缩小时强制 BitBlt 复制旧位图引发的帧冲突与剧烈忽闪
                elif msg.message == 0x0046:
                    try:
                        winpos = WINDOWPOS.from_address(msg.lParam)
                        winpos.flags |= 0x0100  # SWP_NOCOPYBITS
                    except Exception:
                        pass

                # 3. WM_NCCALCSIZE (0x0083): 强制通知系统重新计算绘制客户区，禁止残留位图拼接
                elif msg.message == 0x0083:
                    if msg.wParam:
                        return True, 0x0300  # WVR_REDRAW

                # 4. WM_NCHITTEST (0x0084): 8px 边缘碰撞检测，启用 Windows 系统级丝滑调整边框
                elif msg.message == 0x0084:
                    if not self.isMaximized():
                        x = ctypes.c_short(msg.lParam & 0xFFFF).value
                        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                        r = RECT()
                        ctypes.windll.user32.GetWindowRect(int(self.winId()), ctypes.byref(r))
                        m = 8  # 边缘吸附判定像素半径

                        left = x < r.left + m
                        right = x > r.right - m
                        top = y < r.top + m
                        bottom = y > r.bottom - m

                        # 四角判定 (优先)
                        if top and left:
                            return True, 13  # HTTOPLEFT
                        if top and right:
                            return True, 14  # HTTOPRIGHT
                        if bottom and left:
                            return True, 16  # HTBOTTOMLEFT
                        if bottom and right:
                            return True, 17  # HTBOTTOMRIGHT

                        # 四边判定
                        if left:
                            return True, 10  # HTLEFT
                        if right:
                            return True, 11  # HTRIGHT
                        if top:
                            return True, 12  # HTTOP
                        if bottom:
                            return True, 15  # HTBOTTOM

                # 5. WM_SIZING (0x0214): 拖拽边缘或四角时强制锁定 1080:780 等比例与黄金尺寸范围
                elif msg.message == 0x0214:
                    rect = RECT.from_address(msg.lParam)
                    edge = msg.wParam
                    ratio = WINDOW_ASPECT_RATIO
                    min_w, max_w = MIN_WINDOW_WIDTH, MAX_WINDOW_WIDTH
                    min_h, max_h = MIN_WINDOW_HEIGHT, MAX_WINDOW_HEIGHT

                    w = rect.right - rect.left
                    h = rect.bottom - rect.top

                    # WMSZ_LEFT = 1, WMSZ_RIGHT = 2, WMSZ_TOP = 3, WMSZ_TOPLEFT = 4
                    # WMSZ_TOPRIGHT = 5, WMSZ_BOTTOM = 6, WMSZ_BOTTOMLEFT = 7, WMSZ_BOTTOMRIGHT = 8
                    if edge in (1, 2):  # 左右边缘单向拉伸
                        target_w = max(min_w, min(max_w, w))
                        target_h = int(target_w / ratio)
                        if edge == 1:
                            rect.left = rect.right - target_w
                        else:
                            rect.right = rect.left + target_w
                        rect.bottom = rect.top + target_h
                    elif edge in (3, 6):  # 上下边缘单向拉伸
                        target_h = max(min_h, min(max_h, h))
                        target_w = int(target_h * ratio)
                        if edge == 3:
                            rect.top = rect.bottom - target_h
                        else:
                            rect.bottom = rect.top + target_h
                        rect.right = rect.left + target_w
                    elif edge in (4, 5, 7, 8):  # 四角拖拽：基于宽度单调驱动高度，杜绝多轴反复残差竞态跳动
                        target_w = max(min_w, min(max_w, w))
                        target_h = int(target_w / ratio)

                        if edge in (4, 7):
                            rect.left = rect.right - target_w
                        else:
                            rect.right = rect.left + target_w

                        if edge in (4, 5):
                            rect.top = rect.bottom - target_h
                        else:
                            rect.bottom = rect.top + target_h

                    return True, 1
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 60:
            self._toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # 顶部 60px 范围允许直接拖拽窗口
            if event.position().y() <= 60:
                handle = self.windowHandle()
                if handle and hasattr(handle, "startSystemMove"):
                    handle.startSystemMove()
                else:
                    self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and getattr(self, "_drag_pos", None) is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event):
        """点击 X 号拦截为最小化到托盘静默运行"""
        if hasattr(self, "page_studio"):
            self.page_studio.stop_studio()
        event.ignore()
        self.hide()
