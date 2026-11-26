#!/usr/bin/env python3
"""自适应跟随状态同步一致性与防误触发自动化测试脚本

验证目标：
1. UI 界面按钮与系统托盘菜单双向完全同步（点击 UI 按钮托盘打勾改变，点击托盘菜单 UI 按钮随之改变）
2. 启动时两者默认状态一致（同开或同关）
3. 开启自适应跟随后，后台轮询任务自动处于运行状态，无需手动改动方位
4. 关闭自适应跟随后，重新选取色方位不会主动向音箱发送变色指令，仅更新色卡预览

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

from app.core import BleManager, WallpaperSyncService, SamplingZone, SAMPLING_ZONE_CN
from app.ui import MainWindow, AppTrayIcon


class TestSyncConsistency(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble, interval=1.0, zone=SamplingZone.PERIMETER)
        # 默认启动自适应任务
        self.sync.start()

        self.win = MainWindow(self.ble, self.sync)
        self.tray = AppTrayIcon(self.win, self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.tray.hide()
        self.win.close()
        await asyncio.sleep(0.05)

    async def test_01_initial_state_consistent(self):
        """测试未连接音箱时，默认自适应跟随关闭、禁用，且UI与托盘状态完全一致"""
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.sync.is_running)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertFalse(self.tray.action_sync.isEnabled())
        self.assertFalse(self.win.btn_sync_toggle.isEnabled())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")
        self.assertEqual(self.win.btn_sync_toggle.property("class"), "")

    async def test_02_toggle_from_ui_updates_tray(self):
        """测试连接后在 UI 界面点击开启/关闭，托盘打勾与后台任务双向同步"""
        # 模拟连接成功
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)
        self.assertTrue(self.win.btn_sync_toggle.isEnabled())
        self.assertTrue(self.tray.action_sync.isEnabled())

        # 点击 UI 按钮开启
        self.win._on_sync_toggle_clicked()
        await asyncio.sleep(0.05)

        self.assertTrue(self.sync.is_enabled)
        self.assertTrue(self.sync.is_running)
        self.assertTrue(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 开启")
        self.assertEqual(self.win.btn_sync_toggle.property("class"), "Primary")

        # 再次点击 UI 按钮关闭
        self.win._on_sync_toggle_clicked()
        await asyncio.sleep(0.05)

        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.sync.is_running)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")
        self.assertEqual(self.win.btn_sync_toggle.property("class"), "")

    async def test_03_toggle_from_tray_updates_ui_and_disconnect_resets(self):
        """测试在托盘右键菜单开启/关闭同步，以及音响断开时自动关闭并重置状态"""
        # 模拟连接成功
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)

        # 在托盘勾选开启
        self.tray.action_sync.setChecked(True)
        self.tray._on_sync_action_toggled(True)
        await asyncio.sleep(0.05)

        self.assertTrue(self.sync.is_enabled)
        self.assertTrue(self.sync.is_running)
        self.assertTrue(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 开启")
        self.assertEqual(self.win.btn_sync_toggle.property("class"), "Primary")

        # 模拟音箱断开连接
        self.win.ble.state.connected = False
        self.win._on_connection_updated_gui(False)
        self.tray._on_conn_updated_gui(False)
        await asyncio.sleep(0.05)

        # 断开后自适应跟随必须默认关闭并禁用
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.sync.is_running)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertFalse(self.tray.action_sync.isEnabled())
        self.assertFalse(self.win.btn_sync_toggle.isEnabled())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")

    async def test_04_zone_change_when_disabled_does_not_command_speaker(self):
        """测试关闭自适应跟随后，重新选取色方位模式绝不主动控制音箱变色"""
        # 关闭自适应
        self.sync.stop()
        await asyncio.sleep(0.05)
        self.assertFalse(self.sync.is_enabled)

        # 模拟音箱当前已连接且处于某特定状态
        self.ble.state.connected = True
        self.ble.state.theme_name = "fireplace"
        self.ble.state.theme_color = 72

        # 记录下发指令调用次数
        command_sent = False

        async def mock_set_color(theme, val):
            nonlocal command_sent
            command_sent = True
            return True

        self.ble.set_color = mock_set_color

        # 模拟在下拉菜单选择底部区域
        self.win.combo_zone.setCurrentIndex(4) # 底部区域
        self.win._on_zone_combo_changed(4)
        await asyncio.sleep(0.1)

        # 验证：因为自适应关闭，绝不允许向音箱下发 set_color！
        self.assertFalse(command_sent)

    async def test_05_sync_toggle_on_immediately_refreshes_lighting(self):
        """测试每次开启自适应跟随时，立即向音箱发送灯效刷新指令，无需手动重选取色方位"""
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)

        # 确保初始为关闭状态
        self.sync.stop()
        self.assertFalse(self.sync.is_enabled)

        # 捕获发送的指令
        sent_commands = []

        async def mock_set_color(theme, val):
            sent_commands.append((theme, val))
            return True

        self.ble.set_color = mock_set_color

        # 模拟用户点击开启自适应跟随
        self.win._on_sync_toggle_clicked()
        await asyncio.sleep(0.15)

        # 验证：开启后立即触发了向音箱发送的主题与色彩指令，无需重选方位
        self.assertTrue(self.sync.is_enabled)
        self.assertGreater(len(sent_commands), 0)
        theme_sent, color_sent = sent_commands[0]
        # 验证发送的为有效主题与色彩参数
        self.assertIn(theme_sent, {"ocean", "aurora", "blossom", "sunrise", "fireplace", "static"})
        self.assertGreaterEqual(color_sent, 0)

    async def test_06_sampling_zone_labels_have_no_sky_or_water_parentheses(self):
        """测试取色方位模式中的顶部和底部选项无天际/水面括号描述"""
        top_text = SAMPLING_ZONE_CN[SamplingZone.TOP]
        bottom_text = SAMPLING_ZONE_CN[SamplingZone.BOTTOM]

        self.assertEqual(top_text, "顶部区域")
        self.assertEqual(bottom_text, "底部区域")
        self.assertNotIn("天际", top_text)
        self.assertNotIn("上方", top_text)
        self.assertNotIn("水面", bottom_text)
        self.assertNotIn("下方", bottom_text)
        self.assertNotIn("水体", bottom_text)

    async def test_07_manual_theme_selection_auto_disables_sync(self):
        """测试手动选择某一个灯效主题时（UI卡片或托盘菜单），自动关闭壁纸自适应跟随"""
        self.win.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        self.tray._on_conn_updated_gui(True)

        # 1. 开启自适应跟随
        self.win._on_sync_toggle_clicked()
        await asyncio.sleep(0.05)
        self.assertTrue(self.sync.is_enabled)
        self.assertTrue(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 开启")

        # 2. 用户在 UI 界面手动点击选择"雪夜炉火"主题
        self.win._on_select_theme("fireplace")
        await asyncio.sleep(0.05)

        # 验证：自适应跟随必须自动关闭，且UI与托盘菜单同步切为关闭态
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")
        self.assertEqual(self.win.btn_sync_toggle.property("class"), "")

        # 3. 再次在托盘开启自适应跟随
        self.tray._on_sync_action_toggled(True)
        await asyncio.sleep(0.05)
        self.assertTrue(self.sync.is_enabled)

        # 4. 用户在托盘菜单手动选择"碧波荡漾"主题
        self.tray._on_theme_selected("ocean")
        await asyncio.sleep(0.05)

        # 验证：自适应跟随同样必须自动关闭
        self.assertFalse(self.sync.is_enabled)
        self.assertFalse(self.tray.action_sync.isChecked())
        self.assertEqual(self.win.btn_sync_toggle.text(), "自适应跟随: 关闭")


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
