"""Analiz geçmişi: önceki koşuların kaydı, karşılaştırması ve skor trendi.

Her "Tüm analizleri çalıştır" ve toplu değerlendirme koşusu bir satır olarak
``~/CoverQ/history.jsonl`` dosyasına eklenir (ayar dosyasıyla aynı klasör;
``COVERQ_HISTORY`` ortam değişkeniyle başka bir dosya gösterilebilir). Dosya
satır satır JSON olduğu için bozuk bir satır yalnızca kendisini kaybettirir.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd

MAX_ENTRIES = 500

KIND_ANALYSIS = "analysis"
KIND_BATCH = "batch"
KIND_TEXT = {KIND_ANALYSIS: "Tek kod analizi", KIND_BATCH: "Toplu değerlendirme"}

# Karşılaştırmada ve grafikte gösterilen değerler: (anahtar, metin, yüksek mi iyi)
METRICS = {
    KIND_ANALYSIS: [
        ("coverq_score", "CoverQ skoru", True),
        ("cover_rate", "Cover rate %", True),
        ("branch_rate", "Dal kapsamı %", True),
        ("mutation_score", "Mutation score %", True),
        ("test_pass_rate", "Testlerin geçme oranı %", True),
        ("compilation_rate", "Compilation rate %", True),
        ("rl_tests", "RL test", False),
        ("random_tests", "Rastgele test", False),
        ("cc_avg", "Ort. CC", False),
        ("mi", "MI", True),
        ("duration", "Süre (sn)", False),
    ],
    KIND_BATCH: [
        ("cover_rate", "Cover rate %", True),
        ("branch_rate", "Dal kapsamı %", True),
        ("mutation_score", "Mutation score %", True),
        ("test_pass_rate", "Testlerin geçme oranı %", True),
        ("compilation_rate", "Compilation rate %", True),
        ("samples", "Örnek", True),
        ("ok", "Başarılı", True),
        ("rl_tests_avg", "RL test (ort.)", False),
        ("random_tests_avg", "Rastgele test (ort.)", False),
        ("duration", "Süre (sn)", False),
    ],
}


def history_path() -> Path:
    custom = os.environ.get("COVERQ_HISTORY")
    if custom:
        return Path(custom)
    from core.settings import settings_path
    return settings_path().parent / "history.jsonl"


def enabled() -> bool:
    from core import settings
    return bool(settings.load()["history"]["enabled"])


def source_hash(source: str) -> str:
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:10]


def _flat(values: dict) -> dict:
    """Yalnızca JSON'a yazılabilir düz değerler."""
    return {k: v for k, v in values.items()
            if v is None or isinstance(v, (int, float, str, bool))}


def record(kind: str, name: str, summary: dict, source: str | None = None,
           settings: dict | None = None) -> dict | None:
    """Bir koşuyu geçmişe ekler. Geçmiş kapalıysa ya da yazılamazsa None döner."""
    if not enabled():
        return None
    entry = {
        "id": uuid.uuid4().hex[:10],
        "time": datetime.now().isoformat(timespec="seconds"),
        "kind": kind,
        "name": str(name),
        "source_hash": source_hash(source) if source is not None else "",
        "values": _flat(summary),
        "settings": _flat(settings or {}),
    }
    path = history_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        entries = load()
        if len(entries) > MAX_ENTRIES:
            _write(entries[-MAX_ENTRIES:])
    except OSError:
        return None
    return entry


def load() -> list[dict]:
    """Tüm kayıtlar, eskiden yeniye."""
    path = history_path()
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and {"id", "time", "kind", "name"} <= entry.keys():
            entry.setdefault("values", {})
            out.append(entry)
    return out


def _write(entries: list[dict]) -> None:
    path = history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries),
                   encoding="utf-8")
    tmp.replace(path)


def delete(ids: set[str]) -> int:
    """Verilen kayıtları siler; silinen sayıyı döndürür."""
    entries = load()
    keep = [e for e in entries if e["id"] not in ids]
    _write(keep)
    return len(entries) - len(keep)


def clear() -> int:
    entries = load()
    path = history_path()
    if path.exists():
        path.unlink()
    return len(entries)


def to_frame(entries: list[dict]) -> pd.DataFrame:
    """Kayıtları tablo olarak verir (her değer ayrı sütun)."""
    rows = [{"id": e["id"], "time": pd.Timestamp(e["time"]), "kind": e["kind"],
             "name": e["name"], "source_hash": e.get("source_hash", ""), **e["values"]}
            for e in entries]
    return pd.DataFrame(rows)


def compare(old: dict, new: dict) -> list[dict]:
    """İki kaydın değerlerini karşılaştırır.

    Her satır: ``key, label, old, new, delta, better`` (better: değişim iyi mi;
    değişiklik yoksa None).
    """
    rows = []
    for key, label, higher in METRICS.get(new["kind"], []):
        a, b = old["values"].get(key), new["values"].get(key)
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            continue
        delta = round(b - a, 2)
        better = None if delta == 0 else (delta > 0) == higher
        rows.append({"key": key, "label": label, "old": a, "new": b, "delta": delta,
                     "better": better})
    return rows
