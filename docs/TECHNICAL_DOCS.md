# SoundSticks 5 (哈曼卡顿 水晶5) 协议与逆向工程全景技术文档

## 1. 项目简介与定位

本项目为 **Harman Kardon SoundSticks 5**（哈曼卡顿 水晶5 音箱）的非官方低功耗蓝牙（BLE / GATT）私有控制协议逆向研究成果与配套工程工具链。

### 1.1 核心研究背景
- **蓝牙双模架构**：SoundSticks 5 采用典型的主控蓝牙双模方案。**音频流**走经典蓝牙（BR/EDR）的 A2DP 协议，播放控制与音量同步走 AVRCP；**私有控制信令**（灯光、EQ均衡器、播放状态同步、系统设置等）走低功耗蓝牙（BLE GATT）。因此该设备**不是 BLE-Only 设备**。
- **协议私有性**：哈曼官方应用（HK One / Harman Kardon One App）通过未公开的私有 GATT Service 与帧协议控制音箱的所有高级特性（6 大动态主题氛围灯、7 段硬件 EQ、提示音、定时关机等）。
- **去中心化与标准化**：本项目通过严谨的抓包验证、离线解析、状态回推与自动化测试，完整复原了该协议的数据链路层、应用帧结构及状态机，为第三方接入（如 Home Assistant、ESP32 嵌入式中控、桌面控制台）提供无依赖的协议事实与工具实现。

### 1.2 证据分级体系 (Evidence Baseline)
为了保证研究的严谨性与安全性，所有协议结论均按五级证据分类：
- **`CONFIRMED`（已确认）**：有直接的抓包证据，并通过双向主动操作、ACK 校验、状态回推（Notification）在真机上重复对照验证。
- **`OBSERVED`（已观察）**：在特定测试设备或单次抓包中观察到，但样本量或边界对照尚不足以推广至全版本。
- **`INFERRED`（推论）**：合理解释了观察到的物理现象，但尚无内部代码或底层寄存器证据支撑。
- **`UNKNOWN`（未知）**：保留原始十六进制，不做过度推断。
- **`SUPERSEDED`（已废弃）**：旧假设已被更新的实测证据推翻。

---

## 2. 蓝牙物理与传输层规范

### 2.1 地址机制与广播行为 (RPA & Advertisement)
- **随机私有地址 (RPA)**：设备在 BLE 广播中启用 Privacy 机制，使用定期轮换的 Resolvable Private Address（实测两个连续轮换周期约为 911 秒与 910 秒，即约 15 分 10 秒）。
  - **重要原则**：客户端**严禁硬编码 MAC 地址**或将历史地址视为设备唯一身份。
- **设备识别策略**：
  - 广播中的设备名（Complete Local Name）可能为 `"SoundSticks 5"`，但在部分轮换阶段可能为空或仅包含 Fast Pair（`0xFE2C`）服务数据。
  - **最终唯一识别依据**：必须以扫描到的 GATT 主控制 Service UUID 为准。

### 2.2 GATT 拓扑结构与 UUID 映射

主控芯片方案识别自 Excelpoint（世健系统，UUID 前缀 ASCII 为 `"excelpoint.com"`）：

| 角色 | 128-bit UUID | GATT 属性 | 交互机制 |
|---|---|---|---|
| **主控制服务 (Service)** | `65786365-6c70-6f69-6e74-2e636f6d0000` | Primary Service | 逻辑聚合入口 |
| **通知通道 (Notify)** | `65786365-6c70-6f69-6e74-2e636f6d0001` | Read, Notify | 音箱向客户端上报状态/响应 |
| **命令通道 (Command)** | `65786365-6c70-6f69-6e74-2e636f6d0002` | Write, Write Without Response | 客户端向音箱下发控制帧 |
| **客户端特征配置 (CCCD)** | `00002902-0000-1000-8000-00805f9b34fb` | Read, Write | 写入 `01 00` 启用通知 |

