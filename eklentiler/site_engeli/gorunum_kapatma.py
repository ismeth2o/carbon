""""Bu ders için engeli kapat…" penceresi (gorunum_ders'ten ayrildi): geri sayim halkasi, karar ve son onay;
Ayarlar'daki ilgili bolume gecis."""
import math
import time

import shiboken6

from PySide6.QtCore import QEasingCurve, QPoint, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

# Kâğıt: DURUM_ASIM bu modulde yalniz yazi/simge rengi; acik zeminde okunur koyu ton kullanilir
from ui.tokens import COLORS as C, FONTS as F, RADIUS as R, SIZES as Z, SPACING as S, TYPO
from ui.duz_metin import duz_yap
from .gorunum_ders_ortak import (
    AYAR_ANAHTARI, AYARLAR_SAYFASI, simge_pixmap, _guvenli, _dinle, _birak, _yeniden_bicimle, _ders_adi,
)

# ================================================================================ C2 · kapatma penceresi (spec-II 4)
class GeriSayimHalkasi(QWidget):
    """96 px halka: yay tam daireyle baslar, kalan_ms azaldikca saat yonunun tersine tepeye cekilerek BOSALIR."""
    BOYUT = 96

    def __init__(self, toplam_ms=30000, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.BOYUT, self.BOYUT)
        self.toplam_ms = max(1, int(toplam_ms))
        self.kalan_ms = self.toplam_ms
        self._font = QFont()
        self._font.setFamilies(TYPO["family_tabular"])
        self._font.setPixelSize(30)
        self._font.setWeight(QFont.Weight.Light)
        try:
            self._font.setFeature("tnum", 1)
        except Exception:                            # noqa: BLE001 - eski Qt
            pass

    def set_kalan(self, ms):
        ms = max(0, min(self.toplam_ms, int(ms)))
        if ms != self.kalan_ms:
            self.kalan_ms = ms
            self.update()

    def sayi(self):
        return math.ceil(self.kalan_ms / 1000)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(4, 4, 88, 88)
        iz = QPen(QColor(C["bg_selected"]))
        iz.setWidthF(3)
        p.setPen(iz)
        p.drawEllipse(rect)
        if self.kalan_ms > 0:
            yay = QPen(QColor(C["text_secondary"]))
            yay.setWidthF(3)
            yay.setCapStyle(Qt.RoundCap)
            p.setPen(yay)
            p.drawArc(rect, 90 * 16, -int(self.kalan_ms / self.toplam_ms * 360 * 16))
            p.setFont(self._font)
            p.setPen(QColor(C["text_primary"]))
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter, str(self.sayi()))
        else:
            p.drawPixmap(QRectF(34, 34, 28, 28).toRect(), simge_pixmap("acik", 28, C["text_secondary"]))
        p.end()


_PENCERE_QSS = f"""
QDialog#engelKapatPenceresi {{ background: {C["bg_sidebar"]}; }}
QLabel#engelBaslik {{ font-size: {F["size_subtitle"] if "size_subtitle" in F else TYPO["size_subtitle"]}px;
    font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; background: transparent; }}
QLabel#engelMetin {{ font-size: {F["size_label"]}px; color: {C["text_secondary"]}; background: transparent; }}
QPushButton#engelVazgec {{ background: {C["accent_btn"]}; color: {C["accent_text"]}; border: 0;
    border-bottom: 2px solid {C["accent_golge"]};
    border-radius: {R["btn"]}px; font-size: {F["size_label"]}px; min-height: {Z["button_height"]}px;
    max-height: {Z["button_height"]}px; }}
QPushButton#engelVazgec:hover {{ background: {C["accent_btn_hover"]}; }}
QPushButton#engelVazgec:pressed {{ background: {C["accent_btn_pressed"]}; }}
QPushButton#engelIkincil {{ background: transparent; color: {C["text_primary"]}; border: 0;
    border-radius: {R["btn"]}px; font-size: {F["size_label"]}px; min-height: {Z["button_height"]}px;
    max-height: {Z["button_height"]}px; }}
QPushButton#engelIkincil:disabled {{ color: {C["disabled_text"]}; }}
QPushButton#engelIkincil[hal="karar"]:hover {{ background: {C["bg_hover"]}; }}
QPushButton#engelIkincil[hal="karar"]:pressed {{ background: {C["fill_pressed"]}; }}
QPushButton#engelIkincil[hal="onay"] {{ background: {C["fill"]}; border: 1px solid {C["ink"]}; }}
QPushButton#engelIkincil[hal="onay"]:hover {{ background: {C["fill_hover"]}; }}
QPushButton#engelIkincil[hal="onay"]:pressed {{ background: {C["fill_pressed"]}; }}
"""

