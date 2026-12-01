"""Log sayfası için log dosyalarını okuma ve satırları sınıflandırma.

Her kayıt ``zaman | SEVİYE | kaynak | mesaj`` biçimindedir; bu biçime uymayan
satırlar (ör. hata izleri) bir önceki kaydın devamı sayılır. Kayıtlar dört türe
ayrılır: hata (kırmızı), uyarı (turuncu), başarılı (yeşil) ve bilgi (gri).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ERROR, WARNING, SUCCESS, INFO = "error", "warning", "success", "info"
KIND_TEXT = {ERROR: "Hata", WARNING: "Uyarı", SUCCESS: "Başarılı", INFO: "Bilgi"}
KIND_COLOR = {ERROR: "#C92A2A", WARNING: "#E8590C", SUCCESS: "#2B8A3E", INFO: "#5B6272"}

_LINE = re.compile(r"^(\d{4}-\d\d-\d\d[ T][\d:,.]+)\s*\|\s*(\w+)\s*\|\s*([^|]+?)\s*\|\s?(.*)$")
_FAIL = re.compile(r"Çalıştırma: (?!ok\b)|başarısız|hata|failed|error|exception|traceback|"
                   r"zaman aşımı:|derlenemedi", re.I)
_OK = re.compile(r"Çalıştırma: ok\b|\btamam\b|başarı|geçti|yayınlandı|kuruldu|"
                 r"0 hayatta|kapsam %100|cover rate %100|değerlendirildi|test seçildi", re.I)


@dataclass
class LogEntry:
    time: str
    level: str
    source: str
    message: str
    kind: str


def classify(level: str, message: str) -> str:
    level = level.upper()
    if level in ("ERROR", "CRITICAL", "FATAL"):
        return ERROR
    if level == "WARNING":
        return WARNING
    first = message.splitlines()[0] if message else ""
    if _FAIL.search(first) and not _OK.search(first):
        return ERROR
    if _OK.search(first):
        return SUCCESS
    return INFO


def parse(text: str) -> list[LogEntry]:
    entries: list[LogEntry] = []
    for line in text.splitlines():
        m = _LINE.match(line)
        if m:
            time, level, source, message = m.groups()
            entries.append(LogEntry(time.split(",")[0], level.upper(), source.strip(), message,
                                    INFO))
        elif entries and line.strip():
            entries[-1].message += "\n" + line
        elif line.strip():
            entries.append(LogEntry("", "INFO", "", line, INFO))
    for e in entries:
        e.kind = classify(e.level, e.message)
        if e.kind == INFO and "\nTraceback" in e.message:
            e.kind = ERROR
    return entries


def read(path: Path, max_bytes: int = 2_000_000) -> list[LogEntry]:
    """Dosyanın son ``max_bytes`` baytını okur (büyük loglar yavaşlatmasın)."""
    try:
        with Path(path).open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    if size > max_bytes:
        data = data.split("\n", 1)[-1]   # yarım kalan ilk satırı at
    return parse(data)


def counts(entries: list[LogEntry]) -> dict[str, int]:
    out = {k: 0 for k in KIND_TEXT}
    for e in entries:
        out[e.kind] += 1
    return out
