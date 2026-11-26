#!/usr/bin/env python3
"""SoundSticks 5 终端交互式控制台

提供灯光控制、主题切换、色彩调节、亮度/速度设置、音量调节、
媒体播放控制、系统设置（提示音/自动休眠/重命名/EQ重置）及实时状态展示。

SPDX-License-Identifier: Apache-2.0
"""

import sys
import asyncio
import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from bleak import BleakScanner, BleakClient

from ss5_protocol import (
    COMMAND_UUID,
    CONTROL_SERVICE_UUID,
    NOTIFY_UUID,
    READ_ONLY_QUERIES,
    decode_frame,
    ProtocolError,
)
from ss5_actions import (
    THEMES,
    THEME_NAMES_BY_ID,
    SPEEDS,
    AUTO_OFF_SECONDS,
    build_light,
    build_brightness,
    build_speed,
    build_volume,
    build_theme,
    build_color,
    build_color_reset,
    build_media_action,
    build_feedback_tone,
    build_auto_off,
    build_rename,
    build_eq_reset,
)

DEVICE_NAME = "SoundSticks 5"

THEME_CN = {
    0x10: "碧波荡漾 (Ocean)",
    0x11: "极光幻境 (Aurora)",
    0x12: "落英缤纷 (Blossom)",
    0x13: "旭日东升 (Sunrise)",
    0x14: "雪夜炉火 (Fireplace)",
    0x15: "静谧时光 (Static)",
}

SPEED_CN = {1: "慢速", 2: "中速", 3: "快速"}

AUTO_OFF_CN = {
    0: "从不 (关闭定时)",
    600: "10 分钟",
    3600: "1 小时",
    7200: "2 小时",
    14400: "4 小时",
}


async def ainput(prompt: str = "") -> str:
    """异步非阻塞 input，防止事件循环被同步 I/O 阻塞"""
    return await asyncio.to_thread(input, prompt)


