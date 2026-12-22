"""Ders sirasinda rozete basinca acilan site engeli paneli (SiteEngelPaneli)."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .kaydirici import BaslatmaBlogu
from ui.tokens import (
    COLORS as C, DURUM_ASIM_YAZI as DURUM_ASIM, DURUM_CALISMA, FONTS as F, RADIUS as R, SIZES as Z, SPACING as S)
from ui.duz_metin import duz_yap, ipucu_ayarla
from .gorunum_ders_ortak import BEKLEME_METNI, SILINDI_METNI, simge_pixmap, _guvenli
from .gorunum_kapatma import kapatma_penceresi_ac, ayarlara_git
from .gorunum_panel_icerigi import panel_icerigi


_PANEL_QSS = f"""
QFrame#siteEngelPaneliKart {{ background: {C["bg_sidebar"]}; border: 1px solid {C["ink"]};
    border-right: 2px solid {C["kenar_golge"]}; border-bottom: 3px solid {C["kenar_golge"]}; border-radius: {R["lg"]}px; }}
QFrame#siteEngelPaneliKart QLabel, QWidget#panelSatir {{ background: transparent; border: 0; }}
QLabel#panelBaslik {{ font-size: {F["size_body"]}px; font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; }}
QLabel#panelDurum {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
QLabel#panelDurum[sorun="true"] {{ color: {DURUM_ASIM}; }}
QLabel#panelAd {{ font-size: {F["size_label"]}px; color: {C["text_primary"]}; }}
QLabel#panelAd[soluk="true"] {{ color: {C["text_secondary"]}; }}
QLabel#panelNot, QLabel#panelFazla {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
QLabel#panelMetin {{ font-size: {F["size_label"]}px; color: {C["text_secondary"]}; }}
QFrame#panelAyrac {{ background: {C["border"]}; border: 0; min-height: 1px; max-height: 1px; }}
QPushButton#panelSol, QPushButton#panelSag {{ background: transparent; border: 0; border-radius: {R["btn_sm"]}px;
    padding: 0 {S["xs"]}px; min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px; }}
