"""Saatli engel: bekleyen gevsetme rozeti + gunluk acil hak (Qt; Asama 3, fikir 2). Tum kararlar takvim.TakvimSunucusu'nda
(Qt'siz); bu dosya yalniz gosterir. gorunum_takvim.TakvimAlani yalniz BekleyenSatiri / AcilHakAlani'ni kurar ve yenile()'de
gunceller. Renk/olcu yalniz ui/tokens.py'den. Durum yalniz renkle verilmez (simge + metin); kirmizi yok.
"""
import logging

from PySide6.QtCore import QEasingCurve, Qt, QTimer, QVariantAnimation
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.tokens import COLORS as C, DURUM_ASIM, DURUM_CALISMA, FONTS as F, RADIUS as R, SIZES as Z, SPACING as S
from ui.duz_metin import duz_yap

from . import takvim as tk

_log = logging.getLogger("derstakip.eklenti.site_engeli")
HEMEN_MS = 6000

_QSS = f"""
QLabel#acilRozetAmber {{ font-size: {F["size_hint"]}px; font-weight: {F["weight_semibold"]}; color: {C["ink"]};
    border: 1px solid {DURUM_ASIM}; border-radius: {R["btn_sm"]}px; padding: 1px 8px; background: {C["amber_zemin"]}; }}
QLabel#acilRozetYesil {{ font-size: {F["size_hint"]}px; font-weight: {F["weight_semibold"]}; color: {C["dolgu_yazi"]};
    border: 1px solid {DURUM_CALISMA}; border-radius: {R["btn_sm"]}px; padding: 1px 8px; background: {DURUM_CALISMA}; }}
QLabel#acilGri {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; background: {C["serit"]};
    border-radius: {R["btn_sm"]}px; padding: 6px 10px; }}
QLabel#acilIpucu {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
QPushButton#acilDugme {{ min-height: {Z["button_height"]}px; max-height: {Z["button_height"]}px;
    border-radius: {R["btn"]}px; padding: 0 14px; font-size: {F["size_label"]}px; }}
QPushButton#acilDugme:disabled {{ color: {C["disabled_text"]}; background: {C["disabled_bg"]}; }}
"""


def _etiket(metin, ad):
    e = duz_yap(QLabel(metin))
    e.setObjectName(ad)
    e.setWordWrap(ad in ("acilGri", "acilIpucu"))
    return e


