"""Site engeli ayar bolumu: kullanici eylemleri (ac/kapa, ekle, sil, grup islemleri, kurulum, kapatma)."""
import logging

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from .gorunum_ortak import BEKLEYEN, IPUCU_NORMAL, IPUCU_DERS, KUR_MESAJ, GRUP_SILINDI, MESAJ_SN

_log = logging.getLogger("derstakip.eklenti.site_engeli")


class BolumEylemleri:
    """SiteAyarBolumu'ne karistirilir: eylemler."""

    # ---- mesajlar
    def _ipucu_yaz(self):
        if self._mesaj_metni:
            metin = self._mesaj_metni
        elif self._ozellik_kapandi_engel_suruyor():
            metin = BEKLEYEN                         # kalici: ozellik kapandi ama engel ders sonuna dek surer
        else:
            metin = IPUCU_DERS if self._ders_suruyor() else IPUCU_NORMAL
        self.lbl_ipucu.setText(metin)

    def _mesaj(self, metin):
        """Bilgi mesaji alt satirin ipucu yerinde 4 sn gorunur."""
        self._mesaj_metni = metin or ""
        self._ipucu_yaz()
        if metin:
            self._mesaj_zaman.start(MESAJ_SN * 1000)

    def _hata(self, metin):
        self.lbl_hata.setText(metin or "")
        self.lbl_hata.setVisible(bool(metin))
        if metin:
            self._hata_zaman.start(MESAJ_SN * 1000)

    # ---- eylemler
    def _acik(self, a):
        self.sunucu.acik_ayarla(a)
        self._mesaj("")                              # ders surerken kapatildiysa ipucu kalici bekleme notunu gosterir
        self.yenile()

    def _cihaz(self, kimlik, cihaz, acik):
        not_ = self.sunucu.cihaz_ayarla(kimlik, cihaz, acik)
        self.yenile()
        self._mesaj(not_ or "")                      # yalniz bu degisikligin notu (artiran degisiklikte not yok)

    def _sil(self, kimlik):
        self.sunucu.sil(kimlik)
        self.yenile()
        self._mesaj(self.sunucu.bilgi_notu())

    def _hazir(self):
        n = self.sunucu.hazirlari_geri_yukle()
        self.yenile()
        if n:
            self._mesaj(f"{n} hazır grup geri eklendi.")
        elif self.sunucu.liste_dolu():
            self._mesaj("Liste dolu; bir site çıkarıp yeniden deneyebilirsin.")
        else:
            self._mesaj("Hazır grupların hepsi zaten listede.")

    def _ekle(self):
        metin = self.txt_site.text().strip()
        if not metin:
            self.txt_site.setFocus()
            return
        ok, mesaj = self.sunucu.ekle_tek(metin)
        if not ok:
            self._hata(mesaj)
            return
        self._hata("")
        self.txt_site.clear()
        self.yenile()
        self._mesaj(mesaj)

    def _grup_hatasi(self, metin):
        self.lbl_grup_hata.setText(metin or "")
        self.lbl_grup_hata.setVisible(bool(metin))
        if metin:
            self._hata_zaman.start(MESAJ_SN * 1000)

    def _grup_olustur(self):
        ad = self.txt_grup.text().strip()
        if not ad:
            self.txt_grup.setFocus()
            return
        ok, sonuc = self.sunucu.grup_olustur(ad)
        if not ok:
            self._grup_hatasi(sonuc)
            return
        self._grup_hatasi("")
        self.txt_grup.clear()
        self.yenile()
        if sonuc in self._grup_satirlari:            # yeni grup duzenleme alani acik gelsin (site eklemek icin)
            self._grup_satirlari[sonuc].duzen_ac(True)

    def _grup_adlandir(self, kimlik, ad):
        ok, mesaj = self.sunucu.grup_yeniden_adlandir(kimlik, ad)
        w = self._grup_satirlari.get(kimlik)
        if w is not None:
            w.hata("" if ok else mesaj)
        if ok:
            if w is not None:
                w.txt_ad.clearFocus()
            self.yenile()

    def _grup_sil(self, kimlik):
        if self.sunucu.grup_sil(kimlik):
            self.yenile()
            self._mesaj(GRUP_SILINDI)

    def _gruba_ekle(self, grup, site):
        self.sunucu.gruba_ekle(grup, site)
        self.yenile()

    def _gruptan_cikar(self, site):
        self.sunucu.gruptan_cikar(site)
        self.yenile()

    def _grup_engel(self, grup, aktif):
        not_ = self.sunucu.grup_engel_ayarla(grup, aktif)
        self.yenile()
        self._mesaj(not_ or "")

    def _grup_cihaz(self, grup, cihaz, acik):
        not_ = self.sunucu.grup_cihaz_ayarla(grup, cihaz, acik)
        self.yenile()
        self._mesaj(not_ or "")

    def kurulum_ac(self):
        """Yardimci kendiliginden kurulmaz (yonetici izni gerekir): klasorunu acar, nasil kurulacagini yazar."""
        from pathlib import Path
        klasor = Path(__file__).resolve().parent / "yardimci"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(klasor)))
        self._mesaj(KUR_MESAJ)

    def kapatma_ac(self):
        try:
            from .gorunum_ders import kapatma_penceresi_ac
        except ImportError as e:
            _log.warning("kapatma penceresi yok: %s", e)
            self._mesaj("Kapatma penceresi şu an açılamadı.")
            return
        kapatma_penceresi_ac(self.sunucu, self)
