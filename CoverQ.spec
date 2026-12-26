# PyInstaller tanımı: pyinstaller CoverQ.spec  ->  dist/CoverQ/CoverQ.exe
# Uygulama kodu (ui, core, ...) kaynak olarak paketlenir; Streamlit ui/app.py'yi dosyadan okur.
# Kullanılmayan büyük parçalar (pyarrow Flight/Substrait, pydeck, Pillow AVIF, testler,
# başlık/.lib/.map dosyaları) DROP listesiyle dışarıda bırakılır; indirme boyutu küçülür.
import re

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

PROJECT = ["core", "graph", "metrics", "rl", "evaluation", "batch", "ui", "desktop"]
datas, binaries, hiddenimports = [], [], []

for package in ["streamlit", "coverage", "pytest", "_pytest", "pluggy", "iniconfig",
                "radon", "mando", "gymnasium", "networkx", "altair", "pyarrow"]:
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

datas += [("data/humaneval", "data/humaneval"), ("data/ornekler", "data/ornekler"), (".streamlit", ".streamlit")]

a = Analysis(
    ["desktop/main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    # matplotlib kancası yalnızca kullanılan arka uçları alır; PDF raporu için backend_pdf gerekir
    hiddenimports=hiddenimports + ["webview", "openpyxl", "matplotlib.backends.backend_pdf"],
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "pydeck", "PIL._avif",
              "pyarrow.tests", "networkx.tests"],
    noarchive=False,
)

DROP = re.compile("|".join([
    r"^pyarrow/(arrow_flight|arrow_python_flight|arrow_substrait|_flight\.|_substrait\.)",
    r"^pyarrow/(_pyarrow_cpp_tests|gandiva)",
    r"^pyarrow/(include|src|tests)/",
    r"^pydeck/",
    r"^PIL/_avif\.",
    r"^networkx/(.+/)?tests/",
    r"^_test(capi|internalcapi|buffer|multiphase|singlephase|clinic|importmultiple|limitedcapi)",
    r"\.(lib|h|hpp|pxd|pyx|pxi|map)$",
]))


def keep(entry):
    return not DROP.search(entry[0].replace("\\", "/"))


a.binaries = [e for e in a.binaries if keep(e)]
a.datas = [e for e in a.datas if keep(e)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="CoverQ",
    icon="desktop/coverq.ico",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="CoverQ")