METINLER = {
    "sayim": ("Bir nefeslik ara",
              "Engel ders boyunca seni korumak için var. Halka boşalınca istersen bu ders için kapatabilirsin.",
              "Bu ders için engeli kapat"),
    "karar": ("Karar senin", "Kapatırsan engel bu ders bitince kendiliğinden geri gelir.", "Bu ders için engeli kapat"),
    "onay": ("Engel bu ders için kapansın mı?", None, "Evet, bu ders için kapat"),
}


class KapatmaPenceresi(QDialog):
    """Hal 'sayim' (2a) -> 'karar' (2b) -> 'onay' (2c). Vazgec her halde birincil, varsayilan ve odakta."""
    GENISLIK = 380
    CIFT_TIK_SN = 0.3

    def __init__(self, sunucu, parent=None, sure_ms=None):
        super().__init__(parent)
        self.sunucu = sunucu
        self.hal = None
        self._sonuclandi = False
        self._onay_zamani = 0.0
        self.setObjectName("engelKapatPenceresi")
        self.setWindowTitle("Site engeli")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(self.GENISLIK)
        self.setStyleSheet(_PENCERE_QSS)
        sure_ms =int(sure_ms if sure_ms is not None else getattr(sunucu, "BEKLEME_SN", 30) * 1000)

        v = QVBoxLayout(self)
        v.setContentsMargins(S["lg"], S["lg"], S["lg"], S["lg"])
        v.setSpacing(0)
        v.addSpacing(S["xxs"])
        self.halka = GeriSayimHalkasi(sure_ms)
        v.addWidget(self.halka, 0, Qt.AlignHCenter)
        v.addSpacing(S["md"])
        self.lbl_baslik = duz_yap(QLabel())
        self.lbl_baslik.setObjectName("engelBaslik")
        self.lbl_baslik.setAlignment(Qt.AlignCenter)
        self.lbl_baslik.setWordWrap(True)
        v.addWidget(self.lbl_baslik)
        v.addSpacing(6)
        self.lbl_metin = duz_yap(QLabel())
        self.lbl_metin.setObjectName("engelMetin")
        self.lbl_metin.setAlignment(Qt.AlignCenter)
        self.lbl_metin.setWordWrap(True)
        v.addWidget(self.lbl_metin)
        v.addSpacing(S["md"] + S["xxs"])
        self.btn_vazgec = QPushButton("Vazgeç, derse dönüyorum")
        self.btn_vazgec.setObjectName("engelVazgec")
        self.btn_vazgec.setCursor(Qt.PointingHandCursor)
        self.btn_vazgec.setAutoDefault(True)
        self.btn_vazgec.setDefault(True)
        self.btn_vazgec.clicked.connect(self.reject)
        v.addWidget(self.btn_vazgec)
        v.addSpacing(S["xs"])
        self.btn_ikincil = QPushButton()
        self.btn_ikincil.setObjectName("engelIkincil")
        self.btn_ikincil.setAutoDefault(False)
        self.btn_ikincil.setDefault(False)
        self.btn_ikincil.clicked.connect(self._ikincil)
        v.addWidget(self.btn_ikincil)

        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(sure_ms)
        self.anim.setEndValue(0)
        self.anim.setDuration(sure_ms)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(lambda d: self.halka.set_kalan(d))
        self.anim.finished.connect(self._sayim_bitti)

        _guvenli(sunucu.kapatma_iptal)               # her acilis 30'dan baslar
        _guvenli(sunucu.kapatma_baslat)
        _dinle(sunucu, self._durum_degisti)
        self._hal_uygula("sayim")
        self.anim.start()
        self.btn_vazgec.setFocus()

    # ---- haller
    def _hal_uygula(self, hal):
        self.hal = hal
        baslik, metin, dugme = METINLER[hal]
        if hal == "onay":
            bitis = (_guvenli(self.sunucu.rozet_durumu, {}) or {}).get("bitis")
            ders = _ders_adi(self.sunucu)
            metin = (f"{ders} bitince ({bitis}) engel" if bitis else f"{ders} bitince engel") + \
                " kendiliğinden yeniden açılır. Sayacın aynen sürer."
        self.lbl_baslik.setText(baslik)
        self.lbl_metin.setText(metin)
        self.btn_ikincil.setText(dugme)
        self.btn_ikincil.setEnabled(hal != "sayim")
        self.btn_ikincil.setCursor(Qt.ArrowCursor if hal == "sayim" else Qt.PointingHandCursor)
        self.btn_ikincil.setProperty("hal", hal)
        _yeniden_bicimle(self.btn_ikincil)
        self.adjustSize()

    def _sayim_bitti(self):
        if self.hal == "sayim":
            self.halka.set_kalan(0)
            self._hal_uygula("karar")                # odak tasinmaz (Vazgec'te kalir)

    def _ikincil(self):
        if self.hal == "karar":
            self._hal_uygula("onay")
            self._onay_zamani = time.monotonic()
            self.btn_vazgec.setFocus()               # yanlislikla cift tiklamayla onay olmasin
        elif self.hal == "onay":
            if time.monotonic() - self._onay_zamani < self.CIFT_TIK_SN:
                return
            self._onayla()

    def _onayla(self):
        self._sonuclandi = True
        ok = bool(_guvenli(self.sunucu.kapatma_onayla, False))
        if ok:
            self.accept()
        else:                                        # basarisiz: pencere kapanir, rozet sorun haline gecer
            self.reject()

    def _durum_degisti(self):
        """Pencere acikken ders biter/durdurulursa kendiliginden kapanir (bildirim yok)."""
        if not self._sonuclandi and self.isVisible() and not _guvenli(self.sunucu.kapatma_mumkun, True):
            self.reject()

    def done(self, r):
        self.anim.stop()
        _birak(self.sunucu, self._durum_degisti)
        if r != QDialog.Accepted:
            _guvenli(self.sunucu.kapatma_iptal)
        _ACIK_PENCERELER.pop(id(self.sunucu), None)
        super().done(r)


