"""Istatistikler: "Maket" kipi (izometrik katman grafigi) ve ders lejanti cipleri. Prototip PC1 katmanGrafik / lejant.

Veri DalgaGrafik ile AYNI modelden gelir (model["dersler"]: ders basina saniye serisi); yeni sorgu yok. Her ders kendi
seridinde, bir oncekinin biraz arkasinda cizilir. Uzerine gelince ipucu (gun · ders · sure), tiklayinca katman
secilir (digerleri soluk), yeniden tiklayinca hepsi doner. Geometri saf fonksiyonlarda: stats_maket_hesap.py.
"""
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QLayout, QPushButton, QSizePolicy, QToolTip, QWidget

from ui.duz_metin import ipucu_metni as duz_ipucu
from ui.pages import stats_maket_hesap as mh
from ui.pages.stats_grafik import DalgaGrafik, _font, sure_yaz
from ui.pages.stats_tokenlar import RENKLER as R, YAZI

BOS_METIN = "Bu dönemde çalışma kaydı yok."
DERS_YOK_METNI = "Bu dönemde ders ayrıntısı yok; toplamlar 2D görünümde."


def katmanlar_hazirla(model):
    """Modelden ders katmanlari (en fazla 6; fazlasi 'Diger'), DalgaGrafik alan kipiyle ayni kural."""
    if not model or not model.get("dersler") or max(model.get("degerler") or [0]) <= 0:
        return []
    katmanlar = DalgaGrafik._katmanlari_hazirla(model["dersler"], model["degerler"])
    return [k for k in katmanlar if sum(k["saniye"]) > 0]


