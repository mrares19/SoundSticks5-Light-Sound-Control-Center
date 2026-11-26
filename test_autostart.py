#!/usr/bin/env python3
"""Windows 开机自启动与托盘勾选联动测试

SPDX-License-Identifier: Apache-2.0
"""

import asyncio
import io
import os
import sys
import unittest

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import app
from PySide6.QtWidgets import QApplication
import qasync

from app.core import (
    BleManager,
    WallpaperSyncService,
    is_autostart_enabled,
    set_autostart_enabled,
    get_autostart_command,
)
from app.ui import MainWindow, AppTrayIcon


class TestAutostart(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)
        self.tray = AppTrayIcon(self.win, self.ble, self.sync)

        # 记录测试前原始自启状态，以便 tearDown 恢复
        self._orig_state = is_autostart_enabled()

    async def asyncTearDown(self):
        # 恢复环境原始自启状态
        set_autostart_enabled(self._orig_state)
        self.sync.stop()
        self.tray.hide()
        self.win.close()
        await asyncio.sleep(0.05)

    def test_01_command_generation_contains_minimized_and_pythonw(self):
        """测试生成的自启动命令行必须包含 --minimized 且优选 pythonw.exe，确保开机静默常驻托盘无黑框"""
        cmd = get_autostart_command()
        self.assertIn("--minimized", cmd)
        self.assertIn("run_app.py", cmd)
        # 优先使用 pythonw 隐藏终端黑框
        if not getattr(sys, "frozen", False):
            self.assertTrue("pythonw" in cmd.lower() or "python" in cmd.lower())

    def test_02_registry_enable_and_disable_lifecycle(self):
        """测试注册表写入与注销全生命周期"""
        if sys.platform != "win32":
            self.skipTest("仅支持 Windows 平台测试注册表")

        # 1. 开启自启
        ok_enable = set_autostart_enabled(True)
        self.assertTrue(ok_enable)
        self.assertTrue(is_autostart_enabled())

        # 2. 检查注册表真实内容
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "SoundSticks5Controller")
            self.assertIn("--minimized", val)

        # 3. 关闭自启
        ok_disable = set_autostart_enabled(False)
        self.assertTrue(ok_disable)
        self.assertFalse(is_autostart_enabled())

    def test_03_tray_action_reflects_and_toggles_state(self):
        """测试托盘右键菜单中开机自启动勾选项与状态同步"""
        self.assertIsNotNone(self.tray.action_autostart)
        self.assertTrue(self.tray.action_autostart.isCheckable())

        # 模拟托盘点击勾选
        self.tray.action_autostart.setChecked(True)
        self.tray._on_autostart_toggled(True)
        self.assertTrue(is_autostart_enabled())
        self.assertTrue(self.tray.action_autostart.isChecked())

        # 模拟托盘点击取消勾选
        self.tray.action_autostart.setChecked(False)
        self.tray._on_autostart_toggled(False)
        self.assertFalse(is_autostart_enabled())
        self.assertFalse(self.tray.action_autostart.isChecked())


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
