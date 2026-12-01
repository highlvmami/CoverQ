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


def test_apply_update_waits_copies_and_restarts(tmp_path, monkeypatch):
    import subprocess
    new = tmp_path / "yeni sürüm (ğüşiöç)"
    app = tmp_path / "Kullanıcılar" / "Oruçoğlu" / "CoverQ"
    (new / "_internal").mkdir(parents=True)
    (new / "CoverQ.exe").write_bytes(b"yeni")
    (new / "_internal" / "core.txt").write_text("1.2.0", encoding="utf-8")
    app.mkdir(parents=True)
    (app / "CoverQ.exe").write_bytes(b"eski")
    (app / "ayar.json").write_text("{}", encoding="utf-8")
    started = []
    monkeypatch.setattr(updater, "_spawn_detached", lambda cmd, cwd: started.append(cmd))
    import threading
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"])
    threading.Thread(target=old.wait, daemon=True).start()   # süreç kapanınca toplansın
    log = tmp_path / "update.log"
    assert updater.apply_update(new, app, old.pid, log_file=log) == 0
    old.wait()
    assert (app / "CoverQ.exe").read_bytes() == b"yeni"
    assert (app / "_internal" / "core.txt").read_text(encoding="utf-8") == "1.2.0"
    assert (app / "ayar.json").exists()                 # eski kullanıcı dosyası silinmez
    assert started == [[str(app / "CoverQ.exe")]]
    assert "Tüm dosyalar kopyalandı" in log.read_text(encoding="utf-8")


def test_copy_tree_retries_locked_file(tmp_path, monkeypatch):
    src, dst = tmp_path / "a", tmp_path / "b"
    src.mkdir()
    (src / "x.dll").write_text("x", encoding="utf-8")
    calls = {"n": 0}
    real = updater.shutil.copy2

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("kilitli")
        return real(a, b)
    monkeypatch.setattr(updater.shutil, "copy2", flaky)
    assert updater.copy_tree(src, dst, delay=0) == []
    assert (dst / "x.dll").exists() and calls["n"] == 3


def test_update_loop_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "STATE_FILE", tmp_path / "update_state.json")
    monkeypatch.setattr(updater, "UPDATE_LOG", tmp_path / "update.log")
    assert updater.should_install("9.0.0")
    updater.record_attempt("9.0.0")
    assert updater.should_install("9.0.0")            # ikinci deneme serbest
    updater.record_attempt("9.0.0")
    assert not updater.should_install("9.0.0")        # iki kez kurulamadı: bekle
    assert updater.should_install("9.0.1")            # daha yeni sürüm denenir
    assert updater.finish_update() is None            # hâlâ eski sürümdeyiz
    updater.record_attempt(updater.__version__)
    assert updater.finish_update() == updater.__version__
    assert not (tmp_path / "update_state.json").exists()


def test_apply_update_flag_is_handled_before_window(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(updater, "apply_update",
                        lambda new, app, pid, restart=True: seen.update(
                            new=new, app=app, pid=pid, restart=restart) or 0)
    assert desktop_main.main(["CoverQ.exe", "--apply-update", str(tmp_path / "y"),
                              str(tmp_path / "e"), "123", "--no-restart"]) == 0
    assert seen == {"new": tmp_path / "y", "app": tmp_path / "e", "pid": 123, "restart": False}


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


def test_window_allows_downloads(monkeypatch):
    # İndirme düğmeleri (rapor, test, CSV) pencerede çalışsın diye indirmeye izin verilir.
    import sys
    import types

    class Events:
        def __init__(self):
            self.closed = self

        def __iadd__(self, other):
            return self

    fake = types.SimpleNamespace(settings={"ALLOW_DOWNLOADS": False},
                                 create_window=lambda *a, **k: types.SimpleNamespace(
                                     events=Events()),
                                 start=lambda *a, **k: None)
    monkeypatch.setitem(sys.modules, "webview", fake)
    assert desktop_main.run_window() == 0
    assert fake.settings["ALLOW_DOWNLOADS"] is True


def test_restart_button_reruns_boot_with_forced_update(monkeypatch):
    # Ayarlar'daki "Yeniden başlat ve güncelle": açılış baştan, güncelleme denetimiyle tekrarlanır.
    calls = []

    class Proc:
        def poll(self):
            return None

        def terminate(self):
            calls.append("terminate")

        def wait(self, timeout=None):
            return 0

    def fake_start(window, state, force_update=False):
        calls.append(("start", force_update))
        state["proc"] = Proc()
        if len([c for c in calls if isinstance(c, tuple)]) == 1:
            desktop_main.request_restart()      # kullanıcı düğmeye bastı
        else:
            state["closed"] = True              # ikinci açılıştan sonra pencere kapandı

    window = type("W", (), {"load_html": lambda self, html: calls.append("splash")})()
    monkeypatch.setattr(desktop_main, "_start", fake_start)
    monkeypatch.setattr(desktop_main.time, "sleep", lambda s: None)
    desktop_main._boot(window, {})
    assert calls == [("start", False), "terminate", "splash", ("start", True)]
    assert not desktop_main.restart_flag().exists()
