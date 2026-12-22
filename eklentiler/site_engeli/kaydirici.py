"""Site engeli: elle (dersten bagimsiz) engel icin yesil ac-kapa anahtari ve sure cipleri (spec-IV, sade surum).

Yonetici karari (2026-12-05): suruklemeli kaydirici yok; tiklayinca topuz kayarak saga gecer, iz yesile dolar.
Bilesenler mantik icermez: anahtar yalniz `istendi(hedef)` yayar, durumu cagiran taraf `ayarla()` ile verir
(gorunum_ders.py: sunucu.elle_baslat / kapatma penceresi). Ileride telefon arayuzu de ayni davranisi kullanir.
Renk/olcu yalniz ui/tokens.py'den.
"""
from PySide6.QtCore import Property, QEasingCurve, QEvent, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from ui.tokens import COLORS as C, DURUM_ASIM_YAZI, DURUM_CALISMA, FONTS as F, RADIUS as R, SIZES as Z, SPACING as S

KAYDIRICI = {
    "en": 48,           # anahtar izi genisligi
    "h": 28,            # iz yuksekligi (Z["button_height_sm"]); tam yuvarlak uc
    "topuz": 22,        # topuz capi
    "ic": 3,            # topuz - iz kenari boslugu
    "sure_ms": 200,     # kayma animasyonu (InOutCubic)
}

SURELER = (("Süresiz", None, "süresiz"), ("25 dk", 25, "25 dakika"), ("50 dk", 50, "50 dakika"))
ETIKET_KAPALI = "Engeli başlat"
ETIKET_ACIK = "Engel sürüyor"

_QSS = f"""
QPushButton#sureCipi {{ background: {C["fill"]}; color: {C["text_primary"]}; border: 1px solid {C["text_secondary"]};
    border-radius: 14px; padding: 0 10px; font-size: {F["size_hint"]}px;
    min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px; }}
QPushButton#sureCipi:hover {{ background: {C["bg_hover"]}; color: {C["text_primary"]}; }}
QPushButton#sureCipi:checked {{ background: {C["ink"]}; color: {C["ink_yazi"]}; border-color: {C["ink"]}; }}
QPushButton#sureCipi:focus {{ border: 1px solid {C["focus"]}; }}
QPushButton#sureCipi:disabled {{ color: {C["disabled_text"]}; background: transparent; border-color: {C["border"]}; }}
QPushButton#sureCipi:disabled:checked {{ background: {C["disabled_bg"]}; }}
QLabel#anahtarEtiket {{ font-size: {F["size_label"]}px; color: {C["text_primary"]}; background: transparent; }}
QLabel#anahtarEtiket:disabled {{ color: {C["disabled_text"]}; }}
QLabel#anahtarNeden {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; background: transparent; }}
QLabel#anahtarNeden[sorun="true"] {{ color: {DURUM_ASIM_YAZI}; }}
"""


class SureCipleri(QWidget):
    """Suresiz / 25 dk / 50 dk; tek secim. Tek sekme duragi: yalniz secili cip Tab alir, <-/-> gezer ve secer."""
    degisti = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["xxs"])
        self.grup = QButtonGroup(self)
        self.grup.setExclusive(True)
        self.cipler = []
        for i, (metin, dk, ad) in enumerate(SURELER):
            b = QPushButton(metin)
            b.setObjectName("sureCipi")
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(ad[0].upper() + ad[1:])
            b.installEventFilter(self)
            self.grup.addButton(b, i)
            self.cipler.append(b)
            h.addWidget(b)
        h.addStretch(1)
        self.grup.idToggled.connect(self._degisti)
        self.cipler[0].setChecked(True)
        self._odak_duzenle()

    def sure(self):
        return SURELER[max(0, self.grup.checkedId())][1]

    def sure_ayarla(self, dk):
        for i, (_, d, _) in enumerate(SURELER):
            if d == dk:
                self.cipler[i].setChecked(True)

    def _odak_duzenle(self):
        for b in self.cipler:
            b.setFocusPolicy(Qt.TabFocus if b.isChecked() else Qt.NoFocus)

    def _degisti(self, _i, secili):
        if secili:
            self._odak_duzenle()
            self.degisti.emit(self.sure())

    def eventFilter(self, obj, e):
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Left, Qt.Key_Right) and obj in self.cipler:
            i = (self.cipler.index(obj) + (1 if e.key() == Qt.Key_Right else -1)) % len(self.cipler)
            self.cipler[i].setChecked(True)
            self.cipler[i].setFocus(Qt.TabFocusReason)
            return True
        return False


