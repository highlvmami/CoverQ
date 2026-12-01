"""GitHub sürümlerinden otomatik güncelleme.

Açılışta ``releases/latest`` sorgulanır. Yayınlanan sürüm (ör. ``v1.2.0``) çalışan
sürümden yeniyse:

* **Masaüstü uygulaması (.exe):** ``CoverQ-windows.zip`` indirilir, geçici klasöre
  açılır; uygulama kapanınca dosyaları kurulum klasörüne kopyalayıp uygulamayı yeniden
  başlatan küçük bir betik çalıştırılır.
* **Kaynak koddan çalışırken:** ``git pull`` ve ``pip install -r requirements.txt``.

Ağ yoksa ya da GitHub yanıt vermezse güncelleme sessizce atlanır.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

from core.version import REPOSITORY, __version__

API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ASSET_SUFFIX = "windows.zip"
FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Release:
    version: str
    asset_url: str | None
    notes: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    """``v1.2.10`` -> (1, 2, 10). Sayı olmayan parçalar 0 sayılır."""
    parts = []
    for piece in text.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def latest_release(timeout: float = 4.0, url: str = API) -> Release | None:
    """GitHub'daki son sürüm; ağ hatasında ``None``."""
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "CoverQ-updater"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.load(resp)
    except Exception:  # noqa: BLE001 - çevrimdışı ya da API sınırı: güncellemeyi atla
        return None
    tag = data.get("tag_name") or ""
    if not tag:
        return None
    asset = next((a.get("browser_download_url") for a in data.get("assets", [])
                  if str(a.get("name", "")).endswith(ASSET_SUFFIX)), None)
    return Release(tag.lstrip("vV"), asset, data.get("body") or "")


def release_for(version: str, timeout: float = 4.0) -> Release | None:
    """Belirli bir sürümün GitHub kaydı (sürüm notları için); bulunamazsa ``None``."""
    url = f"https://api.github.com/repos/{REPOSITORY}/releases/tags/v{version.lstrip('vV')}"
    return latest_release(timeout, url)


def check() -> Release | None:
    """Daha yeni bir sürüm varsa onu döndürür."""
    release = latest_release()
    if release and is_newer(release.version):
        return release
    return None


# ---------------------------------------------------------------------------
# Kaynak koddan çalışma
# ---------------------------------------------------------------------------
def update_source(progress=None) -> bool:
    """``git pull`` ile günceller. Git deposu değilse ``False``."""
    if not (SOURCE_ROOT / ".git").exists() or not shutil.which("git"):
        return False
    if progress:
        progress("Kod güncelleniyor (git pull)...")
    pulled = subprocess.run(["git", "pull", "--ff-only"], cwd=SOURCE_ROOT,
                            capture_output=True, text=True)
    if pulled.returncode != 0:
        return False
    if progress:
        progress("Bağımlılıklar güncelleniyor...")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
                   cwd=SOURCE_ROOT, capture_output=True)
    return True


# ---------------------------------------------------------------------------
# Masaüstü uygulaması (.exe)
# ---------------------------------------------------------------------------
def download(url: str, target: Path, progress=None) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "CoverQ-updater"})
    with urllib.request.urlopen(request, timeout=30) as resp, open(target, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while chunk := resp.read(1 << 16):
            fh.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(f"Yeni sürüm indiriliyor... %{100 * done // total}")


def prepare_frozen_update(release: Release, progress=None) -> Path:
    """Zip'i indirip açar; yeni dosyaların bulunduğu klasörü döndürür."""
    if not release.asset_url:
        raise RuntimeError("Sürümde Windows paketi yok.")
    work = Path(tempfile.mkdtemp(prefix="coverq_update_"))
    archive = work / "CoverQ.zip"
    download(release.asset_url, archive, progress)
    if progress:
        progress("Dosyalar açılıyor...")
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(work / "new")
    exe = next((work / "new").rglob("CoverQ.exe"), None)
    if exe is None:
        raise RuntimeError("Pakette CoverQ.exe bulunamadı.")
    return exe.parent


def swap_script(new_dir: Path, app_dir: Path, pid: int) -> str:
    """Uygulama kapandıktan sonra dosyaları kopyalayıp yeniden başlatan Windows betiği."""
    return (
        "@echo off\r\n"
        ":wait\r\n"
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && '
        "(timeout /t 1 /nobreak >nul & goto wait)\r\n"
        f'robocopy "{new_dir}" "{app_dir}" /E /R:3 /W:1 /NFL /NDL /NJH /NJS >nul\r\n'
        f'start "" "{app_dir / "CoverQ.exe"}"\r\n'
        'del "%~f0"\r\n'
    )


def launch_swap(new_dir: Path) -> None:
    """Değiştirme betiğini ayrı süreçte başlatır; çağıran uygulama hemen kapanmalıdır."""
    app_dir = Path(sys.executable).resolve().parent
    script = Path(tempfile.gettempdir()) / "coverq_update.bat"
    script.write_text(swap_script(new_dir, app_dir, os.getpid()), encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(["cmd", "/c", str(script)], creationflags=flags, close_fds=True)
