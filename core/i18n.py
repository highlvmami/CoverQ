"""Arayüz dili (Türkçe / İngilizce).

Metinler kodda Türkçe yazılır ve ``tr()`` ile çevrilir. İngilizce seçiliyken
``EN`` sözlüğündeki karşılık kullanılır; karşılığı olmayan metin Türkçe kalır.
Yer tutucular ``{ad}`` biçimindedir: ``tr("{n} örnek", n=5)``.
"""
from __future__ import annotations

from core.i18n_en import EN


def language() -> str:
    from core.config import Config
    return Config().language


def tr(text: str, /, **values) -> str:
    out = EN.get(text, text) if language() == "en" else text
    return out.format(**values) if values else out
