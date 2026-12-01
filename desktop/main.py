"""CoverQ masaüstü uygulamasının giriş noktası.

Çalıştırma (kaynak koddan):  python -m desktop
Paketlenmiş hali:            CoverQ.exe

Akış: açılış ekranı -> GitHub'da yeni sürüm denetimi (varsa güncelle ve yeniden
başlat) -> Streamlit sunucusunu arka planda başlat -> arayüzü uygulama penceresinde aç.
Pencere kapanınca sunucu da kapanır.

Paketlenmiş uygulamada ``sys.executable`` CoverQ.exe'nin kendisidir. CoverQ testleri,
coverage'ı ve çalıştırma betiklerini ``sys.executable`` ile alt süreçte başlattığı için
exe, ``-m modül`` ya da ``betik.py`` argümanlarıyla çağrıldığında Python yorumlayıcısı
gibi davranır (bkz. ``python_shim``).
"""
from __future__ import annotations

import os
import runpy
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP = ROOT / "ui" / "app.py"


# ---------------------------------------------------------------------------
# Yorumlayıcı taklidi (yalnızca paketlenmiş uygulamada)
# ---------------------------------------------------------------------------
def python_shim(argv: list[str]) -> int | None:
    """``CoverQ.exe -m pytest ...`` / ``CoverQ.exe harness.py ...`` çağrılarını çalıştırır.

    Yorumlayıcı çağrısı değilse ``None`` döner.
    """
    args = list(argv[1:])
    # Python'un -I, -u, -B gibi tek harfli bayrakları yok sayılır.
    while args and args[0] in ("-I", "-u", "-B", "-E", "-s", "-S"):
        args.pop(0)
    if not args:
        return None
    if args[0] == "-m" and len(args) >= 2:
        module, rest = args[1], args[2:]
        sys.argv = [module, *rest]
        sys.path.insert(0, os.getcwd())
        return _run(lambda: runpy.run_module(module, run_name="__main__", alter_sys=True))
    if args[0] == "-c" and len(args) >= 2:
        sys.argv = ["-c", *args[2:]]
        sys.path.insert(0, os.getcwd())
        return _run(lambda: exec(compile(args[1], "<string>", "exec"), {"__name__": "__main__"}))
    if args[0].endswith(".py"):
        script = Path(args[0]).resolve()
        sys.argv = [str(script), *args[1:]]
        sys.path.insert(0, str(script.parent))
        return _run(lambda: runpy.run_path(str(script), run_name="__main__"))
    return None


def _run(func) -> int:
    try:
        func()
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        print(code, file=sys.stderr)
        return 1
    except BaseException:  # noqa: BLE001 - pencereli exe'de hata kutusu yerine çıkış kodu
        import traceback
        traceback.print_exc()
        return 1
    return 0


# ---------------------------------------------------------------------------
# Streamlit sunucusu
# ---------------------------------------------------------------------------
def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def server_command(port: int) -> list[str]:
    return [sys.executable, "-m", "streamlit", "run", str(APP),
            "--server.port", str(port), "--server.address", "127.0.0.1",
            "--server.headless", "true", "--global.developmentMode", "false",
            "--browser.gatherUsageStats", "false", "--server.fileWatcherType", "none"]


def start_server(port: int) -> subprocess.Popen:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.Popen(server_command(port), cwd=ROOT, creationflags=flags,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_healthy(port: int, proc: subprocess.Popen, timeout: float = 90.0) -> bool:
    url = f"http://127.0.0.1:{port}/_stcore/health"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1) as resp:
                if resp.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(0.3)
    return False


