"""Program sayfasi - sabit haftalik calisma plani + mola kilidi gorunumu.

Veri: services/program_servisi.py. Ders listesi ve oturum sureleri MEVCUT servislerden okunur (salt okuma).
Renk/olcu: ui/tokens.py (RENK asagida tokens'tan turetilir; eski adlar uyum icin korunur).
Kucuk cizim parcalari program_gorsel.py, pencereler program_dialoglari.py icindedir.
Sayac/kamera/mola mantigina dokunmaz.
"""
import logging
from datetime import date, timedelta

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

from ui.arayuz_ayarlari import arayuz_ayarlari
from ui.pages.program_gorsel import AILE, BUGUN_ZEMIN, dugme_qss, ikon
from ui.tokens import COLORS as C, RADIUS, TYPO, kart_qss
from services.program_servisi import (
    ProgramServisi, SEVIYE_ACIKLAMALARI, SEVIYE_ACIKLAMALARI_UYARLANIR, ZORLAMA_SEVIYELERI, pazartesi_bul,
)
from ui.pages.program_cizimleri import ProgramCizimleri
from ui.pages.program_yardimci import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    RENK, YEDEK_RENKLER, GUN_KISA, AY_UZUN, AY_KISA, TABLO_MIN_GENISLIK, ICERIK_AZAMI, SATIR_H, dk_yaz,
    kalan_yaz, hafta_etiketi, _rgb, _lum, kontrast, ders_rengi, _alfa, _ikon, _etiket, _seffaf, _temizle,
    _nokta, _seviye_kisa)
from ui.duz_metin import ipucu_ayarla
from ui.pages.gun_takibi import GunTakibi
from ui.pages.program_kurulum import ProgramKurulumu

_log = logging.getLogger("derstakip.ui.pages.program_page")


