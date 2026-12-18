# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：单文件 exe（GUI 无控制台）
#   pyinstaller snapstep.spec

from PyInstaller.utils.hooks import collect_dynamic_libs

a = Analysis(
    ["launcher.py"],
    pathex=["src"],
    binaries=collect_dynamic_libs("uiautomation"),
    datas=[("src/snapstep/resources", "snapstep/resources")],
    hiddenimports=[
        "pynput.keyboard",
        "pynput.mouse",
        "pynput._util.win32",
        "uiautomation",
        "av.video.reformatter",
        "comtypes",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        # 可选 ASR 依赖链：只在用户自己装了 faster-whisper 时才需要，
        # 打包时排除，否则 torch 一家就 378 MB（exe 从 60 多 MB 涨到 300+）。
        "faster_whisper",
        "whisper",
        "torch",
        "torchaudio",
        "torchvision",
        "transformers",
        "ctranslate2",
        "onnxruntime",
        "tokenizers",
        "numpy",
        "scipy",
        "sklearn",
        "pandas",
        "matplotlib",
        "IPython",
        "sympy",
        "huggingface_hub",
        "pytest",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="SnapStep",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="src/snapstep/resources/icon.ico",
)