_ACIK_PENCERELER = {}


def acik_pencere(sunucu):
    """Bu sunucu icin acik kapatma penceresi (yoksa None). done() olmadan silinmis pencerenin kaydi atilir."""
    p = _ACIK_PENCERELER.get(id(sunucu))
    if p is not None and not shiboken6.isValid(p):
        _ACIK_PENCERELER.pop(id(sunucu), None)
        return None
    return p


def kapatma_penceresi_ac(sunucu, ebeveyn=None):
    """'Bu ders için engeli kapat…' penceresini acar (zaten aciksa one getirir). Engel kapaliysa hic acilmaz."""
    p = acik_pencere(sunucu)
    if p is not None:
        p.raise_()
        p.activateWindow()
        return None
    if not _guvenli(sunucu.kapatma_mumkun, False):
        return None
    pencere = ebeveyn.window() if ebeveyn is not None else None
    p = KapatmaPenceresi(sunucu, pencere)
    p.setAttribute(Qt.WA_DeleteOnClose)
    _ACIK_PENCERELER[id(sunucu)] = p
    p.destroyed.connect(lambda *_, k=id(sunucu): _ACIK_PENCERELER.pop(k, None))
    p.show()
    return None


def pencereleri_kapat():
    """Eklenti kaldirilirken: acik kapatma pencereleri sessizce kapanir."""
    for p in list(_ACIK_PENCERELER.values()):
        try:
            p.reject()
        except RuntimeError:
            pass
    _ACIK_PENCERELER.clear()


# ================================================================================= Ayarlar'a gecis
def ayarlara_git(oge, anahtar=AYAR_ANAHTARI):
    """Ayarlar sayfasini acar ve site engeli bolumune kaydirir. Donus: sayfa acildi mi."""
    pencere = oge.window() if oge is not None else None
    pages = getattr(pencere, "pages", None) or {}
    if AYARLAR_SAYFASI not in pages or getattr(pencere, "sidebar", None) is None:
        return False
    pencere.sidebar.setCurrentRow(list(pages).index(AYARLAR_SAYFASI))
    bolume_git = getattr(pages[AYARLAR_SAYFASI], "bolume_git", None)
    if callable(bolume_git) and bolume_git(anahtar):  # kategorili Ayarlar: Odak korumasi acilir + bolume kaydirilir
        return True
    bolum = (getattr(pages[AYARLAR_SAYFASI], "bolumler", None) or {}).get(anahtar)
    if bolum is not None:
        QTimer.singleShot(0, lambda: _bolume_kaydir(bolum))
    return True


def _bolume_kaydir(bolum):
    try:
        alan = bolum.parentWidget()
        while alan is not None and not isinstance(alan, QScrollArea):
            alan = alan.parentWidget()
        if alan is None or alan.widget() is None:
            return
        y = bolum.mapTo(alan.widget(), QPoint(0, 0)).y()
        alan.verticalScrollBar().setValue(max(0, y - 40))      # bolum basligi da gorunsun
    except RuntimeError:
        pass
