"""Matris ve sayı dizisi yardımcıları (kusursuz, orta uzunlukta örnek)."""
from __future__ import annotations


def matris_boyutu(m: list[list[int]]) -> tuple[int, int]:
    """Satır ve sütun sayısı. Satırlar eşit uzunlukta olmalı."""
    if not m:
        return (0, 0)
    sutun = len(m[0])
    for satir in m:
        if len(satir) != sutun:
            raise ValueError("Satırlar eşit uzunlukta değil")
    return (len(m), sutun)


def transpoz(m: list[list[int]]) -> list[list[int]]:
    satir, sutun = matris_boyutu(m)
    return [[m[i][j] for i in range(satir)] for j in range(sutun)]


def matris_topla(a: list[list[int]], b: list[list[int]]) -> list[list[int]]:
    if matris_boyutu(a) != matris_boyutu(b):
        raise ValueError("Boyutlar uyuşmuyor")
    return [[x + y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def matris_carp(a: list[list[int]], b: list[list[int]]) -> list[list[int]]:
    ar, ac = matris_boyutu(a)
    br, bc = matris_boyutu(b)
    if ac != br:
        raise ValueError("Çarpım için sütun sayısı satır sayısına eşit olmalı")
    sonuc = [[0] * bc for _ in range(ar)]
    for i in range(ar):
        for j in range(bc):
            for k in range(ac):
                sonuc[i][j] += a[i][k] * b[k][j]
    return sonuc


def kosegen_toplami(m: list[list[int]]) -> int:
    satir, sutun = matris_boyutu(m)
    if satir != sutun:
        raise ValueError("Kare matris gerekli")
    return sum(m[i][i] for i in range(satir))


def birim_matris(n: int) -> list[list[int]]:
    if n < 0:
        raise ValueError("Boyut negatif olamaz")
    return [[1 if i == j else 0 for j in range(n)] for i in range(n)]


def fibonacci(n: int) -> list[int]:
    """İlk n Fibonacci sayısı."""
    if n < 0:
        raise ValueError("n negatif olamaz")
    dizi: list[int] = []
    a, b = 0, 1
    for _ in range(n):
        dizi.append(a)
        a, b = b, a + b
    return dizi


def ebob(a: int, b: int) -> int:
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def ekok(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return abs(a * b) // ebob(a, b)


def basamak_toplami(n: int) -> int:
    n = abs(n)
    toplam = 0
    while n > 0:
        toplam += n % 10
        n //= 10
    return toplam


def ikili_ara(sirali: list[int], hedef: int) -> int:
    """Hedefin indeksi, yoksa -1."""
    sol, sag = 0, len(sirali) - 1
    while sol <= sag:
        orta = (sol + sag) // 2
        if sirali[orta] == hedef:
            return orta
        if sirali[orta] < hedef:
            sol = orta + 1
        else:
            sag = orta - 1
    return -1


def kabarcik_sirala(sayilar: list[int]) -> list[int]:
    dizi = list(sayilar)
    n = len(dizi)
    for i in range(n):
        degisti = False
        for j in range(n - i - 1):
            if dizi[j] > dizi[j + 1]:
                dizi[j], dizi[j + 1] = dizi[j + 1], dizi[j]
                degisti = True
        if not degisti:
            break
    return dizi


def roma_rakami(n: int) -> str:
    if n <= 0 or n >= 4000:
        raise ValueError("1-3999 arası bir sayı gerekli")
    degerler = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    sonuc = ""
    for deger, simge in degerler:
        while n >= deger:
            sonuc += simge
            n -= deger
    return sonuc
