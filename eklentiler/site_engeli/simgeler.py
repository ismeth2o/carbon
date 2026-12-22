"""Site engeli simgeleri (SVG dize sabitleri, QSvgRenderer ile cizilir). Kaynak: tasarim spec-I.md §0.3.

Kullanim: simge("kalkan", 12, C["text_secondary"]) -> QIcon ; pixmap("telefon", 32, C["text_muted"], kesikli=True).
ad: "kalkan" | "telefon" | "bilgisayar" | "saat" (+ "kure", "cop"). Telefon/bilgisayar boyut >= 24 ise buyuk silueti
(32'lik viewBox) kullanir. kesikli=True: "hazir degil" hali (kok svg'ye stroke-dasharray="3 2.5").
Qt'de currentColor yok: cizmeden once dizedeki currentColor verilen renkle degistirilir (renk QColor ile dogrulanir).
"""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ui.tokens import COLORS

_CIZGI = ('fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"')
_NS = 'xmlns="http://www.w3.org/2000/svg"'

SVG = {
    "kalkan": (f'<svg viewBox="0 0 16 16" {_NS}><path d="M8 1.8 13 3.6v4c0 3.1-2.1 5.5-5 6.6-2.9-1.1-5-3.5-5-6.6v-4z" '
               'fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>'),
    "telefon": (f'<svg viewBox="0 0 16 16" {_NS} {_CIZGI}><rect x="4.5" y="1.5" width="7" height="13" rx="2"/>'
                '<path d="M7 3.6h2"/></svg>'),
    "bilgisayar": (f'<svg viewBox="0 0 16 16" {_NS} {_CIZGI}><path d="M3 10.5V4.2A1.2 1.2 0 0 1 4.2 3h7.6A1.2 1.2 0 '
                   '0 1 13 4.2v6.3"/><path d="M1.5 10.5h13v.6a1.4 1.4 0 0 1-1.4 1.4H2.9a1.4 1.4 0 0 1-1.4-1.4z"/></svg>'),
    "saat": (f'<svg viewBox="0 0 16 16" {_NS} {_CIZGI}><circle cx="8" cy="8" r="6"/><path d="M8 4.8V8l2 1.5"/></svg>'),
    "kure": (f'<svg viewBox="0 0 16 16" {_NS} {_CIZGI}><circle cx="8" cy="8" r="6"/><path d="M2 8h12M8 2c1.8 1.7 2.6 '
             '3.7 2.6 6S9.8 12.3 8 14C6.2 12.3 5.4 10.3 5.4 8S6.2 3.7 8 2z"/></svg>'),
    "cop": (f'<svg viewBox="0 0 16 16" {_NS} {_CIZGI}><path d="M2.5 4h11M6 4V2.5h4V4M4 4l.7 9.5h6.6L12 4"/></svg>'),
}
BUYUK_SVG = {          # cihaz karti siluetleri (32)
    "telefon": (f'<svg viewBox="0 0 32 32" {_NS} {_CIZGI}><rect x="9.5" y="2.5" width="13" height="27" rx="3.5"/>'
                '<path d="M14 6h4"/></svg>'),
    "bilgisayar": (f'<svg viewBox="0 0 32 32" {_NS} {_CIZGI}><path d="M6 21.5V8a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v13.5"/>'
                   '<path d="M3 21.5h26v1a2.5 2.5 0 0 1-2.5 2.5h-21A2.5 2.5 0 0 1 3 22.5z"/></svg>'),
}
ADLAR = tuple(SVG)
BUYUK_ESIK = 24
_YEDEK_RENK = COLORS["text_secondary"]   # gecersiz renkte yedek: etkin temanin ikincil metin tonu


def svg_metni(ad, boyut, renk, kesikli=False):
    """Renklendirilmis SVG dizesi (test/inceleme icin). Bilinmeyen ad -> ValueError."""
    if ad not in SVG:
        raise ValueError(f"bilinmeyen simge: {ad}")
    kaynak = BUYUK_SVG[ad] if boyut >= BUYUK_ESIK and ad in BUYUK_SVG else SVG[ad]
    c = QColor(str(renk))
    metin = kaynak.replace("currentColor", c.name() if c.isValid() else _YEDEK_RENK)
    if kesikli:
        metin = metin.replace("<svg ", '<svg stroke-dasharray="3 2.5" ', 1)
    return metin


def _oran():
    app = QGuiApplication.instance()
    try:
        return max(1.0, float(app.devicePixelRatio())) if app is not None else 1.0
    except Exception:                                # noqa: BLE001
        return 1.0


@lru_cache(maxsize=256)
def _ciz(ad, boyut, renk, kesikli, oran):
    px = max(1, int(round(boyut * oran)))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    r = QSvgRenderer(QByteArray(svg_metni(ad, boyut, renk, kesikli).encode("utf-8")))
    p = QPainter(pm)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        r.render(p, QRectF(0, 0, px, px))
    finally:
        p.end()
    pm.setDevicePixelRatio(oran)
    return pm


def pixmap(ad, boyut, renk, kesikli=False):
    """boyut x boyut (mantiksal piksel) QPixmap; ekran oranina gore keskin cizilir."""
    return QPixmap(_ciz(ad, int(boyut), str(renk), bool(kesikli), _oran()))


def simge(ad, boyut, renk, kesikli=False):
    """QIcon: 1x ve 2x pixmap icerir (yuksek DPI'da bulaniklik olmasin)."""
    ikon = QIcon()
    for oran in sorted({1.0, 2.0, _oran()}):
        ikon.addPixmap(QPixmap(_ciz(ad, int(boyut), str(renk), bool(kesikli), oran)))
    return ikon
