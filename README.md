# SoundSticks 5 声光控制中心

> Harman Kardon SoundSticks 5（「哈曼卡顿水晶 5」）的 Windows 桌面控制中心：灯效、7 段 EQ、硬件音量、媒体控制，以及跟 Wallpaper Engine / 桌面壁纸联动的环境光同步——全部收进一个窗口。

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4.svg)](#系统要求)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](#从源码运行)
[![Release](https://img.shields.io/badge/release-v1.0.0-brightgreen.svg)](../../releases)

**本项目是非官方第三方软件**，与 Harman Kardon、HARMAN International 及其关联公司没有隶属、授权、赞助或背书关系。产品名称与商标归各自权利人所有。

![主界面](docs/screenshot-main.png)

---

## 这是什么

哈曼官方 App 能调灯、调 EQ，但它只能待在手机里，也不会跟着你电脑屏幕上的壁纸变色。这个程序补上这两块：

- 把官方 App 里的**全部灯效能力**搬到 Windows 桌面，做成一个常驻托盘的原生 Qt 界面；
- 监听你当前的壁纸（包括 **Wallpaper Engine 动态壁纸**），实时算出画面主色调，直接推给音箱灯效，让房间氛围跟着屏幕走。

底层用的是本项目作者（[@neqq3](https://github.com/neqq3)）逆向并公开的 BLE 私有控制协议，详见 [协议研究仓库](https://github.com/neqq3/soundsticks5-protocol) 与本仓库内的 [docs/TECHNICAL_DOCS.md](docs/TECHNICAL_DOCS.md)。

## 功能特性

### 灯效控制

| 功能 | 说明 |
|---|---|
| 6 大官方灯效主题 | 碧波荡漾 / 极光幻境 / 落英缤纷 / 旭日东升 / 雪夜炉火 / 静谧时光，即点即切 |
| 细粒度色彩 | 当前主题色彩值 `0–100` 连续滑杆，直接对应协议整数，不做 UI 取整猜测 |
| 全局亮度 | `0–100`，与硬件灯效亮度同步 |
| 动效流速 | 慢速 / 中速 / 快速 三档 |
| 一键开关灯 | 主界面与托盘均可切换 |
| 实时数字孪生 | 左侧「水晶光穹」60fps 复刻当前主题的灯效形态、流速与色值，不看音箱也知道灯在干嘛 |

### 壁纸 / Wallpaper Engine 环境光联动

| 功能 | 说明 |
|---|---|
| Wallpaper Engine 原生取色 | 直接解析 Wallpaper Engine 的 `config.json`，读取当前活跃壁纸的源文件（`preview.jpg` / `preview.gif` / `project.json`），0 开销、无遮挡、100% 纯净原画像素 |
| Windows 壁纸兜底 | 读取系统静态壁纸路径或 `TranscodedWallpaper` 缓存，没装 WE 也能用 |
| 屏幕采样兜底 | GDI 降采样，前两种都取不到时直接从桌面视窗取色 |
| 多采样区域 | 四周边缘（默认，过滤居中主体）/ 全屏 / 中心 / 上 / 下 / 左 / 右 / 自定义百分比框选 |
| 智能映射 | 主色调 → 最接近的官方主题 + 细粒度色值，而不是简单粗暴地塞 RGB |
| 防抖与死区 | 周期性采样 + 微小色差过滤，避免频繁 BLE 写入和灯效抽搐 |

### 音乐演播室 / EQ

| 功能 | 说明 |
|---|---|
| 7 段硬件 EQ | 125 / 250 / 500 / 1k / 2k / 4k / 8k Hz，垂直推杆，对齐官方 App 步进 |
| 实时频响曲线 | 贝塞尔平滑预览，拖动推杆即时更新 |
| 5 套定制预设 | 针对 SoundSticks 5 物理声学调过的曲线，一键切换 |
| 音频反应式光穹 | WASAPI Loopback 采集系统当前播放的声音（无需虚拟声卡），60fps FFT 提取 7 段能量 + 低/中/高三频 + RMS，Fast Attack / Smooth Decay 包络，光穹跟着鼓点律动 |
| 双轨播控 | 同时发 BLE 硬件指令与 Windows 系统多媒体事件（`VK_MEDIA_*`），保证各种播放器都能响应 |

### 其他

- **系统托盘常驻**：设备状态、开关灯、主题快捷切换、跟随开关、唤醒主界面。
- **开机自启**：可选注册到当前用户启动项，启动即最小化到托盘。
- **个性化预设**：一键保存 / 载入当前全部状态（跟随开关、EQ 曲线、音量、亮度、流速、主题、色彩、律动灵敏度、防休眠），可选启动时自动应用。
- **保持常开**：阻止系统休眠与音箱待机，灯效不中断。
- **双 UI 主题**：黑曜暗黑（磨砂玻璃）/ 冰川晶白（亮色铂金），无边框自绘标题栏。
- **自动重连**：设备 RPA 地址轮换、断连后自动扫描重连，状态缓存 + 乐观更新消除操作延迟。

## 系统要求

- **Windows 10 / 11（x64）**
- 支持 BLE 4.0+ 的蓝牙适配器（音箱的控制协议走 BLE GATT，音频仍走经典蓝牙 A2DP）
- 已与本机配对过的 Harman Kardon SoundSticks 5（普通版实测；Wi-Fi 版与其他 SKU 未验证）

## 下载安装

到 [Releases](../../releases) 页面下载：

| 文件 | 说明 |
|---|---|
| `SoundSticks5-Control-Center-Setup-v1.0.0.exe` | 安装版，带开始菜单项与卸载程序（约 128 MB） |
| `SoundSticks5-Control-Center-Portable-v1.0.0.zip` | 绿色便携版，解压即用（约 207 MB） |

> 程序未做代码签名，SmartScreen 可能提示「未知发布者」，选择「更多信息 → 仍要运行」即可。源码完全公开，可自行构建比对。

## 从源码运行

需要 Python 3.10+。

```bash
git clone https://github.com/mrares19/SoundSticks5-Light-Sound-Control-Center.git
cd SoundSticks5-Light-Sound-Control-Center

python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

python -m pip install -r requirements.txt
python run_app.py
```

常用启动参数：

```bash
python run_app.py --tray            # 直接最小化到托盘（开机自启用）
python run_app.py --zone perimeter  # 壁纸采样区域: perimeter|center|full|top|bottom|left|right
python run_app.py --interval 1.5    # 壁纸检测间隔（秒）
python run_app.py --device <MAC>    # 指定设备地址（默认广播扫描自动发现）
```

命令行协议工具（只发帧、不涉及 UI）：

```bash
python console.py                   # 交互式命令行控制器
python tools/ss5_ble.py scan        # 扫描附近的 SoundSticks 5
python tools/app_actions.py color ocean 50
```

## 打包

```bash
python -m pip install pyinstaller
pyinstaller SoundSticks5.spec              # 生成 dist/SoundStick 5 声光控制中心/
makensis installer.nsi                     # 可选，生成安装包（需 NSIS）
```

## 项目结构

```text
.
├── run_app.py                 # 桌面应用启动入口（托盘/壁纸联动参数）
├── console.py                 # 交互式命令行控制器
├── app/
│   ├── core/
│   │   ├── ble_manager.py     # 异步 BLE 生命周期、自动重连、RPA 自愈、状态缓存
│   │   ├── color_mapper.py    # 主色 → 官方主题 + 色彩值 映射
│   │   ├── wallpaper_engine.py# Wallpaper Engine / 系统壁纸 / 屏幕 三层取色
│   │   ├── sync_service.py    # 壁纸取色后台同步（节流 + 死区）
│   │   ├── audio_capture.py   # WASAPI Loopback 采集 + 60fps FFT 频谱
│   │   ├── preset_manager.py  # 个性化预设持久化
│   │   └── autostart.py       # 开机自启注册
│   └── ui/
│       ├── main_window.py     # 主控制台
│       ├── animated_dome.py   # 水晶光穹数字孪生
│       ├── audio_studio_page.py # 音乐演播室 / EQ 调音台
│       ├── audio_dome_widget.py # 音频反应式光穹
│       ├── theme.py           # 双主题 QSS 与调色板
│       ├── tray_icon.py       # 系统托盘
│       └── media_buttons.py   # 媒体控制
├── tools/                     # 协议层：扫描 / 帧编解码 / 抓包解析（源自上游）
├── docs/                      # 协议与技术文档
├── results/                   # 去标识化实验记录（源自上游）
├── tests/                     # 协议测试
├── test_*.py                  # 开发期验证脚本（UI/音频/同步等）
├── resources/                 # 图标资源
├── installer.nsi              # NSIS 安装脚本
└── SoundSticks5.spec          # PyInstaller 打包配置
```

## 工作原理（简述）

- **灯效 / EQ / 音量 / 播放**：走 BLE GATT 私有服务，帧格式为 `AA | CMD | LEN | DATA`，亮度和色彩值直接用整数 `0–100` 传输。完整帧表见 [docs/protocol.md](docs/protocol.md) 与 [docs/TECHNICAL_DOCS.md](docs/TECHNICAL_DOCS.md)。
- **设备识别**：不硬编码 MAC。设备使用轮换的随机私有地址（RPA），程序以主控制 Service UUID `65786365-6c70-6f69-6e74-2e636f6d0000` 作为唯一识别依据。
- **壁纸联动**：`wallpaper_engine.py` 取色 → `color_mapper.py` 映射到「主题 + 色值」 → `sync_service.py` 节流下发 → `ble_manager.py` 写帧。
- **音律动效**：`audio_capture.py` 用 WASAPI Loopback 抓系统输出 → numpy FFT → 三频/七段能量 → Qt 信号送 `audio_dome_widget.py` 渲染。

## 致谢与来源

本项目的协议层（`tools/`、`docs/`、`results/`、`examples/`、`FACTS.md`）来自开源项目：

- **[neqq3/soundsticks5-protocol](https://github.com/neqq3/soundsticks5-protocol)** — 代码 Apache-2.0，文档 CC BY 4.0。感谢作者把逆向结果和验证工具公开出来，没有它就没有这个程序。

桌面端实现（`app/`、`run_app.py`、`console.py`、打包与安装脚本、UI 相关测试脚本）为本项目新增，在 AI 辅助编码工具（Antigravity）配合下完成。修改与新增内容的说明见 [NOTICE](NOTICE)。

## 已知限制

- 仅在**普通版 SoundSticks 5**（非 Wi-Fi 版）上实测，不同地区 SKU、Wi-Fi 版与后续固件可能不兼容。
- 部分 EQ 任意增益的协议标尺尚未完整标定，五级证据分类见 [docs/eq-evidence.md](docs/eq-evidence.md)。
- 音箱的通知通道（CCCD）同一时刻只允许一个客户端占用：官方 App 抢占时本程序会收不到 ACK/状态回推，以最后成功回推的状态为准。
- 仅 Windows。核心 BLE 与协议部分理论上可移植，但 UI、WASAPI 采集、壁纸引擎解析都是 Windows 专属实现。
- 不实现、也不计划实现 OTA、固件刷写、恢复出厂、设备解绑等破坏性操作。

## 参与贡献

欢迎 Issue 与 PR。提交协议相关结论时请附：设备/SKU、固件版本、操作步骤、期望与实际结果，并按 `CONFIRMED / OBSERVED / INFERRED / UNKNOWN / SUPERSEDED` 标注证据等级（见 [FACTS.md](FACTS.md)）。原始抓包请先去标识化。

## 许可证

- **代码**（`tools/`、`app/`、脚本、打包配置）：[Apache License 2.0](LICENSE)
- **文档与研究文字**（`docs/`、`results/`、`FACTS.md`）：[CC BY 4.0](LICENSE-DOCS)

第三方依赖（PySide6/Qt、bleak、numpy、Pillow、soundcard、qasync）遵循各自许可证。

## 免责声明

本项目通过公开可得的协议分析实现设备控制，属非官方互操作性研究。使用风险自负：任何对音箱设置的写入都可能因固件差异产生非预期行为。作者不对设备损坏、数据丢失或保修失效负责。请勿将本项目用于商业再分发中的商标暗示。
