"""Derlenmiş kurulum sihirbazının yayın öncesi denemesi (pencere açmadan).

``CoverQ-Setup.exe --self-test <paket> <hedef> <sonuç.txt>``: arayüzü kurar ve kapatır,
verilen paketi (dosya yolu) kurulum akışıyla doğrulayıp açar, sonucu dosyaya yazar.
Exe'den çıkarılan bir modül eksikse burada ortaya çıkar.
"""
from __future__ import annotations

import tempfile
import traceback
from pathlib import Path


def run(args: list[str]) -> int:
    archive, target, out = Path(args[0]), Path(args[1]), Path(args[2])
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
        assert (target / core.EXE_NAME).exists(), "CoverQ.exe kurulmadı"
        lines.append(f"kurulum: {len(report.files)} dosya, {core.human_size(report.total_size)}")
        code = 0
    except BaseException:  # noqa: BLE001 - her hatayı rapora yaz
        lines.append(traceback.format_exc())
        code = 1
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return code
