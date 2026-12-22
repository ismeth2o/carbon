"""Molalar sayfasinin kucuk bilesenleri (yalniz bu sayfa kullanir).

Renk/yazi yalniz ui.tokens'tan. Stil objectName ile breaks_page.PAGE_QSS'te verilir; burada yalniz
QPainter ile cizilen ogeler (simgeler, hak noktalari, bakiye cizgisi) renkleri dogrudan tokenlardan alir.
"""
from PySide6.QtCore import Qt, Signal, QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QFont
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame, QButtonGroup, QSizePolicy,
)

from ui.tokens import COLORS as C, TYPO, DURUM_MOLA, DURUM_MOLA_YAZI
from ui.duz_metin import duz_yap, ipucu_ayarla

CIZGI_KALINLIK = 1.4


def seffaf(widget):
    widget.setObjectName("tp")
    return widget


def etiket(metin, ad, wrap=False):
    lbl = duz_yap(QLabel(metin))
    lbl.setObjectName(ad)
    lbl.setWordWrap(wrap)
    return lbl


def ayirici():
    line = QFrame()
    line.setObjectName("mlAyirici")
    line.setFixedHeight(1)
    return line


def kart(ic=16):
    k = QFrame()
    k.setObjectName("mlKart")
    lay = QVBoxLayout(k)
    lay.setContentsMargins(ic, ic, ic, ic)
    lay.setSpacing(0)
    return k, lay


# ------------------------------------------------------------------ simgeler
class Simge(QWidget):
    """Kucuk cizgi simgesi. tur: arti | fincan | saat | geri | ucgen | bilgi."""

    def __init__(self, tur, renk=None, boyut=16, parent=None):
        super().__init__(parent)
        self.tur = tur
        self.renk = renk or C["text_secondary"]
        self.setFixedSize(boyut, boyut)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def renk_ayarla(self, renk):
        self.renk = renk
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width() / 16.0
        p.scale(s, s)
        pen = QPen(QColor(self.renk), CIZGI_KALINLIK)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        t = self.tur
        if t == "arti":
            p.drawLine(QPointF(8, 3.5), QPointF(8, 12.5))
            p.drawLine(QPointF(3.5, 8), QPointF(12.5, 8))
        elif t == "fincan":
            p.drawRoundedRect(QRectF(3, 6, 8, 6.5), 1.5, 1.5)
            p.drawArc(QRectF(9.5, 7, 4, 4), -90 * 16, 180 * 16)
            p.drawLine(QPointF(5.5, 2.5), QPointF(5.5, 4))
            p.drawLine(QPointF(8.5, 2.5), QPointF(8.5, 4))
        elif t == "saat":
            p.drawEllipse(QRectF(2.5, 2.5, 11, 11))
            p.drawLine(QPointF(8, 5), QPointF(8, 8))
            p.drawLine(QPointF(8, 8), QPointF(10.5, 9.5))
        elif t == "geri":
            yol = QPainterPath(QPointF(12.5, 11.5))
            yol.cubicTo(QPointF(12.5, 7), QPointF(10, 5.5), QPointF(4, 5.5))
            p.drawPath(yol)
            p.drawLine(QPointF(4, 5.5), QPointF(6.5, 3))
            p.drawLine(QPointF(4, 5.5), QPointF(6.5, 8))
        elif t == "ucgen":
            yol = QPainterPath(QPointF(8, 2.5))
            yol.lineTo(QPointF(14, 13))
            yol.lineTo(QPointF(2, 13))
            yol.closeSubpath()
            p.drawPath(yol)
            p.drawLine(QPointF(8, 6.5), QPointF(8, 9))
            p.drawPoint(QPointF(8, 11))
        elif t == "bilgi":
            p.drawEllipse(QRectF(2, 2, 12, 12))
            p.drawLine(QPointF(8, 7.5), QPointF(8, 11))
            p.drawPoint(QPointF(8, 5.2))
        p.end()


def bilgi_simgesi(ipucu):
    s = Simge("bilgi", C["text_secondary"], 14)
    ipucu_ayarla(s, ipucu)
    s.setCursor(Qt.WhatsThisCursor)
    return s


class SimgeKutusu(QFrame):
    """28x28 yuvarlak kare zemin + simge (hareket satiri basi)."""

    def __init__(self, tur, renk=None, boyut=28, simge=16, parent=None):
        super().__init__(parent)
        self.setObjectName("mlSimgeKutu")
        self.setFixedSize(boyut, boyut)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.simge = Simge(tur, renk, simge)
        lay.addWidget(self.simge, 0, Qt.AlignCenter)