class SoundSticksConsole:
    def __init__(self, target_address: str | None = None):
        self.target_address = target_address
        self.client: BleakClient | None = None
        self.connected = False
        self.device = None

        # 实时状态缓存
        self.state = {
            "light_on": None,          # bool
            "brightness": None,        # int 0-100
            "speed": None,             # int 1-3
            "theme_id": None,          # int 0x10-0x15
            "theme_color": None,       # int 0-100
            "volume": None,            # int 0-100
            "playback_state": None,    # 1: 暂停/空闲, 2: 播放中
            "track_title": "",         # str
            "track_artist": "",        # str
            "feedback_tone": None,     # bool
            "auto_off_config": None,   # int 秒
            "auto_off_remain": None,   # int 秒
        }

    def notification_handler(self, sender, data: bytearray):
        """处理并解析音箱推送的通知"""
        raw_bytes = bytes(data)
        try:
            frame = decode_frame(raw_bytes, allow_trailing=True)
        except ProtocolError:
            print(f"\n[通知] 原始数据: {raw_bytes.hex(' ').upper()}")
            return

        # 1. 确认帧 (ACK): AA 00 02 <cmd> <result>
        if frame.command == 0x00 and len(frame.data) >= 2:
            ack_cmd = frame.data[0]
            result = frame.data[1]
            status_desc = "成功" if result == 0 else f"失败 (错误码 0x{result:02X})"
            print(f"   [ACK] 指令 0x{ack_cmd:02X} 执行结果: {status_desc}")
            return

        # 2. 灯光状态帧: CMD 0x32
        if frame.command == 0x32:
            updates = []
            for tlv in frame.tlvs():
                if tlv.tag == 0x99 and len(tlv.value) >= 1:
                    self.state["light_on"] = (tlv.value[0] == 1)
                    updates.append(f"灯光={'开' if self.state['light_on'] else '关'}")
                elif tlv.tag == 0x45 and len(tlv.value) >= 1:
                    self.state["brightness"] = tlv.value[0]
                    updates.append(f"亮度={self.state['brightness']}%")
                elif tlv.tag == 0x4D and len(tlv.value) >= 1:
                    self.state["speed"] = tlv.value[0]
                    speed_str = SPEED_CN.get(self.state["speed"], f"档位{self.state['speed']}")
                    updates.append(f"速度={speed_str}")
                elif tlv.tag == 0x4F and len(tlv.value) >= 1:
                    self.state["theme_id"] = tlv.value[0]
                    theme_str = THEME_CN.get(self.state["theme_id"], f"0x{self.state['theme_id']:02X}")
                    updates.append(f"主题={theme_str}")
                    if "theme_colors" in self.state and self.state["theme_id"] in self.state["theme_colors"]:
                        self.state["theme_color"] = self.state["theme_colors"][self.state["theme_id"]]
                elif tlv.tag == 0x4C and len(tlv.value) >= 2:
                    tid = tlv.value[0]
                    col = tlv.value[1]
                    if "theme_colors" not in self.state:
                        self.state["theme_colors"] = {}
                    self.state["theme_colors"][tid] = col
                    if tid == self.state.get("theme_id"):
                        self.state["theme_color"] = col
                        updates.append(f"色彩={col}")

            if updates:
                print(f"   [状态推送:灯光] {', '.join(updates)}")
            return

        # 3. 综合状态帧: CMD 0x42
        if frame.command == 0x42:
            updates = []
            for tlv in frame.tlvs():
                if tlv.tag == 0x41 and len(tlv.value) >= 1:
                    self.state["playback_state"] = tlv.value[0]
                    pb_str = "播放中" if tlv.value[0] == 2 else "暂停/空闲"
                    updates.append(f"媒体={pb_str}")
                elif tlv.tag == 0x42 and len(tlv.value) >= 1:
                    self.state["volume"] = tlv.value[0]
                    updates.append(f"音量={self.state['volume']}%")
                elif tlv.tag == 0x44:
                    self.state["track_title"] = tlv.value.decode("utf-8", errors="replace")
                    if self.state["track_title"]:
                        updates.append(f"曲目='{self.state['track_title']}'")
                elif tlv.tag == 0x45:
                    self.state["track_artist"] = tlv.value.decode("utf-8", errors="replace")
                    if self.state["track_artist"]:
                        updates.append(f"艺术家='{self.state['track_artist']}'")

            if updates:
                print(f"   [状态推送:媒体] {', '.join(updates)}")
            return

        # 4. 反馈提示音状态帧: CMD 0xF2
        if frame.command == 0xF2 and len(frame.data) >= 1:
            self.state["feedback_tone"] = (frame.data[0] == 1)
            desc = "开启" if self.state["feedback_tone"] else "关闭"
            print(f"   [状态推送:系统] 按键提示音: {desc}")
            return

        # 5. 自动关机/待机倒计时帧: CMD 0xB9
        if frame.command == 0xB9 and len(frame.data) >= 4:
            import struct
            config_sec, remain_sec = struct.unpack("<HH", frame.data[:4])
            self.state["auto_off_config"] = config_sec
            self.state["auto_off_remain"] = remain_sec
            cfg_str = AUTO_OFF_CN.get(config_sec, f"{config_sec}秒")
            remain_min = remain_sec // 60
            print(f"   [状态推送:系统] 自动关机: 设定={cfg_str}, 剩余={remain_min}分钟 ({remain_sec}秒)")
            return

        # 其它未显式匹配的帧
        print(f"   [通知:0x{frame.command:02X}] {raw_bytes.hex(' ').upper()}")

    async def find_speaker(self):
        """多策略扫描设备，解决 RPA 随机私有地址轮换与无名称广播问题"""
        if self.target_address:
            print(f"正在直接查找指定地址 '{self.target_address}' ...")
            device = await BleakScanner.find_device_by_address(self.target_address, timeout=6.0)
            if device:
                return device
            print("指定地址未直接发现，进入广播扫描...")

        # 1. 优先按名称快速查找
        print(f"正在扫描 '{DEVICE_NAME}' ...")
        device = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=5.0)
        if device:
            return device

        # 2. 深入扫描：通过 UUID 与名称模糊匹配
        print("未通过名称直接发现，正在执行全量广播发现 (8秒) ...")
        found = await BleakScanner.discover(timeout=8.0, return_adv=True)
        matched_candidates = []
        all_devices = []

        ctrl_uuid_clean = CONTROL_SERVICE_UUID.replace("-", "").lower()

        for d, adv in found.values():
            all_devices.append((d, adv))
            d_name = (adv.local_name or d.name or "").strip()
            adv_uuids = [u.replace("-", "").lower() for u in (adv.service_uuids or [])]

            # 匹配特征：名称包含 soundsticks 或哈曼，或广告包含控制服务 UUID
            if "soundsticks" in d_name.lower() or "harman" in d_name.lower():
                matched_candidates.append(d)
            elif ctrl_uuid_clean in adv_uuids:
                matched_candidates.append(d)

        if matched_candidates:
            target = matched_candidates[0]
            print(f"根据广播特征识别到音箱: {target.name or '未知名称'} ({target.address})")
            return target

        # 3. 若仍未自动识别，展示发现列表供用户选择
        if all_devices:
            print("\n未能自动确认音箱，已发现以下附近的蓝牙设备:")
            for idx, (d, adv) in enumerate(all_devices[:10], 1):
                name = adv.local_name or d.name or "<未命名设备>"
                print(f"  [{idx}] {name}  (MAC: {d.address}, RSSI: {adv.rssi} dBm)")
            print("  [0] 重新扫描")
            print("  [M] 手动输入 MAC 地址")
            
            choice = (await ainput("\n请选择设备编号或输入 [M]: ")).strip()
            if choice.upper() == "M":
                manual_mac = (await ainput("请输入设备 MAC 地址: ")).strip()
                if manual_mac:
                    return await BleakScanner.find_device_by_address(manual_mac, timeout=5.0)
            elif choice.isdigit():
                val = int(choice)
                if 1 <= val <= len(all_devices[:10]):
                    return all_devices[val - 1][0]

        return None

    async def connect(self) -> bool:
        """建立 GATT 连接并初始化通知与查询"""
        self.device = await self.find_speaker()
        if not self.device:
            print("未找到 SoundSticks 5 设备。")
            print("排查建议: 1. 确认音箱已开机且近距离; 2. 确认手机 App 未保持连接独占通道。")
            return False

        print(f"\n正在连接: {self.device.name or 'SoundSticks 5'} [{self.device.address}] ...")
        self.client = BleakClient(self.device)
        try:
            await self.client.connect()
        except Exception as e:
            print(f"连接发生异常: {e}")
            return False

        if not self.client.is_connected:
            print("连接失败。")
            return False

        print("✓ GATT 链路已连接！")
        self.connected = True

        # 校验控制服务是否存在
        service_uuids = [str(s.uuid).lower() for s in self.client.services]
        if CONTROL_SERVICE_UUID.lower() not in service_uuids:
            print("⚠️ 警告: 该设备未公开 SoundSticks 5 专属控制服务 UUID。")

        # 订阅通知通道
        try:
            await self.client.start_notify(NOTIFY_UUID, self.notification_handler)
            print("✓ 通知通道订阅成功。")
        except Exception as e:
            print(f"⚠️ 通知订阅失败: {e}（部分状态反馈可能不可见，但控制依然有效）")

        # 同步初始化音箱当前状态 (只读查询)
        print("正在同步音箱当前状态...")
        try:
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False)
            await asyncio.sleep(0.15)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False)
            await asyncio.sleep(0.15)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["auto-off"], response=False)
            await asyncio.sleep(0.15)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["feedback-tone"], response=False)
            await asyncio.sleep(0.3)
        except Exception:
            pass

        print("✓ 状态同步完成。\n")
        return True

    async def send_command(self, cmd_bytes: bytes, desc: str = "") -> bool:
        """发送控制指令并简短等待音箱响应"""
        if not self.connected or not self.client or not self.client.is_connected:
            print("⚠️ 设备已断开连接！")
            return False

        print(f"-> 发送: {desc}")
        print(f"   帧数据: {cmd_bytes.hex(' ').upper()}")
        try:
            await self.client.write_gatt_char(COMMAND_UUID, cmd_bytes, response=False)
            await asyncio.sleep(0.4)
            return True
        except Exception as e:
            print(f"   ✗ 发送失败: {e}")
            return False

    def print_status_banner(self):
        """打印音箱当前状态横幅"""
        light_str = "开" if self.state["light_on"] is True else ("关" if self.state["light_on"] is False else "未知")
        bri_str = f"{self.state['brightness']}%" if self.state["brightness"] is not None else "未知"
        spd_str = SPEED_CN.get(self.state["speed"], "未知")
        theme_str = THEME_CN.get(self.state["theme_id"], "未知")
        vol_str = f"{self.state['volume']}%" if self.state["volume"] is not None else "未知"
        pb_str = "播放中" if self.state["playback_state"] == 2 else ("暂停/空闲" if self.state["playback_state"] == 1 else "未知")
        tone_str = "开" if self.state["feedback_tone"] is True else ("关" if self.state["feedback_tone"] is False else "未知")

        auto_off_str = "未知"
        if self.state["auto_off_config"] is not None:
            cfg = AUTO_OFF_CN.get(self.state["auto_off_config"], f"{self.state['auto_off_config']}秒")
            rem = f", 剩余 {self.state['auto_off_remain']}秒" if self.state["auto_off_remain"] is not None else ""
            auto_off_str = f"{cfg}{rem}"

        print("=" * 60)
        print(f"  SoundSticks 5 控制台   [已连接: {self.device.address}]")
        print("=" * 60)
        print(f"  💡 灯光状态 : 灯光[{light_str}] | 亮度: {bri_str} | 速度: {spd_str}")
        print(f"  🎨 当前主题 : {theme_str} (色彩值: {self.state['theme_color'] or '默认'})")
        print(f"  🎵 媒体音频 : {pb_str} | 音量: {vol_str}")
        if self.state["track_title"] or self.state["track_artist"]:
            print(f"  🎼 正在播放 : {self.state['track_artist']} - {self.state['track_title']}")
        print(f"  ⚙️  系统设定 : 提示音[{tone_str}] | 自动休眠: {auto_off_str}")
        print("-" * 60)
        light_action_text = "关灯 (当前: 开)" if self.state["light_on"] else "开灯 (当前: 关)"
        print(f"  [1] {light_action_text}")
        print("  [2] 切换灯效主题")
        print("  [3] 调节色彩 (自定义色彩 / 恢复默认色)")
        print("  [4] 调节亮度 (0 - 100%)")
        print("  [5] 调节动效速度 (慢 / 中 / 快)")
        print("  [6] 调节音量 (0 - 100%)")
        print("  [7] 播放控制 (播放 / 暂停 / 上一曲 / 下一曲)")
        print("  [8] 刷新音箱状态")
        print("  [9] 系统设置 (提示音 / 自动关机 / 重命名 / EQ复位)")
        print("  [0] 退出")
        print("=" * 60)

    async def handle_light_toggle(self):
        """开灯 / 关灯控制"""
        curr = self.state["light_on"]
        target = not curr if curr is not None else True
        prompt = "关灯" if not target else "开灯"
        curr_desc = "开" if curr is True else ("关" if curr is False else "未知")
        print(f"\n执行操作: {prompt} (当前记录状态: {curr_desc})")

        success = await self.send_command(build_light(target), prompt)
        if success:
            # 1. 立即乐观更新本地状态，消除等待蓝牙通知导致的切换延迟
            self.state["light_on"] = target
            # 2. 跟发只读查询，促使音箱下发物理状态帧进行双重确认
            try:
                await self.client.write_gatt_char(
                    COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                )
            except Exception:
                pass

    async def handle_theme(self):
        """主题切换"""
        print("\n选择灯效主题:")
        themes = [
            ("1", "ocean", "碧波荡漾"),
            ("2", "aurora", "极光幻境"),
            ("3", "blossom", "落英缤纷"),
            ("4", "sunrise", "旭日东升"),
            ("5", "fireplace", "雪夜炉火"),
            ("6", "static", "静谧时光"),
        ]
        for key, name, label in themes:
            print(f"  [{key}] {label} ({name})")
        print("  [0] 返回")

        choice = (await ainput("\n请选择主题: ")).strip()
        theme_dict = {key: (name, label) for key, name, label in themes}
        if choice in theme_dict:
            name, label = theme_dict[choice]
            theme_id, default_color = THEMES[name]
            success = await self.send_command(build_theme(name), f"切换主题: {label}")
            if success:
                self.state["theme_id"] = theme_id
                self.state["theme_color"] = default_color
                self.state["light_on"] = True
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                    )
                except Exception:
                    pass
        elif choice != "0":
            print("无效选项。")

    async def handle_color(self):
        """色彩自定义或复位"""
        current_theme = self.state["theme_id"] or 0x11
        theme_name = THEME_NAMES_BY_ID.get(current_theme, "aurora")
        theme_label = THEME_CN.get(current_theme, "极光幻境")

        print(f"\n当前主题: {theme_label}")
        print("  [1] 自定义当前主题色彩 (0-100)")
        print("  [2] 恢复当前主题出厂默认色彩")
        print("  [0] 返回")

        choice = (await ainput("选择操作: ")).strip()
        if choice == "1":
            val_str = (await ainput("输入色彩值 (0-100): ")).strip()
            try:
                val = int(val_str)
                if 0 <= val <= 100:
                    cmd = build_color(theme_name, val)
                    success = await self.send_command(cmd, f"设置 {theme_label} 色彩为 {val}")
                    if success:
                        self.state["theme_color"] = val
                        try:
                            await self.client.write_gatt_char(
                                COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                            )
                        except Exception:
                            pass
                else:
                    print("色彩值需在 0-100 范围内。")
            except ValueError:
                print("请输入有效数字。")
        elif choice == "2":
            cmd = build_color_reset(theme_name)
            success = await self.send_command(cmd, f"复位 {theme_label} 为默认色彩")
            if success:
                _, default_color = THEMES.get(theme_name, (None, 50))
                self.state["theme_color"] = default_color
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                    )
                except Exception:
                    pass

    async def handle_brightness(self):
        """亮度调节"""
        curr = self.state['brightness']
        prompt_curr = f" (当前: {curr}%)" if curr is not None else ""
        val = (await ainput(f"\n输入目标亮度 (0-100){prompt_curr}: ")).strip()
        try:
            level = int(val)
            if 0 <= level <= 100:
                success = await self.send_command(build_brightness(level), f"设置亮度: {level}%")
                if success:
                    self.state["brightness"] = level
                    if level > 0:
                        self.state["light_on"] = True
                    try:
                        await self.client.write_gatt_char(
                            COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                        )
                    except Exception:
                        pass
            else:
                print("亮度范围为 0-100。")
        except ValueError:
            print("请输入有效数字。")

    async def handle_speed(self):
        """动效速度调节"""
        print("\n选择动效流动速度:")
        print("  [1] 慢速 (Low)")
        print("  [2] 中速 (Medium)")
        print("  [3] 快速 (High)")
        print("  [0] 返回")

        choice = (await ainput("请选择: ")).strip()
        speed_map = {"1": "low", "2": "medium", "3": "high"}
        if choice in speed_map:
            spd = speed_map[choice]
            success = await self.send_command(build_speed(spd), f"设置动效速度: {choice}档 ({spd})")
            if success:
                self.state["speed"] = SPEEDS[spd]
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False
                    )
                except Exception:
                    pass
        elif choice != "0":
            print("无效选项。")

    async def handle_volume(self):
        """音量调节"""
        curr = self.state['volume']
        prompt_curr = f" (当前: {curr}%)" if curr is not None else ""
        val = (await ainput(f"\n输入目标音量 (0-100){prompt_curr}: ")).strip()
        try:
            level = int(val)
            if 0 <= level <= 100:
                success = await self.send_command(build_volume(level), f"设置音量: {level}%")
                if success:
                    self.state["volume"] = level
                    try:
                        await self.client.write_gatt_char(
                            COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False
                        )
                    except Exception:
                        pass
            else:
                print("音量范围为 0-100。")
        except ValueError:
            print("请输入有效数字。")

    async def handle_playback(self):
        """播放控制"""
        pb_status = "播放中" if self.state["playback_state"] == 2 else "暂停/空闲"
        print(f"\n播放控制 (当前状态: {pb_status}):")
        print("  [1] 播放 (Play)")
        print("  [2] 暂停 (Pause)")
        print("  [3] 上一曲 (Previous)")
        print("  [4] 下一曲 (Next)")
        print("  [0] 返回")

        choice = (await ainput("请选择操作: ")).strip()
        if choice == "1":
            success = await self.send_command(build_media_action("play"), "播放")
            if success:
                self.state["playback_state"] = 2
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False
                    )
                except Exception:
                    pass
        elif choice == "2":
            success = await self.send_command(build_media_action("pause"), "暂停")
            if success:
                self.state["playback_state"] = 1
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False
                    )
                except Exception:
                    pass
        elif choice == "3":
            await self.send_command(build_media_action("previous"), "上一曲")
        elif choice == "4":
            await self.send_command(build_media_action("next"), "下一曲")
        elif choice != "0":
            print("无效选项。")

    async def handle_refresh_status(self):
        """主动刷新各项状态"""
        print("\n正在向音箱请求全量状态...")
        try:
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["aggregate"], response=False)
            await asyncio.sleep(0.2)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["light"], response=False)
            await asyncio.sleep(0.2)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["auto-off"], response=False)
            await asyncio.sleep(0.2)
            await self.client.write_gatt_char(COMMAND_UUID, READ_ONLY_QUERIES["feedback-tone"], response=False)
            await asyncio.sleep(0.4)
            print("✓ 状态刷新已发出。")
        except Exception as e:
            print(f"刷新失败: {e}")

    async def handle_system_settings(self):
        """系统设置管理"""
        print("\n系统设置:")
        print("  [1] 按键反馈提示音 (开启 / 关闭)")
        print("  [2] 自动休眠/关机定时")
        print("  [3] 设备重命名")
        print("  [4] 硬件均衡器 (EQ) 重置为平直 (0 dB)")
        print("  [0] 返回")

        choice = (await ainput("请选择: ")).strip()
        if choice == "1":
            curr = self.state["feedback_tone"]
            target = not curr if curr is not None else True
            desc = "开启提示音" if target else "关闭提示音"
            success = await self.send_command(build_feedback_tone(target), desc)
            if success:
                self.state["feedback_tone"] = target
                try:
                    await self.client.write_gatt_char(
                        COMMAND_UUID, READ_ONLY_QUERIES["feedback-tone"], response=False
                    )
                except Exception:
                    pass

        elif choice == "2":
            print("\n选择自动待机时间:")
            print("  [1] 从不 (Never)")
            print("  [2] 10 分钟 (10m)")
            print("  [3] 1 小时 (1h)")
            print("  [4] 2 小时 (2h)")
            print("  [5] 4 小时 (4h)")
            print("  [0] 返回")
            c = (await ainput("选择: ")).strip()
            time_map = {"1": "never", "2": "10m", "3": "1h", "4": "2h", "5": "4h"}
            if c in time_map:
                val = time_map[c]
                success = await self.send_command(build_auto_off(val), f"设置自动待机为 {val}")
                if success:
                    self.state["auto_off_config"] = AUTO_OFF_SECONDS[val]
                    self.state["auto_off_remain"] = AUTO_OFF_SECONDS[val]
                    try:
                        await self.client.write_gatt_char(
                            COMMAND_UUID, READ_ONLY_QUERIES["auto-off"], response=False
                        )
                    except Exception:
                        pass

        elif choice == "3":
            new_name = (await ainput("输入新的设备名称: ")).strip()
            if new_name:
                confirm = (await ainput(f"确认修改为 '{new_name}'? (y/n): ")).strip()
                if confirm.lower() == "y":
                    await self.send_command(build_rename(new_name), f"重命名为: {new_name}")

        elif choice == "4":
            confirm = (await ainput("确认将 7 段 EQ 重置为平直 0 dB? (y/n): ")).strip()
            if confirm.lower() == "y":
                await self.send_command(build_eq_reset(), "重置 7 段 EQ 为平直")

    async def run(self):
        """控制台主循环"""
        if not await self.connect():
            return

        try:
            while True:
                self.print_status_banner()
                choice = (await ainput("请选择功能编号: ")).strip()

                if choice == "1":
                    await self.handle_light_toggle()
                elif choice == "2":
                    await self.handle_theme()
                elif choice == "3":
                    await self.handle_color()
                elif choice == "4":
                    await self.handle_brightness()
                elif choice == "5":
                    await self.handle_speed()
                elif choice == "6":
                    await self.handle_volume()
                elif choice == "7":
                    await self.handle_playback()
                elif choice == "8":
                    await self.handle_refresh_status()
                elif choice == "9":
                    await self.handle_system_settings()
                elif choice == "0":
                    print("正在断开并退出...")
                    break
                else:
                    print("无效输入，请重新选择。")

                await asyncio.sleep(0.3)
                print()

        except (KeyboardInterrupt, EOFError):
            print("\n检测到退出信号，正在安全退出...")
        finally:
            await self.cleanup()

    async def cleanup(self):
        """安全释放 BLE 连接与系统资源"""
        if self.client and self.client.is_connected:
            try:
                await self.client.stop_notify(NOTIFY_UUID)
            except Exception:
                pass
            try:
                await self.client.disconnect()
                print("✓ BLE 连接已断开。")
            except Exception:
                pass

        # Windows 系统底层资源释放优化
        if sys.platform == "win32":
            try:
                subprocess.run(
                    ["powershell", "-Command", "Get-Service bthserv | Restart-Service -Force"],
                    capture_output=True, timeout=10
                )
                print("✓ Windows 蓝牙服务句柄已重置。")
            except Exception:
                pass

        self.client = None
        self.connected = False
        print("控制台已结束运行。")


def main():
    parser = argparse.ArgumentParser(description="SoundSticks 5 控制台")
    parser.add_argument(
        "--address", "-a",
        type=str,
        default=None,
        help="直连指定音箱的 BLE MAC 地址（跳过广播搜索）"
    )
    args = parser.parse_args()

    console = SoundSticksConsole(target_address=args.address)
    asyncio.run(console.run())


if __name__ == "__main__":
    main()