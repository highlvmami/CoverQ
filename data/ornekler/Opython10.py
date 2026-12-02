"""Kütüphane yönetim sistemi (uzun, karışık örnek).

Kasıtlı sorunlar:
- Kitap.__init__ ISBN uzunluğunu kontrol etmiyor (10 ya da 13 hane olmalı).
- Kutuphane.odunc_ver aynı üyeye aynı kitabı iki kez verebiliyor.
- Kutuphane.gecikme_cezasi ilk gün için ceza kesmiyor ('>' yerine '>=' olmalı),
  ayrıca üst sınır (100 TL) uygulanmıyor.
- Kutuphane.ara büyük/küçük harf duyarlı ("python" ile "Python" bulunmuyor).
- uye_seviyesi derin iç içe koşullarla yazılmış, karmaşıklığı yüksek.
- isbn_dogrula ile isbn13_dogrula tekrar eden kod içeriyor.
- rapor_olustur'da kullanılmayan değişken ve sihirli sayılar var.
- Kitapların geri verilmesinde iade tarihi doğrulanmıyor (negatif gün kabul ediliyor).
"""


class Kitap:
    def __init__(self, baslik: str, yazar: str = "Bilinmiyor", isbn: str = "0000000000",
                 adet: int = 1):
        if not baslik:
            raise ValueError("Başlık boş olamaz")
        if adet < 0:
            raise ValueError("Adet negatif olamaz")
        self.baslik = baslik
        self.yazar = yazar
        self.isbn = isbn
        self.adet = adet
        self.oduncte = 0

    def mevcut(self) -> int:
        return self.adet - self.oduncte

    def musait_mi(self) -> bool:
        return self.mevcut() > 0

    def etiket(self) -> str:
        durum = "rafta" if self.musait_mi() else "ödünçte"
        return f"{self.baslik} - {self.yazar} ({durum})"


class Uye:
    def __init__(self, ad: str, uye_no: int = 1, yas: int = 18):
        if uye_no <= 0:
            raise ValueError("Üye numarası pozitif olmalı")
        if yas < 0:
            raise ValueError("Yaş negatif olamaz")
        self.ad = ad
        self.uye_no = uye_no
        self.yas = yas
        self.kitaplar = []
        self.ceza = 0.0

    def limit(self) -> int:
        if self.yas < 12:
            return 2
        if self.yas < 18:
            return 3
        if self.yas >= 65:
            return 4
        return 5

    def alabilir_mi(self) -> bool:
        return len(self.kitaplar) < self.limit() and self.ceza < 50

    def ceza_ode(self, miktar: float) -> float:
        if miktar <= 0:
            raise ValueError("Miktar pozitif olmalı")
        self.ceza = max(0.0, self.ceza - miktar)
        return self.ceza


class Kutuphane:
    GUNLUK_CEZA = 2.5

    def __init__(self, ad: str = "Merkez"):
        self.ad = ad
        self.kitaplar = {}
        self.uyeler = {}

    def kitap_ekle(self, baslik: str, yazar: str = "Bilinmiyor", adet: int = 1) -> int:
        if baslik in self.kitaplar:
            self.kitaplar[baslik].adet += adet
        else:
            self.kitaplar[baslik] = Kitap(baslik, yazar, adet=adet)
        return self.kitaplar[baslik].adet

    def uye_ekle(self, ad: str, yas: int = 18) -> int:
        uye_no = len(self.uyeler) + 1
        self.uyeler[uye_no] = Uye(ad, uye_no, yas)
        return uye_no

    def odunc_ver(self, uye_no: int, baslik: str) -> bool:
        if uye_no not in self.uyeler:
            raise KeyError(uye_no)
        if baslik not in self.kitaplar:
            raise KeyError(baslik)
        uye = self.uyeler[uye_no]
        kitap = self.kitaplar[baslik]
        if not uye.alabilir_mi() or not kitap.musait_mi():
            return False
        kitap.oduncte += 1
        uye.kitaplar.append(baslik)
        return True

    def iade_al(self, uye_no: int, baslik: str, gecikme_gun: int = 0) -> float:
        uye = self.uyeler[uye_no]
        if baslik not in uye.kitaplar:
            raise ValueError("Bu kitap üyede değil")
        uye.kitaplar.remove(baslik)
        self.kitaplar[baslik].oduncte -= 1
        ceza = self.gecikme_cezasi(gecikme_gun)
        uye.ceza += ceza
        return ceza

    def gecikme_cezasi(self, gun: int) -> float:
        if gun > 1:
            return gun * self.GUNLUK_CEZA
        return 0.0

    def ara(self, kelime: str) -> list:
        sonuc = []
        for baslik, kitap in self.kitaplar.items():
            if kelime in baslik or kelime in kitap.yazar:
                sonuc.append(baslik)
        return sorted(sonuc)

    def musait_kitaplar(self) -> list:
        return sorted(b for b, k in self.kitaplar.items() if k.musait_mi())

    def doluluk(self) -> float:
        toplam = sum(k.adet for k in self.kitaplar.values())
        if toplam == 0:
            return 0.0
        oduncte = sum(k.oduncte for k in self.kitaplar.values())
        return round(100 * oduncte / toplam, 1)


