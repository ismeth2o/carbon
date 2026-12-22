"""Program sayfasinin sabitleri ve kucuk yardimcilari (program_page'den ayrildi): renk adlari, sure/hafta metinleri,
kontrast ve ders rengi, etiket/nokta yardimcilari."""
import colorsys
import math
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from ui.pages.program_gorsel import ikon
from ui.tokens import COLORS as C
from services.program_servisi import hafta_gunleri
from core.sure_bicimi import sure_dk

# --- Eski adlar (pencereler ve testler okur) -> tokens.py degerleri. Sabit hex yok.
RENK = {
    "zemin": C["bg_window"], "kart": C["bg_sidebar"], "yuksek": C["fill"], "kenar": C["bg_selected"], "ince": C["border"],
    "vurgu": C["accent_btn"], "vurgu_yazi": C["accent_text"],
    "metin": C["text_primary"], "ikincil": C["text_secondary"], "soluk": C["text_muted"],
}
YEDEK_RENKLER = ["#A78BFA", "#5EEAD4", "#F9A8D4", "#FCD34D", "#86EFAC", "#FDBA74", "#D8B4FE", "#CBD5E1"]
GUN_KISA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
AY_UZUN = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
AY_KISA = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
TABLO_MIN_GENISLIK = 760
ICERIK_AZAMI = 1200
SATIR_H = 48                 # ders satiri (hap 26 px ortada)


# ----------------------------------------------------------------------------- yardimcilar
def dk_yaz(dk):
    """Dakika -> '2 sa 30 dk' / '45 dk' / '1 sa'; 0 -> '—' (core/sure_bicimi)."""
    return sure_dk(dk, bos="—")


def kalan_yaz(saniye):
    """Kalan sureyi YUKARI yuvarlanmis dakikayla yazar (kilitliyken '0 dk' gorunmesin)."""
    return dk_yaz(math.ceil(max(0, saniye) / 60.0))


def hafta_etiketi(pazartesi):
    g = hafta_gunleri(pazartesi)
    a, b = g[0], g[6]
    yil = f" {b.year}" if b.year != date.today().year else ""
    if a.month == b.month:
        return f"{a.day} – {b.day} {AY_UZUN[b.month - 1]}{yil}"
    return f"{a.day} {AY_KISA[a.month - 1]} – {b.day} {AY_KISA[b.month - 1]}{yil}"


def _rgb(h):
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lum(rgb):
    def k(c):
        c /= 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (k(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast(a, b):
    x, y = _lum(_rgb(a)), _lum(_rgb(b))
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def ders_rengi(renk, zemin=RENK["kart"], sira=0):
    """Ders rengini YALNIZCA ekranda okunur yapar (kayitli renk degismez); gecersizse yedek palet."""
    try:
        rgb = _rgb(renk)
    except (ValueError, AttributeError):
        rgb = _rgb(YEDEK_RENKLER[sira % len(YEDEK_RENKLER)])
    h, l, s = colorsys.rgb_to_hls(*(c / 255.0 for c in rgb))
    acik_zemin = _lum(_rgb(zemin)) > 0.4          # Kâğıt: acik zeminde ton koyulasir, koyu zeminde acilir
    while True:
        r, g, b = colorsys.hls_to_rgb(h, l, s)
        hexa = "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))
        if kontrast(hexa, zemin) >= 4.5 or (l <= 0.03 if acik_zemin else l >= 0.97):
            return hexa
        l = max(0.0, l - 0.02) if acik_zemin else min(1.0, l + 0.02)


def _alfa(hexa, a):
    r, g, b = _rgb(hexa)
    return f"rgba({r},{g},{b},{a})"


_ikon = ikon                 # eski ad


def _etiket(metin, ad, wrap=False):
    l = QLabel(metin)
    l.setTextFormat(Qt.PlainText)        # ders adlari HTML olarak yorumlanmaz
    l.setObjectName(ad)
    l.setWordWrap(wrap)
    return l


def _seffaf(w):
    w.setObjectName("tp")
    return w


def _temizle(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            _temizle(it.layout())


def _nokta(renk, boyut=8):
    n = QLabel()
    n.setFixedSize(boyut, boyut)
    n.setStyleSheet(f"background: {renk}; border-radius: {boyut // 2}px;")
    return n


def _seviye_kisa(metin):
    """'Orta: Program bitene...' -> 'Program bitene...' (segment zaten seviyeyi gosterir)."""
    return metin.split(": ", 1)[1] if ": " in metin[:12] else metin
