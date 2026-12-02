"""Sözdizimi hatası içeren örnek.

Kasıtlı sorunlar:
- 13. satırda if ifadesinin sonunda iki nokta (:) eksik.
- Program bu dosyada sözdizimi hatasını ve nasıl düzeltileceğini gösterir.
  Düzeltmek için satırın sonuna ':' ekleyin.
"""


def indirim_uygula(fiyat: float, oran: float) -> float:
    if oran < 0 or oran > 1:
        raise ValueError("Oran 0 ile 1 arasında olmalı")
    if fiyat < 0
        raise ValueError("Fiyat negatif olamaz")
    return round(fiyat * (1 - oran), 2)


def kdv_ekle(fiyat: float, kdv: float = 0.20) -> float:
    return round(fiyat * (1 + kdv), 2)


def sepet_toplami(fiyatlar: list) -> float:
    toplam = 0
    for f in fiyatlar:
        toplam += f
    return toplam
