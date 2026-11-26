#!/usr/bin/env python3
"""SoundSticks 5 系统托盘控制组件 (PySide6 QSystemTrayIcon)

功能：
- 烟熏黑晶呼吸图标绘制与动态状态着色
- 托盘右键快捷菜单：
  - 设备状态显示
  - 开灯/关灯一键切换
  - Wallpaper Engine / 桌面壁纸跟随开关
  - 6 大官方主题快捷子菜单 (碧波荡漾、极光幻境、落英缤纷、旭日东升、雪夜炉火、静谧时光)
  - 刷新设备状态
  - 显示/隐藏主控制台
  - 退出程序
- 单击/双击托盘图标快速唤醒主控制台

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import asyncio
from typing import Optional, TYPE_CHECKING

from PySide6.QtCore import Qt, Signal, QObject, QPoint
from PySide6.QtGui import (
    QIcon,
    QPixmap,
    QPainter,
    QColor,
    QRadialGradient,
    QPen,
    QAction,
    QActionGroup,
    QFont,
)
from PySide6.QtWidgets import (
    QSystemTrayIcon,
    QMenu,
    QApplication,
    QWidget,
)

from app.core import is_autostart_enabled, set_autostart_enabled

if TYPE_CHECKING:
    from app.core import BleManager, SpeakerState, WallpaperSyncService
    from app.ui.main_window import MainWindow


class TraySignals(QObject):
    """跨线程安全桥接信号"""
    state_updated = Signal(object)       # SpeakerState
    connection_updated = Signal(bool)    # is_connected
    sync_toggled = Signal(bool)          # is_running


class AppTrayIcon(QSystemTrayIcon):
    """SoundSticks 5 系统托盘常驻图标与上下文菜单控制器"""

    def __init__(
        self,
        main_window: MainWindow,
        ble_manager: BleManager,
        sync_service: WallpaperSyncService,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.main_window = main_window
        self.ble = ble_manager
        self.sync = sync_service

        self.signals = TraySignals()
        self.signals.state_updated.connect(self._on_state_updated_gui)
        self.signals.connection_updated.connect(self._on_conn_updated_gui)
        self.signals.sync_toggled.connect(self._on_sync_toggled_gui)

        # 注册核心事件监听
        self.ble.add_state_listener(self._on_ble_state)
        self.ble.add_connection_listener(self._on_ble_conn)
        self.sync.add_sync_listener(self._on_sync_event)
        self.sync.add_status_listener(self._on_sync_status)

        # 初始化图标与右键菜单
        self._current_glow_color = "#06B6D4"
        self._light_on = False
        self._is_connected = False
        self.setIcon(self._create_crystal_icon(glow_color=self._current_glow_color, active=False))
        self._build_context_menu()
        self._on_conn_updated_gui(self.ble.is_connected)

        # 托盘交互事件绑定 (左键/双击)
        self.activated.connect(self._on_tray_activated)

    def _create_crystal_icon(self, glow_color: str = "#06B6D4", active: bool = True) -> QIcon:
        """动态绘制黑曜晶石发光托盘图标 (64x64 超采样抗锯齿)"""
        size = 64
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        center_x = size / 2.0
        center_y = size / 2.0
        radius = 26.0

        # 1. 外部烟熏微晶基座
        base_grad = QRadialGradient(center_x, center_y, radius)
        base_grad.setColorAt(0.0, QColor("#1C212D"))
        base_grad.setColorAt(0.7, QColor("#0D1017"))
        base_grad.setColorAt(1.0, QColor("#050608"))
        painter.setBrush(base_grad)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.5))
        painter.drawEllipse(QPoint(int(center_x), int(center_y)), int(radius), int(radius))

        if active:
            # 2. 发光内核 (根据当前灯光主题颜色渲染)
            core_color = QColor(glow_color)
            core_grad = QRadialGradient(center_x, center_y, radius * 0.75)
            core_grad.setColorAt(0.0, QColor(core_color.red(), core_color.green(), core_color.blue(), 230))
            core_grad.setColorAt(0.5, QColor(core_color.red(), core_color.green(), core_color.blue(), 140))
            core_grad.setColorAt(1.0, QColor(core_color.red(), core_color.green(), core_color.blue(), 0))
            painter.setBrush(core_grad)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPoint(int(center_x), int(center_y)), int(radius * 0.75), int(radius * 0.75))

            # 3. 极细晶石光圈
            ring_pen = QPen(QColor(core_color.red(), core_color.green(), core_color.blue(), 180), 1.5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(ring_pen)
            painter.drawEllipse(QPoint(int(center_x), int(center_y)), int(radius * 0.85), int(radius * 0.85))
        else:
            # 熄灭/未连接暗沉环
            dim_pen = QPen(QColor(100, 116, 139, 120), 1.2)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(dim_pen)
            painter.drawEllipse(QPoint(int(center_x), int(center_y)), int(radius * 0.6), int(radius * 0.6))

        # 4. 顶部极光高光弧线 (体现黑色水晶晶莹通透感)
        highlight_pen = QPen(QColor(255, 255, 255, 110), 1.5)
        painter.setPen(highlight_pen)
        painter.drawArc(
            int(center_x - radius * 0.65),
            int(center_y - radius * 0.7),
            int(radius * 1.3),
            int(radius * 0.7),
            30 * 16,
            120 * 16,
        )

        painter.end()
        return QIcon(pixmap)

    def _build_context_menu(self):
        """构建现代暗色磨砂质感右键菜单"""
        menu = QMenu()
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #12151D;
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 8px;
                padding: 6px 4px;
            }
            QMenu::item {
                padding: 6px 22px 6px 18px;
                border-radius: 4px;
                font-size: 12px;
                color: #F8FAFC;
                font-family: "Segoe UI", sans-serif;
            }
            QMenu::item:selected {
                background-color: rgba(6, 182, 212, 0.22);
                color: #38BDF8;
            }
            QMenu::item:disabled {
                color: #64748B;
            }
            QMenu::separator {
                height: 1px;
                background: rgba(255, 255, 255, 0.08);
                margin: 4px 6px;
            }
            """
        )

        # 1. 状态指示 (不可点击文本)
        self.action_status = QAction("SoundSticks 5: 未连接", self)
        self.action_status.setEnabled(False)
        menu.addAction(self.action_status)

        menu.addSeparator()

        # 2. 唤醒主界面 (加粗显示)
        self.action_show = QAction("显示主控制面板", self)
        font = self.action_show.font()
        font.setBold(True)
        self.action_show.setFont(font)
        self.action_show.triggered.connect(self._show_main_window)
        menu.addAction(self.action_show)

        menu.addSeparator()

        # 3. 基础控制
        self.action_toggle_light = QAction("开灯", self)
        self.action_toggle_light.triggered.connect(self._on_toggle_light_clicked)
        menu.addAction(self.action_toggle_light)

        # 4. 壁纸自适应跟随开关
        self.action_sync = QAction("桌面壁纸自适应跟随", self)
        self.action_sync.setCheckable(True)
        self.action_sync.setChecked(self.sync.is_enabled)
        self.action_sync.triggered.connect(self._on_sync_action_toggled)
        menu.addAction(self.action_sync)

        # 5. 官方主题快捷切换子菜单
        self.theme_menu = QMenu("官方灯效主题", menu)
        self.theme_action_group = QActionGroup(self)
        self.theme_action_group.setExclusive(True)

        theme_items = [
            ("ocean", "碧波荡漾 (Ocean)"),
            ("aurora", "极光幻境 (Aurora)"),
            ("blossom", "落英缤纷 (Blossom)"),
            ("sunrise", "旭日东升 (Sunrise)"),
            ("fireplace", "雪夜炉火 (Fireplace)"),
            ("static", "静谧时光 (Static)"),
        ]

        self.theme_actions: dict[str, QAction] = {}
        for theme_key, title in theme_items:
            action = QAction(title, self.theme_menu)
            action.setCheckable(True)
            action.setData(theme_key)
            action.triggered.connect(lambda checked, tk=theme_key: self._on_theme_selected(tk))
            self.theme_action_group.addAction(action)
            self.theme_menu.addAction(action)
            self.theme_actions[theme_key] = action

        menu.addMenu(self.theme_menu)

        # 6. 恢复预设
        self.action_refresh = QAction("恢复官方预设", self)
        self.action_refresh.triggered.connect(self._on_refresh_clicked)
        menu.addAction(self.action_refresh)

        menu.addSeparator()

        # 7. 开机自启动 (后台静默常驻系统托盘)
        self.action_autostart = QAction("开机自启动 (后台常驻)", self)
        self.action_autostart.setCheckable(True)
        self.action_autostart.setChecked(is_autostart_enabled())
        self.action_autostart.triggered.connect(self._on_autostart_toggled)
        menu.addAction(self.action_autostart)

        # 8. 退出程序
        self.action_quit = QAction("退出程序", self)
        self.action_quit.triggered.connect(self._quit_application)
        menu.addAction(self.action_quit)

        menu.aboutToShow.connect(self._on_menu_about_to_show)
        self.setContextMenu(menu)

    # ---------------- 槽函数与交互 ----------------

    def _show_main_window(self):
        """唤醒主控制台至最前台"""
        if self.main_window.isMinimized():
            self.main_window.showNormal()
        else:
            self.main_window.show()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        """托盘图标点击响应：单机或双击唤醒主面板"""
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.main_window.isVisible() and not self.main_window.isMinimized():
                # 如果主窗口已经可见且未最小化，激活置顶；若是再次单击可以保持直观体验
                self.main_window.raise_()
                self.main_window.activateWindow()
            else:
                self._show_main_window()

    def _on_toggle_light_clicked(self):
        """托盘一键开/关灯"""
        target = not self._light_on
        asyncio.create_task(self.ble.set_light(target))

    def _on_sync_action_toggled(self, checked: bool):
        """托盘壁纸同步开关"""
        if not self._is_connected:
            self.action_sync.setChecked(False)
            return
        self.sync.set_enabled(checked)
        if checked:
            asyncio.create_task(self.sync.trigger_once(force=True))

    def _on_theme_selected(self, theme_key: str):
        """托盘切换主题"""
        if not self._is_connected:
            return
        # 手动选择灯效主题时，自动关闭壁纸自适应跟随
        if self.sync.is_enabled:
            self.sync.set_enabled(False)
        asyncio.create_task(self.ble.set_theme(theme_key))

    def _on_refresh_clicked(self):
        """托盘一键恢复官方全套预设"""
        if not self._is_connected:
            return
        if self.sync.is_enabled:
            self.sync.set_enabled(False)
        asyncio.create_task(self.ble.reset_to_presets())

    def _on_menu_about_to_show(self):
        """弹出右键菜单前动态刷新自启动与壁纸跟随状态"""
        self.action_autostart.setChecked(is_autostart_enabled())
        self.action_sync.setChecked(self.sync.is_enabled and self._is_connected)
        self.action_sync.setEnabled(self._is_connected)

    def _on_autostart_toggled(self, checked: bool):
        """开机自启动勾选/取消勾选事件响应"""
        success = set_autostart_enabled(checked)
        self.action_autostart.setChecked(is_autostart_enabled())
        if success and checked:
            self.showMessage(
                "SoundSticks 5 控制中心",
                "已开启开机自启动，电脑开机时将在后台静默常驻系统托盘，不弹出主界面。",
                QSystemTrayIcon.Information,
                3000,
            )

    def _quit_application(self):
        """彻底安全退出"""
        self.sync.stop()
        self.hide()
        QApplication.instance().quit()

    # ---------------- 状态回调与线程安全分发 ----------------

    def _on_ble_state(self, state: SpeakerState):
        self.signals.state_updated.emit(state)

    def _on_ble_conn(self, is_connected: bool):
        self.signals.connection_updated.emit(is_connected)

    def _on_sync_event(self, _):
        pass

    def _on_sync_status(self, is_enabled: bool):
        self.signals.sync_toggled.emit(is_enabled)

    def _on_conn_updated_gui(self, is_connected: bool):
        self._is_connected = is_connected
        status_text = "已连接" if is_connected else "未连接"
        self.action_status.setText(f"SoundStick 5: {status_text}")
        self.setToolTip(f"SoundStick 5 声光控制中心 ({status_text})")
        self.setIcon(self._create_crystal_icon(self._current_glow_color, active=(self._is_connected and self._light_on)))

        # 根据连接状态动态启用/禁用托盘控制项
        self.action_toggle_light.setEnabled(is_connected)
        self.action_sync.setEnabled(is_connected)
        self.theme_menu.setEnabled(is_connected)
        self.action_refresh.setEnabled(is_connected)

        if not is_connected:
            self.action_sync.setChecked(False)

    def _on_state_updated_gui(self, state: SpeakerState):
        if state.light_on is not None:
            self._light_on = state.light_on
            self.action_toggle_light.setText("关灯" if state.light_on else "开灯")

        if state.theme_name:
            theme_colors = {
                "ocean": "#06B6D4",
                "aurora": "#10B981",
                "blossom": "#EC4899",
                "sunrise": "#F59E0B",
                "fireplace": "#FA5252",
                "static": "#E0F2FE",
            }
            self._current_glow_color = theme_colors.get(state.theme_name, "#06B6D4")

            # 更新子菜单单选勾选态
            action = self.theme_actions.get(state.theme_name)
            if action:
                action.setChecked(True)

        self.setIcon(self._create_crystal_icon(self._current_glow_color, active=(self._is_connected and self._light_on)))

    def _on_sync_toggled_gui(self, is_running: bool):
        self.action_sync.setChecked(is_running)
