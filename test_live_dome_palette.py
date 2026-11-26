#!/usr/bin/env python3
"""SoundSticks 5 水晶光穹动态色彩校准与物理色谱对齐单元测试

验证项目：
1. get_theme_palette 函数在 6 大官方主题及 0..100 范围内的精确色相、饱和度与物理色谱对齐；
2. AnimatedDomeWidget 在 6 大主题下的色彩动态联动与 QPainter 渲染正确性；
3. MainWindow 细粒度色彩滑块调节时光穹色彩与详细描述的实时同步；
4. 验证色彩值 0 绝不被错误回落为 50，消除 0 到 1 的跳变问题。

SPDX-License-Identifier: Apache-2.0
"""

import app  # 优先导入以保证 Windows 环境 DLL 隔离
import asyncio
import io
import sys
import unittest

if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication
import qasync

from app.core import BleManager, WallpaperSyncService
from app.ui.animated_dome import AnimatedDomeWidget, get_theme_palette
from app.ui.main_window import MainWindow


class TestLiveDomePalette(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.ble = BleManager()
        self.sync = WallpaperSyncService(self.ble)
        self.win = MainWindow(self.ble, self.sync)

    async def asyncTearDown(self):
        self.sync.stop()
        self.win.close()
        await asyncio.sleep(0.05)

    def test_01_get_theme_palette_ranges(self):
        """测试 6 大官方主题在 0%、默认%、100% 细粒度色彩下的纠正色谱与物理区间"""
        # 1. Ocean: 175° ~ 227° (排除蓝紫色)
        p0, s0, a0 = get_theme_palette("ocean", 0)
        p54, s54, a54 = get_theme_palette("ocean", 54)
        p100, s100, a100 = get_theme_palette("ocean", 100)
        self.assertAlmostEqual(p0.hueF() * 360.0, 175.0, delta=1.5)
        self.assertAlmostEqual(p54.hueF() * 360.0, 203.1, delta=1.5)
        self.assertAlmostEqual(p100.hueF() * 360.0, 227.0, delta=1.5)

        # 2. Aurora: 120° ~ 175° (剔除 40% 之前的淡黄色，起步即为纯净泛白的轻灵嫩绿，平滑演进至极光青碧)
        p0, s0, a0 = get_theme_palette("aurora", 0)
        p50, s50, a50 = get_theme_palette("aurora", 50)
        p100, s100, a100 = get_theme_palette("aurora", 100)
        self.assertAlmostEqual(p0.hueF() * 360.0, 120.0, delta=1.5)
        self.assertAlmostEqual(p50.hueF() * 360.0, 147.5, delta=1.5)
        self.assertAlmostEqual(p100.hueF() * 360.0, 175.0, delta=1.5)
        self.assertLess(p0.hsvSaturationF(), 0.52)  # 泛白轻灵
        self.assertLess(p50.hsvSaturationF(), 0.58)

        # 3. Blossom: 340° ~ 275° (偏淡粉色 0% -> 偏淡紫色 100%)
        p0, s0, a0 = get_theme_palette("blossom", 0)
        p75, s75, a75 = get_theme_palette("blossom", 75)
        p100, s100, a100 = get_theme_palette("blossom", 100)
        self.assertAlmostEqual(p0.hueF() * 360.0, 340.0, delta=1.5)
        self.assertAlmostEqual(p75.hueF() * 360.0, 291.25, delta=1.5)
        self.assertAlmostEqual(p100.hueF() * 360.0, 275.0, delta=1.5)
        self.assertLess(p0.hsvSaturationF(), 0.52)  # 淡粉花瓣轻盈通透

        # 4. Sunrise: 35° ~ 80°
        p0, s0, a0 = get_theme_palette("sunrise", 0)
        p60, s60, a60 = get_theme_palette("sunrise", 60)
        p100, s100, a100 = get_theme_palette("sunrise", 100)
        self.assertAlmostEqual(p0.hueF() * 360.0, 35.0, delta=1.5)
        self.assertAlmostEqual(p60.hueF() * 360.0, 62.0, delta=1.5)
        self.assertAlmostEqual(p100.hueF() * 360.0, 80.0, delta=1.5)

        # 5. Fireplace: 20° ~ 350° (左侧暖橙余烬 20° -> 右侧深红火苗 350°)
        p0, s0, a0 = get_theme_palette("fireplace", 0)
        p72, s72, a72 = get_theme_palette("fireplace", 72)
        p100, s100, a100 = get_theme_palette("fireplace", 100)
        self.assertAlmostEqual(p0.hueF() * 360.0, 20.0, delta=1.5)
        self.assertAlmostEqual(p72.hueF() * 360.0, 358.4, delta=1.5)
        self.assertAlmostEqual(p100.hueF() * 360.0, 350.0, delta=1.5)

        # 6. Static: 全光谱航点测试 (偏白 -> 纯绿 -> 青 -> 蓝 -> 粉 -> 淡粉红 -> 偏肉色)
        p_w, _, _ = get_theme_palette("static", 0)
        p_g, _, _ = get_theme_palette("static", 30)
        p_c, _, _ = get_theme_palette("static", 40)
        p_b, _, _ = get_theme_palette("static", 60)
        p_pk, _, _ = get_theme_palette("static", 90)
        p_rp, _, _ = get_theme_palette("static", 95)
        p_flesh, _, _ = get_theme_palette("static", 100)

        self.assertLess(p_w.hsvSaturationF(), 0.10)  # 0%: 偏白
        self.assertAlmostEqual(p_g.hueF() * 360.0, 135.0, delta=2.0)  # 30%: 偏纯绿
        self.assertAlmostEqual(p_c.hueF() * 360.0, 175.0, delta=2.0)  # 40%: 偏青色
        self.assertAlmostEqual(p_b.hueF() * 360.0, 222.0, delta=2.0)  # 60%: 偏蓝
        self.assertAlmostEqual(p_pk.hueF() * 360.0, 325.0, delta=2.0)  # 90%: 偏粉
        self.assertAlmostEqual(p_rp.hueF() * 360.0, 345.0, delta=2.0)  # 95%: 偏淡粉红
        self.assertAlmostEqual(p_flesh.hueF() * 360.0, 22.0, delta=2.0)  # 100%: 偏肉色

    def test_02_dome_rendering_all_themes_without_error(self):
        """测试 6 大主题在各种色彩值下调用 grab() 触发 paintEvent 渲染无任何异常"""
        dome = AnimatedDomeWidget()
        dome.resize(230, 230)
        dome.set_connected(True)
        dome.set_light(True)

        themes = ["ocean", "aurora", "blossom", "sunrise", "fireplace", "static"]
        for t in themes:
            for c in [0, 10, 50, 75, 95, 100]:
                dome.set_theme(t, c)
                palette = dome.get_current_palette()
                self.assertEqual(len(palette), 3)
                pix = dome.grab()
                self.assertFalse(pix.isNull())
                self.assertEqual(pix.width(), 230)
                self.assertEqual(pix.height(), 230)

    async def test_03_slider_color_changes_live_dome_and_ui(self):
        """测试用户在界面拖动细粒度色彩滑块时，光穹色盘与下方描述即时更新"""
        self.win.ble.state.connected = True
        self.win.ble.state.theme_name = "aurora"
        self.win._on_connection_updated_gui(True)
        await asyncio.sleep(0.02)

        # 初始默认 50%
        p_init, _, _ = self.win.dome_widget.get_current_palette()
        self.assertAlmostEqual(p_init.hueF() * 360.0, 147.5, delta=1.5)

        # 拖拽滑块至 100%
        self.win.slider_color.setValue(100)
        p_end, _, _ = self.win.dome_widget.get_current_palette()
        self.assertAlmostEqual(p_end.hueF() * 360.0, 175.0, delta=1.5)
        self.assertEqual(self.win.lbl_color_val.text(), "100")
        self.assertIn("100", self.win.lbl_dome_detail.text())

    async def test_04_no_zero_to_fifty_jump(self):
        """验证色彩值 0 绝不被错误映射为 50，消除 0 到 1 突兀跳变"""
        self.win.ble.state.connected = True
        self.win.ble.state.theme_name = "aurora"
        self.win.ble.state.theme_color = 0
        self.win._on_connection_updated_gui(True)
        await asyncio.sleep(0.02)

        # 确认色彩值 0 时保持为 0，而非跳变为 50
        self.assertEqual(self.win.dome_widget.color_value, 0)
        self.assertEqual(self.win.slider_color.value(), 0)
        self.assertEqual(self.win.lbl_color_val.text(), "0")
        self.assertIn("色彩值 0", self.win.lbl_dome_detail.text())

        # 推动到 1
        self.win.slider_color.setValue(1)
        self.assertEqual(self.win.dome_widget.color_value, 1)
        self.assertEqual(self.win.lbl_color_val.text(), "1")
        self.assertIn("色彩值 1", self.win.lbl_dome_detail.text())


if __name__ == "__main__":
    app_inst = QApplication.instance() or QApplication([])
    loop = qasync.QEventLoop(app_inst)
    asyncio.set_event_loop(loop)
    with loop:
        unittest.main()
