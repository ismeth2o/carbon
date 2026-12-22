"""Site engeli ayar bolumu: durumdan kutucuk, satir, grup ve kartlarin tazelenmesi."""
import logging

from . import alanlar as al
from .gorunum_ortak import BEKLEYEN, KULLANILMIYOR, TEL_WIFI_ILETIYOR, kadar, _kart
from .gorunum_bilesenleri import GrupKutucugu, SiteSatiri, GrupSatiri

_log = logging.getLogger("derstakip.eklenti.site_engeli")


class BolumTazeleme:
    """SiteAyarBolumu'ne karistirilir: tazeleme."""

    # ---- veri
    def _ders_suruyor(self):
        try:
            return bool(self.sunucu.kapatma_dugmesi_gorunur())
        except Exception:                            # noqa: BLE001
            return False

    def _engel_devrede(self):
        """"Bu ders için engeli kapat…" yalniz engel gercekten devredeyken (sorun/kurulu degil/elle kapali degil)."""
        if not self._ders_suruyor():
            return False
        try:
            return (self.sunucu.rozet_durumu() or {}).get("tur") == "engelli"
        except Exception:                            # noqa: BLE001
            return False

    def _ozellik_kapandi_engel_suruyor(self):
        """Ders sirasinda 'Site engelini kullan' kapatildi: engel ders sonuna dek surer."""
        return not self.sunucu.acik() and self._ders_suruyor()

    def yenile(self):
        if getattr(self, "takvim_alani", None) is not None:
            try:
                self.takvim_alani.yenile()
            except RuntimeError:                     # silinmis widget
                pass
        try:
            satirlar = list(self.sunucu.grup_satirlari())
        except Exception as e:                       # noqa: BLE001
            _log.warning("site listesi okunamadi: %s", e)
            satirlar = []
        acik = bool(self.sunucu.acik())
        self.chk_acik.blockSignals(True)
        self.chk_acik.setChecked(acik)
        self.chk_acik.blockSignals(False)
        self.govde.setEnabled(acik)
        ders = self._ders_suruyor()
        self.kart_pc.setEnabled(acik or ders)
        hazirlar = [s for s in satirlar if s.get("hazir")]
        eklenen = [s for s in satirlar if not s.get("hazir")]
        self._kutucuklari_guncelle(hazirlar)
        self._satirlari_guncelle(eklenen)
        self._gruplari_guncelle(satirlar)
        eksik = set(al.HAZIR_GRUPLAR) - {s["kimlik"] for s in hazirlar if not s.get("silindi")}
        self.btn_kapat.setVisible(self._engel_devrede())
        self.btn_hazir.setVisible(acik and not ders and bool(eksik))
        self._ipucu_yaz()
        self._kartlari_guncelle()

    def _kutucuklari_guncelle(self, hazirlar):
        if [s["kimlik"] for s in hazirlar] != list(self._kutucuklar):
            for k in self._kutucuklar.values():
                self.izgara.removeWidget(k)
                k.deleteLater()
            self._kutucuklar = {s["kimlik"]: GrupKutucugu(s, self._cihaz) for s in hazirlar}
            self._izgarayi_diz()
        else:
            for s in hazirlar:
                self._kutucuklar[s["kimlik"]].ayarla(s)

    def _satirlari_guncelle(self, eklenen):
        if [s["kimlik"] for s in eklenen] != list(self._satirlar):
            while self.satir_kutusu.count():
                w = self.satir_kutusu.takeAt(0).widget()
                if w is not None:
                    w.deleteLater()
            self._satirlar = {}
            for i, s in enumerate(eklenen):
                if i:
                    ay = _kart("siteAyirac")
                    ay.setFixedHeight(1)
                    self.satir_kutusu.addWidget(ay)
                self._satirlar[s["kimlik"]] = SiteSatiri(s, self._cihaz, self._sil)
                self.satir_kutusu.addWidget(self._satirlar[s["kimlik"]])
            if eklenen:                              # son satir ile ekleme satiri arasi ayirac
                ay = _kart("siteAyirac")
                ay.setFixedHeight(1)
                self.satir_kutusu.addWidget(ay)
        else:
            for s in eklenen:
                self._satirlar[s["kimlik"]].ayarla(s)
        self.lbl_bos.setVisible(not eklenen)

    def _gruplari_guncelle(self, satirlar):
        f = getattr(self.sunucu, "gruplar", None)
        if f is None:
            return
        try:
            gruplar = list(f())
        except Exception as e:                       # noqa: BLE001
            _log.warning("gruplar okunamadi: %s", e)
            gruplar = []
        grup_adi = {k: g["ad"] for g in gruplar for k in g.get("siteler", [])}
        siteler = [s for s in satirlar if not s.get("silindi")]
        if [g["kimlik"] for g in gruplar] != list(self._grup_satirlari):
            acik = {k for k, w in self._grup_satirlari.items() if w.acik}
            while self.grup_kutusu.count():
                w = self.grup_kutusu.takeAt(0).widget()
                if w is not None:
                    w.deleteLater()
            self._grup_satirlari = {}
            for g in gruplar:
                w = GrupSatiri(g, self)
                self._grup_satirlari[g["kimlik"]] = w
                self.grup_kutusu.addWidget(w)
                ay = _kart("siteAyirac")             # her satirdan sonra (son satir ile yeni grup girdisi arasi da)
                ay.setFixedHeight(1)
                self.grup_kutusu.addWidget(ay)
            for k in acik & set(self._grup_satirlari):
                self._grup_satirlari[k].duzen_ac(True)
        for g in gruplar:
            secenek = [(s["kimlik"], s["ad"] + (f" ({grup_adi[s['kimlik']]})" if s["kimlik"] in grup_adi else ""))
                       for s in siteler if s["kimlik"] not in g.get("siteler", [])]
            self._grup_satirlari[g["kimlik"]].ayarla(g, secenek)

    def _tel_wifi_acik(self):
        dns = getattr(self.sunucu, "telefon_dns", None)
        try:
            return dns is not None and bool(dns.acik())
        except Exception:                            # noqa: BLE001
            return False

    def _kartlari_guncelle(self):
        acik = self.sunucu.acik()
        # Telefon Wi-Fi engeli (DNS sunucusu) ozellikten bagimsiz calisabilir: o surerken kart (ve onay kutusu) hep
        # tiklanabilir kalir, yoksa calisan sunucu gorunmez ve durdurulamaz olurdu.
        self.kart_telefon.setEnabled(bool(acik) or self._ders_suruyor() or self._tel_wifi_acik())
        if not acik and not self._ders_suruyor():
            self.kart_pc.ayarla(KULLANILMIYOR, hazir=False)
            self._telefon_karti(0, ozellik=False)
            return
        try:
            oz = self.sunucu.cihaz_ozeti()
        except Exception as e:                       # noqa: BLE001
            _log.warning("cihaz ozeti okunamadi: %s", e)
            return
        if not acik:                                 # ders surerken kapatildi: engel ders sonuna dek surer
            n = oz.get("pc", {}).get("sayi", 0)
            self._telefon_karti(oz.get("telefon", {}).get("sayi", 0), ozellik=False)
            self.kart_pc.ayarla(f"{n} site engelli · ders bitene kadar" if n else "Site yok", ek=BEKLEYEN,
                                isaret="calisma" if n else None, ipucu=self.sunucu.durum_metni())
            return
        try:
            ipucu = self.sunucu.durum_metni()
        except Exception:                            # noqa: BLE001
            ipucu = ""
        iz = getattr(self.sunucu, "uygulanamadi_metni", lambda: "")()   # G15 K05
        if iz:
            ipucu = f"{ipucu}\n{iz}".strip()
        tel = oz.get("telefon", {})
        n = tel.get("sayi", 0)
        self._telefon_karti(n)
        pc = oz.get("pc", {})
        n, d = pc.get("sayi", 0), pc.get("durum")
        ders = self._ders_suruyor()
        kapatildi = bool(getattr(self.sunucu, "ders_icin_kapatildi", lambda: False)())
        try:
            rozet = self.sunucu.rozet_durumu() or {}
        except Exception:                            # noqa: BLE001
            rozet = {}
        if d == "kurulu_degil":
            self.kart_pc.ayarla("Yardımcı kurulu değil", ek="Kurulum gerekli", hazir=False, kur=True, ipucu=ipucu)
        elif d == "sorun":
            self.kart_pc.ayarla("Yardımcı yanıt vermiyor", ek="Kendiliğinden yeniden denenecek", isaret="asim",
                                amber=True, ipucu=ipucu)
        elif kapatildi:
            self.kart_pc.ayarla("Bu ders için kapattın", ek="Sonraki derste yeniden başlar", isaret="kalkan",
                                ipucu=ipucu)
        elif d == "bekleniyor":
            self.kart_pc.ayarla("Yardımcıya iletildi", ek="Birkaç saniye içinde uygulanır", ipucu=ipucu)
        elif ders:
            bitis = kadar(rozet.get("bitis") or "")
            self.kart_pc.ayarla(f"{n} site engelli · ders bitene kadar" if n else "Site yok",
                                ek=iz or bitis, isaret="calisma" if n else None, ipucu=ipucu)
        else:
            self.kart_pc.ayarla(f"{n} site · ders başlayınca engellenir" if n else "Site yok",
                                ek=iz or "Yardımcı hazır", ipucu=ipucu)

    def _telefon_karti(self, n, ozellik=True):
        """ozellik=False: "Site engelini kullan" isaretsiz; Wi-Fi DNS yine calisiyorsa durumu durustce soylenir."""
        dns = getattr(self.sunucu, "telefon_dns", None)
        if self.tel_wifi is not None:
            self.tel_wifi.yenile()
        if dns is None or not dns.acik():
            if ozellik:
                self.kart_telefon.ayarla(f"{n} site · henüz bağlı değil" if n else "Site yok",
                                         ek="Liste hazır, bağlanınca çalışır", hazir=False)
            else:
                self.kart_telefon.ayarla(KULLANILMIYOR, hazir=False)
        elif getattr(dns, "bekliyor", False):
            self.kart_telefon.ayarla("Wi-Fi engeli bekliyor", ek=dns.hata or "", hazir=False, isaret="asim",
                                     amber=True)
        elif not dns.calisiyor():
            self.kart_telefon.ayarla("Wi-Fi engeli başlatılamadı", ek=dns.hata or "", hazir=False, isaret="asim",
                                     amber=True)
        elif dns.hata:
            self.kart_telefon.ayarla("Wi-Fi engelinde sorun var", ek=dns.hata, isaret="asim", amber=True)
        elif dns.engel_suruyor() and (n or not ozellik):
            self.kart_telefon.ayarla(f"{n} site engelli · Wi-Fi'da" if n else "Siteler engelli · Wi-Fi'da",
                                     isaret="calisma")
        elif not ozellik:
            self.kart_telefon.ayarla(TEL_WIFI_ILETIYOR, ek=KULLANILMIYOR)
        else:
            self.kart_telefon.ayarla(f"{n} site · ders başlayınca engellenir" if n else "Site yok",
                                     ek="Wi-Fi engeli hazır")

    def _durum_tazele(self):
        try:
            self._kartlari_guncelle()
            self.btn_kapat.setVisible(self._engel_devrede())
            self._ipucu_yaz()
        except Exception as e:                       # noqa: BLE001
            _log.warning("durum tazelenemedi: %s", e)
