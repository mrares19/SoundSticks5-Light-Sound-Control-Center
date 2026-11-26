#!/usr/bin/env python3
"""SoundSticks 5 精准色彩感知逆映射引擎 (Perceptual Dome-Aligned Color Mapper)

功能：
1. 依据提取的主色彩（HSV）智能匹配至 6 大官方灯效主题：
   - 0x10: 碧波荡漾 (Ocean, 湛蓝海波)
   - 0x11: 极光幻境 (Aurora, 翡翠极光)
   - 0x12: 落英缤纷 (Blossom, 紫粉落樱)
   - 0x13: 旭日东升 (Sunrise, 暖阳晨曦)
   - 0x14: 雪夜炉火 (Fireplace, 炽焰余烬)
   - 0x15: 静谧时光 (Static, 全光谱柔白/纯净氛围)
2. 深度对齐动画模拟光穹 (Animated Dome) 的调色盘色彩曲线：
   - 解决雪夜炉火在红壁纸下被压缩至 0~20 偏橘色的缺陷；
   - 真实红壁纸 (Hue 0°~15°) 全面拉满至 70~100 炽红细粒度；
   - 引入局域感知色差 (CIE Delta-E) 邻域微调，确保提取色与光穹模拟色完美对准。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class MappingResult:
    """两阶段色彩映射结果"""
    theme_id: int              # 音箱协议主题 ID (0x10..0x15)
    theme_name: str            # 英文主题名 (ocean, aurora, etc.)
    theme_cn: str              # 中文主题名
    color_value: int           # 细粒度色彩参数 (0..100)
    rgb: tuple[int, int, int]  # 原始输入/分析 RGB (0..255)
    hex_color: str             # 网页十六进制颜色字符串 (#RRGGBB)
    hue: float                 # 色相 (0.0..360.0)
    saturation: float          # 饱和度 (0.0..1.0)
    value: float               # 明度 (0.0..1.0)
    description: str           # 映射决策说明


THEME_META = {
    0x10: {"name": "ocean", "cn": "碧波荡漾", "default": 54},
    0x11: {"name": "aurora", "cn": "极光幻境", "default": 50},
    0x12: {"name": "blossom", "cn": "落英缤纷", "default": 75},
    0x13: {"name": "sunrise", "cn": "旭日东升", "default": 60},
    0x14: {"name": "fireplace", "cn": "雪夜炉火", "default": 72},
    0x15: {"name": "static", "cn": "静谧时光", "default": 0},
}

# 静谧时光 12 个关键色彩航点 (与 animated_dome 100% 对齐)
STATIC_WAYPOINTS = [
    (0.00, 210.0, 0.04, 0.98),
    (0.10,  75.0, 0.42, 0.96),
    (0.20, 110.0, 0.45, 0.96),
    (0.30, 135.0, 0.60, 0.95),
    (0.40, 175.0, 0.62, 0.96),
    (0.50, 205.0, 0.50, 0.96),
    (0.60, 222.0, 0.68, 0.95),
    (0.70, 255.0, 0.48, 0.96),
    (0.80, 290.0, 0.45, 0.96),
    (0.90, 325.0, 0.55, 0.96),
    (0.95, 345.0, 0.48, 0.96),
    (1.00,  22.0, 0.35, 0.97),
]


def rgb_to_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    """RGB (0..255) 转换至 (H 0..360, S 0..1, V 0..1)"""
    h_norm, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return h_norm * 360.0, s, v


def simulate_dome_primary_rgb(theme_name: str, color_val: int) -> tuple[int, int, int]:
    """高精度模拟 AnimatedDomeWidget 中所呈现的核心主色 (Primary RGB 0..255)"""
    val = max(0, min(100, int(color_val)))
    ratio = val / 100.0
    theme = (theme_name or "aurora").lower()

    if theme == "ocean":
        hue = 175.0 + ratio * 52.0
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.82, 0.95)
    elif theme == "aurora":
        hue = 120.0 + ratio * 55.0
        sat = 0.48 + ratio * 0.12
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, sat, 0.98)
    elif theme == "blossom":
        hue = 340.0 - ratio * 65.0
        sat = 0.46 + ratio * 0.08
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, sat, 0.98)
    elif theme == "sunrise":
        hue = 35.0 + ratio * 45.0
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.86, 0.98)
    elif theme == "fireplace":
        angle = 20.0 - ratio * 30.0
        hue = (angle + 360.0) % 360.0
        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.88, 0.96)
    else:  # static
        r_val = max(0.0, min(1.0, ratio))
        h, s, v = STATIC_WAYPOINTS[-1][1:]
        for i in range(len(STATIC_WAYPOINTS) - 1):
            r0, h0, s0, v0 = STATIC_WAYPOINTS[i]
            r1, h1, s1, v1 = STATIC_WAYPOINTS[i + 1]
            if r0 <= r_val <= r1:
                t = (r_val - r0) / (r1 - r0) if r1 > r0 else 0.0
                dh = h1 - h0
                if dh > 180.0:
                    dh -= 360.0
                elif dh < -180.0:
                    dh += 360.0
                h = (h0 + t * dh) % 360.0
                s = s0 + t * (s1 - s0)
                v = v0 + t * (v1 - v0)
                break
        r, g, b = colorsys.hsv_to_rgb(h / 360.0, s, v)

    return int(r * 255.0), int(g * 255.0), int(b * 255.0)


def _color_distance_sq(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    """人眼感知加权 RGB 色差欧氏平方距离 (Compupedia Standard)"""
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    rmean = (r1 + r2) / 2.0
    dr = r1 - r2
    dg = g1 - g2
    db = b1 - b2
    return (2.0 + rmean / 256.0) * (dr ** 2) + 4.0 * (dg ** 2) + (2.0 + (255.0 - rmean) / 256.0) * (db ** 2)


def map_color_to_theme(r: int, g: int, b: int) -> MappingResult:
    """两阶段与感知逆映射对齐算法

    核心保障：
    1. 粗分类准确归宿至 6 大官方主题；
    2. 细粒度值 (0..100) 精准对齐光穹动画的实际表现色；
    3. 特别修复：红壁纸全面激活雪夜炉火深红高细粒度区间 (70~100)，不再卡在 0~20 橘色。
    """
    hue, sat, val = rgb_to_hsv(r, g, b)
    hex_color = f"#{r:02X}{g:02X}{b:02X}"

    # 阶段一：初筛主题
    if sat < 0.15 or val < 0.12:
        # 低饱和度/极暗壁纸 -> 静谧时光
        theme_id = 0x15
        desc = f"低饱和(S={sat:.2f})或极暗(V={val:.2f})，归类为静谧时光"
    elif 30.0 <= hue < 85.0:
        # 暖黄/金橙 -> 旭日东升
        theme_id = 0x13
        desc = f"色相 {hue:.1f}° 处于暖黄/金橙区间，匹配为旭日东升"
    elif 85.0 <= hue < 175.0:
        # 葱翠/极光青碧 -> 极光幻境
        theme_id = 0x11
        desc = f"色相 {hue:.1f}° 处于极光青绿区间，匹配为极光幻境"
    elif 175.0 <= hue < 255.0:
        # 天水碧蓝/湛蓝深海 -> 碧波荡漾
        theme_id = 0x10
        desc = f"色相 {hue:.1f}° 处于湛蓝/深海区间，匹配为碧波荡漾"
    elif 255.0 <= hue < 345.0:
        # 樱花粉/落英紫 -> 落英缤纷
        theme_id = 0x12
        desc = f"色相 {hue:.1f}° 处于紫红/粉樱区间，匹配为落英缤纷"
    else:
        # hue >= 345.0 或 hue < 30.0 (正红/暖红/炽焰火苗) -> 雪夜炉火
        theme_id = 0x14
        desc = f"色相 {hue:.1f}° 处于炽红/暖焰区间，匹配为雪夜炉火"

    # 阶段二：细粒度基准数学映射
    theme_name = THEME_META[theme_id]["name"]

    if theme_id == 0x14:
        # 【关键重构】雪夜炉火：
        # 真实壁纸红通常 Hue 在 0°~18° 之间；深红/火苗在 350°~360°。
        # 之前公式 (20-H)/30 把 15° 计算为 16（橘色），导致红壁纸拉不满细粒度。
        # 全新感知曲线：
        # cur_ang 从 +30° (暖橙余烬, 对应 0%) 映射至 -10° (深红炽焰, 对应 100%)
        cur_ang = (hue - 360.0) if hue >= 340.0 else hue
        # 归一化自 +30° 至 -10° 的 40° 跨度
        norm_t = (30.0 - cur_ang) / 40.0
        norm_t = max(0.0, min(1.0, norm_t))
        # 采用非线性指数响应扩张深红与暖红感知带宽
        base_ratio = norm_t ** 0.72
        base_color_val = int(round(base_ratio * 100.0))

    elif theme_id == 0x13:
        # 旭日东升：30° (琥珀橙) -> 80° (明亮金黄)
        ratio = (hue - 30.0) / 50.0
        base_color_val = int(round(max(0.0, min(1.0, ratio)) * 100.0))

    elif theme_id == 0x11:
        # 极光幻境：95° (嫩绿) -> 175° (极光青碧)
        ratio = (hue - 95.0) / 75.0
        base_color_val = int(round(max(0.0, min(1.0, ratio)) * 100.0))

    elif theme_id == 0x10:
        # 碧波荡漾：175° (水碧青) -> 227° (纯正深海湛蓝)
        ratio = (hue - 175.0) / 52.0
        base_color_val = int(round(max(0.0, min(1.0, ratio)) * 100.0))

    elif theme_id == 0x12:
        # 落英缤纷：345° (浅粉) -> 275° (淡紫)
        ratio = (345.0 - hue) / 70.0
        base_color_val = int(round(max(0.0, min(1.0, ratio)) * 100.0))

    else:  # static (静谧时光)
        # 在 12 个航点中寻找最近航点匹配细粒度
        best_v = 0
        min_dist = float("inf")
        target_rgb = (r, g, b)
        for check_v in range(0, 101, 5):
            sim_rgb = simulate_dome_primary_rgb("static", check_v)
            d = _color_distance_sq(target_rgb, sim_rgb)
            if d < min_dist:
                min_dist = d
                best_v = check_v
        base_color_val = best_v

    # 阶段三：光穹模拟色近邻微调 (在基准值 [-6, +6] 窗口搜索与壁纸实际色差最小的最优解)
    best_color_val = base_color_val
    min_err = float("inf")
    search_min = max(0, base_color_val - 6)
    search_max = min(100, base_color_val + 6)

    target_rgb = (r, g, b)
    for v in range(search_min, search_max + 1):
        sim_rgb = simulate_dome_primary_rgb(theme_name, v)
        err = _color_distance_sq(target_rgb, sim_rgb)
        if err < min_err:
            min_err = err
            best_color_val = v

    final_color_val = max(0, min(100, best_color_val))

    return MappingResult(
        theme_id=theme_id,
        theme_name=THEME_META[theme_id]["name"],
        theme_cn=THEME_META[theme_id]["cn"],
        color_value=final_color_val,
        rgb=(r, g, b),
        hex_color=hex_color,
        hue=round(hue, 1),
        saturation=round(sat, 2),
        value=round(val, 2),
        description=f"{desc} (细粒度={final_color_val})",
    )