> **提示**：不同会话和固件下 GATT Handle 可能发生漂移（如曾观察到 `0x03EA` / `0x03EC` / `0x03ED`），任何生产级驱动代码均必须动态通过 UUID 查找 Characteristic，禁止硬编码 Handle。

### 2.3 多客户端并发与通道独占模型
- **GATT 连接性**：多个 Central 可同时建立物理 BLE 链路，但**通知通道（CCCD）表现为单一所有者占用**。
- **伪写入陷阱**：若客户端 A 占用了通知通道，客户端 B 即使能执行 GATT Write，音箱也不会应用配置，且无法接收 ACK。因此：**控制生效的充要条件是 CCCD 订阅成功 + 接收到匹配的 ACK/状态回推**。

---

## 3. 应用层帧协议与编解码机制

### 3.1 基础帧格式 (AA-CMD-LEN-DATA)

所有应用层通信均以固定魔数 `0xAA` 开头，采用大端/序列化字节流：

```text
+------+------+------+------------------------+
| 0xAA | CMD  | LEN  | DATA (长度为 LEN 字节)  |
+------+------+------+------------------------+
  1 B    1 B    1 B          0 ~ 255 B
```

- **MAGIC (1 字节)**：固定 `0xAA`。
- **CMD (1 字节)**：操作指令字。
- **LEN (1 字节)**：后续 `DATA` 负载的字节长度（$0 \le \text{LEN} \le 255$）。
- **DATA**：指令具体参数，通常由状态前缀（如 `0x00`）和嵌套的 **TLV 结构** 构成。

### 3.2 确认响应帧 (ACK)
所有写入操作在音箱接受后均返回标准 ACK：
```text
AA 00 02 <ACK_CMD> <RESULT>
```
- `<ACK_CMD>`：被确认的原始命令字（例如针对设置命令 `0x33` 的 ACK 为 `AA 00 02 33 00`）。
- `<RESULT>`：执行结果，`0x00` 表示成功，非零表示错误。

### 3.3 TLV 嵌套数据结构
状态推送和批量配置通常以 `0x00` 状态码起始，后续紧跟若干 TLV 条目：
```text
+---------+---------+--------------------------+
| TAG(1B) | LEN(1B) | VALUE (长度为 LEN 字节)  |
+---------+---------+--------------------------+
```
- 支持长度为 0 的 TLV 条目（例如 `TAG 00`）。
- 允许重复 TAG（例如灯光状态上报中可能包含多个 `0x4C` 主题色彩记录）。

### 3.4 EQ 协议特殊分隔符 (Separator Exception)
均衡器读写命令（`0xE2` 与 `0xE3`）具有特殊的物理布局：在 `LEN` 与 `DATA` 之间包含一个固定的 `0x00` 分隔字节，且**该分隔字节不计入 LEN**：
```text
AA E2 [LEN] 00 [DATA(LEN 字节)...]  -- 均衡器状态上报 (总长 4 + LEN)
AA E3 [LEN] 00 [DATA(LEN 字节)...]  -- 均衡器参数写入 (总长 4 + LEN)
```

---

## 4. 详细指令与业务功能矩阵

### 4.1 灯光控制系统 (Lighting System)

#### 4.1.1 核心命令
- **状态查询**：`AA 31 00`
- **状态推送 / 响应**：`CMD 0x32`，DATA 结构包含 `0x00` 状态码 + 灯光 TLV 链。
- **参数设置**：`CMD 0x33`，DATA 结构为 `0x00` + 设置 TLV 链。

#### 4.1.2 灯光 TLV Tag 字典
| Tag | 长度 | 含义 | 允许值与说明 |
|---|---|---|---|
| `0x99` | 1 B | 灯光总开关 | `00`=关，`01`=开 |
| `0x45` | 1 B | 全局亮度 | `0` ~ `100`（整数百分比） |
| `0x4D` | 1 B | 动效速度 | `01`=慢，`02`=中，`03`=快 |
| `0x4F` | 1 B | 当前选定主题 ID | `0x10` ~ `0x15` |
| `0x4C` | 2 B | 主题颜色设置 | Byte 0: 主题 ID，Byte 1: 颜色值（`0` ~ `100`） |
| `0x50` | 1 B | 单主题颜色复位 | 主题 ID（恢复该主题的官方出厂默认色彩） |