# ---------------------------------------------------------------------------
# Pencere
# ---------------------------------------------------------------------------
SPLASH = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
background:#F6F7FB;font-family:Inter,'Segoe UI',system-ui,sans-serif;color:#1B1F2A}
.box{display:flex;flex-direction:column;align-items:center;gap:18px}
.logo{width:64px;height:64px;border-radius:16px;background:#3B5BDB;display:flex;
align-items:center;justify-content:center}
h1{margin:0;font-size:30px;letter-spacing:-.5px}
#status{color:#5B6272;font-size:15px;min-height:20px}
.bar{width:260px;height:6px;border-radius:99px;background:#E3E6EE;overflow:hidden}
.bar span{display:block;height:100%;width:40%;background:#3B5BDB;border-radius:99px;
animation:slide 1.2s ease-in-out infinite}
@keyframes slide{0%{margin-left:-40%}100%{margin-left:100%}}
small{color:#8C93A3}
</style></head><body><div class="box">
<div class="logo"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fff"
stroke-width="2.4" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M16 16l4 4"/>
</svg></div><h1>CoverQ</h1><div id="status">Başlatılıyor...</div>
<div class="bar"><span></span></div><small>sürüm {version}</small></div></body></html>"""


def _set_status(window, text: str) -> None:
    safe = text.replace("\\", "\\\\").replace("'", "\\'")
    try:
        window.evaluate_js(f"document.getElementById('status').textContent = '{safe}'")
    except Exception:  # noqa: BLE001 - pencere henüz hazır değilse durum yazılamaz
        pass


def auto_update_enabled() -> bool:
    """Ayarlar > Güncellemeler'deki otomatik güncelleme seçeneği."""
    try:
        from core import settings
        return bool(settings.load()["updates"]["auto"])
    except Exception:  # noqa: BLE001 - ayar okunamazsa varsayılan: açık
        return True


def restart_flag() -> Path:
    """Arayüzün "yeniden başlat ve güncelle" isteğini masaüstü sürecine ileten dosya."""
    from core.settings import settings_path
    return settings_path().parent / "restart_update.flag"


def request_restart() -> None:
    """Ayarlar'daki düğme: uygulama baştan başlasın ve güncellemeyi denetleyip kursun."""
    flag = restart_flag()
    flag.parent.mkdir(parents=True, exist_ok=True)
    flag.write_text(str(time.time()), encoding="utf-8")


def _watch_restart(window, state: dict, interval: float = 0.7) -> bool:
    """Arayüz açıkken yeniden başlatma isteğini bekler; istek gelirse True döner."""
    flag = restart_flag()
    while not state.get("closed"):
        if flag.exists():
            try:
                flag.unlink()
            except OSError:
                pass
            return True
        proc = state.get("proc")
        if proc is not None and proc.poll() is not None:
            return False   # sunucu kapandı
        time.sleep(interval)
    return False


def _restart(window, state: dict) -> None:
    """Sunucuyu kapatır, açılış ekranına döner ve açılışı güncelleme denetimiyle tekrarlar."""
    from core.version import __version__
    proc = state.pop("proc", None)
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    window.load_html(SPLASH.replace("{version}", __version__))
    time.sleep(0.8)


def _boot(window, state: dict, force_update: bool = False) -> None:
    try:
        restart_flag().unlink()   # önceki oturumdan kalan istek yok sayılır
    except OSError:
        pass
    while True:
        _start(window, state, force_update)
        if not _watch_restart(window, state):
            return
        _restart(window, state)
        force_update = True


def _start(window, state: dict, force_update: bool = False) -> None:
    from desktop import updater

    status = lambda text: _set_status(window, text)  # noqa: E731
    if FROZEN and updater.finish_update():
        status(f"v{updater.__version__} sürümüne güncellendi.")
        time.sleep(1.0)
    release = None
    if force_update or auto_update_enabled():
        status("Güncellemeler denetleniyor...")
        release = updater.check()
        if release is None and force_update:
            status("CoverQ güncel ya da GitHub'a ulaşılamadı; uygulama yeniden başlatılıyor...")
            time.sleep(1.2)
    if release is not None:
        status(f"Yeni sürüm bulundu: v{release.version}")
        try:
            if FROZEN and not updater.should_install(release.version):
                status(f"v{release.version} daha önce kurulamadı; mevcut sürümle devam ediliyor.")
                time.sleep(1.5)
            elif FROZEN:
                new_dir = updater.prepare_frozen_update(release, status)
                status("Güncelleme kuruluyor, uygulama birkaç saniye içinde yeniden açılacak...")
                updater.launch_apply(release, new_dir)
                time.sleep(0.5)
                window.destroy()
                os._exit(0)
            elif updater.update_source(status):
                status(f"v{release.version} sürümüne güncellendi.")
        except Exception as exc:  # noqa: BLE001 - güncelleme başarısızsa eski sürümle devam
            status(f"Güncelleme yapılamadı ({exc}); mevcut sürümle devam ediliyor.")
            time.sleep(1.5)

    status("Analiz motoru başlatılıyor...")
    port = free_port()
    proc = start_server(port)
    state["proc"] = proc
    if not wait_healthy(port, proc):
        status("Arayüz başlatılamadı. Uygulamayı yeniden açmayı deneyin.")
        return
    window.load_url(f"http://127.0.0.1:{port}")


def run_window() -> int:
    import webview

    from core.version import __version__

    # pywebview varsayılan olarak indirmeleri engeller; rapor, test ve CSV indirme
    # düğmeleri "Farklı kaydet" penceresi açabilsin diye açılır.
    webview.settings["ALLOW_DOWNLOADS"] = True
    state: dict = {}
    window = webview.create_window(f"CoverQ {__version__}",
                                   html=SPLASH.replace("{version}", __version__),
                                   width=1440, height=920, min_size=(1000, 680))

    def on_closed() -> None:
        state["closed"] = True
        proc = state.get("proc")
        if proc and proc.poll() is None:
            proc.terminate()

    window.events.closed += on_closed
    webview.start(_boot, (window, state))
    on_closed()
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if len(argv) >= 5 and argv[1] == "--apply-update":
        # Yeni sürümün exe'si: eski uygulama kapanınca dosyaları kurup yeniden başlatır.
        from desktop import updater
        return updater.apply_update(Path(argv[2]), Path(argv[3]), int(argv[4]),
                                    restart="--no-restart" not in argv)
    if FROZEN:
        import multiprocessing
        multiprocessing.freeze_support()  # toplu değerlendirmenin alt süreçleri için
        code = python_shim(argv)
        if code is not None:
            return code
    if "--no-window" in argv:
        # Pencere olmadan: sunucuyu başlat ve tarayıcıda aç (pywebview kurulamayan sistemler).
        import webbrowser
        port = free_port()
        proc = start_server(port)
        if wait_healthy(port, proc):
            webbrowser.open(f"http://127.0.0.1:{port}")
        return proc.wait()
    return run_window()


if __name__ == "__main__":
    raise SystemExit(main())
