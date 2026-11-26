#!/usr/bin/env python3
"""Harman Kardon SoundSticks 5 黑色水晶控制程序启动入口

运行模式：
- 桌面 UI 控制台 + Windows 系统托盘常驻 (Hybrid A+C 架构)
- 支持 Wallpaper Engine / 桌面壁纸自适应灯效联动
- 烟熏黑晶磨砂质感视觉，60fps 水晶光穹数字孪生动效

命令行参数：
  --minimized / --tray   启动时直接最小化到系统托盘（适合开机自启）
  --zone                 采样区域: perimeter (默认四周边缘) | center | full | top | bottom | left | right
  --interval             壁纸检测间隔秒数 (默认 1.5)
  --device               目标音箱 BLE MAC 地址 (可选，默认自动广播发现)

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import argparse
import asyncio
import os
import signal
import sys
import warnings

# 过滤 soundcard 库底层 WASAPI 回环缓冲区丢包重置引发的无害警告
warnings.filterwarnings("ignore", message=".*data discontinuity in recording.*")
try:
    from soundcard import SoundcardRuntimeWarning
    warnings.filterwarnings("ignore", category=SoundcardRuntimeWarning)
except ImportError:
    pass

# 保证控制台与标准输出编码正确，同时适配 PyInstaller GUI 无控制台 (noconsole) 模式
if sys.platform == "win32":
    import io
    if sys.stdout is None:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    elif hasattr(sys.stdout, "buffer"):
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        except Exception:
            pass

    if sys.stderr is None:
        try:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
        except Exception:
            pass
    elif hasattr(sys.stderr, "buffer"):
        try:
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
        except Exception:
            pass

# 引入核心库前执行 DLL 加载保障
if sys.platform == "win32" and getattr(sys, "frozen", False):
    bundle_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    os.environ["PATH"] = bundle_dir + ";" + os.environ.get("PATH", "")
    if hasattr(os, "add_dll_directory"):
        for d in [bundle_dir, os.path.join(bundle_dir, "shiboken6"), os.path.join(bundle_dir, "PySide6")]:
            if os.path.isdir(d):
                try:
                    os.add_dll_directory(d)
                except Exception:
                    pass

import app
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService, SamplingZone
from app.ui import MainWindow, AppTrayIcon


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Harman Kardon SoundSticks 5 Black Edition Desktop Controller",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--minimized", "--tray",
        action="store_true",
        help="启动时直接常驻系统托盘，不弹出主窗口",
    )
    parser.add_argument(
        "--zone",
        type=str,
        default="perimeter",
        choices=["perimeter", "center", "full", "top", "bottom", "left", "right"],
        help="壁纸取色区域，默认 perimeter (优先四周环境色，避开中心主体)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.5,
        help="壁纸自适应采样轮询间隔（秒）",
    )
    parser.add_argument(
        "--device",
        type=str,
        default=None,
        help="指定目标 SoundSticks 5 的 BLE MAC 地址（默认自动动态扫描发现）",
    )
    return parser.parse_args()


async def main_async(args: argparse.Namespace):
    """异步主程序入口"""
    # 1. 映射命令行取色模式
    zone_mapping = {
        "perimeter": SamplingZone.PERIMETER,
        "center": SamplingZone.CENTER,
        "full": SamplingZone.FULL,
        "top": SamplingZone.TOP,
        "bottom": SamplingZone.BOTTOM,
        "left": SamplingZone.LEFT,
        "right": SamplingZone.RIGHT,
    }
    sampling_zone = zone_mapping.get(args.zone.lower(), SamplingZone.PERIMETER)

    # 2. 实例化底层核心服务
    ble_manager = BleManager(target_address=args.device)
    sync_service = WallpaperSyncService(
        ble_manager=ble_manager,
        interval=args.interval,
        zone=sampling_zone,
    )
    # 默认启动自适应跟随后台轮询任务
    sync_service.start()

    # 3. 实例化桌面 GUI 与系统托盘
    main_window = MainWindow(ble_manager=ble_manager, sync_service=sync_service)
    tray_icon = AppTrayIcon(
        main_window=main_window,
        ble_manager=ble_manager,
        sync_service=sync_service,
    )
    tray_icon.show()

    # 4. 根据启动参数决定初始窗口显隐
    if not args.minimized:
        main_window.show()
    else:
        print("[Launcher] 以托盘常驻模式启动，可在右下角任务栏托盘查看与控制。")

    # 5. 后台触发蓝牙自动连接与握手
    connect_task = asyncio.create_task(ble_manager.ensure_connected())

    # 6. 等待应用退出事件
    app_instance = QApplication.instance()
    exit_future = asyncio.get_running_loop().create_future()

    def on_about_to_quit():
        if not exit_future.done():
            exit_future.set_result(True)

    app_instance.aboutToQuit.connect(on_about_to_quit)

    try:
        await exit_future
    finally:
        print("\n[Launcher] 正在清理退出...")
        sync_service.stop()
        if not connect_task.done():
            connect_task.cancel()
        await ble_manager.disconnect()
        print("[Launcher] 程序安全退出。")


def main():
    args = parse_arguments()

    # Windows 任务栏独立应用标识 (确保任务栏显示独立图标而非通用 Python 图标)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("HarmanKardon.SoundStick5.Controller")
        except Exception:
            pass

    # 创建 Qt 应用实例
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("SoundStick 5 声光控制中心")
    qt_app.setApplicationDisplayName("SoundStick 5 声光控制中心")
    qt_app.setOrganizationName("Harman Kardon Community")

    if getattr(sys, "frozen", False):
        base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    icon_path = os.path.join(base_dir, "resources", "soundsticks5.ico")
    if os.path.exists(icon_path):
        from PySide6.QtGui import QIcon
        qt_app.setWindowIcon(QIcon(icon_path))

    # 核心：关闭主窗口时不退出应用，而是由系统托盘继续承载常驻 (A+C 架构)
    qt_app.setQuitOnLastWindowClosed(False)

    # 启用 qasync 异步事件循环整合
    event_loop = qasync.QEventLoop(qt_app)
    asyncio.set_event_loop(event_loop)

    # 处理 Ctrl+C 信号
    def sigint_handler(*_):
        print("\n[Launcher] 捕获中断信号，正在退出...")
        qt_app.quit()

    try:
        signal.signal(signal.SIGINT, sigint_handler)
    except Exception:
        pass

    with event_loop:
        try:
            event_loop.run_until_complete(main_async(args))
        except (asyncio.CancelledError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    main()
