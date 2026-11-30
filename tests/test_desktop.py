"""Masaüstü uygulaması: güncelleme denetimi ve yorumlayıcı taklidi."""
import io
import json
import sys
from pathlib import Path

from desktop import main as desktop_main
from desktop import updater


def test_version_compare():
    assert updater.parse_version("v1.2.10") == (1, 2, 10)
    assert updater.is_newer("v1.0.1", "1.0.0")
    assert updater.is_newer("2.0", "1.9.9")
    assert not updater.is_newer("v1.0.0", "1.0.0")
    assert not updater.is_newer("0.9.9", "1.0.0")


def test_latest_release_parses_github_response(monkeypatch):
    body = {"tag_name": "v9.9.9", "body": "notlar", "assets": [
        {"name": "kaynak.tar.gz", "browser_download_url": "https://x/kaynak.tar.gz"},
        {"name": "CoverQ-windows.zip", "browser_download_url": "https://x/CoverQ-windows.zip"}]}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda *a, **k: Resp(json.dumps(body).encode()))
    release = updater.check()
    assert release.version == "9.9.9"
    assert release.asset_url.endswith("CoverQ-windows.zip")


def test_offline_means_no_update(monkeypatch):
    def fail(*a, **k):
        raise OSError("ağ yok")
    monkeypatch.setattr(updater.urllib.request, "urlopen", fail)
    assert updater.check() is None


def test_swap_script_waits_copies_and_restarts():
    script = updater.swap_script(Path("C:/tmp/new"), Path("C:/Apps/CoverQ"), 4242)
    assert 'PID eq 4242' in script
    assert "robocopy" in script and "/E" in script
    assert "CoverQ.exe" in script


def test_python_shim_runs_module_and_script(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.setattr(sys, "path", list(sys.path))
    script = tmp_path / "betik.py"
    script.write_text("import sys\nprint('arg', sys.argv[1])\nraise SystemExit(3)\n")
    assert desktop_main.python_shim(["CoverQ.exe", str(script), "x"]) == 3
    assert "arg x" in capsys.readouterr().out
    assert desktop_main.python_shim(["CoverQ.exe", "-c", "print('merhaba')"]) == 0
    assert "merhaba" in capsys.readouterr().out
    assert desktop_main.python_shim(["CoverQ.exe"]) is None
    assert desktop_main.python_shim(["CoverQ.exe", "--no-window"]) is None


def test_server_command_points_to_app():
    cmd = desktop_main.server_command(8765)
    assert cmd[1:4] == ["-m", "streamlit", "run"]
    assert cmd[4].endswith(str(Path("ui") / "app.py"))
    assert "8765" in cmd


def test_window_runs_on_main_thread(monkeypatch):
    # pywebview yalnızca adı "MainThread" olan iş parçacığında çalışır.
    import threading
    seen = {}
    monkeypatch.setattr(desktop_main, "FROZEN", False)
    monkeypatch.setattr(desktop_main, "run_window",
                        lambda: seen.setdefault("name", threading.current_thread().name) and 0)
    desktop_main.main(["CoverQ.exe"])
    assert seen["name"] == "MainThread"
