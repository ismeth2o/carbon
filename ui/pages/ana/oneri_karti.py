"""Ana ekran onerisi (P6): ders secicinin altinda "Öneri: Kimya · 20 dk" (tikla = baslat) + "Başka"; gerekce ipucunda.

Sinyal: baslat_istendi(ders_id, sure_dk). Kayit: ana/cekirdek_yuvalar (YuvaKaydi yer="ders_alti").
Koc onerileri (2026-12-03): `calisma` (CalismaVerisiServisi) verilirse N gundur (varsayilan 3) calisilmayan ders once
onerilir: ayni satir bicimi, 20 dk, nazik gerekce ipucunda ("Kimya için 3 gündür oturum yok ..."). Bugun o derste
zaten 20 dk calisildiysa ya da "Başka" ile gecildiyse normal denge onerisine donulur.
"""
import logging
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from services.denge_servisi import DengeServisi
from ui.pages.ana.ana_gorunum import tr_title
from ui.tokens import SPACING
from ui.duz_metin import duz_yap, ipucu_metni

_log = logging.getLogger("derstakip.ui.pages.ana.oneri_karti")


ONCE_BITIR_IPUCU = "Önce mevcut oturumu bitir"


class OneriKarti(QFrame):
    """Ders secicinin altinda tek satir ikincil metin: [Öneri: Kimya · 20 dk] [Başka]. Ayri serit/kart degil.
    Oneri metnine tiklamak = o dersle baslat (baslat_istendi); gerekce ipucunda. Oneri yoksa ya da oturum surerken gizli."""
    baslat_istendi = Signal(int, int)           # ders_id, sure_dk

    def __init__(self, denge, parent=None, calisma=None):
        super().__init__(parent)
        self.setObjectName("oneriKart")          # QSS ui/theme.py icinde (zeminsiz, kenarsiz)
        self.denge = denge
        self.calisma = calisma
        self._oneri = None
        self._haric = []
        self._oturum_suruyor = False

        k = QHBoxLayout(self)
        k.setContentsMargins(0, 0, 0, 0)
        k.setSpacing(SPACING["xxs"])

        # Tiklanabilir oneri metni: Başlat islevini tasir (eski adla btn_baslat; baslik ayni ogeyi gosterir)
        self.btn_baslat = QPushButton()
        self.btn_baslat.setObjectName("oneriSatiri")
        self.btn_baslat.setCursor(Qt.PointingHandCursor)
        self.btn_baslat.setFlat(True)
        self.btn_baslat.clicked.connect(self._baslat)
        self.baslik = self.btn_baslat
        self.gerekce = duz_yap(QLabel())                              # metin korunur; gorunur satir yerine ipucunda
        self.gerekce.setObjectName("odakIpucu")
        self.gerekce.setVisible(False)
        self.baska = QPushButton("Başka")
        self.baska.setObjectName("oneriBaska")
        self.baska.setToolTip("Başka bir ders öner")
        self.baska.setCursor(Qt.PointingHandCursor)
        self.baska.setFlat(True)
        self.baska.clicked.connect(self.baska_oner)
        k.addWidget(self.btn_baslat, 0, Qt.AlignVCenter)
        k.addWidget(self.baska, 0, Qt.AlignVCenter)
        self.yenile()

    def _gorunurluk(self):
        self.setVisible(self._oneri is not None and not self._oturum_suruyor)

    def _ipucu(self):
        if self._oturum_suruyor:
            return ONCE_BITIR_IPUCU
        if self._oneri is None:
            return ""
        return f"{self._oneri['gerekce']}\nTıkla: bu dersi seçip başlat"

    def yenile(self, haric=None):
        """Oneriyi yeniden hesaplar; oneri yoksa satir gizlenir (yer kaplamaz)."""
        if haric is not None:
            self._haric = list(haric)
        try:
            self._oneri = self._ihmal_onerisi() or self.denge.oneri(None, haric=self._haric)
        except Exception as e:
            _log.warning(f"[OneriKarti] hesaplanamadi: {e}")
            self._oneri = None
        o = self._oneri
        self._gorunurluk()
        if o is None:
            return
        self.btn_baslat.setText(f"Öneri: {tr_title(o['ad'])} · {o['sure_dk']} dk")
        self.gerekce.setText(o["gerekce"])
        self.btn_baslat.setToolTip(ipucu_metni(self._ipucu()))
        self.setToolTip("")
        self.baska.setVisible(True)

    def _ihmal_onerisi(self):
        """N gundur calisilmayan ders (varsa) denge onerisi bicimine cevrilir; yoksa None."""
        if self.calisma is None:
            return None
        try:
            o = self.calisma.ihmal_onerisi(haric=self._haric)
            if o is None:
                return None
            if self.denge.bugun_dk(None).get(o["ders_id"], 0) >= o["sure_dk"]:
                return None
        except Exception as e:                  # noqa: BLE001 - hatirlatma yoksa normal oneri
            _log.warning(f"[OneriKarti] ihmal hatirlatmasi: {e}")
            return None
        return {"ders_id": o["ders_id"], "ad": o["ad"], "renk": None, "sure_dk": o["sure_dk"],
                "gerceklesen_yuzde": None, "gerekce": o["metin"], "ihmal": True}

    def baska_oner(self):
        if self._oneri is None:
            return
        self._haric.append(self._oneri["ders_id"])
        onceki = self._oneri
        self.yenile()
        if self._oneri is None:                  # baska aday kalmadi: basa don
            self._haric = []
            self.yenile()
            if self._oneri is None:
                self._oneri = onceki

    def oneri(self):
        return self._oneri

    def oturum_surerken(self, surer):
        """Oturum (calisma/duraklama/mola/ihtiyac/asim) surerken satir gizli ve Baslat pasif: calisan oturum
        sessizce kapanmasin."""
        self._oturum_suruyor = bool(surer)
        self.btn_baslat.setEnabled(not self._oturum_suruyor)
        self.btn_baslat.setToolTip(ipucu_metni(self._ipucu()))
        self._gorunurluk()

    def _baslat(self):
        if self._oneri and not self._oturum_suruyor:
            self.baslat_istendi.emit(int(self._oneri["ders_id"]), int(self._oneri["sure_dk"]))


def fabrika(sayfa):
    """UST_YUVA fabrikasi: sayfa.services uzerinden kurar (servis yoksa kart eklenmez)."""
    servisler = getattr(sayfa, "services", None)
    if servisler is None:
        return None
    calisma = None
    try:
        from services.calisma_verisi_servisi import CalismaVerisiServisi
        calisma = CalismaVerisiServisi.servislerden(servisler)
    except Exception as e:                      # noqa: BLE001 - hatirlatma olmadan da kart calisir
        _log.warning(f"[OneriKarti] calisma verisi: {e}")
    return OneriKarti(DengeServisi.servislerden(servisler), calisma=calisma)
