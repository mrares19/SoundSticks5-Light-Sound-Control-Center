#!/usr/bin/env python3
"""SoundSticks 5 音频反应式水晶光穹组件 (Audio-Reactive Live Dome Widget) - 第二阶段核心实现

第二阶段声学视觉特性：
1. 深度继承官方 6 大主题与 0..100 细粒度调色盘；
2. 六大主题各自专属的深度声学物理响应 (Theme-Tailored Acoustic Rendering)：
   - 碧波荡漾：同心水波共振、低音线宽涌动、声学水滴跌落环；
   - 极光幻境：中高频驱动极光羽化绸带多波形拉伸与等离子核心喷涌；
   - 雪夜炉火：重低音驱动篝火光球膨胀跳跃、高频微小余烬星火升腾飞舞；
   - 落英缤纷：双环 8 瓣落樱回旋、声波离心律动展开、紫粉微光花心；
   - 旭日东升：20 根声学破晓晨曦光芒随频谱长短跳动、金乌太阳核心声动呼吸；
   - 静谧时光：多重四阶柔光微晶光晕伴随音乐响度平稳深呼吸；
3. 水晶 5 标志性 5.25 英寸低音炮光学镜核 (Subwoofer Lens Horn Core)：
   - 基于二阶阻尼弹簧运动方程 (Damped Spring Physics) 模拟真实低音扬声器机械冲程；
   - 低音鼓点下潜时产生剧烈机械压缩与反弹，激发多重物理声学冲击波 (Shockwave Rings)；
4. 双侧对称微晶径向声学频谱圈 (64-Pin Symmetrical Spectrum Ring with Peak-Hold)：
   - 64 根精雕细琢的径向发光微晶光针，左右对称映射 125Hz ~ 8kHz 频率；
   - 包含专业录音室级微晶峰值浮标 (Peak-Hold Floating Dots)，重力加速度自然滑落；
5. 高频微晶星尘粒子系统 (Treble Crystal Stardust)：
   - 32 颗立体悬浮的晶体尘埃，随 3kHz 以上高频泛音璀璨闪烁；
6. 60fps 电影级攻击/释放平滑滤波 (Attack & Release Ballistics)，杜绝任何画面毛刺与顿挫。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import math
import random
from typing import List, Optional

from PySide6.QtCore import Qt, QPointF, QRectF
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

from app.core.audio_capture import AudioFrame
from app.ui.animated_dome import AnimatedDomeWidget, get_theme_palette


class ShockwaveRing:
    """重低音冲击波脉冲环 (物理声学非线性扩散波前)"""

    def __init__(self, initial_r: float, max_r: float, color: QColor, speed: float = 3.5):
        self.r = initial_r
        self.max_r = max_r
        self.color = QColor(color)
        self.speed = speed
        self.alpha = 230
        self.width = 2.0
        self.is_dead = False

    def update(self):
        self.r += self.speed
        progress = max(0.0, min(1.0, self.r / self.max_r))
        # 随波前扩散变宽，能量按反平方律柔和衰减
        self.width = 2.0 + progress * 4.5
        self.alpha = int(230 * ((1.0 - progress) ** 1.6))
        if self.r >= self.max_r or self.alpha <= 3:
            self.is_dead = True


class AudioVisualizerDomeWidget(AnimatedDomeWidget):
    """音频反应式水晶光穹大画布渲染器"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)

        # 实时音频状态
        self.audio_level = 0.0
        self.audio_bass = 0.0
        self.audio_mid = 0.0
        self.audio_treble = 0.0
        self.is_silent = True
        self.sensitivity: float = 1.6

        # 内部 60fps 电影级球体平滑插值参数 (Attack 快速攀升, Release 优雅衰减)
        self._smooth_level = 0.0
        self._smooth_bass = 0.0
        self._smooth_mid = 0.0
        self._smooth_treble = 0.0
        self._smooth_bands = [0.0] * 7

        # 瞬态重低音能量检测
        self._last_bass = 0.0
        self._shockwaves: List[ShockwaveRing] = []

        # 水晶 5 低音炮光学镜核弹簧物理振荡 (Damped Spring Physics)
        self._lens_pos = 0.0   # 镜核位移
        self._lens_vel = 0.0   # 镜核速度
        self._spring_k = 42.0  # 弹簧劲度系数
        self._spring_d = 7.2   # 阻尼系数

        # 64 根径向微晶频谱针与峰值保持浮标 (Peak-Hold)
        self._num_needles = 64
        self._needle_vals = [0.0] * self._num_needles
        self._peak_vals = [0.0] * self._num_needles
        self._peak_holds = [0] * self._num_needles
        self._peak_vels = [0.0] * self._num_needles

        # 32 颗高频微晶星尘粒子系统 (Treble Crystal Stardust)
        self._particles = []
        for _ in range(32):
            self._particles.append({
                "angle": random.uniform(0, math.pi * 2),
                "dist_ratio": random.uniform(0.68, 0.95),
                "size": random.uniform(1.2, 2.8),
                "base_speed": random.uniform(0.005, 0.018),
                "alpha": random.uniform(0.25, 0.85),
                "phase": random.uniform(0, math.pi * 2),
            })

        # 雪夜炉火专属余烬粒子系统 (Fireplace Embers)
        self._embers = []
        for _ in range(12):
            self._embers.append({
                "x_ratio": random.uniform(-0.35, 0.35),
                "y_ratio": random.uniform(0.1, 0.45),
                "vy": random.uniform(0.006, 0.016),
                "vx": random.uniform(-0.003, 0.003),
                "size": random.uniform(1.5, 3.2),
                "alpha": random.uniform(0.3, 0.9),
                "life": random.uniform(0.4, 1.0),
            })

    def set_sensitivity(self, val: float):
        """设置视觉渲染动态灵敏度 (0.5 ~ 3.0)"""
        self.sensitivity = max(0.5, min(3.0, float(val)))

    def update_audio_frame(self, frame: AudioFrame):
        """接收实时声学分析帧并触发动态更新"""
        if frame is None:
            return

        self.audio_level = frame.level
        self.audio_bass = frame.bass
        self.audio_mid = frame.mid
        self.audio_treble = frame.treble
        self.audio_bands = list(frame.bands) if frame.bands else [0.0] * 7
        self.is_silent = frame.is_silent

        # 重低音瞬态击发检测 (随灵敏度自适应门限)
        bass_diff = self.audio_bass - self._last_bass
        sens = getattr(self, "sensitivity", 1.6)
        trigger_level = max(0.20, 0.40 / math.sqrt(sens))
        trigger_diff = max(0.06, 0.11 / math.sqrt(sens))
        if not self.is_silent and self.audio_bass > trigger_level and bass_diff > trigger_diff and len(self._shockwaves) < 5:
            _, _, accent = get_theme_palette(self.current_theme, self.color_value)
            max_r = min(self.width(), self.height()) / 2.0 - 12.0
            self._shockwaves.append(ShockwaveRing(
                initial_r=max_r * 0.20,
                max_r=max_r * 0.96,
                color=accent,
                speed=2.5 + self.audio_bass * 4.5,
            ))
        self._last_bass = self.audio_bass

    def _on_tick(self):
        """60fps 高保真帧时钟与物理力学驱动"""
        dt = 0.016  # 60fps 对应固定微积分步长
        sens = getattr(self, "sensitivity", 1.6)

        # 1. 电影级平滑滤波：Attack 快速爬升 / Release 柔和回落
        attack_rate = min(0.68, 0.44 + 0.08 * sens)

        def ballistics_filter(cur: float, target: float) -> float:
            if target > cur:
                return cur + (target - cur) * attack_rate
            else:
                return cur + (target - cur) * 0.14

        self._smooth_level = ballistics_filter(self._smooth_level, 0.0 if self.is_silent else self.audio_level)
        self._smooth_bass = ballistics_filter(self._smooth_bass, 0.0 if self.is_silent else self.audio_bass)
        self._smooth_mid = ballistics_filter(self._smooth_mid, 0.0 if self.is_silent else self.audio_mid)
        self._smooth_treble = ballistics_filter(self._smooth_treble, 0.0 if self.is_silent else self.audio_treble)

        for i in range(7):
            target_b = 0.0 if self.is_silent else (self.audio_bands[i] if i < len(self.audio_bands) else 0.0)
            self._smooth_bands[i] = ballistics_filter(self._smooth_bands[i], target_b)

        # 2. 低音炮光学镜核弹簧力学模拟 (Damped Harmonic Motion)
        lens_gain = min(2.0, 0.8 + 0.3 * sens)
        target_lens = self._smooth_bass * lens_gain
        accel = -self._spring_k * (self._lens_pos - target_lens) - self._spring_d * self._lens_vel
        self._lens_vel += accel * dt
        self._lens_pos += self._lens_vel * dt
        self._lens_pos = max(-0.2, min(1.8, self._lens_pos))

        # 3. 驱动背景主题波形推进
        if self.is_silent:
            speed_mod = 1.0
        else:
            speed_mod = 1.0 + (self._smooth_mid * 1.6 + self._smooth_bass * 0.9) * sens

        self.wave_time += self.speed_factor * speed_mod

        # 4. 64 根微晶频谱针与悬浮峰值计算 (左右对称映射)
        for i in range(self._num_needles):
            # 将 64 根针映射到 7 段 EQ (左右对称，底部对应低频，顶部对应高频)
            half = self._num_needles // 2
            pos = (i if i < half else (self._num_needles - 1 - i)) / float(half)
            band_idx = pos * 6.0
            idx0 = int(band_idx)
            idx1 = min(6, idx0 + 1)
            frac = band_idx - idx0
            raw_energy = (1.0 - frac) * self._smooth_bands[idx0] + frac * self._smooth_bands[idx1]

            # 目标能量
            target_val = raw_energy if not self.is_silent else 0.0
            self._needle_vals[i] = ballistics_filter(self._needle_vals[i], target_val)

            # 峰值浮标物理滑落
            cur = self._needle_vals[i]
            if cur > self._peak_vals[i]:
                self._peak_vals[i] = cur
                self._peak_holds[i] = 10  # 停留 10 帧 (~160ms)
                self._peak_vels[i] = 0.0
            else:
                if self._peak_holds[i] > 0:
                    self._peak_holds[i] -= 1
                else:
                    self._peak_vels[i] += 0.012  # 重力加速度
                    self._peak_vals[i] -= self._peak_vels[i]
                    if self._peak_vals[i] < cur:
                        self._peak_vals[i] = cur
                        self._peak_vels[i] = 0.0

        # 5. 更新微晶星尘粒子系统
        for p in self._particles:
            p["angle"] += p["base_speed"] * (1.0 + self._smooth_treble * 2.2)
            if p["angle"] > math.pi * 2:
                p["angle"] -= math.pi * 2
            p["phase"] += 0.05

        # 6. 更新雪夜炉火余烬系统
        for eb in self._embers:
            eb["y_ratio"] -= eb["vy"] * (1.0 + self._smooth_treble * 1.8 + self._smooth_mid * 0.8)
            eb["x_ratio"] += eb["vx"] + math.sin(eb["life"] * 10.0) * 0.002
            eb["life"] -= 0.014
            if eb["life"] <= 0 or eb["y_ratio"] <= -0.5:
                eb["y_ratio"] = random.uniform(0.12, 0.42)
                eb["x_ratio"] = random.uniform(-0.35, 0.35)
                eb["life"] = 1.0

        # 7. 更新重低音冲击波
        alive_waves = []
        for wave in self._shockwaves:
            wave.update()
            if not wave.is_dead:
                alive_waves.append(wave)
        self._shockwaves = alive_waves

        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        w = self.width()
        h = self.height()
        cx = w / 2.0
        cy = h / 2.0
        max_r = min(w, h) / 2.0 - 12.0

        # 0. 离线/关灯状态沿用父类纯净黑曜石
        if not getattr(self, "is_connected", False):
            self._draw_dormant_state(painter, cx, cy, max_r)
            return

        if not self.light_on:
            self._draw_light_off_state(painter, cx, cy, max_r)
            return

        primary, secondary, accent = get_theme_palette(self.current_theme, self.color_value)
        bri_factor = (self.brightness / 100.0) * (1.0 + 0.35 * self._smooth_level)

        # 1. 动态外围声学生命光晕底座 (随音乐总响度温润呼吸)
        bg_grad = QRadialGradient(cx, cy, max_r)
        c0 = QColor(primary)
        c0.setAlphaF(min(1.0, 0.88 * bri_factor))
        c1 = QColor(secondary)
        c1.setAlphaF(min(1.0, 0.42 * bri_factor))
        if getattr(self, "_is_dark", True):
            c2 = QColor(8, 10, 14, 245)
        else:
            c2 = QColor(218, 226, 236, 240)

        bg_grad.setColorAt(0.0, c0)
        bg_grad.setColorAt(0.55, c1)
        bg_grad.setColorAt(1.0, c2)

        painter.setBrush(QBrush(bg_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

        # 2. 绘制六大主题专属声学生命流动 (Screen 叠加模式)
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

        # 3. 绘制重低音声学同心冲击波 (Acoustic Shockwave Rings)
        self._draw_shockwaves(painter, cx, cy)

        # 4. 绘制双侧对称微晶径向声学频谱圈 (64-Pin Symmetrical Needles + Floating Peak Dots)
        if not self.is_silent and self._smooth_level > 0.015:
            self._draw_spectrum_needles(painter, cx, cy, max_r, accent, primary)

        # 5. 绘制高频微晶星尘粒子系统 (Treble Crystal Stardust)
        self._draw_particles(painter, cx, cy, max_r, accent)

        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # 6. 水晶 5 标志性重低音低音炮光学镜核 (带弹簧机械冲程仿真)
        self._draw_subwoofer_lens(painter, cx, cy, max_r, bri_factor, primary, accent)

        # 7. 外罩纳米高光圆环 (黑曜石 / 冰晶白双模)
        if getattr(self, "_is_dark", True):
            outer_pen = QPen(QColor(255, 255, 255, int(35 + 45 * self._smooth_treble)), 1.2)
        else:
            outer_pen = QPen(QColor(0, 0, 0, int(32 + 25 * self._smooth_treble)), 1.2)
        painter.setPen(outer_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), max_r, max_r)

        painter.end()

    # ================= 6 大主题专属深度声学渲染 =================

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
        """碧波荡漾：同心声学水波共振，重低音驱动线宽与水涌波前"""
        sens = getattr(self, "sensitivity", 1.6)
        count = 3
        # 鼓点冲击带来瞬时扩散加速度
        wave_speed = 22.0 * (1.0 + self._smooth_bass * 1.5 * sens)
        for i in range(count):
            offset = (self.wave_time * wave_speed + i * (max_r / count)) % max_r
            alpha_ratio = max(0.0, min(1.0, 1.0 - (offset / max_r)))

            # 水波外圈动态微晶折射环 (重低音时波纹加粗增强)
            c_wave = QColor(accent)
            c_wave.setAlpha(int(alpha_ratio * min(255, (160 + self._smooth_bass * 80 * sens))))
            stroke_w = 2.0 + self._smooth_bass * 3.8 * alpha_ratio * min(1.8, sens)
            pen = QPen(c_wave, stroke_w)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), offset, offset)

            # 涟漪内晕弥散 (人声中频调制光晕通透度)
            if offset > 16:
                inner_r = offset * 0.72
                c_inner = QColor(secondary)
                c_inner.setAlpha(int(alpha_ratio * min(255, (45 + self._smooth_mid * 55 * sens))))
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
        """极光幻境：加宽流动的羽化多光谱极光绸带，中频旋律与重低音多重波幅拉伸"""
        sens = getattr(self, "sensitivity", 1.6)
        c_pri_mid = QColor(primary)
        c_pri_mid.setAlpha(int(min(255, 115 + self._smooth_mid * 60 * sens)))
        c_sec_mid = QColor(secondary)
        c_sec_mid.setAlpha(int(min(255, 80 + self._smooth_bass * 50 * sens)))
        c_acc_mid = QColor(accent)
        c_acc_mid.setAlpha(int(min(255, 95 + self._smooth_treble * 70 * sens)))

        bands = [
            {"base_r": max_r * 0.35, "width": max_r * 0.32, "speed": 0.8, "c1": c_pri_mid, "c2": c_sec_mid},
            {"base_r": max_r * 0.52, "width": max_r * 0.36, "speed": 1.1, "c1": c_acc_mid, "c2": c_pri_mid},
            {"base_r": max_r * 0.68, "width": max_r * 0.28, "speed": 0.7, "c1": c_sec_mid, "c2": c_acc_mid},
        ]

        steps = 60
        amp1 = max_r * (0.08 + 0.16 * self._smooth_mid * min(1.8, sens))
        amp2 = max_r * (0.05 + 0.10 * self._smooth_bass * min(1.8, sens))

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
                wave = math.sin(angle * 3.0 + t) * amp1 + math.cos(angle * 2.0 - t * 0.8) * amp2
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
        """雪夜炉火：跳跃与呼吸感的温红暖焰余烬，重低音驱动火焰膨胀，高频余烬微粒升腾"""
        pulse = (math.sin(self.wave_time * 3.0) * (max_r * 0.08)) + (self._smooth_bass * max_r * 0.22)
        grad = QRadialGradient(cx, cy, max_r * 0.55 + pulse)

        c_core = QColor(accent)
        c_core.setAlpha(min(255, int(210 + self._smooth_bass * 45)))
        c_mid = QColor(secondary)
        c_mid.setAlpha(min(220, int(140 + self._smooth_mid * 60)))
        c_out = QColor(primary)
        c_out.setAlpha(min(180, int(70 + self._smooth_level * 50)))
        c_fade = QColor(primary)
        c_fade.setAlpha(0)

        grad.setColorAt(0.0, c_core)
        grad.setColorAt(0.35, c_mid)
        grad.setColorAt(0.75, c_out)
        grad.setColorAt(1.0, c_fade)

        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        flame_r = max(10.0, max_r * 0.48 + pulse)
        painter.drawEllipse(QPointF(cx, cy), flame_r, flame_r)

        # 向上飞腾飘扬的微火星余烬 (Embers)
        for eb in self._embers:
            ex = cx + eb["x_ratio"] * max_r
            ey = cy + eb["y_ratio"] * max_r
            e_size = eb["size"] * (1.0 + self._smooth_treble * 1.5)
            e_col = QColor(accent)
            e_col.setAlpha(int(eb["alpha"] * eb["life"] * (180 + self._smooth_treble * 75)))
            painter.setBrush(QBrush(e_col))
            painter.drawEllipse(QPointF(ex, ey), e_size, e_size)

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
        """落英缤纷：双环 8 瓣旋转飘动的落樱微光，声波离心律动展开"""
        petals = 8
        petal_orbit = max_r * (0.45 + 0.18 * self._smooth_bass)
        for i in range(petals):
            angle = (i * math.pi * 2.0 / petals) + self.wave_time * 0.8
            px = cx + math.cos(angle) * petal_orbit
            py = cy + math.sin(angle) * petal_orbit
            r = (max_r * 0.11) + math.sin(self.wave_time * 2.0 + i) * (max_r * 0.03) + self._smooth_mid * (max_r * 0.05)

            p_grad = QRadialGradient(px, py, r)
            c_center = QColor(accent)
            c_center.setAlpha(int(175 + self._smooth_treble * 60))
            c_body = QColor(primary)
            c_body.setAlpha(int(110 + self._smooth_mid * 50))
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
        """旭日东升：20 根声学破晓晨曦光芒随频谱长短跳动，金乌太阳核心声动呼吸"""
        pulse = (math.sin(self.wave_time * 1.5) + 1.0) / 2.0
        r = (max_r * 0.32) + pulse * (max_r * 0.25) + self._smooth_bass * (max_r * 0.28)

        # 晨曦光晕环
        c_ring = QColor(accent)
        c_ring.setAlpha(int(80 + pulse * 90 + self._smooth_level * 80))
        pen = QPen(c_ring, 3.2 + self._smooth_bass * 2.5)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), r, r)

        # 20 根放射状晨曦太阳光柱 (随频谱能量跳跃)
        num_rays = 20
        ray_base_r = r * 0.75
        for i in range(num_rays):
            angle = (i / num_rays) * math.pi * 2.0 + self.wave_time * 0.2
            band_idx = int((i % 7))
            ray_len = (max_r * 0.15) + self._smooth_bands[band_idx] * (max_r * 0.28)

            x1 = cx + math.cos(angle) * ray_base_r
            y1 = cy + math.sin(angle) * ray_base_r
            x2 = cx + math.cos(angle) * (ray_base_r + ray_len)
            y2 = cy + math.sin(angle) * (ray_base_r + ray_len)

            ray_col = QColor(accent)
            ray_col.setAlpha(int(50 + self._smooth_bands[band_idx] * 160))
            painter.setPen(QPen(ray_col, 1.8 + self._smooth_bands[band_idx] * 2.0))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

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
        """静谧时光：四阶多重高斯微晶光晕，随音乐响度平稳深呼吸"""
        halo_layers = [
            {"ratio": 0.40 + self._smooth_bass * 0.15, "alpha": 180 + self._smooth_level * 50, "c": accent},
            {"ratio": 0.62 + self._smooth_mid * 0.12, "alpha": 110 + self._smooth_level * 40, "c": primary},
            {"ratio": 0.85 + self._smooth_treble * 0.08, "alpha": 65 + self._smooth_level * 35, "c": secondary},
        ]
        for h in halo_layers:
            rad = max_r * h["ratio"]
            grad = QRadialGradient(cx, cy, rad)
            c_in = QColor(h["c"])
            c_in.setAlpha(int(h["alpha"]))
            c_out = QColor(h["c"])
            c_out.setAlpha(0)
            grad.setColorAt(0.0, c_in)
            grad.setColorAt(0.65, c_in)
            grad.setColorAt(1.0, c_out)

            painter.setBrush(QBrush(grad))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), rad, rad)

    # ================= 水晶 5 低音炮光学镜核与频谱微晶针 =================

    def _draw_subwoofer_lens(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        bri_factor: float,
        primary: QColor,
        accent: QColor,
    ):
        """水晶 5 标志性 5.25 英寸低音炮光学镜核 (带弹簧机械冲程力学仿真)"""
        # 弹簧冲程驱动半径波动 (随灵敏度放大机械位移幅度)
        sens = getattr(self, "sensitivity", 1.6)
        lens_dyn = 0.15 * min(1.8, 0.75 + 0.25 * sens)
        lens_r = max_r * (0.17 + lens_dyn * max(0.0, self._lens_pos))

        # 镜核光晕辐射
        lens_grad = QRadialGradient(cx, cy, lens_r)
        core_alpha = int(min(255, 230 * bri_factor + 40 * self._smooth_bass))
        lens_grad.setColorAt(0.0, QColor(255, 255, 255, core_alpha))

        lens_c = QColor(accent)
        lens_c.setAlphaF(min(1.0, 0.75 * bri_factor + 0.25 * self._smooth_bass))
        lens_grad.setColorAt(0.42, lens_c)
        lens_grad.setColorAt(1.0, QColor(0, 0, 0, 0))

        painter.setBrush(QBrush(lens_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), lens_r, lens_r)

        # 镜核内圈金属微晶折射环 (两道高光刻线)
        ring1_r = lens_r * 0.65
        pen_ring1 = QPen(QColor(255, 255, 255, int(70 + 80 * self._smooth_bass)), 1.2)
        painter.setPen(pen_ring1)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), ring1_r, ring1_r)

        # 左上角透光微晶折射高光斑 (仿真半透有机玻璃穹顶反光)
        glint_w = lens_r * 0.55
        glint_h = lens_r * 0.28
        glint_x = cx - lens_r * 0.55
        glint_y = cy - lens_r * 0.55
        glint_grad = QLinearGradient(glint_x, glint_y, glint_x + glint_w, glint_y + glint_h)
        glint_grad.setColorAt(0.0, QColor(255, 255, 255, int(110 * bri_factor)))
        glint_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(QBrush(glint_grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(glint_x, glint_y, glint_w, glint_h))

    def _draw_shockwaves(self, painter: QPainter, cx: float, cy: float):
        """重低音同心冲击波扩散绘制"""
        for wave in self._shockwaves:
            c = QColor(wave.color)
            c.setAlpha(wave.alpha)
            pen = QPen(c, wave.width)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), wave.r, wave.r)

    def _draw_spectrum_needles(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        accent: QColor,
        primary: QColor,
    ):
        """双侧对称 64 根微晶径向声学频谱圈 (含专业录音室级 Peak-Hold 浮标)"""
        sens = getattr(self, "sensitivity", 1.6)
        base_r = max_r * 0.69
        needle_mult = min(1.5, 0.85 + 0.18 * sens)
        max_needle_len = max_r * 0.26 * needle_mult

        for i in range(self._num_needles):
            # 角度分配：0 在底部垂直向下 (π/2)，对称往两侧向上分布到顶部 (-π/2)
            angle = (math.pi / 2.0) + (i / float(self._num_needles)) * math.pi * 2.0

            energy = self._needle_vals[i]
            peak = self._peak_vals[i]

            needle_len = max(2.0, energy * max_needle_len)
            p1_r = base_r
            p2_r = base_r + needle_len

            cos_a = math.cos(angle)
            sin_a = math.sin(angle)

            x1 = cx + p1_r * cos_a
            y1 = cy + p1_r * sin_a
            x2 = cx + p2_r * cos_a
            y2 = cy + p2_r * sin_a

            # 渐变针体 (根部较暗，尖端晶亮)
            needle_grad = QLinearGradient(x1, y1, x2, y2)
            c_base = QColor(primary)
            c_base.setAlpha(int(min(200, 30 + energy * 140)))
            c_tip = QColor(accent)
            c_tip.setAlpha(int(min(255, 70 + energy * 185)))

            needle_grad.setColorAt(0.0, c_base)
            needle_grad.setColorAt(1.0, c_tip)

            pen = QPen(QBrush(needle_grad), 1.5)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            # 录音室级微晶峰值保持浮标 (Peak-Hold Floating Dot)
            if peak > 0.08:
                peak_r = base_r + peak * max_needle_len + 2.0
                px = cx + peak_r * cos_a
                py = cy + peak_r * sin_a
                p_col = QColor(255, 255, 255)
                p_col.setAlpha(int(min(240, 50 + peak * 190)))
                painter.setBrush(QBrush(p_col))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPointF(px, py), 1.2, 1.2)

    def _draw_particles(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        max_r: float,
        accent: QColor,
    ):
        """高频闪烁微晶星尘粒子系统 (随高频泛音璀璨闪烁)"""
        for p in self._particles:
            r = max_r * p["dist_ratio"]
            x = cx + r * math.cos(p["angle"])
            y = cy + r * math.sin(p["angle"])

            sparkle_scale = 1.0 + self._smooth_treble * 1.6
            p_size = p["size"] * sparkle_scale
            # 闪烁透明度
            twinkle = (math.sin(p["phase"]) + 1.0) / 2.0
            alpha = int(min(255, (p["alpha"] * 0.6 + twinkle * 0.4 + self._smooth_treble * 0.5) * 220))

            c = QColor(accent)
            c.setAlpha(alpha)

            painter.setBrush(QBrush(c))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(x, y), p_size, p_size)