#### 4.1.3 六大预设灯效主题
| ID (Hex) | 英文标识 | 官方中文名 | 默认颜色值 (0~100) |
|---|---|---|---|
| `0x10` | `ocean` | 碧波荡漾 | 54 |
| `0x11` | `aurora` | 极光幻境 | 50 |
| `0x12` | `blossom` | 落英缤纷 | 75 |
| `0x13` | `sunrise` | 旭日东升 | 60 |
| `0x14` | `fireplace` | 雪夜炉火 | 72 |
| `0x15` | `static` | 静谧时光 | 0 |

---

### 4.2 音量调节与媒体控制 (Volume & Media Control)

#### 4.2.1 核心命令
- **综合状态查询**：`AA 41 00`
- **状态推送**：`CMD 0x42`
- **媒体与音量设置**：`CMD 0x43`，DATA 为 `0x00` + 控制 TLV

#### 4.2.2 绝对硬件音量
- **设置指令**：`AA 43 04 00 42 01 <VOL>`（`<VOL>` 为 `0x00`~`0x64`，对应 0%~100%）。
- **确认与回读**：音箱返回 `AA 00 02 43 00`，随后主动推送 `AA 42 04 00 42 01 <VOL>`。
- **说明**：该指令直接调节音箱自身硬件 DSP 增益标尺，即便在未建立 A2DP 音频流时亦可下发。

#### 4.2.3 媒体播放控制
- **控制指令**：`AA 43 04 00 41 01 <ACTION>`
  - `0x01`：暂停 (Pause)
  - `0x02`：播放 (Play)
  - `0x03`：上一曲 (Previous Track)
  - `0x04`：下一曲 (Next Track)
- **状态回读（CMD 0x42 状态帧）**：
  - Tag `0x41` (1B)：`0x01`=暂停/空闲，`0x02`=播放中。
  - Tag `0x44` (变长)：当前曲目名称（UTF-8 编码）。
  - Tag `0x45` (变长)：当前艺术家名称（UTF-8 编码）。

---

### 4.3 7 段专业硬件均衡器 (Hardware EQ)

SoundSticks 5 配备内置 48kHz 采样率的专业 7 段双二阶滤波（Biquad Filter）DSP 引擎。

#### 4.3.1 帧布局规范
- **查询**：`AA E1 00`
- **查询响应**：`AA E2 62 00 C2 [97 字节 EQ 快照]`
- **设置写入**：`AA E3 61 00 [97 字节 EQ 快照]`

#### 4.3.2 97 字节 EQ 快照二进制结构
```text
+-------------------+--------------------+---------------------------------------+
| 头部 (6 Bytes)    | 单段结构 (13 Bytes)| 重复 7 频段 (总共 91 Bytes)            |
+-------------------+--------------------+---------------------------------------+
| C2 07 80 BB 00 00 | FilterType (1B)    | 0: Low-Shelf (125 Hz, Q=0.707)        |
|                   | Gain_dB (4B float) | 1: Peaking   (250 Hz, Q=2.0)          |
|                   | Freq_Hz (4B float) | 2: Peaking   (500 Hz, Q=2.0)          |
|                   | Q_Factor(4B float) | 3: Peaking   (1000 Hz, Q=2.0)         |
|                   |                    | 4: Peaking   (2000 Hz, Q=2.0)         |
|                   |                    | 5: Peaking   (4000 Hz, Q=2.0)         |
|                   |                    | 6: High-Shelf(8000 Hz, Q=0.707)       |
+-------------------+--------------------+---------------------------------------+
```
- **头部解析**：
  - `C2`：EQ 标识字。
  - `07`：7 段频点。
  - `80 BB 00 00`：小端无符号整数 `0x0000BB80` = 48,000 Hz 采样率。
