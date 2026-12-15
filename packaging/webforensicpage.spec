# -*- mode: python ; coding: utf-8 -*-
"""Specifica PyInstaller: produce webforensicpage e webforensicpage-gui.

Build:
    pyinstaller packaging/webforensicpage.spec --clean --noconfirm

PyInstaller esegue lo spec con la directory corrente sulla radice del progetto,
non su packaging/: tutti i percorsi sono quindi ancorati a SPECPATH, che e' la
cartella dello spec, altrimenti i file di ingresso non verrebbero trovati.
"""
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

QUI = os.path.abspath(SPECPATH)
RADICE = os.path.dirname(QUI)
WINDOWS = sys.platform == "win32"

# Risorse facoltative: l'icona non e' nel repository, il file di versione si'.
ICONA = os.path.join(QUI, "icon.ico")
ICONA = ICONA if (WINDOWS and os.path.isfile(ICONA)) else None
VERSIONE = os.path.join(QUI, "version_info.txt")
VERSIONE = VERSIONE if (WINDOWS and os.path.isfile(VERSIONE)) else None

hidden = (
    collect_submodules("asn1crypto")
    + collect_submodules("dns")
    + [
        "webforensicpage.gui",
        "webforensicpage.profiles",
        "tkinter",
        "tkinter.ttk",
        "tkinter.filedialog",
        "tkinter.messagebox",
        "warcio",
        "reportlab.graphics",
        "requests",
    ]
)
datas = collect_data_files("certifi") + collect_data_files("playwright")
esclusi = ["matplotlib", "numpy", "pytest", "ruff"]


def analizza(ingresso):
    return Analysis(
        [os.path.join(QUI, ingresso)],
        pathex=[RADICE],
        binaries=[],
        datas=datas,
        hiddenimports=hidden,
        excludes=esclusi,
        noarchive=False,
    )


cli_analysis = analizza("entry_cli.py")
gui_analysis = analizza("entry_gui.py")

cli_pyz = PYZ(cli_analysis.pure)
gui_pyz = PYZ(gui_analysis.pure)

cli_exe = EXE(
    cli_pyz, cli_analysis.scripts, cli_analysis.binaries, cli_analysis.datas, [],
    name="webforensicpage",
    console=True,
    icon=ICONA,
    version=VERSIONE,
    upx=False,
)
gui_exe = EXE(
    gui_pyz, gui_analysis.scripts, gui_analysis.binaries, gui_analysis.datas, [],
    name="webforensicpage-gui",
    console=False,
    icon=ICONA,
    version=VERSIONE,
    upx=False,
)
