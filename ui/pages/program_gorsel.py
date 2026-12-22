"""Program sayfasi ve pencereleri icin kucuk gorsel parcalar: ikonlar, halka, cubuklar, segmentli secici, ortak QSS.

Renk/olcu kaynagi ui/tokens.py (yeni renk tokeni yok). Mantik yok; yalniz cizim ve gorunum.
"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from ui.tokens import BUGUN_ZEMIN as _BUGUN_ZEMIN, COLORS as C, DURUM_ASIM_YAZI, DURUM_CALISMA, RADIUS, TYPO

AILE = TYPO["family"]
BUGUN_ZEMIN = _BUGUN_ZEMIN                      # bugun sutunu zemini: kâğıt uzerinde hafif murekkep tonu (temaya gore)


# ----------------------------------------------------------------------------- ikonlar
def ikon(tur, renk, boyut=16, kalinlik=1.5):
    """Tek ailede (cizgi) ikonlar: left | right | lock | unlock | repeat | pencil | drop | book | info | tick."""
    olcek = 2
    pm = QPixmap(boyut * olcek, boyut * olcek)
    pm.setDevicePixelRatio(olcek)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    k = boyut / 18.0
    n = lambda x, y: QPointF(x * k, y * k)
    if tur == "tick":                       # dolu yesil daire + murekkep tik (gun tamamlandi)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(DURUM_CALISMA))
        p.drawEllipse(QRectF(0, 0, boyut, boyut))
        kalem = QPen(QColor(C["dolgu_yazi"]), 1.6 * boyut / 14.0)
        kalem.setCapStyle(Qt.RoundCap)
        kalem.setJoinStyle(Qt.RoundJoin)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        m = boyut / 14.0
        yol = QPainterPath()
        yol.moveTo(QPointF(4 * m, 7.2 * m)); yol.lineTo(QPointF(6.1 * m, 9.2 * m)); yol.lineTo(QPointF(10 * m, 5 * m))
        p.drawPath(yol)
        p.end()
        return QIcon(pm)
    kalem = QPen(QColor(renk), kalinlik)
    kalem.setCapStyle(Qt.RoundCap)
    kalem.setJoinStyle(Qt.RoundJoin)
    p.setPen(kalem)
    p.setBrush(Qt.NoBrush)
    yol = QPainterPath()
    if tur == "left":
        yol.moveTo(n(11, 4)); yol.lineTo(n(6, 9)); yol.lineTo(n(11, 14))
    elif tur == "right":
        yol.moveTo(n(7, 4)); yol.lineTo(n(12, 9)); yol.lineTo(n(7, 14))
    elif tur in ("lock", "unlock"):
        yol.addRoundedRect(QRectF(3.5 * k, 8 * k, 11 * k, 7.5 * k), 2 * k, 2 * k)
        yol.moveTo(n(6, 8)); yol.lineTo(n(6, 6)); yol.arcTo(QRectF(6 * k, 2.5 * k, 6 * k, 7 * k), 180, -180)
        if tur == "lock":
            yol.lineTo(n(12, 8))
    elif tur == "repeat":
        yol.moveTo(n(4, 8)); yol.lineTo(n(4, 7)); yol.quadTo(n(4, 5), n(6, 5)); yol.lineTo(n(14, 5))
        yol.moveTo(n(12, 3)); yol.lineTo(n(14, 5)); yol.lineTo(n(12, 7))
        yol.moveTo(n(14, 10)); yol.lineTo(n(14, 11)); yol.quadTo(n(14, 13), n(12, 13)); yol.lineTo(n(4, 13))
        yol.moveTo(n(6, 15)); yol.lineTo(n(4, 13)); yol.lineTo(n(6, 11))
    elif tur == "pencil":
        yol.moveTo(n(3.5, 14.5)); yol.lineTo(n(4, 11.5)); yol.lineTo(n(12, 3.5)); yol.lineTo(n(14.5, 6))
        yol.lineTo(n(6.5, 14)); yol.closeSubpath()
        yol.moveTo(n(10.5, 5)); yol.lineTo(n(13, 7.5))
    elif tur == "drop":
        yol.moveTo(n(9, 2.5))
        yol.cubicTo(n(12, 6.5), n(14, 9), n(14, 11)); yol.cubicTo(n(14, 14), n(11.8, 16), n(9, 16))
        yol.cubicTo(n(6.2, 16), n(4, 14), n(4, 11)); yol.cubicTo(n(4, 9), n(6, 6.5), n(9, 2.5))
    elif tur == "book":
        yol.moveTo(n(9, 5)); yol.cubicTo(n(7.5, 3.8), n(5, 3.5), n(2.5, 4)); yol.lineTo(n(2.5, 14.5))
        yol.cubicTo(n(5, 14), n(7.5, 14.3), n(9, 15.5)); yol.cubicTo(n(10.5, 14.3), n(13, 14), n(15.5, 14.5))
        yol.lineTo(n(15.5, 4)); yol.cubicTo(n(13, 3.5), n(10.5, 3.8), n(9, 5)); yol.lineTo(n(9, 15.5))
    elif tur == "info":
        yol.addEllipse(QRectF(2.5 * k, 2.5 * k, 13 * k, 13 * k))
        yol.moveTo(n(9, 8.5)); yol.lineTo(n(9, 12.5))
        p.drawPath(yol)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(renk))
        p.drawEllipse(n(9, 6), 0.9 * k, 0.9 * k)
        p.end()
        return QIcon(pm)
    p.drawPath(yol)
    p.end()
    return QIcon(pm)


def ikon_pixmap(tur, renk, boyut=16, kalinlik=1.5):
    return ikon(tur, renk, boyut, kalinlik).pixmap(QSize(boyut, boyut))


# ----------------------------------------------------------------------------- cizimler
class Halka(QWidget):
    """Bugun halkasi: 96 px, iz bg_selected 6 px, yay DURUM_CALISMA (yuvarlak uc). Icine etiket konabilir."""
    BOYUT, KALINLIK = 96, 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.BOYUT, self.BOYUT)
        self._y = 0
        self._dolu = True

    def yuzde_ayarla(self, y, dolu=True):
        self._y = max(0, min(100, int(y or 0)))
        self._dolu = dolu
        self.update()

    def yuzde(self):
        return self._y

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = self.KALINLIK
        kutu = QRectF(k / 2 + 1, k / 2 + 1, self.BOYUT - k - 2, self.BOYUT - k - 2)
        p.setPen(QPen(QColor(C["bg_selected"]), k))
        p.drawEllipse(kutu)
        if self._dolu and self._y > 0:
            kalem = QPen(QColor(DURUM_CALISMA), k)
            kalem.setCapStyle(Qt.RoundCap if self._y < 100 else Qt.FlatCap)
            p.setPen(kalem)
            if self._y >= 100:
                p.drawEllipse(kutu)
            else:
                p.drawArc(kutu, 90 * 16, int(-self._y / 100.0 * 360 * 16))


class Cubuk(QWidget):
    """Ince ilerleme cubugu: iz bg_selected, dolgu verilen renk (vars. DURUM_CALISMA)."""

    def __init__(self, yukseklik=6, yuzde=0, renk=DURUM_CALISMA, genislik=None):
        super().__init__()
        self._h, self._renk = yukseklik, renk
        self._y = max(0, min(100, yuzde))
        self.setFixedHeight(yukseklik)
        if genislik:
            self.setFixedWidth(genislik)
        else:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def yuzde_ayarla(self, y):
        self._y = max(0, min(100, y))
        self.update()

    def yuzde(self):
        return self._y

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self._h / 2.0
        p.setBrush(QColor(C["bg_selected"]))
        p.drawRoundedRect(QRectF(self.rect()), r, r)
        w = self.width() * self._y / 100.0
        if w > 0:
            p.setBrush(QColor(self._renk))
            p.drawRoundedRect(QRectF(0, 0, max(w, self._h), self._h), r, r)


class YiginCubuk(QWidget):
    """Yigilmis cubuk: dilimler [(renk, deger)] orantili; iz bg_selected; uclar yuvarlak."""

    def __init__(self, genislik=56, yukseklik=6, dilimler=None):
        super().__init__()
        self.setFixedSize(genislik, yukseklik)
        self._d = []
        self.veri_ayarla(dilimler or [])

    def veri_ayarla(self, dilimler):
        self._d = [(r, v) for r, v in dilimler if v and v > 0]
        self.update()

    def dilimler(self):
        return list(self._d)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.height() / 2.0
        kirp = QPainterPath()
        kirp.addRoundedRect(QRectF(self.rect()), r, r)
        p.setClipPath(kirp)
        p.fillRect(self.rect(), QColor(C["bg_selected"]))
        toplam = float(sum(v for _, v in self._d))
        x = 0.0
        for renk, v in self._d:
            w = self.width() * v / toplam
            p.fillRect(QRectF(x, 0, w, self.height()), QColor(renk))
            x += w


class Segment(QWidget):
    """Segmentli secici: kap bg_window r8 ic 2 px; oge 26 yukseklik r6 12 px; secili bg_selected."""
    secildi = Signal(str)

    def __init__(self, secenekler, secili=None, ad="Seçim"):
        super().__init__()
        self.setObjectName("pSeg")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAccessibleName(ad)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self._grup = QButtonGroup(self)
        self._grup.setExclusive(True)
        self._dugmeler = {}
        for anahtar, metin in secenekler:
            b = QPushButton(metin)
            b.setObjectName("pSegOge")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(f"{ad}: {metin}")
            self._grup.addButton(b)
            lay.addWidget(b)
            self._dugmeler[anahtar] = b
            b.clicked.connect(lambda _=False, a=anahtar: self.secildi.emit(a))
        self.sec(secili if secili in self._dugmeler else next(iter(self._dugmeler)))

    def sec(self, anahtar):
        """Sinyal yaymadan secer."""
        b = self._dugmeler.get(anahtar)
        if b is not None:
            b.setChecked(True)

    def secili(self):
        for k, b in self._dugmeler.items():
            if b.isChecked():
                return k
        return None

    def dugme(self, anahtar):
        return self._dugmeler[anahtar]


# ----------------------------------------------------------------------------- ortak QSS (sayfa 'p', pencere 'd' oneki)
def dugme_qss(o):
    """Ayarlar finaliyle ayni dugmeler: Birincil, Ikincil (dolgu), Kucuk, Metin, Ikon, Tehlike; segment."""
    return f"""
