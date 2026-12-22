"""Ana pencerenin ilk ve en dar boyutu. Kucuk ekranda (or. 1366x768, %125 olcek: 1093x614 birim) pencere ekrandan
tasmaz; genis ekranda bir sey degismez."""
from PySide6.QtGui import QGuiApplication

EN_DAR_ICERIK = 1120                # Ayarlar'in en genis kategorisi yatay kaydirma istemesin
ILK_BOYUT = (1200, 760)
BASLIK_PAYI = 32                    # Windows baslik cubugu: kullanilabilir alanin icinde, pencere iceriginin disinda


def ekran_alanlari():
    """Bagli ekranlarin gorev cubugu disindaki (genislik, yukseklik) alanlari."""
    return [(e.availableGeometry().width(), e.availableGeometry().height()) for e in QGuiApplication.screens()]


def en_dar_genislik(alanlar):
    """Pencere her bagli ekrana tasinabilsin diye en dar ekran esas alinir."""
    return min([EN_DAR_ICERIK, *(g for g, _ in alanlar if g > 0)])


def ilk_boyut(alanlar):
    """alanlar[0]: birincil ekran."""
    if not alanlar or min(alanlar[0]) <= 0:
        return ILK_BOYUT
    return min(ILK_BOYUT[0], alanlar[0][0]), min(ILK_BOYUT[1], alanlar[0][1] - BASLIK_PAYI)
