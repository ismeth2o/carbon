"""
\u0130statistikler Sayfas\u0131 - yeni tasar\u0131m (dalga/s\u00fctun/alan grafi\u011fi, sade yerle\u015fim).
 
Yaln\u0131zca G\u00d6R\u00dcN\u00dcM de\u011fi\u015fti: say\u0131lar ayn\u0131 StatsService \u00e7a\u011fr\u0131lar\u0131ndan gelir (get_summary,
get_subject_distribution, get_daily_work_series, get_subject_breakdown). Hesaplar de\u011fi\u015fmedi.
Grafik i\u00e7in gereken ek veri (saatlik da\u011f\u0131l\u0131m, ders serileri) salt-okunur olarak
services/stats_grafik_veri.py'den al\u0131n\u0131r. Matplotlib bu sayfada kullan\u0131lmaz.
Renkler: stats_tokenlar.py (tek yer).

Yerlesim (prototip PC1): baslik satirinda donem cipleri ve "Maket | 2D" anahtari; altinda iki sutun. Solda buyuk
grafik karti (toplam calisma, Maket kipi ya da onceki 2D grafik, ders lejanti) ve ders tablosu; sagda (340 px) ozet,
dagilim halkasi ve haftalik ayna. Maket kipi ayni modeli kullanir (stats_maket.py); 2D kipi onceki grafigin aynisidir.
"""
import logging
from datetime import date, timedelta
 
from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import QWidget
from ui import mesaj_kutusu
 
from ui.arayuz_ayarlari import arayuz_ayarlari
from ui.pages.stats_tokenlar import OLCU, RENKLER as R
from ui.pages.stats_grafik import ders_rengi_goster
from ui.pages.stats_cizimleri import StatsCizimleri
from ui.pages.stats_yardimci import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    AY_KISA, AY_UZUN, GUN_KISA, GUN_UZUN, DONEM_ADLARI, GRAFIK_TURLERI, TABLO_AGIRLIKLARI, TABLO_MIN_GENISLIK,
    GORUNUMLER, SAG_SUTUN, TEK_SUTUN_ESIGI, _fmt_duration, _tarih_yaz, gun_etiketi, gun_gezgini_basligi, _kart,
    _etiket, _seffaf, _TabloSatiri)
from ui.pages.stats_sayfa_kurulum import StatsKurulumu

