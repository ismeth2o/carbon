"""Istatistik sayfasinin sabitleri ve kucuk yardimcilari (stats_page'den ayrildi): ay/gun adlari, donem adlari,
tarih metinleri, kart/etiket yardimcilari, tablo satiri."""
from datetime import date, timedelta
 
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QFrame
 
from ui.pages.stats_tokenlar import OLCU
from core.sure_bicimi import sure_sn

AY_KISA = ["Oca", "\u015eub", "Mar", "Nis", "May", "Haz", "Tem", "A\u011fu", "Eyl", "Eki", "Kas", "Ara"]
AY_UZUN = ["Ocak", "\u015eubat", "Mart", "Nisan", "May\u0131s", "Haziran", "Temmuz", "A\u011fustos", "Eyl\u00fcl", "Ekim", "Kas\u0131m", "Aral\u0131k"]
GUN_KISA = ["Pzt", "Sal", "\u00c7ar", "Per", "Cum", "Cmt", "Paz"]
GUN_UZUN = ["Pazartesi", "Sal\u0131", "\u00c7ar\u015famba", "Per\u015fembe", "Cuma", "Cumartesi", "Pazar"]
DONEM_ADLARI = {"today": "Bug\u00fcn", "7d": "Son 7 G\u00fcn", "30d": "Son 30 G\u00fcn", "month": "Bu Ay", "all": "T\u00fcm Zamanlar"}
GRAFIK_TURLERI = [("dalga", "Dalga"), ("sutun", "S\u00fctun"), ("alan", "Alan")]
TABLO_AGIRLIKLARI = [20, 10, 10, 6, 16]       # Ders 2fr \u00b7 Toplam \u00b7 Ortalama \u00b7 G\u00fcn .6fr \u00b7 Hedef 1.6fr
TABLO_MIN_GENISLIK = 520
GORUNUMLER = [("maket", "Maket"), ("2d", "2D")]   # prototip PC1: varsayilan Maket; 2D = onceki grafik aynen
SAG_SUTUN = 340                                # prototip .pc-grid sag sutunu
TEK_SUTUN_ESIGI = 1000                         # sayfa bundan darsa sag sutun alta iner
 
 
_fmt_duration = sure_sn           # core/sure_bicimi (tek kaynak)
 
 
def _tarih_yaz(iso, yil=True):
    d = date.fromisoformat(iso)
    return f"{d.day} {AY_KISA[d.month - 1]}" + (f" {d.year}" if yil else "")
 
 
def gun_etiketi(gun, bugun):
    """Gun gezgini etiketi: "Bug\u00fcn", "D\u00fcn", son bir haftada gunun adi, daha eskide kisa tarih."""
    if gun == bugun:
        return "Bug\u00fcn"
    if gun == bugun - timedelta(days=1):
        return "D\u00fcn"
    if gun > bugun - timedelta(days=7):
        return GUN_UZUN[gun.weekday()]
    return _tarih_yaz(gun.isoformat())


def gun_gezgini_basligi(gun, bugun):
    """"16 Aral\u0131k 2026 \u00b7 D\u00fcn" (telefondaki gun gezgini ile ayni bicim)."""
    tarih = f"{gun.day} {AY_UZUN[gun.month - 1]} {gun.year}"
    if gun > bugun - timedelta(days=7):
        return f"{tarih} \u00b7 {gun_etiketi(gun, bugun)}"
    return tarih                                       # bir haftadan eski: tarih yeterli


def _kart(ic_bosluk=None):
    k = QFrame()
    k.setObjectName("stKart")
    lay = QVBoxLayout(k)
    ib = OLCU["kart_ic_bosluk"] if ic_bosluk is None else ic_bosluk
    lay.setContentsMargins(ib, ib, ib, ib)
    lay.setSpacing(12)
    return k, lay
 
 
def _etiket(metin, ad, wrap=False):
    l = QLabel(metin)
    l.setTextFormat(Qt.PlainText)        # ders adlari HTML olarak yorumlanmaz
    l.setObjectName(ad)
    l.setWordWrap(wrap)
    return l
 
 
def _seffaf(w):
    w.setObjectName("tp")
    return w
 
 
class _TabloSatiri(QWidget):
    def __init__(self, ad="stSatir"):
        super().__init__()
        self.setObjectName(ad)
        self.setAttribute(Qt.WA_StyledBackground, True)
 
