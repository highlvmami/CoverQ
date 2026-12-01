"""Kullanıcı ayarları: Ayarlar panelinde değiştirilen değerler.

Ayarlar kullanıcının klasöründe ``~/CoverQ/settings.json`` dosyasında saklanır
(``COVERQ_SETTINGS`` ortam değişkeniyle başka bir dosya gösterilebilir). Dosyada
olmayan ya da geçersiz değerler için varsayılanlar kullanılır; böylece eski bir
ayar dosyası yeni sürümde de sorunsuz okunur.

``Config()`` kurulurken bu dosyayı okur. Toplu değerlendirmenin ayrı süreçleri de
``Config()`` kurduğu için kaydedilen ayarlar her süreçte geçerlidir.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

SCORE_KEYS = ("cover", "branch", "mutation", "pass")
FONT_SIZES = {"small": 14, "normal": 16, "large": 18}
LANGUAGES = ("tr", "en")

DEFAULTS: dict[str, Any] = {
    "analysis": {
        "episodes": 100,          # RL episode sayısı
        "mutation": True,         # mutation testi açık mı
        "timeout": 30,            # test çalıştırma zaman aşımı (sn)
        "workers": 4,             # toplu değerlendirmede paralel iş
        "seed": 42,               # rastgelelik tohumu
    },
    # CoverQ skoru ağırlıkları (yüzde, toplam 100)
    "weights": {"cover": 40, "branch": 20, "mutation": 30, "pass": 10},
    "updates": {"auto": True},
    "history": {"enabled": True},  # analiz geçmişi kaydedilsin mi
    # Boş değer: varsayılan klasör
    "folders": {"reports": "", "logs": "", "data": ""},
    "appearance": {"dark": False, "font_size": "normal", "language": "tr"},
}

# Sayısal ayarların izin verilen aralıkları
LIMITS = {
    ("analysis", "episodes"): (20, 500),
    ("analysis", "timeout"): (5, 600),
    ("analysis", "workers"): (1, 16),
    ("analysis", "seed"): (0, 2**31 - 1),
}


def settings_path() -> Path:
    custom = os.environ.get("COVERQ_SETTINGS")
    return Path(custom) if custom else Path.home() / "CoverQ" / "settings.json"


def _clean(data: Any) -> dict[str, Any]:
    """Bilinmeyen anahtarları atar, türü yanlış değerleri varsayılana döndürür."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return out
    for section, defaults in DEFAULTS.items():
        given = data.get(section)
        if not isinstance(given, dict):
            continue
        for key, default in defaults.items():
            if key not in given:
                continue
            value = given[key]
            if isinstance(default, bool):
                if isinstance(value, bool):
                    out[section][key] = value
            elif isinstance(default, int):
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    lo, hi = LIMITS.get((section, key), (0, 100))
                    out[section][key] = int(min(hi, max(lo, value)))
            elif isinstance(value, str):
                out[section][key] = value
    look = out["appearance"]
    if look["language"] not in LANGUAGES:
        look["language"] = DEFAULTS["appearance"]["language"]
    if look["font_size"] not in FONT_SIZES:
        look["font_size"] = DEFAULTS["appearance"]["font_size"]
    if sum(out["weights"].values()) != 100:
        out["weights"] = normalize_weights(out["weights"])
    return out


def load() -> dict[str, Any]:
    """Kayıtlı ayarlar; dosya yoksa ya da bozuksa varsayılanlar."""
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return _clean(data)


def save(data: dict[str, Any]) -> dict[str, Any]:
    """Ayarları doğrulayıp kaydeder ve çalışan süreçteki ``Config``'e uygular."""
    clean = _clean(data)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    from core.config import Config
    Config().apply_settings(clean)
    return clean


def reset() -> dict[str, Any]:
    return save(copy.deepcopy(DEFAULTS))


def export_json(data: dict[str, Any] | None = None) -> str:
    return json.dumps(_clean(data if data is not None else load()), ensure_ascii=False, indent=2)


def import_json(text: str) -> dict[str, Any]:
    """Dışa aktarılmış ayar dosyasını içe aktarır. Geçersiz JSON'da ``ValueError``."""
    data = json.loads(text)
    if not isinstance(data, dict) or not any(k in data for k in DEFAULTS):
        raise ValueError("CoverQ ayar dosyası değil.")
    return save(data)


# ---------------------------------------------------------------------------
# Skor ağırlıkları
# ---------------------------------------------------------------------------
def normalize_weights(weights: dict[str, float]) -> dict[str, int]:
    """Ağırlıkları toplamı 100 olan tam sayılara ölçekler."""
    values = {k: max(0.0, float(weights.get(k, 0) or 0)) for k in SCORE_KEYS}
    total = sum(values.values())
    if total <= 0:
        return dict(DEFAULTS["weights"])
    return _round_to_100({k: 100 * v / total for k, v in values.items()})


def rebalance(weights: dict[str, float], changed: str, value: int) -> dict[str, int]:
    """Bir ağırlık değişince diğerlerini oranlarını koruyarak ayarlar; toplam hep 100."""
    value = int(min(100, max(0, value)))
    others = [k for k in SCORE_KEYS if k != changed]
    rest = {k: max(0.0, float(weights.get(k, 0) or 0)) for k in others}
    remaining = 100 - value
    total = sum(rest.values())
    if total <= 0:
        share = {k: remaining / len(others) for k in others}
    else:
        share = {k: remaining * v / total for k, v in rest.items()}
    fixed = _round_to_100({changed: value, **share}, keep=changed)
    return {k: fixed[k] for k in SCORE_KEYS}


def _round_to_100(values: dict[str, float], keep: str | None = None) -> dict[str, int]:
    """En büyük kalan yöntemiyle yuvarlar (``keep`` anahtarı olduğu gibi kalır)."""
    out = {k: int(v) for k, v in values.items()}
    order = sorted((k for k in values if k != keep), key=lambda k: values[k] - int(values[k]),
                   reverse=True)
    i = 0
    while sum(out.values()) < 100 and order:
        out[order[i % len(order)]] += 1
        i += 1
    return out


def score_fractions(weights: dict[str, float] | None = None) -> dict[str, float]:
    """Skor hesabında kullanılan ağırlıklar (0-1, toplam 1)."""
    w = normalize_weights(weights if weights is not None else load()["weights"])
    return {k: w[k] / 100 for k in SCORE_KEYS}
