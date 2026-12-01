"""Kurulum sihirbazının arayüzden bağımsız kısmı."""
import json
import threading
import zipfile
from pathlib import Path

import pytest

from installer import core


def _zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


PACKAGE = {"CoverQ/CoverQ.exe": b"MZ" * 500,
           "CoverQ/_internal/python312.dll": b"d" * 3000,
           "CoverQ/_internal/ui/app.py": b"print('x')\n",
           "CoverQ/_internal/.streamlit/config.toml": b"[theme]\n",
           "CoverQ/_internal/streamlit/static/logo.png": b"p" * 100}


def test_parse_release_picks_windows_zip():
    data = {"tag_name": "v1.2.3", "published_at": "2026-12-01T10:00:00Z", "body": "n",
            "assets": [{"name": "CoverQ-Setup.exe", "browser_download_url": "u1", "size": 5},
                       {"name": "CoverQ-windows.zip", "browser_download_url": "u2",
                        "size": 120}]}
    rel = core.parse_release(data)
    assert (rel.version, rel.url, rel.size, rel.published) == ("1.2.3", "u2", 120,
                                                               "2026-12-01")
    with pytest.raises(RuntimeError):
        core.parse_release({"tag_name": "v1", "assets": []})


def test_file_kind_and_sizes():
    assert core.file_kind("CoverQ.exe") == "Uygulama"
    assert core.file_kind("_internal/x.pyd") == "Kütüphane"
    assert core.file_kind("a/b.py") == "Python modülü"
    assert core.file_kind("a/b.woff2") == "Arayüz"
    assert core.file_kind("a/LICENSE") == "Diğer"
    assert core.human_size(512) == "512 B"
    assert core.human_size(1536) == "1.5 KB"
    assert core.human_time(75) == "1 dk 15 sn"


def test_install_downloads_extracts_and_lists_every_file(tmp_path):
    archive = _zip(tmp_path / "paket.zip", PACKAGE)
    rel = core.ReleaseInfo("1.2.3", archive.as_uri(), archive.stat().st_size)
    target = tmp_path / "Programs" / "CoverQ"
    seen, progress, phases = [], [], []
    report = core.install(rel, target, tmp_path / "work",
                          on_progress=lambda d, t, s: progress.append((d, t)),
                          on_file=lambda e, i, n: seen.append((e.path, i, n)),
                          on_phase=phases.append)
    assert phases == ["download", "verify", "extract"]
    assert progress[-1] == (archive.stat().st_size, archive.stat().st_size)
    assert (target / "CoverQ.exe").read_bytes() == PACKAGE["CoverQ/CoverQ.exe"]
    assert (target / "_internal/ui/app.py").exists()
    assert [p for p, _, _ in seen] == [k[len("CoverQ/"):] for k in PACKAGE]
    assert seen[-1][1:] == (5, 5)
    assert report.total_size == sum(len(v) for v in PACKAGE.values())
    kinds = {k: c for k, c, _ in report.by_kind()}
    assert kinds == {"Uygulama": 1, "Kütüphane": 1, "Python modülü": 1, "Veri / ayar": 1,
                     "Görsel": 1}
    assert not (tmp_path / "work").exists()

    core.finalize(report, desktop=False, start_menu=False)
    manifest = json.loads((target / core.MANIFEST).read_text(encoding="utf-8"))
    assert manifest["file_count"] == 5 and len(manifest["files"]) == 5
    assert core.installed_version(target) == "1.2.3"
    assert (target / core.UNINSTALLER).exists()


def test_extract_rejects_paths_outside_target(tmp_path):
    archive = _zip(tmp_path / "kotu.zip", {"CoverQ/CoverQ.exe": b"x",
                                           "CoverQ/../../kacak.txt": b"x"})
    with pytest.raises(RuntimeError):
        core.extract(archive, tmp_path / "hedef")
    assert not (tmp_path / "kacak.txt").exists()


def test_extract_needs_exe_and_can_be_cancelled(tmp_path):
    with pytest.raises(RuntimeError):
        core.extract(_zip(tmp_path / "bos.zip", {"x.txt": b"x"}), tmp_path / "a")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(core.Cancelled):
        core.extract(_zip(tmp_path / "p.zip", PACKAGE), tmp_path / "b", cancel=cancel)


def test_uninstall_script_removes_shortcuts_registry_and_folder():
    script = core.uninstall_script(Path("C:/Users/u/AppData/Local/Programs/CoverQ"),
                                   ["C:/Users/u/Desktop/CoverQ.lnk"])
    assert 'del /q "C:/Users/u/Desktop/CoverQ.lnk"' in script
    assert "reg delete" in script and "Uninstall\\CoverQ" in script
    assert "rmdir /s /q" in script
