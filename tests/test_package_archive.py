"""Windows paketi: seçim, SHA-256 doğrulama, .tar.xz paketleme ve açma."""
import hashlib
import json
import threading
import zipfile
from pathlib import Path

import pytest

from core import package_archive as pkg
from desktop import updater
from installer import core

FILES = {"CoverQ.exe": b"MZ" * 500,
         "_internal/python312.dll": b"d" * 3000,
         "_internal/ui/app.py": b"print('x')\n",
         "_internal/streamlit/static/logo.png": b"p" * 100}


def _app(root: Path) -> Path:
    for rel, data in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    return root


def test_pick_asset_prefers_tar_xz_and_reads_digest():
    assets = [{"name": "CoverQ-Setup.exe", "browser_download_url": "s"},
              {"name": "CoverQ-windows.zip", "browser_download_url": "z", "size": 9},
              {"name": "CoverQ-windows.tar.xz", "browser_download_url": "t", "size": 5,
               "digest": "sha256:ABC"}]
    asset = pkg.pick_asset(assets)
    assert (asset.url, asset.size, asset.sha256) == ("t", 5, "abc")
    assert pkg.pick_asset(assets[:2]).url == "z"
    assert pkg.pick_asset(assets[:1]) is None
    assert pkg.archive_name("https://x/CoverQ-windows.tar.xz").endswith(".tar.xz")
    assert pkg.archive_name("https://x/CoverQ-windows.zip").endswith(".zip")


def test_pack_and_extract_tar_xz_reports_progress(tmp_path):
    archive = tmp_path / "CoverQ-windows.tar.xz"
    info = pkg.pack(_app(tmp_path / "dist" / "CoverQ"), archive, preset=1)
    assert info["files"] == len(FILES)
    seen = []
    members = pkg.extract(archive, tmp_path / "hedef ğüş",
                          on_file=lambda m, i, n: seen.append((m.path, i, n)))
    assert sorted(m.path for m in members) == sorted(FILES)
    assert all(n == len(FILES) for _, _, n in seen)
    for rel, data in FILES.items():
        assert (tmp_path / "hedef ğüş" / rel).read_bytes() == data
    assert not (tmp_path / "hedef ğüş" / pkg.PAKET_BILGI).exists()


def test_tar_without_exe_or_cancelled(tmp_path):
    empty = tmp_path / "bos"
    (empty / "a").mkdir(parents=True)
    (empty / "a" / "x.txt").write_text("x", encoding="utf-8")
    pkg.pack(empty, tmp_path / "bos.tar.xz", preset=1)
    with pytest.raises(RuntimeError, match="CoverQ.exe"):
        pkg.extract(tmp_path / "bos.tar.xz", tmp_path / "h1")
    pkg.pack(_app(tmp_path / "app"), tmp_path / "p.tar.xz", preset=1)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(pkg.Cancelled):
        pkg.extract(tmp_path / "p.tar.xz", tmp_path / "h2", cancel=cancel)


def test_verify_detects_corrupt_download(tmp_path):
    f = tmp_path / "p.bin"
    f.write_bytes(b"paket")
    pkg.verify(f, hashlib.sha256(b"paket").hexdigest())
    pkg.verify(f, "")   # özet yoksa denetlenmez
    with pytest.raises(pkg.VerifyError):
        pkg.verify(f, hashlib.sha256(b"baska").hexdigest())


def test_installer_installs_tar_xz_with_checksum(tmp_path):
    archive = tmp_path / "CoverQ-windows.tar.xz"
    pkg.pack(_app(tmp_path / "app"), archive, preset=1)
    rel = core.ReleaseInfo("2.0.0", archive.as_uri(), archive.stat().st_size,
                           sha256=pkg.sha256_file(archive))
    phases = []
    report = core.install(rel, tmp_path / "CoverQ", tmp_path / "work", on_phase=phases.append)
    assert phases == ["download", "verify", "extract"]
    assert {f.path for f in report.files} == set(FILES)
    assert all(f.compressed == 0 for f in report.files)
    core.finalize(report, desktop=False, start_menu=False)
    assert json.loads((tmp_path / "CoverQ" / core.MANIFEST).read_text(encoding="utf-8")
                      )["file_count"] == len(FILES)

    bad = core.ReleaseInfo("2.0.0", archive.as_uri(), 0, sha256="0" * 64)
    with pytest.raises(pkg.VerifyError):
        core.install(bad, tmp_path / "CoverQ2", tmp_path / "work2")


def test_updater_prepares_tar_xz_and_old_zip(tmp_path):
    archive = tmp_path / "CoverQ-windows.tar.xz"
    pkg.pack(_app(tmp_path / "app"), archive, preset=1)
    new_dir = updater.prepare_frozen_update(
        updater.Release("9.0.0", archive.as_uri(), "", pkg.sha256_file(archive)))
    assert (new_dir / "CoverQ.exe").read_bytes() == FILES["CoverQ.exe"]

    old = tmp_path / "CoverQ-windows.zip"
    with zipfile.ZipFile(old, "w") as zf:
        for rel, data in FILES.items():
            zf.writestr(f"CoverQ/{rel}", data)
    new_dir = updater.prepare_frozen_update(updater.Release("9.0.0", old.as_uri()))
    assert (new_dir / "_internal" / "ui" / "app.py").exists()
