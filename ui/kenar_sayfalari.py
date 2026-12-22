"""Kenar cubugu sayfa kayitlari (P10 eklenti noktasi).

ui/main_window.py kenar cubugunu bu kayittan kurar: cekirdek sayfalar (Ana Menü ... Ayarlar) ve eklenti sayfalari.
Kayit:  kenar_sayfasi_kaydet("Asistan", fabrika, sira=500, sahip="asistan")
fabrika(services, pencere) -> QWidget   (pencere: MainWindow; diger sayfalara pencere.pages ile erisilir)
Istege bagli: grup="Ders" / "Takip" / "Araçlar" (menu grup basligi; None -> ui/kenar_menu varsayilani, eklenti
sayfalari "Araçlar"), gorunen="..." (menude gorunen ad; sozluk anahtari `ad` degismez).
Sira: kucukten buyuge. Cekirdek sayfalar 10..100 ve Ayarlar 1000 kullanir; eklentiler icin varsayilan 500
(Ayarlar'dan once). Ayni ada ikinci kayit oncekinin yerine gecer. Fabrika hata verirse sayfa eklenmez, pencere acilir.
"""
from dataclasses import dataclass
from typing import Callable, Optional

ANA_SAYFA = "Ana Menü"                   # ana sayfanin kayit adi (pencere.pages anahtari)


@dataclass(frozen=True)
class KenarSayfasi:
    ad: str
    fabrika: Callable
    sira: int = 500
    sahip: Optional[str] = None          # eklenti adi (cekirdek sayfalar icin None)
    grup: Optional[str] = None           # menu grubu ("Ders"/"Takip"/"Araçlar"); None -> ui/kenar_menu varsayilani
    gorunen: Optional[str] = None        # menude gorunen ad; None -> ad


KENAR_SAYFALARI = []


def kenar_sayfasi_kaydet(ad, fabrika, sira=500, sahip=None, grup=None, gorunen=None):
    k = KenarSayfasi(str(ad), fabrika, sira, sahip, grup, gorunen)
    KENAR_SAYFALARI[:] = [s for s in KENAR_SAYFALARI if s.ad != k.ad]
    KENAR_SAYFALARI.append(k)
    return k


def kenar_sayfasi_kaldir(ad):
    KENAR_SAYFALARI[:] = [s for s in KENAR_SAYFALARI if s.ad != ad]


def kenar_sayfalari(ek=()):
    """Siraya (esitse kayit sirasina) gore. ek: bu cagriya ozel ek kayitlar (cekirdek sayfalar)."""
    adlar = {k.ad for k in ek}
    tum = list(ek) + [s for s in KENAR_SAYFALARI if s.ad not in adlar]
    return sorted(tum, key=lambda s: s.sira)