QPushButton#{o}Birincil {{
    background: {C['accent_btn']}; color: {C['accent_text']}; border: 1px solid {C['accent_btn']}; border-radius: {RADIUS['btn']}px;
    border-bottom: 2px solid {C['accent_golge']};
    padding: 0 14px; min-height: 30px; max-height: 30px; font-size: 13px; font-weight: 600; font-family: {AILE};
}}
QPushButton#{o}Birincil:hover {{ background: {C['accent_btn_hover']}; }}
QPushButton#{o}Birincil:pressed {{ background: {C['accent_btn_pressed']}; }}
QPushButton#{o}Birincil:focus {{ border: 1px solid {C['ink']}; border-bottom: 2px solid {C['ink']}; }}
QPushButton#{o}Birincil:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#{o}Ikincil {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']}; border-radius: {RADIUS['btn']}px;
    padding: 0 14px; min-height: 30px; max-height: 30px; font-size: 13px; font-weight: 600; font-family: {AILE};
}}
QPushButton#{o}Ikincil:hover {{ background: {C['fill_hover']}; }}
QPushButton#{o}Ikincil:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#{o}Ikincil:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#{o}Ikincil:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#{o}Kucuk {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']}; border-radius: {RADIUS['btn_sm']}px;
    padding: 0 10px; min-height: 26px; max-height: 26px; font-size: 12px; font-weight: 400; font-family: {AILE};
}}
QPushButton#{o}Kucuk:hover {{ background: {C['fill_hover']}; }}
QPushButton#{o}Kucuk:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#{o}Kucuk:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#{o}Kucuk:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#{o}Metin, QPushButton#{o}Tehlike {{
    background: transparent; color: {C['accent_yazi']}; border: 1px solid transparent; border-radius: {RADIUS['btn_sm']}px;
    padding: 0 6px; min-height: 26px; max-height: 26px; font-size: 12px; font-weight: 400; font-family: {AILE};
}}
QPushButton#{o}Tehlike {{ color: {C['danger']}; font-size: 13px; }}
QPushButton#{o}Metin:hover, QPushButton#{o}Tehlike:hover {{ background: {C['fill_hover']}; color: {C['text_primary']}; }}
QPushButton#{o}Tehlike:hover {{ color: {C['danger']}; }}
QPushButton#{o}Metin:pressed, QPushButton#{o}Tehlike:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#{o}Metin:focus, QPushButton#{o}Tehlike:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#{o}Metin:disabled {{ color: {C['disabled_text']}; background: transparent; }}
QPushButton#{o}Ikon {{ background: {C['fill']}; border: 1px solid {C['ink']}; border-radius: {RADIUS['btn']}px; padding: 0; }}
QPushButton#{o}Ikon:hover {{ background: {C['fill_hover']}; }}
QPushButton#{o}Ikon:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#{o}Ikon:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#{o}Ikon:disabled {{ background: {C['disabled_bg']}; border-color: {C['border_strong']}; }}
QPushButton#{o}IkonKucuk {{ background: transparent; border: 1px solid transparent; border-radius: {RADIUS['btn_sm']}px; padding: 0; }}
QPushButton#{o}IkonKucuk:hover {{ background: {C['fill_hover']}; }}
QPushButton#{o}IkonKucuk:focus {{ border: 1px solid {C['focus']}; }}
QWidget#pSeg {{ background: {C['bg_sidebar']}; border: 1px solid {C['ink']}; border-radius: 14px; }}
QPushButton#pSegOge {{
    background: transparent; color: {C['text_primary']}; border: 1px solid transparent; border-radius: 12px;
    padding: 0 10px; min-height: 24px; max-height: 24px; font-size: 12px; font-weight: 400; font-family: {AILE};
}}
QPushButton#pSegOge:hover {{ color: {C['text_primary']}; }}
QPushButton#pSegOge:checked {{ background: {C['ink']}; color: {C['ink_yazi']}; font-weight: 600; }}
QPushButton#pSegOge:focus {{ border: 1px solid {C['focus']}; }}
QToolTip {{ background: {C['ink']}; color: {C['ink_yazi']}; border: none; padding: 4px 8px; border-radius: 6px; }}
"""


UYARI = DURUM_ASIM_YAZI          # uyari YAZISI: acik zeminde okunur amber
