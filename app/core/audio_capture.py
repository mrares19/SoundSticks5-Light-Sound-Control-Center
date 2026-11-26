#!/usr/bin/env python3
"""Windows WASAPI Loopback 实时系统音频采集与频谱分析引擎

功能特性：
1. 原生零侵入采集：通过 WASAPI Loopback 监听默认音频输出设备，无需虚拟声卡；
2. 60fps 实时 FFT 分析：
   - 提取 7 段声学能量（对应 125, 250, 500, 1k, 2k, 4k, 8k Hz）；
   - 提取 Bass (20-150Hz), Mid (250-2.5kHz), Treble (3k-16kHz) 三频能量；
   - 提取全局 RMS 响度等级；
3. 声学动态自适应与包络平滑：
   - Fast Attack (<30ms) 快速拾取瞬态冲击；
   - Smooth Decay (150-250ms) 优雅平滑回落，杜绝闪烁毛刺；
   - 动态增益控制 (AGC) 与噪声门限，小音量依然生动饱满；
4. 线程安全：基于 PySide6 QThread 与 Qt 信号总线桥接，后台异常自动重试，绝不阻塞 UI。

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import logging
import math
import time
import warnings
from dataclasses import dataclass, field
from typing import List, Optional

# 过滤 soundcard 库在音频切换/暂停时由底层 WASAPI 回环缓冲区丢包重置引发的无害警告
warnings.filterwarnings("ignore", message=".*data discontinuity in recording.*")
try:
    from soundcard import SoundcardRuntimeWarning
    warnings.filterwarnings("ignore", category=SoundcardRuntimeWarning)
except ImportError:
    pass

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

logger = logging.getLogger("SS5.AudioCapture")

# 7 个 EQ 标准对应频段划分范围 (Hz)
EQ_BAND_RANGES = (
    (60.0, 180.0),      # 125 Hz
    (180.0, 350.0),     # 250 Hz
    (350.0, 700.0),     # 500 Hz
    (700.0, 1400.0),    # 1000 Hz
    (1400.0, 2800.0),   # 2000 Hz
    (2800.0, 5600.0),   # 4000 Hz
    (5600.0, 14000.0),  # 8000 Hz
)

# 基础频响灵敏度补偿系数 (对齐人耳听觉曲线与常规音乐能量分布)
BAND_SENSITIVITY = (1.2, 1.3, 1.4, 1.6, 1.8, 2.2, 2.6)


@dataclass
class AudioFrame:
    """实时声学能量分析帧"""
    level: float = 0.0              # 总体 RMS 响度 (0.0 ~ 1.0)
    bass: float = 0.0               # 重低音能量 (20~150Hz, 0.0 ~ 1.0)
    mid: float = 0.0                # 中频人声能量 (250~2500Hz, 0.0 ~ 1.0)
    treble: float = 0.0             # 高频透亮能量 (3000~16000Hz, 0.0 ~ 1.0)
    bands: List[float] = field(default_factory=lambda: [0.0] * 7)  # 7 段标准化能量
    raw_peak: float = 0.0           # 原始瞬时峰值
    is_silent: bool = True          # 是否处于静音/停顿状态


class AudioCaptureThread(QThread):
    """基于 WASAPI Loopback 的后台高保真音频采集线程"""

    frame_ready = Signal(object)  # 发送 AudioFrame 对象

    def __init__(self, sample_rate: int = 44100, buffer_size: int = 1024, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.sample_rate = sample_rate
        self.buffer_size = buffer_size
        self._running = False
        self._mock_mode = False

        # 平滑滤波内部状态
        self._smoothed_bands = np.zeros(7, dtype=np.float32)
        self._smoothed_bass = 0.0
        self._smoothed_mid = 0.0
        self._smoothed_treble = 0.0
        self._smoothed_level = 0.0

        # AGC 动态峰值跟踪 (底限提升至 0.12，杜绝静音时将微弱底噪放大为大幅波动)
        self._max_history = 0.15
        self._silence_threshold = 0.015
        self._current_mic_name = ""
        self.sensitivity: float = 1.6

    def set_sensitivity(self, sensitivity: float):
        """设置声学采集动态响应灵敏度 (0.5 ~ 3.0)"""
        self.sensitivity = max(0.5, min(3.0, float(sensitivity)))

    def enable_mock_mode(self, enabled: bool = True):
        """启用模拟声学波形（用于单元测试或无声卡环境）"""
        self._mock_mode = enabled

    def stop(self):
        """安全停止采集线程"""
        self._running = False
        self.wait(1500)

    @staticmethod
    def _find_best_loopback_mic(sc) -> Optional[object]:
        """智能寻找最匹配的 WASAPI 回环录音设备，优先 SoundSticks 5 蓝牙音箱"""
        try:
            loopbacks = [m for m in sc.all_microphones(include_loopback=True) if getattr(m, "isloopback", False)]
        except Exception as e:
            logger.warning("获取系统回环麦克风列表失败: %s", e)
            return None

        if not loopbacks:
            return None

        # 1. 优先级最高：显式匹配 SoundSticks 5 蓝牙设备名称
        for m in loopbacks:
            name_lower = m.name.lower()
            if "soundstick" in name_lower or "soundsticks" in name_lower or "水晶" in name_lower:
                logger.info("已精准匹配 SoundSticks 5 专属音频回环通道: %s", m.name)
                return m

        # 2. 次优匹配：系统当前默认扬声器对应的回环通道
        try:
            default_spk = sc.default_speaker()
            if default_spk:
                for m in loopbacks:
                    if m.id == default_spk.id or m.name == default_spk.name:
                        logger.info("已匹配系统默认扬声器回环通道: %s", m.name)
                        return m
                try:
                    mic = sc.get_microphone(id=default_spk.id, include_loopback=True)
                    if mic and getattr(mic, "isloopback", False):
                        logger.info("已通过扬声器 ID 获取回环通道: %s", mic.name)
                        return mic
                except Exception:
                    pass
        except Exception as ex:
            logger.debug("获取默认扬声器回环失败: %s", ex)

        # 3. 兜底匹配：过滤掉 SteelSeries Sonar / VoiceMeeter 等常驻背景虚声卡，取第一个真实声卡
        for m in loopbacks:
            name_lower = m.name.lower()
            if "sonar" not in name_lower and "voicemeeter" not in name_lower and "virtual" not in name_lower:
                logger.info("已选用物理扬声器回环通道: %s", m.name)
                return m

        # 最终回退
        return loopbacks[0]

    def run(self):
        """线程主执行循环"""
        self._running = True

        if self._mock_mode:
            self._run_mock_loop()
            return

        try:
            import soundcard as sc
        except ImportError:
            logger.warning("未检测到 soundcard 库，音频采集降级至静息静音保底模式")
            self._run_silent_loop()
            return

        while self._running:
            try:
                mic = self._find_best_loopback_mic(sc)

                if mic is None:
                    logger.warning("未找到任何可用 WASAPI Loopback 回环音频设备，1 秒后重试")
                    time.sleep(1.0)
                    continue

                self._current_mic_name = mic.name
                logger.info("已接入 WASAPI Loopback 声卡通道: %s", mic.name)

                # 使用 recorder 上下文采集
                with mic.recorder(samplerate=self.sample_rate, blocksize=self.buffer_size) as recorder:
                    loop_cnt = 0
                    is_targeting_ss5 = "soundstick" in mic.name.lower()
                    while self._running:
                        data = recorder.record(numframes=self.buffer_size)
                        frame = self._process_audio_chunk(data)
                        self.frame_ready.emit(frame)

                        loop_cnt += 1
                        # 若当前未接入 SoundSticks 5，每隔约 2 秒扫描一次 SoundSticks 5 是否已连接上线
                        if not is_targeting_ss5 and loop_cnt >= 90:
                            loop_cnt = 0
                            better_mic = self._find_best_loopback_mic(sc)
                            if better_mic and "soundstick" in better_mic.name.lower():
                                logger.info("检测到 SoundSticks 5 蓝牙音频已就绪，立即无缝切换！")
                                break

            except Exception as e:
                if not self._running:
                    break
                logger.error("WASAPI Loopback 采集异常: %s，将在 1.2 秒后尝试恢复", e)
                # 发送衰减归零帧
                self.frame_ready.emit(AudioFrame(is_silent=True))
                time.sleep(1.2)

    def _process_audio_chunk(self, data: np.ndarray) -> AudioFrame:
        """对采样的 PCM 数据进行多频段加权 FFT 与包络平滑分析"""
        if data is None or len(data) == 0:
            return AudioFrame(is_silent=True)

        # 转换为单声道 [-1.0, 1.0]
        if data.ndim > 1:
            mono = np.mean(data, axis=1)
        else:
            mono = data

        raw_peak = float(np.max(np.abs(mono)))
        rms = float(np.sqrt(np.mean(mono ** 2)))

        # 强力静音与背景噪声门限拦截 (彻底杜绝关闭音乐时的任何杂乱波动)
        if raw_peak < self._silence_threshold or rms < 0.008:
            self._smoothed_level *= 0.35
            self._smoothed_bass *= 0.35
            self._smoothed_mid *= 0.35
            self._smoothed_treble *= 0.35
            self._smoothed_bands *= 0.35

            if self._smoothed_level < 0.015:
                self._smoothed_level = 0.0
                self._smoothed_bass = 0.0
                self._smoothed_mid = 0.0
                self._smoothed_treble = 0.0
                self._smoothed_bands[:] = 0.0

            return AudioFrame(
                level=float(self._smoothed_level),
                bass=float(self._smoothed_bass),
                mid=float(self._smoothed_mid),
                treble=float(self._smoothed_treble),
                bands=[float(b) for b in self._smoothed_bands],
                raw_peak=raw_peak,
                is_silent=True,
            )

        # 动态更新 AGC 峰值 (底限设为 0.12，防止小音量底噪被异常过度放大)
        if raw_peak > self._max_history:
            self._max_history = raw_peak * 0.85 + self._max_history * 0.15
        else:
            self._max_history = max(0.12, self._max_history * 0.996)

        # 汉宁窗加窗与实数 FFT
        n = len(mono)
        window = np.hanning(n)
        fft_vals = np.abs(np.fft.rfft(mono * window)) / (n / 2)
        freqs = np.fft.rfftfreq(n, 1.0 / self.sample_rate)

        sens = getattr(self, "sensitivity", 1.6)

        # 1. 计算 7 段 EQ 标准能量 (结合动态灵敏度放大)
        current_bands = np.zeros(7, dtype=np.float32)
        for i, (low, high) in enumerate(EQ_BAND_RANGES):
            mask = (freqs >= low) & (freqs < high)
            if np.any(mask):
                val = float(np.mean(fft_vals[mask]))
                norm_val = (val / (self._max_history + 1e-5)) * BAND_SENSITIVITY[i] * sens
                current_bands[i] = min(1.0, max(0.0, norm_val))

        # 2. 计算 Bass / Mid / Treble 特征能量
        bass_mask = (freqs >= 20.0) & (freqs < 160.0)
        mid_mask = (freqs >= 250.0) & (freqs < 2600.0)
        treble_mask = (freqs >= 3000.0) & (freqs < 16000.0)

        cur_bass = float(np.mean(fft_vals[bass_mask])) if np.any(bass_mask) else 0.0
        cur_mid = float(np.mean(fft_vals[mid_mask])) if np.any(mid_mask) else 0.0
        cur_treble = float(np.mean(fft_vals[treble_mask])) if np.any(treble_mask) else 0.0

        cur_bass = min(1.0, max(0.0, (cur_bass / (self._max_history + 1e-5)) * 1.5 * sens))
        cur_mid = min(1.0, max(0.0, (cur_mid / (self._max_history + 1e-5)) * 1.8 * sens))
        cur_treble = min(1.0, max(0.0, (cur_treble / (self._max_history + 1e-5)) * 2.8 * sens))

        cur_level = min(1.0, max(0.0, (rms / (self._max_history + 1e-5)) * sens))

        # 3. 动态时间包络平滑 (Fast Attack + Gentle Release)
        # 爬升速率随灵敏度加速，令低音打击瞬态更为清晰敏锐
        attack_rate = min(0.85, 0.45 + 0.12 * sens)

        def smooth_step(target: float, current: float) -> float:
            if target > current:
                return current * (1.0 - attack_rate) + target * attack_rate  # 瞬态迅速攀升
            else:
                return current * 0.85 + target * 0.15  # 回落柔和过渡

        self._smoothed_bass = smooth_step(cur_bass, self._smoothed_bass)
        self._smoothed_mid = smooth_step(cur_mid, self._smoothed_mid)
        self._smoothed_treble = smooth_step(cur_treble, self._smoothed_treble)
        self._smoothed_level = smooth_step(cur_level, self._smoothed_level)

        for i in range(7):
            self._smoothed_bands[i] = smooth_step(float(current_bands[i]), float(self._smoothed_bands[i]))

        return AudioFrame(
            level=float(self._smoothed_level),
            bass=float(self._smoothed_bass),
            mid=float(self._smoothed_mid),
            treble=float(self._smoothed_treble),
            bands=[float(b) for b in self._smoothed_bands],
            raw_peak=raw_peak,
            is_silent=False,
        )

    def _run_mock_loop(self):
        """模拟测试音频波形生成循环 (用于无物理声卡测试)"""
        t = 0.0
        while self._running:
            t += 0.04
            # 模拟律动：低频鼓点 + 旋律
            kick = math.pow(max(0.0, math.sin(t * 3.14 * 2.0)), 4)
            melody = 0.5 + 0.5 * math.sin(t * 5.0)
            sparkle = 0.3 + 0.3 * math.cos(t * 9.0)

            bands = [
                min(1.0, kick * 0.9 + 0.1),
                min(1.0, kick * 0.7 + 0.15),
                min(1.0, melody * 0.6 + 0.2),
                min(1.0, melody * 0.8 + 0.1),
                min(1.0, melody * 0.5 + sparkle * 0.4),
                min(1.0, sparkle * 0.7 + 0.1),
                min(1.0, sparkle * 0.5 + 0.05),
            ]

            frame = AudioFrame(
                level=float(kick * 0.6 + melody * 0.4),
                bass=float(kick),
                mid=float(melody),
                treble=float(sparkle),
                bands=bands,
                raw_peak=0.5,
                is_silent=False,
            )
            self.frame_ready.emit(frame)
            time.sleep(0.025)  # ~40fps

    def _run_silent_loop(self):
        """静息静音循环（无声卡库或设备不可用时的保底，绝不伪造虚假律动）"""
        silent_frame = AudioFrame(
            level=0.0,
            bass=0.0,
            mid=0.0,
            treble=0.0,
            bands=[0.0] * 7,
            raw_peak=0.0,
            is_silent=True,
        )
        while self._running:
            self.frame_ready.emit(silent_frame)
            time.sleep(0.05)

