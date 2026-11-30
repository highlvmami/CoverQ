"""Kurulum sihirbazının arayüzden bağımsız işleri.

GitHub'daki son sürümü bulur, ``CoverQ-windows.zip`` paketini indirir, dosyaları tek
tek kurulum klasörüne açar (her dosya için geri çağırım yapılır, sihirbaz bunu listeler),
kısayolları ve Windows "Uygulamalar" kaydını oluşturur.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

from core.version import REPOSITORY

API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ASSET_SUFFIX = "windows.zip"
APP_NAME = "CoverQ"
EXE_NAME = "CoverQ.exe"
MANIFEST = "kurulum.json"
UNINSTALLER = "Kaldir.cmd"
HEADERS = {"User-Agent": "CoverQ-setup", "Accept": "application/vnd.github+json"}

KINDS = [  # (uzantılar, tür adı) - ilk eşleşen kazanır
    ({".exe"}, "Uygulama"),
    ({".dll", ".pyd", ".so"}, "Kütüphane"),
    ({".py", ".pyc", ".pyi"}, "Python modülü"),
    ({".json", ".jsonl", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".txt", ".csv",
      ".parquet"}, "Veri / ayar"),
    ({".js", ".css", ".html", ".map", ".woff", ".woff2", ".ttf", ".otf"}, "Arayüz"),
    ({".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp"}, "Görsel"),
]


class Cancelled(Exception):
    """Kullanıcı kurulumu iptal etti."""


@dataclass
class ReleaseInfo:
    version: str
    url: str
    size: int
    published: str = ""
    notes: str = ""


@dataclass
class FileEntry:
    path: str          # kurulum klasörüne göre yol (ör. _internal/streamlit/__init__.py)
    size: int
    compressed: int
    kind: str

    @property
    def folder(self) -> str:
        parent = str(PurePosixPath(self.path).parent)
        return "" if parent == "." else parent

    @property
    def name(self) -> str:
        return PurePosixPath(self.path).name


@dataclass
class InstallReport:
    version: str
    target: str
    files: list[FileEntry] = field(default_factory=list)
    downloaded: int = 0
    download_seconds: float = 0.0
    extract_seconds: float = 0.0
    shortcuts: list[str] = field(default_factory=list)

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files)

    def by_kind(self) -> list[tuple[str, int, int]]:
        """(tür, dosya sayısı, toplam boyut), boyuta göre büyükten küçüğe."""
        groups: dict[str, list[int]] = {}
        for f in self.files:
            g = groups.setdefault(f.kind, [0, 0])
            g[0] += 1
            g[1] += f.size
        return sorted(((k, c, s) for k, (c, s) in groups.items()), key=lambda r: -r[2])

    def to_json(self) -> str:
        data = {"version": self.version, "target": self.target,
                "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "file_count": len(self.files), "total_size": self.total_size,
                "downloaded": self.downloaded, "shortcuts": self.shortcuts,
                "files": [asdict(f) for f in self.files]}
        return json.dumps(data, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------
def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def human_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} sn"
    return f"{seconds // 60} dk {seconds % 60:02d} sn"


def file_kind(path: str) -> str:
    suffix = PurePosixPath(path).suffix.lower()
    for suffixes, name in KINDS:
        if suffix in suffixes:
            return name
    return "Diğer"


def default_target() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "Programs" / APP_NAME
    return Path.home() / "AppData" / "Local" / "Programs" / APP_NAME


def free_space(path: Path) -> int:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        return shutil.disk_usage(probe).free
    except OSError:
        return 0


def installed_version(target: Path) -> str | None:
    try:
        return json.loads((target / MANIFEST).read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Sürüm ve indirme
# ---------------------------------------------------------------------------
def latest_release(timeout: float = 10.0) -> ReleaseInfo:
    request = urllib.request.Request(API, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        data = json.load(resp)
    return parse_release(data)


def parse_release(data: dict) -> ReleaseInfo:
    asset = next((a for a in data.get("assets", [])
                  if str(a.get("name", "")).endswith(ASSET_SUFFIX)), None)
    if asset is None:
        raise RuntimeError("Son sürümde Windows paketi bulunamadı.")
    return ReleaseInfo(version=str(data.get("tag_name", "")).lstrip("vV"),
                       url=asset["browser_download_url"], size=int(asset.get("size") or 0),
                       published=str(data.get("published_at", ""))[:10],
                       notes=data.get("body") or "")


def download(url: str, target: Path, on_progress=None,
             cancel: threading.Event | None = None, expected: int = 0) -> int:
    """İndirir; ``on_progress(indirilen, toplam, hız_B/sn)``. İndirilen bayt sayısını döndürür."""
    request = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
    started = time.monotonic()
    done = 0
    with urllib.request.urlopen(request, timeout=30) as resp, open(target, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0) or expected
        last = 0.0
        while chunk := resp.read(1 << 17):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            fh.write(chunk)
            done += len(chunk)
            now = time.monotonic()
            if on_progress and (now - last > 0.1 or done == total):
                last = now
                on_progress(done, total, done / max(now - started, 1e-6))
    if total and done != total:
        raise RuntimeError(f"İndirme yarım kaldı ({human_size(done)} / {human_size(total)}).")
    if on_progress:
        on_progress(done, total or done, done / max(time.monotonic() - started, 1e-6))
    return done


# ---------------------------------------------------------------------------
# Dosyaları açma
# ---------------------------------------------------------------------------
def _members(zf: zipfile.ZipFile) -> tuple[list[zipfile.ZipInfo], str]:
    """Dosya üyeleri ve ortak üst klasör öneki (``CoverQ/``)."""
    files = [m for m in zf.infolist() if not m.is_dir()]
    exe = next((m.filename for m in files if PurePosixPath(m.filename).name == EXE_NAME), None)
    if exe is None:
        raise RuntimeError(f"Pakette {EXE_NAME} bulunamadı.")
    parent = str(PurePosixPath(exe).parent)
    prefix = "" if parent == "." else parent + "/"
    return [m for m in files if m.filename.startswith(prefix)], prefix


def extract(archive: Path, target: Path, on_file=None,
            cancel: threading.Event | None = None) -> list[FileEntry]:
    """Zip'i dosya dosya ``target`` klasörüne açar; her dosyada ``on_file(entry, i, n)``."""
    entries: list[FileEntry] = []
    root = target.resolve()
    with zipfile.ZipFile(archive) as zf:
        members, prefix = _members(zf)
        for i, member in enumerate(members, 1):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            rel = member.filename[len(prefix):]
            dest = (root / rel).resolve()
            if root not in dest.parents:
                raise RuntimeError(f"Geçersiz dosya yolu: {member.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            entry = FileEntry(rel, member.file_size, member.compress_size, file_kind(rel))
            entries.append(entry)
            if on_file:
                on_file(entry, i, len(members))
    return entries


# ---------------------------------------------------------------------------
# Windows entegrasyonu
# ---------------------------------------------------------------------------
def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def create_shortcut(link: Path, target: Path, workdir: Path, icon: Path | None = None) -> bool:
    if os.name != "nt":
        return False
    link.parent.mkdir(parents=True, exist_ok=True)
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(str(link))});"
              f"$s.TargetPath={_ps_quote(str(target))};"
              f"$s.WorkingDirectory={_ps_quote(str(workdir))};"
              f"$s.IconLocation={_ps_quote(str(icon or target))};$s.Save()")
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode == 0 and link.exists()


