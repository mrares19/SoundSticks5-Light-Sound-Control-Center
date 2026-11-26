"""SoundSticks 5 Desktop Companion App Package

SPDX-License-Identifier: Apache-2.0
"""

from __future__ import annotations

import os
import sys

# Windows 环境下的 DLL 隔离与加载保障
if sys.platform == "win32":
    if getattr(sys, "frozen", False):
        # 打包运行环境：优先注册 PyInstaller 内部目录与子模块目录
        bundle_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        os.environ["PATH"] = bundle_dir + ";" + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            for d in [bundle_dir, os.path.join(bundle_dir, "shiboken6"), os.path.join(bundle_dir, "PySide6")]:
                if os.path.isdir(d):
                    try:
                        os.add_dll_directory(d)
                    except Exception:
                        pass
    else:
        # 开发调试环境：隔离外部旧版冲突，并加载当前虚拟环境的 Library/bin
        clean_paths = [p for p in os.environ.get("PATH", "").split(";") if "anaconda" not in p.lower() or "library" not in p.lower()]
        os.environ["PATH"] = ";".join(clean_paths)
        if hasattr(os, "add_dll_directory"):
            sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
            if os.path.isdir(sys32):
                try:
                    os.add_dll_directory(sys32)
                except Exception:
                    pass

            # 查找当前 virtualenv / conda 下的 PySide6 与 Library/bin
            site_packages = os.path.join(sys.prefix, "Lib", "site-packages", "PySide6")
            if os.path.isdir(site_packages):
                try:
                    os.add_dll_directory(site_packages)
                except Exception:
                    pass
            conda_bin = os.path.join(sys.prefix, "Library", "bin")
            if os.path.isdir(conda_bin):
                try:
                    os.add_dll_directory(conda_bin)
                except Exception:
                    pass

__version__ = "1.0.0"
