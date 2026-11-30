# Kurulum sihirbazı: pyinstaller Setup.spec  ->  dist/CoverQ-Setup.exe (tek dosya)
a = Analysis(
    ["installer/__main__.py"],
    pathex=["."],
    datas=[("desktop/coverq.ico", ".")],
    hiddenimports=["installer.core", "installer.wizard", "core.version"],
    excludes=["numpy", "pandas", "matplotlib", "streamlit", "pytest", "coverage", "webview"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="CoverQ-Setup",
    icon="desktop/coverq.ico",
    console=False,
)
