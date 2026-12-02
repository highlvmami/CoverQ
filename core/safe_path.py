"""Dışarıdan (komut satırı, arayüz) gelen dosya yollarını doğrular.

Yol gerçek konumuna çözülür (``..`` ve sembolik bağlar açılır) ve izin verilen
kök klasörlerden birinin içinde olduğu denetlenir. Böylece göreli yol hileleriyle
beklenmeyen bir yere okuma/yazma yapılamaz (path traversal).
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from core.config import PROJECT_ROOT, USER_DIR


class UnsafePathError(ValueError):
    """Yol izin verilen klasörlerin dışında."""


def allowed_roots() -> list[str]:
    roots = {os.getcwd(), str(PROJECT_ROOT), str(USER_DIR), tempfile.gettempdir(),
             str(Path.home())}
    return [os.path.realpath(r) for r in roots]


def safe_path(path: str | os.PathLike) -> Path:
    """Yolu çözer; izin verilen bir kökün içindeyse döndürür, değilse hata verir."""
    real = os.path.realpath(os.fspath(path))
    for root in allowed_roots():
        if real == root or real.startswith(root.rstrip(os.sep) + os.sep):
            return Path(real)
    raise UnsafePathError(f"İzin verilmeyen konum: {real}")
