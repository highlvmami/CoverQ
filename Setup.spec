# Kurulum sihirbazı: pyinstaller Setup.spec  ->  dist/CoverQ-Setup.exe (tek dosya)
# Sihirbaz uygulamayı içermez; GitHub'dan indirir. Exe'yi küçük tutmak için kullanılmayan
# Python modülleri ve Tcl/Tk'nin gereksiz verileri (saat dilimleri, Uzak Doğu kodlamaları,
# örnekler) dışarıda bırakılır.
import re

a = Analysis(
    ["installer/__main__.py"],
    pathex=["."],
    datas=[("desktop/coverq.ico", ".")],
    hiddenimports=["installer.core", "installer.wizard", "core.version", "core.package_archive",
                   "installer.selftest"],
    excludes=["numpy", "pandas", "matplotlib", "streamlit", "pytest", "coverage", "webview",
              "unittest", "pydoc", "doctest", "pdb", "sqlite3", "xmlrpc", "multiprocessing",
              "asyncio", "concurrent", "decimal", "_decimal", "lib2to3", "idlelib",
              "tkinter.test", "curses", "distutils", "setuptools", "pkg_resources"],
    noarchive=False,
)
DROP = re.compile("|".join([
    r"^_tcl_data/(tzdata|msgs)/",
    r"^_tk_data/(demos|images|msgs)/",
    r"^_tcl_data/encoding/(big5|cns|cp9[3-5]|euc|gb|jis|ksc|shiftjis|macJapan|dingbats)",
]))
a.datas = [e for e in a.datas if not DROP.search(e[0].replace("\\", "/"))]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="CoverQ-Setup",
    icon="desktop/coverq.ico",
    console=False,
)
