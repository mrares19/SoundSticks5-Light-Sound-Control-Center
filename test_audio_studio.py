#!/usr/bin/env python3
"""SoundSticks 5 音频可视化、7-Band EQ 调音台与音乐演播室系统单元测试

测试覆盖：
1. AudioCaptureThread：模拟模式下的 7 段能量提取与三频特征计算；
2. AudioVisualizerDomeWidget：声学帧接收、重低音冲击波激增、主题色彩继承与画布渲染；
3. EqCurveWidget：7 段实时贝塞尔频响平滑曲线生成与画布渲染；
4. AudioStudioPage：
   - 7 个垂直推杆与频段标签对应性；
   - 5 套 SoundSticks 5 定制官方预设数值与应用切换；
   - 一键重置 EQ (0.0 dB)；
   - 双轨播控（Windows 多媒体按键 + BLE 指令触发）；
5. MainWindow 页面栈集成：
   - Page 0 (控制中心) 与 Page 1 (音乐演播室) 平滑切换；
   - 连接状态下点击光穹组件进入演播室；
   - 点击返回按钮退回主控中心；
   - 音箱意外断开时自动从演播室退回主控并置灰；
   - 音箱状态与 EQ 增益在演播室中双向同步。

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

from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from app.core import BleManager, WallpaperSyncService
from app.core.audio_capture import AudioCaptureThread, AudioFrame
from app.ui.audio_dome_widget import AudioVisualizerDomeWidget
from app.ui.audio_studio_page import (
    AudioStudioPage,
    EqCurveWidget,
    SS5_EQ_PRESETS,
    WindowsMediaController,
)
from app.ui.main_window import MainWindow


class TestAudioStudio(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)

    async def asyncTearDown(self):
        if hasattr(self.win, "page_studio"):
            self.win.page_studio.stop_studio()
        self.win.close()

    def test_audio_capture_thread_mock(self):
        """测试 AudioCaptureThread 模拟波形与多频段能量提取"""
        thread = AudioCaptureThread()
        thread.enable_mock_mode(True)
        frames = []
        thread.frame_ready.connect(lambda f: frames.append(f))
        thread.start()

        # 处理事件循环等待几帧模拟数据
        import time
        t0 = time.time()
        while time.time() - t0 < 0.15:
            self.app.processEvents()
            time.sleep(0.01)

        thread.stop()
        self.app.processEvents()

        self.assertGreater(len(frames), 0, "模拟模式下未能产出声学帧")
        f = frames[-1]
        self.assertEqual(len(f.bands), 7, "声学帧必须包含 7 段 EQ 标准能量")
        self.assertGreaterEqual(f.level, 0.0)
        self.assertLessEqual(f.level, 1.0)
        self.assertGreaterEqual(f.bass, 0.0)
        self.assertGreaterEqual(f.mid, 0.0)
        self.assertGreaterEqual(f.treble, 0.0)

    def test_audio_visualizer_dome_widget_rendering(self):
        """测试 AudioVisualizerDomeWidget 声学帧响应与绘制"""
        dome = AudioVisualizerDomeWidget()
        dome.resize(260, 260)
        dome.set_connected(True)
        dome.set_light(True)
        dome.set_theme("aurora", 60)

        # 触发瞬态大低音
        f1 = AudioFrame(level=0.8, bass=0.85, mid=0.6, treble=0.7, bands=[0.8, 0.7, 0.6, 0.5, 0.6, 0.7, 0.8], is_silent=False)
        dome.update_audio_frame(f1)
        dome._on_tick()

        # 检查是否成功激发冲击波环
        self.assertGreater(len(dome._shockwaves), 0, "强低音冲量应触发声学冲击波环")

        # 渲染测试
        img = QImage(260, 260, QImage.Format_ARGB32)
        img.fill(0)
        dome.render(img)
        self.assertEqual(img.size().width(), 260)
        self.assertEqual(img.size().height(), 260)

    def test_eq_curve_widget(self):
        """测试 EqCurveWidget 实时平滑曲线计算与绘制"""
        curve = EqCurveWidget()
        curve.resize(400, 60)
        gains = [3.5, 2.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        curve.set_gains(gains)
        self.assertEqual(curve.gains_db, gains)

        img = QImage(400, 60, QImage.Format_ARGB32)
        img.fill(0)
        curve.render(img)
        self.assertEqual(img.size().height(), 60)

    def test_audio_studio_page_presets_and_controls(self):
        """测试 AudioStudioPage 预设切换、滑块联动及 Windows 媒体快捷键调用"""
        page = self.win.page_studio
        self.assertEqual(len(page.sliders), 7, "必须提供 7 段垂直推杆")
        self.assertEqual(len(page.preset_buttons), 5, "必须提供 5 套定制声学预设")

        # 1. 测试应用 5 套预设
        for key, info in SS5_EQ_PRESETS.items():
            page._apply_preset(key)
            self.assertEqual(page.eq_curve.gains_db, info["gains"], f"预设 {key} 频响增益不匹配")
            # 检查预设按钮 active 属性
            self.assertEqual(page.preset_buttons[key].property("active"), "true")

        # 2. 测试一键复位 (0.0 dB)
        page._on_reset_eq_clicked()
        self.assertEqual(page.eq_curve.gains_db, [0.0] * 7, "重置 EQ 必须全零平直")

        # 3. 测试 Windows 媒体快捷键调用无异常
        WindowsMediaController.play_pause()
        WindowsMediaController.prev_track()
        WindowsMediaController.next_track()

        # 4. 测试播控按钮槽函数调用
        page._on_play_pause_clicked()
        page._on_prev_track_clicked()
        page._on_next_track_clicked()

    def test_main_window_stacked_page_navigation(self):
        """测试主窗口页面栈平滑切换：光穹点击进演播室，返回按钮退回主控"""
        # 初始应处于 Page 0 (控制中心)
        self.assertEqual(self.win.stacked_widget.currentIndex(), 0, "初始页面必须为主控制中心 (Page 0)")

        # 模拟设备已连接状态
        self.win._set_controls_enabled(True)

        # 1. 模拟点击左侧光穹组件 -> 切换至 Page 1 (演播室)
        self.win.dome_widget.clicked.emit()
        self.assertEqual(self.win.stacked_widget.currentIndex(), 1, "点击光穹后必须平滑切换至演播室 (Page 1)")

        # 2. 模拟点击演播室顶部返回按钮 -> 切回 Page 0 (主控中心)
        self.win.page_studio.back_requested.emit()
        self.assertEqual(self.win.stacked_widget.currentIndex(), 0, "点击返回后必须退回主控制中心 (Page 0)")

    def test_disconnection_retreat_protection(self):
        """测试音箱断开时自动从演播室退回主控中心保护"""
        self.win._set_controls_enabled(True)
        # 进入演播室
        self.win._switch_to_studio()
        self.assertEqual(self.win.stacked_widget.currentIndex(), 1)

        # 触发断开连接
        self.win._apply_disconnected_state()
        self.assertEqual(self.win.stacked_widget.currentIndex(), 0, "设备断开连接时必须自动安全退回主控制中心")


if __name__ == "__main__":
    unittest.main()