def uye_seviyesi(okunan: int, yil: int, ceza: float) -> str:
    if okunan > 50:
        if yil > 5:
            if ceza == 0:
                return "altın"
            else:
                if ceza < 20:
                    return "gümüş"
                else:
                    return "bronz"
        else:
            if ceza == 0:
                return "gümüş"
            else:
                return "bronz"
    else:
        if okunan > 10:
            if ceza < 50:
                return "bronz"
            else:
                return "standart"
        else:
            return "standart"


def isbn_dogrula(isbn: str) -> bool:
    """ISBN-10 kontrol hanesi doğrulaması."""
    temiz = isbn.replace("-", "")
    if len(temiz) != 10:
        return False
    toplam = 0
    for i, ch in enumerate(temiz):
        if ch == "X" and i == 9:
            deger = 10
        elif ch.isdigit():
            deger = int(ch)
        else:
            return False
        toplam += (10 - i) * deger
    return toplam % 11 == 0


def isbn13_dogrula(isbn: str) -> bool:
    """ISBN-13 kontrol hanesi doğrulaması."""
    temiz = isbn.replace("-", "")
    if len(temiz) != 13:
        return False
    toplam = 0
    for i, ch in enumerate(temiz):
        if ch.isdigit():
            deger = int(ch)
        else:
            return False
        toplam += deger * (1 if i % 2 == 0 else 3)
    return toplam % 10 == 0


def rapor_olustur(kitap_sayisi: int, uye_sayisi: int, oduncte: int) -> str:
    tarih = "2026-12-02"
    if kitap_sayisi <= 0:
        return "Kütüphanede kitap yok"
    oran = 100 * oduncte / kitap_sayisi
    if oran > 75:
        durum = "yoğun"
    elif oran > 25:
        durum = "normal"
    else:
        durum = "sakin"
    kisi_basi = round(kitap_sayisi / uye_sayisi, 1) if uye_sayisi else 0
    return f"{kitap_sayisi} kitap, {uye_sayisi} üye, %{oran:.0f} ödünçte ({durum}), " \
           f"üye başına {kisi_basi} kitap"


def okuma_hedefi(okunan: int, hedef: int = 12) -> str:
    if hedef <= 0:
        raise ValueError("Hedef pozitif olmalı")
    yuzde = 100 * okunan / hedef
    if yuzde >= 100:
        return "hedef tamamlandı"
    if yuzde >= 50:
        return "yolda"
    return "geride"


def sayfa_suresi(sayfa: int, dakika_basi: float = 1.5) -> str:
    if sayfa < 0 or dakika_basi <= 0:
        raise ValueError("Geçersiz değer")
    dakika = int(sayfa * dakika_basi)
    saat, dk = divmod(dakika, 60)
    if saat == 0:
        return f"{dk} dk"
    return f"{saat} sa {dk} dk"
