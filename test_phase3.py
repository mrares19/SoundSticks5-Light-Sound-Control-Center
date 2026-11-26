#!/usr/bin/env python3
"""Phase 3 综合集成与端到端自动化测试脚本

测试内容：
1. UI 架构与系统托盘初始化 (MainWindow, AppTrayIcon, AnimatedDomeWidget)
2. 关闭拦截与最小化到托盘行为验证
3. 托盘右键菜单项与灯效主题子菜单完整性
4. 动态黑晶发光图标生成 (QIcon & QPixmap)
5. 异步状态总线与 GUI 桥接信号验证 (BLE 状态与取色联动)
6. 优雅退出流程

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import asyncio
import io
import sys
import unittest

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import app
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService, SpeakerState, MappingResult, SamplingZone
from app.ui import MainWindow, AppTrayIcon, AnimatedDomeWidget


class TestPhase3Integration(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        # 确保 QApplication 单例存在
        self.app = QApplication.instance()
        if not self.app:
            self.app = QApplication([])
        self.app.setQuitOnLastWindowClosed(False)

        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble, interval=1.0, zone=SamplingZone.PERIMETER)
        self.window = MainWindow(self.ble, self.sync)
        self.tray = AppTrayIcon(self.window, self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.tray.hide()
        self.window.close()
        await asyncio.sleep(0.05)

    async def test_01_components_instantiation(self):
        """测试核心 UI 与托盘组件是否无缝初始化"""
        self.assertIsNotNone(self.window)
        self.assertIsNotNone(self.tray)
        self.assertIsInstance(self.window.dome_widget, AnimatedDomeWidget)
        self.assertFalse(self.window.isVisible())

        # 显示主窗口
        self.window.show()
        await asyncio.sleep(0.05)
        self.assertTrue(self.window.isVisible())

    async def test_02_close_event_minimizes_to_tray(self):
        """测试点击关闭按钮是否被拦截并隐藏到托盘而非销毁退出"""
        self.window.show()
        self.assertTrue(self.window.isVisible())

        # 模拟点击 X 按钮
        self.window.close()
        await asyncio.sleep(0.05)

        # 应当被隐藏而不是销毁
        self.assertFalse(self.window.isVisible())

        # 模拟通过托盘唤醒
        self.tray._show_main_window()
        await asyncio.sleep(0.05)
        self.assertTrue(self.window.isVisible())

    async def test_03_tray_menu_structure(self):
        """测试托盘右键菜单项与主题子菜单完整性"""
        menu = self.tray.contextMenu()
        self.assertIsNotNone(menu)
        actions = menu.actions()

        # 验证关键菜单项存在
        action_texts = [a.text() for a in actions if a.text()]
        self.assertTrue(any("SoundSticks 5" in t for t in action_texts))
        self.assertTrue(any("显示主控制面板" in t for t in action_texts))
        self.assertTrue(any("开灯" in t or "关灯" in t for t in action_texts))
        self.assertTrue(any("桌面壁纸自适应跟随" in t for t in action_texts))
        self.assertTrue(any("刷新设备状态" in t for t in action_texts))
        self.assertTrue(any("开机自启动" in t for t in action_texts))
        self.assertTrue(any("退出程序" in t for t in action_texts))

        # 验证 6 大主题子菜单项
        self.assertEqual(len(self.tray.theme_actions), 6)
        expected_themes = {"ocean", "aurora", "blossom", "sunrise", "fireplace", "static"}
        self.assertEqual(set(self.tray.theme_actions.keys()), expected_themes)

    async def test_04_crystal_icon_generation(self):
        """测试黑曜晶石图标生成器与发光着色"""
        icon_off = self.tray._create_crystal_icon("#06B6D4", active=False)
        self.assertFalse(icon_off.isNull())

        icon_on = self.tray._create_crystal_icon("#10B981", active=True)
        self.assertFalse(icon_on.isNull())

    async def test_05_state_signal_propagation(self):
        """测试蓝牙状态推送到 UI 与托盘的端到端联动"""
        test_state = SpeakerState(
            connected=True,
            light_on=True,
            theme_name="aurora",
            theme_cn="极光幻境",
            theme_color=65,
            brightness=80,
            volume=45,
        )

        # 触发底层状态更新广播
        self.ble.state = test_state
        self.ble._notify_state_change()
        await asyncio.sleep(0.1)

        # 检查主面板与光穹渲染器是否同步
        self.assertEqual(self.window.slider_bri.value(), 80)
        self.assertEqual(self.window.slider_color.value(), 65)
        self.assertEqual(self.window.slider_volume.value(), 45)
        self.assertEqual(self.window.lbl_dome_theme.text(), "极光幻境")
        self.assertEqual(self.window.dome_widget.current_theme, "aurora")

        # 检查托盘右键菜单中极光主题是否勾选
        aurora_action = self.tray.theme_actions["aurora"]
        self.assertTrue(aurora_action.isChecked())


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
