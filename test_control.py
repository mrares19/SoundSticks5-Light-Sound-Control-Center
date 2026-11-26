import sys
import asyncio
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from bleak import BleakScanner, BleakClient
from ss5_actions import build_theme, build_brightness, build_volume, build_light
from ss5_protocol import COMMAND_UUID, NOTIFY_UUID

DEVICE_NAME = "SoundSticks 5"

def notification_handler(sender, data):
    print(f"📨 收到通知: {data.hex(' ').upper()}")

async def main():
    print(f"正在扫描 '{DEVICE_NAME}' ...")
    device = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=10.0)
    if not device:
        print("未找到设备。")
        return

    print(f"找到设备: {device.address}，正在连接...")

    async with BleakClient(device) as client:
        if not client.is_connected:
            print("连接失败。")
            return

        print("连接成功！")

        # 订阅通知
        await client.start_notify(NOTIFY_UUID, notification_handler)
        print("✓ 通知已订阅\n")

        # 逐条发送指令，每条间隔 3 秒，观察音箱反馈
        commands = [
            (build_light(True), "开灯"),
            (build_light(False), "关灯"),
            (build_theme("ocean"), "主题: ocean"),
            (build_brightness(50), "亮度: 50"),
            (build_brightness(100), "亮度: 100"),
        ]

        for cmd_bytes, desc in commands:
            if not client.is_connected:
                print("⚠️ 设备已断开")
                break

            print(f"📤 发送: {desc}")
            print(f"   指令: {cmd_bytes.hex(' ').upper()}")
            try:
                await client.write_gatt_char(COMMAND_UUID, cmd_bytes, response=False)
                print(f"   ✓ 已发送，等待 3 秒观察反馈...\n")
            except Exception as e:
                print(f"   ✗ 发送失败: {e}\n")
            await asyncio.sleep(3)

        print("测试完毕。按 Ctrl+C 退出。")
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            await client.stop_notify(NOTIFY_UUID)

if __name__ == "__main__":
    asyncio.run(main())