"""Kaldığı yerden devam eden alt süreç çalıştırıcısı.

Aday girdiler ve mutantlar tek bir alt süreçte sırayla çalıştırılır. Biri
takılırsa (sonsuz döngü, çok büyük sayılarla hesap vb.) yalnızca o öğe
"zaman aşımı" sayılır: süreç öldürülür ve bir sonraki öğeden yeniden başlatılır.

Alt süreç sözleşmesi: komutun son argümanı başlangıç indeksidir; süreç her
öğeyi bitirdiğinde çıktı dosyasına bir JSON satırı yazar ve hemen ``flush`` eder.
"""
from __future__ import annotations

import json
import os
import sys
import subprocess
import time
from pathlib import Path

POLL = 0.02


def _checked(cmd: list[str]) -> list[str]:
    """Alt süreç komutunu doğrular: ilk öğe izin verilen Python yorumlayıcılarından biri
    olmalı (bu uygulamanın yorumlayıcısı ya da ayarlarda seçilen), argümanlar seçenek gibi
    görünmemeli. Kabuk kullanılmaz."""
    from core.config import Config
    allowed = {os.path.realpath(sys.executable)}
    if Config().runner.python_executable:
        allowed.add(os.path.realpath(Config().runner.python_executable))
    exe = os.path.realpath(cmd[0])
    if exe not in allowed or not os.path.isfile(exe):
        raise RuntimeError(f"İzin verilmeyen yorumlayıcı: {exe}")
    args = [str(a) for a in cmd[1:]]
    if any(a.startswith("-") and not a.lstrip("-").isdigit() for a in args):
        raise RuntimeError("Beklenmeyen komut argümanı")
    return [exe, *args]


def run_resumable(cmd: list[str], cwd: Path, out_file: Path, n_items: int,
                  item_timeout: float = 3.0, total_timeout: float = 120.0,
                  timeout_record=None) -> list:
    """``n_items`` öğeyi işler; her öğe için bir sonuç döndürür.

    ``timeout_record(index)`` takılan öğe için yazılacak sonucu üretir.
    Toplam süre aşılırsa kalan öğeler de zaman aşımı sayılır.
    Alt süreç öğe dışında bir hatayla çökerse ``RuntimeError`` fırlatır.
    """
    results: list = []
    started = time.perf_counter()
    stderr_tail = ""
    while len(results) < n_items:
        start = len(results)
        if out_file.exists():
            out_file.unlink()
        proc = subprocess.Popen([*_checked(cmd), str(start)], cwd=cwd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        seen = 0
        last_progress = time.perf_counter()
        stuck = False
        while True:
            finished = proc.poll() is not None
            lines = _read_lines(out_file)
            if len(lines) > seen:
                seen = len(lines)
                last_progress = time.perf_counter()
            if finished:
                break
            now = time.perf_counter()
            if now - last_progress > item_timeout or now - started > total_timeout:
                proc.kill()
                proc.wait()
                stuck = True
                break
            time.sleep(POLL)
        lines = _read_lines(out_file)
        results.extend(lines)
        if not stuck and proc.returncode != 0:
            stderr_tail = (proc.stderr.read() or b"").decode("utf-8", errors="replace")
            proc.stderr.close()
            last = stderr_tail.strip().splitlines()
            raise RuntimeError(last[-1] if last else "Alt süreç hata ile kapandı.")
        if proc.stderr:
            proc.stderr.close()
        if len(results) >= n_items:
            break
        if not stuck and not lines:
            raise RuntimeError("Alt süreç sonuç üretmeden kapandı.")
        if stuck:
            index = len(results)
            results.append(timeout_record(index) if timeout_record else None)
            if time.perf_counter() - started > total_timeout:
                while len(results) < n_items:
                    results.append(timeout_record(len(results)) if timeout_record else None)
    return results[:n_items]


def _read_lines(path: Path) -> list:
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.endswith("\n"):
                out.append(json.loads(line))
    return out
