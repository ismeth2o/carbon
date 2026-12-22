"""Ayarlar > Başlangıç bölümü: Windows açılışında başlat (registry durumunu okur/yazar) ve kapatınca arka planda devam et.

Registry erişimi `kayit` ile enjekte edilebilir (testlerde sahte); verilmezse gerçek HKCU\\...\\Run kullanılır.
"""
import logging

from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from core import otomatik_baslatma as ob
from ui.ayar_bolumleri import ayar_bolumu_kaydet
from ui.duz_metin import ipucu_ayarla

_log = logging.getLogger("derstakip.ui.baslangic_ayarlari")

_ACIK = ("1", "true", "evet", "on", "acik")


def acik_mi(ayarlar, anahtar, varsayilan):
    v = ayarlar.get(anahtar, None)
    if v is None:
        return varsayilan
    return str(v).strip().lower() in _ACIK


def kapatinca_tepsiye_mi(ayarlar):
    """Ayar yoksa varsayılan: otomatik başlatma açıksa True."""
    return acik_mi(ayarlar, "general.kapatinca_tepsiye", acik_mi(ayarlar, "general.otomatik_baslat", True))


class BaslangicBolumu(QWidget):
    def __init__(self, services, kayit=None):
        super().__init__()
        self.services = services
        self.kayit = kayit
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.chk_otomatik = QCheckBox("Windows açılışında başlat")
        self.chk_otomatik.setChecked(ob.etkin_mi(kayit))     # gerçek durum registry'den okunur
        self.chk_tepsi = QCheckBox("Kapatınca arka planda çalışmaya devam et")
        self.chk_tepsi.setChecked(kapatinca_tepsiye_mi(services.settings))
        self.lbl = QLabel("Tamamen kapatmak için tepsi simgesinden Çıkış'ı seç.")
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet("font-size: 12px;")
        for w in (self.chk_otomatik, self.chk_tepsi, self.lbl):
            v.addWidget(w)
        self._bilgi_metni = self.lbl.text()
        # Minimal: bilgi metni ipucunda; yalniz hata mesaji gorunur satir olur
        ipucu_ayarla(self.chk_tepsi, self._bilgi_metni)
        self.lbl.setVisible(False)

    def dogrula(self):
        return []

    def kaydet(self):
        """Ayarlar > Kaydet: Windows Run degeri yazilir/silinir; yalniz basariliysa otomatik_baslat ayari kaydedilir.
        Registry hatasinda ayar eski haliyle kalir ve hata metni bolumde gorunur. -> degisen anahtarlar."""
        degisen = []
        on = self.chk_otomatik.isChecked()
        kayit_tamam = True
        if on != ob.etkin_mi(self.kayit):
            try:
                if on:
                    ob.etkinlestir(self.kayit)
                else:
                    ob.devre_disi_birak(self.kayit)
            except Exception:
                kayit_tamam = False
                _log.exception("Windows otomatik başlatma ayarı değiştirilemedi")   # ayrinti yalniz kayda
                self.lbl.setText("Windows ayarı değiştirilemedi; ayrıntı kayıt dosyasında (kayitlar/carbon.log).")
                self.lbl.setVisible(True)
        if kayit_tamam:
            self.lbl.setText(self._bilgi_metni)
            self.lbl.setVisible(False)
        # Kayit defteri hatasi yalniz otomatik baslatmayi etkiler; tepsi ayari yine kaydedilir.
        ayarlar = [("general.kapatinca_tepsiye", self.chk_tepsi.isChecked())]
        if kayit_tamam:
            ayarlar.insert(0, ("general.otomatik_baslat", on))
        for anahtar, deger in ayarlar:
            if acik_mi(self.services.settings, anahtar, None) is not deger:
                degisen.append(anahtar)
            self.services.settings.set(anahtar, bool(deger))
        return degisen


ayar_bolumu_kaydet("baslangic", "Başlangıç", lambda services: BaslangicBolumu(services), sira=5)
