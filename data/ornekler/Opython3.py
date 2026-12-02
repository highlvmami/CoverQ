"""Metin işlemleri.

Kasıtlı sorunlar (kod kokuları):
- kelime_say içinde kullanılmayan değişken (gecici).
- sesli_harf_say büyük harfleri saymıyor ("ELMA" -> 0).
- ters_cevir içinde gereksiz döngü; s[::-1] yeterli.
- ilk_harf boş metinde IndexError fırlatıyor.
- palindrom_mu "== None" karşılaştırması ve çıplak except kullanıyor.
"""


def kelime_say(metin: str) -> int:
    gecici = 0
    kelimeler = metin.split()
    return len(kelimeler)


def sesli_harf_say(metin: str) -> int:
    sayac = 0
    for harf in metin:
        if harf in "aeıioöuü":
            sayac += 1
    return sayac


def ters_cevir(s: str) -> str:
    sonuc = ""
    for i in range(len(s) - 1, -1, -1):
        sonuc = sonuc + s[i]
    return sonuc


def ilk_harf(metin: str) -> str:
    return metin[0].upper()


def palindrom_mu(metin: str) -> bool:
    if metin == None:
        return False
    try:
        temiz = metin.replace(" ", "").lower()
        return temiz == temiz[::-1]
    except:
        return False
