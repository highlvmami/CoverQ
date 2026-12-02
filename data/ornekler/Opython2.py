"""Basit matematik fonksiyonları.

Kasıtlı sorunlar:
- asal_mi(1) ve asal_mi(0) True döner (1 ve 0 asal değildir).
- faktoriyel negatif sayılarda sessizce 1 döner, hata vermesi gerekir.
- ortalama boş listede ZeroDivisionError fırlatır.
"""


def asal_mi(n: int) -> bool:
    for i in range(2, n):
        if n % i == 0:
            return False
    return True


def faktoriyel(n: int) -> int:
    sonuc = 1
    for i in range(1, n + 1):
        sonuc = sonuc * i
    return sonuc


def ortalama(sayilar: list) -> float:
    return sum(sayilar) / len(sayilar)


def mutlak(x: int) -> int:
    if x < 0:
        return -x
    return x
