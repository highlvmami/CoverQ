"""Derlenmiş kurulum sihirbazının yayın öncesi denemesi (pencere açmadan).

``CoverQ-Setup.exe --self-test <paket> <hedef> <sonuç.txt>``: arayüzü kurar ve kapatır,
verilen paketi (dosya yolu) kurulum akışıyla doğrulayıp açar, sonucu dosyaya yazar.
Exe'den çıkarılan bir modül eksikse burada ortaya çıkar.
"""
from __future__ import annotations

import os
import tempfile
import traceback
from pathlib import Path


def run(args: list[str]) -> int:
    archive, target = (Path(os.path.realpath(a)) for a in args[:2])
    out_real = os.path.realpath(args[2])
    roots = [os.path.realpath(r) for r in (tempfile.gettempdir(), os.getcwd(), Path.home(),
                                           os.environ.get("RUNNER_TEMP") or os.getcwd())]
    if not any(out_real.startswith(r + os.sep) for r in roots):
        raise SystemExit(f"Sonuç dosyası izin verilmeyen konumda: {out_real}")
    out = Path(out_real)
    if not archive.is_file() or out.is_dir():
        raise SystemExit("Kullanım: --self-test <paket dosyası> <hedef klasör> <sonuç.txt>")
    lines = []
    try:
        import tkinter as tk

        from core import package_archive as pkg
        from installer import core, wizard

        root = tk.Tk()
        root.withdraw()
        wizard.Wizard(root)
        root.update()
        root.destroy()
        lines.append("arayüz: tamam")

        release = core.ReleaseInfo("0", archive.resolve().as_uri(), archive.stat().st_size,
                                   sha256=pkg.sha256_file(archive))
        work = Path(tempfile.mkdtemp(prefix="coverq_selftest_"))
        report = core.install(release, target, work)
        core.finalize(report, desktop=False, start_menu=False)
        if not (target / core.EXE_NAME).exists():
            raise RuntimeError("CoverQ.exe kurulmadı")
        lines.append(f"kurulum: {len(report.files)} dosya, {core.human_size(report.total_size)}")
        code = 0
    except BaseException:  # noqa: BLE001 - her hatayı rapora yaz
        lines.append(traceback.format_exc())
        code = 1
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return code
