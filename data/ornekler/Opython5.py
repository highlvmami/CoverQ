"""Liste işlemleri.

Kasıtlı sorunlar:
- ekle fonksiyonunda değiştirilebilir varsayılan argüman (liste=[]):
  çağrılar arasında aynı liste paylaşılır.
- en_buyuk boş listede None yerine 0 döner (negatif listelerde de yanlış: [-3, -1] -> 0).
- ikinci_en_buyuk tekrar eden elemanları ayıklamıyor ([5, 5, 3] -> 5).
- medyan çift uzunlukta ortadaki iki sayının ortalamasını almıyor.
- tekrarlari_sil elemanların ilk görülme sırasını korumuyor (set ile sıralıyor: [3, 1, 3] -> [1, 3]).
"""


def ekle(eleman, liste=[]):
    liste.append(eleman)
    return liste


def en_buyuk(sayilar: list) -> int:
    enb = 0
    for s in sayilar:
        if s > enb:
            enb = s
    return enb


def ikinci_en_buyuk(sayilar: list) -> int:
    if len(sayilar) < 2:
        raise ValueError("En az iki eleman gerekli")
    sirali = sorted(sayilar, reverse=True)
    return sirali[1]


def medyan(sayilar: list) -> float:
    if not sayilar:
        raise ValueError("Boş liste")
    sirali = sorted(sayilar)
    return sirali[len(sirali) // 2]


def tekrarlari_sil(sayilar: list) -> list:
    return sorted(set(sayilar))


def cift_olanlar(sayilar: list) -> list:
    return [s for s in sayilar if s % 2 == 0]


def toplam_kare(sayilar: list) -> int:
    toplam = 0
    for s in sayilar:
        toplam += s * s
    return toplam


def parcala(sayilar: list, boyut: int) -> list:
    if boyut <= 0:
        raise ValueError("Boyut pozitif olmalı")
    return [sayilar[i:i + boyut] for i in range(0, len(sayilar), boyut)]
