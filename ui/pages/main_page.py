"""
Ana Menu - ince cephe
=====================
Is mantigi:  core/oturum_makinesi.py (durum + gecisler, Qt'siz)
Yan etkiler: services/mola_asim_servisi.py (iade, asim cezasi, ihtiyac molasi hakki, work pause/resume)
Kamera:      services/kamera_koprusu.py (camera_events)
Gorunum:     ui/pages/ana/ (ana_gorunum, yan_panel, yuvalar)

Eski ozel alanlar (_break_mode, _break_remaining, _paused, active_session ...) property ile durum nesnesine baglidir;
eski metot adlari (_use_break, _resume_session ...) korunur (main_window bunlari kullanir). Sanal "1 sn gecti" adimi
yalniz testlerdedir (tests/sayac_yardimci.tik); uygulama saate dayali _yenile kullanir.
"""
import logging

from PySide6.QtWidgets import QWidget, QMessageBox
from PySide6.QtCore import QEvent, QTimer, Qt

from core import olay_yolu
from core import oturum_makinesi as om
from core.oturum_makinesi import OturumMakinesi, sure_yaz
from services.mola_asim_servisi import MolaAsimServisi
from services.kamera_koprusu import KameraKoprusu
from ui import mesaj_kutusu
from ui.pages.ana import yuvalar, yan_panel
from ui.pages.ana.ana_gorunum import oturum_dugmelerini_uygula, sayfa_kur, tarih_guncelle, tr_title
from ui.pages.ana.yan_panel import CourseRow, SummaryRow, yan_sutun_kur  # noqa: F401 (eski import yollari)
from ui.pages.program_mola_kilidi import mola_kilitli_kontrol as _program_mola_kilitli, mola_dugmesini_guncelle as _program_mola_dugmesi
from ui.pages.ana.oturum_akisi import OturumAkisi
from ui.pages.ana.ders_akisi import DersAkisi

_log = logging.getLogger("derstakip.ui.pages.main_page")

YENILEME_MS = 250           # ekran yenileme (ornekleme) araligi; sure saatten hesaplanir


def _alan(ad):
    """MainPage'in eski ozel alanini OturumDurumu alanina baglar (okuma + yazma)."""
    return property(lambda self: getattr(self._makine.durum, ad),
                    lambda self, deger: setattr(self._makine.durum, ad, deger))


def _sure_alani(oku, yaz):
    """Saate dayali sure alani: okuma makineden hesaplanir, yazma bitis anini kaydirir."""
    return property(lambda self: getattr(self._makine, oku)(),
                    lambda self, deger: getattr(self._makine, yaz)(deger))


def seri_sorusu(parent, metin):
    """Evet/Hayir; testler bu fonksiyonu degistirir. Varsayilan Hayir (yanlislikla ilerleme olmasin)."""
    return mesaj_kutusu.soru(parent, "Seri", metin)


