#!/usr/bin/env python3
"""专门测试滑块抽搐与色彩归零 Bug 修复的验证脚本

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

from app.core import BleManager, WallpaperSyncService, SpeakerState, SamplingZone
from app.ui import MainWindow
from ss5_protocol import encode_frame, encode_tlvs, TLV


class TestSliderBugFix(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble, interval=1.0, zone=SamplingZone.PERIMETER)
        self.win = MainWindow(self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.win.close()
        await asyncio.sleep(0.05)

    async def test_01_multi_0x4c_tags_do_not_reset_color_to_zero(self):
        """测试灯光上报帧包含 6 个主题色彩时，当前主题色彩绝不会被末尾的 0x15 (静谧时光, 0) 覆盖"""
        self.ble.state.theme_id = 0x11 # 极光幻境
        self.ble.state.theme_name = "aurora"
        self.ble.state.theme_color = 85

        # 构造模拟的真实音箱 CMD 0x32 响应帧：包含 6 个主题的色彩记录
        # 最后一个是 0x15 (静谧时光), 值为 0
        tlvs = [
            TLV(0x99, bytes([1])),           # 灯开
            TLV(0x45, bytes([80])),          # 亮度 80%
            TLV(0x4D, bytes([2])),           # 中速
            TLV(0x4F, bytes([0x11])),        # 当前主题: 极光幻境
            TLV(0x4C, bytes([0x10, 54])),    # 碧波微澜 54
            TLV(0x4C, bytes([0x11, 85])),    # 极光幻境 85
            TLV(0x4C, bytes([0x12, 75])),    # 落英缤纷 75
            TLV(0x4C, bytes([0x13, 60])),    # 旭日东升 60
            TLV(0x4C, bytes([0x14, 72])),    # 雪夜炉火 72
            TLV(0x4C, bytes([0x15, 0])),     # 静谧时光 0 (旧代码会错误取这个 0)
        ]
        body = b"\x00" + encode_tlvs(tlvs)
        raw_frame = encode_frame(0x32, body)

        # 触发 notification 处理
        self.ble._notification_handler(None, bytearray(raw_frame))

        # 验证：当前主题色彩必须依然是 85，绝不能变成 0！
        self.assertEqual(self.ble.state.theme_color, 85)
        self.assertEqual(self.ble.state.theme_colors[0x11], 85)
        self.assertEqual(self.ble.state.theme_colors[0x15], 0)

    async def test_02_is_slider_down_protects_against_twitching(self):
        """测试当用户手指按住滑块拖拽时 (isSliderDown=True)，后台到来的蓝牙通知绝不能强制 setValue 导致抽搐"""
        self.win.slider_color.setValue(40)

        # 模拟用户按住滑块正在拖动到 75
        self.win.slider_color.setSliderDown(True)
        self.win.slider_color.setValue(75)

        # 此时模拟后台突然推送了一个旧状态 (例如 40)
        old_state = SpeakerState(
            connected=True,
            light_on=True,
            theme_name="aurora",
            theme_id=0x11,
            theme_color=40,
        )
        self.win._on_state_updated_gui(old_state)

        # 验证：因为用户还在拖拽 (isSliderDown=True)，滑块值绝不能被旧状态拉回到 40！
        self.assertEqual(self.win.slider_color.value(), 75)

        # 模拟用户松开手指
        self.win.slider_color.setSliderDown(False)

        # 此时新状态到来可以正常更新
        new_state = SpeakerState(
            connected=True,
            light_on=True,
            theme_name="aurora",
            theme_id=0x11,
            theme_color=80,
        )
        self.win._on_state_updated_gui(new_state)
        self.assertEqual(self.win.slider_color.value(), 80)

    async def test_03_slider_released_flushes_pending_command(self):
        """测试用户松开滑块时立即发送最终目标值"""
        self.win.slider_color.setValue(66)
        self.win._on_color_slider_changed(66)
        self.assertEqual(self.win._pending_color, 66)

        # 模拟松手
        self.win._on_color_slider_released()
        # 验证缓冲区已被清空并下发
        self.assertIsNone(self.win._pending_color)


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