# ------------------------------------------------------------------ secim cubugu
class Segment(QFrame):
    """Yumusak segment secici: secili oge bg_selected + 600; mavi degil."""
    secildi = Signal(str)

    def __init__(self, secenekler, parent=None):
        super().__init__(parent)
        self.setObjectName("mlSeg")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self._grup = QButtonGroup(self)
        self._grup.setExclusive(True)
        self.dugmeler = {}
        for anahtar, metin in secenekler:
            b = QPushButton(metin)
            b.setObjectName("mlSegDugme")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=anahtar: self.sec(k))
            self._grup.addButton(b)
            lay.addWidget(b)
            self.dugmeler[anahtar] = b
        self._deger = secenekler[0][0]
        self.dugmeler[self._deger].setChecked(True)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def deger(self):
        return self._deger

    def sec(self, anahtar, bildir=True):
        if anahtar not in self.dugmeler:
            return
        self._deger = anahtar
        self.dugmeler[anahtar].setChecked(True)
        if bildir:
            self.secildi.emit(anahtar)


# ------------------------------------------------------------------ metrik karti
class DegerEtiketi(QLabel):
    """Buyuk deger; istege bagli ikincil ek (' · 8 dk' 14 px). text() duz metni dondurur."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mlDeger")
        self.setTextFormat(Qt.RichText)
        self._duz = ""

    def deger_ayarla(self, ana, ek="", renk=None):
        self._duz = ana + ek
        renk = renk or C["text_primary"]
        html = f'<span style="color:{renk};">{_kacis(ana)}</span>'
        if ek:
            html += (f'<span style="font-size:14px; font-weight:400; color:{C["text_secondary"]};">'
                     f'{_kacis(ek)}</span>')
        super().setText(html)

    def text(self):  # noqa: D401 - Qt adiyla ayni; duz metin
        return self._duz


def _kacis(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class HakNoktalari(QWidget):
    """8 px noktalar: dolu (kalan hak) DURUM_MOLA, bos bg_selected."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kalan, self.kota = 0, 0
        self.setFixedHeight(10)

    def ayarla(self, kalan, kota):
        self.kalan, self.kota = int(kalan), max(0, min(int(kota), 10))
        self.setFixedWidth(max(0, self.kota * 12 - 4))
        self.setVisible(self.kota > 0)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i in range(self.kota):
            p.setBrush(QColor(DURUM_MOLA if i < self.kalan else C["bg_selected"]))
            p.drawEllipse(QRectF(i * 12, 1, 8, 8))
        p.end()


class MetrikKarti(QFrame):
    def __init__(self, baslik, alt="", ipucu=None, parent=None):
        super().__init__(parent)
        self.setObjectName("mlKart")
        self.setMinimumHeight(96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)
        ust = QHBoxLayout()
        ust.setSpacing(6)
        self.baslik_label = etiket(baslik, "mlEtiket")
        ust.addWidget(self.baslik_label)
        self.bilgi = bilgi_simgesi(ipucu) if ipucu else None
        if self.bilgi:
            ust.addWidget(self.bilgi)
        ust.addStretch()
        lay.addLayout(ust)
        self.value_label = DegerEtiketi()
        lay.addWidget(self.value_label)
        alt_satir = QHBoxLayout()
        alt_satir.setSpacing(6)
        self.hak = HakNoktalari()
        self.hak.setVisible(False)
        alt_satir.addWidget(self.hak, 0, Qt.AlignVCenter)
        self.hint_label = etiket(alt, "mlEtiket")
        alt_satir.addWidget(self.hint_label, 1)
        lay.addLayout(alt_satir)
        lay.addStretch()
        self.set_value("—", C["text_muted"])

    def set_value(self, text, color=None, ek=""):
        self.value_label.deger_ayarla(text, ek, color)

    def set_hint(self, text):
        self.hint_label.setText(text)


# ------------------------------------------------------------------ hareket satiri
TUR_SIMGE = {"kazanc": "arti", "mola": "fincan", "ihtiyac": "saat", "iade": "geri", "ceza": "ucgen"}