- **数值类型**：所有浮点数均以 IEEE-754 32位单精度小端（`float32 LE`）格式编码。
- **App 滑块对应**：官方 App 提供 -12 ~ +12（共 25 档），步进为 0.5 dB（整体范围 -6.0 dB ~ +6.0 dB）。

---

### 4.4 系统与维护指令

#### 4.4.1 设备重命名 (Rename)
- **指令**：`AA 13 <LEN> 00 C1 <NAME_LEN> <UTF-8 字符流>`
- **确认**：音箱返回 `AA 00 02 13 00`。

#### 4.4.2 按键/操作反馈提示音 (Feedback Tone)
- **查询**：`AA F1 00` $\rightarrow$ 音箱回复 `AA F2 01 <00/01>`
- **设置**：`AA F3 01 <00/01>`（`00`=关闭提示音，`01`=开启提示音）

#### 4.4.3 自动关机/待机倒计时 (Auto-Off Timer)
- **设置指令**：`AA BA 02 <SECONDS uint16_le>`
  - 合法预设档位：`0`（从不）、`600`（10分钟）、`3600`（1小时）、`7200`（2小时）、`14400`（4小时）。
- **查询指令**：`AA B8 00`
  - 返回格式：`AA B9 04 <CONFIG_SEC uint16_le> <REMAIN_SEC uint16_le>`，分别返回设定的秒数与当前剩余倒计时秒数。

---

## 5. 项目架构与工具链全景

项目代码采用模块化分层架构设计，各模块职责清晰，算法逻辑与蓝牙物理 I/O 完全解耦：

```text
soundsticks5-protocol/
├── console.py               # 终端交互式中控控制台 (支持灯光/音量/主题切换与服务回收)
├── test_control.py          # 自动化快速功能验证脚本
├── ss5_console.spec         # PyInstaller Windows 单文件打包规范
│
├── tools/                   # 核心工具链
│   ├── ss5_protocol.py      # 基础协议栈：AA 帧编解码、TLV 解析、异常处理
│   ├── ss5_actions.py       # 业务指令生成器：灯光/音量/EQ/系统设置纯函数实现
│   ├── ss5_ble.py           # BLE 在线驱动器：扫描、发现、只读查询与安全写入
│   ├── app_actions.py       # 命令行离线构帧调试工具
│   ├── frame_decode.py      # 单行十六进制帧严格解码工具
│   ├── att_extract.py       # btsnoop/HCI 抓包 ACL 重组与 ATT 协议提取
│   ├── gatt_discovery.py    # 从 btsnoop 提取并重构 GATT 拓扑树
│   └── btsnoop.py           # 底层 btsnoop H4 二进制数据流读取器
│
├── docs/                    # 详尽的专项实验文档与事实记录
│   ├── protocol.md          # 协议细节汇总
│   ├── app-reference.md     # 官方 App 行为、默认值与控件逆向
│   ├── eq-evidence.md       # 硬件 EQ 证据链
│   ├── app-discovery-and-connection.md # 发现与连接机制深入剖析
│   ├── audio-volume.md      # 音量同步与 AVRCP 机制
│   └── safety.md            # 安全红线指南
│
├── results/                 # 去标识化的实验数据与 JSON 参考值
└── tests/                   # 单元测试集 (test_protocol.py 等)
```

### 5.1 核心模块功能说明

1. **`ss5_protocol.py` (协议原语)**：
   - 实现 `Frame` 与 `TLV` 两个不可变数据类（`dataclass(frozen=True)`）。
   - 提供 `decode_frame(raw)` 与 `encode_frame(command, data)`，内置严格的长度校验与 EQ 分隔符特殊处理逻辑。
2. **`ss5_actions.py` (离线构建器)**：
   - 包含 `build_light`、`build_brightness`、`build_volume`、`build_theme`、`build_eq_write` 等构建函数。
   - 完全不依赖网络或蓝牙硬件库，可 100% 进行跨平台自动化单元测试。
