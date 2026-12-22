"""Istatistik sayfasinin arayuz kurulumu: stil, baslik, gun gezgini, metrik ve grafik kartlari (mixin)."""
import logging

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFrame, QScrollArea, QToolButton, QMenu, QWidgetAction,
    QCalendarWidget,
)

from ui.pages.stats_tokenlar import OLCU, RENKLER as R, YAZI
from ui.pages.stats_grafik import DalgaGrafik, Halka, IlerlemeCubugu, SecimCubugu
from ui.pages.stats_maket import DersLejanti, MaketGrafik
from ui.pages.stats_yardimci import (
    DONEM_ADLARI, GRAFIK_TURLERI, TABLO_MIN_GENISLIK, GORUNUMLER, SAG_SUTUN, _kart, _etiket, _seffaf,
)

_log = logging.getLogger("derstakip.ui.pages.stats_page")


class StatsKurulumu:
    """StatsPage karisimi: yalniz kurulum; durum StatsPage'dedir."""

    # ------------------------------------------------------------------ aray\u00fcz
    def _qss(self):
        return f"""
StatsPage {{ background: {R['zemin']}; }}
StatsPage QLabel {{ background: transparent; color: {R['metin']}; font-family: {YAZI['aile']}; }}
QWidget#tp {{ background: transparent; }}
QLabel#stBaslik {{ font-size: 24px; font-weight: 600; }}
QLabel#stAltBaslik {{ font-size: {YAZI['govde']}px; color: {R['ikincil']}; }}
QToolButton#stGunOk, QToolButton#stGunTarih {{ background: transparent; border: none; border-radius: 6px;
    color: {R['ikincil']}; font-family: {YAZI['aile']}; font-size: {YAZI['govde']}px; padding: 2px 6px; }}
QToolButton#stGunOk:hover, QToolButton#stGunTarih:hover {{ background: {R['yuksek']}; color: {R['metin']}; }}
QToolButton#stGunOk:disabled {{ color: {R['iz']}; }}
QToolButton#stGunTarih::menu-indicator {{ image: none; width: 0px; }}
QLabel#stKartBaslik {{ font-size: {YAZI['kart_baslik'] + 1}px; font-weight: 600; }}
QLabel#stYardimci {{ font-size: {YAZI['yardimci']}px; color: {R['ikincil']}; }}
QLabel#stEtiket {{ font-size: {YAZI['yardimci']}px; color: {R['ikincil']}; }}
QLabel#stDeger {{ font-size: {YAZI['metrik']}px; font-weight: 700; font-family: {YAZI['sayi_aile']}; }}
QLabel#stDegerBuyuk {{ font-size: 26px; font-weight: 600; font-family: {YAZI['sayi_aile']}; }}
QLabel#stDegerSatir {{ font-size: 16px; font-weight: 600; font-family: {YAZI['sayi_aile']}; }}
QLabel#stGovde {{ font-size: {YAZI['govde']}px; }}
QLabel#stGovdeSayi {{ font-size: {YAZI['govde']}px; font-family: {YAZI['sayi_aile']}; }}
QLabel#stGovdeKalin {{ font-size: {YAZI['govde']}px; font-weight: 600; font-family: {YAZI['sayi_aile']}; }}
QLabel#stTabloBaslik {{ font-size: {YAZI['yardimci']}px; color: {R['ikincil']}; font-weight: 600; }}
QFrame#stKart, QFrame#hfKart {{ background: {R['kart']}; border: 1px solid {R['kenar']}; border-right: 2px solid {R['golge']};
    border-bottom: 3px solid {R['golge']}; border-radius: {OLCU['kart_yaricap']}px; }}
QFrame#hfKart QLabel {{ background: transparent; }}
QLabel#hfKartBaslik {{ font-size: {YAZI['kart_baslik'] + 1}px; font-weight: 600; }}
QLabel#hfGovde {{ font-size: {YAZI['govde']}px; }}
QLabel#hfIkincil {{ font-size: {YAZI['yardimci']}px; color: {R['ikincil']}; }}
QLabel#hfSeritGri {{ font-size: {YAZI['yardimci']}px; color: {R['metin']}; background: {R['yuksek']};
    border-radius: 10px; padding: 8px 10px; }}
QWidget#stSatir {{ background: transparent; border-radius: {OLCU['oge_yaricap']}px; }}
QWidget#stSatir:hover {{ background: {R['yuksek']}; }}
QWidget#stOzetSatir {{ background: transparent; border-top: 1px solid {R['ince_kenar']}; }}
QWidget#stOzetSatir[ilk="true"] {{ border-top: none; }}
QWidget#stTabloBasi {{ background: transparent; border-bottom: 1px solid {R['kenar']}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {R['iz']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {R['soluk']}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px; }}
QScrollBar::handle:horizontal {{ background: {R['iz']}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

    def _build_ui(self):
        """Prototip PC1: baslik satiri (donem cipleri + Maket | 2D), altinda iki sutun:
        solda buyuk grafik karti + ders tablosu, sagda (340 px) ozet, dagilim halkasi ve haftalik ayna.
        Dar pencerede sag sutun alta iner."""
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(self._qss())
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)

        self.kaydirma = QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setFrameShape(QFrame.NoFrame)
        self.kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydirma.viewport().setObjectName("tp")
        dis.addWidget(self.kaydirma)

        tutucu = _seffaf(QWidget())
        sar = QHBoxLayout(tutucu)
        self._sayfa_sar = sar
        sar.setContentsMargins(OLCU["sayfa_yatay"], OLCU["sayfa_dikey"], OLCU["sayfa_yatay"], OLCU["sayfa_dikey"])
        icerik = _seffaf(QWidget())
        icerik.setMaximumWidth(OLCU["icerik_azami"])
        self.content_layout = QVBoxLayout(icerik)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(14)
        sar.addWidget(icerik, 100)
        sar.addStretch(1)
        sar.setAlignment(icerik, Qt.AlignTop)
        self.kaydirma.setWidget(tutucu)

        self._baslik_bolumu()
        # iki sutunlu izgara (prototip .pc-grid: 1fr 340px, aralik 20)
        self.sol_sutun = _seffaf(QWidget())
        self.sol_duzen = QVBoxLayout(self.sol_sutun)
        self.sol_duzen.setContentsMargins(0, 0, 0, 0)
        self.sol_duzen.setSpacing(16)
        self.sag_sutun = _seffaf(QWidget())
        self.sag_duzen = QVBoxLayout(self.sag_sutun)
        self.sag_duzen.setContentsMargins(0, 0, 0, 0)
        self.sag_duzen.setSpacing(16)
        self.izgara = QGridLayout()
        self.izgara.setHorizontalSpacing(20)
        self.izgara.setVerticalSpacing(16)
        self.izgara.addWidget(self.sol_sutun, 0, 0, Qt.AlignTop)
        self.izgara.addWidget(self.sag_sutun, 0, 1, Qt.AlignTop)
        self.izgara.setColumnStretch(0, 1)
        self.sag_sutun.setFixedWidth(SAG_SUTUN)
        self.content_layout.addLayout(self.izgara)

        self._grafik_karti()
        self._metrik_kartlari()
        self._alt_satir()
        self._ayna_karti()
        self.sol_duzen.addStretch()
        self.sag_duzen.addStretch()
        self.content_layout.addStretch()
        self._gorunum_uygula()

    def _baslik_bolumu(self):
        self.baslik_kap = _seffaf(QWidget())
        self.baslik_izgara = QGridLayout(self.baslik_kap)
        self.baslik_izgara.setContentsMargins(0, 0, 0, 0)
        self.baslik_izgara.setHorizontalSpacing(OLCU["kart_boslugu"])
        self.baslik_izgara.setVerticalSpacing(12)
        sol = _seffaf(QWidget())
        sv = QVBoxLayout(sol)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(2)
        self.lbl_baslik = _etiket("\u0130statistikler", "stBaslik")
        self.lbl_alt_baslik = _etiket("", "stAltBaslik")
        sv.addWidget(self.lbl_baslik)
        sv.addWidget(self.lbl_alt_baslik)
        sv.addWidget(self._gun_gezgini_kur())
        self.sol_baslik = sol
        # Donem cipleri (prototip .chip) - mevcut donemlerin hepsi korunur
        self.donem_secici = SecimCubugu([(k, v) for k, v in DONEM_ADLARI.items()], stil="cip", baslangic="today")
        self.donem_secici.secildi.connect(self._set_range)
        self.filter_buttons = self.donem_secici.dugmeler        # eski ad korunur
        # Dar pencerede sayfa tasmasin diye secici KENDI yatay kutusunda kayar
        self.donem_kutusu = QScrollArea()
        self.donem_kutusu.setFrameShape(QFrame.NoFrame)
        self.donem_kutusu.setWidgetResizable(False)
        self.donem_kutusu.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.donem_kutusu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.donem_kutusu.viewport().setObjectName("tp")
        self.donem_kutusu.setWidget(self.donem_secici)
        # Maket | 2D anahtari (prototip .seg); secim QSettings'te (veritabanina yazilmaz)
        self.gorunum_secici = SecimCubugu(GORUNUMLER, stil="seg", baslangic=self._gorunum, oklarla=True)
        self.gorunum_secici.setAccessibleName("G\xf6r\xfcn\xfcm")
        self.gorunum_secici.secildi.connect(self._gorunum_degisti)
        self.baslik_sag = _seffaf(QWidget())
        bs = QHBoxLayout(self.baslik_sag)
        bs.setContentsMargins(0, 0, 0, 0)
        bs.setSpacing(16)
        bs.addWidget(self.donem_kutusu, 0, Qt.AlignVCenter)
        bs.addWidget(self.gorunum_secici, 0, Qt.AlignVCenter)
        self.baslik_izgara.addWidget(sol, 0, 0)
        self.baslik_izgara.addWidget(self.baslik_sag, 0, 1, Qt.AlignRight | Qt.AlignVCenter)
        self.baslik_izgara.setColumnStretch(0, 1)
        self.content_layout.addWidget(self.baslik_kap)

    def _gun_gezgini_kur(self):
        """Bugun donemindeki kucuk gun gezgini: \u2039 tarih \u203a. Tarihe tiklayinca kucuk takvim acilir.
        Alt baslik satirinin yerini alir, yani ek yer kaplamaz; diger donemlerde gizlidir."""
        self.gun_gezgini = _seffaf(QWidget())
        h = QHBoxLayout(self.gun_gezgini)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.btn_gun_geri = QToolButton()
        self.btn_gun_geri.setObjectName("stGunOk")
        self.btn_gun_geri.setText("\u2039")
        self.btn_gun_geri.setToolTip("\u00d6nceki g\u00fcn")
        self.btn_gun_geri.setAccessibleName("\u00d6nceki g\u00fcn")
        self.btn_gun_geri.clicked.connect(lambda: self._gun_kaydir(-1))
        self.btn_gun_tarih = QToolButton()
        self.btn_gun_tarih.setObjectName("stGunTarih")
        self.btn_gun_tarih.setToolTip("Tarih se\u00e7")
        self.btn_gun_tarih.setPopupMode(QToolButton.InstantPopup)
        self.btn_gun_ileri = QToolButton()
        self.btn_gun_ileri.setObjectName("stGunOk")
        self.btn_gun_ileri.setText("\u203a")
        self.btn_gun_ileri.setToolTip("Sonraki g\u00fcn")
        self.btn_gun_ileri.setAccessibleName("Sonraki g\u00fcn")
        self.btn_gun_ileri.clicked.connect(lambda: self._gun_kaydir(1))
        for b in (self.btn_gun_geri, self.btn_gun_tarih, self.btn_gun_ileri):
            b.setCursor(Qt.PointingHandCursor)
        # Kucuk takvim (acilir menude); ileri tarih secilemez
        self.gun_takvimi = QCalendarWidget()
        self.gun_takvimi.setLocale(QLocale(QLocale.Turkish, QLocale.Turkey))
        self.gun_takvimi.setFirstDayOfWeek(Qt.Monday)
        self.gun_takvimi.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.gun_takvimi.setGridVisible(False)
        self.gun_takvimi.clicked.connect(self._takvimden_sec)
        self.gun_takvimi.activated.connect(self._takvimden_sec)          # klavye: Enter
        self.gun_menusu = QMenu(self.btn_gun_tarih)
        eylem = QWidgetAction(self.gun_menusu)
        eylem.setDefaultWidget(self.gun_takvimi)
        self.gun_menusu.addAction(eylem)
        self.gun_menusu.aboutToShow.connect(self._takvimi_hazirla)
        self.btn_gun_tarih.setMenu(self.gun_menusu)
        h.addWidget(self.btn_gun_geri)
        h.addWidget(self.btn_gun_tarih)
        h.addWidget(self.btn_gun_ileri)
        h.addStretch()
        self.gun_gezgini.setVisible(False)
        return self.gun_gezgini

    def _metrik_karti(self, baslik, cubuk=False, ilk=False):
        """Sag sutundaki ozet kartinin bir satiri (prototip .list-row): solda ad + aciklama, sagda es aralikli deger."""
        satir = _seffaf(QWidget())
        satir.setObjectName("stOzetSatir")
        satir.setAttribute(Qt.WA_StyledBackground, True)
        satir.setProperty("ilk", "true" if ilk else "false")
        lay = QVBoxLayout(satir)
        lay.setContentsMargins(0, 10, 0, 10)
        lay.setSpacing(4)
        ust = QHBoxLayout()
        ust.setSpacing(8)
        sol = QVBoxLayout()
        sol.setSpacing(2)
        t = _etiket(baslik, "stGovde")
        a = _etiket("", "stYardimci", wrap=True)
        sol.addWidget(t)
        v = _etiket("\u2014", "stDegerSatir")
        v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        ust.addLayout(sol, 1)
        ust.addWidget(v, 0, Qt.AlignRight | Qt.AlignTop)
        lay.addLayout(ust)
        sonuc = {"widget": satir, "title": t, "value": v, "sub": a}
        if cubuk:
            lay.addSpacing(4)
            c = IlerlemeCubugu(0)
            lay.addWidget(c)
            sonuc["bar"] = c
        else:
            sol.addWidget(a)
        return sonuc

    def _metrik_kartlari(self):
        # "Toplam calisma" buyuk grafik kartinin basinda (prototip PC1); digerleri sag sutunda tek ozet kartinda
        self.ozet_karti, ol = _kart()
        ol.setSpacing(0)
        ol.addWidget(_etiket("\xd6zet", "stKartBaslik"))
        ol.addSpacing(4)
        self.card_avg = self._metrik_karti("G\xfcnl\xfck ortalama", ilk=True)
        self.card_longest = self._metrik_karti("En uzun g\xfcn")
        self.card_goal = self._metrik_karti("Hedef oran\u0131", cubuk=True)
        for k in (self.card_avg, self.card_longest, self.card_goal):
            ol.addWidget(k["widget"])
        self._kartlar = [self.card_total, self.card_avg, self.card_longest, self.card_goal]
        self.sag_duzen.addWidget(self.ozet_karti)

    def _grafik_karti(self):
        kart, lay = _kart(OLCU["kart_ic_bosluk"] + 2)
        self.grafik_karti = kart
        lay.setSpacing(10)
        # ust: toplam calisma (es aralikli, buyuk) + sagda gunluk ortalama / en cok calisilan
        ust = QHBoxLayout()
        ust.setSpacing(OLCU["kart_boslugu"])
        sol = QVBoxLayout()
        sol.setSpacing(2)
        t = _etiket("Toplam \xe7al\u0131\u015fma", "stEtiket")
        v = _etiket("\u2014", "stDegerBuyuk")
        a = _etiket("", "stYardimci", wrap=True)
        sol.addWidget(t)
        sol.addWidget(v)
        sol.addWidget(a)
        toplam_kap = _seffaf(QWidget())
        toplam_kap.setLayout(sol)
        self.card_total = {"widget": toplam_kap, "title": t, "value": v, "sub": a}
        ust.addWidget(toplam_kap, 1)
        self.lbl_grafik_sag = _etiket("", "stYardimci")
        self.lbl_grafik_sag.setAlignment(Qt.AlignRight | Qt.AlignTop)
        ust.addWidget(self.lbl_grafik_sag, 0, Qt.AlignRight | Qt.AlignTop)
        lay.addLayout(ust)
        # grafik basligi: ad + donem/birim; 2D kipinde Dalga / Sutun / Alan secici
        orta = QHBoxLayout()
        orta.setSpacing(OLCU["kart_boslugu"])
        baslik = QVBoxLayout()
        baslik.setSpacing(2)
        baslik.addWidget(_etiket("\xc7al\u0131\u015fma yo\u011funlu\u011fu", "stKartBaslik"))
        self.lbl_grafik_alt = _etiket("", "stYardimci", wrap=True)
        baslik.addWidget(self.lbl_grafik_alt)
        orta.addLayout(baslik, 1)
        self.tur_secici = SecimCubugu(GRAFIK_TURLERI, stil="tur", baslangic=self._grafik_turu, oklarla=True)
        self.tur_secici.secildi.connect(self._tur_degisti)
        orta.addWidget(self.tur_secici, 0, Qt.AlignTop)
        lay.addLayout(orta)
        self.maket = MaketGrafik()
        self.maket.secildi.connect(self._ders_secildi)
        lay.addWidget(self.maket)
        self.grafik = DalgaGrafik()
        self.grafik.tur_ayarla(self._grafik_turu)
        lay.addWidget(self.grafik)
        self.lejant = DersLejanti()
        self.lejant.secildi.connect(self._ders_secildi)
        lay.addWidget(self.lejant)
        self.lbl_grafik_ipucu = _etiket("", "stYardimci", wrap=True)
        lay.addWidget(self.lbl_grafik_ipucu)
        self.sol_duzen.addWidget(kart)

    def _alt_satir(self):
        # --- halka karti (sag sutun)
        self.halka_karti, hl = _kart()
        hl.addWidget(_etiket("Derslere g\xf6re da\u011f\u0131l\u0131m", "stKartBaslik"))
        govde = QHBoxLayout()
        govde.setSpacing(OLCU["bolum_boslugu"])
        self.halka = Halka()
        self.halka.setAccessibleName("Derslere g\xf6re da\u011f\u0131l\u0131m halkas\u0131")
        govde.addWidget(self.halka, 0, Qt.AlignTop)
        self.donut_liste = QVBoxLayout()
        self.donut_liste.setSpacing(8)
        govde.addLayout(self.donut_liste, 1)
        hl.addLayout(govde)
        self.lbl_en_cok = _etiket("", "stYardimci", wrap=True)
        hl.addWidget(self.lbl_en_cok)

        # --- tablo karti (sol sutun, grafigin altinda)
        self.tablo_karti, tl = _kart()
        tl.addWidget(_etiket("Ders bazl\u0131 detay", "stKartBaslik"))
        self.tablo_kaydirma = QScrollArea()
        self.tablo_kaydirma.setWidgetResizable(True)
        self.tablo_kaydirma.setFrameShape(QFrame.NoFrame)
        self.tablo_kaydirma.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tablo_kaydirma.viewport().setObjectName("tp")
        tablo_ic = _seffaf(QWidget())
        tablo_ic.setMinimumWidth(TABLO_MIN_GENISLIK)
        self.table_container = QVBoxLayout(tablo_ic)
        self.table_container.setContentsMargins(0, 0, 0, 0)
        self.table_container.setSpacing(2)
        self.tablo_kaydirma.setWidget(tablo_ic)
        self.tablo_kaydirma.setAccessibleName("Ders bazl\u0131 detay tablosu")
        tl.addWidget(self.tablo_kaydirma)

        self.sol_duzen.addWidget(self.tablo_karti)
        self.sag_duzen.addWidget(self.halka_karti)

    def _ayna_karti(self):
        """Haftalik ayna \xb7 durtu haritasi (Haftam'daki kartin aynisi; veri telefondan gelen gunluk sayilar)."""
        self.ayna_karti = None
        try:
            from ui.pages.haftalik_ayna import HaftalikAynaKarti
            self.ayna_karti = HaftalikAynaKarti(self.services)
        except Exception as e:                       # noqa: BLE001  kart acilamazsa sayfa yine acilir
            _log.warning(f"[\u0130statistikler] haftal\u0131k ayna kart\u0131 kurulamad\u0131: {e}")
            return
        self.sag_duzen.addWidget(self.ayna_karti)
