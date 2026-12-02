"""GitHub sürümlerinden otomatik güncelleme.

Açılışta ``releases/latest`` sorgulanır. Yayınlanan sürüm (ör. ``v1.2.0``) çalışan
sürümden yeniyse:

* **Masaüstü uygulaması (.exe):** ``CoverQ-windows.tar.xz`` (yoksa ``.zip``) indirilir,
  SHA-256 özetiyle doğrulanır ve geçici klasöre açılır. Yeni sürümün ``CoverQ.exe``'si ``--apply-update`` ile başlatılır; eski uygulama
  kapanınca dosyaları kurulum klasörüne kopyalar ve uygulamayı yeniden açar. Her adım
  ``~/CoverQ/logs/update.log`` dosyasına yazılır.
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
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from core import package_archive as pkg
from core.version import REPOSITORY, __version__

API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Release:
    version: str
    asset_url: str | None
    notes: str = ""
    sha256: str = ""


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
    asset = pkg.pick_asset(data.get("assets", []))
    return Release(tag.lstrip("vV"), asset.url if asset else None, data.get("body") or "",
                   asset.sha256 if asset else "")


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
    """Paketi indirir, doğrular ve açar; yeni dosyaların bulunduğu klasörü döndürür."""
    if not release.asset_url:
        raise RuntimeError("Sürümde Windows paketi yok.")
    work = Path(tempfile.mkdtemp(prefix="coverq_update_"))
    archive = work / pkg.archive_name(release.asset_url)
    download(release.asset_url, archive, progress)
    if progress:
        progress("Paket doğrulanıyor...")
    pkg.verify(archive, release.sha256)
    if progress:
        progress("Dosyalar açılıyor...")
    new_dir = work / "new"
    pkg.extract(archive, new_dir)
    archive.unlink(missing_ok=True)
    if not (new_dir / "CoverQ.exe").exists():
        raise RuntimeError("Pakette CoverQ.exe bulunamadı.")
    return new_dir


# ---------------------------------------------------------------------------
# Kurulum: yeni sürümün kendi CoverQ.exe'si dosyaları kopyalar ve uygulamayı açar
# ---------------------------------------------------------------------------
# Eskiden bu iş bir .bat betiğiyle yapılıyordu. cmd betiği OEM kod sayfasıyla okuduğu
# için Türkçe karakter içeren klasör yollarında (ör. C:\Users\Oruçoğlu) kopyalama ve
# yeniden başlatma sessizce başarısız oluyordu. Artık indirilen yeni sürümün exe'si
# ``--apply-update`` ile çağrılır; işi Python yapar ve her adımı loga yazar.
APPLY_FLAG = "--apply-update"
NO_RESTART_FLAG = "--no-restart"
STATE_FILE = Path.home() / "CoverQ" / "update_state.json"
UPDATE_LOG = Path.home() / "CoverQ" / "logs" / "update.log"
RETRY_AFTER = 6 * 3600   # başarısız bir sürüm bu kadar saniye sonra yeniden denenir
MAX_ATTEMPTS = 2


def _log(text: str, log_file: Path | None = None) -> None:
    import datetime
    path = log_file or UPDATE_LOG
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")
    except OSError:
        pass


def _detached_flags(breakaway: bool = True) -> int:
    if os.name != "nt":
        return 0
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    if breakaway:
        flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
    return flags


EXE_NAME = "CoverQ.exe"


def _safe_command(cmd: list[str], cwd: Path) -> tuple[list[str], Path]:
    """Başlatılacak komutu doğrular: yalnızca var olan CoverQ.exe, kabuk kullanılmadan,
    güncelleme bayrağı, var olan klasör yolları ve süreç numarası kabul edilir."""
    exe = Path(cmd[0]).resolve()
    if exe.name != EXE_NAME or not exe.is_file():
        raise ValueError(f"Beklenmeyen program: {exe}")
    args = [str(exe)]
    for arg in cmd[1:]:
        if arg == APPLY_FLAG or arg.isdigit():
            args.append(arg)
        elif Path(arg).resolve().is_dir():
            args.append(str(Path(arg).resolve()))
        else:
            raise ValueError(f"Beklenmeyen argüman: {arg}")
    folder = Path(cwd).resolve()
    if not folder.is_dir():
        raise ValueError(f"Klasör yok: {folder}")
    return args, folder


def _spawn_detached(cmd: list[str], cwd: Path) -> subprocess.Popen:
    """Çağıran süreç kapansa da yaşayan ayrı bir süreç başlatır."""
    cmd, cwd = _safe_command(cmd, cwd)
    try:
        return subprocess.Popen(cmd, cwd=cwd, creationflags=_detached_flags(True),
                                close_fds=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        # Bazı ortamlarda iş nesnesinden ayrılmaya izin verilmez.
        return subprocess.Popen(cmd, cwd=cwd, creationflags=_detached_flags(False),
                                close_fds=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for_exit(pid: int, timeout: float = 60.0) -> bool:
    """``pid`` süreci kapanana kadar bekler; kapandıysa ``True``."""
    deadline = time.monotonic() + timeout
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
        if not handle:
            return True                                          # süreç zaten yok
        try:
            return kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0
        finally:
            kernel32.CloseHandle(handle)
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except (ProcessLookupError, PermissionError, OSError):
            return True
        time.sleep(0.2)
    return False


def copy_tree(src: Path, dst: Path, retries: int = 30, delay: float = 1.0,
              log=None) -> list[str]:
    """``src`` içeriğini ``dst`` üzerine yazar. Kilitli dosyalar için yeniden dener.

    Kopyalanamayan dosyaların göreli yollarını döndürür.
    """
    failed = []
    src, dst = Path(os.path.realpath(src)), Path(os.path.realpath(dst))
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        target_real = os.path.realpath(dst / rel)
        if not target_real.startswith(str(dst) + os.sep):
            raise ValueError(f"Klasör dışına yazma engellendi: {rel}")
        target = Path(target_real)
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(retries):
            try:
                shutil.copy2(path, target)
                break
            except OSError as exc:
                if attempt == retries - 1:
                    failed.append(str(rel))
                    if log:
                        log(f"Kopyalanamadı: {rel} ({exc})")
                else:
                    time.sleep(delay)
    return failed


def apply_update(new_dir: Path, app_dir: Path, pid: int, restart: bool = True,
                 log_file: Path | None = None) -> int:
    """Eski uygulama kapanınca yeni dosyaları kurar ve uygulamayı yeniden başlatır."""
    log = lambda text: _log(text, log_file)  # noqa: E731
    log(f"Kurulum başladı: {new_dir} -> {app_dir} (bekleniyor: süreç {pid})")
    if not wait_for_exit(pid, timeout=60):
        log("Eski uygulama 60 sn içinde kapanmadı; yine de kopyalanıyor.")
    time.sleep(0.5)
    failed = copy_tree(new_dir, app_dir, log=log)
    if failed:
        log(f"{len(failed)} dosya kopyalanamadı.")
    else:
        log("Tüm dosyalar kopyalandı.")
    if restart:
        exe = app_dir / "CoverQ.exe"
        _spawn_detached([str(exe)], cwd=app_dir)
        log(f"Uygulama yeniden başlatıldı: {exe}")
    return 1 if failed else 0


def launch_apply(release: Release, new_dir: Path) -> None:
    """Yeni sürümün exe'sini kurulum için başlatır; çağıran uygulama hemen kapanmalıdır."""
    app_dir = Path(sys.executable).resolve().parent
    exe = new_dir / "CoverQ.exe"
    record_attempt(release.version)
    _log(f"v{__version__} -> v{release.version} güncellemesi başlatılıyor")
    _spawn_detached([str(exe), APPLY_FLAG, str(new_dir), str(app_dir), str(os.getpid())],
                    cwd=new_dir)


# ---------------------------------------------------------------------------
# Sonsuz döngü koruması: aynı sürüm tekrar tekrar kurulamazsa her açılışta indirilmez
# ---------------------------------------------------------------------------
def _read_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_attempt(version: str) -> None:
    state = _read_state()
    attempts = state.get("attempts", 0) + 1 if state.get("version") == version else 1
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps({"version": version, "attempts": attempts,
                                          "time": time.time()}), encoding="utf-8")
    except OSError:
        pass


def should_install(version: str) -> bool:
    """Bu sürüm daha önce kurulamadıysa yeniden denemeden önce bir süre bekler."""
    state = _read_state()
    if state.get("version") != version:
        return True
    if state.get("attempts", 0) < MAX_ATTEMPTS:
        return True
    return time.time() - state.get("time", 0) > RETRY_AFTER


def finish_update() -> str | None:
    """Açılışta çağrılır. Az önce bu sürüme güncellendiyse sürüm numarasını döndürür."""
    state = _read_state()
    version = state.get("version")
    if version and not is_newer(version):
        try:
            STATE_FILE.unlink()
        except OSError:
            pass
        _log(f"v{__version__} sürümüne güncelleme tamamlandı.")
        return version
    return None
