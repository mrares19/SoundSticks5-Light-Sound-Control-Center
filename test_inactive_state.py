#!/usr/bin/env python3
"""未激活与断开连接状态（滑块归零、暗淡视觉、自适应跟随默认关闭及联动重置）单元测试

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
from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService, SpeakerState
from app.ui import MainWindow, AppTrayIcon


class TestInactiveAndDisconnectedState(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble, interval=1.0)
        self.win = MainWindow(self.ble, self.sync)
        self.tray = AppTrayIcon(self.win, self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.tray.hide()
        self.win.close()
        await asyncio.sleep(0.05)

    async def test_01_disconnected_initial_state_sliders_zero_and_sync_off(self):
        """测试初始未连接状态下：所有滑块归零变暗，自适应跟随默认关闭并禁用"""
        # 1. 细粒度色彩滑块、全局亮度滑块、硬件音量滑块必须禁用且归零
        self.assertFalse(self.win.slider_color.isEnabled())
        self.assertEqual(self.win.slider_color.value(), 0)
        self.assertEqual(self.win.lbl_color_val.text(), "--")

        self.assertFalse(self.win.slider_bri.isEnabled())
        self.assertEqual(self.win.slider_bri.value(), 0)
        self.assertEqual(self.win.lbl_bri_val.text(), "--")

        self.assertFalse(self.win.slider_volume.isEnabled())
        self.assertEqual(self.win.slider_volume.value(), 0)
        self.assertEqual(self.win.lbl_vol_val.text(), "--")

        # 2. 第三控制块（自适应流光）必须未激活且默认关闭
        self.assertFalse(self.win.btn_sync_toggle.isEnabled())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")
        self.assertFalse(self.win.combo_zone.isEnabled())
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.tray.action_sync.isEnabled())
        self.assertFalse(self.tray.action_sync.isChecked())

        # 3. 第一控制块（官方主题卡片）全部禁用且无绽放
        for btn in self.win.theme_buttons.values():
            self.assertFalse(btn.isEnabled())
            self.assertEqual(btn.bloom_progress, 0.0)

        # 4. 左侧光穹处于休眠态
        self.assertFalse(self.win.dome_widget.is_connected)
        self.assertEqual(self.win.lbl_dome_theme.text(), "未连接音箱")
        self.assertEqual(self.win.lbl_dome_detail.text(), "等待设备连接 · 动效已静止")

    async def test_02_connection_activates_and_restores_slider_positions(self):
        """测试音箱连接后：控件激活，滑块恢复至音箱状态位置，自适应流光可配置但默认关闭"""
        # 模拟设备状态
        self.win.ble.state.connected = True
        self.win.ble.state.theme_name = "aurora"
        self.win.ble.state.theme_color = 65
        self.win.ble.state.brightness = 90
        self.win.ble.state.volume = 40

        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)
        await asyncio.sleep(0.05)

        # 滑块激活并恢复真实物理参数
        self.assertTrue(self.win.slider_color.isEnabled())
        self.assertEqual(self.win.slider_color.value(), 65)
        self.assertEqual(self.win.lbl_color_val.text(), "65")

        self.assertTrue(self.win.slider_bri.isEnabled())
        self.assertEqual(self.win.slider_bri.value(), 90)
        self.assertEqual(self.win.lbl_bri_val.text(), "90%")

        self.assertTrue(self.win.slider_volume.isEnabled())
        self.assertEqual(self.win.slider_volume.value(), 40)
        self.assertEqual(self.win.lbl_vol_val.text(), "40%")

        # 自适应流光激活可点击，但默认依然是关闭状态
        self.assertTrue(self.win.btn_sync_toggle.isEnabled())
        self.assertTrue(self.win.combo_zone.isEnabled())
        self.assertFalse(self.sync.is_enabled)
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")

    async def test_03_disconnect_resets_sliders_to_zero_and_forces_sync_off(self):
        """测试断开音响时：开启中的自适应跟随自动关闭，滑块归零变暗，光穹重归休眠态"""
        # 1. 先置于连接状态
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)

        # 2. 用户在连接状态下开启自适应跟随
        self.win._on_sync_toggle_clicked()
        await asyncio.sleep(0.05)
        self.assertTrue(self.sync.is_enabled)
        self.assertTrue(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 开启")

        # 3. 此时断开音响
        self.win.ble.state.connected = False
        self.win._on_connection_updated_gui(False)
        self.tray._on_conn_updated_gui(False)
        await asyncio.sleep(0.05)

        # 4. 验证断开后状态
        # 自适应跟随被强制关闭并禁用
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertFalse(self.tray.action_sync.isEnabled())
        self.assertFalse(self.win.btn_sync_toggle.isEnabled())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")
        self.assertFalse(self.win.combo_zone.isEnabled())

        # 滑块全部归零，标签变缺省
        self.assertFalse(self.win.slider_color.isEnabled())
        self.assertEqual(self.win.slider_color.value(), 0)
        self.assertEqual(self.win.lbl_color_val.text(), "--")

        self.assertFalse(self.win.slider_bri.isEnabled())
        self.assertEqual(self.win.slider_bri.value(), 0)
        self.assertEqual(self.win.lbl_bri_val.text(), "--")

        self.assertFalse(self.win.slider_volume.isEnabled())
        self.assertEqual(self.win.slider_volume.value(), 0)
        self.assertEqual(self.win.lbl_vol_val.text(), "--")

        # 光穹静止
        self.assertFalse(self.win.dome_widget.is_connected)
        self.assertEqual(self.win.lbl_dome_theme.text(), "未连接音箱")


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