QPushButton#panelSol {{ font-size: {F["size_label"]}px; color: {C["text_primary"]}; }}
QPushButton#panelSag {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
QPushButton#panelSol:hover, QPushButton#panelSag:hover {{ background: {C["bg_hover"]}; color: {C["text_primary"]}; }}
QPushButton#panelSol:pressed, QPushButton#panelSag:pressed {{ background: {C["fill_pressed"]}; }}
QPushButton#panelSol:focus, QPushButton#panelSag:focus {{ border: 1px solid {C["focus"]}; }}
"""


def _isaret_pixmap(tur):
    if tur == "uyari":
        return simge_pixmap("uyari", 12, DURUM_ASIM)
    pm = QPixmap(12, 12)                             # 6 px daire, 12 px kutuda ortali (metin yuksekligiyle hizali)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    if tur == "dolu":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(DURUM_CALISMA))
        p.drawEllipse(QRectF(3, 3, 6, 6))
    else:
        p.setPen(QPen(QColor(C["text_secondary"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(3.5, 3.5, 5, 5))
    p.end()
    return pm


class SiteEngelPaneli(QWidget):
    """Rozete basinca acilan sade ozet (Popup: disari tiklama / Esc kapatir)."""

    def __init__(self, sunucu, rozet):
        super().__init__(rozet, Qt.Popup | Qt.FramelessWindowHint)     # rozetle birlikte silinir
        self.sunucu = sunucu
        self.rozet = rozet
        self.icerik = None
        self.setObjectName("siteEngelPaneli")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoMouseReplay)       # rozete basarak kapatinca yeniden acilmasin
        self.setFixedWidth(Z["right_col"])
        self.setStyleSheet(_PANEL_QSS)
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        self.kart = QFrame()
        self.kart.setObjectName("siteEngelPaneliKart")
        dis.addWidget(self.kart)
        self.v = QVBoxLayout(self.kart)
        pad = S["card_padding"]
        self.v.setContentsMargins(pad, pad, pad, pad)
        self.v.setSpacing(0)
        self.blok = BaslatmaBlogu(self.kart)         # kalici: yenilemede sure secimi ve hata satiri korunur
        self.blok.hide()
        self.blok.istendi.connect(self._anahtar_istendi)
        self.doldur()

    def _temizle(self, yerlesim):
        while yerlesim.count():
            oge = yerlesim.takeAt(0)
            if oge.widget() is self.blok:
                continue
            if oge.widget() is not None:
                oge.widget().hide()                  # deleteLater'a kadar eski icerik ustte gorunmesin
                oge.widget().deleteLater()
            elif oge.layout() is not None:
                self._temizle(oge.layout())

    def doldur(self):
        self._temizle(self.v)
        ic = self.icerik = panel_icerigi(self.sunucu)
        baslik = QLabel("Site engeli")
        baslik.setObjectName("panelBaslik")
        self.v.addWidget(baslik)
        self.v.addSpacing(2)

        satir = QHBoxLayout()
        satir.setSpacing(6)
        isaret = QLabel()
        isaret.setPixmap(_isaret_pixmap(ic["isaret"]))
        isaret.setFixedSize(12, 12)
        self.lbl_durum = QLabel(ic["durum"])
        self.lbl_durum.setObjectName("panelDurum")
        self.lbl_durum.setWordWrap(True)
        self.lbl_durum.setProperty("sorun", ic["isaret"] == "uyari")
        satir.addWidget(isaret, 0, Qt.AlignVCenter)
        satir.addWidget(self.lbl_durum, 1)
        self.v.addLayout(satir)

        if ic["satirlar"] is not None or ic["metin"]:
            self.v.addSpacing(S["sm"])
        if ic["satirlar"] is not None:
            for s in ic["satirlar"]:
                self.v.addWidget(self._liste_satiri(s, ic["soluk"], ic["cihaz_sutunu"]))
            if ic["fazla"]:
                self.v.addSpacing(2)
                f = QLabel(f"ve {ic['fazla']} site daha")
                f.setObjectName("panelFazla")
                self.v.addWidget(f)
        if ic["metin"]:
            m = duz_yap(QLabel(ic["metin"]))
            m.setObjectName("panelMetin")
            m.setWordWrap(True)
            self.v.addWidget(m)
        b = ic.get("blok")
        if b is not None:
            self.blok.durum_ayarla(b["etkin"], b["acik"], b["neden"], animasyonlu=self.isVisible())
            self.v.addWidget(self.blok)
            self.blok.show()
        else:
            self.blok.hide()

        self.v.addSpacing(S["sm"])
        ayrac = QFrame()
        ayrac.setObjectName("panelAyrac")
        ayrac.setFixedHeight(1)
        self.v.addWidget(ayrac)
        self.v.addSpacing(S["sm"])
        alt = QHBoxLayout()
        alt.setContentsMargins(0, 0, 0, 0)
        alt.setSpacing(0)
        self.dugmeler = {}
        for yer in ("sol", "sag"):
            if yer == "sag":
                alt.addStretch(1)
            if ic[yer]:
                b = QPushButton(ic[yer][0])
                b.setObjectName("panelSol" if yer == "sol" else "panelSag")
                b.setCursor(Qt.PointingHandCursor)
                b.setAutoDefault(False)
                b.clicked.connect(lambda _=False, e=ic[yer][1]: self._eylem(e))
                alt.addWidget(b)
                self.dugmeler[yer] = b
        self.v.addLayout(alt)
        self._boyutla()

    def _boyutla(self):
        """Sabit genislikte sarilan satirlar (neden, metin) sigsin: yukseklik heightForWidth ile. Gorunur panele
        yeni eklenen ogeler Qt'de bir sonraki dongude gosterilir; olcumden once simdi gosterilir."""
        def goster(yerlesim):
            for i in range(yerlesim.count()):
                oge = yerlesim.itemAt(i)
                w = oge.widget()
                if w is not None and not w.testAttribute(Qt.WA_WState_ExplicitShowHide):
                    w.show()
                elif oge.layout() is not None:
                    goster(oge.layout())
        if self.isVisible():
            goster(self.v)
        self.v.activate()
        self.layout().activate()
        self.adjustSize()
        if self.hasHeightForWidth():
            self.resize(self.width(), max(self.height(), self.heightForWidth(self.width())))

    def _liste_satiri(self, s, soluk, cihaz_sutunu):
        w = QWidget()
        w.setObjectName("panelSatir")
        w.setMinimumHeight(32)
        if s["bekleyen"]:
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 4, 0, 4)
            v.setSpacing(2)
            ad = duz_yap(QLabel(s["ad"]))
            ad.setObjectName("panelAd")
            ad.setProperty("soluk", True)
            v.addWidget(ad)
            alt = QHBoxLayout()
            alt.setSpacing(S["xxs"])
            saat = QLabel()
            saat.setPixmap(simge_pixmap("saat", 12, C["text_secondary"]))
            saat.setFixedSize(12, 12)
            notu = QLabel(SILINDI_METNI if s.get("silindi") else BEKLEME_METNI)
            notu.setObjectName("panelNot")
            alt.addWidget(saat)
            alt.addWidget(notu, 1)
            v.addLayout(alt)
            return w
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        ad = duz_yap(QLabel(s["ad"]))
        ad.setObjectName("panelAd")
        ad.setProperty("soluk", bool(soluk))
        h.addWidget(ad, 1)
        if cihaz_sutunu and s["cihaz"]:
            adlar = {"pc": ["bilgisayar"], "telefon": ["telefon"], "iki": ["telefon", "bilgisayar"]}[s["cihaz"]]
            ipucu = {"pc": "Bilgisayarda", "telefon": "Telefonda", "iki": "İki cihazda"}[s["cihaz"]]
            for a in adlar:
                lbl = QLabel()
                lbl.setPixmap(simge_pixmap(a, 14, C["text_secondary"]))
                lbl.setFixedSize(14, 14)
                ipucu_ayarla(lbl, ipucu)
                h.addWidget(lbl)
        return w

    def _anahtar_istendi(self, hedef):
        """Anahtar: True -> elle_baslat(secili sure); False -> elle_durdur() (hemen, 30 sn yok)."""
        anahtar = self.blok.anahtar
        if hedef:
            anahtar.ayarla(True)                     # topuz hemen kayar; ret gelirse geri doner
            ok, neden = _guvenli(lambda: self.sunucu.elle_baslat(self.blok.sure()), (False, "")) or (False, "")
            if not ok:
                self.blok.basarisiz(neden)
                if self.isVisible():
                    self.konumla()
                return
        else:
            anahtar.ayarla(False)
            _guvenli(self.sunucu.elle_durdur)
        if self.isVisible():
            self.doldur()
            self.konumla()

    def _eylem(self, eylem):
        rozet = self.rozet
        self.close()
        if eylem == "kapat":
            kapatma_penceresi_ac(self.sunucu, rozet)
        else:
            ayarlara_git(rozet)

    def konumla(self):
        """Sag kenar = rozetin sag kenari; ust = rozetin alti + 4 px. Ekrana sigmazsa rozetin ustune acilir."""
        self._boyutla()
        r = self.rozet
        sag_alt = r.mapToGlobal(QPoint(r.width(), r.height()))
        x, y = sag_alt.x() - self.width(), sag_alt.y() + S["xxs"]
        ekran = r.screen().availableGeometry() if r.screen() is not None else None
        if ekran is not None and y + self.height() > ekran.bottom():
            y = r.mapToGlobal(QPoint(0, 0)).y() - S["xxs"] - self.height()
        if ekran is not None:
            x = max(ekran.left(), x)
        self.move(x, y)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        super().keyPressEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        try:
            self.rozet.panel_kapandi()
        except RuntimeError:
            pass
