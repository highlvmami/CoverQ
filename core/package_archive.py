"""Windows paketinin (CoverQ-windows.tar.xz / .zip) seçilmesi, doğrulanması ve açılması.

Kurulum sihirbazı ve otomatik güncelleyici aynı kodu kullanır.

* Sürümde ``CoverQ-windows.tar.xz`` varsa o seçilir (tek parça LZMA sıkıştırma, zip'e
  göre yaklaşık %25 daha küçük). Yoksa ``CoverQ-windows.zip`` kullanılır. Zip, eski
  sürümlerin güncelleyicisi ve elle kurulum için yayında kalır.
* GitHub her dosya için SHA-256 özeti (``digest``) yayınlar; indirilen dosya bununla
  karşılaştırılır.
* .tar.xz paketinin ilk üyesi ``PAKET_BILGI`` dosyasıdır (dosya sayısı ve toplam boyut);
  böylece açma sırasında ilerleme yüzdesi gösterilebilir.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import IO, Callable, Iterator

from core.safe_path import safe_path

EXE_NAME = "CoverQ.exe"
PREFERRED_SUFFIXES = ("windows.tar.xz", "windows.zip")
PAKET_BILGI = ".coverq-paket.json"


class Cancelled(Exception):
    """Kullanıcı işlemi iptal etti."""


class VerifyError(RuntimeError):
    """İndirilen paket yayınlanan SHA-256 özetiyle uyuşmuyor."""


@dataclass
class Asset:
    name: str
    url: str
    size: int = 0
    sha256: str = ""


def pick_asset(assets: list[dict]) -> Asset | None:
    """Sürüm dosyaları arasından tercih sırasına göre Windows paketini seçer."""
    for suffix in PREFERRED_SUFFIXES:
        for a in assets:
            name = str(a.get("name", ""))
            if name.endswith(suffix):
                digest = str(a.get("digest") or "")
                sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
                return Asset(name, a.get("browser_download_url", ""),
                             int(a.get("size") or 0), sha.lower())
    return None


def archive_name(url: str) -> str:
    """İndirilen dosyanın yerel adı (uzantı, açma yöntemini belirler)."""
    return "CoverQ-windows.tar.xz" if url.lower().endswith(".tar.xz") else "CoverQ-windows.zip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(safe_path(path), "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path, expected_sha256: str) -> None:
    """Özet biliniyorsa dosyayı doğrular; uyuşmazsa ``VerifyError``."""
    if not expected_sha256:
        return
    actual = sha256_file(path)
    if actual != expected_sha256.lower():
        raise VerifyError("İndirilen paket bozuk ya da eksik (SHA-256 uyuşmuyor). "
                          "Lütfen tekrar deneyin.")


# ---------------------------------------------------------------------------
# Açma
# ---------------------------------------------------------------------------
@dataclass
class Member:
    path: str           # paket köküne göre (CoverQ/ öneki atılmış)
    size: int
    compressed: int     # zip'te dosyanın sıkıştırılmış boyutu, tar.xz'de 0


def _safe_dest(root: Path, rel: str) -> Path:
    dest = (root / rel).resolve()
    if root not in dest.parents:
        raise RuntimeError(f"Geçersiz dosya yolu: {rel}")
    return dest


def _zip_members(zf: zipfile.ZipFile) -> tuple[list[zipfile.ZipInfo], str]:
    files = [m for m in zf.infolist() if not m.is_dir()]
    exe = next((m.filename for m in files if PurePosixPath(m.filename).name == EXE_NAME), None)
    if exe is None:
        raise RuntimeError(f"Pakette {EXE_NAME} bulunamadı.")
    parent = str(PurePosixPath(exe).parent)
    prefix = "" if parent == "." else parent + "/"
    return [m for m in files if m.filename.startswith(prefix)], prefix


def _iter_zip(archive: Path) -> Iterator[tuple[Member, int, IO[bytes]]]:
    with zipfile.ZipFile(archive) as zf:
        members, prefix = _zip_members(zf)
        total = len(members)
        for m in members:
            with zf.open(m) as src:
                yield Member(m.filename[len(prefix):], m.file_size, m.compress_size), total, src


def _iter_tar(archive: Path) -> Iterator[tuple[Member, int, IO[bytes]]]:
    total = 0
    prefix: str | None = None
    seen_exe = False
    with tarfile.open(archive, mode="r|xz") as tf:   # akış: paket tek geçişte açılır
        for info in tf:
            name = info.name[2:] if info.name.startswith("./") else info.name
            if name == PAKET_BILGI:
                fh = tf.extractfile(info)
                try:
                    total = int(json.loads(fh.read().decode("utf-8")).get("files", 0))
                except (ValueError, AttributeError):
                    total = 0
                continue
            if not info.isfile():
                continue
            if prefix is None:
                first = name.split("/", 1)[0]
                prefix = first + "/" if "/" in name else ""
            if not name.startswith(prefix):
                continue
            rel = name[len(prefix):]
            seen_exe = seen_exe or rel == EXE_NAME
            src = tf.extractfile(info)
            if src is None:
                continue
            yield Member(rel, info.size, 0), total, src
    if not seen_exe:
        raise RuntimeError(f"Pakette {EXE_NAME} bulunamadı.")


def iter_members(archive: Path) -> Iterator[tuple[Member, int, IO[bytes]]]:
    """(üye, toplam dosya sayısı (bilinmiyorsa 0), içerik akışı) üçlülerini verir."""
    if archive.name.lower().endswith(".tar.xz"):
        return _iter_tar(archive)
    return _iter_zip(archive)


def extract(archive: Path, target: Path,
            on_file: Callable[[Member, int, int], None] | None = None,
            cancel: threading.Event | None = None) -> list[Member]:
    """Paketi dosya dosya ``target`` klasörüne açar; her dosyada ``on_file(üye, i, n)``."""
    root = target.resolve()
    root.mkdir(parents=True, exist_ok=True)
    done: list[Member] = []
    for i, (member, total, src) in enumerate(iter_members(archive), 1):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        dest = _safe_dest(root, member.path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
        done.append(member)
        if on_file:
            on_file(member, i, max(total, i))
    if not done:
        raise RuntimeError(f"Pakette {EXE_NAME} bulunamadı.")
    return done


# ---------------------------------------------------------------------------
# Paketleme (yayın iş akışı: python -m core.package_archive dist/CoverQ CoverQ-windows.tar.xz)
# ---------------------------------------------------------------------------
def pack(app_dir: Path, out: Path, preset: int = 9 | 0x80000000) -> dict:
    """``app_dir`` klasörünü ``CoverQ/`` önekiyle .tar.xz paketine yazar."""
    import io
    import lzma

    files = sorted(p for p in app_dir.rglob("*") if p.is_file())
    info = {"files": len(files), "size": sum(p.stat().st_size for p in files)}
    filters = [{"id": lzma.FILTER_X86}, {"id": lzma.FILTER_LZMA2, "preset": preset,
                                         "dict_size": 64 << 20}]
    with lzma.open(out, "wb", format=lzma.FORMAT_XZ, filters=filters) as xz, \
            tarfile.open(fileobj=xz, mode="w|", format=tarfile.PAX_FORMAT) as tf:
        data = json.dumps(info).encode("utf-8")
        meta = tarfile.TarInfo(PAKET_BILGI)
        meta.size = len(data)
        tf.addfile(meta, io.BytesIO(data))
        for p in files:
            tf.add(p, arcname=f"CoverQ/{p.relative_to(app_dir).as_posix()}", recursive=False)
    return info


if __name__ == "__main__":
    import sys

    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    result = pack(src, dst)
    print(f"{dst}: {result['files']} dosya, {result['size'] / 1e6:.1f} MB -> "
          f"{dst.stat().st_size / 1e6:.1f} MB")