class BekleyenSatiri(QWidget):
    """Amber rozet "! Yarın 00:00'da geçerli" + aciklama + Vazgec (bekleyen gevsetme varken); yazimdan sonra kisa sure
    yesil "✓ Hemen geçerli" rozeti (sikilastirma)."""

    def __init__(self, sunucu, degisti=None, parent=None):
        super().__init__(parent)
        self.sunucu = sunucu
        self._degisti = degisti or (lambda: None)
        self.setStyleSheet(_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(S["xxs"])
        ust = QHBoxLayout()
        ust.setSpacing(S["xs"])
        self.lbl_rozet = _etiket("", "acilRozetAmber")
        self.lbl_hemen = _etiket("✓ " + tk.ROZET_HEMEN, "acilRozetYesil")
        self.btn_vazgec = QPushButton(tk.VAZGEC)
        self.btn_vazgec.setObjectName("siteKucuk")
        self.btn_vazgec.setAccessibleName("Bekleyen değişiklikten vazgeç")
        self.btn_vazgec.setToolTip("Engel saatleri olduğu gibi kalır.")
        self.btn_vazgec.clicked.connect(self._vazgec)
        ust.addWidget(self.lbl_rozet)
        ust.addWidget(self.lbl_hemen)
        ust.addStretch(1)
        ust.addWidget(self.btn_vazgec, 0, Qt.AlignRight)
        v.addLayout(ust)
        self.lbl_aciklama = _etiket("", "acilIpucu")
        v.addWidget(self.lbl_aciklama)
        self._hemen_zaman = QTimer(self)
        self._hemen_zaman.setSingleShot(True)
        self._hemen_zaman.timeout.connect(self.yenile)
        self._hemen_goster = False               # ilk yenile() ebeveyn kurunca (TakvimAlani.yenile): ust pencere acilmasin

    def yazildi(self):
        """TakvimAlani basarili yazimdan sonra cagirir: sikilastiran yazimda yesil rozet kisa sure gorunur."""
        r = self.sunucu.son_rozet()
        self._hemen_goster = r is not None and r[1] == "hemen"
        if self._hemen_goster:
            self._hemen_zaman.start(HEMEN_MS)
        self.yenile()

    def _vazgec(self):
        ok, _mesaj = self.sunucu.vazgec()
        if ok:
            self._hemen_goster = False
            self._degisti()
        self.yenile()

    def yenile(self):
        try:
            b = self.sunucu.bekleyen_rozet()
        except Exception as e:                       # noqa: BLE001
            _log.warning("bekleyen değişiklik okunamadı: %s", e)
            b = None
        hemen = self._hemen_goster and self._hemen_zaman.isActive() and b is None
        self.lbl_rozet.setText("! " + b["rozet"] if b else "")
        self.lbl_rozet.setVisible(b is not None)
        self.btn_vazgec.setVisible(b is not None)
        self.lbl_aciklama.setText(b["aciklama"] if b else "")
        self.lbl_aciklama.setVisible(b is not None)
        self.lbl_hemen.setVisible(hemen)
        self.setVisible(b is not None or hemen)


class AcilHakAlani(QWidget):
    """Gri "Bugün acil hakla durduruldu..." satiri + "Acil hak kullan (bugün 1 kaldı)" dugmesi + ipucu."""

    def __init__(self, sunucu, degisti=None, parent=None):
        super().__init__(parent)
        self.sunucu = sunucu
        self._degisti = degisti or (lambda: None)
        self.setStyleSheet(_QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, S["xs"], 0, 0)
        v.setSpacing(S["xxs"])
        self.lbl_gri = _etiket("", "acilGri")
        v.addWidget(self.lbl_gri)
        h = QHBoxLayout()
        self.btn = QPushButton()
        self.btn.setObjectName("acilDugme")
        self.btn.clicked.connect(self._ac)
        h.addWidget(self.btn)
        h.addStretch(1)
        v.addLayout(h)
        self.lbl_ipucu = _etiket("", "acilIpucu")
        v.addWidget(self.lbl_ipucu)
        self._son = None                         # ilk yenile() ebeveyn kurunca (TakvimAlani.yenile)

    def yenile(self):
        try:
            g = self.sunucu.acil_gosterim()
        except Exception as e:                       # noqa: BLE001
            _log.warning("acil hak durumu okunamadı: %s", e)
            g = {"gorunur": False}
        if g == self._son:
            return
        self._son = g
        self.setVisible(bool(g.get("gorunur")))
        if not g.get("gorunur"):
            return
        self.lbl_gri.setText(g["gri"])
        self.lbl_gri.setVisible(bool(g["gri"]))
        self.btn.setText(g["dugme"])
        self.btn.setAccessibleName(g["dugme"])
        self.btn.setEnabled(bool(g["etkin"]))
        self.btn.setCursor(Qt.PointingHandCursor if g["etkin"] else Qt.ArrowCursor)
        self.lbl_ipucu.setText(g["ipucu"])
        self.lbl_ipucu.setVisible(bool(g["ipucu"]))

    def _ac(self):
        p = AcilBeklemePenceresi(self.sunucu, self.window())
        p.setAttribute(Qt.WA_DeleteOnClose)
        p.finished.connect(lambda r: self._bitti("" if r == QDialog.Accepted else p.sonuc_mesaji))
        p.show()

    def _bitti(self, hata=""):
        self._son = None
        self.yenile()
        self._degisti()
        if hata and hata != tk.ACIL_BEKLE_HATA:       # hak kullanilamadi: pencere sessizce kapanmasin
            self.lbl_ipucu.setText(hata)
            self.lbl_ipucu.setVisible(True)


class AcilBeklemePenceresi(QDialog):
    """30 sn: bosalan halka, "Dürtü dalga gibi...", kalan hedef. "Vazgeç, engel kalsın" birincil ve odakta;
    "Engeli bugün kaldır" sure dolunca acilir (sunucu da monotonik saatle 30 sn'yi denetler)."""
    GENISLIK = 380

    def __init__(self, sunucu, parent=None, sure_ms=None):
        super().__init__(parent)
        from .gorunum_ders import _PENCERE_QSS, GeriSayimHalkasi
        self.sunucu = sunucu
        self.sonuc_mesaji = ""
        self.setObjectName("engelKapatPenceresi")
        self.setWindowTitle("Acil hak")
        self.setWindowModality(Qt.WindowModal)
        self.setFixedWidth(self.GENISLIK)
        self.setStyleSheet(_PENCERE_QSS)
        sure_ms = int(sure_ms if sure_ms is not None else tk.ACIL_BEKLEME_SN * 1000)
        v = QVBoxLayout(self)
        v.setContentsMargins(S["lg"], S["lg"], S["lg"], S["lg"])
        v.setSpacing(S["xs"])
        self.halka = GeriSayimHalkasi(sure_ms)
        v.addWidget(self.halka, 0, Qt.AlignHCenter)
        for metin, ad in ((tk.ACIL_BASLIK, "engelBaslik"), (tk.ACIL_DALGA, "engelMetin"),
                          (sunucu.kalan_hedef_metni(), "engelMetin"), (tk.ACIL_DONER, "engelMetin")):
            if not metin:
                continue
            e = duz_yap(QLabel(metin))
            e.setObjectName(ad)
            e.setAlignment(Qt.AlignCenter)
            e.setWordWrap(True)
            v.addWidget(e)
        v.addSpacing(S["xs"])
        self.btn_vazgec = QPushButton(tk.ACIL_VAZGEC)
        self.btn_vazgec.setObjectName("engelVazgec")
        self.btn_vazgec.setAutoDefault(True)
        self.btn_vazgec.setDefault(True)
        self.btn_vazgec.clicked.connect(self.reject)
        v.addWidget(self.btn_vazgec)
        self.btn_kaldir = QPushButton()
        self.btn_kaldir.setObjectName("engelIkincil")
        self.btn_kaldir.setAutoDefault(False)
        self.btn_kaldir.clicked.connect(self._kaldir)
        v.addWidget(self.btn_kaldir)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(sure_ms)
        self.anim.setEndValue(0)
        self.anim.setDuration(sure_ms)
        self.anim.setEasingCurve(QEasingCurve.Linear)
        self.anim.valueChanged.connect(self._kalan)
        self.anim.finished.connect(lambda: self._kalan(0))
        sunucu.acil_bekleme_baslat()
        self._kalan(sure_ms)
        self.anim.start()
        self.btn_vazgec.setFocus()

    def _kalan(self, ms):
        self.halka.set_kalan(ms)
        sn = self.halka.sayi()
        self.btn_kaldir.setEnabled(sn <= 0)
        self.btn_kaldir.setText(tk.ACIL_KALDIR if sn <= 0 else f"{tk.ACIL_KALDIR} ({sn} sn)")
        self.btn_kaldir.setProperty("hal", "onay" if sn <= 0 else "sayim")
        self.btn_kaldir.style().unpolish(self.btn_kaldir)
        self.btn_kaldir.style().polish(self.btn_kaldir)

    def _kaldir(self):
        ok, mesaj = self.sunucu.acil_onayla()
        self.sonuc_mesaji = mesaj
        if ok:
            self.accept()
        elif mesaj == tk.ACIL_BEKLE_HATA:
            if self.anim.state() != QVariantAnimation.State.Running:   # sunucu bekleme dolmadi diyor: yeniden say
                self.sunucu.acil_bekleme_baslat()
                self.anim.start()
        else:
            self.reject()

    def done(self, r):
        self.anim.stop()
        if r != QDialog.Accepted:
            self.sunucu.acil_iptal()
        super().done(r)
