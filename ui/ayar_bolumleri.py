"""Ayarlar sayfasi bolum kayitlari (eklenti noktasi).

Paketler Ayarlar sayfasina kendi bolumlerini burada kaydeder. Bolumun hangi kategoride (Genel, Hedef, Odak korumasi...)
gorunecegi ui/ayar_kategorileri esleme tablosundadir; tanimsiz bolum "Eklentiler" kategorisine duser.

Kayit:  ayar_bolumu_kaydet("hedef", "Hedef", fabrika, sira=10)
fabrika(services) -> QWidget  (bolumun icerigi; kaydetme mantigi bolumun kendisindedir)
"""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class AyarBolumu:
    anahtar: str
    baslik: str
    fabrika: Callable
    sira: int = 100


AYAR_BOLUMLERI = []


def ayar_bolumu_kaydet(anahtar, baslik, fabrika, sira=100):
    """Ayni anahtarla ikinci kayit oncekinin yerine gecer."""
    bolum = AyarBolumu(anahtar, baslik, fabrika, sira)
    AYAR_BOLUMLERI[:] = [b for b in AYAR_BOLUMLERI if b.anahtar != anahtar]
    AYAR_BOLUMLERI.append(bolum)
    return bolum


def ayar_bolumleri():
    """Siraya (sonra kayit sirasina) gore bolumler."""
    return sorted(AYAR_BOLUMLERI, key=lambda b: b.sira)