class YesilAnahtar(QAbstractButton):
    """Ac-kapa anahtari. Tiklama / Space / Enter -> istendi(hedef); gorunen durum yalniz ayarla() ile degisir."""
    istendi = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._acik = False
        self._konum = 0.0
        self._klavye_odak = False
        self.setFixedSize(KAYDIRICI["en"], KAYDIRICI["h"])
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.anim = QPropertyAnimation(self, b"konum", self)
        self.anim.setDuration(KAYDIRICI["sure_ms"])
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.clicked.connect(lambda: self.istendi.emit(not self._acik))

    def _konum_al(self):
        return self._konum

    def _konum_yaz(self, v):
        self._konum = float(v)
        self.update()

    konum = Property(float, _konum_al, _konum_yaz)

    def acik(self):
        return self._acik

    def ayarla(self, acik, animasyonlu=True):
        acik = bool(acik)
        hedef = 1.0 if acik else 0.0
        self._acik = acik
        self.anim.stop()
        if animasyonlu and self.isVisible() and self._konum != hedef:
            self.anim.setStartValue(self._konum)
            self.anim.setEndValue(hedef)
            self.anim.start()
        else:
            self._konum_yaz(hedef)

    def sizeHint(self):
        return QSize(KAYDIRICI["en"], KAYDIRICI["h"])

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.isEnabled():
            self.click()
            return
        super().keyPressEvent(e)

    def focusInEvent(self, e):
        self._klavye_odak = e.reason() != Qt.MouseFocusReason
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._klavye_odak = False
        super().focusOutEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.EnabledChange:
            self.setFocusPolicy(Qt.StrongFocus if self.isEnabled() else Qt.NoFocus)
            self.setCursor(Qt.PointingHandCursor if self.isEnabled() else Qt.ArrowCursor)
        super().changeEvent(e)

    @staticmethod
    def _karisim(a, b, oran):
        ca, cb = QColor(a), QColor(b)
        return QColor(round(ca.red() + (cb.red() - ca.red()) * oran), round(ca.green() + (cb.green() - ca.green()) * oran),
                      round(ca.blue() + (cb.blue() - ca.blue()) * oran))

    def paintEvent(self, _e):
        k = KAYDIRICI
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        iz = QRectF(0.5, 0.5, k["en"] - 1, k["h"] - 1)
        r = iz.height() / 2
        if self.isEnabled():
            zemin = self._karisim(C["bg_selected"], DURUM_CALISMA, self._konum)
            topuz = QColor(C["text_primary"])
        else:
            zemin = QColor(C["bg_selected"])          # disabled_bg panel zemininde secilmiyor; topuz soluk kalir
            topuz = QColor(C["disabled_text"])
        # Kâğıt anahtari: murekkep kenarli iz (prototip .toggle); klavye odaginda odak rengi
        kenar = C["focus"] if self.hasFocus() and self._klavye_odak else (C["ink"] if self.isEnabled() else C["border_strong"])
        p.setPen(QPen(QColor(kenar), 1))
        p.setBrush(zemin)
        p.drawRoundedRect(iz, r, r)
        x = k["ic"] + self._konum * (k["en"] - k["topuz"] - 2 * k["ic"])
        p.setPen(Qt.NoPen)
        p.setBrush(topuz)
        p.drawEllipse(QRectF(x, k["ic"], k["topuz"], k["topuz"]))
        p.end()


