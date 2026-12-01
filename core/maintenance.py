"""Ayarlar > Bakım ve Klasörler bölümlerinin yardımcıları."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TEMP_PREFIX = "coverq_"


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def folder_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                pass
    return total


def temp_dirs(base: Path | None = None) -> list[Path]:
    """Analizlerin geçici klasörlerde bıraktığı ``coverq_*`` artıkları."""
    base = Path(base or tempfile.gettempdir())
    try:
        return [p for p in base.iterdir() if p.name.startswith(TEMP_PREFIX) and p.is_dir()]
    except OSError:
        return []


def clear_temp(base: Path | None = None) -> int:
    """Geçici analiz klasörlerini siler; boşaltılan bayt sayısını döndürür."""
    freed = 0
    for path in temp_dirs(base):
        size = folder_size(path)
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            freed += size
    return freed


def log_files(log_dir: Path) -> list[Path]:
    try:
        return sorted(p for p in Path(log_dir).iterdir() if p.is_file() and ".log" in p.name)
    except OSError:
        return []


def clear_logs(log_dir: Path) -> int:
    """Log dosyalarını boşaltır (açık dosya silinemeyebileceği için içi sıfırlanır)."""
    freed = 0
    for path in log_files(log_dir):
        try:
            size = path.stat().st_size
            with open(path, "w", encoding="utf-8"):
                pass
            freed += size
        except OSError:
            continue
    return freed


def open_folder(path: Path) -> None:
    """Klasörü işletim sisteminin dosya gezgininde açar (yoksa oluşturur)."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            raise OSError("Dosya gezgini bulunamadı.")
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
