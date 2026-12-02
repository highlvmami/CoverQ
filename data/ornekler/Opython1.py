"""Not hesaplama (kusursuz, kısa örnek)."""


def harf_notu(puan: int) -> str:
    if puan < 0 or puan > 100:
        raise ValueError("Puan 0-100 arasında olmalı")
    if puan >= 85:
        return "AA"
    if puan >= 70:
        return "BB"
    if puan >= 50:
        return "CC"
    return "FF"