3. **`ss5_ble.py` (在线管理工具)**：
   - 基于 `bleak` 异步驱动。
   - 具备 RPA 安全感知能力：先执行动态扫描获取实时 `BLEDevice`，再建立 GATT 连接，有效避免由于 Windows/BlueZ 缓存旧 RPA 导致的连接阻塞。
4. **`console.py` (全功能控制台)**：
   - 提供基于终端的数字菜单控制界面。
   - 针对 Windows 系统级蓝牙句柄锁定问题，在断开退出时自动执行 `bthserv` 服务回收，避免设备占用。

---

## 6. 开发者接入与集成指南

### 6.1 Python 接入快速示例

无需安装第三方重量级套件，仅需 `bleak` 即可快速嵌入现有项目：

```python
import asyncio
from bleak import BleakScanner, BleakClient
from tools.ss5_protocol import CONTROL_SERVICE_UUID, COMMAND_UUID, NOTIFY_UUID
from tools.ss5_actions import build_light, build_brightness, build_theme

def on_notification(sender, data: bytearray):
    print(f"收到音箱上报: {data.hex(' ').upper()}")

async def run():
    print("扫描 SoundSticks 5...")
    device = await BleakScanner.find_device_by_name("SoundSticks 5", timeout=10.0)
    if not device:
        print("未发现设备（可能正在轮换 RPA 或已被手机占用）")
        return

    async with BleakClient(device) as client:
        # 1. 确认控制服务就绪
        services = client.services
        if not services.get_service(CONTROL_SERVICE_UUID):
            print("未找到私有控制服务，跳过")
            return

        # 2. 打开通知通道 (写入 CCCD)
        await client.start_notify(NOTIFY_UUID, on_notification)
        
        # 3. 发送控制指令 (例如：开灯 -> 极光主题 -> 亮度 80)
        await client.write_gatt_char(COMMAND_UUID, build_light(True), response=False)
        await asyncio.sleep(0.2)
        await client.write_gatt_char(COMMAND_UUID, build_theme("aurora"), response=False)
        await asyncio.sleep(0.2)
        await client.write_gatt_char(COMMAND_UUID, build_brightness(80), response=False)
        
        print("控制指令下发完成")
        await asyncio.sleep(2.0)
        await client.stop_notify(NOTIFY_UUID)

if __name__ == "__main__":
    asyncio.run(run())
```

### 6.2 常见问题排查 (Troubleshooting)

1. **扫描不到设备 / 连接报 133 错误**：
   - **原因 1**：官方手机 App 或其他 Central 正在连接中。音箱只允许一个 Central 独占通知通道，断开手机 App 蓝牙或关闭手机蓝牙后再重试。
   - **原因 2**：音箱 RPA 已轮换，正在使用已过期的 MAC 地址连接。请重新触发全量广播扫描。
2. **Windows 下写入无响应或断开后蓝牙不可用**：
   - Windows WinRT 栈在处理部分非配对私有 BLE 连接时可能残留句柄，参考 `console.py` 的解决方案：管理员权限下重启 `bthserv` 服务即可快速恢复。
3. **休眠状态下的 BLE 行为**：
   - 长时间无音频输入后，音箱进入待机（Auto-off 倒计时为 0）。此时 BLE 仍保持可连并能应答 ACK，但发送播放命令不会唤醒扬声器功放，需通过经典蓝牙音频信号流唤醒物理功放输出。

---

## 7. 许可证与免责声明

- **代码与工具链**：采用 [Apache-2.0 License](../LICENSE-CODE) 开源授权。
- **文档与协议研究成果**：采用 [CC-BY-4.0](../LICENSE-DOCS) 国际授权。
- **免责声明**：本项目属于个人业余逆向工程研究，与 Harman Kardon、HARMAN International 及其母公司三星电子无任何商业隶属关系。严禁将本工具用于固件暴力刷写、非授权商业牟利或可能损坏音频硬件的危险测试场景。
