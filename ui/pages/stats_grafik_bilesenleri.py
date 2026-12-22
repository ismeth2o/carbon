"""Istatistik sayfasinin kucuk QPainter bilesenleri: secim cubugu, ilerleme cubugu, halka."""
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from ui.pages.stats_tokenlar import RENKLER as R, YAZI
from ui.pages.stats_grafik_hesap import _font


# ----------------------------------------------------------------------------- Secim cubugu
class _SecimDugmesi(QPushButton):
    ok_tusu = Signal(int)
 
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.ok_tusu.emit(-1 if e.key() == Qt.Key_Left else 1)
            return
        super().keyPressEvent(e)


class SecimCubugu(QFrame):
    """Segmentli secici. stil='donem' (secili = vurgu dolgusu) | 'tur' (secili = yukseltilmis yuzey)
    | 'cip' (prototip .chip: ayri haplar) | 'seg' (prototip .seg: Maket | 2D anahtari)."""
    secildi = Signal(str)
 
    def __init__(self, secenekler, stil="donem", baslangic=None, oklarla=False, parent=None):
        super().__init__(parent)
        self._oklarla = oklarla
        self._anahtarlar = [k for k, _ in secenekler]
        self.dugmeler = {}
        self._deger = baslangic or self._anahtarlar[0]
        self.setObjectName("scKap")
        lay = QHBoxLayout(self)
        kenar = {"donem": 3, "seg": 1}.get(stil, 0)
        lay.setContentsMargins(kenar, kenar, kenar, kenar)
        lay.setSpacing(8 if stil == "cip" else (0 if stil == "seg" else 2))
        for k, etiket in secenekler:
            b = _SecimDugmesi(etiket)
            b.setObjectName("scDugme")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, anahtar=k: self.sec(anahtar))
            b.ok_tusu.connect(self._ok_ile_degistir)
            lay.addWidget(b)
            self.dugmeler[k] = b
        if stil == "cip":
            # Prototip .chip: ayri haplar, 1 px ikincil murekkep kenar; secili = murekkep dolgu, beyaz yazi
            self.setStyleSheet(f"""
                QFrame#scKap {{ background: transparent; border: none; }}
                QPushButton#scDugme {{
                    background: {R['kart']}; color: {R['metin']}; border: 1px solid {R['ikincil']}; border-radius: 15px;
                    padding: 5px 14px; min-height: 18px; font-size: {YAZI['govde']}px; font-weight: 500;
                }}
                QPushButton#scDugme:hover {{ background: {R['yuksek']}; }}
                QPushButton#scDugme:pressed {{ background: {R['kenar']}; }}
                QPushButton#scDugme:checked {{ background: {R['murekkep']}; color: {R['murekkep_yazi']};
                    border-color: {R['murekkep']}; font-weight: 600; }}
                QPushButton#scDugme:focus {{ border: 2px solid {R['vurgu']}; }}
                QPushButton#scDugme:disabled {{ color: {R['soluk']}; }}
            """)
            self.sec(self._deger, bildir=False)
            return
        if stil == "seg":
            # Prototip .seg: tek hap cerceve (murekkep kenar), secili parca murekkep dolgu
            self.setStyleSheet(f"""
                QFrame#scKap {{ background: {R['kart']}; border: 1px solid {R['murekkep']}; border-radius: 16px; }}
                QPushButton#scDugme {{
                    background: transparent; color: {R['metin']}; border: 2px solid transparent; border-radius: 14px;
                    padding: 4px 14px; min-height: 18px; font-size: {YAZI['govde']}px; font-weight: 600;
                }}
                QPushButton#scDugme:hover {{ background: {R['yuksek']}; }}
                QPushButton#scDugme:checked {{ background: {R['murekkep']}; color: {R['murekkep_yazi']}; }}
                QPushButton#scDugme:focus {{ border: 2px solid {R['vurgu']}; }}
            """)
            self.sec(self._deger, bildir=False)
            return
        if stil == "donem":
            kap = (f"QFrame#scKap {{ background: {R['kart']}; border: 1px solid {R['murekkep']}; border-radius: 12px; }}")
            secili = f"background: {R['murekkep']}; color: {R['murekkep_yazi']};"   # Kâğıt cipi: secili = murekkep
            hover = f"background: {R['yuksek']}; color: {R['metin']};"
            pad, agirlik = "7px 14px", 600
        else:
            kap = "QFrame#scKap { background: transparent; border: none; }"
            secili = f"background: {R['yuksek']}; color: {R['metin']};"
            hover = f"color: {R['metin']};"
            pad, agirlik = "6px 12px", 500
        self.setStyleSheet(f"""
            {kap}
            QPushButton#scDugme {{
                background: transparent; color: {R['ikincil']}; border: 2px solid transparent; border-radius: 9px;
                padding: {pad}; font-size: {YAZI['govde']}px; font-weight: {agirlik};
            }}
            QPushButton#scDugme:hover {{ {hover} }}
            QPushButton#scDugme:pressed {{ background: {R['kenar']}; }}
            QPushButton#scDugme:checked {{ {secili} font-weight: 600; }}
            QPushButton#scDugme:focus {{ border: 2px solid {R['vurgu']}; }}
            QPushButton#scDugme:checked:focus {{ border: 2px solid {R['metin']}; }}
            QPushButton#scDugme:disabled {{ color: {R['soluk']}; }}
        """)
        self.sec(self._deger, bildir=False)
 
    def deger(self):
        return self._deger
 
    def sec(self, anahtar, bildir=True):
        if anahtar not in self.dugmeler:
            return
        self._deger = anahtar
        for k, b in self.dugmeler.items():
            b.setChecked(k == anahtar)
            if self._oklarla:   # gezinen odak: yalnizca secili dugme Tab ile odaklanir
                b.setFocusPolicy(Qt.TabFocus if k == anahtar else Qt.NoFocus)
            else:
                b.setFocusPolicy(Qt.TabFocus)
        if bildir:
            self.secildi.emit(anahtar)
 
    def _ok_ile_degistir(self, yon):
        if not self._oklarla:
            return
        i = (self._anahtarlar.index(self._deger) + yon) % len(self._anahtarlar)
        self.sec(self._anahtarlar[i])
        self.dugmeler[self._anahtarlar[i]].setFocus(Qt.TabFocusReason)


