#!/usr/bin/env python3
"""无边框一体化窗口与首行标题栏控制自动化测试

SPDX-License-Identifier: Apache-2.0
"""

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

from app.core import BleManager, WallpaperSyncService
from app.ui.main_window import MainWindow, DraggableHeaderBar


class TestFramelessWindow(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.win.close()
        await asyncio.sleep(0.05)

    def test_01_window_flags_is_frameless(self):
        """测试已成功剥离 Windows 系统原生冗余标题栏 (FramelessWindowHint)"""
        flags = self.win.windowFlags()
        self.assertTrue(bool(flags & Qt.FramelessWindowHint))
        self.assertTrue(self.win.testAttribute(Qt.WA_TranslucentBackground))

    def test_02_root_widget_and_header_bar_structure(self):
        """测试顶层容器与首行标题栏构件完整性"""
        root = self.win.centralWidget()
        self.assertIsNotNone(root)
        self.assertEqual(root.objectName(), "RootWidget")

        # 验证首行即为 DraggableHeaderBar，直接承载 HARMAN / KARDON SOUNDSTICKS 5
        header = root.findChild(DraggableHeaderBar)
        self.assertIsNotNone(header)

    def test_03_window_controls_min_and_close(self):
        """测试标题栏右侧最小化按钮与关闭 (收纳至托盘) 按钮功能正常"""
        self.assertIsNotNone(self.win.btn_min)
        self.assertIsNotNone(self.win.btn_close)

        self.win.show()
        self.assertTrue(self.win.isVisible())

        # 点击关闭按钮，应触发 closeEvent 隐藏至托盘
        self.win.btn_close.click()
        self.assertFalse(self.win.isVisible())


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
