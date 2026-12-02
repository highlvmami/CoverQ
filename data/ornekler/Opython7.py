"""Stok yönetimi.

Kasıtlı sorunlar (bakımı zor kod):
- urun_durumu derin iç içe if'lerle yazılmış, cyclomatic complexity yüksek.
- kargo_ucreti ile kargo_ucreti_ekspres neredeyse aynı (tekrarlanan kod).
- indirimli_fiyat'ta %50'den büyük indirim kontrolü '>=' yerine '>' ile yapılmış,
  tam %50 indirim de reddedilmeli.
- Sihirli sayılar (10, 50, 100, 500) sabit olarak tanımlanmamış.
"""


class Stok:
    def __init__(self, kapasite: int = 100):
        if kapasite <= 0:
            raise ValueError("Kapasite pozitif olmalı")
        self.kapasite = kapasite
        self.urunler = {}

    def ekle(self, ad: str, adet: int) -> int:
        if adet <= 0:
            raise ValueError("Adet pozitif olmalı")
        if self.toplam() + adet > self.kapasite:
            raise ValueError("Depo kapasitesi aşıldı")
        self.urunler[ad] = self.urunler.get(ad, 0) + adet
        return self.urunler[ad]

    def cikar(self, ad: str, adet: int) -> int:
        if ad not in self.urunler:
            raise KeyError(ad)
        if adet > self.urunler[ad]:
            raise ValueError("Stokta yeterli ürün yok")
        self.urunler[ad] -= adet
        if self.urunler[ad] == 0:
            del self.urunler[ad]
            return 0
        return self.urunler[ad]

    def toplam(self) -> int:
        return sum(self.urunler.values())

    def doluluk(self) -> float:
        return round(100 * self.toplam() / self.kapasite, 1)


def urun_durumu(adet: int, satis: int, iade: int) -> str:
    if adet > 0:
        if satis > 0:
            if adet > satis * 10:
                return "fazla stok"
            else:
                if iade > satis:
                    return "sorunlu ürün"
                else:
                    if adet < satis:
                        return "kritik"
                    else:
                        return "normal"
        else:
            if iade > 0:
                return "satılmıyor, iade var"
            else:
                return "satılmıyor"
    else:
        if satis > 0:
            return "tükendi"
        else:
            return "yok"


def kargo_ucreti(agirlik: float, mesafe: int) -> float:
    if agirlik <= 0 or mesafe <= 0:
        raise ValueError("Ağırlık ve mesafe pozitif olmalı")
    ucret = 10
    if agirlik > 5:
        ucret += (agirlik - 5) * 2
    if mesafe > 100:
        ucret += 15
    if mesafe > 500:
        ucret += 25
    return round(ucret, 2)


def kargo_ucreti_ekspres(agirlik: float, mesafe: int) -> float:
    if agirlik <= 0 or mesafe <= 0:
        raise ValueError("Ağırlık ve mesafe pozitif olmalı")
    ucret = 10
    if agirlik > 5:
        ucret += (agirlik - 5) * 2
    if mesafe > 100:
        ucret += 15
    if mesafe > 500:
        ucret += 25
    return round(ucret * 1.5, 2)


def indirimli_fiyat(fiyat: float, indirim: int) -> float:
    if indirim < 0 or indirim > 50:
        raise ValueError("İndirim 0-49 arasında olmalı")
    return round(fiyat * (100 - indirim) / 100, 2)
