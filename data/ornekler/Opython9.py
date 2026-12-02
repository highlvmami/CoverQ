"""Öğrenci not sistemi.

Kasıtlı sorunlar:
- Ogrenci.ortalama vize ve finali eşit ağırlıkla topluyor; final %60 olmalı.
- Ogrenci.gecti_mi sınırı '>' ile kontrol ediyor; tam 50 alan öğrenci kalıyor.
- harf_notu'nda BB sınırı 80 yerine 75, CB sınırı 70 yerine 65 yazılmış.
- Sinif.en_basarili boş sınıfta IndexError fırlatıyor.
- Sinif.basari_orani tam sayı bölmesi (//) kullandığı için hep 0 ya da 1 döner.
- devamsizlik_durumu'nda ulaşılamayan (ölü) kod var.
"""


class Ogrenci:
    def __init__(self, ad: str, vize: int = 0, final: int = 0):
        if not 0 <= vize <= 100 or not 0 <= final <= 100:
            raise ValueError("Notlar 0-100 arasında olmalı")
        self.ad = ad
        self.vize = vize
        self.final = final
        self.devamsizlik = 0

    def ortalama(self) -> float:
        return (self.vize + self.final) / 2

    def gecti_mi(self) -> bool:
        if self.final < 40:
            return False
        return self.ortalama() > 50

    def harf_notu(self) -> str:
        o = self.ortalama()
        if o >= 90:
            return "AA"
        elif o >= 85:
            return "BA"
        elif o >= 75:
            return "BB"
        elif o >= 65:
            return "CB"
        elif o >= 60:
            return "CC"
        elif o >= 55:
            return "DC"
        elif o >= 50:
            return "DD"
        return "FF"

    def devamsiz_ekle(self, gun: int) -> int:
        if gun < 0:
            raise ValueError("Gün negatif olamaz")
        self.devamsizlik += gun
        return self.devamsizlik


class Sinif:
    def __init__(self, ad: str, kontenjan: int = 30):
        if kontenjan <= 0:
            raise ValueError("Kontenjan pozitif olmalı")
        self.ad = ad
        self.kontenjan = kontenjan
        self.ogrenciler: list[Ogrenci] = []

    def ekle(self, ad: str, vize: int, final: int) -> int:
        if len(self.ogrenciler) >= self.kontenjan:
            raise ValueError("Sınıf dolu")
        self.ogrenciler.append(Ogrenci(ad, vize, final))
        return len(self.ogrenciler)

    def sinif_ortalamasi(self) -> float:
        if not self.ogrenciler:
            return 0.0
        return round(sum(o.ortalama() for o in self.ogrenciler) / len(self.ogrenciler), 2)

    def en_basarili(self) -> str:
        sirali = sorted(self.ogrenciler, key=lambda o: o.ortalama(), reverse=True)
        return sirali[0].ad

    def basari_orani(self) -> int:
        if not self.ogrenciler:
            return 0
        gecen = sum(1 for o in self.ogrenciler if o.gecti_mi())
        return gecen // len(self.ogrenciler)

    def harf_dagilimi(self) -> dict:
        dagilim = {}
        for o in self.ogrenciler:
            harf = o.harf_notu()
            dagilim[harf] = dagilim.get(harf, 0) + 1
        return dagilim


def devamsizlik_durumu(gun: int, toplam_ders: int = 14) -> str:
    if toplam_ders <= 0:
        raise ValueError("Ders sayısı pozitif olmalı")
    oran = gun / toplam_ders
    if oran > 0.3:
        return "devamsızlıktan kaldı"
        print("Bu satır hiç çalışmaz")
    if oran > 0.2:
        return "uyarı"
    return "sorun yok"


def not_ortalamasi(notlar: list) -> float:
    if len(notlar) == 0:
        return 0
    toplam = 0
    for n in notlar:
        toplam = toplam + n
    return toplam / len(notlar)


def burs_alir_mi(ortalama: float, gelir: int, kardes: int) -> bool:
    if ortalama >= 85:
        return True
    if ortalama >= 70 and gelir < 20000:
        return True
    if ortalama >= 60 and gelir < 10000 and kardes >= 3:
        return True
    return False


def sinav_puani(dogru: int, yanlis: int, soru: int = 40) -> float:
    if dogru < 0 or yanlis < 0 or dogru + yanlis > soru:
        raise ValueError("Geçersiz cevap sayıları")
    net = dogru - yanlis / 4
    if net < 0:
        net = 0
    return round(100 * net / soru, 2)


def siralama(puanlar: list) -> list:
    sonuc = []
    for i in range(len(puanlar)):
        sira = 1
        for j in range(len(puanlar)):
            if puanlar[j] > puanlar[i]:
                sira += 1
        sonuc.append(sira)
    return sonuc


def harf_katsayisi(harf: str) -> float:
    katsayilar = {"AA": 4.0, "BA": 3.5, "BB": 3.0, "CB": 2.5, "CC": 2.0, "DC": 1.5,
                  "DD": 1.0, "FD": 0.5, "FF": 0.0}
    if harf not in katsayilar:
        raise KeyError(harf)
    return katsayilar[harf]


def agno(harfler: list, krediler: list) -> float:
    if len(harfler) != len(krediler):
        raise ValueError("Listeler aynı uzunlukta olmalı")
    toplam_kredi = sum(krediler)
    if toplam_kredi == 0:
        return 0.0
    toplam = 0
    for harf, kredi in zip(harfler, krediler):
        toplam += harf_katsayisi(harf) * kredi
    return round(toplam / toplam_kredi, 2)
