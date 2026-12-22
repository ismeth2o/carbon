"""Site engeli: ana sayfa ve ders sirasi gorunumu (tasarim spec-II: B2 rozet + panel, C2 halka kalkani + kapatma penceresi).

- kapatma_penceresi_ac(sunucu, ebeveyn): "Bu ders için engeli kapat…" penceresi (30 sn bosalan halka -> karar -> son onay).
  Ayarlar bolumu (gorunum.py) da bunu cagirir.
- rozet_kur(sunucu, sayfa): tarih satirinin sag ucuna rozet koyar (ana_gorunum.baslik_ogesi_ekle), halkadaki kalkani
  ve 4 sn'lik altyazi bildirimlerini yonetir.
Tum kararlar sunucu.ListeSunucusu'nda; bu dosya yalniz gosterir. Renk/olcu yalniz ui/tokens.py'den.
"""
import time


from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QDialog, QToolButton

# Kâğıt: DURUM_ASIM bu modulde yalniz yazi/simge rengi; acik zeminde okunur koyu ton kullanilir
from ui.tokens import (
    COLORS as C, DURUM_ASIM_YAZI as DURUM_ASIM, FONTS as F, RADIUS as R, SIZES as Z, SPACING as S, TYPO)
from ui.duz_metin import ipucu_ayarla
from .gorunum_ders_ortak import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    _log, BEKLEME_METNI, SILINDI_METNI, KAPATILDI_BILDIRIMI, AYAR_ANAHTARI, AYARLAR_SAYFASI, PANEL_EN_COK_SATIR,
    _NS, _YEREL_SVG, simge_pixmap, kadar, _guvenli, _dinle, _birak, _yeniden_bicimle, _ders_adi)
from .gorunum_kapatma import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    GeriSayimHalkasi, _PENCERE_QSS, METINLER, KapatmaPenceresi, _ACIK_PENCERELER, acik_pencere,
    kapatma_penceresi_ac, pencereleri_kapat, ayarlara_git, _bolume_kaydir)
from .gorunum_panel_icerigi import panel_icerigi, BLOK_NEDENLERI, _blok  # noqa: F401
from .gorunum_panel import _PANEL_QSS, _isaret_pixmap, SiteEngelPaneli  # noqa: F401


# ================================================================================= B2 · rozet (spec-II 1)
_ROZET_QSS = f"""
QToolButton#siteEngelRozeti {{ background: {C["fill"]}; color: {C["text_secondary"]}; border: 0;
    border-radius: {R["btn_sm"]}px; padding: 0 {S["xs"]}px; font-size: {F["size_hint"]}px;
    min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px; }}
QToolButton#siteEngelRozeti:hover {{ background: {C["fill_hover"]}; color: {C["text_primary"]}; }}
QToolButton#siteEngelRozeti:pressed {{ background: {C["fill_pressed"]}; }}
QToolButton#siteEngelRozeti[acik="true"] {{ background: {C["bg_selected"]}; color: {C["text_primary"]}; }}
QToolButton#siteEngelRozeti[durum="sorun"] {{ color: {DURUM_ASIM}; }}
QToolButton#siteEngelRozeti:focus {{ border: 1px solid {C["focus"]}; }}
"""


def rozet_metni(d, kapatildi):
    """(rozet yazisi, ipucu). d = sunucu.rozet_durumu()."""
    tur = d.get("tur", "kapali")
    bitis = d.get("bitis")
    if tur == "engelli" and not kapatildi:
        ipucu = d.get("metin") or f"Site engeli açık · {d.get('sayi', 0)} site"
        return str(d.get("sayi", 0)), ipucu + (f" · {kadar(bitis)}" if bitis else "")
    if tur == "takvim":                              # saatli engel
        return str(d.get("sayi", 0)), d.get("metin") or "Saatli engel açık"
    if tur == "elle":                                # spec-IV 7
        return str(d.get("sayi", 0)), (f"Site engeli açık · {d.get('sayi', 0)} site · "
                                       + (kadar(bitis) if bitis else "sen kapatana kadar"))
    if tur == "sorun":
        return "Sorun", d.get("metin") or "Site engeli şu an çalışmıyor"
    if tur == "kurulu_degil":
        return "Kapalı", d.get("metin") or "Site engeli kapalı · yardımcı kurulu değil"
    if kapatildi:
        return "Kapalı", "Site engeli bu ders için kapalı · ders bitince açılır"
    return "Kapalı", d.get("metin") or "Site engeli · ders başlayınca açılır"