def shortcut_paths() -> dict[str, Path]:
    home = Path.home()
    appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    desktop = home / "Desktop"
    if os.name == "nt":
        try:  # OneDrive'a taşınmış masaüstü
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "[Environment]::GetFolderPath('Desktop')"],
                                 capture_output=True, text=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
            if out.returncode == 0 and out.stdout.strip():
                desktop = Path(out.stdout.strip())
        except OSError:
            pass
    start = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return {"desktop": desktop / f"{APP_NAME}.lnk", "start": start / f"{APP_NAME}.lnk"}


def uninstall_script(target: Path, shortcuts: list[str]) -> str:
    lines = ["@echo off", "chcp 65001 >nul",
             f'tasklist /FI "IMAGENAME eq {EXE_NAME}" 2>nul | find /I "{EXE_NAME}" >nul && '
             f'(echo CoverQ açık. Önce uygulamayı kapatın. & pause & exit /b 1)']
    lines += [f'del /q "{s}" 2>nul' for s in shortcuts]
    lines += [rf'reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"'
              " /f >nul 2>&1",
              "echo CoverQ kaldırıldı.",
              f'cd /d "%TEMP%" & start "" /b cmd /c "timeout /t 1 >nul & rmdir /s /q "{target}""']
    return "\r\n".join(lines) + "\r\n"


def register_uninstall(target: Path, version: str, size: int) -> None:
    if os.name != "nt":
        return
    import winreg
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_NAME}"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
        values = {"DisplayName": APP_NAME, "DisplayVersion": version,
                  "Publisher": REPOSITORY.split("/")[0],
                  "DisplayIcon": str(target / EXE_NAME), "InstallLocation": str(target),
                  "UninstallString": f'cmd /c "{target / UNINSTALLER}"',
                  "URLInfoAbout": f"https://github.com/{REPOSITORY}"}
        for name, value in values.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size // 1024)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def app_running() -> bool:
    if os.name != "nt":
        return False
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {EXE_NAME}"], capture_output=True,
                         text=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return EXE_NAME.lower() in out.stdout.lower()


def launch(target: Path) -> None:
    exe = target / EXE_NAME
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(exe)], cwd=target, creationflags=flags, close_fds=True)


def finalize(report: InstallReport, desktop: bool, start_menu: bool) -> None:
    """Kısayolları, kaldırma betiğini, kaydı ve dosya listesini yazar."""
    target = Path(report.target)
    exe = target / EXE_NAME
    links = shortcut_paths()
    for wanted, key in ((desktop, "desktop"), (start_menu, "start")):
        if wanted and create_shortcut(links[key], exe, target):
            report.shortcuts.append(str(links[key]))
    (target / UNINSTALLER).write_text(uninstall_script(target, report.shortcuts),
                                      encoding="utf-8")
    (target / MANIFEST).write_text(report.to_json(), encoding="utf-8")
    try:
        register_uninstall(target, report.version, report.total_size)
    except OSError:
        pass


def install(release: ReleaseInfo, target: Path, work: Path, on_progress=None, on_file=None,
            on_phase=None, cancel: threading.Event | None = None) -> InstallReport:
    """İndir + aç. Kısayollar için ardından ``finalize`` çağrılır."""
    report = InstallReport(release.version, str(target))
    work.mkdir(parents=True, exist_ok=True)
    archive = work / "CoverQ-windows.zip"
    try:
        if on_phase:
            on_phase("download")
        t0 = time.monotonic()
        report.downloaded = download(release.url, archive, on_progress, cancel, release.size)
        report.download_seconds = time.monotonic() - t0
        if on_phase:
            on_phase("extract")
        t0 = time.monotonic()
        target.mkdir(parents=True, exist_ok=True)
        report.files = extract(archive, target, on_file, cancel)
        report.extract_seconds = time.monotonic() - t0
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return report


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
