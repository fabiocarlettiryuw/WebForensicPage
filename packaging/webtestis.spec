# -*- mode: python ; coding: utf-8 -*-
"""Specifica PyInstaller: produce webforensicpage.exe (CLI) e webforensicpage-gui.exe (finestra).

Build:
    pyinstaller packaging/webforensicpage.spec --clean --noconfirm
"""
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = (
    collect_submodules("asn1crypto")
    + collect_submodules("dns")
    + ["webforensicpage.gui", "tkinter", "tkinter.ttk", "tkinter.filedialog",
       "tkinter.messagebox", "warcio", "reportlab.graphics", "requests"]
)
datas = collect_data_files("certifi") + collect_data_files("playwright")

cli_analysis = Analysis(
    ["entry_cli.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    excludes=["matplotlib", "numpy", "PIL", "pytest"],
    noarchive=False,
)
gui_analysis = Analysis(
    ["entry_gui.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    excludes=["matplotlib", "numpy", "PIL", "pytest"],
    noarchive=False,
)

cli_pyz = PYZ(cli_analysis.pure)
gui_pyz = PYZ(gui_analysis.pure)

cli_exe = EXE(
    cli_pyz, cli_analysis.scripts, cli_analysis.binaries, cli_analysis.datas, [],
    name="webforensicpage",
    console=True,
    icon="icon.ico" if sys.platform == "win32" else None,
    upx=False,
    version="version_info.txt" if sys.platform == "win32" else None,
)
gui_exe = EXE(
    gui_pyz, gui_analysis.scripts, gui_analysis.binaries, gui_analysis.datas, [],
    name="webforensicpage-gui",
    console=False,
    icon="icon.ico" if sys.platform == "win32" else None,
    upx=False,
    version="version_info.txt" if sys.platform == "win32" else None,
)
