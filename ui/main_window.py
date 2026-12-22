import logging
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QStackedWidget, QApplication
from core import olay_yolu as oy
from core.durum_api import DurumAPI
from core.eklenti_yukleyici import EklentiYukleyici, etkin_yukleyici_ayarla, koordinator_kaydet
from core.kilit_saglayicilari import KilitKoordinatoru
from services.cekirdek_olaylari import GunIzleyici, HedefOlaylari
from ui.theme import apply_theme
from ui.pages.main_page import MainPage
from ui.pages.daily_log_page import DailyLogPage
from ui.pages.stats_page import StatsPage
from ui.pages.notifications_page import NotificationsPage
from ui.pages.camera_page import CameraPage
from ui.pages.courses_page import CoursesPage
from ui.pages.program_page import ProgramPage
from ui.pages.breaks_page import BreaksPage
from ui.pages.calendar_page import CalendarPage
from ui.pages.settings_page import SettingsPage
from ui.pages.haftalik_page import HaftalikPage
from ui.pages.ana.cekirdek_yuvalar import cekirdek_ust_yuvalar as cekirdek_ust_yuvalari
from ui.kenar_menu import KenarMenu
from ui.kenar_sayfalari import ANA_SAYFA, KenarSayfasi, kenar_sayfalari
from ui.koc_kapisi import KOC_SAYFA_ADI, KocKapisi, KocKosesi, koc_kapisi_bul, koc_sayfasini_ac
import ui.eklenti_ayarlari  # noqa: F401  (Ayarlar > Eklentiler bolumunu kaydeder)
from ui.pencere_kapanis import PencereKapanisi, _ACIK, _ayar_acik, KAPANIS_BALON_METNI  # noqa: F401
from ui.pencere_boyutu import ekran_alanlari, en_dar_genislik, ilk_boyut
from ui.pencere_odak import PencereOdagi

_log = logging.getLogger("derstakip.ui.main_window")

HEDEF_YENILEME_MS = 10000        # hedef seridi + cekirdek_tutuldu/gun_tamamlandi + gun degisimi denetimi
KAPANIS_DENETIM_MS = 60000       # 23:30 gunluk kapanis hatirlatmasi (P5)
YATIS_DENETIM_MS = 60000         # P9: gece yatis hatirlatmasi denetimi


def cekirdek_sayfalar(pencere):
    """Kenar cubugunun cekirdek kayitlari (sira eski sabit sozlukle ayni). fabrika(services, pencere) -> QWidget.
    grup / gorunen: ana menudeki grup basligi ve gorunen ad (ui/kenar_menu); Ayarlar menunun altinda sabit."""
    return [
        KenarSayfasi(ANA_SAYFA, lambda s, p: MainPage(s, cekirdek_ust_yuvalar=cekirdek_ust_yuvalari()), 10,
                     gorunen="Ana menü"),
        KenarSayfasi("Dersler", lambda s, p: CoursesPage(s), 20, grup="Ders"),
        KenarSayfasi("Program", lambda s, p: ProgramPage(
            s, ihtiyac_molasi=lambda: p.pages[ANA_SAYFA]._use_need_break()), 30, grup="Ders"),
        KenarSayfasi("Molalar", lambda s, p: BreaksPage(s), 40, grup="Ders"),
        KenarSayfasi("Takvim", lambda s, p: CalendarPage(s), 50, grup="Ders"),
        KenarSayfasi("Günlük Kayıt Defteri", lambda s, p: DailyLogPage(s), 60, grup="Takip",
                     gorunen="Günlük kayıt defteri"),
        KenarSayfasi("İstatistikler", lambda s, p: StatsPage(s), 70, grup="Takip"),
        KenarSayfasi("Haftam", lambda s, p: HaftalikPage(s, program=p._program_servisi()), 75, grup="Takip"),
        KenarSayfasi("Kamera", lambda s, p: CameraPage(s), 80, grup="Araçlar"),
        KenarSayfasi("Bildirimler", lambda s, p: NotificationsPage(s), 90, grup="Takip"),
        # Koç her zaman gorunur: eklenti yukluyse onun sohbet sayfasini icerir, degilse "Koç'u etkinleştir" (ui/koc_kapisi)
        KenarSayfasi(KOC_SAYFA_ADI, lambda s, p: KocKapisi(s, p), 500, grup="Araçlar"),
        KenarSayfasi("Ayarlar", lambda s, p: SettingsPage(s, on_theme_change=p._ayarlar_degisti), 1000),
    ]