class MaketGrafik(QWidget):
    """Maket kipi. veri_ayarla(model) · secili_ayarla(ad|None) · secildi(str) sinyali ('' = secim kalkti)."""
    secildi = Signal(str)
    YUKSEKLIK = 340

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tp")
        self.setFixedHeight(self.YUKSEKLIK)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self._model = None
        self._katmanlar = []
        self._secili = None                 # katman indeksi
        self._hover = None                  # (k, i)
        self.setAccessibleName("Maket: her ders kendi şeridinde, arka arkaya")

    # ------------------------------------------------------------ disariya acik
    def veri_ayarla(self, model):
        eski = self.secili_ad()
        self._model = model
        self._katmanlar = katmanlar_hazirla(model)
        self._hover = None
        self._secili = None
        self.secili_ayarla(eski, bildir=False)
        self._erisilebilirlik()
        self.update()

    def katmanlar(self):
        return list(self._katmanlar)

    def secili_ad(self):
        return self._katmanlar[self._secili]["ad"] if self._secili is not None else None

    def secili_ayarla(self, ad, bildir=False):
        adlar = [k["ad"] for k in self._katmanlar]
        self._secili = adlar.index(ad) if ad in adlar else None
        self.update()
        if bildir:
            self.secildi.emit(self.secili_ad() or "")

    def bos_mu(self):
        return not self._katmanlar

    # ------------------------------------------------------------ geometri
    def _yer(self):
        return mh.yerlesim(self.width(), self.height(), len(self._katmanlar))

    def _hesap(self):
        yer = self._yer()
        seriler = [k["saniye"] for k in self._katmanlar]
        return yer, seriler, mh.olcek(seriler, yer["plot_h"])

    def ipucu_metni(self, k, i):
        m = self._model or {}
        ust = (m.get("ipucu_ust") or m.get("etiketler") or [""] * (i + 1))[i]
        v = self._katmanlar[k]["saniye"][i]
        return f"{ust} · {self._katmanlar[k]['ad']} · {sure_yaz(v) if v > 0 else 'çalışma yok'}"

    def _erisilebilirlik(self):
        if not self._katmanlar:
            self.setAccessibleDescription(BOS_METIN)
            return
        parca = [f"{k['ad']} {sure_yaz(sum(k['saniye']))}" for k in self._katmanlar]
        self.setAccessibleDescription("Her ders kendi şeridinde. " + ", ".join(parca) + ".")

    # ------------------------------------------------------------ etkilesim
    def mouseMoveEvent(self, e):
        if self._katmanlar:
            pos = e.position()
            yer, seriler, sc = self._hesap()
            h = mh.isabet((pos.x(), pos.y()), seriler, yer, sc, self._secili)
            if h != self._hover:
                self._hover = h
                self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
                self.update()
            if h:
                QToolTip.showText(e.globalPosition().toPoint(), duz_ipucu(self.ipucu_metni(*h)), self)
            else:
                QToolTip.hideText()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._hover = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._katmanlar:
            pos = e.position()
            yer, seriler, sc = self._hesap()
            h = mh.isabet((pos.x(), pos.y()), seriler, yer, sc, self._secili)
            if h is not None:
                ad = self._katmanlar[h[0]]["ad"]
                self.secili_ayarla(None if ad == self.secili_ad() else ad, bildir=True)
                return
        super().mousePressEvent(e)

    def keyPressEvent(self, e):
        """Yukari/asagi: katmanlar arasinda gez; Esc: hepsi doner."""
        n = len(self._katmanlar)
        if n and e.key() in (Qt.Key_Up, Qt.Key_Down):
            i = -1 if self._secili is None else self._secili
            i = (i + (1 if e.key() == Qt.Key_Up else -1)) % n
            self.secili_ayarla(self._katmanlar[i]["ad"], bildir=True)
            return
        if e.key() == Qt.Key_Escape and self._secili is not None:
            self.secili_ayarla(None, bildir=True)
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        self.update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.update()
        super().focusOutEvent(e)

    # ------------------------------------------------------------ cizim
    @staticmethod
    def _cokgen(noktalar):
        return QPolygonF([QPointF(x, y) for x, y in noktalar])

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self._katmanlar:
            p.setPen(QColor(R["ikincil"]))
            p.setFont(_font(YAZI["govde"] + 1))
            toplam_var = max((self._model or {}).get("degerler") or [0]) > 0
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, DERS_YOK_METNI if toplam_var else BOS_METIN)
            p.end()
            return
        yer, seriler, sc = self._hesap()
        # masa
        p.setPen(QPen(QColor(R["golge"]), 1))
        p.setBrush(QColor(R["maket_taban"]))
        p.drawPolygon(self._cokgen(mh.taban_cokgeni(yer)))
        f_ad = _font(12, True)
        for k in mh.cizim_sirasi(len(seriler), self._secili):
            renk = self._katmanlar[k]["renk"]
            tx, ty = k * yer["dx"], -k * yer["dy"]
            p.setOpacity(mh.opaklik(k, self._secili))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(mh.golge(renk, 0.55)))
            p.drawRect(QRectF(yer["x0"] + tx, yer["y0"] + ty, yer["plot_w"], 4))
            kalem = QPen(QColor(mh.golge(renk, 0.65)), 1.5)
            kalem.setJoinStyle(Qt.RoundJoin)
            p.setPen(kalem)
            p.setBrush(QColor(renk))
            p.drawPolygon(self._cokgen(mh.serit_cokgeni(seriler[k], k, yer, sc)))
            p.setPen(QColor(R["metin"]))
            p.setFont(f_ad)
            ad_x = yer["x0"] + yer["plot_w"] + tx + 8
            ad = QFontMetrics(f_ad).elidedText(self._katmanlar[k]["ad"], Qt.ElideRight,
                                               int(max(20, self.width() - ad_x - 2)))
            p.drawText(QPointF(ad_x, yer["y0"] + ty - 2), ad)
        p.setOpacity(1.0)
        # vurgulanan nokta
        if self._hover is not None:
            k, i = self._hover
            x, y = mh.serit_noktalari(seriler[k], k, yer, sc)[i]
            p.setPen(QPen(QColor(R["kart"]), 1.5))
            p.setBrush(QColor(R["murekkep"]))
            p.drawEllipse(QPointF(x, y), 4, 4)
        # x etiketleri (on seridin altinda, sigdigi kadar seyrek)
        etiketler = (self._model or {}).get("etiketler") or []
        xs = mh.x_konumlari(len(etiketler), yer["x0"], yer["plot_w"])
        fy = _font(YAZI["yardimci"])
        p.setFont(fy)
        p.setPen(QColor(R["ikincil"]))
        if etiketler:
            fm = QFontMetrics(fy)
            genis = max(fm.horizontalAdvance(t) for t in etiketler) + 10
            aralik = yer["plot_w"] / max(1, len(etiketler) - 1)
            adim = max(1, int(-(-genis // max(1.0, aralik))))
            for i, (x, t) in enumerate(zip(xs, etiketler)):
                if i % adim == 0:
                    p.drawText(QRectF(x - genis / 2, yer["y0"] + 12, genis, 18), Qt.AlignCenter, t)
        if self.hasFocus():
            p.setPen(QPen(QColor(R["vurgu"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)
        p.end()


# ----------------------------------------------------------------------------- lejant cipleri
def _nokta_simgesi(renk, boyut=10):
    pm = QPixmap(boyut * 2, boyut * 2)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(renk))
    p.drawEllipse(QRectF(0, 0, boyut, boyut))
    p.end()
    return QIcon(pm)


class _AkisDuzeni(QLayout):
    """Satira sigmayan ogeyi alt satira indiren basit akis duzeni (Qt 'flow layout' ornegi)."""

    def __init__(self, parent=None, bosluk=6):
        super().__init__(parent)
        self._ogeler = []
        self._bosluk = bosluk
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, oge):
        self._ogeler.append(oge)

    def count(self):
        return len(self._ogeler)

    def itemAt(self, i):
        return self._ogeler[i] if 0 <= i < len(self._ogeler) else None

    def takeAt(self, i):
        return self._ogeler.pop(i) if 0 <= i < len(self._ogeler) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._yerlestir(QRect(0, 0, w, 0), dene=True)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._yerlestir(r, dene=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for o in self._ogeler:
            s = s.expandedTo(o.minimumSize())
        return s

    def _yerlestir(self, r, dene):
        x, y, satir_h = r.x(), r.y(), 0
        for o in self._ogeler:
            boy = o.sizeHint()
            if x + boy.width() > r.right() + 1 and satir_h > 0:
                x, y = r.x(), y + satir_h + self._bosluk
                satir_h = 0
            if not dene:
                o.setGeometry(QRect(x, y, boy.width(), boy.height()))
            x += boy.width() + self._bosluk
            satir_h = max(satir_h, boy.height())
        return y + satir_h - r.y()


class DersLejanti(QWidget):
    """Ders cipleri: renk noktasi + ad + donem toplami (es aralikli). Tiklayinca secilir / secim kalkar."""
    secildi = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tp")
        self._duzen = _AkisDuzeni(self)
        self._cipler = {}
        self._secili = None
        sp = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self.setStyleSheet(f"""
            QPushButton#stLejantCip {{
                background: {R['kart']}; color: {R['metin']}; border: 1px solid {R['ikincil']}; border-radius: 15px;
                padding: 5px 12px; min-height: 18px; font-size: {YAZI['govde']}px; text-align: left;
            }}
            QPushButton#stLejantCip:hover {{ background: {R['yuksek']}; }}
            QPushButton#stLejantCip:checked {{ background: {R['murekkep']}; color: {R['murekkep_yazi']};
                border-color: {R['murekkep']}; font-weight: 600; }}
            QPushButton#stLejantCip[soluk="true"] {{ color: {R['soluk']}; border-color: {R['iz']}; }}
            QPushButton#stLejantCip:focus {{ border: 2px solid {R['vurgu']}; }}
        """)

    def heightForWidth(self, w):
        return self._duzen.heightForWidth(w)

    def ayarla(self, katmanlar):
        """katmanlar: [{ad, renk, saniye:[...]}]; cipte ad ve donem toplami gorunur."""
        while self._duzen.count():
            o = self._duzen.takeAt(0)
            w = o.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._cipler = {}
        for k in katmanlar:
            toplam = sure_yaz(sum(k["saniye"]))
            b = QPushButton(f"{k['ad']}  {toplam}".replace("&", "&&"))
            b.setObjectName("stLejantCip")
            b.setIcon(_nokta_simgesi(k["renk"]))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(f"{k['ad']}, {toplam}")
            b.setToolTip("Tıkla: yalnız bu ders; yeniden tıkla: hepsi")
            b.clicked.connect(lambda _=False, ad=k["ad"]: self._tiklandi(ad))
            self._duzen.addWidget(b)
            self._cipler[k["ad"]] = b
        if self._secili not in self._cipler:
            self._secili = None
        self._boya()
        self.updateGeometry()

    def secili_ayarla(self, ad):
        self._secili = ad if ad in self._cipler else None
        self._boya()

    def _tiklandi(self, ad):
        self._secili = None if ad == self._secili else ad
        self._boya()
        self.secildi.emit(self._secili or "")

    def _boya(self):
        for ad, b in self._cipler.items():
            b.setChecked(ad == self._secili)
            b.setProperty("soluk", "true" if self._secili and ad != self._secili else "false")
            b.style().unpolish(b)
            b.style().polish(b)
