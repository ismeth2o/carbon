"""Ayarlar > Site engeli > "Saatli engel" alani (Qt). Tum kararlar takvim.TakvimSunucusu'nda; bu dosya yalniz widget
kurar ve sunucuyu cagirir. Renk/olcu yalniz ui/tokens.py'den (gorunum.py'nin stil sayfasi ve nesne adlari)."""
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QToolButton, QVBoxLayout, QWidget

from ui.tokens import SIZES as Z, SPACING as S

from . import takvim as tk

_log = logging.getLogger("derstakip.eklenti.site_engeli")
MESAJ_MS = 6000


class TakvimAlani(QWidget):
    """Baslik + kart: aciklama, durum satiri, saat satirlari (Kaldir), gun dugmeleri + iki saat + Ekle, mesaj."""

    def __init__(self, sunucu, degisti=None, parent=None):
        super().__init__(parent)
        from .gorunum import _etiket, _kart            # dongusel ice aktarma olmasin diye burada
        self.sunucu = sunucu
        self._degisti = degisti or (lambda: None)
        self._etiket = _etiket
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(_etiket(tk.BASLIK, "sectionTitle"))
        v.addSpacing(S["xs"])
        kart = _kart()
        k = QVBoxLayout(kart)
        k.setContentsMargins(S["md"], S["sm"], S["md"], S["sm"])
        k.setSpacing(S["xs"])
        aciklama = _etiket(tk.ACIKLAMA, "siteAciklama")
        aciklama.setWordWrap(True)
        k.addWidget(aciklama)
        self.lbl_durum = _etiket(ad="siteAd")
        self.lbl_durum.setWordWrap(True)
        k.addWidget(self.lbl_durum)
        self.satir_kutusu = QVBoxLayout()
        self.satir_kutusu.setSpacing(S["xs"])
        k.addLayout(self.satir_kutusu)
        self.lbl_bekleyen = _etiket(ad="siteDurumAmber")
        self.lbl_bekleyen.setWordWrap(True)
        k.addWidget(self.lbl_bekleyen)
        from .acil_hak import AcilHakAlani, BekleyenSatiri   # Asama 3: amber rozet + Vazgec, gunluk acil hak
        self.bekleyen_satiri = BekleyenSatiri(sunucu, degisti=self._yazildi)
        k.addWidget(self.bekleyen_satiri)
        self.acil_alani = AcilHakAlani(sunucu, degisti=self._yazildi)
        k.addWidget(self.acil_alani)

        gunler = QHBoxLayout()
        gunler.setSpacing(S["xs"])
        self.gun_dugmeleri = []
        for i, ad in enumerate(tk.GUN_KISA):
            b = QToolButton()
            b.setObjectName("cihazDugmesi")
            b.setText(ad)
            b.setCheckable(True)
            b.setChecked(i < 5)                      # varsayilan: hafta ici
            b.setFixedHeight(Z["button_height_sm"])
            b.setAccessibleName(tk.GUN_UZUN[i])
            gunler.addWidget(b)
            self.gun_dugmeleri.append(b)
        gunler.addStretch(1)
        k.addLayout(gunler)

        ekle = QHBoxLayout()
        ekle.setSpacing(S["xs"])
        self.txt_bas = QLineEdit("17:00")
        self.txt_bit = QLineEdit("19:00")
        for t, ad in ((self.txt_bas, "Başlangıç saati"), (self.txt_bit, "Bitiş saati")):
            t.setObjectName("siteGirdi")
            t.setInputMask("99:99")
            t.setMaximumWidth(90)
            t.setAccessibleName(ad)
            t.returnPressed.connect(self._ekle)
        self.btn_ekle = QPushButton("Saat ekle")
        self.btn_ekle.setObjectName("siteEkle")
        self.btn_ekle.clicked.connect(self._ekle)
        ekle.addWidget(self.txt_bas)
        ekle.addWidget(_etiket("–"))
        ekle.addWidget(self.txt_bit)
        ekle.addWidget(self.btn_ekle)
        ekle.addStretch(1)
        k.addLayout(ekle)
        self.lbl_mesaj = _etiket(ad="siteIpucu")
        self.lbl_mesaj.setWordWrap(True)
        self.lbl_mesaj.hide()
        k.addWidget(self.lbl_mesaj)
        v.addWidget(kart)
        self._mesaj_zaman = QTimer(self)
        self._mesaj_zaman.setSingleShot(True)
        self._mesaj_zaman.timeout.connect(lambda: self._mesaj(""))
        self._son = None
        self.yenile()

    def _mesaj(self, metin):
        self.lbl_mesaj.setText(metin)
        self.lbl_mesaj.setVisible(bool(metin))
        if metin:
            self._mesaj_zaman.start(MESAJ_MS)

    def _yazildi(self):
        self._son = None
        self.yenile()
        self._degisti()

    def _ekle(self):
        gunler = [i for i, b in enumerate(self.gun_dugmeleri) if b.isChecked()]
        ok, mesaj = self.sunucu.ekle(gunler, self.txt_bas.text(), self.txt_bit.text())
        self._mesaj(mesaj)
        if ok:
            self.bekleyen_satiri.yazildi()
            self._yazildi()

    def _kaldir(self, anahtar):
        ok, mesaj = self.sunucu.kaldir(anahtar)
        self._mesaj(mesaj)
        if ok:
            self.bekleyen_satiri.yazildi()
            self._yazildi()

    def yenile(self):
        try:
            satirlar = self.sunucu.satirlar()
            durum = self.sunucu.durum_metni()
            bekleyen = self.sunucu.bekleyen_metni()
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel okunamadı: %s", e)
            satirlar, durum, bekleyen = [], tk.HATA_METNI, ""
        self.bekleyen_satiri.yenile()
        self.acil_alani.yenile()
        iz = (repr(satirlar), durum, bekleyen)
        if iz == self._son:
            return
        self._son = iz
        self.lbl_durum.setText(durum)
        self.lbl_durum.setVisible(bool(durum))
        self.lbl_bekleyen.setText(bekleyen)
        self.lbl_bekleyen.setVisible(False)          # Asama 3: bekleyen_satiri (amber rozet + Vazgec) gosterir
        while self.satir_kutusu.count():
            oge = self.satir_kutusu.takeAt(0)
            w = oge.widget()
            if w is not None:
                w.deleteLater()
        if not satirlar:
            self.satir_kutusu.addWidget(self._etiket(tk.BOS_METIN, "siteBos"))
        for r in satirlar:
            satir = QWidget()
            h = QHBoxLayout(satir)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(S["xs"])
            h.addWidget(self._etiket(r["metin"], "siteSatirAd"), 1)
            b = QPushButton("Kaldır")
            b.setObjectName("siteKucuk")
            b.setToolTip("Kaldırmak yarından itibaren geçerli olur.")
            b.clicked.connect(lambda _c=False, a=r["anahtar"]: self._kaldir(a))
            h.addWidget(b, 0, Qt.AlignRight)
            self.satir_kutusu.addWidget(satir)