class HareketSatiri(QWidget):
    def __init__(self, oge, renkler, parent=None):
        super().__init__(parent)
        self.setObjectName("mlSatir")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumHeight(44)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(12)
        tur = oge.get("tur")
        simge_renk = {"kazanc": renkler["mola"], "ceza": renkler["asim"]}.get(tur, C["text_secondary"])
        h.addWidget(SimgeKutusu(TUR_SIMGE.get(tur, "fincan"), simge_renk))
        orta = QVBoxLayout()
        orta.setSpacing(0)
        self.ad = etiket(oge.get("ad", ""), "mlSatirAd")
        orta.addWidget(self.ad)
        self.alt = None
        if oge.get("alt"):
            self.alt = etiket(oge["alt"], "mlSatirAltAsim" if oge.get("alt_asim") else "mlEtiket")
            orta.addWidget(self.alt)
        h.addLayout(orta, 1)
        self.saat = etiket(oge.get("saat", ""), "mlEtiket")
        self.saat.setFixedWidth(44)
        h.addWidget(self.saat)
        self.miktar = etiket(oge.get("miktar", ""), "mlMiktar")
        self.miktar.setMinimumWidth(64)
        self.miktar.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.miktar.setStyleSheet(f"color: {renkler.get(oge.get('renk'), C['text_primary'])};")
        h.addWidget(self.miktar)


class BosBlok(QWidget):
    """Liste ortasinda simge + baslik (+ alt satir)."""

    def __init__(self, baslik, alt="", simge=True, parent=None):
        super().__init__(parent)
        seffaf(self)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        v.setSpacing(6)
        v.addStretch()
        if simge:
            v.addWidget(SimgeKutusu("fincan", C["text_secondary"], 40, 20), 0, Qt.AlignHCenter)
            v.addSpacing(4)
        self.baslik = etiket(baslik, "mlBosBaslik" if simge else "mlEtiket")
        self.baslik.setAlignment(Qt.AlignCenter)
        v.addWidget(self.baslik)
        self.alt = etiket(alt, "mlEtiket", wrap=True)
        self.alt.setAlignment(Qt.AlignCenter)
        self.alt.setVisible(bool(alt))
        v.addWidget(self.alt)
        v.addStretch()


# ------------------------------------------------------------------ bakiye cizgisi
class BakiyeCizgisi(QWidget):
    """Son 7 gunun gun sonu bakiyesi: 2 px DURUM_MOLA cizgi, son nokta daire, altta gun kisaltmalari."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.degerler, self.etiketler = [], []
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def veri_ayarla(self, degerler, etiketler):
        self.degerler, self.etiketler = list(degerler), list(etiketler)
        ipucu_ayarla(self, "\n".join(f"{e}: {round(v / 60)} dk" for e, v in zip(etiketler, degerler)))
        self.update()

    def paintEvent(self, e):
        if len(self.degerler) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        et_h = 18
        ust, alt = 8, h - et_h - 6
        alt_sinir, ust_sinir = min(min(self.degerler), 0), max(max(self.degerler), 1)
        aralik = (ust_sinir - alt_sinir) or 1
        n = len(self.degerler)
        adim = (w - 16) / (n - 1)

        def nokta(i, v):
            return QPointF(8 + i * adim, alt - (v - alt_sinir) / aralik * (alt - ust))

        if alt_sinir < 0:      # sifir cizgisi yalniz bakiye eksiye dustuyse
            sifir = nokta(0, 0).y()
            kalem = QPen(QColor(C["border"]), 1, Qt.DashLine)
            p.setPen(kalem)
            p.drawLine(QPointF(0, sifir), QPointF(w, sifir))
        yol = QPainterPath(nokta(0, self.degerler[0]))
        for i, v in enumerate(self.degerler[1:], 1):
            yol.lineTo(nokta(i, v))
        kalem = QPen(QColor(DURUM_MOLA_YAZI), 2)          # Kâğıt: acik zeminde cizgi koyu mola tonu
        kalem.setCapStyle(Qt.RoundCap)
        kalem.setJoinStyle(Qt.RoundJoin)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        p.drawPath(yol)
        son = nokta(n - 1, self.degerler[-1])
        p.setBrush(QColor(DURUM_MOLA))
        p.setPen(QPen(QColor(C["bg_sidebar"]), 2))
        p.drawEllipse(son, 4.5, 4.5)
        f = QFont(TYPO["family_list"][0])
        f.setPixelSize(12)
        p.setFont(f)
        for i, et in enumerate(self.etiketler):
            p.setPen(QColor(C["text_primary"] if i == n - 1 else C["text_secondary"]))
            x = 8 + i * adim
            p.drawText(QRectF(x - 20, h - et_h, 40, et_h), Qt.AlignCenter, et)
        p.end()
