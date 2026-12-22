"""Ayarlar > Site engeli > "Tarayıcı koruması n/m" alani (Qt; Asama 3 fikir 5, PC). Tum kararlar
tarayici_korumasi.py'de (Qt'siz, yalniz okur); bu dosya yalniz widget kurar. Denetim arka plan is parcaciginda yapilir,
sonuc QTimer ile yoklanir (ana is parcacigi kilitlenmez). Renk/olcu yalniz ui/tokens.py'den (gorunum.py stil sayfasi)."""
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.tokens import COLORS as C, DURUM_ASIM, DURUM_CALISMA, DURUM_YAZI, FONTS as F, SIZES as Z, SPACING as S

from . import tarayici_korumasi as tk

_log = logging.getLogger("derstakip.eklenti.site_engeli")
YOKLAMA_MS = 150
_RENK = {tk.TAMAM: DURUM_YAZI["calisma"], tk.EKSIK: DURUM_YAZI["asim"], tk.BILINMIYOR: C["text_secondary"]}


class _SatirWidget(QWidget):
    """✓ / ! / ? + metin (+ EKSIK ise "Düzelt": yol gosteren metni acar/kapar; hicbir sey degistirmez)."""

    def __init__(self, satir, parent=None):
        super().__init__(parent)
        from .gorunum import _etiket
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["xs"])
        self.lbl_isaret = QLabel(satir.isaret)
        self.lbl_isaret.setFixedWidth(16)
        self.lbl_isaret.setAlignment(Qt.AlignCenter)
        self.lbl_isaret.setStyleSheet(f"color: {_RENK[satir.durum]}; font-weight: {F['weight_semibold']};")
        self.lbl_isaret.setAccessibleName({tk.TAMAM: "Tamam", tk.EKSIK: "Eksik", tk.BILINMIYOR: "Bilinmiyor"}
                                          [satir.durum])
        h.addWidget(self.lbl_isaret, 0, Qt.AlignTop)
        self.lbl_metin = _etiket(satir.metin(), "siteSatirAd")
        self.lbl_metin.setWordWrap(True)
        h.addWidget(self.lbl_metin, 1)
        self.btn_duzelt = None
        self.lbl_duzelt = None
        if satir.duzelt:
            self.btn_duzelt = QPushButton("Düzelt")
            self.btn_duzelt.setObjectName("siteKucuk")
            self.btn_duzelt.setCheckable(True)
            self.btn_duzelt.setAccessibleName(f"{satir.ad} için nasıl düzeltilir")
            h.addWidget(self.btn_duzelt, 0, Qt.AlignTop)
            self.lbl_duzelt = _etiket(satir.duzelt, "siteIpucu")
            self.lbl_duzelt.setWordWrap(True)
            self.lbl_duzelt.setTextInteractionFlags(Qt.TextSelectableByMouse)   # chrome://... kopyalanabilsin
            self.lbl_duzelt.setContentsMargins(16 + S["xs"], 0, 0, 0)
            self.lbl_duzelt.hide()
            self.btn_duzelt.toggled.connect(self.lbl_duzelt.setVisible)
        v.addLayout(h)
        if self.lbl_duzelt is not None:
            v.addWidget(self.lbl_duzelt)


class TarayiciKorumasiAlani(QWidget):
    """Baslik "Tarayıcı koruması n/m" + kart: aciklama, satirlar, "Yeniden denetle"."""

    def __init__(self, okuyucu_f=None, parent=None):
        super().__init__(parent)
        from .gorunum import _etiket, _kart            # dongusel ice aktarma olmasin diye burada
        self._denetim = tk.ArkaPlanDenetim(okuyucu_f=okuyucu_f)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.lbl_baslik = _etiket(tk.BASLIK, "sectionTitle")
        v.addWidget(self.lbl_baslik)
        v.addSpacing(S["xs"])
        kart = _kart()
        k = QVBoxLayout(kart)
        k.setContentsMargins(S["md"], S["sm"], S["md"], S["sm"])
        k.setSpacing(S["xs"])
        aciklama = _etiket(tk.ACIKLAMA, "siteAciklama")
        aciklama.setWordWrap(True)
        k.addWidget(aciklama)
        self.satir_kutusu = QVBoxLayout()
        self.satir_kutusu.setSpacing(S["xs"])
        k.addLayout(self.satir_kutusu)
        alt = QHBoxLayout()
        alt.setSpacing(S["sm"])
        self.lbl_durum = _etiket(ad="siteIpucu")
        alt.addWidget(self.lbl_durum, 1)
        self.btn = QPushButton(tk.YENIDEN)
        self.btn.setObjectName("text")
        self.btn.setFixedHeight(Z["button_height_sm"])
        self.btn.clicked.connect(self.denetle)
        alt.addWidget(self.btn, 0, Qt.AlignRight)
        k.addLayout(alt)
        v.addWidget(kart)
        self._zaman = QTimer(self)
        self._zaman.setInterval(YOKLAMA_MS)
        self._zaman.timeout.connect(self._yokla)
        self.denetle()

    def denetle(self):
        try:
            self._denetim.baslat()
        except Exception as e:                       # noqa: BLE001 - denetim arayuzu bozmasin
            _log.warning("tarayici korumasi baslatilamadi: %s", e)
            return
        self.btn.setEnabled(False)
        self.lbl_durum.setText(tk.DENETLENIYOR)
        self._zaman.start()

    def _yokla(self):
        sonuc = self._denetim.sonuc()
        if sonuc is None:
            if self._denetim.suruyor():
                return
            sonuc = self._denetim.sonuc()            # iki okuma arasinda bitmis olabilir: sonucu kacirma
        if sonuc is None:
            if not self._denetim.suruyor():          # beklenmedik: is bitti ama sonuc yok
                self._zaman.stop()
                self.btn.setEnabled(True)
                self.lbl_durum.setText("")
            return
        self._zaman.stop()
        self.goster(sonuc)

    def goster(self, satirlar):
        while self.satir_kutusu.count():
            it = self.satir_kutusu.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        for s in satirlar:
            self.satir_kutusu.addWidget(_SatirWidget(s))
        self.lbl_baslik.setText(tk.baslik_metni(satirlar))
        self.lbl_durum.setText("")
        self.btn.setEnabled(True)