class BaslatmaBlogu(QWidget):
    """Sure cipleri + [etiket ... anahtar] + neden satiri. Panel bunu kalici tutar (yenilemede yeniden kurulmaz)."""
    istendi = Signal(bool)          # anahtar: True = baslat, False = kapat
    sure_degisti = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("baslatmaBlogu")
        self.setStyleSheet(_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, S["md"], 0, 0)
        v.setSpacing(0)
        self.cipler = SureCipleri()
        self.cipler.degisti.connect(self._sure_degisti)
        v.addWidget(self.cipler)
        self.bosluk = S["xs"]
        v.addSpacing(self.bosluk)
        satir = QHBoxLayout()
        satir.setContentsMargins(0, 0, 0, 0)
        satir.setSpacing(S["xs"])
        self.etiket = QLabel(ETIKET_KAPALI)
        self.etiket.setObjectName("anahtarEtiket")
        self.anahtar = YesilAnahtar()
        self.anahtar.istendi.connect(self._istendi)
        self.etiket.setBuddy(self.anahtar)
        satir.addWidget(self.etiket, 1, Qt.AlignVCenter)
        satir.addWidget(self.anahtar, 0, Qt.AlignVCenter)
        v.addLayout(satir)
        self.neden = QLabel()
        self.neden.setObjectName("anahtarNeden")
        self.neden.setWordWrap(True)
        self.neden.setContentsMargins(0, 6, 0, 0)
        self.neden.hide()
        v.addWidget(self.neden)
        self._hata = ""
        self._ad_yenile()

    # ---- durum
    def durum_ayarla(self, etkin, acik=False, neden=None, animasyonlu=True):
        """etkin: anahtar kullanilabilir mi; acik: elle engel suruyor mu; neden: devre disiyken gosterilecek satir."""
        self.anahtar.setEnabled(bool(etkin))
        self.cipler.setEnabled(bool(etkin) and not acik)
        self.cipler.setVisible(not acik)
        self.anahtar.ayarla(acik, animasyonlu)
        self.etiket.setEnabled(bool(etkin))
        self.etiket.setText(ETIKET_ACIK if acik else ETIKET_KAPALI)
        if acik:
            self._hata = ""
        if not etkin:
            self._neden_goster(neden or "", sorun=False)
            self.anahtar.setAccessibleDescription(neden or "")
        else:
            self._neden_goster(self._hata, sorun=True)
            self.anahtar.setAccessibleDescription("Tıkla ya da Enter'a bas" if not acik else "")
        self._ad_yenile()

    def basarisiz(self, neden):
        """Baslatma reddedildi: anahtar sola doner, altinda amber neden satiri (bir sonraki denemede kalkar)."""
        self._hata = f"Engel başlatılamadı · {neden}" if neden else "Engel başlatılamadı"
        self.anahtar.ayarla(False)
        self.etiket.setText(ETIKET_KAPALI)
        self.cipler.setVisible(True)
        self.cipler.setEnabled(True)
        self._neden_goster(self._hata, sorun=True)
        self._ad_yenile()

    def _neden_goster(self, metin, sorun):
        self.neden.setText(metin)
        self.neden.setProperty("sorun", bool(sorun))
        self.neden.style().unpolish(self.neden)
        self.neden.style().polish(self.neden)
        self.neden.setVisible(bool(metin))

    def _istendi(self, hedef):
        if hedef:
            self._hata = ""
            self._neden_goster("", False)
        self.istendi.emit(hedef)

    def _sure_degisti(self, dk):
        self._ad_yenile()
        self.sure_degisti.emit(dk)

    def _ad_yenile(self):
        if self.anahtar.acik():
            self.anahtar.setAccessibleName(ETIKET_ACIK)
            return
        ad = next(a for _, d, a in SURELER if d == self.cipler.sure())
        self.anahtar.setAccessibleName(f"{ETIKET_KAPALI} · {ad}")

    def sure(self):
        return self.cipler.sure()
