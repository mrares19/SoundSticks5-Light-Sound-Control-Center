#!/usr/bin/env python3
"""阶段一验证脚本：测试壁纸多方位/区域色彩提取与两阶段映射对照

运行方式:
    python test_phase1.py
"""

import sys
import io
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.core.color_mapper import map_color_to_theme
from app.core.wallpaper_engine import WallpaperColorEngine, SamplingZone, SAMPLING_ZONE_CN


def test_live_wallpaper_zones():
    print("=" * 70)
    print(" 验证当前电脑桌面壁纸在不同方位/区域下的取色与主题决策对照")
    print("=" * 70)

    engine = WallpaperColorEngine()
    we_cfg = engine.find_wallpaper_engine_path()
    if we_cfg:
        print(f"[OK] 成功定位到 Wallpaper Engine 项目源: {we_cfg}\n")
    else:
        print("未检测到 Wallpaper Engine 配置文件，将使用系统原生壁纸源。\n")

    # 对比不同采样区域的提取结果
    zones_to_test = [
        SamplingZone.PERIMETER,  # 四周边缘（环境氛围，过滤中心主体）
        SamplingZone.CENTER,     # 屏幕中心焦点主体
        SamplingZone.FULL,       # 全屏均衡
        SamplingZone.TOP,        # 顶部区域 (天际/上方)
        SamplingZone.BOTTOM,     # 底部区域 (地面/水域)
    ]

    for zone in zones_to_test:
        label = SAMPLING_ZONE_CN[zone]
        t0 = time.perf_counter()
        rgb = engine.extract_dominant_color(zone=zone)
        cost_ms = (time.perf_counter() - t0) * 1000

        res = map_color_to_theme(*rgb)
        print(f"【{label}】 (耗时 {cost_ms:.1f}ms)")
        print(f"   提取色彩: RGB={rgb} (Hex: {res.hex_color})")
        print(f"   分析指标: 色相={res.hue:5.1f}°, 饱和度={res.saturation:.2f}, 明度={res.value:.2f}")
        print(f"   匹配结果: {res.theme_cn} (0x{res.theme_id:02X}) | 色彩微调值: {res.color_value:2d}")
        print(f"   决策理由: {res.description}")
        print("-" * 70)


def test_custom_region():
    print("\n" + "=" * 70)
    print(" 验证自定义特定范围框选提取 (例如底部水域/四周更宽边框)")
    print("=" * 70)

    engine = WallpaperColorEngine()

    # 1. 宽边缘模式 (margin=35%)
    rgb_wide = engine.extract_dominant_color(zone=SamplingZone.PERIMETER, margin_pct=0.35)
    res_wide = map_color_to_theme(*rgb_wide)
    print(f"【35% 超宽四周环境边缘】")
    print(f"   RGB={rgb_wide} ({res_wide.hex_color}) -> {res_wide.theme_cn} ({res_wide.color_value:2d}) | 色相={res_wide.hue}°")

    # 2. 自定义矩形框 (例如只抓取左下角 x:0%~40%, y:60%~100%)
    custom_box = (0.0, 0.6, 0.4, 1.0)
    rgb_custom = engine.extract_dominant_color(zone=SamplingZone.CUSTOM, custom_box=custom_box)
    res_custom = map_color_to_theme(*rgb_custom)
    print(f"\n【自定义矩形范围: 左下角区域 (x:0-40%, y:60-100%)】")
    print(f"   RGB={rgb_custom} ({res_custom.hex_color}) -> {res_custom.theme_cn} ({res_custom.color_value:2d}) | 色相={res_custom.hue}°")
    print("=" * 70)


if __name__ == "__main__":
    test_live_wallpaper_zones()
    test_custom_region()
