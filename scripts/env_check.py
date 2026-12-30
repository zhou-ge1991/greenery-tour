# -*- coding: utf-8 -*-
"""绿化定妆照 skill 环境自检：Python 依赖 + Blender + ODA File Converter。

用法：python env_check.py
退出码 0 = 全部就绪；非 0 = 有缺项（逐条打印）。
"""
import os
import shutil
import subprocess
import sys

missing = []

print("== 1/3 Python 依赖 ==")
for mod in ["fitz", "ezdxf", "PIL", "scipy", "numpy"]:
    try:
        __import__(mod)
        print("  [OK]", mod)
    except ImportError:
        print("  [缺]", mod)
        missing.append("pip install " + {"fitz": "PyMuPDF", "ezdxf": "ezdxf",
                                         "PIL": "Pillow", "scipy": "scipy",
                                         "numpy": "numpy"}[mod])

print("== 2/3 Blender ==")
blender = shutil.which("blender")
if not blender:
    for cand in [r"C:\Program Files\Blender Foundation\Blender\blender.exe",
                 r"C:\Blender\blender.exe"]:
        if os.path.exists(cand):
            blender = cand
            break
if blender:
    print("  [OK] blender.exe:", blender)
else:
    print("  [缺] Blender 3.2.2+ 未找到（需加入 PATH 或安装）")
    missing.append("安装 Blender 3.2.2+，解压版把目录加入用户 PATH 即可")

print("== 3/3 ODA File Converter ==")
oda = shutil.which("ODAFileConverter")
if not oda:
    for cand in [r"C:\Program Files\ODA\ODAFileConverter\ODAFileConverter.exe",
                 r"C:\ODA\SourceDir\ODAFileConverter.exe"]:
        if os.path.exists(cand):
            oda = cand
            break
if oda:
    print("  [OK] ODAFileConverter:", oda)
else:
    print("  [缺] ODA File Converter 未找到（DWG 转 DXF 必需，仅当图纸为 DWG 时）")
    missing.append("安装 ODA File Converter（opendesign.com 免费下载）")

print("== 结果 ==")
if missing:
    print("缺 %d 项，按序补齐：" % len(missing))
    for m in missing:
        print("  -", m)
    sys.exit(1)
print("环境就绪，可开始建模。")
