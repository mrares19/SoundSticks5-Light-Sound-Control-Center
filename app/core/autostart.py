#!/usr/bin/env python3
"""Windows 开机自启动管理模块 (HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run)

功能：
- 检测当前程序是否已注册 Windows 开机自启
- 注册/注销开机自启动
- 自动适配 pythonw.exe (无控制台黑框) 与 --minimized 参数 (静默托盘常驻，UI 不主动弹出)
- 兼容独立打包二进制 (.exe) 与源码开发运行环境

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import logging
import os
import sys

logger = logging.getLogger(__name__)

APP_REG_NAME = "SoundStick5Controller"
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_autostart_command() -> str:
    """构建静默后台开机自启命令行 (使用 pythonw.exe + --minimized 消除控制台并默认常驻托盘)"""
    # 1. 兼容打包为独立 .exe 的情况 (PyInstaller / Nuitka)
    if getattr(sys, "frozen", False):
        exe_path = os.path.abspath(sys.executable)
        return f'"{exe_path}" --minimized'

    # 2. 源码运行环境：优先使用同一环境下的 pythonw.exe 避免开机弹出黑色终端窗口
    py_dir = os.path.dirname(sys.executable)
    pythonw_candidate = os.path.join(py_dir, "pythonw.exe")
    python_bin = pythonw_candidate if os.path.isfile(pythonw_candidate) else sys.executable

    # 定位 run_app.py 根启动脚本绝对路径
    # 当前文件位于 app/core/autostart.py -> 往上两层到达项目根目录
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(current_dir, "..", ".."))
    run_app_path = os.path.join(project_root, "run_app.py")

    if not os.path.isfile(run_app_path):
        cwd_candidate = os.path.abspath("run_app.py")
        if os.path.isfile(cwd_candidate):
            run_app_path = cwd_candidate

    return f'"{python_bin}" "{run_app_path}" --minimized'


def is_autostart_enabled() -> bool:
    """检测当前是否已开启开机自启动"""
    if sys.platform != "win32":
        return False

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_REG_NAME)
            return bool(val and val.strip())
    except FileNotFoundError:
        return False
    except Exception as e:
        logger.warning("检查开机自启动注册表项失败: %s", e)
        return False


def set_autostart_enabled(enabled: bool) -> bool:
    """设置或取消 Windows 开机自启动"""
    if sys.platform != "win32":
        logger.info("非 Windows 平台，跳过注册表设置")
        return False

    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = get_autostart_command()
                winreg.SetValueEx(key, APP_REG_NAME, 0, winreg.REG_SZ, cmd)
                logger.info("已成功写入开机自启动项: %s -> %s", APP_REG_NAME, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_REG_NAME)
                    logger.info("已成功删除开机自启动项: %s", APP_REG_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception as e:
        logger.error("设置开机自启动失败: %s", e)
        return False