_log = logging.getLogger("derstakip.ui.pages.stats_page")
 
 
class StatsPage(StatsKurulumu, StatsCizimleri, QWidget):
    def __init__(self, services=None, ayarlar=None):
        super().__init__()
        self.services = services
        self.current_range = "today"
        self.custom_start = None
        self.custom_end = None
        self._secili_gun = None          # "Bugun" doneminde geriye donuk tek gun (date); None = bugun
        self._ayarlar = ayarlar if ayarlar is not None else arayuz_ayarlari()
        tur = str(self._ayarlar.value("istatistik/grafik_turu", "dalga"))
        self._grafik_turu = tur if tur in dict(GRAFIK_TURLERI) else "dalga"
        gor = str(self._ayarlar.value("istatistik/gorunum", "maket"))
        self._gorunum = gor if gor in dict(GORUNUMLER) else "maket"
        self._renk_haritasi = {}
        # Sayfa acikken veri degisirse (oturum bitti, telefon eslendi, gun 04:00'te dondu) kendiliginden tazelenir;
        # yalniz imza degisince (tablo her 30 sn'de bir bosuna yeniden kurulmasin)
        self._veri_imzasi = None
        self._tazeleme_zamanlayici = QTimer(self)
        self._tazeleme_zamanlayici.setInterval(30_000)
        self._tazeleme_zamanlayici.timeout.connect(self._degistiyse_tazele)
        self._yigin = False
        self._baslik_alt = False
        self._donem_adi = DONEM_ADLARI["today"]
        self._mod_adi = "saat"
        self._build_ui()
        self._refresh()
 
    def _mantiksal_bugun(self):
        try:
            return date.fromisoformat(self.services.stats.get_today_range()[0])
        except Exception:
            from core.gun import servis_bugunu
            return servis_bugunu(self.services)              # gun baslangic saatini (04:00) de hesaba katar

    def _gosterilen_gun(self, bugun=None):
        """Bugun doneminde gosterilen gun: secilen gecmis gun ya da bugun (bugun/ileri secim gecersiz sayilir)."""
        bugun = bugun or self._mantiksal_bugun()
        g = self._secili_gun
        return g if g is not None and g < bugun else bugun

    def gun_sec(self, gun):
        """Bugun doneminde bir gunu goster (bugun ya da ileri tarih = bugun)."""
        bugun = self._mantiksal_bugun()
        self._secili_gun = gun if gun is not None and gun < bugun else None
        self._refresh()

    def _gun_kaydir(self, adim):
        self.gun_sec(self._gosterilen_gun() + timedelta(days=adim))

    def _takvimi_hazirla(self):
        bugun = self._mantiksal_bugun()
        g = self._gosterilen_gun(bugun)
        self.gun_takvimi.setMaximumDate(QDate(bugun.year, bugun.month, bugun.day))
        self.gun_takvimi.setSelectedDate(QDate(g.year, g.month, g.day))

    def _takvimden_sec(self, qd):
        if not self.gun_menusu.isVisible():                 # bazi temalarda tek tiklama clicked + activated verir
            return
        self.gun_menusu.close()
        self.gun_sec(date(qd.year(), qd.month(), qd.day()))

    # ------------------------------------------------------------------ yerlesim
    def resizeEvent(self, event):
        super().resizeEvent(event)
        g = self.width()
        kenar = OLCU["sayfa_yatay"] if g >= 560 else 24        # cok dar pencerede kenar boslugu azalir
        self._sayfa_sar.setContentsMargins(kenar, OLCU["sayfa_dikey"], kenar, OLCU["sayfa_dikey"])
        yigin = g < TEK_SUTUN_ESIGI
        if yigin != self._yigin:
            self._yigin = yigin
            self.izgara.removeWidget(self.sag_sutun)
            if yigin:                                           # sag sutun alta iner, tam genislik
                self.izgara.addWidget(self.sag_sutun, 1, 0, Qt.AlignTop)
                self.sag_sutun.setMinimumWidth(0)
                self.sag_sutun.setMaximumWidth(16777215)
            else:
                self.izgara.addWidget(self.sag_sutun, 0, 1, Qt.AlignTop)
                self.sag_sutun.setFixedWidth(SAG_SUTUN)
        self._baslik_yerlestir()

    def _baslik_yerlestir(self):
        """Donem cipleri + Maket|2D: sigiyorsa sagda; sigmiyorsa alta alinir, cipler gerekirse kendi kutusunda kayar."""
        kenar = OLCU["sayfa_yatay"] if self.width() >= 560 else 24
        kullanilabilir = max(0, min(OLCU["icerik_azami"], self.width() - 2 * kenar - 14))
        dogal = self.donem_secici.sizeHint()
        self.donem_secici.resize(dogal)
        seg = self.gorunum_secici.sizeHint().width() + 16
        sol_min = self.sol_baslik.minimumSizeHint().width()
        alta = kullanilabilir < dogal.width() + seg + sol_min + OLCU["kart_boslugu"] + 8
        genis = min(dogal.width() + 2, max(1, kullanilabilir - seg)) if alta else dogal.width() + 2
        tasar = dogal.width() + 2 > genis
        self.donem_kutusu.setFixedWidth(max(genis, 1))
        self.donem_kutusu.setFixedHeight(dogal.height() + (10 if tasar else 2))
        self.donem_kutusu.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if tasar else Qt.ScrollBarAlwaysOff)
        if alta != self._baslik_alt:
            self._baslik_alt = alta
            self.baslik_izgara.removeWidget(self.baslik_sag)
            if alta:
                self.baslik_izgara.addWidget(self.baslik_sag, 1, 0, Qt.AlignLeft)
            else:
                self.baslik_izgara.addWidget(self.baslik_sag, 0, 1, Qt.AlignRight | Qt.AlignVCenter)

    # ------------------------------------------------------------------ Maket | 2D
    def _gorunum_degisti(self, anahtar):
        self._gorunum = anahtar
        self._ayarlar.setValue("istatistik/gorunum", anahtar)    # QSettings: veritabanina yazilmaz
        self._gorunum_uygula()

    def _gorunum_uygula(self):
        """Maket: izometrik seritler + lejant. 2D: onceki grafik (Dalga / Sutun / Alan) aynen; lejant yalniz Alan'da."""
        maket = self._gorunum == "maket"
        self.maket.setVisible(maket)
        self.grafik.setVisible(not maket)
        self.tur_secici.setVisible(not maket)
        katman_var = bool(self.maket.katmanlar())
        lejant = katman_var and (maket or self._grafik_turu == "alan")
        self.lejant.setVisible(lejant)
        if maket:
            ipucu = ("\xdczerine gel: g\xfcn ve s\xfcre. T\u0131kla: katman yaln\u0131z kal\u0131r, "
                     "yeniden t\u0131kla: hepsi d\xf6ner.")
        else:
            ipucu = "Bir derse t\u0131kla: yaln\u0131z o ders \xf6ne \xe7\u0131kar; yeniden t\u0131kla: hepsi d\xf6ner."
        self.lbl_grafik_ipucu.setText(ipucu if lejant or (maket and katman_var) else "")
        self.lbl_grafik_ipucu.setVisible(bool(self.lbl_grafik_ipucu.text()))
        self._grafik_alt_yaz()

    def _ders_secildi(self, ad):
        """Maket seridi ya da lejant cipi: ayni ders secimi iki grafige ve lejanta yansir ('' = hepsi)."""
        ad = ad or None
        self.maket.secili_ayarla(ad)
        self.lejant.secili_ayarla(ad)
        self.grafik.secili_ayarla(ad)

    # ------------------------------------------------------------------ etkile\u015fim
    def _set_range(self, key):
        self.current_range = key
        self._secili_gun = None
        self.donem_secici.sec(key, bildir=False)
        self._refresh()
 
    def _tur_degisti(self, tur):
        self._grafik_turu = tur
        self._ayarlar.setValue("istatistik/grafik_turu", tur)   # QSettings: veritaban\u0131na yaz\u0131lmaz
        self.grafik.tur_ayarla(tur)
        self._gorunum_uygula()
 
    def _get_date_range(self):
        try:
            stats = self.services.stats
        except AttributeError:
            _b = self._mantiksal_bugun().isoformat()
            return _b, _b
 
        if self.current_range == "today":
            bas, bit = stats.get_today_range()
            g = self._secili_gun
            if g is not None and g.isoformat() < bas:
                return g.isoformat(), g.isoformat()
            return bas, bit
        if self.current_range == "7d":
            return stats.get_last_n_days_range(7)
        if self.current_range == "30d":
            return stats.get_last_n_days_range(30)
        if self.current_range == "month":
            return stats.get_this_month_range()
        if self.current_range == "all":
            return stats.get_all_time_range()
        return stats.get_today_range()
 
    # ------------------------------------------------------------------ veri
    def _refresh(self):
        if not self.services or not hasattr(self.services, "stats"):
            return
 
        try:
            stats = self.services.stats
            start, end = self._get_date_range()
            bugun = self._mantiksal_bugun()          # yenileme basina bir kez: gece yarisi kaymasi etiketleri bolmesin
            self._donem_adi = DONEM_ADLARI.get(self.current_range, "")
            if self.current_range == "today" and start < bugun.isoformat():
                self._donem_adi = gun_etiketi(date.fromisoformat(start), bugun)
            self._alt_baslik_yaz(start, end, bugun)
 
            summary = stats.get_summary(start, end)
            dist = stats.get_subject_distribution(start, end)
            breakdown = stats.get_subject_breakdown(start, end)
            series = stats.get_daily_work_series(start, end)
            self._renkleri_hazirla(dist, breakdown)
 
            self._update_cards(summary)
            self._draw_donut(dist, summary["total_seconds"], summary)
            self._draw_bar(series, start, end)
            self._update_table(breakdown)
            if self.ayna_karti is not None:
                self.ayna_karti.yenile()                 # kendi hatasini kendisi yutar
        except Exception as e:
            import traceback
            traceback.print_exc()
            mesaj_kutusu.hata(self, "İstatistik yüklenemedi", "İstatistikler şu an yüklenemedi. Biraz sonra yeniden deneyebilirsin.")
 
    def _alt_baslik_yaz(self, start, end, bugun=None):
        if self.current_range == "today" or start == end:
            metin = f"{date.fromisoformat(start).day} {AY_UZUN[date.fromisoformat(start).month - 1]} " \
                    f"{date.fromisoformat(start).year} \u00b7 {self._donem_adi}"
        else:
            metin = f"{_tarih_yaz(start, yil=False)} \u2013 {_tarih_yaz(end)} \u00b7 {self._donem_adi}"
        self.lbl_alt_baslik.setText(metin)
        gezgin = self.current_range == "today"
        if gezgin:
            gun = date.fromisoformat(start)
            bugun = bugun or self._mantiksal_bugun()
            self.btn_gun_tarih.setText(gun_gezgini_basligi(gun, bugun))
            self.btn_gun_tarih.setAccessibleName("Tarih se\u00e7: " + gun_gezgini_basligi(gun, bugun))
            self.btn_gun_ileri.setEnabled(gun < bugun)
        self.gun_gezgini.setVisible(gezgin)
        self.lbl_alt_baslik.setVisible(not gezgin)
        if self.isVisible():
            self._baslik_yerlestir()          # gezgin ile alt baslik genisligi farkli: cipler gerekirse alta iner
 
    def _renkleri_hazirla(self, dist, breakdown):
        """Ders ba\u015f\u0131na TEK g\u00f6r\u00fcnt\u00fc rengi (halka, tablo, lejant, alan). Kay\u0131tl\u0131 renk de\u011fi\u015ftirilmez."""
        self._renk_haritasi = {}
        sira = 0
        for liste in (dist, breakdown):
            for d in liste:
                cid = d["course_id"]
                if cid not in self._renk_haritasi:
                    self._renk_haritasi[cid] = ders_rengi_goster(d.get("color"), R["kart"], sira)
                    sira += 1
 
    def _ders_rengi(self, cid, ham=None):
        if cid not in self._renk_haritasi:
            self._renk_haritasi[cid] = ders_rengi_goster(ham, R["kart"], len(self._renk_haritasi))
        return self._renk_haritasi[cid]
 
    def _imza(self):
        """Gosterilen veriyi degistiren her seyin kucuk ozeti: mantiksal bugun + oturum tablosu."""
        try:
            r = self.services.db.conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(net_seconds), 0) FROM work_sessions").fetchone()
            return (self._mantiksal_bugun(), tuple(r))
        except Exception:                                    # noqa: BLE001
            return None

    def _degistiyse_tazele(self):
        if not self.isVisible() or self.gun_menusu.isVisible():
            return
        imza = self._imza()
        if imza is not None and imza != self._veri_imzasi:
            self._veri_imzasi = imza
            self._refresh()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._tazeleme_zamanlayici.stop()
        if not event.spontaneous():                          # pencere kucultulunce secili gun kaybolmasin
            self._secili_gun = None                          # sayfadan cikinca: geri gelince (belki ertesi gun) Bugun

    def showEvent(self, event):
        super().showEvent(event)
        self._baslik_yerlestir()
        self._veri_imzasi = self._imza()
        self._refresh()
        self._tazeleme_zamanlayici.start()
