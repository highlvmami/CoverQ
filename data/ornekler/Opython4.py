"""Banka hesabı sınıfı (kusursuz, sınıf içeren örnek)."""


class Hesap:
    """Bakiye, yatırma, çekme ve faiz işlemleri."""

    def __init__(self, sahip: str, bakiye: float = 0.0):
        if bakiye < 0:
            raise ValueError("Başlangıç bakiyesi negatif olamaz")
        self.sahip = sahip
        self.bakiye = bakiye
        self.islemler = []

    def yatir(self, miktar: float) -> float:
        if miktar <= 0:
            raise ValueError("Yatırılan miktar pozitif olmalı")
        self.bakiye += miktar
        self.islemler.append(("yatir", miktar))
        return self.bakiye

    def cek(self, miktar: float) -> float:
        if miktar <= 0:
            raise ValueError("Çekilen miktar pozitif olmalı")
        if miktar > self.bakiye:
            raise ValueError("Yetersiz bakiye")
        self.bakiye -= miktar
        self.islemler.append(("cek", miktar))
        return self.bakiye

    def durum(self) -> str:
        if self.bakiye == 0:
            return "boş"
        if self.bakiye < 1000:
            return "normal"
        return "yüksek"

    def islem_sayisi(self) -> int:
        return len(self.islemler)

    @staticmethod
    def faiz(anapara: float, oran: float, yil: int) -> float:
        if anapara < 0 or oran < 0 or yil < 0:
            raise ValueError("Değerler negatif olamaz")
        return round(anapara * (1 + oran) ** yil, 2)
