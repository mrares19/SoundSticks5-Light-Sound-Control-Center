#!/usr/bin/env python3
"""SoundSticks 5 高级矢量声学媒体播控组件 (Vector Media Transport Controls)

特点：
1. 100% 矢量绘制：杜绝系统 Emoji 粗糙蓝底白标方块，高保真还原黑曜微晶玻璃质感；
2. 动态形变过渡动效 (Morphing Transition Animation)：
   - 暂停态 (Play 符号 ▶) 与 播放态 (Pause 符号 ❚ ❚) 之间毫秒级平滑形变过渡；
3. 悬停微光呼吸光晕 (Micro-crystal Glow Bloom)；
4. 完美支持高分屏与 DPI 缩放，任何分辨率下零锯齿、零模糊。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QPushButton, QWidget


class MediaPlayPauseButton(QPushButton):
    """具有动态矢量形变过渡动效的黑曜微晶播放/暂停大按键"""

    def __init__(self, size: int = 58, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.btn_size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none; outline: none;")

        self._is_playing = False
        self._morph_progress = 0.0  # 0.0 = Paused (Play ▶), 1.0 = Playing (Pause ❚❚)
        self._is_hovered = False
        self._is_light = False

        self._anim = QPropertyAnimation(self, b"morph_progress")
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)

    def set_light_theme(self, is_light: bool):
        """切换高定黑曜石 / 冰晶白双模质感"""
        if self._is_light != is_light:
            self._is_light = is_light
            self.update()

    def get_morph_progress(self) -> float:
        return self._morph_progress

    def set_morph_progress(self, val: float):
        self._morph_progress = val
        self.update()

    morph_progress = Property(float, get_morph_progress, set_morph_progress)

    def set_playing(self, playing: bool, animate: bool = True):
        """设置播放/暂停状态并触发平滑形变"""
        self._is_playing = playing
        target = 1.0 if playing else 0.0

        if not animate:
            self._anim.stop()
            self._morph_progress = target
            self.update()
            return

        if self._anim.state() == QPropertyAnimation.Running:
            self._anim.stop()

        if abs(self._morph_progress - target) < 0.01:
            return

        self._anim.setStartValue(self._morph_progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def is_playing(self) -> bool:
        return self._is_playing

    def enterEvent(self, event):
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0
        r = min(w, h) / 2.0 - 2.5

        # 1. 悬停外围柔光辉光
        if self._is_hovered:
            glow_grad = QRadialGradient(cx, cy, r + 4.0)
            glow_color = QColor(2, 132, 199) if self._is_light else QColor(56, 189, 248)
            glow_grad.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 55))
            glow_grad.setColorAt(0.7, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 20))
            glow_grad.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
            painter.setBrush(glow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), r + 4.0, r + 4.0)

        # 2. 微晶玻璃底座 (黑曜石 / 冰晶白双模)
        bg_grad = QRadialGradient(cx, cy - 2.0, r)
        if self._is_light:
            if self._is_hovered:
                bg_grad.setColorAt(0.0, QColor("#FFFFFF"))
                bg_grad.setColorAt(0.8, QColor("#E0F2FE"))
                bg_grad.setColorAt(1.0, QColor("#BAE6FD"))
                border_pen = QPen(QColor("#0284C7"), 1.4)
            else:
                bg_grad.setColorAt(0.0, QColor("#FFFFFF"))
                bg_grad.setColorAt(0.8, QColor("#F1F5F9"))
                bg_grad.setColorAt(1.0, QColor("#E2E8F0"))
                border_pen = QPen(QColor(0, 0, 0, 32), 1.2)
        else:
            if self._is_hovered:
                bg_grad.setColorAt(0.0, QColor("#1E293B"))
                bg_grad.setColorAt(0.8, QColor("#0F172A"))
                bg_grad.setColorAt(1.0, QColor("#090D16"))
                border_pen = QPen(QColor("#38BDF8"), 1.4)
            else:
                bg_grad.setColorAt(0.0, QColor("#182030"))
                bg_grad.setColorAt(0.8, QColor("#0C1019"))
                bg_grad.setColorAt(1.0, QColor("#070A0F"))
                border_pen = QPen(QColor(255, 255, 255, 32), 1.2)

        painter.setBrush(bg_grad)
        painter.setPen(border_pen)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # 3. 动态形变过渡矢量图标 (Play ▶ <-> Pause ❚❚)
        p = self._morph_progress  # 0.0 -> Play, 1.0 -> Pause
        if self._is_light:
            icon_color = QColor("#0284C7" if self._is_hovered else "#0F172A")
        else:
            icon_color = QColor("#FFFFFF" if self._is_hovered else "#F1F5F9")

        # 3.1 绘制 Play 符号 ▶ (p = 0 时完全显现，随着 p 增大逐渐缩放并淡出)
        if p < 0.98:
            painter.save()
            painter.translate(cx, cy)
            play_scale = 1.0 - 0.25 * p
            painter.scale(play_scale, play_scale)
            painter.rotate(-40.0 * p)

            c_play = QColor(icon_color)
            c_play.setAlpha(int(255 * (1.0 - p) ** 1.2))
            painter.setBrush(c_play)
            painter.setPen(Qt.NoPen)

            path_play = QPainterPath()
            # 略微右偏以对齐视觉几何中心
            path_play.moveTo(-4.5, -9.0)
            path_play.lineTo(8.5, 0.0)
            path_play.lineTo(-4.5, 9.0)
            path_play.closeSubpath()
            painter.drawPath(path_play)
            painter.restore()

        # 3.2 绘制 Pause 符号 ❚❚ (p = 1 时完全显现，随着 p 减小逐渐缩放并淡出)
        if p > 0.02:
            painter.save()
            painter.translate(cx, cy)
            pause_scale = 0.75 + 0.25 * p
            painter.scale(pause_scale, pause_scale)
            painter.rotate(40.0 * (1.0 - p))

            c_pause = QColor(icon_color)
            c_pause.setAlpha(int(255 * (p ** 1.2)))
            painter.setBrush(c_pause)
            painter.setPen(Qt.NoPen)

            bar_w = 4.5
            bar_h = 17.0
            gap = 6.0
            x_left = -(gap / 2.0 + bar_w)
            x_right = gap / 2.0
            y_top = -bar_h / 2.0

            painter.drawRoundedRect(QRectF(x_left, y_top, bar_w, bar_h), 1.8, 1.8)
            painter.drawRoundedRect(QRectF(x_right, y_top, bar_w, bar_h), 1.8, 1.8)
            painter.restore()

        painter.end()


class MediaTrackButton(QPushButton):
    """纯矢量绘制的高定磨砂微晶切歌按键 (上一首 / 下一首)"""

    def __init__(self, direction: str = "prev", size: int = 46, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.direction = direction.lower()  # "prev" 或 "next"
        self.btn_size = size
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none; outline: none;")
        self._is_hovered = False
        self._is_light = False

    def set_light_theme(self, is_light: bool):
        """切换高定黑曜石 / 冰晶白双模质感"""
        if self._is_light != is_light:
            self._is_light = is_light
            self.update()

    def enterEvent(self, event):
        self._is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0
        r = min(w, h) / 2.0 - 2.0

        # 1. 悬停微光
        if self._is_hovered:
            glow_grad = QRadialGradient(cx, cy, r + 3.0)
            glow_color = QColor(2, 132, 199) if self._is_light else QColor(56, 189, 248)
            glow_grad.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 45))
            glow_grad.setColorAt(0.7, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 15))
            glow_grad.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
            painter.setBrush(glow_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), r + 3.0, r + 3.0)

        # 2. 底座背景 (黑曜石 / 冰晶白双模)
        bg_grad = QRadialGradient(cx, cy, r)
        if self._is_light:
            if self._is_hovered:
                bg_grad.setColorAt(0.0, QColor("#FFFFFF"))
                bg_grad.setColorAt(0.8, QColor("#E0F2FE"))
                bg_grad.setColorAt(1.0, QColor("#BAE6FD"))
                border_pen = QPen(QColor("#0284C7"), 1.3)
            else:
                bg_grad.setColorAt(0.0, QColor("#FFFFFF"))
                bg_grad.setColorAt(0.8, QColor("#F1F5F9"))
                bg_grad.setColorAt(1.0, QColor("#E2E8F0"))
                border_pen = QPen(QColor(0, 0, 0, 30), 1.0)
        else:
            if self._is_hovered:
                bg_grad.setColorAt(0.0, QColor("#1E293B"))
                bg_grad.setColorAt(1.0, QColor("#0F172A"))
                border_pen = QPen(QColor("#38BDF8"), 1.2)
            else:
                bg_grad.setColorAt(0.0, QColor("#141A26"))
                bg_grad.setColorAt(1.0, QColor("#090C12"))
                border_pen = QPen(QColor(255, 255, 255, 25), 1.0)

        painter.setBrush(bg_grad)
        painter.setPen(border_pen)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # 3. 矢量绘制切歌符号
        if self._is_light:
            icon_color = QColor("#0284C7" if self._is_hovered else "#0F172A")
        else:
            icon_color = QColor("#FFFFFF" if self._is_hovered else "#CBD5E1")
        painter.setBrush(icon_color)
        painter.setPen(Qt.NoPen)

        bar_w = 2.4
        bar_h = 13.0

        if self.direction == "prev":
            # 左侧垂直线 |
            painter.drawRoundedRect(QRectF(cx - 7.5, cy - bar_h / 2.0, bar_w, bar_h), 1.0, 1.0)
            # 向左三角形 ◀
            path = QPainterPath()
            path.moveTo(cx + 6.5, cy - 6.5)
            path.lineTo(cx - 4.5, cy)
            path.lineTo(cx + 6.5, cy + 6.5)
            path.closeSubpath()
            painter.drawPath(path)
        else:
            # 向右三角形 ▶
            path = QPainterPath()
            path.moveTo(cx - 6.5, cy - 6.5)
            path.lineTo(cx + 4.5, cy)
            path.lineTo(cx - 6.5, cy + 6.5)
            path.closeSubpath()
            painter.drawPath(path)
            # 右侧垂直线 |
            painter.drawRoundedRect(QRectF(cx + 5.5, cy - bar_h / 2.0, bar_w, bar_h), 1.0, 1.0)

        painter.end()
