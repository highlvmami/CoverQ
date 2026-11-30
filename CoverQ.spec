# PyInstaller tanımı: pyinstaller CoverQ.spec  ->  dist/CoverQ/CoverQ.exe
# Uygulama kodu (ui, core, ...) kaynak olarak paketlenir; Streamlit ui/app.py'yi dosyadan okur.
from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

PROJECT = ["core", "graph", "metrics", "rl", "evaluation", "batch", "ui", "desktop"]
datas, binaries, hiddenimports = [], [], []

for package in ["streamlit", "coverage", "pytest", "_pytest", "pluggy", "iniconfig",
                "radon", "mando", "gymnasium", "networkx", "altair", "pyarrow", "pydeck"]:
    try:
        d, b, h = collect_all(package)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

for package in ["streamlit", "pytest", "coverage", "pandas", "numpy", "matplotlib",
                "gymnasium", "networkx", "radon", "pywebview"]:
    try:
        datas += copy_metadata(package)
    except Exception:
        pass

for package in PROJECT:
    hiddenimports += collect_submodules(package)
    datas.append((package, package))

datas += [("data/humaneval", "data/humaneval"), (".streamlit", ".streamlit")]

a = Analysis(
    ["desktop/main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports + ["webview"],
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="CoverQ",
    icon="desktop/coverq.ico",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="CoverQ")