# ----------------------------------------------------------------------------- Ilerleme cubugu
class IlerlemeCubugu(QWidget):
    """6 px ilerleme cubugu: vurgu dolgusu, kenar rengi iz."""
 
    def __init__(self, yuzde=0, parent=None):
        super().__init__(parent)
        self._y = max(0, min(100, yuzde))
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
 
    def yuzde_ayarla(self, yuzde):
        self._y = max(0, min(100, yuzde))
        self.update()
 
    def yuzde(self):
        return self._y
 
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(R["kenar"]))
        p.drawRoundedRect(QRectF(self.rect()), 3, 3)
        w = self.width() * self._y / 100.0
        if w > 0:
            p.setBrush(QColor(R["vurgu"]))
            p.drawRoundedRect(QRectF(0, 0, max(w, 6), 6), 3, 3)


# ----------------------------------------------------------------------------- Halka
class Halka(QWidget):
    """Derslere gore dagilim halkasi (148 px, kalinlik 14). Tek ders = tam halka."""
    BOYUT, KALINLIK = 148, 14
 
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.BOYUT, self.BOYUT)
        self._dilimler = []
        self._toplam = "0 dk"
 
    def veri_ayarla(self, dilimler, toplam_metni):
        """dilimler: [(ad, renk, saniye)]"""
        self._dilimler = [d for d in dilimler if d[2] > 0]
        self._toplam = toplam_metni
        self.update()
 
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k = self.KALINLIK
        kutu = QRectF(k / 2 + 1, k / 2 + 1, self.BOYUT - k - 2, self.BOYUT - k - 2)
        toplam = float(sum(d[2] for d in self._dilimler))
        if toplam <= 0:
            p.setPen(QPen(QColor(R["kenar"]), k))
            p.drawEllipse(kutu)
        elif len(self._dilimler) == 1:
            p.setPen(QPen(QColor(self._dilimler[0][1]), k))
            p.drawEllipse(kutu)
        else:
            bosluk = 2.5
            aci = 90.0
            for _, renk, sn in self._dilimler:
                kapsam = sn / toplam * 360.0
                kalem = QPen(QColor(renk), k)
                kalem.setCapStyle(Qt.FlatCap)
                p.setPen(kalem)
                p.drawArc(kutu, int((aci - bosluk / 2) * 16), int(-(kapsam - bosluk) * 16))
                aci -= kapsam
        p.setPen(QColor(R["metin"]))
        p.setFont(_font(16, True, sayi=True))
        p.drawText(QRectF(0, self.BOYUT / 2 - 20, self.BOYUT, 22), Qt.AlignCenter, self._toplam)
        p.setPen(QColor(R["ikincil"]))
        p.setFont(_font(YAZI["yardimci"]))
        p.drawText(QRectF(0, self.BOYUT / 2 + 2, self.BOYUT, 18), Qt.AlignCenter, "Toplam")
