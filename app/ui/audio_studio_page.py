#!/usr/bin/env python3
"""SoundSticks 5 音乐演播室与 7-Band EQ 调音台页面 (Audio Studio & EQ Page)

设计哲学：
1. 界面防杂乱：作为主窗口 StackedWidget 独立全屏视图，绝不侵入或堆叠在原有主控界面上；
2. 中心+上方为主体：呈现高定深邃的音频反应式水晶光穹 (Audio-Reactive Dome)，
   完全继承官方主题动效与细粒度调色盘，三频能量与微晶音浪针实时律动；
3. 居于次位的下方调音台：
   - 7 段垂直推杆横排布局（125Hz ~ 8kHz，对齐 HK One App 步进）；
   - 实时贝塞尔频响平滑曲线 (Bézier Curve Preview)；
   - 5 套专为 SoundSticks 5 物理声学定制的一键预设；
4. 双轨媒体播控：同时触发 BLE 硬件指令与 Windows 系统级多媒体事件 (VK_MEDIA)。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import asyncio
import ctypes
from ctypes import wintypes
import os
import time
from typing import Callable, List, Optional, Sequence

from PySide6.QtCore import Qt, QPointF, QTimer, Signal, QSettings
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

def create_back_arrow_icon(size: int = 16, is_light: bool = False) -> QIcon:
    """绘制高定矢量向左返回箭头图标 (高保真矢量，绝非低劣字符)"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)

    color = QColor("#0F172A") if is_light else QColor("#E2E8F0")
    pen = QPen(color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    painter.setPen(pen)

    mid_y = size / 2.0
    arrow_path = QPainterPath()
    arrow_path.moveTo(size - 3.5, mid_y)
    arrow_path.lineTo(3.5, mid_y)
    arrow_path.moveTo(8.0, mid_y - 4.5)
    arrow_path.lineTo(3.5, mid_y)
    arrow_path.lineTo(8.0, mid_y + 4.5)
    painter.drawPath(arrow_path)
    painter.end()
    return QIcon(pix)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.core.audio_capture import AudioCaptureThread, AudioFrame
from app.core.ble_manager import BleManager, SpeakerState
from app.ui.audio_dome_widget import AudioVisualizerDomeWidget
from app.ui.media_buttons import MediaPlayPauseButton, MediaTrackButton
from tools.ss5_actions import app_eq_step_to_gain_db

# Windows 媒体键虚拟键码
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002

# 7 段 EQ 标准中心频率及标签
EQ_FREQS_HZ = (125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0)
EQ_BAND_LABELS = ("125Hz", "250Hz", "500Hz", "1kHz", "2kHz", "4kHz", "8kHz")

# SoundSticks 5 五大定制官方级调音预设 (dB 增益)
SS5_EQ_PRESETS = {
    "harman_flat": {
        "name": "哈曼原声",
        "desc": "官方标杆平直响应，高保真还原真实声场",
        "gains": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    },
    "sub_punch": {
        "name": "水晶重低音",
        "desc": "释放 5.25 寸下潜低音炮下潜潜力，震撼澎湃",
        "gains": [3.5, 2.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    },
    "clear_vocal": {
        "name": "清澈人声",
        "desc": "强化两座卫星柱 8 颗单元中频细节，近场贴耳",
        "gains": [-1.0, 0.0, 1.5, 2.5, 2.0, 1.0, 0.0],
    },
    "crystal_spatial": {
        "name": "晶透声场",
        "desc": "增强高频空气感与超低包围，拓宽立体声像",
        "gains": [1.5, 0.0, -1.0, 0.0, 1.5, 2.5, 3.0],
    },
    "late_night": {
        "name": "夜间护耳",
        "desc": "抑制低频地板共振与穿透，保留清晰人声细节",
        "gains": [-4.5, -2.5, 0.0, 1.0, 1.0, 0.0, -1.0],
    },
}


class WindowsMediaController:
    """Windows 系统底层多媒体控制器 (Win32 桌面广播 + 硬件键码注入)"""

    PLAYER_CONFIGS = [
        {"proc": "lx-music", "name": "LX Music", "filter_out": ["lyric", "user api"]},
        {"proc": "cloudmusic", "name": "网易云音乐", "filter_out": ["网易云音乐"]},
        {"proc": "qqmusic", "name": "QQ音乐", "filter_out": ["qq音乐"]},
        {"proc": "kugou", "name": "酷狗音乐", "filter_out": ["酷狗音乐"]},
        {"proc": "kwmusic", "name": "酷我音乐", "filter_out": ["酷我音乐"]},
        {"proc": "spotify", "name": "Spotify", "filter_out": ["spotify free", "spotify premium", "spotify"]},
        {"proc": "foobar2000", "name": "foobar2000", "filter_out": ["foobar2000"]},
        {"proc": "yesplaymusic", "name": "YesPlayMusic", "filter_out": ["yesplaymusic"]},
        {"proc": "musicbee", "name": "MusicBee", "filter_out": ["musicbee"]},
        {"proc": "potplayer", "name": "PotPlayer", "filter_out": ["potplayer"]},
        {"proc": "vlc", "name": "VLC", "filter_out": ["vlc media player"]},
        {"proc": "aimp", "name": "AIMP", "filter_out": ["aimp"]},
        {"proc": "applemusic", "name": "Apple Music", "filter_out": ["apple music"]},
    ]

    IGNORE_EXACT = {
        "", "default ime", "msctfime ui", "desktopwindowxamlsource",
        "mediacontextnotificationwindow", "systemresourcenotifywindow",
    }

    @classmethod
    def detect_music_track(cls) -> tuple[str, str, str]:
        """检测当前系统桌面活跃音乐播放器的曲目、歌手与播放器名 (title, artist, player_name)"""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        candidates = []

        def enum_proc(hwnd, lparam):
            try:
                if not user32.IsWindow(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0 or length > 256:
                    return True
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buff, length + 1)
                raw_title = buff.value.strip()
                if not raw_title:
                    return True
                low = raw_title.lower()
                if low in cls.IGNORE_EXACT:
                    return True

                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value <= 0:
                    return True

                hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
                proc_name = ""
                if hproc:
                    pname_buff = ctypes.create_unicode_buffer(512)
                    size = wintypes.DWORD(512)
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, pname_buff, ctypes.byref(size)):
                        proc_name = os.path.basename(pname_buff.value).lower()
                    kernel32.CloseHandle(hproc)

                for cfg in cls.PLAYER_CONFIGS:
                    if cfg["proc"] in proc_name:
                        should_ignore = False
                        for f in cfg.get("filter_out", []):
                            if low == f or low.startswith(f + " -") or low.endswith("- " + f):
                                should_ignore = True
                                break
                        if not should_ignore:
                            candidates.append((cfg["name"], raw_title))
                        break
            except Exception:
                pass
            return True

        DESKENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        cb = DESKENUMPROC(enum_proc)

        hdesk = user32.OpenDesktopW("Default", 0, False, 0x01FF)
        if hdesk:
            user32.EnumDesktopWindows(hdesk, cb, 0)
            user32.CloseDesktop(hdesk)
        else:
            user32.EnumWindows(cb, 0)

        for player_name, text in candidates:
            raw = text.strip()
            for suffix in [
                f" - {player_name}", f" — {player_name}", f" · {player_name}",
                " - 网易云音乐", " - QQ音乐", " - 酷狗音乐", " - 酷我音乐", " - LX Music", " - Spotify",
            ]:
                if raw.lower().endswith(suffix.lower()):
                    raw = raw[:-len(suffix)].strip()
            if raw.lower().startswith("[foobar2000]"):
                raw = raw[12:].strip()

            title, artist = "", ""
            for sep in [" - ", " — ", " – "]:
                if sep in raw:
                    parts = raw.split(sep, 1)
                    title = parts[0].strip()
                    artist = parts[1].strip()
                    break
            if not title:
                title = raw
                artist = player_name
            return title, artist, player_name

        return "", "", ""

    @classmethod
    async def get_playback_info(cls) -> tuple[Optional[bool], str, str]:
        """兼容异步接口：快速返回 (is_playing, title, artist)"""
        title, artist, _ = cls.detect_music_track()
        return None, title, artist

    @classmethod
    def play_pause(cls):
        cls.play_pause_key()

    @classmethod
    def prev_track(cls):
        cls.prev_track_key()

    @classmethod
    def next_track(cls):
        cls.next_track_key()

    @classmethod
    async def toggle_play_pause_async(cls) -> bool:
        cls.play_pause_key()
        return True

    @classmethod
    async def skip_previous_async(cls) -> bool:
        cls.prev_track_key()
        return True

    @classmethod
    async def skip_next_async(cls) -> bool:
        cls.next_track_key()
        return True

    @staticmethod
    def play_pause_key():
        try:
            ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, 0, 0)
            ctypes.windll.user32.keybd_event(VK_MEDIA_PLAY_PAUSE, 0, KEYEVENTF_KEYUP, 0)
        except Exception:
            pass

    @staticmethod
    def prev_track_key():
        try:
            ctypes.windll.user32.keybd_event(VK_MEDIA_PREV_TRACK, 0, 0, 0)
            ctypes.windll.user32.keybd_event(VK_MEDIA_PREV_TRACK, 0, KEYEVENTF_KEYUP, 0)
        except Exception:
            pass

    @staticmethod
    def next_track_key():
        try:
            ctypes.windll.user32.keybd_event(VK_MEDIA_NEXT_TRACK, 0, 0, 0)
            ctypes.windll.user32.keybd_event(VK_MEDIA_NEXT_TRACK, 0, KEYEVENTF_KEYUP, 0)
        except Exception:
            pass


