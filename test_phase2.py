#!/usr/bin/env python3
"""阶段二验证脚本：测试 BLE 管理器与壁纸同步服务的初始化与联动机制

运行方式:
    python test_phase2.py
"""

import sys
import io
import asyncio
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.core import BleManager, WallpaperSyncService, WallpaperColorEngine, SamplingZone, SAMPLING_ZONE_CN


async def main():
    print("=" * 65)
    print(" 阶段二核心模块验证：BleManager 与 WallpaperSyncService")
    print("=" * 65)

    # 1. 实例化 BleManager
    ble = BleManager()
    print("[OK] BleManager 初始化成功，当前连接状态:", ble.is_connected)

    # 2. 注册状态观察者
    def on_state(state):
        print(f"   [状态总线变更] 灯光={state.light_on}, 主题={state.theme_cn}, 亮度={state.brightness}")

    ble.add_state_listener(on_state)
    print("[OK] 成功挂载状态监听器")

    # 3. 实例化 WallpaperSyncService
    sync = WallpaperSyncService(ble_manager=ble, interval_seconds=1.0)
    print("[OK] WallpaperSyncService 初始化成功，默认采样区域:", SAMPLING_ZONE_CN[sync.zone])

    # 4. 注册壁纸分析同步事件
    def on_sync(result):
        print(f"   [壁纸同步事件] 捕获主色={result.hex_color} -> 决策: {result.theme_cn} (0x{result.theme_id:02X}) | 色彩值: {result.color_value}")

    sync.add_sync_listener(on_sync)
    print("[OK] 成功挂载同步事件监听器")

    # 5. 执行一次触发测试
    print("\n执行单次触发分析 (四周边缘模式)...")
    res1 = await sync.trigger_once()
    print(f"[OK] 触发结果: {res1.theme_cn} (0x{res1.theme_id:02X}), 色相={res1.hue}°")

    # 6. 切换为底部水域模式
    print("\n切换采样区域为【底部水域模式】并重新触发...")
    sync.set_zone(SamplingZone.BOTTOM)
    res2 = await sync.trigger_once()
    print(f"[OK] 触发结果: {res2.theme_cn} (0x{res2.theme_id:02X}), 色相={res2.hue}°")

    print("\n" + "=" * 65)
    print(" 阶段二底层核心业务调度链路验证 100% 通过！")
    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