class MainWindow(PencereOdagi, PencereKapanisi, QMainWindow):
    def __init__(self, services):
        super().__init__()
        self.services = services
        self.odak_aktif = False
        self.mini = None
        self._kapandi = False
        self._cikis_istendi = False
        self.tepsi = None                       # app.main tepsi simgesini atar (ui/tepsi.Tepsi)
        self.sayfa_hatalari = {}
        self.setWindowTitle("Carbon")
        self.resize(*ilk_boyut(ekran_alanlari()))
        self._menu_kur()
        self._cekirdek_kur()
        self._build()
        self._apply_theme()
        self._odak_kur()
        self._mini_guncelle()
        self._dalga2_bagla()
        self.olay_yolu.yayinla(oy.UYGULAMA_ACILDI, {})
        self._kapanis_izi_kur()

    # ------------------------------------------------------------ CEKIRDEK + EKLENTILER (P10)
    def _cekirdek_kur(self):
        """Sayfalardan ONCE: kamera ozeti dinleyicisi (P8), olay yolu, kilit koordinatoru, durum API, eklentiler."""
        try:
            from services.notification_service import kamera_ozetini_oturuma_bagla
            kamera_ozetini_oturuma_bagla(self.services)
        except Exception as e:
            _log.warning(f"[KameraOzeti] baglanamadi: {e}")
        self.olay_yolu = oy.varsayilan()
        self.kilit_koordinatoru = KilitKoordinatoru(self.olay_yolu).bagla()
        koordinator_kaydet(self.kilit_koordinatoru)
        self.durum_api = DurumAPI(self.services, ana_sayfa=lambda: getattr(self, "pages", {}).get(ANA_SAYFA),
                                  program=self._program_servisi)
        self.eklentiler = EklentiYukleyici(ayarlar=self.services.settings, yol=self.olay_yolu)
        etkin_yukleyici_ayarla(self.eklentiler)
        try:
            self.eklentiler.yukle_hepsi(self.durum_api, getattr(self.services, "db", None))
        except Exception as e:                  # yukleyici bile hata verse pencere acilir
            _log.warning(f"[Eklenti] tarama hatasi: {e}")
        try:                                    # guvenlik 8: acilamayan eklenti icin tek, sakin bir bilgi satiri
            uyari = self.eklentiler.yukleme_uyarisi()
            if uyari:
                QTimer.singleShot(6000, self, lambda: self._bilgi_balonu(uyari))
        except Exception as e:                  # noqa: BLE001
            _log.warning(f"[Eklenti] uyari gosterilemedi: {e}")

    # ------------------------------------------------------------ KAPANIS IZI
    def _suren_engeller(self):
        from core.kapanis_izi import engelleri_topla
        return engelleri_topla(self.eklentiler.servisler.al)

    def _program_servisi(self):
        ana = getattr(self, "pages", {}).get(ANA_SAYFA)
        return getattr(ana, "_program_servisi", None) if ana is not None else None

    def _build(self):
        central = QWidget()
        self.setCentralWidget(central)
        central.setMinimumWidth(en_dar_genislik(ekran_alanlari()))
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        self.stack = QStackedWidget()

        # Kenar cubugu kayittan: cekirdek sayfalar + eklenti sayfalari (ui/kenar_sayfalari)
        self.pages = {}
        kurulan, hatali = [], []
        for kayit in kenar_sayfalari(cekirdek_sayfalar(self)):
            try:
                sayfa = kayit.fabrika(self.services, self)
            except Exception as e:
                if kayit.sahip is None:
                    raise                       # cekirdek sayfa hatasi eskisi gibi gorunur kalsin
                self._sayfa_hatasi(kayit, e)
                hatali.append((kayit, self.sayfa_hatalari[kayit.ad]))
                continue
            if sayfa is None:
                continue
            self.pages[kayit.ad] = sayfa
            kurulan.append(kayit)
        for page in self.pages.values():
            self.stack.addWidget(page)

        # Gruplu, aranabilir ana menu (ui/kenar_menu). Satir = pages sirasi = stack dizini; eski
        # QListWidget API'si (setCurrentRow / currentRow / item(i).text()) korunur.
        self.sidebar = KenarMenu(kurulan, hatali)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)

        h.addWidget(self.sidebar)
        h.addWidget(self.stack, 1)

        # Koç: sag alt kosede yuzen kare dugme + kucuk sohbet paneli (Koç sayfasi acikken gizli)
        self.koc_kosesi = KocKosesi(central, lambda: koc_kapisi_bul(self), lambda: koc_sayfasini_ac(self),
                                    sayfa_fn=self.stack.currentWidget)
        self.stack.currentChanged.connect(self._koc_kosesi_sayfa)
        self._koc_kosesi_sayfa()

    def _koc_kosesi_sayfa(self, *_):
        kapi = koc_kapisi_bul(self)
        self.koc_kosesi.gizle("koc_sayfasi", kapi is not None and self.stack.currentWidget() is kapi)
        QTimer.singleShot(0, self.koc_kosesi.konumla)   # yeni sayfanin yerlesimi oturunca kose yeniden hesaplanir

    def _sayfa_hatasi(self, kayit, e):
        import traceback
        metin = f"{type(e).__name__}: {e}"
        self.sayfa_hatalari[kayit.ad] = metin
        b = self.eklentiler.bilgiler.get(kayit.sahip)
        if b is not None:
            b.hata = f"'{kayit.ad}' sayfası kurulamadı: {metin}"
        logging.getLogger("derstakip.eklenti").error("%s: '%s' sayfasi kurulamadi: %s\n%s", kayit.sahip, kayit.ad,
                                                     metin, traceback.format_exc())

    def _apply_theme(self):
        # Tema (Aydinlik / Karanlik) ui/tokens.py'de acilista secilir (gorunum/tema); burada yalniz QSS uygulanir
        apply_theme(QApplication.instance())

    def _ayarlar_degisti(self):
        self._apply_theme()
        self._mini_guncelle()
        ana = self.pages.get(ANA_SAYFA)
        if ana is not None:                      # sinav tarihi / hedef ayarlari: serit hemen tazelensin
            ana.hedef_yenile()
            from ui.pages.program_mola_kilidi import mola_dugmesini_guncelle
            mola_dugmesini_guncelle(ana)         # hedef modu/degeri degisince kilit hemen yenilensin
        if not _ayar_acik(self.services, "general.odak_modu", True) and self.odak_aktif:
            self.odak_cik()

    # ------------------------------------------------------------ DALGA 2 BAGLANTILARI
    def _dalga2_bagla(self):
        """P3 hedef seridi + P6 oneri karti (MainPage ust ogeleri), hedef olaylari, gun degisimi, 23:30 kapanis,
        seviye degisince kilit + serit tazeleme."""
        ana = self.pages[ANA_SAYFA]
        prg = self._program_servisi()
        ana.hedef_olaylari = HedefOlaylari(prg.hedef if prg is not None else None, self.services.settings,
                                           self.olay_yolu)
        self.gun_izleyici = GunIzleyici(self.services, self.olay_yolu)
        self.gun_izleyici.denetle()
        ozet = ana.hedef_yenile()
        if ana.hedef_olaylari is not None:
            ana.hedef_olaylari.hedef_guncellendi(ozet, "acilis")

        self._abonelikler = [(oy.SEVIYE_DEGISTI, self._seviye_degisti), (oy.GUN_DEGISTI, self._gun_degisti)]
        for olay, fn in self._abonelikler:
            self.olay_yolu.abone_ol(olay, fn, sahip="ana_pencere")

        self._hedef_zamani = QTimer(self)
        self._hedef_zamani.setInterval(HEDEF_YENILEME_MS)
        self._hedef_zamani.timeout.connect(self._periyodik_denetim)
        self._hedef_zamani.start()

        self._kapanis_servisi = None
        self._kapanis_zamani = QTimer(self)
        self._kapanis_zamani.setInterval(KAPANIS_DENETIM_MS)
        self._kapanis_zamani.timeout.connect(self.kapanis_kontrol)
        self._kapanis_zamani.start()

        self._yatis_gosterildi = False          # P9: oturum basina bir kez nazik yatis hatirlatmasi
        self._yatis_zamani = QTimer(self)
        self._yatis_zamani.setInterval(YATIS_DENETIM_MS)
        self._yatis_zamani.timeout.connect(self.yatis_kontrol)
        self._yatis_zamani.start()

        from ui.pages.ana.odak_baslangici_karti import bagla as odak_baslangici_bagla
        odak_baslangici_bagla(self, ANA_SAYFA)  # Asama 3 fikir 3: engel saati basindan 10 dk once "Başla"
        from ui.mola_bildirimi import bagla as mola_bildirimi_bagla
        mola_bildirimi_bagla(self, ANA_SAYFA)   # gunluk kullanim M: mola bitince (uzun molada 1 dk kala da) balon
        from ui.masaya_oturdum_karti import bagla as masaya_oturdum_bagla
        masaya_oturdum_bagla(self, ANA_SAYFA)   # gunluk kullanim 8: acilis / kilit acilinca kose karti

    def _bilgi_balonu(self, metin):
        """Tepsi varsa sistem balonu, yoksa durum cubugunda gecici mesaj."""
        t = self.tepsi
        if t is not None and t.kullanilabilir and t.simge is not None:
            from PySide6.QtWidgets import QSystemTrayIcon
            t.simge.showMessage("Carbon", metin, QSystemTrayIcon.Information, 10000)
        else:
            self.statusBar().showMessage(metin, 15000)

    def _periyodik_denetim(self):
        self.gun_izleyici.denetle()             # gun degistiyse _gun_degisti olay uzerinden calisir
        self.pages[ANA_SAYFA].hedef_yenile()

    def _seviye_degisti(self, _yuk):
        from ui.pages.program_mola_kilidi import mola_dugmesini_guncelle
        ana = self.pages[ANA_SAYFA]
        mola_dugmesini_guncelle(ana)            # kilit_degisti de buradan yayinlanir
        ana.hedef_yenile()

    def _gun_degisti(self, _yuk):
        from ui.pages.program_mola_kilidi import gun_bakimi, mola_dugmesini_guncelle
        try:
            gun_bakimi(self.services)           # once yazan isler (borc devri, vadesi gelen gevsetmeler), sonra ekran
        except Exception:
            _log.exception("gun bakimi yapilamadi")
        ana = self.pages[ANA_SAYFA]
        ozet = ana.hedef_yenile()
        if ana.hedef_olaylari is not None:
            ana.hedef_olaylari.hedef_guncellendi(ozet, "yeni_gun")
        if ana.oneri_karti is not None:
            ana.oneri_karti.yenile([])
        ana._update_date()
        ana.ders_listesi_yenile()
        mola_dugmesini_guncelle(ana)
        for sayfa in self.pages.values():        # acik duran sayfa yeni gune gecsin (gizliler gosterilince gecer)
            if hasattr(sayfa, "gun_degisti") and sayfa.isVisible():
                sayfa.gun_degisti()

    def _pencere_gizli(self):
        t = self.tepsi
        return (not self.isVisible() or self.isMinimized()) and t is not None and t.kullanilabilir

    # ------------------------------------------------------------ TEPSI / ARKA PLAN
    def pencereyi_goster(self):
        """Tepsiden "Aç" ya da ikinci örnek mesajı: pencereyi göster ve öne getir."""
        if self.isMaximized():
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if getattr(self, "_kapanis_balonu", False):     # tepsideyken ertelenen 23:30 kapanis karti
            QTimer.singleShot(0, self, self.kapanis_kontrol)

    def _menu_kur(self):
        dosya = self.menuBar().addMenu("Dosya")
        self.eylem_cikis = dosya.addAction("Çıkış")
        self.eylem_cikis.triggered.connect(self.cikis_yap)

def kapanis_baglantilarini_kur(app, pencere):
    """Tepsi modunda pencere gizliyken Windows kapanisi closeEvent'i atlayip dogrudan quit() ile biter. Temizlik
    (kapanis izi, eklentilerin kaldirilmasi, Koç islerinin bitmesi) bu yuzden uygulama sinyallerine de baglanir;
    _kapanis_temizligi tekrar korumalidir (closeEvent'te calistiysa ikinci kez calismaz)."""
    ana = getattr(pencere, "pages", {}).get(ANA_SAYFA)
    if ana is not None and hasattr(ana, "kapanis_kaydi"):
        app.aboutToQuit.connect(ana.kapanis_kaydi)
    app.aboutToQuit.connect(pencere._kapanis_temizligi)
    if hasattr(app, "commitDataRequest"):
        app.commitDataRequest.connect(pencere.oturum_kapanisi_hazirla)