class EqCurveWidget(QWidget):
    """实时贝塞尔频响平滑曲线预览组件 (Bézier Frequency Response Curve)"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(68)
        self.gains_db: List[float] = [0.0] * 7

    def set_gains(self, gains: Sequence[float]):
        self.gains_db = [float(g) for g in gains]
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        w = self.width()
        h = self.height()
        mid_y = h / 2.0

        # 1. 0 dB 基准参考虚线
        ref_pen = QPen(QColor(255, 255, 255, 28), 1.0, Qt.DashLine)
        painter.setPen(ref_pen)
        painter.drawLine(10, int(mid_y), w - 10, int(mid_y))

        # 2. 计算 7 个频段在画布上的归一化坐标
        pts: List[QPointF] = []
        seg_w = (w - 40.0) / 6.0
        for i, gain in enumerate(self.gains_db):
            x = 20.0 + i * seg_w
            # 增益范围 -9.0dB ~ +6.0dB 映射到画布纵坐标
            norm_g = gain / 6.0  # -1.0 ~ +1.0 (超出部分裁剪)
            norm_g = max(-1.2, min(1.0, norm_g))
            y = mid_y - norm_g * (mid_y - 6.0)
            pts.append(QPointF(x, y))

        if not pts:
            painter.end()
            return

        # 3. 构造三次贝塞尔平滑曲线路径
        path = QPainterPath()
        path.moveTo(pts[0])
        for i in range(len(pts) - 1):
            p0 = pts[i]
            p1 = pts[i + 1]
            cx1 = (p0.x() + p1.x()) / 2.0
            cy1 = p0.y()
            cx2 = (p0.x() + p1.x()) / 2.0
            cy2 = p1.y()
            path.cubicTo(QPointF(cx1, cy1), QPointF(cx2, cy2), p1)

        # 4. 绘制半透明渐变面积填充
        fill_path = QPainterPath(path)
        fill_path.lineTo(pts[-1].x(), h - 2.0)
        fill_path.lineTo(pts[0].x(), h - 2.0)
        fill_path.closeSubpath()

        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(56, 189, 248, 65))
        grad.setColorAt(0.6, QColor(56, 189, 248, 20))
        grad.setColorAt(1.0, QColor(56, 189, 248, 0))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawPath(fill_path)

        # 5. 绘制平滑高亮轮廓线
        curve_pen = QPen(QColor("#38BDF8"), 2.0)
        painter.setPen(curve_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

        # 6. 绘制 7 个频段控制点小圆核
        for pt in pts:
            painter.setBrush(QColor("#FFFFFF"))
            painter.setPen(QPen(QColor("#0284C7"), 1.5))
            painter.drawEllipse(pt, 3.0, 3.0)

        painter.end()


class AudioStudioPage(QWidget):
    """音乐演播室与调音台全屏页面"""

    back_requested = Signal()

    def __init__(self, ble_manager: BleManager, main_window: Optional[QWidget] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.ble = ble_manager
        self.main_window = main_window

        # 实时音频采集线程
        self.audio_thread = AudioCaptureThread(parent=self)
        self.audio_thread.frame_ready.connect(self._on_audio_frame)

        # 7-Band EQ 节流下发
        self._eq_timer = QTimer(self)
        self._eq_timer.setSingleShot(True)
        self._eq_timer.setInterval(40)
        self._eq_timer.timeout.connect(self._flush_eq_cmd)
        self._pending_eq_gains: Optional[List[float]] = None

        # Windows 系统媒体状态与曲目同步定时器 (800ms 黄金间隔，低开销高响应)
        self._media_sync_timer = QTimer(self)
        self._media_sync_timer.setInterval(800)
        self._media_sync_timer.timeout.connect(self._sync_media_status)
        self._is_syncing_media = False

        # 实时音频信号与用户交互时间戳 (用于多源状态融合)
        self._last_audio_active_time = 0.0
        self._last_user_click_time = 0.0

        self._updating_eq_ui = False
        self._current_steps: List[int] = [0] * 7

        self._init_ui()

        # 恢复上次保存的灵敏度偏好 (默认 160% 澎湃档)
        try:
            saved_sens = int(QSettings("HarmanKardon", "SoundSticks5").value("studio_sensitivity", 160))
        except Exception:
            saved_sens = 160
        self._on_sens_preset_clicked(saved_sens)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(22, 16, 22, 16)
        main_layout.setSpacing(14)

        # 1. 顶部返回与导航栏
        header = self._build_header_bar()
        main_layout.addWidget(header)

        # 2. 中心+上方：音频反应式水晶光穹主体 (Visualizer Focus)
        visualizer_card = self._build_visualizer_section()
        main_layout.addWidget(visualizer_card, stretch=6)

        # 3. 居于次位的下方调音台与播控区 (Controls Area)
        bottom_area = self._build_controls_section()
        main_layout.addWidget(bottom_area, stretch=5)

    def _build_header_bar(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.btn_back = QPushButton("返回控制中心")
        self.btn_back.setIcon(create_back_arrow_icon(16, is_light=False))
        self.btn_back.setCursor(Qt.PointingHandCursor)
        self.btn_back.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.08);
                color: #E2E8F0;
                font-size: 13px;
                font-weight: 600;
                padding: 7px 16px;
                border-radius: 6px;
                border: 1px solid rgba(255, 255, 255, 0.12);
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.20);
                border-color: #38BDF8;
                color: #FFFFFF;
            }
        """)
        self.btn_back.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.btn_back)

        self.lbl_studio_title = QLabel("音乐演播室 · 音频可视化与调音台")
        self.lbl_studio_title.setStyleSheet("font-size: 15px; font-weight: 700; letter-spacing: 0.5px; color: #CBD5E1;")
        layout.addWidget(self.lbl_studio_title)

        layout.addStretch()

        self.status_dot = QLabel()
        self.status_dot.setFixedSize(10, 10)
        self.status_dot.setStyleSheet("border-radius: 5px; background-color: #10B981;")
        layout.addWidget(self.status_dot)

        self.lbl_status = QLabel("已连接 · 实时声光同步")
        self.lbl_status.setStyleSheet("font-size: 12px; color: #94A3B8;")
        layout.addWidget(self.lbl_status)

        if self.main_window is not None:
            self.sep_studio = QFrame()
            self.sep_studio.setFrameShape(QFrame.VLine)
            self.sep_studio.setFixedSize(1, 18)
            self.sep_studio.setStyleSheet("background-color: rgba(255, 255, 255, 0.12); border: none;")
            layout.addWidget(self.sep_studio)

            self.btn_min_studio = QPushButton("—")
            self.btn_min_studio.setFixedSize(30, 30)
            self.btn_min_studio.setCursor(Qt.PointingHandCursor)
            self.btn_min_studio.setToolTip("最小化")
            self.btn_min_studio.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: #94A3B8;
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }
                QPushButton:hover {
                    background: rgba(255, 255, 255, 0.1);
                    color: #F8FAFC;
                }
            """)
            self.btn_min_studio.clicked.connect(self.main_window.showMinimized)
            layout.addWidget(self.btn_min_studio)

            self.btn_max = QPushButton("☐")
            self.btn_max.setFixedSize(30, 30)
            self.btn_max.setCursor(Qt.PointingHandCursor)
            self.btn_max.setToolTip("最大化")
            self.btn_max.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: #94A3B8;
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }
                QPushButton:hover {
                    background: rgba(255, 255, 255, 0.1);
                    color: #F8FAFC;
                }
            """)
            self.btn_max.clicked.connect(self._toggle_maximize)
            layout.addWidget(self.btn_max)

            btn_close = QPushButton("✕")
            btn_close.setFixedSize(30, 30)
            btn_close.setCursor(Qt.PointingHandCursor)
            btn_close.setToolTip("关闭")
            btn_close.setStyleSheet("""
                QPushButton {
                    background: transparent;
                    color: #94A3B8;
                    border: none;
                    border-radius: 6px;
                    font-size: 14px;
                    font-weight: 500;
                    padding: 0;
                }
                QPushButton:hover {
                    background: #DC2626;
                    color: #FFFFFF;
                }
            """)
            btn_close.clicked.connect(self.main_window.close)
            layout.addWidget(btn_close)

        return header

    def _toggle_maximize(self):
        if self.main_window is not None:
            if self.main_window.isMaximized():
                self.main_window.showNormal()
            else:
                self.main_window.showMaximized()

    def _build_visualizer_section(self) -> QFrame:
        card = QFrame()
        self.card_visualizer = card
        card.setProperty("class", "Card")
        card.setStyleSheet("""
            QFrame[class="Card"] {
                background: rgba(18, 22, 30, 0.70);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(6)

        # 反应式水晶光穹组件
        self.visualizer_dome = AudioVisualizerDomeWidget(self)
        self.visualizer_dome.setFixedSize(260, 260)
        layout.addWidget(self.visualizer_dome, alignment=Qt.AlignCenter)

        # 状态描述信息
        self.lbl_theme_title = QLabel("极光幻境 · 声光律动")
        self.lbl_theme_title.setAlignment(Qt.AlignCenter)
        self.lbl_theme_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #FFFFFF;")
        layout.addWidget(self.lbl_theme_title)

        self.lbl_audio_indicator = QLabel("SoundSticks 5 声学引擎 · 静息微光呼吸")
        self.lbl_audio_indicator.setAlignment(Qt.AlignCenter)
        self.lbl_audio_indicator.setStyleSheet("font-size: 12px; color: #64748B; font-family: monospace;")
        layout.addWidget(self.lbl_audio_indicator)

        # 律动灵敏度交互调节栏 (Dynamic Sensitivity Controls)
        sens_bar = QHBoxLayout()
        sens_bar.setContentsMargins(10, 2, 10, 2)
        sens_bar.setSpacing(10)
        sens_bar.setAlignment(Qt.AlignCenter)

        lbl_sens_title = QLabel("律动灵敏度:")
        lbl_sens_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #94A3B8;")
        sens_bar.addWidget(lbl_sens_title)

        # 4 个快速档位预设
        self.sens_preset_buttons: dict[str, tuple[QPushButton, int]] = {}
        sens_presets = [
            ("soft", "柔和 80%", 80),
            ("balanced", "均衡 120%", 120),
            ("dynamic", "澎湃 160%", 160),
            ("fever", "狂热 240%", 240),
        ]
        preset_layout = QHBoxLayout()
        preset_layout.setSpacing(6)
        for key, name, val in sens_presets:
            btn = QPushButton(name)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(26)
            btn.setStyleSheet("""
                QPushButton {
                    background: rgba(255, 255, 255, 0.05);
                    color: #94A3B8;
                    font-size: 11px;
                    padding: 2px 10px;
                    border-radius: 5px;
                    border: 1px solid rgba(255, 255, 255, 0.08);
                }
                QPushButton:hover {
                    background: rgba(56, 189, 248, 0.12);
                    border-color: rgba(56, 189, 248, 0.40);
                    color: #F8FAFC;
                }
                QPushButton[active="true"] {
                    background: rgba(56, 189, 248, 0.22);
                    border-color: #38BDF8;
                    color: #38BDF8;
                    font-weight: 600;
                }
            """)
            btn.clicked.connect(lambda checked=False, v=val: self._on_sens_preset_clicked(v))
            self.sens_preset_buttons[key] = (btn, val)
            preset_layout.addWidget(btn)
        sens_bar.addLayout(preset_layout)

        sens_bar.addSpacing(4)

        # 连续无级滑块 (50% ~ 300%)
        self.slider_sens = QSlider(Qt.Horizontal)
        self.slider_sens.setFixedWidth(120)
        self.slider_sens.setRange(50, 300)
        self.slider_sens.setValue(160)
        self.slider_sens.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 4px;
                background: rgba(255, 255, 255, 0.12);
                border-radius: 2px;
            }
            QSlider::sub-page:horizontal {
                background: #0284C7;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
                background: #FFFFFF;
                border: 2px solid #0284C7;
            }
            QSlider::handle:horizontal:hover {
                background: #38BDF8;
                border-color: #FFFFFF;
            }
        """)
        self.slider_sens.valueChanged.connect(self._on_sens_slider_changed)
        sens_bar.addWidget(self.slider_sens)

        self.lbl_sens_val = QLabel("160%")
        self.lbl_sens_val.setFixedWidth(46)
        self.lbl_sens_val.setStyleSheet("font-size: 12px; font-weight: 600; color: #38BDF8; font-family: monospace;")
        sens_bar.addWidget(self.lbl_sens_val)

        layout.addLayout(sens_bar)

        return card

    def _build_controls_section(self) -> QWidget:
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # 左侧 7-Band EQ 调音台卡片 (比例 8)
        eq_card = self._build_eq_card()
        layout.addWidget(eq_card, stretch=8)

        # 右侧 媒体播控与系统联动卡片 (比例 4)
        media_card = self._build_media_card()
        layout.addWidget(media_card, stretch=4)

        return container

    def _build_eq_card(self) -> QFrame:
        card = QFrame()
        self.card_eq = card
        card.setProperty("class", "Card")
        card.setStyleSheet("""
            QFrame[class="Card"] {
                background: rgba(18, 22, 30, 0.70);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # 标题栏 + 重置按钮
        top_row = QHBoxLayout()
        title = QLabel("7-BAND 硬件均衡器")
        self.lbl_title_eq = title
        title.setStyleSheet("font-size: 13px; font-weight: 700; letter-spacing: 0.5px; color: #CBD5E1;")
        top_row.addWidget(title)

        top_row.addStretch()

        self.btn_reset_eq = QPushButton("重置 EQ (0.0 dB)")
        self.btn_reset_eq.setCursor(Qt.PointingHandCursor)
        self.btn_reset_eq.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #38BDF8;
                font-size: 12px;
                font-weight: 600;
                padding: 4px 10px;
                border: 1px solid rgba(56, 189, 248, 0.35);
                border-radius: 4px;
            }
            QPushButton:hover {
                background: rgba(56, 189, 248, 0.15);
                border-color: #38BDF8;
                color: #FFFFFF;
            }
        """)
        self.btn_reset_eq.clicked.connect(self._on_reset_eq_clicked)
        top_row.addWidget(self.btn_reset_eq)
        layout.addLayout(top_row)

        # 实时贝塞尔频响平滑曲线
        self.eq_curve = EqCurveWidget(self)
        layout.addWidget(self.eq_curve)

        # 7 个垂直推杆横排布局
        sliders_box = QHBoxLayout()
        sliders_box.setSpacing(12)

        self.sliders: List[QSlider] = []
        self.slider_val_labels: List[QLabel] = []

        slider_style = """
            QSlider::groove:vertical {
                background: rgba(255, 255, 255, 0.08);
                width: 5px;
                border-radius: 2.5px;
            }
            QSlider::sub-page:vertical {
                background: rgba(255, 255, 255, 0.08);
                border-radius: 2.5px;
            }
            QSlider::add-page:vertical {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #38BDF8, stop:1 #0284C7);
                border-radius: 2.5px;
            }
            QSlider::handle:vertical {
                background: #FFFFFF;
                border: 2px solid #38BDF8;
                height: 14px;
                margin: 0 -5px;
                border-radius: 7px;
            }
            QSlider::handle:vertical:hover {
                background: #38BDF8;
                border: 2px solid #FFFFFF;
            }
        """

        for i in range(7):
            col = QVBoxLayout()
            col.setSpacing(5)
            col.setAlignment(Qt.AlignCenter)

            val_lbl = QLabel("0.0")
            val_lbl.setAlignment(Qt.AlignCenter)
            val_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #94A3B8; font-family: monospace;")
            self.slider_val_labels.append(val_lbl)
            col.addWidget(val_lbl)

            s = QSlider(Qt.Vertical)
            s.setFixedHeight(95)
            s.setRange(-12, 12)
            s.setValue(0)
            s.setStyleSheet(slider_style)
            s.valueChanged.connect(lambda val, idx=i: self._on_slider_value_changed(idx, val))
            self.sliders.append(s)
            col.addWidget(s, alignment=Qt.AlignCenter)

            freq_lbl = QLabel(EQ_BAND_LABELS[i].replace("Hz", ""))
            freq_lbl.setAlignment(Qt.AlignCenter)
            freq_lbl.setStyleSheet("font-size: 12px; font-weight: 500; color: #64748B;")
            col.addWidget(freq_lbl)

            sliders_box.addLayout(col)

        layout.addLayout(sliders_box)

        # 5 套针对 SoundSticks 5 的定制一键调音预设
        presets_box = QHBoxLayout()
        presets_box.setSpacing(8)

        self.preset_buttons: dict[str, QPushButton] = {}
        for key, info in SS5_EQ_PRESETS.items():
            btn = QPushButton(info["name"])
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background: rgba(255, 255, 255, 0.05);
                    color: #94A3B8;
                    font-size: 12px;
                    padding: 6px 12px;
                    border-radius: 5px;
                    border: 1px solid rgba(255, 255, 255, 0.08);
                }
                QPushButton:hover {
                    background: rgba(56, 189, 248, 0.12);
                    border-color: rgba(56, 189, 248, 0.40);
                    color: #F8FAFC;
                }
                QPushButton[active="true"] {
                    background: rgba(56, 189, 248, 0.22);
                    border-color: #38BDF8;
                    color: #38BDF8;
                    font-weight: 600;
                }
            """)
            btn.clicked.connect(lambda checked=False, k=key: self._apply_preset(k))
            self.preset_buttons[key] = btn
            presets_box.addWidget(btn)

        layout.addLayout(presets_box)
        self._refresh_active_preset_button([0.0] * 7)
        return card

    def _build_media_card(self) -> QFrame:
        card = QFrame()
        self.card_media = card
        card.setProperty("class", "Card")
        card.setStyleSheet("""
            QFrame[class="Card"] {
                background: rgba(18, 22, 30, 0.70);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 12px;
            }
        """)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        title = QLabel("媒体控制与系统联动")
        self.lbl_title_media = title
        title.setStyleSheet("font-size: 13px; font-weight: 700; letter-spacing: 0.5px; color: #CBD5E1;")
        layout.addWidget(title)

        # 实时曲目信息卡片
        track_info_box = QVBoxLayout()
        track_info_box.setSpacing(4)
        track_info_box.setAlignment(Qt.AlignCenter)

        self.lbl_track_title = QLabel("未检测到媒体播放")
        self.lbl_track_title.setAlignment(Qt.AlignCenter)
        self.lbl_track_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #F8FAFC;")
        track_info_box.addWidget(self.lbl_track_title)

        self.lbl_track_artist = QLabel("播放音乐以启动声光律动与快捷播控")
        self.lbl_track_artist.setAlignment(Qt.AlignCenter)
        self.lbl_track_artist.setStyleSheet("font-size: 12px; color: #94A3B8;")
        track_info_box.addWidget(self.lbl_track_artist)

        layout.addLayout(track_info_box)
        layout.addStretch()

        # 纯矢量黑曜微晶播控大按键行 (杜绝 Emoji 粗糙方块，支持平滑形变动效)
        btn_box = QHBoxLayout()
        btn_box.setSpacing(16)
        btn_box.setAlignment(Qt.AlignCenter)

        self.btn_prev = MediaTrackButton(direction="prev", size=46, parent=self)
        self.btn_prev.clicked.connect(self._on_prev_track_clicked)
        btn_box.addWidget(self.btn_prev)

        self.btn_play_pause = MediaPlayPauseButton(size=58, parent=self)
        self.btn_play_pause.clicked.connect(self._on_play_pause_clicked)
        btn_box.addWidget(self.btn_play_pause)

        self.btn_next = MediaTrackButton(direction="next", size=46, parent=self)
        self.btn_next.clicked.connect(self._on_next_track_clicked)
        btn_box.addWidget(self.btn_next)

        layout.addLayout(btn_box)
        layout.addStretch()

        self.lbl_media_desc = QLabel("双轨系统级媒体播控 · 微晶动态形变")
        self.lbl_media_desc.setAlignment(Qt.AlignCenter)
        self.lbl_media_desc.setStyleSheet("font-size: 11px; color: #64748B;")
        layout.addWidget(self.lbl_media_desc)

        return card

    # ================= 状态与音频槽函数 =================

    def start_studio(self):
        """进入演播室：启动 WASAPI 采集、启动 SMTC 媒体轮询与同步当前音箱状态"""
        if not self.audio_thread.isRunning():
            self.audio_thread.start()

        state = self.ble.state
        self.update_speaker_state(state)

        # 启动媒体状态与曲目同步轮询
        self._sync_media_status()
        if not self._media_sync_timer.isActive():
            self._media_sync_timer.start()

    def stop_studio(self):
        """离开演播室：停止 WASAPI 采集与媒体轮询，节省系统开销"""
        if self.audio_thread.isRunning():
            self.audio_thread.stop()

        if self._media_sync_timer.isActive():
            self._media_sync_timer.stop()

    def _sync_media_status(self):
        """轮询系统媒体状态与正在播放的曲目信息 (快速安全无锁)"""
        if getattr(self, "_is_syncing_media", False):
            return
        self._is_syncing_media = True
        try:
            self._do_sync_media_status()
        finally:
            self._is_syncing_media = False

    def _do_sync_media_status(self):
        title, artist, player_name = WindowsMediaController.detect_music_track()
        now = time.time()

        # 音频活动与用户点击防抖
        audio_active = (now - getattr(self, "_last_audio_active_time", 0.0)) < 1.3
        user_clicked_recently = (now - getattr(self, "_last_user_click_time", 0.0)) < 1.5

        if not user_clicked_recently:
            if audio_active:
                if not self.btn_play_pause.is_playing():
                    self.btn_play_pause.set_playing(True, animate=True)
            else:
                if self.btn_play_pause.is_playing():
                    self.btn_play_pause.set_playing(False, animate=True)

        current_playing = self.btn_play_pause.is_playing()

        if title:
            disp_title = title if len(title) <= 24 else title[:22] + "..."
            disp_artist = f"{artist} · {player_name}" if artist and player_name else (artist or player_name or "系统多媒体")
            disp_artist = disp_artist if len(disp_artist) <= 22 else disp_artist[:20] + "..."
            if not current_playing:
                self.lbl_track_title.setText(f"{disp_title} (已暂停)")
            else:
                self.lbl_track_title.setText(disp_title)
            self.lbl_track_artist.setText(disp_artist)
        else:
            if current_playing or audio_active:
                self.lbl_track_title.setText("正在播放音频 (SoundSticks 5)")
                self.lbl_track_artist.setText("快捷播控已就绪")
            else:
                self.lbl_track_title.setText("未检测到媒体播放")
                self.lbl_track_artist.setText("播放音乐以启动声光律动与快捷播控")

    def _on_audio_frame(self, frame: AudioFrame):
        """接收 WASAPI FFT 分析帧并驱动光穹"""
        self.visualizer_dome.update_audio_frame(frame)
        now = time.time()
        if not frame.is_silent and frame.level > 0.02:
            self._last_audio_active_time = now

        # 防抖平滑：音乐演奏中由于节奏停顿会有短暂停顿，设置 1.5 秒迟滞窗口，绝不高频闪烁切换
        is_active = (now - getattr(self, "_last_audio_active_time", 0.0)) < 1.5
        if getattr(self, "_audio_indicator_active", None) != is_active:
            self._audio_indicator_active = is_active
            if is_active:
                self.lbl_audio_indicator.setText("SoundSticks 5 蓝牙声学响应中 · 7-Band 实时声光律动")
                self.lbl_audio_indicator.setStyleSheet("font-size: 12px; color: #38BDF8; font-family: monospace;")
            else:
                self.lbl_audio_indicator.setText("SoundSticks 5 声学引擎 · 静息微光呼吸")
                self.lbl_audio_indicator.setStyleSheet("font-size: 12px; color: #64748B; font-family: monospace;")

    def sync_theme_and_color(
        self,
        theme_name: str,
        color_value: int,
        brightness: int = 80,
        speed: int = 2,
    ):
        """与主窗口无缝同步生效的主题、细粒度色彩、亮度与动效速度"""
        self.visualizer_dome.set_connected(True)
        self.visualizer_dome.set_light(True)
        self.visualizer_dome.set_theme(theme_name, color_value)
        self.visualizer_dome.set_brightness(brightness)
        self.visualizer_dome.set_speed(speed)

        theme_cn_map = {
            "ocean": "碧波荡漾",
            "aurora": "极光幻境",
            "blossom": "落英缤纷",
            "sunrise": "旭日东升",
            "fireplace": "雪夜炉火",
            "static": "静谧时光",
        }
        theme_cn = theme_cn_map.get(theme_name, "极光幻境")
        self.lbl_theme_title.setText(f"{theme_cn} · 声光律动渲染")

    def update_speaker_state(self, state: SpeakerState):
        """同步音箱硬件主题与色彩"""
        is_conn = state.connected
        self.visualizer_dome.set_connected(is_conn)
        self.visualizer_dome.set_light(state.light_on if state.light_on is not None else True)

        # 优先读取真实的细粒度色彩滑块值（硬件 BLE 不上报滑块值），主题以音箱上报或主窗口选中的为准
        if self.main_window is not None:
            theme_name = state.theme_name or getattr(self.main_window.dome_widget, "current_theme", "aurora")
            color_val = self.main_window.slider_color.value() if self.main_window.slider_color.isEnabled() else (state.theme_color or 50)
            bri = self.main_window.slider_bri.value() if self.main_window.slider_bri.isEnabled() else (state.brightness or 80)
            spd = getattr(self.main_window.dome_widget, "speed_level", state.speed or 2)
        else:
            theme_name = state.theme_name or "aurora"
            color_val = state.theme_color if state.theme_color is not None else 50
            bri = state.brightness if state.brightness is not None else 80
            spd = state.speed if state.speed is not None else 2

        self.sync_theme_and_color(theme_name, color_val, bri, spd)

        if is_conn:
            self.status_dot.setStyleSheet("border-radius: 5px; background-color: #10B981;")
            self.lbl_status.setText("已连接 · 实时声光同步")
        else:
            self.status_dot.setStyleSheet("border-radius: 5px; background-color: #64748B;")
            self.lbl_status.setText("未连接")

        # 同步 EQ 状态
        if hasattr(state, "eq_gains") and state.eq_gains:
            self._sync_eq_sliders_from_gains(state.eq_gains)
        else:
            self._sync_eq_sliders_from_gains([0.0] * 7)

    def _refresh_active_preset_button(self, gains: Sequence[float]):
        """根据当前增益动态匹配并高亮对应的调音预设按钮 (如全0高亮'哈曼原声')"""
        if not hasattr(self, "preset_buttons") or not self.preset_buttons:
            return
        matched_key = None
        for key, info in SS5_EQ_PRESETS.items():
            preset_gains = info["gains"]
            if len(gains) == len(preset_gains) and all(abs(float(g) - float(pg)) < 0.15 for g, pg in zip(gains, preset_gains)):
                matched_key = key
                break

        for k, btn in self.preset_buttons.items():
            is_act = (k == matched_key)
            if btn.property("active") != ("true" if is_act else "false"):
                btn.setProperty("active", "true" if is_act else "false")
                btn.style().unpolish(btn)
                btn.style().polish(btn)

    def _sync_eq_sliders_from_gains(self, gains: Sequence[float]):
        """从增益数组反向同步滑块位置与曲线"""
        if len(gains) != 7 or self._updating_eq_ui:
            return
        self._updating_eq_ui = True
        try:
            for i, gain in enumerate(gains):
                if i == 0 and gain < 0:
                    step = round((gain / 1.5) * 2.0)
                else:
                    step = round(gain * 2.0)
                step = max(-12, min(12, int(step)))
                self._current_steps[i] = step
                self.sliders[i].setValue(step)
                actual_gain = app_eq_step_to_gain_db(i, step)
                self.slider_val_labels[i].setText(f"{actual_gain:+.1f}")
                self.slider_val_labels[i].setStyleSheet(
                    "font-size: 11px; font-weight: 600; color: #38BDF8; font-family: monospace;"
                    if actual_gain != 0 else
                    "font-size: 11px; font-weight: 600; color: #94A3B8; font-family: monospace;"
                )
            self.eq_curve.set_gains(gains)
            self._refresh_active_preset_button(gains)
        finally:
            self._updating_eq_ui = False

    def _on_slider_value_changed(self, band_idx: int, step: int):
        """滑块拖动事件响应"""
        if self._updating_eq_ui:
            return
        self._current_steps[band_idx] = step
        gain = app_eq_step_to_gain_db(band_idx, step)
        self.slider_val_labels[band_idx].setText(f"{gain:+.1f}")
        self.slider_val_labels[band_idx].setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #38BDF8; font-family: monospace;"
            if gain != 0 else
            "font-size: 11px; font-weight: 600; color: #94A3B8; font-family: monospace;"
        )

        # 实时计算当前 7 段增益并刷新曲线
        current_gains = [app_eq_step_to_gain_db(i, self._current_steps[i]) for i in range(7)]
        self.eq_curve.set_gains(current_gains)

        # 动态匹配并高亮预设 (例如回位到全0.0则自动高亮'哈曼原声')
        self._refresh_active_preset_button(current_gains)

        # 节流触发向音箱下发 E3 协议
        self._pending_eq_gains = current_gains
        self._eq_timer.start()

    def _run_async(self, coro):
        """安全启动异步协程任务"""
        try:
            loop = asyncio.get_running_loop()
            return loop.create_task(coro)
        except RuntimeError:
            try:
                coro.close()
            except Exception:
                pass
            return None

    def _flush_eq_cmd(self):
        """40ms 节流下发 EQ 指令至音箱"""
        if self._pending_eq_gains is None:
            return
        gains = self._pending_eq_gains
        self._pending_eq_gains = None
        self._run_async(self.ble.set_eq_gains(gains))

    def _apply_preset(self, preset_key: str):
        """应用 SoundSticks 5 定制声学预设"""
        preset = SS5_EQ_PRESETS.get(preset_key)
        if not preset:
            return
        gains = preset["gains"]
        self._sync_eq_sliders_from_gains(gains)
        self._refresh_active_preset_button(gains)

        # 立即下发硬件 EQ 指令
        self._run_async(self.ble.set_eq_gains(gains))

    def _on_reset_eq_clicked(self):
        """一键平直复位全 0.0 dB"""
        self._apply_preset("harman_flat")

    # ================= 媒体播控与系统级联动 =================

    def _on_play_pause_clicked(self):
        """播放/暂停：0ms 硬件级多媒体按键触发，杜绝音箱 AVRCP 回弹双重触发"""
        self._last_user_click_time = time.time()
        new_state = not self.btn_play_pause.is_playing()
        self.btn_play_pause.set_playing(new_state, animate=True)
        WindowsMediaController.play_pause_key()
        self._sync_media_status()

    def _on_prev_track_clicked(self):
        """上一首：0ms 硬件级多媒体按键触发"""
        WindowsMediaController.prev_track_key()
        QTimer.singleShot(400, self._sync_media_status)

    def _on_next_track_clicked(self):
        """下一首：0ms 硬件级多媒体按键触发"""
        WindowsMediaController.next_track_key()
        QTimer.singleShot(400, self._sync_media_status)

    # ================= 律动灵敏度与动态调节 =================

    def _on_sens_preset_clicked(self, val: int):
        """选择灵敏度预设档位"""
        if hasattr(self, "slider_sens"):
            self.slider_sens.setValue(val)
        self._apply_sensitivity(val)

    def _on_sens_slider_changed(self, val: int):
        """灵敏度滑块拖动无级调节"""
        self._apply_sensitivity(val)

    def _apply_sensitivity(self, val: int):
        """应用律动灵敏度至采集引擎与光穹渲染器"""
        if hasattr(self, "lbl_sens_val"):
            self.lbl_sens_val.setText(f"{val}%")
        factor = val / 100.0
        if hasattr(self, "visualizer_dome"):
            self.visualizer_dome.set_sensitivity(factor)
        if hasattr(self, "audio_thread"):
            self.audio_thread.set_sensitivity(factor)

        # 刷新档位预设按钮高亮态
        if hasattr(self, "sens_preset_buttons"):
            for key, (btn, target_v) in self.sens_preset_buttons.items():
                is_active = (abs(val - target_v) <= 5)
                if btn.property("active") != ("true" if is_active else "false"):
                    btn.setProperty("active", "true" if is_active else "false")
                    btn.style().unpolish(btn)
                    btn.style().polish(btn)

        # 持久化偏好记录
        try:
            QSettings("HarmanKardon", "SoundSticks5").setValue("studio_sensitivity", val)
        except Exception:
            pass

    def update_scale(self, scale: float):
        """根据整体窗口等比例缩放因子动态放大演播室反应式光穹与画布"""
        vis_size = max(240, min(520, int(260 * scale)))
        if hasattr(self, "visualizer_dome"):
            if self.visualizer_dome.width() != vis_size or self.visualizer_dome.height() != vis_size:
                self.visualizer_dome.setFixedSize(vis_size, vis_size)
                self.visualizer_dome.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def set_ui_theme(self, is_dark: bool):
        """根据当前 UI 主题切换演播室卡片与文字的质感调色板"""
        self._is_dark = is_dark
        card_bg = "rgba(18, 22, 30, 0.70)" if is_dark else "rgba(255, 255, 255, 0.85)"
        card_border = "rgba(255, 255, 255, 0.08)" if is_dark else "rgba(0, 0, 0, 0.08)"
        text_pri = "#FFFFFF" if is_dark else "#0F172A"
        text_sec = "#94A3B8" if is_dark else "#475569"

        card_qss = f"""
            QFrame[class="Card"] {{
                background: {card_bg};
                border: 1px solid {card_border};
                border-radius: 12px;
            }}
        """
        if hasattr(self, "card_visualizer"):
            self.card_visualizer.setStyleSheet(card_qss)
        if hasattr(self, "card_eq"):
            self.card_eq.setStyleSheet(card_qss)
        if hasattr(self, "card_media"):
            self.card_media.setStyleSheet(card_qss)

        if hasattr(self, "lbl_theme_title"):
            self.lbl_theme_title.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {text_pri};")
        if hasattr(self, "lbl_title_eq"):
            self.lbl_title_eq.setStyleSheet(f"font-size: 13px; font-weight: 700; letter-spacing: 0.5px; color: {text_pri};")
        if hasattr(self, "lbl_title_media"):
            self.lbl_title_media.setStyleSheet(f"font-size: 13px; font-weight: 700; letter-spacing: 0.5px; color: {text_pri};")
        if hasattr(self, "lbl_track_title"):
            self.lbl_track_title.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {text_pri};")
        if hasattr(self, "lbl_track_artist"):
            self.lbl_track_artist.setStyleSheet(f"font-size: 12px; color: {text_sec};")
        if hasattr(self, "lbl_audio_indicator"):
            self.lbl_audio_indicator.setStyleSheet(f"font-size: 12px; color: {text_sec}; font-family: monospace;")

        # 顶部返回与状态栏调色
        back_bg = "rgba(255, 255, 255, 0.08)" if is_dark else "rgba(0, 0, 0, 0.05)"
        back_color = "#E2E8F0" if is_dark else "#0F172A"
        back_border = "rgba(255, 255, 255, 0.12)" if is_dark else "rgba(0, 0, 0, 0.12)"
        back_hover_bg = "rgba(56, 189, 248, 0.20)" if is_dark else "rgba(2, 132, 199, 0.15)"
        back_hover_color = "#FFFFFF" if is_dark else "#0284C7"
        if hasattr(self, "btn_back"):
            self.btn_back.setIcon(create_back_arrow_icon(16, is_light=not is_dark))
            self.btn_back.setStyleSheet(f"""
                QPushButton {{
                    background: {back_bg};
                    color: {back_color};
                    font-size: 13px;
                    font-weight: 600;
                    padding: 7px 16px;
                    border-radius: 6px;
                    border: 1px solid {back_border};
                }}
                QPushButton:hover {{
                    background: {back_hover_bg};
                    border-color: #38BDF8;
                    color: {back_hover_color};
                }}
            """)
        if hasattr(self, "lbl_studio_title"):
            self.lbl_studio_title.setStyleSheet(f"font-size: 15px; font-weight: 700; letter-spacing: 0.5px; color: {'#CBD5E1' if is_dark else '#0F172A'};")
        if hasattr(self, "lbl_status"):
            self.lbl_status.setStyleSheet(f"font-size: 12px; color: {'#94A3B8' if is_dark else '#64748B'};")
        if hasattr(self, "btn_min_studio"):
            self.btn_min_studio.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {text_sec};
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: {'rgba(255, 255, 255, 0.1)' if is_dark else 'rgba(0, 0, 0, 0.08)'};
                    color: {text_pri};
                }}
            """)
        if hasattr(self, "btn_max"):
            self.btn_max.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {text_sec};
                    border: none;
                    border-radius: 6px;
                    font-size: 13px;
                    font-weight: 700;
                    padding: 0;
                }}
                QPushButton:hover {{
                    background: {'rgba(255, 255, 255, 0.1)' if is_dark else 'rgba(0, 0, 0, 0.08)'};
                    color: {text_pri};
                }}
            """)
        if hasattr(self, "sep_studio"):
            self.sep_studio.setStyleSheet(f"background-color: {'rgba(255, 255, 255, 0.12)' if is_dark else 'rgba(0, 0, 0, 0.12)'}; border: none;")

        # 律动灵敏度预设按钮与滑块双模调色
        sens_btn_bg = "rgba(255, 255, 255, 0.05)" if is_dark else "rgba(0, 0, 0, 0.04)"
        sens_btn_color = "#94A3B8" if is_dark else "#475569"
        sens_btn_border = "rgba(255, 255, 255, 0.08)" if is_dark else "rgba(0, 0, 0, 0.14)"
        sens_active_bg = "rgba(56, 189, 248, 0.22)" if is_dark else "rgba(2, 132, 199, 0.18)"
        sens_active_border = "#38BDF8" if is_dark else "#0284C7"
        sens_active_color = "#38BDF8" if is_dark else "#0284C7"
        sens_hover_color = "#F8FAFC" if is_dark else "#0284C7"
        sens_btn_qss = f"""
            QPushButton {{
                background: {sens_btn_bg};
                color: {sens_btn_color};
                font-size: 11px;
                padding: 2px 10px;
                border-radius: 5px;
                border: 1px solid {sens_btn_border};
            }}
            QPushButton:hover {{
                background: rgba(56, 189, 248, 0.12);
                border-color: {sens_active_border};
                color: {sens_hover_color};
            }}
            QPushButton[active="true"] {{
                background: {sens_active_bg};
                border-color: {sens_active_border};
                color: {sens_active_color};
                font-weight: 600;
            }}
        """
        if hasattr(self, "sens_preset_buttons"):
            for btn, _ in self.sens_preset_buttons.values():
                btn.setStyleSheet(sens_btn_qss)

        if hasattr(self, "slider_sens"):
            sens_groove = "rgba(255, 255, 255, 0.12)" if is_dark else "rgba(0, 0, 0, 0.12)"
            self.slider_sens.setStyleSheet(f"""
                QSlider::groove:horizontal {{
                    height: 5px;
                    background: {sens_groove};
                    border-radius: 2px;
                }}
                QSlider::sub-page:horizontal {{
                    background: #0284C7;
                    border-radius: 2px;
                }}
                QSlider::handle:horizontal {{
                    width: 14px;
                    height: 14px;
                    margin: -5px 0;
                    border-radius: 7px;
                    background: #FFFFFF;
                    border: 2px solid #0284C7;
                }}
                QSlider::handle:horizontal:hover {{
                    background: #38BDF8;
                    border-color: #0284C7;
                }}
            """)

        # 调音台 6 个预设 EQ 按钮与重置按钮双模调色
        eq_btn_bg = "rgba(255, 255, 255, 0.05)" if is_dark else "rgba(0, 0, 0, 0.04)"
        eq_btn_color = "#94A3B8" if is_dark else "#334155"
        eq_btn_border = "rgba(255, 255, 255, 0.08)" if is_dark else "rgba(0, 0, 0, 0.14)"
        eq_active_bg = "rgba(56, 189, 248, 0.22)" if is_dark else "rgba(2, 132, 199, 0.18)"
        eq_active_border = "#38BDF8" if is_dark else "#0284C7"
        eq_active_color = "#38BDF8" if is_dark else "#0284C7"
        eq_hover_color = "#F8FAFC" if is_dark else "#0284C7"
        eq_btn_qss = f"""
            QPushButton {{
                background: {eq_btn_bg};
                color: {eq_btn_color};
                font-size: 12px;
                padding: 6px 12px;
                border-radius: 5px;
                border: 1px solid {eq_btn_border};
            }}
            QPushButton:hover {{
                background: rgba(56, 189, 248, 0.12);
                border-color: {eq_active_border};
                color: {eq_hover_color};
            }}
            QPushButton[active="true"] {{
                background: {eq_active_bg};
                border-color: {eq_active_border};
                color: {eq_active_color};
                font-weight: 600;
            }}
        """
        if hasattr(self, "preset_buttons"):
            for btn in self.preset_buttons.values():
                btn.setStyleSheet(eq_btn_qss)

        if hasattr(self, "btn_reset_eq"):
            reset_c = "#38BDF8" if is_dark else "#0284C7"
            reset_border = "rgba(56, 189, 248, 0.35)" if is_dark else "rgba(2, 132, 199, 0.30)"
            reset_bg = "transparent" if is_dark else "rgba(2, 132, 199, 0.06)"
            self.btn_reset_eq.setStyleSheet(f"""
                QPushButton {{
                    background: {reset_bg};
                    color: {reset_c};
                    font-size: 12px;
                    font-weight: 600;
                    padding: 4px 10px;
                    border: 1px solid {reset_border};
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    background: rgba(2, 132, 199, 0.18);
                    border-color: {reset_c};
                    color: {'#FFFFFF' if is_dark else '#0369A1'};
                }}
            """)

        # 媒体播控按键双模切换
        if hasattr(self, "btn_prev") and hasattr(self.btn_prev, "set_light_theme"):
            self.btn_prev.set_light_theme(not is_dark)
        if hasattr(self, "btn_play_pause") and hasattr(self.btn_play_pause, "set_light_theme"):
            self.btn_play_pause.set_light_theme(not is_dark)
        if hasattr(self, "btn_next") and hasattr(self.btn_next, "set_light_theme"):
            self.btn_next.set_light_theme(not is_dark)

        # 演播室声学反应光穹双模底色切换
        if hasattr(self, "visualizer_dome") and hasattr(self.visualizer_dome, "set_ui_theme"):
            self.visualizer_dome.set_ui_theme(is_dark)

        self.update()



