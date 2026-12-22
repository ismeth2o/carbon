"""Ana pencerenin gun sonu ve kapanis tarafi: kapanis izi, gunluk kapanis / yatis hatirlatmasi, tepsi, temizlik."""
import logging
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from core import olay_yolu as oy
from core.eklenti_yukleyici import koordinator_kaldir
from core import ayar_dogrulama as ad
from core.gun import gun_baslangic_saati
from ui.kenar_sayfalari import ANA_SAYFA
from ui.koc_kapisi import KOC_SAYFA_ADI

_log = logging.getLogger("derstakip.ui.main_window")

_ACIK = ("1", "true", "evet", "on", "acik")
KAPANIS_BALON_METNI = "Günü kapatma zamanı. Kısa günlük kartını açmak için buraya tıklayabilirsin."


def _ayar_acik(services, anahtar, varsayilan):
    try:
        v = services.settings.get(anahtar, "1" if varsayilan else "0")
    except Exception:
        return varsayilan
    return str(v).strip().lower() in _ACIK


class PencereKapanisi:
    def _kapanis_izi_kur(self):
        """Engel surerken kapanma (Cikis / Gorev Yoneticisi / cokme) sonraki acilista tek satirla gorunur (core/kapanis_izi)."""
        self.kapanis_izi = None
        try:
            from core.kapanis_izi import CANLI_ARALIK_MS, KapanisIzi, kapanis_metni
            self.kapanis_izi = KapanisIzi(self.services.db)
            kayit = self.kapanis_izi.acilis(self._suren_engeller())
            self._canli_zamani = QTimer(self)
            self._canli_zamani.setInterval(CANLI_ARALIK_MS)
            self._canli_zamani.timeout.connect(lambda: self._kapanis_izi_yaz("canli"))
            self._canli_zamani.start()
            if kayit is not None:               # tepsi app.main'de atanir: balon biraz sonra
                metin = kapanis_metni(kayit)
                QTimer.singleShot(4000, self, lambda: self._bilgi_balonu(metin))
        except Exception as e:
            _log.warning(f"[KapanisIzi] {e}")

    def _kapanis_izi_yaz(self, tur):
        iz = getattr(self, "kapanis_izi", None)
        if iz is None:
            return
        try:
            getattr(iz, tur)(self._suren_engeller())
        except Exception as e:
            _log.warning(f"[KapanisIzi] {e}")

    def yatis_kontrol(self, simdi=None):
        """Oturum (calisma/mola/asim) surerken yatis saati (general.yatis_saati, 00:30) ile mantiksal gun baslangici
        arasinda ise nazik bir bilgi balonu gosterir; oturum basina BIR kez (hak her yeni oturumun basinda ve oturum
        bittiginde yenilenir).
        general.yatis_hatirlatma kapaliysa gosterilmez. Donus: gosterildi mi."""
        try:
            if not _ayar_acik(self.services, "general.yatis_hatirlatma", True):
                return False
            if self._makine_modu() == "BOS":
                self._yatis_gosterildi = False
                return False
            if self._yatis_gosterildi:
                return False
            if simdi is None:
                simdi = self.services.clock.now()
            ayar = self.services.settings
            if not ad.yatis_penceresinde_mi(simdi, ayar.get("general.yatis_saati", ad.YATIS_VARSAYILAN),
                                            gun_baslangic_saati(ayar)):
                return False
            self._yatis_gosterildi = True
            self._bilgi_balonu(ad.YATIS_METNI)
            return True
        except Exception as e:
            _log.warning(f"[Yatis] {e}")
            return False

    def kapanis_kontrol(self, simdi=None):
        """23:30 (kapanis.saat) sonrasi, o gun calisma varsa ve gun kapanmadiysa kapanis kartini bir kez acar.
        Oturum/mola surerken acilmaz (bir sonraki dakika yeniden denenir). Donus: kartin sonucu ya da None."""
        try:
            if self._makine_modu() != "BOS":
                return None
            if QApplication.activeModalWidget() is not None:
                return None                     # baska bir modal pencere (oturum sonu vb.) acik: sonraki dakikaya ertelenir
            from services.kapanis_servisi import KapanisServisi
            if self._kapanis_servisi is None:
                self._kapanis_servisi = KapanisServisi.servislerden(self.services)
            kap = self._kapanis_servisi
            if not kap.hatirlatma_zamani_mi(simdi):
                # Hatirlatma penceresi gecti (gece yarisi, gun kapandi ya da karti gordu): ertelenmis balon bayragi
                # da biter. Yoksa tepsideki kullanici o gece pencereyi acmazsa bayrak sonsuza dek True kalir ve
                # sonraki gecelerin balonu hic gosterilmez.
                self._kapanis_balonu = False
                return None
            if self._pencere_gizli():
                # Tepside / simge durumunda: baska iste olan kullanicinin odagi calinmaz. Tek balon; kart pencere
                # acilinca (balona ya da tepsiye tiklayinca) gosterilir.
                if not getattr(self, "_kapanis_balonu", False):
                    self._kapanis_balonu = True
                    self._bilgi_balonu(KAPANIS_BALON_METNI)
                return None
            self._kapanis_balonu = False
            kap.hatirlatildi_isaretle()
            from ui.dialogs.kapanis_dialog import kapanis_al
            return kapanis_al(self, kap)
        except Exception as e:
            _log.warning(f"[Kapanis] {e}")
            return None

    def cikis_yap(self):
        """Gerçek çıkış (tepsi menüsü, Dosya > Çıkış): X'in tepsiye küçültme davranışı atlanır."""
        self._cikis_istendi = True
        self.close()
        QApplication.quit()

    def _tepsiye_kucult_mu(self):
        from ui.baslangic_ayarlari import kapatinca_tepsiye_mi
        t = self.tepsi
        return (not self._cikis_istendi and t is not None and t.kullanilabilir
                and kapatinca_tepsiye_mi(self.services.settings))

    def closeEvent(self, event):
        if self._tepsiye_kucult_mu():
            event.ignore()                      # engelleyici arka planda çalışmaya devam eder
            self.hide()
            self.tepsi.ilk_balon()
            return
        if self.mini is not None:
            self.mini.close()
        self._kapanis_temizligi()
        super().closeEvent(event)
        if self.tepsi is not None:              # tepsi modunda son pencere kapanınca uygulama kendiliğinden bitmez
            QApplication.quit()

    def _kapanis_temizligi(self):
        """Bir kez: uygulama_kapaniyor yayinlanir, bu pencerenin abonelikleri ve eklenti kayitlari geri alinir."""
        if self._kapandi:
            return
        self._kapandi = True
        self._bekleyen_notlari_kaydet()
        self._kapanis_izi_yaz("cikis")          # eklentiler kalkmadan: cikis anindaki engeller
        self.olay_yolu.yayinla(oy.UYGULAMA_KAPANIYOR, {})
        for olay, fn in getattr(self, "_abonelikler", ()):
            self.olay_yolu.abonelikten_cik(olay, fn)
        self.kilit_koordinatoru.kes()
        koordinator_kaldir(self.kilit_koordinatoru)
        for t in (getattr(self, "_hedef_zamani", None), getattr(self, "_kapanis_zamani", None),
                  getattr(self, "_yatis_zamani", None), getattr(self, "_canli_zamani", None),
                  getattr(self, "_odak_zamani", None)):
            if t is not None:
                t.stop()
        ana = getattr(self, "pages", {}).get(ANA_SAYFA)
        if ana is not None and hasattr(ana, "zamanlayicilari_durdur"):
            ana.zamanlayicilari_durdur()        # yigindaki sayfanin kendi closeEvent'i uretimde cagrilmaz
        for ad_ in ("odak_baslangici", "mola_bildirimi", "masaya_oturdum"):
            if getattr(self, ad_, None) is not None:
                try:
                    getattr(self, ad_).durdur()
                except Exception as e:
                    _log.warning(f"[Kapanis] {ad_}: {e}")
        koc = getattr(self, "pages", {}).get(KOC_SAYFA_ADI)
        if koc is not None and hasattr(koc, "kapat"):   # calisan Koç istegi iptal edilip beklenir (QThread yikimi)
            try:
                koc.kapat()
            except Exception as e:
                _log.warning(f"[Koç] kapanışta durdurulamadı: {e}")
        try:                                    # eklenti temizligi (site engeli birak dahil) Koç beklemesinden ONCE:
            self.eklentiler.kaldir_hepsi()      # bitmeyen bir Koç isi temizligi geciktirmez ya da engellemez
        except Exception as e:                  # noqa: BLE001
            _log.warning(f"[Kapanis] eklentiler kaldırılamadı: {e}")
        modul = sys.modules.get("eklentiler.koc.is_parcacigi")
        if modul is not None:                   # 1,5 sn'de bitmeyip sahipsiz kalan Koç isleri iptal edilip beklenir
            try:
                kalan = modul.sahipsizleri_bekle()
                if kalan:
                    _log.warning(f"[Koç] çıkışta {kalan} iş bitmedi; süreç sonunda kapanacak")
            except Exception as e:              # noqa: BLE001
                _log.warning(f"[Koç] sahipsiz işler beklenemedi: {e}")

    def _bekleyen_notlari_kaydet(self):
        for sayfa in getattr(self, "pages", {}).values():
            if hasattr(sayfa, "kapanista_kaydet"):
                try:
                    sayfa.kapanista_kaydet()
                except Exception:               # noqa: BLE001
                    _log.exception("[Kapanis] bekleyen notlar kaydedilemedi")

    def oturum_kapanisi_hazirla(self, *_):
        """Windows oturumu kapanirken / bilgisayar kapanirken (QGuiApplication.commitDataRequest): pencere tepsiye
        gizli olsa da son canli an ve kapanis izi ("cikis") hemen yazilir. Geri alinamaz bir sey yapilmaz: kapanis
        baska bir uygulama yuzunden iptal edilirse uygulama oldugu gibi surer (kapanis izi 60 sn'de canliya doner).
        Asil temizlik aboutToQuit ile _kapanis_temizligi'ndedir."""
        ana = getattr(self, "pages", {}).get(ANA_SAYFA)
        if ana is not None and hasattr(ana, "kapanis_kaydi"):
            try:
                ana.kapanis_kaydi()
            except Exception as e:              # noqa: BLE001
                _log.warning(f"[Kapanis] son an yazilamadi: {e}")
        self._bekleyen_notlari_kaydet()
        if not self._kapandi:
            self._kapanis_izi_yaz("cikis")
