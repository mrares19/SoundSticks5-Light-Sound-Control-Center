#!/usr/bin/env python3
"""主题卡片微晶绽放动效 (Micro-crystal Radial Light Bloom) 与色彩校准单元测试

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
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService
from app.ui.main_window import MainWindow, ThemeCardButton


class TestThemeCardSelection(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.win.close()
        await asyncio.sleep(0.05)

    async def test_01_all_theme_buttons_initialized(self):
        """测试 6 大官方主题卡片均已正确绑定为 ThemeCardButton 实例"""
        expected_keys = {"ocean", "aurora", "blossom", "sunrise", "fireplace", "static"}
        self.assertEqual(set(self.win.theme_buttons.keys()), expected_keys)
        for key, btn in self.win.theme_buttons.items():
            self.assertIsInstance(btn, ThemeCardButton)

    async def test_02_fireplace_color_is_warm_ember_red(self):
        """测试'雪夜炉火'微晶与光晕色彩已被校准为纯正暖红余烬色 (#FA5252)，彻底消除粉红色调 (#FDA4AF)"""
        fp_btn: ThemeCardButton = self.win.theme_buttons["fireplace"]
        color = fp_btn.accent_color
        # 暖火红: R 应显著高于 G 和 B，且红通道 > 240, 绿通道 < 100, 蓝通道 < 100
        self.assertEqual(color.name().upper(), "#FA5252")
        self.assertGreater(color.red(), 240)
        self.assertLess(color.green(), 100)
        self.assertLess(color.blue(), 100)

    async def test_03_theme_selection_triggers_bloom_animation(self):
        """测试连接前未激活状态、连接后微晶绽放与切换主题动效"""
        aurora_btn: ThemeCardButton = self.win.theme_buttons["aurora"]
        fp_btn: ThemeCardButton = self.win.theme_buttons["fireplace"]

        # 1. 未连接时处于休眠缺省态，按钮禁用，光晕为 0.0
        self.assertFalse(aurora_btn.isEnabled())
        self.assertFalse(fp_btn.isEnabled())
        self.assertEqual(aurora_btn.bloom_progress, 0.0)
        self.assertEqual(fp_btn.bloom_progress, 0.0)
        self.assertEqual(self.win.lbl_dome_theme.text(), "未连接音箱")
        self.assertEqual(self.win.lbl_dome_detail.text(), "等待设备连接 · 动效已静止")

        # 2. 模拟音箱成功连接
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.win._set_active_theme_ui("aurora", animate=False)

        self.assertTrue(aurora_btn.isEnabled())
        self.assertTrue(fp_btn.isEnabled())
        self.assertEqual(aurora_btn.bloom_progress, 1.0)
        self.assertEqual(fp_btn.bloom_progress, 0.0)

        # 3. 模拟选中雪夜炉火
        self.win._on_select_theme("fireplace")

        # 驱动 Qt 事件循环 150ms
        for _ in range(8):
            QApplication.processEvents()
            await asyncio.sleep(0.02)

        self.assertGreater(fp_btn.bloom_progress, 0.2)
        self.assertLess(aurora_btn.bloom_progress, 0.8)

        # 继续驱动直到动画完全结束 (320ms 总时长)
        for _ in range(15):
            QApplication.processEvents()
            await asyncio.sleep(0.02)

        self.assertAlmostEqual(fp_btn.bloom_progress, 1.0, delta=0.05)
        self.assertAlmostEqual(aurora_btn.bloom_progress, 0.0, delta=0.05)

        # 4. 模拟断开连接，控件重置为缺省休眠态
        self.win.ble.state.connected = False
        self.win._on_connection_updated_gui(False)
        self.assertFalse(aurora_btn.isEnabled())
        self.assertFalse(fp_btn.isEnabled())
        self.assertEqual(fp_btn.bloom_progress, 0.0)
        self.assertEqual(self.win.lbl_dome_theme.text(), "未连接音箱")

    async def test_04_card_pixmap_paint_no_exception(self):
        """测试 ThemeCardButton 的 QPainter 绘制流程完整有效，无抛错"""
        fp_btn: ThemeCardButton = self.win.theme_buttons["fireplace"]
        self.win.show()
        await asyncio.sleep(0.05)

        # 抓取未激活态画面
        fp_btn.set_active(False, animate=False)
        pix_off = fp_btn.grab()
        self.assertFalse(pix_off.isNull())
        self.assertEqual(pix_off.height(), fp_btn.height())

        # 抓取激活态画面 (光晕全绽放)
        fp_btn.set_active(True, animate=False)
        pix_on = fp_btn.grab()
        self.assertFalse(pix_on.isNull())
        self.assertEqual(pix_on.height(), fp_btn.height())


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
