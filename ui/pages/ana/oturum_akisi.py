"""Ana sayfanin oturum akisi: baslat / duraklat / durdur, niyet, 5 dk sorusu, oturum sonu ek bilgileri (mixin)."""
import logging

from core import oturum_makinesi as om
from ui.tokens import COLORS as C
from ui import mesaj_kutusu
from ui.dialogs import niyet_dialog, bes_dk_sorusu
from ui.pages.ana.ana_gorunum import tr_title

_log = logging.getLogger("derstakip.ui.pages.main_page")


class OturumAkisi:
    """MainPage karisimi: oturum akisi; durum ve sinyaller MainPage'dedir."""

    # ============================================================ BUTON AKSIYONLARI
    def _start_session(self):
        if not self.services:
            return
        try:
            if not self.current_course_id:
                self.current_course_id = self._servis.varsayilan_ders(C["ders_varsayilan"])
            hedef = self._hedef_ders()
            engel = self._makine.baslatma_engeli(hedef, self._ders_gecerli(hedef))
            if engel in ("molada", "ayni_ders"):
                return                          # mola/asim suruyor ya da bu ders zaten suruyor (cift tik)
            if engel == "ders_yok":
                self._bekleyen_ders_id = None
                self._refresh_courses()
                mesaj_kutusu.bilgi(self, "Ders seç", "Seçili ders artık listede yok. Bir ders seçip yeniden "
                                                     "başlatabilirsin.")
                return
            niyet = self._niyet_iste(hedef)     # oturum kaydi acilmadan once; None = niyetsiz basla
            if niyet is niyet_dialog.IPTAL or self._kapaniyor():
                self._niyet = None              # pencere X ile kapatildi ya da niyet acikken cikis istendi
                return
            onceki = self.active_session
            if onceki:
                # Baska derse gecis: suren oturum Durdur ile ayni yoldan kapanir (sayac, kamera bayraklari, sinyal,
                # oturum sonu karti, hedef/oneri tazeleme). "15 dk daha" secilse de gecis istegi onceliklidir.
                self._uygula(self._makine.durdur())
                if self.active_session:
                    return
                self.current_course_id = hedef
                self._oturum_bitti_sonrasi(onceki, gecis=True)
                if self._makine.durum.mod != om.BOS or self._kapaniyor():
                    return                      # oturum sonu sirasinda baska oturum basladi ya da cikis istendi
            self.current_course_id = hedef
            oturum = self.services.work.start(self.current_course_id)
            self._niyet_kaydet(oturum, niyet)
            self._uygula(self._makine.baslat(oturum))   # oturum_basladi (odak modu) niyetten sonra gelir
        except Exception:
            mesaj_kutusu.hata(self, "Oturum başlatılamadı",
                              "Oturum şu an başlatılamadı. Biraz sonra yeniden deneyebilirsin.")

    def _kapaniyor(self):
        """Uygulama kapaniyor mu? Modal bir pencere (niyet, oturum sonu) acikken tepsiden "Çıkış" secilirse
        QApplication.quit() ic ice exec() dongusunu de bitirir ve cagiran kod surer; o anda kapanis temizligi
        (eklentiler kaldirildi, son canli an yazildi) coktan calismistir. Bu durumda yeni oturum acilmaz."""
        w = self.window()
        return bool(getattr(w, "_kapandi", False) or getattr(w, "_cikis_istendi", False))

    def _ders_gecerli(self, cid):
        """Ders var ve pasif (arsiv) degil mi? Servis okunamazsa True (eski davranis)."""
        try:
            c = self.services.courses.get(cid)
        except Exception:
            return True
        return bool(c) and not c.get("is_archived")

    # ---- P4: oturum basi niyet + 5 dk sorusu
    def _niyet_iste(self, ders_id=None):
        ders_id = self.current_course_id if ders_id is None else ders_id
        self._bes_dk_oturum = None
        self._niyet = None
        meta = getattr(self.services, "oturum_meta", None)
        if meta is None:
            return None
        hazir = getattr(self, "_hazir_niyet", None)      # "15 dk daha": niyet penceresi yeniden acilmaz
        if hazir:
            self._hazir_niyet = None
            self._niyet = dict(hazir)
            return self._niyet
        try:
            c = self.services.courses.get(ders_id)
            ders = {"id": ders_id, "name": tr_title(c["name"]) if c else "Ders"}
            ek = {"sure_dk": self._oneri_sure_dk} if self._oneri_sure_dk else {}   # oneri kartindan: onerilen sure
            self._niyet = niyet_dialog.niyet_al(self, ders, meta, self.services.settings, **ek)
        except Exception as e:
            _log.warning(f"[Niyet] {e}")
            self._niyet = None
        return self._niyet

    def _niyet_kaydet(self, oturum, niyet):
        if not niyet or not oturum:
            return
        try:
            self.services.oturum_meta.niyet_kaydet(oturum["id"], niyet.get("konu"), niyet.get("hedef_dk"),
                                                   niyet.get("eger_ise"))
            if niyet.get("hizli"):
                self._bes_dk_oturum = oturum["id"]
        except Exception as e:
            _log.warning(f"[Niyet] kaydedilemedi: {e}")

    def _bes_dk_kontrol(self):
        """'5 dk ile basla' oturumunda calisma 5. dakikaya gelince soruyu bir kez gosterir."""
        sid = getattr(self, "_bes_dk_oturum", None)
        if sid is None:
            return
        d = self._makine.durum
        if not d.aktif_oturum or d.aktif_oturum.get("id") != sid:
            self._bes_dk_oturum = None
            return
        if d.gecen_sn < 300 or d.duraklatildi or d.mola_modu or d.ihtiyac_modu or d.asim_aktif:
            return
        self._bes_dk_oturum = None              # bir kez
        try:
            secim = bes_dk_sorusu.bes_dk_sor(self, bes_dk_sorusu.UZAT_DK)
        except Exception as e:
            _log.warning(f"[Niyet] 5 dk sorusu: {e}")
            return
        niyet = getattr(self, "_niyet", None) or {}
        if secim == "uzat":
            self.services.oturum_meta.niyet_kaydet(sid, niyet.get("konu"), bes_dk_sorusu.UZAT_DK, niyet.get("eger_ise"))
        elif secim == "bitir":
            self._stop_session()

    def _pause_session(self):
        self._uygula(self._makine.duraklat())

    def _resume_session(self):
        """Devam: mola modunu kapat (iade + asim cezasi), kamera/pause bayraklarini temizle, oturumu surdur."""
        self._uygula(self._makine.devam())

    def oneri_ile_baslat(self, ders_id, sure_dk):
        """Oneri karti (P6) Baslat: dersi secer ve P4 niyet akisini onerilen sureyle baslatir. Mola/asim surerken
        (Baslat dugmesi kapaliyken) hicbir sey yapmaz."""
        if not self.services or self._makine.durum.mod != om.BOS or not self._makine.durum.dugmeler()["baslat"]:
            return                              # oturum surerken calisan oturum sessizce kapanmasin
        idx = self.course_combo.findData(ders_id)
        if idx >= 0:
            self.course_combo.setCurrentIndex(idx)
        self.current_course_id = ders_id
        self._oneri_sure_dk = int(sure_dk) if sure_dk else None
        try:
            self._start_session()
        finally:
            self._oneri_sure_dk = None

    def _stop_session(self):
        """Durdur: ihtiyac molasi / mola (asim dahil, iade + ceza) / ders oturumu."""
        onceki = self.active_session
        self._uygula(self._makine.durdur())
        if onceki and not self.active_session:
            self._oturum_bitti_sonrasi(onceki)

    def _oturum_sonu_ek(self, fn, koc_cumlesi=None):
        """ek_servis / koc_cumlesi yalniz kabul eden oturum_sonu_al'a verilir (eski imzali yerine konan fonksiyonlar
        bozulmasin)."""
        import inspect
        try:
            parametreler = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            return {}
        ek = {}
        if "ek_servis" in parametreler:
            ek["ek_servis"] = self._calisma_verisi()
        if koc_cumlesi and "koc_cumlesi" in parametreler:
            ek["koc_cumlesi"] = koc_cumlesi
        return ek

    def _koc_cumlesi(self, net_sn, hedef_dk, ders_adi):
        """Gunluk kullanim is 5: oturum sonu / erken durdurmada yerel koc cumlesi (services/koc_cumlesi; Claude yok).
        1 dk'dan kisa (buyuk olasilikla yanlislikla baslatilan) oturumda cumle yok. Cumle oturum sonu penceresinde ve
        durum cubugunda gorunur. Donus: metin | None."""
        if int(net_sn or 0) < 60:
            return None
        try:
            from services import koc_cumlesi as kc
            s = self.services
            tamam = False
            hs = self.hedef_seridi
            if hs is not None and hs.servis is not None:
                tamam = bool((hs.servis.hedef_ozeti() or {}).get("tamam"))
            durum, dk = kc.oturum_durumu(net_sn, hedef_dk, tamam)
            metin = kc.KocCumlesi(s.settings, bugun=lambda: s.clock.now().date()).sec(durum, dk, ders_adi or "Ders")
        except Exception as e:
            _log.warning(f"[KocCumlesi] {e}")
            return None
        try:
            self.window().statusBar().showMessage(metin, 15000)
        except Exception:
            pass
        return metin

    def _calisma_verisi(self):
        """Koc onerileri Paket A servisi (soru/dogru, yarim neden); kurulamazsa None (oturum sonu yine calisir)."""
        if getattr(self, "_cv_servis", None) is None and self.services is not None:
            try:
                from services.calisma_verisi_servisi import CalismaVerisiServisi
                self._cv_servis = CalismaVerisiServisi.servislerden(self.services)
            except Exception as e:
                _log.warning(f"[CalismaVerisi] {e}")
                return None
        return getattr(self, "_cv_servis", None)