def halka_kalkani(d, kapatildi):
    """(durum, ipucu) RingTimer.set_kalkan icin; halka yalniz oturum surerken cizer."""
    tur = d.get("tur")
    if tur == "engelli" and not kapatildi:
        bitis = d.get("bitis")
        return "acik", f"{d.get('sayi', 0)} site engelli" + (f" · {kadar(bitis)}" if bitis else "")
    if tur == "takvim":
        return "acik", d.get("metin") or "Saatli engel açık"
    if tur == "sorun":
        return "sorun", "Site engeli şu an çalışmıyor"
    return None, ""


class SiteEngelRozeti(QToolButton):
    YOKLAMA_MS = 5000

    def __init__(self, sunucu, sayfa=None, parent=None):
        super().__init__(parent)
        self.sunucu = sunucu
        self.sayfa = sayfa
        self.panel = None
        self._panel_kapanis = 0.0
        self._hover = False
        self._son = None
        self._bildirilen = None                      # gosterilmis bekleyen anahtarlar (None = ilk okuma)
        self._kapatildi_onceki = None
        self._bekleyen_bildirim = None
        self.setObjectName("siteEngelRozeti")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)             # odak cercevesi yalniz klavyeyle gelince
        self.setCheckable(False)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(14, 14))
        self.setFixedHeight(Z["button_height_sm"])
        self.setStyleSheet(_ROZET_QSS)
        self.setProperty("acik", False)
        self.setProperty("durum", "")
        f = self.font()
        f.setFamilies(TYPO["family_tabular"])
        try:
            f.setFeature("tnum", 1)
        except Exception:                            # noqa: BLE001
            pass
        self.setFont(f)
        self.clicked.connect(self.panel_ac_kapat)
        _dinle(sunucu, self.yenile)
        self.zaman = QTimer(self)                    # yedek yoklama (yardimcinin yaniti birkac sn sonra gelir)
        self.zaman.setInterval(self.YOKLAMA_MS)
        self.zaman.timeout.connect(self._yokla)
        self.zaman.start()
        if sayfa is not None:
            sayfa.installEventFilter(self)
        fn = self.yenile                             # kaldir() cagrilmadan silinirse de dinleyici birakilir
        self.destroyed.connect(lambda *_: _birak(sunucu, fn))
        self.yenile()
        QTimer.singleShot(0, self.yenile)            # halka sayfa kurulunca olusur

    # ---- durum
    def _yokla(self):
        tazele = getattr(self.sunucu, "tazele", None)
        if tazele is None or not _guvenli(tazele, False):
            self.yenile()

    def halka(self):
        r = getattr(self.sayfa, "circular_timer", None) if self.sayfa is not None else None
        return r if r is not None and hasattr(r, "set_kalkan") else None

    def _ikon_rengi(self):
        if self.property("durum") == "sorun":
            return DURUM_ASIM
        if self._hover or self.property("acik"):
            return C["text_primary"]
        return C["text_secondary"]

    def _ikon_yenile(self):
        self.setIcon(QIcon(simge_pixmap("kalkan", 14, self._ikon_rengi())))

    def yenile(self):
        try:
            d = _guvenli(self.sunucu.rozet_durumu, None)
            if d is None:
                return
            kapatildi = bool(_guvenli(self.sunucu.ders_icin_kapatildi, False))
            metin, ipucu = rozet_metni(d, kapatildi)
            durum = "sorun" if d.get("tur") == "sorun" else ""
            yeni = (metin, ipucu, durum)
            if yeni != self._son:                    # metin degismedikce yeniden cizilmez
                self._son = yeni
                self.setText(metin)
                ipucu_ayarla(self, ipucu)
                self.setAccessibleName(ipucu)
                self.setProperty("durum", durum)
                _yeniden_bicimle(self)
                self._ikon_yenile()
            h = self.halka()
            if h is not None:
                h.set_kalkan(*halka_kalkani(d, kapatildi))
            self._bildirimleri_denetle(kapatildi)
            if self.panel is not None and self.panel.isVisible():
                self.panel.doldur()
        except RuntimeError:                         # silinmis widget
            _birak(self.sunucu, self.yenile)

    def _bekleyen_anahtarlar(self):
        anahtarlar = set()
        for g in _guvenli(self.sunucu.grup_satirlari, []) or []:
            for cihaz, b in (g.get("bekleyen") or {}).items():
                if b:
                    anahtarlar.add((g.get("kimlik"), cihaz))
        d = _guvenli(self.sunucu.rozet_durumu, {}) or {}
        if d.get("tur") == "engelli" and not _guvenli(self.sunucu.acik, True):
            anahtarlar.add(("ana", "anahtar"))
        return anahtarlar

    def _bildirimleri_denetle(self, kapatildi):
        anahtarlar = self._bekleyen_anahtarlar()
        if self._bildirilen is not None and anahtarlar - self._bildirilen:
            self._bekleyen_bildirim = BEKLEME_METNI
        self._bildirilen = anahtarlar
        if self._kapatildi_onceki is False and kapatildi:
            self._bekleyen_bildirim = KAPATILDI_BILDIRIMI
        self._kapatildi_onceki = kapatildi
        h = self.halka()
        gorunur = (self.sayfa if self.sayfa is not None else self).isVisible()
        if self._bekleyen_bildirim and h is not None and gorunur:
            h.goster_gecici(self._bekleyen_bildirim, 4000)
            self._bekleyen_bildirim = None

    def eventFilter(self, obj, e):
        if obj is self.sayfa and e.type() == QEvent.Show:      # Ana menuye donus: bekleyen bildirim gosterilir
            QTimer.singleShot(0, self.yenile)
        return False

    # ---- panel
    def panel_ac_kapat(self):
        if self.panel is not None and self.panel.isVisible():
            self.panel.close()
            return
        if time.monotonic() - self._panel_kapanis < 0.25:      # Popup rozete basinca zaten kapandi
            return
        if self.panel is None:
            self.panel = SiteEngelPaneli(self.sunucu, self)
        else:
            self.panel.doldur()
        self.panel.konumla()
        self.setProperty("acik", True)
        _yeniden_bicimle(self)
        self._ikon_yenile()
        self.panel.show()

    def panel_kapandi(self):
        self._panel_kapanis = time.monotonic()
        self.setProperty("acik", False)
        _yeniden_bicimle(self)
        self._ikon_yenile()
        self.setFocus()

    # ---- fare
    def enterEvent(self, e):
        self._hover = True
        self._ikon_yenile()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._ikon_yenile()
        super().leaveEvent(e)

    def kaldir(self):
        """Eklenti kapatilirken: dinleyici, yoklama, halka kalkani ve panel temizlenir; rozet silinir."""
        try:
            self.zaman.stop()
            _birak(self.sunucu, self.yenile)
            h = self.halka()
            if h is not None:
                h.set_kalkan(None)
            if self.sayfa is not None:
                self.sayfa.removeEventFilter(self)
                odak = getattr(self.sayfa, "_odak_ogeleri", None)
                if odak is not None and self in odak:
                    odak.remove(self)
                for liste in (getattr(self.sayfa, "_baslik_ogeleri", None),):
                    if liste is not None and self in liste:
                        liste.remove(self)
            if self.panel is not None:
                self.panel.close()
                self.panel.deleteLater()
            self.hide()
            self.deleteLater()
        except RuntimeError:
            pass


def rozet_kur(sunucu, sayfa, kayit=None):
    """UST_YUVA fabrikasi: rozeti tarih satirina koyar ve None doner (ust yuvaya oge eklenmez).
    kayit: olusturulan rozetlerin eklenecegi liste (temizlik icin)."""
    from ui.pages.ana import ana_gorunum as ag
    if getattr(sayfa, "baslik_satiri", None) is None or not hasattr(ag, "baslik_ogesi_ekle"):
        return None
    r = SiteEngelRozeti(sunucu, sayfa)
    ag.baslik_ogesi_ekle(sayfa, r)
    if kayit is not None:
        kayit.append(r)
    return None
