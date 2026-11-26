#!/usr/bin/env python3
"""SoundSticks 5 黑色水晶光穹 QPainter 动态渲染组件 (Digital Twin Live Dome)

基于 PySide6 硬件加速 QPainter 绘制，支持 60fps 专属动效：
- 碧波荡漾：同心向外扩散的双重水波涟漪
- 极光幻境：加宽、飘渺流动的多重羽化极光绸带 (Aurora Ribbons)
- 雪夜炉火：跳跃与呼吸感的温红暖焰余烬
- 落英缤纷：轻盈回旋的落樱紫粉光斑
- 旭日东升：暖阳晨曦放射扩散光晕
- 静谧时光：极简纯净的白光呼吸环

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import math
from typing import Optional
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, Signal
from PySide6.QtGui import (
    QPainter,
    QColor,
    QRadialGradient,
    QLinearGradient,
    QPen,
    QBrush,
    QPainterPath,
)
from PySide6.QtWidgets import QWidget

THEME_BASE_COLORS = {
    "ocean": QColor(2, 132, 199),       # #0284C7
    "aurora": QColor(16, 185, 129),     # #10B981
    "blossom": QColor(236, 72, 153),    # #EC4899
    "sunrise": QColor(245, 158, 11),    # #F59E0B
    "fireplace": QColor(239, 68, 68),   # #EF4444
    "static": QColor(203, 213, 225),    # #CBD5E1
}


# 静谧时光 12 个关键色彩航点：从偏白(0%) -> 偏肉色(100%)
STATIC_WAYPOINTS = [
    (0.00, 210.0, 0.04, 0.98),  # 0%: 偏白
    (0.10,  75.0, 0.42, 0.96),  # 10%: 偏淡黄绿
    (0.20, 110.0, 0.45, 0.96),  # 20%: 偏淡绿
    (0.30, 135.0, 0.60, 0.95),  # 30%: 偏纯绿 (非浓绿)
    (0.40, 175.0, 0.62, 0.96),  # 40%: 偏青色
    (0.50, 205.0, 0.50, 0.96),  # 50%: 偏淡蓝
    (0.60, 222.0, 0.68, 0.95),  # 60%: 偏蓝
    (0.70, 255.0, 0.48, 0.96),  # 70%: 偏淡蓝紫
    (0.80, 290.0, 0.45, 0.96),  # 80%: 偏淡粉紫
    (0.90, 325.0, 0.55, 0.96),  # 90%: 偏粉
    (0.95, 345.0, 0.48, 0.96),  # 95%: 偏淡粉红
    (1.00,  22.0, 0.35, 0.97),  # 100%: 偏肉色
]


def get_theme_palette(theme_name: str, color_val: int = 50) -> tuple[QColor, QColor, QColor]:
    """根据官方主题与 0..100 细粒度色彩百分比动态计算多层级调色盘 (主色, 次级色, 高光/余烬色)"""
    val = max(0, min(100, int(color_val)))
    ratio = val / 100.0
    theme = (theme_name or "aurora").lower()

    if theme == "ocean":
        # 碧波荡漾：0..100 严格对应 175° ~ 227°（剔除 65% 之后的蓝紫色与紫色，纯正深湛海波）
        hue = 175.0 + ratio * 52.0
        primary = QColor.fromHsvF(hue / 360.0, 0.82, 0.95)
        sec_h = (hue - 14.0) % 360.0
        secondary = QColor.fromHsvF(sec_h / 360.0, 0.68, 0.94)
        acc_h = (hue + 12.0) % 360.0
        accent = QColor.fromHsvF(acc_h / 360.0, 0.50, 1.0)
    elif theme == "aurora":
        # 极光幻境：120° ~ 175° (剔除 40% 之前的淡黄色，起步即为纯净泛白的轻灵嫩绿，平滑过渡至极光青碧)
        hue = 120.0 + ratio * 55.0
        sat = 0.48 + ratio * 0.12
        primary = QColor.fromHsvF(hue / 360.0, sat, 0.98)
        sec_h = (hue + 14.0) % 360.0
        secondary = QColor.fromHsvF(sec_h / 360.0, max(0.35, sat - 0.08), 0.96)
        acc_h = (hue - 10.0) % 360.0
        accent = QColor.fromHsvF(acc_h / 360.0, max(0.25, sat - 0.18), 1.0)
    elif theme == "blossom":
        # 落英缤纷：从偏淡粉色 (340°) 到偏淡紫色 (275°)，更轻盈通透的花瓣质感
        hue = 340.0 - ratio * 65.0
        sat = 0.46 + ratio * 0.08
        primary = QColor.fromHsvF(hue / 360.0, sat, 0.98)
        sec_h = (hue - 15.0) % 360.0
        secondary = QColor.fromHsvF(sec_h / 360.0, sat * 0.85, 0.96)
        acc_h = (hue + 10.0) % 360.0
        accent = QColor.fromHsvF(acc_h / 360.0, sat * 0.65, 1.0)
    elif theme == "sunrise":
        # 旭日东升：35° ~ 80° 琥珀金橙 -> 盛日暖金 (60%) -> 晨曦柠檬黄 (100%)
        hue = 35.0 + ratio * 45.0
        primary = QColor.fromHsvF(hue / 360.0, 0.86, 0.98)
        sec_h = (hue - 12.0) % 360.0
        secondary = QColor.fromHsvF(sec_h / 360.0, 0.78, 0.95)
        acc_h = (hue + 12.0) % 360.0
        accent = QColor.fromHsvF(acc_h / 360.0, 0.55, 1.0)
    elif theme == "fireplace":
        # 雪夜炉火：从左到右对应原本 70 到 10：左侧暖橙余烬 (20°) -> 右侧深红火苗 (350°)
        angle = 20.0 - ratio * 30.0
        hue = (angle + 360.0) % 360.0
        primary = QColor.fromHsvF(hue / 360.0, 0.88, 0.96)
        sec_h = (hue + 12.0) % 360.0
        secondary = QColor.fromHsvF(sec_h / 360.0, 0.80, 0.98)
        accent = QColor(255, 238, 195)
    else:  # static
        # 静谧时光：12 个精准航点平滑插值全光谱柔和静态氛围光
        r = max(0.0, min(1.0, ratio))
        h, s, v = STATIC_WAYPOINTS[-1][1:]
        for i in range(len(STATIC_WAYPOINTS) - 1):
            r0, h0, s0, v0 = STATIC_WAYPOINTS[i]
            r1, h1, s1, v1 = STATIC_WAYPOINTS[i + 1]
            if r0 <= r <= r1:
                t = (r - r0) / (r1 - r0)
                dh = h1 - h0
                if dh > 180.0:
                    dh -= 360.0
                elif dh < -180.0:
                    dh += 360.0
                h = (h0 + t * dh) % 360.0
                s = s0 + t * (s1 - s0)
                v = v0 + t * (v1 - v0)
                break
        primary = QColor.fromHsvF(h / 360.0, s, v)
        secondary = QColor.fromHsvF(((h + 10.0) % 360.0) / 360.0, max(0.15, s * 0.85), v * 0.95)
        accent = QColor.fromHsvF(((h - 8.0) % 360.0) / 360.0, max(0.05, s * 0.50), 1.0)

    return primary, secondary, accent



class AnimatedDomeWidget(QWidget):
    """黑色水晶5 动态光穹组件"""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(200, 200)
        self.setMouseTracking(True)
        self._is_hovered = False
        self._hover_progress = 0.0

        # 状态参数
        self.is_connected = False
        self.light_on = True
        self.current_theme = "aurora"
        self.color_value = 50
        self.brightness = 80
        self.speed_factor = 0.035
        self.wave_time = 0.0
        self._is_dark = True

        # 60fps 刷新定时器 (~16ms)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_tick)

    def set_ui_theme(self, is_dark: bool):
        """切换黑曜石 / 冰晶白动态光穹底色"""
        if self._is_dark != is_dark:
            self._is_dark = is_dark
            self.update()

    def _on_tick(self):
        self.wave_time += self.speed_factor
        target_hover = 1.0 if (self.is_connected and self.light_on and self._is_hovered) else 0.0
        if abs(self._hover_progress - target_hover) > 0.005:
            self._hover_progress += (target_hover - self._hover_progress) * 0.18
        else:
            self._hover_progress = target_hover
        self.update()

    def set_connected(self, connected: bool):
        self.is_connected = connected
        if connected and self.light_on:
            if not self.timer.isActive():
                self.timer.start(16)
        else:
            self.timer.stop()
        self.update()

    def set_light(self, enabled: bool):
        self.light_on = enabled
        if self.is_connected and enabled:
            if not self.timer.isActive():
                self.timer.start(16)
        else:
            self.timer.stop()
        self.update()

    def set_theme(self, theme_name: str, color_val: Optional[int] = None):
        self.current_theme = theme_name.lower()
        if color_val is not None:
            self.color_value = max(0, min(100, int(color_val)))
        self.update()

    def set_color_value(self, val: int):
        self.color_value = max(0, min(100, val))
        self.update()

    def set_brightness(self, val: int):
        self.brightness = max(0, min(100, val))
        self.update()

    def set_speed(self, speed_level: int | str):
        # 1: 0.018 (慢), 2: 0.035 (中), 3: 0.065 (快)
        lvl_map = {"low": 0.018, "medium": 0.035, "high": 0.065, 1: 0.018, 2: 0.035, 3: 0.065}
        self.speed_factor = lvl_map.get(speed_level, 0.035)

    def enterEvent(self, event):
        if getattr(self, "is_connected", False) and getattr(self, "light_on", False):
            self._is_hovered = True
            self.setCursor(Qt.PointingHandCursor)
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._is_hovered = False
        self.unsetCursor()
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and getattr(self, "is_connected", False) and getattr(self, "light_on", False):
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def _draw_dormant_state(self, painter: QPainter, cx: float, cy: float, max_r: float):
        """离线/未连接状态 (黑曜石 / 冰晶白双模质感)"""
        if getattr(self, "_is_dark", True):
            dark_grad = QRadialGradient(cx, cy, max_r)
            dark_grad.setColorAt(0.0, QColor(20, 24, 32, 110))
            dark_grad.setColorAt(0.75, QColor(10, 12, 16, 230))
            dark_grad.setColorAt(1.0, QColor(5, 6, 8, 255))
            painter.setBrush(QBrush(dark_grad))
            painter.setPen(QPen(QColor(255, 255, 255, 14), 1.0))
            painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

            core_grad = QRadialGradient(cx, cy, max_r * 0.22)
            core_grad.setColorAt(0.0, QColor(148, 163, 184, 25))
            core_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setBrush(QBrush(core_grad))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), max_r * 0.22, max_r * 0.22)
        else:
            light_grad = QRadialGradient(cx, cy, max_r)
            light_grad.setColorAt(0.0, QColor(255, 255, 255, 250))
            light_grad.setColorAt(0.70, QColor(234, 240, 248, 240))
            light_grad.setColorAt(1.0, QColor(210, 220, 232, 245))
            painter.setBrush(QBrush(light_grad))
            painter.setPen(QPen(QColor(0, 0, 0, 35), 1.0))
            painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

            core_grad = QRadialGradient(cx, cy, max_r * 0.22)
            core_grad.setColorAt(0.0, QColor(2, 132, 199, 40))
            core_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(core_grad))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), max_r * 0.22, max_r * 0.22)

    def _draw_light_off_state(self, painter: QPainter, cx: float, cy: float, max_r: float):
        """关灯状态 (黑曜石 / 冰晶白双模质感)"""
        if getattr(self, "_is_dark", True):
            dark_grad = QRadialGradient(cx, cy, max_r)
            dark_grad.setColorAt(0.0, QColor(25, 30, 40, 100))
            dark_grad.setColorAt(1.0, QColor(8, 10, 14, 240))
            painter.setBrush(QBrush(dark_grad))
            painter.setPen(QPen(QColor(255, 255, 255, 20), 1.2))
            painter.drawEllipse(QPointF(cx, cy), max_r, max_r)
        else:
            light_grad = QRadialGradient(cx, cy, max_r)
            light_grad.setColorAt(0.0, QColor(248, 250, 252, 240))
            light_grad.setColorAt(1.0, QColor(220, 228, 238, 240))
            painter.setBrush(QBrush(light_grad))
            painter.setPen(QPen(QColor(0, 0, 0, 30), 1.2))
            painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0
        max_r = min(w, h) / 2.0 - 10.0

        # 0. 离线/未连接状态 (黑曜石 / 冰晶白双模质感)
        if not getattr(self, "is_connected", False):
            self._draw_dormant_state(painter, cx, cy, max_r)
            return

        # 1. 关灯状态：微晶质感
        if not self.light_on:
            self._draw_light_off_state(painter, cx, cy, max_r)
            return

        primary, secondary, accent = get_theme_palette(self.current_theme, self.color_value)
        bri_factor = self.brightness / 100.0

        # 2. 底层环境泛光
        bg_grad = QRadialGradient(cx, cy, max_r)
        c0 = QColor(primary)
        c0.setAlphaF(0.85 * bri_factor)
        c1 = QColor(secondary)
        c1.setAlphaF(0.35 * bri_factor)
        if self._is_dark:
            c2 = QColor(8, 10, 14, 240)
        else:
            c2 = QColor(218, 226, 236, 240)

        bg_grad.setColorAt(0.0, c0)
        bg_grad.setColorAt(0.55, c1)
        bg_grad.setColorAt(1.0, c2)

        painter.setBrush(QBrush(bg_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

        # 3. 各主题专属物理动效
        painter.setCompositionMode(QPainter.CompositionMode_Screen)

        if self.current_theme == "ocean":
            self._draw_water_ripples(painter, cx, cy, max_r, primary, secondary, accent)
        elif self.current_theme == "aurora":
            self._draw_aurora_ribbons(painter, cx, cy, max_r, primary, secondary, accent)
        elif self.current_theme == "fireplace":
            self._draw_fireplace_flames(painter, cx, cy, max_r, primary, secondary, accent)
        elif self.current_theme == "blossom":
            self._draw_blossom_petals(painter, cx, cy, max_r, primary, secondary, accent)
        elif self.current_theme == "sunrise":
            self._draw_sunrise_rays(painter, cx, cy, max_r, primary, secondary, accent)
        else:
            self._draw_static_halo(painter, cx, cy, max_r, primary, secondary, accent)

        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # 4. 水晶5 中央高光聚焦透镜 (微晶折射高亮点光源)
        lens_r = max_r * 0.18
        lens_grad = QRadialGradient(cx, cy, lens_r)
        lens_grad.setColorAt(0.0, QColor(255, 255, 255, int(245 * min(1.0, bri_factor + 0.2))))
        lens_c = QColor(accent)
        lens_c.setAlphaF(0.72 * bri_factor)
        lens_grad.setColorAt(0.38, lens_c)
        lens_grad.setColorAt(1.0, QColor(0, 0, 0, 0))

        painter.setBrush(QBrush(lens_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), lens_r, lens_r)

        # 5. 外罩折射反光弧圈 (黑曜石 / 冰晶白双模)
        outer_pen = QPen(QColor(255, 255, 255, 30) if self._is_dark else QColor(0, 0, 0, 32), 1.2)
        painter.setPen(outer_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

        # 6. 贴合底弧的磨砂扇形升起光区与演播室控制台长图标 (无文字、平滑升起，杜绝突兀弹窗)
        if self._hover_progress > 0.01:
            p = self._hover_progress
            arc_h = 36.0 * p

            # 严格使用外圈晶体圆路径求交集，确保 100% 严丝合缝贴着底部圆弧
            circle_path = QPainterPath()
            circle_path.addEllipse(QPointF(cx, cy), max_r - 0.5, max_r - 0.5)

            box_path = QPainterPath()
            box_rect = QRectF(cx - max_r, cy + max_r - arc_h, max_r * 2.0, arc_h + 4.0)
            box_path.addRect(box_rect)

            bottom_arc = circle_path.intersected(box_path)

            # 磨砂淡色渐变底色 (黑曜石 / 冰晶白双模自适应)
            arc_grad = QLinearGradient(cx, cy + max_r - arc_h, cx, cy + max_r)
            if self._is_dark:
                arc_grad.setColorAt(0.0, QColor(56, 189, 248, int(25 * p)))
                arc_grad.setColorAt(0.25, QColor(15, 23, 42, int(195 * p)))
                arc_grad.setColorAt(1.0, QColor(8, 12, 20, int(240 * p)))
            else:
                arc_grad.setColorAt(0.0, QColor(2, 132, 199, int(35 * p)))
                arc_grad.setColorAt(0.25, QColor(248, 250, 252, int(225 * p)))
                arc_grad.setColorAt(1.0, QColor(226, 232, 240, int(245 * p)))

            painter.setBrush(QBrush(arc_grad))
            painter.setPen(Qt.NoPen)
            painter.drawPath(bottom_arc)

            # 顶边缘微光弧线
            glow_col = QColor(56, 189, 248, int(140 * p)) if self._is_dark else QColor(2, 132, 199, int(150 * p))
            glow_pen = QPen(glow_col, 1.2)
            painter.setPen(glow_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(
                QPointF(cx - 36.0 * p, cy + max_r - arc_h + 1.0),
                QPointF(cx + 36.0 * p, cy + max_r - arc_h + 1.0)
            )

            # 演播室调音台长图标 (Studio Console Waveform - 9 根精雕对称音浪针，无文字)
            icon_cy = cy + max_r - (arc_h * 0.48)
            bar_heights = [3.5, 6.5, 10.5, 15.0, 18.0, 15.0, 10.5, 6.5, 3.5]
            bar_w = 2.2
            gap = 4.2
            total_w = len(bar_heights) * bar_w + (len(bar_heights) - 1) * gap
            start_x = cx - total_w / 2.0

            painter.setPen(Qt.NoPen)
            for bi, bh in enumerate(bar_heights):
                bx = start_x + bi * (bar_w + gap)
                scaled_h = bh * (0.6 + 0.4 * p)
                by = icon_cy - scaled_h / 2.0

                if self._is_dark:
                    if bi == 4:
                        bar_color = QColor(240, 249, 255, int(255 * p))
                    elif bi in (3, 5):
                        bar_color = QColor(56, 189, 248, int(240 * p))
                    else:
                        bar_color = QColor(14, 165, 233, int(190 * p))
                else:
                    if bi == 4:
                        bar_color = QColor(2, 132, 199, int(255 * p))   # 纯净湛蓝
                    elif bi in (3, 5):
                        bar_color = QColor(14, 165, 233, int(235 * p))  # 明丽天蓝
                    else:
                        bar_color = QColor(71, 85, 105, int(190 * p))   # 雅致岩灰

                painter.setBrush(bar_color)
                painter.drawRoundedRect(QRectF(bx, by, bar_w, scaled_h), 1.0, 1.0)

        painter.end()

    def get_current_palette(self) -> tuple[QColor, QColor, QColor]:
        """获取当前主题和细粒度色彩对应的三级调色盘 (primary, secondary, accent)"""
        return get_theme_palette(self.current_theme, self.color_value)

    def _draw_water_ripples(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """碧波荡漾：同心向外扩散水波涟漪，色相跟随细粒度色彩实时动态演进"""
        count = 3
        for i in range(count):
            offset = (self.wave_time * 22.0 + i * (max_r / count)) % max_r
            alpha_ratio = max(0.0, min(1.0, 1.0 - (offset / max_r)))

            # 水波外圈动态微晶折射环
            c_wave = QColor(accent)
            c_wave.setAlpha(int(alpha_ratio * 165))
            pen = QPen(c_wave, 2.2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), offset, offset)

            # 涟漪内晕弥散
            if offset > 16:
                inner_r = offset * 0.72
                c_inner = QColor(secondary)
                c_inner.setAlpha(int(alpha_ratio * 45))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(c_inner))
                painter.drawEllipse(QPointF(cx, cy), inner_r, inner_r)

    def _draw_aurora_ribbons(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """极光幻境：加宽流动的多重羽化极光绸带 (Aurora Ribbons)，多光谱双色渐变动态跟随"""
        c_pri_mid = QColor(primary)
        c_pri_mid.setAlpha(115)
        c_sec_mid = QColor(secondary)
        c_sec_mid.setAlpha(80)
        c_acc_mid = QColor(accent)
        c_acc_mid.setAlpha(95)

        bands = [
            {"base_r": max_r * 0.35, "width": max_r * 0.32, "speed": 0.8, "c1": c_pri_mid, "c2": c_sec_mid},
            {"base_r": max_r * 0.52, "width": max_r * 0.36, "speed": 1.1, "c1": c_acc_mid, "c2": c_pri_mid},
            {"base_r": max_r * 0.68, "width": max_r * 0.28, "speed": 0.7, "c1": c_sec_mid, "c2": c_acc_mid},
        ]

        steps = 60
        for b_idx, b in enumerate(bands):
            t = self.wave_time * b["speed"] + b_idx * 1.8
            base_r = b["base_r"]
            width = b["width"]

            grad = QRadialGradient(cx, cy, base_r + width)
            c_fade0 = QColor(b["c1"])
            c_fade0.setAlpha(0)
            c_fade1 = QColor(b["c2"])
            c_fade1.setAlpha(0)

            grad.setColorAt(0.0, c_fade0)
            grad.setColorAt(0.4, b["c1"])
            grad.setColorAt(0.75, b["c2"])
            grad.setColorAt(1.0, c_fade1)

            path = QPainterPath()
            outer_pts = []
            inner_pts = []

            for i in range(steps + 1):
                angle = (i / steps) * math.pi * 2
                wave = math.sin(angle * 3.0 + t) * (max_r * 0.09) + math.cos(angle * 2.0 - t * 0.8) * (max_r * 0.05)
                r_out = min(max_r - 2.0, base_r + width + wave)
                r_in = max(10.0, base_r + wave * 0.5)

                outer_pts.append(QPointF(cx + math.cos(angle) * r_out, cy + math.sin(angle) * r_out))
                inner_pts.append(QPointF(cx + math.cos(angle) * r_in, cy + math.sin(angle) * r_in))

            path.moveTo(outer_pts[0])
            for pt in outer_pts[1:]:
                path.lineTo(pt)
            for pt in reversed(inner_pts):
                path.lineTo(pt)
            path.closeSubpath()

            painter.setBrush(QBrush(grad))
            painter.setPen(Qt.NoPen)
            painter.drawPath(path)

    def _draw_fireplace_flames(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """雪夜炉火：跳跃与呼吸感的温红暖焰余烬，主色/余烬色联动"""
        pulse = math.sin(self.wave_time * 3.0) * (max_r * 0.08)
        grad = QRadialGradient(cx, cy, max_r * 0.6 + pulse)

        c_core = QColor(accent)
        c_core.setAlpha(210)
        c_mid = QColor(secondary)
        c_mid.setAlpha(140)
        c_out = QColor(primary)
        c_out.setAlpha(70)
        c_fade = QColor(primary)
        c_fade.setAlpha(0)

        grad.setColorAt(0.0, c_core)
        grad.setColorAt(0.35, c_mid)
        grad.setColorAt(0.75, c_out)
        grad.setColorAt(1.0, c_fade)

        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), max_r * 0.5 + pulse, max_r * 0.5 + pulse)

        # 跳动的微火星/余烬光斑
        spark_count = 4
        for s in range(spark_count):
            sp_t = self.wave_time * 2.2 + s * 1.57
            sp_r = max_r * (0.2 + 0.28 * ((math.sin(sp_t * 1.7) + 1.0) / 2.0))
            sp_angle = sp_t * 0.8 + s * (math.pi / 2.0)
            sx = cx + math.cos(sp_angle) * sp_r
            sy = cy + math.sin(sp_angle) * sp_r
            sp_size = 2.5 + math.sin(sp_t * 3.0) * 1.2
            spark_col = QColor(accent)
            spark_col.setAlpha(int(160 + math.sin(sp_t * 4.0) * 80))
            painter.setBrush(QBrush(spark_col))
            painter.drawEllipse(QPointF(sx, sy), sp_size, sp_size)

    def _draw_blossom_petals(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """落英缤纷：旋转飘动的柔和花瓣光圈，色相紧跟紫粉色温调节"""
        petals = 6
        petal_orbit = max_r * 0.5
        for i in range(petals):
            angle = (i * math.pi / 3.0) + self.wave_time * 0.8
            px = cx + math.cos(angle) * petal_orbit
            py = cy + math.sin(angle) * petal_orbit
            r = (max_r * 0.12) + math.sin(self.wave_time * 2.0 + i) * (max_r * 0.03)

            p_grad = QRadialGradient(px, py, r)
            c_center = QColor(accent)
            c_center.setAlpha(175)
            c_body = QColor(primary)
            c_body.setAlpha(110)
            c_edge = QColor(secondary)
            c_edge.setAlpha(0)

            p_grad.setColorAt(0.0, c_center)
            p_grad.setColorAt(0.5, c_body)
            p_grad.setColorAt(1.0, c_edge)

            painter.setBrush(QBrush(p_grad))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(px, py), r, r)

    def _draw_sunrise_rays(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """旭日东升：放射状晨曦光晕扩张，金色与琥珀光晕联动"""
        pulse = (math.sin(self.wave_time * 1.5) + 1.0) / 2.0
        r = (max_r * 0.35) + pulse * (max_r * 0.45)

        # 晨曦光晕环
        c_ring = QColor(accent)
        c_ring.setAlpha(int(80 + pulse * 110))
        pen = QPen(c_ring, 3.5)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # 内圈朝阳微波
        r_inner = r * 0.65
        c_inner = QColor(secondary)
        c_inner.setAlpha(int(60 + (1.0 - pulse) * 70))
        pen_inner = QPen(c_inner, 2.0)
        painter.setPen(pen_inner)
        painter.drawEllipse(QPointF(cx, cy), r_inner, r_inner)

    def _draw_static_halo(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        primary: QColor,
        secondary: QColor,
        accent: QColor,
    ):
        """静谧时光：纯净白光呼吸环，从冰魄冷白到暖烛白色温同步"""
        breath = math.sin(self.wave_time * 0.8) * 0.2 + 0.5
        halo_col = QColor(primary)
        halo_col.setAlpha(int(breath * 190))
        pen = QPen(halo_col, 3.0)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), max_r * 0.55, max_r * 0.55)

        # 次级柔光外轮廓
        sub_col = QColor(secondary)
        sub_col.setAlpha(int(breath * 55))
        sub_pen = QPen(sub_col, 5.5)
        painter.setPen(sub_pen)
        painter.drawEllipse(QPointF(cx, cy), max_r * 0.55, max_r * 0.55)