# ----------------------------------------------------------------------------- sayfa
class ProgramPage(ProgramKurulumu, ProgramCizimleri, QWidget):
    """ProgramPage(services, program=None, ihtiyac_molasi=None, ayarlar=None)

    ihtiyac_molasi: Ana Menu'deki MEVCUT ihtiyac molasi isleyicisi (callable) - 'İhtiyaç molası' dugmesi onu cagirir.
    """

    def __init__(self, services=None, program=None, ihtiyac_molasi=None, ayarlar=None):
        super().__init__()
        self.services = services
        self.program = program if program is not None else (ProgramServisi.servislerden(services) if services else None)
        self._ihtiyac_molasi = ihtiyac_molasi
        self._ayarlar = ayarlar if ayarlar is not None else arayuz_ayarlari()
        self._gun = GunTakibi(lambda: pazartesi_bul(self._bugun()))
        self._hafta = self._gun.bugun
        self._renkler = {}
        self._yigin = False
        self._tablo_dersleri = []
        self.saatler = self._saat_servisi_kur(services)
        self.saat_karti = None
        self._build_ui()
        self.yenile()

    # ------------------------------------------------------------------ stil
    def _qss(self):
        return f"""
ProgramPage {{ background: {C['bg_window']}; }}
ProgramPage QLabel {{ background: transparent; color: {C['text_primary']}; font-family: {AILE}; font-size: 13px; }}
QWidget#tp {{ background: transparent; }}
QLabel#pBaslik {{ font-size: 20px; font-weight: 600; }}
QLabel#pAltYazi {{ font-size: 13px; color: {C['text_secondary']}; }}
QLabel#pKartBaslik {{ font-size: 14px; font-weight: 600; }}
QLabel#pYardimci {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#pGovde {{ font-size: 13px; }}
QLabel#pGovdeKalin {{ font-size: 13px; font-weight: 600; }}
QLabel#pHaftaEtiket {{ font-size: 13px; font-weight: 600; }}
QLabel#pGunKisa {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#pGunBugun {{ font-size: 12px; color: {C['text_primary']}; font-weight: 600; }}
QLabel#pGunTarih {{ font-size: 15px; font-weight: 600; }}
QLabel#pGunDurum {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#pSoluk {{ font-size: 13px; color: {C['text_muted']}; }}
QLabel#pToplam {{ font-size: 12px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#pToplamSoluk {{ font-size: 12px; color: {C['text_muted']}; }}
QLabel#pBuyuk {{ font-size: 15px; font-weight: 600; }}
QLabel#pKilitBaslik {{ font-size: 14px; font-weight: 600; }}
QLabel#pBosBaslik {{ font-size: 15px; font-weight: 600; }}
QLabel#pRozet {{ font-size: 12px; font-weight: 600; color: {C['ink']}; background: {C['bg_selected']};
                 border-radius: 10px; padding: 3px 10px; }}
QLabel#pIkonKutu {{ background: {C['bg_selected']}; border-radius: {RADIUS['md']}px; }}
QLabel#pBosIkon {{ background: {C['bg_selected']}; border-radius: {RADIUS['lg']}px; }}
QFrame#pKart {{ {kart_qss()} }}
QFrame#pBugunTint {{ background: {BUGUN_ZEMIN}; border: none; border-radius: {RADIUS['btn']}px; }}
QFrame#pAyirici {{ background: {C['border']}; border: none; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['border_strong']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {C['text_muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px; }}
QScrollBar::handle:horizontal {{ background: {C['border_strong']}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
""" + dugme_qss("p")

    def _bugun(self):
        return self.program.bugun() if self.program else date.today()

    # ------------------------------------------------------------------ arayuz
    def _btn(self, metin, ad, ipucu=""):
        b = QPushButton(metin)
        b.setObjectName(ad)
        b.setFocusPolicy(Qt.TabFocus)                 # odak halkasi yalnizca klavyede (focus-visible)
        b.setCursor(Qt.PointingHandCursor)
        if ipucu:
            ipucu_ayarla(b, ipucu)
        return b

    def _ikon_btn(self, tur, ipucu, ad="pIkon", boyut=32, ikon_boyut=16):
        b = self._btn("", ad, ipucu)
        b.setFixedSize(boyut, boyut)
        b.setIcon(ikon(tur, C["text_primary"] if ad == "pIkon" else C["text_secondary"], ikon_boyut))
        b.setIconSize(QSize(ikon_boyut, ikon_boyut))
        b.setAccessibleName(ipucu)
        return b

    def _kart(self):
        k = QFrame()
        k.setObjectName("pKart")
        lay = QVBoxLayout(k)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        return k, lay

    # ---- Planli saatler (ui/pages/program_saatleri.py; kart hata verirse sayfa calismayi surdurur)
    @staticmethod
    def _saat_servisi_kur(services):
        if services is None or getattr(services, "db", None) is None:
            return None
        try:
            from services.planli_saat_servisi import PlanliSaatServisi
            return PlanliSaatServisi.servislerden(services)
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[PlanliSaat] baslatilamadi: {e}")
            return None

    def _saat_karti_kur(self):
        if self.saatler is None:
            return
        try:
            from ui.pages.program_saatleri import SaatlerKarti
            self.saat_karti = SaatlerKarti(self, self.saatler)
            self.icerik_layout.addWidget(self.saat_karti)
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[PlanliSaat] kart kurulamadi: {e}")
            self.saat_karti = None

    def _saatleri_ciz(self, dersler, bugun):
        if self.saat_karti is None:
            return
        try:
            self.saat_karti.yenile(dersler, bugun)
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[PlanliSaat] cizilemedi: {e}")

    # ------------------------------------------------------------------ yerlesim
    def _kenar(self):
        return 32 if self.width() >= 560 else 16

    def resizeEvent(self, e):
        super().resizeEvent(e)
        g = self.width()
        kenar = self._kenar()
        self._sar.setContentsMargins(kenar, 24, kenar, 24)
        yigin = g < 900
        if yigin != self._yigin:
            self._yigin = yigin
            self.alt_izgara.removeWidget(self.bugun_karti)
            self.alt_izgara.removeWidget(self.kilit_karti)
            if yigin:
                self.alt_izgara.addWidget(self.bugun_karti, 0, 0)
                self.alt_izgara.addWidget(self.kilit_karti, 1, 0)
                self.alt_izgara.setColumnStretch(0, 1)
                self.alt_izgara.setColumnStretch(1, 0)
            else:
                self.alt_izgara.addWidget(self.bugun_karti, 0, 0)
                self.alt_izgara.addWidget(self.kilit_karti, 0, 1)
                self.alt_izgara.setColumnStretch(0, 3)
                self.alt_izgara.setColumnStretch(1, 2)
        dar_ust = g < 720
        if getattr(self, "_hafta_ust_dar", None) != dar_ust:
            self._hafta_ust_dar = dar_ust
            self.hafta_ust.removeWidget(self.ozet_kap)
            if dar_ust:
                self.hafta_ust.addWidget(self.ozet_kap, 1, 0, Qt.AlignLeft)
            else:
                self.hafta_ust.addWidget(self.ozet_kap, 0, 1, Qt.AlignRight)
        self._tablo_yuksekligi()
        alta = g < 720
        if getattr(self, "_baslik_alta", None) != alta:
            self._baslik_alta = alta
            self.baslik_izgara.removeWidget(self._baslik_sag)
            if alta:
                self.baslik_izgara.addWidget(self._baslik_sag, 1, 0, Qt.AlignLeft)
            else:
                self.baslik_izgara.addWidget(self._baslik_sag, 0, 1, Qt.AlignRight | Qt.AlignVCenter)

    def showEvent(self, e):
        super().showEvent(e)
        self.yenile()
        self._zamanlayici.start()           # ilerleme/gece yarisi icin 30 sn'de bir tazele (yalniz gorunurken)

    def gun_degisti(self):
        self.yenile()

    def hideEvent(self, e):
        self._zamanlayici.stop()
        super().hideEvent(e)

    # ------------------------------------------------------------------ eylemler
    def hafta_kaydir(self, delta):
        self._hafta = self._hafta + timedelta(weeks=delta)
        self.yenile()

    def bu_haftaya_don(self):
        self._hafta = pazartesi_bul(self._bugun())
        self.yenile()

    def _ihtiyac_molasi_tikla(self):
        if self._ihtiyac_molasi:
            self._ihtiyac_molasi()           # MEVCUT isleyici; kilitliyken de calisir

    def zorlama_seviyesi(self):
        from core.ayar_gevsetme import etkin_deger
        return str(etkin_deger(self._ayarlar, "program/zorlama_seviyesi", "orta"))

    def _seviye_secildi(self, anahtar):
        from ui.pages.program_dialoglari import seviye_kaydet
        seviye_kaydet(self, anahtar)

    # Duzenleme/iptal/seviye pencereleri program_dialoglari.py'de
    def programi_duzenle(self):
        from ui.pages.program_dialoglari import programi_duzenle_ac
        programi_duzenle_ac(self)

    def bugunu_duzenle(self):
        from ui.pages.program_dialoglari import bugunu_duzenle_ac
        bugunu_duzenle_ac(self)

    def bugunu_iptal_et(self):
        from ui.pages.program_dialoglari import bugunu_iptal_et_ac
        bugunu_iptal_et_ac(self)

    def seviye_degistir(self):
        from ui.pages.program_dialoglari import seviye_degistir_ac
        seviye_degistir_ac(self)

    # ------------------------------------------------------------------ veri
    def _dersler(self):
        try:
            return list(self.services.courses.list_active())
        except Exception:
            return []

    def _renk(self, ders):
        cid = ders["id"]
        if cid not in self._renkler:
            self._renkler[cid] = ders_rengi(ders.get("color"), RENK["kart"], len(self._renkler))
        return self._renkler[cid]

    def yenile(self):
        if not self.program:
            return
        bugun = self._bugun()                      # yalniz okur: borc devri gun_degisti olayinda (ui/main_window)
        gecerli_pzt = pazartesi_bul(bugun)
        self._hafta = self._gun.guncelle(self._hafta)      # hafta donduyse ve gecerli haftadaysa yeni haftaya gec
        self.lbl_hafta.setText(hafta_etiketi(self._hafta))
        baska = self._hafta != gecerli_pzt
        self.btn_bu_hafta.setVisible(baska)
        self.btn_bu_hafta.setEnabled(baska)
        gecmis = self._hafta < gecerli_pzt
        dersler = self._dersler()
        self._tablo_dersleri = dersler
        hafta = self.program.hafta_plani(self._hafta)
        ilk = not any(hafta["planlar"]) and not self.program.sablon_hedefleri(max(self._hafta, gecerli_pzt))
        self._ilk = ilk
        self.lbl_alt_yazi.setText("Henüz program yok" if ilk else "Sabit · her hafta tekrarlanır")
        self.btn_duzenle.setText("Program oluştur" if ilk else "Programı düzenle")
        self.btn_duzenle.setEnabled(not gecmis and bool(dersler))
        self.btn_duzenle.setToolTip("Geçmiş haftalar değiştirilemez." if gecmis
                                    else ("" if dersler else "Önce ders ekle."))
        self._tabloyu_ciz(dersler, hafta, bugun, ilk)
        self._bugunu_ciz(dersler, bugun)
        self._saatleri_ciz(dersler, bugun)
        sv = self.zorlama_seviyesi()
        self.seg_seviye.sec(sv)
        self.lbl_seviye.setText(dict((k, ad) for k, ad, _ in ZORLAMA_SEVIYELERI).get(sv, "Orta"))
        aciklamalar = SEVIYE_ACIKLAMALARI_UYARLANIR if self._uyarlanir() else SEVIYE_ACIKLAMALARI
        tam = aciklamalar.get(sv, aciklamalar["orta"])
        self.lbl_seviye_aciklama.setText(tam)
        self.lbl_seviye_ozet.setText(_seviye_kisa(tam))

    def _uyarlanir(self):
        f = getattr(self.program, "uyarlanir_mi", None)
        return bool(f()) if callable(f) else False

    def eventFilter(self, nesne, olay):
        if nesne is getattr(self, "tablo_ic", None) and olay.type() in (QEvent.LayoutRequest, QEvent.Resize, QEvent.Show):
            self._tablo_yuksekligi()
        return super().eventFilter(nesne, olay)

    def _tablo_yuksekligi(self):
        """Tablo kutusu TUM satirlari gostermeli (dikey kaydirma yok). Yatay kayiyorsa cubuk payi eklenir."""
        kenar = self._kenar()
        tasar = (self.width() - 2 * kenar - 32 - 14) < TABLO_MIN_GENISLIK
        h = self.tablo_izgara.sizeHint().height() + (14 if tasar else 2)
        if h != self._tablo_h:
            self._tablo_h = h
            self.tablo_kaydirma.setFixedHeight(h)

    def _ayirici(self):
        f = QFrame()
        f.setObjectName("pAyirici")
        f.setFixedHeight(1)
        return f
