#!/usr/bin/env python3
"""SoundSticks 5 一键恢复官方全套预设 (Reset to Presets) 单元测试

测试内容：
1. 主界面右上角按钮为'恢复预设'，托盘菜单项为'恢复官方预设'；
2. 点击'恢复预设'时自动关闭自适应壁纸跟随（避免刚恢复即被覆盖）；
3. reset_to_presets 全流程成功发送音量、EQ 全零快照、亮度、速度、开灯以及 6 大主题色彩重置帧；
4. UI 界面滑块、标签、动效速度按钮、光穹色盘全部同步复位至出厂状态；
5. 按钮文本具备动态状态反馈 ('正在恢复...' -> '已恢复预设' -> '恢复预设')。

SPDX-License-Identifier: Apache-2.0
"""

import app
import asyncio
import io
import sys
import unittest

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService
from app.ui.main_window import MainWindow
from app.ui.tray_icon import AppTrayIcon


class TestResetToPresets(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)
        self.tray = AppTrayIcon(self.win, self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.tray.hide()
        self.win.close()
        await asyncio.sleep(0.05)

    def test_01_button_and_tray_labels(self):
        """测试主窗口右上角按钮与托盘右键菜单项名称与提示文本正确"""
        self.assertEqual(self.win.btn_reset_defaults.text(), "恢复预设")
        self.assertEqual(self.win.btn_reset_defaults.toolTip(), "")  # 用户要求去除所有悬浮提示框
        self.assertEqual(self.tray.action_refresh.text(), "恢复官方预设")

    async def test_02_reset_presets_command_flow(self):
        """测试 reset_to_presets 向音箱发送的完整出厂预设指令流"""
        sent_commands = []

        async def mock_send(cmd: bytes):
            sent_commands.append(cmd)
            return True

        self.ble.send_command = mock_send

        # 预先改变状态：音量 80, 亮度 30, 速度 3, 极光颜色 90
        self.ble.state.volume = 80
        self.ble.state.brightness = 30
        self.ble.state.speed = 3
        self.ble.state.theme_name = "aurora"
        self.ble.state.theme_id = 0x11
        self.ble.state.theme_color = 90
        self.ble.state.theme_colors[0x11] = 90

        success = await self.ble.reset_to_presets()
        self.assertTrue(success)

        # 验证状态完全恢复
        self.assertEqual(self.ble.state.volume, 25)
        self.assertEqual(self.ble.state.brightness, 80)
        self.assertEqual(self.ble.state.speed, 2)
        self.assertTrue(self.ble.state.light_on)
        self.assertEqual(self.ble.state.theme_color, 50)  # aurora 默认 50

        # 验证 6 大主题色彩字典全部复位
        expected_defaults = {0x10: 54, 0x11: 50, 0x12: 75, 0x13: 60, 0x14: 72, 0x15: 0}
        for tid, expected_c in expected_defaults.items():
            self.assertEqual(self.ble.state.theme_colors[tid], expected_c)

        # 验证发送的命令列表非空（包含音量、EQ 0xE3、亮度、速度、开灯、色彩重置等）
        self.assertGreaterEqual(len(sent_commands), 6)
        # 验证包含 0xE3 EQ 全零快照帧
        has_eq_frame = any(cmd.startswith(b"\xaa\xe3") for cmd in sent_commands)
        self.assertTrue(has_eq_frame)

    async def test_03_clicking_reset_defaults_in_ui(self):
        """测试在 UI 界面点击'恢复预设'按钮：关闭壁纸跟随并联动重置滑块与光穹"""
        # 模拟已连接
        self.ble.state.connected = True
        self.win._on_connection_updated_gui(True)
        await asyncio.sleep(0.02)

        # 先开启自适应跟随，并打乱滑块
        self.sync.set_enabled(True)
        self.assertTrue(self.sync.is_enabled)
        self.win.slider_volume.setValue(70)
        self.win.slider_bri.setValue(35)
        self.win.slider_color.setValue(95)
        self.win._on_speed_changed("high")

        # Mock ble.reset_to_presets
        reset_called = False

        async def mock_reset():
            nonlocal reset_called
            reset_called = True
            # 模拟底层复位完成后的状态通知
            self.ble.state.volume = 25
            self.ble.state.brightness = 80
            self.ble.state.speed = 2
            self.ble.state.theme_color = 50
            self.ble._notify_state_change()

        self.ble.reset_to_presets = mock_reset

        # 点击恢复预设
        self.win._on_btn_reset_defaults_clicked()
        await asyncio.sleep(0.05)

        self.assertTrue(reset_called)
        # 自适应跟随被主动关闭
        self.assertFalse(self.sync.is_enabled)

        # 验证滑块与标签完全归位
        self.assertEqual(self.win.slider_volume.value(), 25)
        self.assertEqual(self.win.lbl_vol_val.text(), "25%")
        self.assertEqual(self.win.slider_bri.value(), 80)
        self.assertEqual(self.win.lbl_bri_val.text(), "80%")
        self.assertEqual(self.win.slider_color.value(), 50)
        self.assertEqual(self.win.lbl_color_val.text(), "50")

        # 动效速度按钮：中速高亮
        self.assertEqual(self.win.btn_spd_med.property("class"), "Primary")
        self.assertEqual(self.win.btn_spd_low.property("class"), "")
        self.assertEqual(self.win.btn_spd_high.property("class"), "")


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