class MainPage(OturumAkisi, DersAkisi, QWidget):
    NEED_BREAK_DAILY_QUOTA = om.IHTIYAC_GUNLUK_HAK
    NEED_BREAK_DURATION_SEC = om.IHTIYAC_SURE_SN

    active_session = _alan("aktif_oturum")
    # Oturum/mola/asim surerken calisan dersin kimligi DEGISMEZ (ihtiyac molasi, ceza, halka rengi, mini pencere hep
    # suren oturumun dersine baglidir). O sirada yapilan secim "bekleyen ders" olarak tutulur: Baslat'a basilirsa
    # normal durdurma yolundan (oturum sonu karti dahil) o derse gecilir; oturum kendiliginden biterse kutudaki derse
    # donulur.
    current_course_id = property(lambda self: self._makine.durum.ders_id,
                                 lambda self, deger: self._ders_ayarla(deger))
    elapsed_seconds = property(lambda self: int(self._makine.durum.gecen_sn),
                               lambda self, v: self._makine.gecen_ayarla(v))
    _paused = _alan("duraklatildi")
    _paused_by_phone = _alan("telefon_duraklatti")
    _paused_by_body = _alan("kisi_duraklatti")
    _break_mode = _alan("mola_modu")
    _need_break_mode = _alan("ihtiyac_modu")
    _break_remaining = _sure_alani("kalan_sn", "kalan_ayarla")     # = bitis_ts - simdi
    _break_overdue = _sure_alani("asim_sn", "asim_ayarla")          # = simdi - bitis_ts
    _asim_aktif = _alan("asim_aktif")
    _need_break_row = _alan("ihtiyac_kaydi")
    _pending_refund = _alan("bekleyen_iade")

    def __init__(self, services=None, cekirdek_ust_yuvalar=()):
        """cekirdek_ust_yuvalar: MainWindow'un verdigi ust ogeler (hedef seridi + oneri karti; bkz. ana/cekirdek_yuvalar).
        Bos (varsayilan) iken sayfa Dalga 2 oncesiyle ayni kurulur."""
        super().__init__()
        self.services = services
        self._cekirdek_ust_yuvalar = list(cekirdek_ust_yuvalar or ())
        self.hedef_seridi = None
        self.oneri_karti = None
        self.hedef_olaylari = None
        self._oneri_sure_dk = None
        self._makine = OturumMakinesi(servis_var=lambda: bool(self.services), saat=self._saat,
                                      ust_sinir=lambda: self._servis.kapali_asim_ust_sinir_sn(),
                                      monoton=lambda: om.uygulama_monotonu(
                                          getattr(self.services, "clock", None) if self.services else None))
        self._servis = MolaAsimServisi(lambda: self.services, self._makine, self._arayuz_etkisi)
        self._kamera = KameraKoprusu(lambda: self.services, self._makine, self._uygula)
        self.sinyaller = yuvalar.sinyalleri_kur(self)

        self.timer = QTimer(self)
        # Saate dayali: zamanlayici yalniz ekrani tazeler (sure saatten hesaplanir). 1 sn'de bir ornekleme, Windows'ta
        # kaba zamanlayici kaymasi saniye sinirini gecince sayaci 2 sn atlatiyordu (00:31 -> 00:33); 250 ms hassas
        # ornekleme her saniyeyi gosterir, gecikme <= 0.25 sn. Bu yuvaya ASLA sanal tik baglanmaz (sanal +1 sn = 2x sayma).
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._yenile)
        self.timer.start(YENILEME_MS)

        self._build_ui()
        self._load_initial_data()

    # ============================================================ UI KURULUMU
    def _build_ui(self):
        sayfa_kur(self, yan_sutun_kur)          # baslik + (ust yuva) + oturum sutunu | yan panel
        self._update_date()
        self._update_buttons()
        self._cekirdek_baglantilar()

    def _cekirdek_baglantilar(self):
        """Dalga 2: oneri karti Baslat -> ders secilir + niyet akisi sure_dk ile; hedef kucultulunce kilit/olaylar."""
        if self.oneri_karti is not None:
            self.oneri_karti.baslat_istendi.connect(self.oneri_ile_baslat)
        if self.hedef_seridi is not None:
            self.hedef_seridi.kucultuldu.connect(lambda _dk: self._hedef_kucultuldu())
            self.hedef_seridi.hedef_degisti.connect(lambda _dk: self._hedef_kucultuldu("elle"))

    def _hedef_kucultuldu(self, neden="kucultuldu"):
        _program_mola_dugmesi(self)             # kilit aninda acilsin
        ozet = self.hedef_seridi.ozet if self.hedef_seridi is not None else None
        if self.hedef_olaylari is not None:
            self.hedef_olaylari.hedef_guncellendi(ozet, neden)
            self.hedef_olaylari.denetle(ozet)   # kucuk hedefe zaten ulasildiysa gun_tamamlandi

    def hedef_yenile(self):
        """Hedef seridini ve hedef olaylarini tek ozetle tazeler (oturum bitince / periyodik / seviye degisince)."""
        hs = self.hedef_seridi
        ozet = None
        if hs is not None and hs.servis is not None:
            try:
                ozet = hs.servis.hedef_ozeti()
                hs.goster(ozet)
            except Exception as e:
                _log.warning(f"[HedefSeridi] okunamadi: {e}")
                hs.setVisible(False)
                ozet = None
        if self.hedef_olaylari is not None:
            self.hedef_olaylari.denetle(ozet)
        return ozet

    # ============================================================ YAN ETKI / ARAYUZ
    def _saat(self):
        clock = getattr(self.services, "clock", None) if self.services else None
        return clock.now() if clock is not None else om._yerel_saat()

    def _uygula(self, etkiler):
        self._servis.uygula(etkiler)
        self._servis.kalici_senkron()
        d = self._makine.durum
        mod = d.mod
        if mod == om.ASIM:
            self._son_asim_sn = self._makine.asim_sn()
        eski = getattr(self, "_son_mod", None)
        if mod != eski:
            self._son_mod = mod
            yuvalar.yay(self.sinyaller, "mod_degisti", mod)
            if eski is not None:
                self._mod_olaylari(eski, mod)
        if mod == om.BOS:
            self._bekleyen_derse_don()

    def _mod_olaylari(self, eski, yeni):
        """P10: mod gecisini olay yoluna yayinlar (mola/ihtiyac/asim basladi-bitti, oturum duraklatildi)."""
        d = self._makine.durum
        neden = "kamera" if (d.telefon_duraklatti or d.kisi_duraklatti) else "kullanici"
        for ad, yuk in olay_yolu.mod_gecisi_olaylari(
                eski, yeni, ders_id=d.ders_id, oturum_id=(d.aktif_oturum or {}).get("id"), sure_sn=d.planlanan_sn,
                asim_sn=getattr(self, "_son_asim_sn", 0), neden=neden):
            olay_yolu.yayinla(ad, yuk)
        if eski == om.ASIM:
            self._son_asim_sn = 0

    def kapanis_kaydi(self):
        """Uygulama kapanirken son canli ani aktif_durum'a yazar (kapali sure dogru hesaplansin)."""
        self._servis.kalici_senkron(zorla=True)

    def _arayuz_etkisi(self, e):
        t = type(e)
        if t is om.ZamanGuncelle:
            self.lbl_time.setText(e.metin)
        elif t is om.IlerlemeGuncelle:
            self.circular_timer.set_progress(e.yuzde)
        elif t is om.EtiketGuncelle:
            self.lbl_course.setText(e.metin)
        elif t is om.CalisiyorEtiketi:
            c = self.services.courses.get(e.ders_id)
            self.lbl_course.setText(f"Çalışılıyor · {tr_title(c['name']) if c else 'Ders'}")
        elif t is om.DugmeleriGuncelle:
            self._update_buttons()
        elif t is om.BakiyeGoster:
            self._update_break_display(e.ders_id)
        elif t is om.OzetGuncelle:
            self._update_summary_data()
        elif t is om.DersleriYenile:
            self._refresh_courses()
        elif t is om.Mesaj:
            self._mesaj_goster(e.tur, e.baslik, e.metin)
        elif t is om.Sinyal:
            yuvalar.yay(self.sinyaller, e.ad, e.veri)

    def _mesaj_goster(self, tur, baslik, metin):
        """Makineden gelen mesaj: duz metin; "Durdurulamadı:\n<istisna>" bicimindeki teknik ayrinti yalniz kayda."""
        metin = "" if metin is None else str(metin)
        bas, ayr, ayrinti = metin.partition(":\n")
        if ayr:
            _log.error("%s: %s", bas, ayrinti)
            metin = f"{bas}. Biraz sonra yeniden deneyebilirsin."
        if baslik == "Hata":
            baslik = "Bir sorun çıktı"
        {"uyari": mesaj_kutusu.uyari, "kritik": mesaj_kutusu.uyari}.get(tur, mesaj_kutusu.bilgi)(self, baslik, metin)

    # ============================================================ YARDIMCI
    def _update_date(self):
        tarih_guncelle(self)

    def _idle_subtitle(self):
        return self._makine.bos_alt_yazi()

    def _format_time_str(self, total_seconds):
        return sure_yaz(total_seconds)

    def zamanlayicilari_durdur(self):
        """Kapanista sayfanin QTimer'lari durur (yikim sirasinda tick/kilit zamanlayicisi tetiklenmesin). Sayfa
        pencerenin yiginindaki bir cocuk oldugundan kendi closeEvent'i uretimde hic cagrilmaz: MainWindow kapanis
        temizligi (_kapanis_temizligi) bunu cagirir."""
        try:
            for t in self.findChildren(QTimer):
                t.stop()
        except Exception:                       # noqa: BLE001 - yikim sirasinda nesne gitmis olabilir
            _log.debug("zamanlayicilar durdurulamadi", exc_info=True)

    def closeEvent(self, event):
        """Sayfa tek basina (testlerde) kapatilinca da zamanlayicilar durur."""
        self.zamanlayicilari_durdur()
        super().closeEvent(event)

    def _update_buttons(self):
        dd = self._makine.durum.dugmeler()      # sure doldu (asim) iken Devam/Durdur acik, Baslat kapali
        oturum_dugmelerini_uygula(self, dd)
        if self.oneri_karti is not None:        # oturum varken (calisma/duraklama/mola/ihtiyac/asim) oneri Baslat'i pasif
            self.oneri_karti.oturum_surerken(self._makine.durum.mod != om.BOS)
        # Mola dugmesi tek kaynaktan: mola surerken / program kilidi varken kapali (ui/pages/program_mola_kilidi)
        _program_mola_dugmesi(self)
        # Normal mola surerken ihtiyac molasi kapali (kalan mola suresi kaybolmasin); mola bitince yeniden acilir.
        self.btn_ihtiyac.setEnabled(dd["ihtiyac"])

    # ============================================================ ZAMANLAYICI
    def _yenile(self):
        """Zamanlayici (1 sn): sureler saatten hesaplanir; ekran tazelenir, kamera olaylari islenir, durum
        kalici kaydi (kalp atisi) guncellenir."""
        self._uygula(self._makine.yenile())
        self._kamera_olaylari()
        self._bes_dk_kontrol()

    def _kamera_olaylari(self):
        try:
            self._process_camera_events()
        except Exception as e:
            _log.warning(f"[tick events] {e}")

    def event(self, e):
        # Sayfa yiginina (QStackedWidget) eklenince: ana sayfaya her donuste liste yeniden cizilir; boylece Program
        # sayfasindaki kayit / "Bugunu duzenle" / "Bugunu iptal et" ana sayfaya donunce gorunur. (showEvent pencere
        # gizliyken/simge durumundayken tetiklenmedigi icin yigin sinyali kullanilir.)
        if e.type() == QEvent.ParentChange:
            self._yigina_baglan()
        return super().event(e)

    def _update_summary_data(self):
        yan_panel.ozet_guncelle(self)

    def _update_break_display(self, cid):
        yan_panel.bakiye_guncelle(self, cid)

    def _oturum_bitti_sonrasi(self, oturum, gecis=False):
        """Ders oturumu kaydi kapandiktan SONRA: oturum sonu (P5) sorusu, ardindan hedef/oneri/kilit tazeleme.
        gecis=True: Baslat ile baska derse geciliyor; "15 dk daha" ek oturumu acilmaz (yeni ders baslayacak)."""
        s = self.services
        sonuc = None
        if s is not None and getattr(s, "oturum_meta", None) is not None:
            try:
                from ui.dialogs.oturum_sonu import oturum_sonu_al
                r = s.db.fetch_one("SELECT w.net_seconds, w.course_id, c.name FROM work_sessions w LEFT JOIN courses c "
                                   "ON c.id = w.course_id WHERE w.id = ?", (oturum["id"],)) or {}
                meta = s.oturum_meta.get(oturum["id"]) or {}
                net_sn = int(r.get("net_seconds") or 0)
                koc = self._koc_cumlesi(net_sn, meta.get("hedef_dk"), tr_title(r.get("name") or ""))
                sonuc = oturum_sonu_al(self, {"id": oturum["id"], "ders_adi": tr_title(r.get("name") or ""),
                                              "net_sn": net_sn, "hedef_dk": meta.get("hedef_dk")},
                                       s.oturum_meta, s.settings, **self._oturum_sonu_ek(oturum_sonu_al, koc))
                if r.get("course_id") and not (sonuc or {}).get("yoksay"):
                    self._seri_sor(int(r["course_id"]))
                if sonuc and sonuc.get("devam") and r.get("course_id"):
                    self._ek_sure = (int(r["course_id"]), meta.get("konu"))
            except Exception as e:
                _log.warning(f"[OturumSonu] {e}")
        if self.oneri_karti is not None:
            self.oneri_karti.yenile()
        self.hedef_yenile()
        _program_mola_dugmesi(self)
        ek = getattr(self, "_ek_sure", None)
        self._ek_sure = None
        if ek and not gecis and not self._kapaniyor():
            self.ek_sure_baslat(*ek)

    def _seri_sor(self, ders_id):
        """Paket B: dersin aktif (bitmemis) serisi varsa tek tikla "Gün N bitti mi?" (ayar seri.sor kapatilabilir)."""
        try:
            if self.services.settings.get("seri.sor", True) is False:
                return
            from services.seri_servisi import SeriServisi
            ss = SeriServisi.servislerden(self.services)
            for seri in ss.seriler(ders_id):
                if seri["bitti"]:
                    continue
                metin = ss.soru_metni(seri) + (f"\n{seri['sonraki']}" if seri.get("sonraki") else "")
                if seri_sorusu(self, metin):
                    ss.tamamla(seri["id"])
        except Exception as e:
            _log.warning(f"[Seri] {e}")

    def ek_sure_baslat(self, ders_id, konu=None):
        """Yarim oturumdan sonra "15 dk daha": ayni derste niyet penceresi acmadan 15 dk hedefli oturum."""
        from services.calisma_verisi_servisi import EK_SURE_DK
        if not self.services or self._makine.durum.mod != om.BOS or not self._makine.durum.dugmeler()["baslat"]:
            return False
        idx = self.course_combo.findData(ders_id)
        if idx >= 0:
            self.course_combo.setCurrentIndex(idx)
        self.current_course_id = ders_id
        self._hazir_niyet = {"konu": konu, "hedef_dk": EK_SURE_DK, "eger_ise": None}
        try:
            self._start_session()
        finally:
            self._hazir_niyet = None
        return True

    def _reset_today(self):
        if self._makine.durum.mod != om.BOS:
            # Dugme bu durumda kapalidir (ana_gorunum.oturum_dugmelerini_uygula); kisayol / eski cagiranlar icin de
            # oturum ya da mola surerken gunun kayitlari silinmez.
            mesaj_kutusu.bilgi(self, "Günü sıfırla", "Önce oturumu ya da molayı bitir; gün ancak boştayken sıfırlanır.")
            return
        reply = QMessageBox.question(
            self, "Günü sıfırla",
            "Bugüne ait tüm çalışma oturumları silinsin mi?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes and self.services:
            try:
                silinen = self._servis.bugunu_sil(yan_panel.bugun_kodu(self.services))
                self._uygula(self._makine.gun_sifirlandi(silinen))
            except Exception:
                mesaj_kutusu.hata(self, "Gün sıfırlanamadı", "Bugünkü kayıtlar şu an silinemedi. Biraz sonra "
                                                             "yeniden deneyebilirsin.")

    # ============================================================ MOLA ISLEMLERI
    def _use_break(self):
        """Mola kullan - bakiyeden dus, sayaci baslat (program kilidi varsa baslamaz)."""
        if _program_mola_kilitli(self):
            return
        self._uygula(self._makine.mola_kullan())

    def _use_need_break(self):
        """Ihtiyac molasi - 5 dk. CEZA YOK, bakiyeden DUSULMEZ. Gunluk hak (varsayilan 2)."""
        self._uygula(self._makine.ihtiyac_kullan())

    def _refund_unused_break(self):
        self._uygula(self._makine.iade())

    def _asim_suruyor(self):
        return self._makine.durum.asim_suruyor()

    def _reset_current_timer(self):
        """Mola modunu kapat, sayaci sifirla."""
        self._uygula(self._makine.sifirla())

    # ============================================================ KAMERA / DURUM
    def _process_camera_events(self):
        self._kamera.olaylari_isle(self._handle_camera_event)

    def _handle_camera_event(self, event_type):
        self._kamera.olay_isle(event_type)
