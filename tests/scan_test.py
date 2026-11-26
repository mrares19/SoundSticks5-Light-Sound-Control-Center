import asyncio
from bleak import BleakScanner

async def main():
    print("正在扫描蓝牙设备，请稍候...")
    devices = await BleakScanner.discover(timeout=10.0)
    print(f"\n共发现 {len(devices)} 个设备：\n")
    for d in devices:
        print(f"  名称: {d.name or '未知'}, 地址: {d.address}")

if __name__ == "__main__":
    asyncio.run(main())