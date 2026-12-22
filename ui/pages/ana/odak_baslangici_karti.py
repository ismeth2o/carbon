"""Asama 3 fikir 3 (B3): ana sayfada "odak saati" karti + denetleyici (Qt). Karar mantigi services/odak_baslangici.py.

Windows tepsi balonu (QSystemTrayIcon.showMessage) eylem dugmesi tasiyamaz: bu yuzden bildirim uc yoldan gider
1) tepsi balonu (pencere gizliyken de gorunur; tiklayinca pencere one gelir),
2) Bildirimler sayfasina kayit (Hatirlatmalar kategorisi),
3) ana sayfanin ustunde kucuk, kapanabilir kart: [metin] [Başla] [17:15'te sor] [×].
"Başla": dersi secer ve oturumu niyet penceresindeki "5 dk ile başla" ile AYNI sonucla baslatir (5 dk hedef + 5.
dakika sorusu; niyet sorusu Ayarlar'da kapaliysa duz baslatir); Başlat dugmesi kapaliyken (mola/asim) hicbir sey
yapmaz, mevcut kurallar gevsemez. Kart odak saati bitince ya da oturum baslayinca kendiliginden kapanir.
Kart odak modunda ust ogelerle birlikte solar; ic cerceve gizliyken yer kaplamaz.
"""
import logging
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from services import odak_baslangici as ob
from ui.tokens import COLORS as C, RADIUS, SIZES, SPACING as S
from ui.duz_metin import duz_yap, ipucu_ayarla

_log = logging.getLogger("derstakip.ui.pages.ana.odak_baslangici_karti")

DENETIM_MS = 30000              # 30 sn'de bir karar (pencere basi en cok 30 sn gecikir)
ILK_DENETIM_MS = 5000           # acilistan kisa sure sonra
BILDIRIM_TURU = "odak_baslangici"


class OdakBaslangiciKarti(QWidget):
    """Dis kap her zaman "gorunur" kalir (odak modu ust ogelerin gorunurlugunu geri acar); asil kart ic cercevedir."""
    basla_istendi = Signal()
    ertele_istendi = Signal()
    kapat_istendi = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bildirim = None
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(0)
        self.ic = QFrame()
        self.ic.setObjectName("odakBaslangiciKart")
        self.ic.setStyleSheet(
            f"QFrame#odakBaslangiciKart {{ background: {C['bg_sidebar']}; border: 1px solid {C['border']};"
            f" border-left: 3px solid {C['accent']}; border-right: 2px solid {C['kenar_golge']};"
            f" border-bottom: 3px solid {C['kenar_golge']}; border-radius: {RADIUS['lg']}px; }}"
            f" QLabel#odakBaslangiciMetin {{ color: {C['text_primary']}; font-size: 13px; background: transparent; }}")
        h = QHBoxLayout(self.ic)
        h.setContentsMargins(S["md"], S["sm"], S["sm"], S["sm"])
        h.setSpacing(S["sm"])
        self.lbl = duz_yap(QLabel())
        self.lbl.setObjectName("odakBaslangiciMetin")
        self.lbl.setWordWrap(True)
        self.btn_basla = QPushButton("Başla")
        self.btn_basla.setObjectName("primary")
        self.btn_ertele = QPushButton()
        self.btn_ertele.setObjectName("text")
        self.btn_kapat = QPushButton("×")
        self.btn_kapat.setObjectName("text")
        self.btn_kapat.setAccessibleName("Kapat")
        self.btn_kapat.setToolTip("Kapat")
        for b in (self.btn_basla, self.btn_ertele, self.btn_kapat):
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(SIZES["button_height"])
        self.btn_kapat.setFixedWidth(SIZES["button_height"])
        self.btn_basla.clicked.connect(lambda: self.basla_istendi.emit())
        self.btn_ertele.clicked.connect(lambda: self.ertele_istendi.emit())
        self.btn_kapat.clicked.connect(lambda: self.kapat_istendi.emit())
        h.addWidget(self.lbl, 1)
        h.addWidget(self.btn_basla, 0, Qt.AlignVCenter)
        h.addWidget(self.btn_ertele, 0, Qt.AlignVCenter)
        h.addWidget(self.btn_kapat, 0, Qt.AlignVCenter)
        dis.addWidget(self.ic)
        self.ic.setVisible(False)

    def goster(self, bildirim):
        self.bildirim = dict(bildirim)
        self.lbl.setText(bildirim["metin"])
        self.btn_basla.setText(bildirim.get("basla") or "Başla")
        ertele = bildirim.get("ertele")
        self.btn_ertele.setText(ertele or "")
        self.btn_ertele.setVisible(bool(ertele))
        ipucu_ayarla(self.btn_kapat, bildirim.get("kapat") or "Kapat")
        self.ic.setAccessibleName(bildirim["metin"])
        self.ic.setVisible(True)

    def gizle(self):
        self.bildirim = None
        self.ic.setVisible(False)

    def acik(self):
        return self.bildirim is not None


def kart_fabrika(sayfa):
    """Ana sayfa ust yuvasi (cekirdek_yuvalar): karti kurar ve sayfaya `odak_baslangici_karti` olarak baglar."""
    if not getattr(sayfa, "services", None):
        return None
    kart = OdakBaslangiciKarti()
    sayfa.odak_baslangici_karti = kart
    return kart


def _niyet_soruluyor(ana):
    from services.oturum_meta_servisi import NIYET_AYARI, NIYET_SORMA, NIYET_VARSAYILAN, niyet_modu
    try:
        v = ana.services.settings.get(NIYET_AYARI, NIYET_VARSAYILAN)
    except Exception:                                # noqa: BLE001
        return True
    return niyet_modu(v) != NIYET_SORMA


def hizli_baslat(ana, ders_id):
    """Dersi secip oturumu "5 dk ile başla" sonucuyla baslatir (niyet penceresinin kendi hizli yolu: 5 dk hedef +
    5. dakika sorusu). Oturum/mola surerken ya da Başlat kapaliyken False (hicbir sey yapilmaz)."""
    from core import oturum_makinesi as om
    if not getattr(ana, "services", None):
        return False
    d = ana._makine.durum
    if d.mod != om.BOS or not d.dugmeler()["baslat"]:
        return False
    ob.ders_secimini_uygula(ana, ders_id)        # silinen / pasif ders kutuda yoksa current_course_id degismez
    if _niyet_soruluyor(ana):                    # niyet sorusu kapaliysa kullanicinin ayari korunur: duz baslat
        ana._hazir_niyet = {"konu": "", "hedef_dk": ob.HIZLI_DK, "eger_ise": None, "hizli": True}
    try:
        ana._start_session()
    finally:
        ana._hazir_niyet = None
    return ana._makine.durum.mod != om.BOS


class OdakBaslangiciDenetcisi(QObject):
    """Ana pencereye baglanir: zamanlayici + karar + bildirim yollari + kart eylemleri."""

    def __init__(self, pencere, ana_sayfa_adi):
        super().__init__(pencere)
        self.pencere = pencere
        self._ana_adi = ana_sayfa_adi
        self._planli = None
        s = pencere.services
        api = pencere.durum_api
        self.mantik = ob.OdakBaslangici(
            s.settings, zaman=api.takvim_engel_zamanlari, surumler=self._surumler, ders_suruyor=self._ders_suruyor,
            gun_bloklari=self._gun_bloklari, dersler=self._dersler, son_secilen=self._son_secilen,
            acil_gunleri=self._acil_gunleri)
        self.zaman = QTimer(self)
        self.zaman.setInterval(DENETIM_MS)
        self.zaman.timeout.connect(self.denetle)
        self.zaman.start()
        self._ilk = QTimer(self)                     # acilistan kisa sure sonra bir kez (pencereyle birlikte yok olur)
        self._ilk.setSingleShot(True)
        self._ilk.timeout.connect(self.denetle)
        self._ilk.start(ILK_DENETIM_MS)
        ana = self._ana()
        kart = self._kart()
        if kart is not None:
            kart.basla_istendi.connect(self.basla)
            kart.ertele_istendi.connect(self.ertele)
            kart.kapat_istendi.connect(kart.gizle)
        if ana is not None:
            ana.sinyaller.oturum_basladi.connect(lambda _o: self._oturum_basladi())
        self._tepsi_bagli = False

    # ---- kaynaklar
    def _ana(self):
        return getattr(self.pencere, "pages", {}).get(self._ana_adi)

    def _kart(self):
        return getattr(self._ana(), "odak_baslangici_karti", None)

    def etkin(self):
        """Yalniz site engeli eklentisi yukluyken (saatli engel orada uygulanir)."""
        return ob.takvim_sunucusu_bul(getattr(self.pencere, "eklentiler", None)) is not None

    def _surumler(self):
        return self.pencere.durum_api.takvim_engel_ozeti()["surumler"]

    def _acil_gunleri(self):
        """Acil hakla durdurulmus gunler (Asama 3 fikir 2 ozet alani; alan yoksa bos)."""
        return self.pencere.durum_api.takvim_engel_ozeti().get("acil_gunleri") or ()

    def _ders_suruyor(self):
        return self.pencere._makine_modu() != "BOS"

    def _gun_bloklari(self, tarih):
        if self._planli is None:
            from services.planli_saat_servisi import PlanliSaatServisi
            self._planli = PlanliSaatServisi.servislerden(self.pencere.services)
        return self._planli.gun_bloklari(tarih)

    def _dersler(self):
        from ui.pages.ana.ana_gorunum import tr_title
        return [{"id": c["id"], "name": tr_title(c["name"])} for c in self.pencere.services.courses.list_active()]

    def _son_secilen(self):
        return getattr(self._ana(), "current_course_id", None)

    # ---- akis
    def denetle(self):
        try:
            kart = self._kart()
            if kart is not None and kart.acik() and self.mantik.an() >= int(kart.bildirim.get("bit_an") or 0):
                kart.gizle()                         # odak saati bitti: eski kart kalmasin
            if not self.etkin():
                return None
            b = self.mantik.denetle()
        except Exception as e:                       # noqa: BLE001 - hatirlatma uygulamayi bozmaz
            _log.warning(f"[OdakBaslangici] {e}")
            return None
        if b is not None:
            self._goster(b)
        return b

    def _goster(self, b):
        kart = self._kart()
        if kart is not None:
            kart.goster(b)
        try:
            self.pencere.services.notifications.create(BILDIRIM_TURU, "reminder", "Odak saati", b["metin"],
                                                       ref_id=int(b["bas_an"]) // 60)
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[OdakBaslangici] bildirim kaydi: {e}")
        self._tepsi_bagla()
        try:
            self.pencere._bilgi_balonu(b["metin"] + " Uygulamada “Başla”ya basabilirsin.")
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[OdakBaslangici] balon: {e}")

    def _tepsi_bagla(self):
        t = getattr(self.pencere, "tepsi", None)
        if self._tepsi_bagli or t is None or getattr(t, "simge", None) is None:
            return
        self._tepsi_bagli = True
        t.simge.messageClicked.connect(self._balon_tiklandi)

    def _balon_tiklandi(self):
        kart = self._kart()
        if kart is not None and kart.acik():
            self.pencere.pencereyi_goster()
            self._ana_sayfaya_gec()

    def _ana_sayfaya_gec(self):
        try:
            self.pencere.sidebar.setCurrentRow(list(self.pencere.pages).index(self._ana_adi))
        except Exception:                            # noqa: BLE001
            pass

    def basla(self):
        kart = self._kart()
        b = kart.bildirim if kart is not None else None
        if kart is not None:
            kart.gizle()
        self.pencere.pencereyi_goster()
        self._ana_sayfaya_gec()
        ana = self._ana()
        if ana is None:
            return False
        ok = hizli_baslat(ana, (b or {}).get("ders_id"))
        if not ok:
            self.pencere.statusBar().showMessage("Önce mevcut oturumu bitir; sonra başlayabilirsin.", 8000)
        return ok

    def ertele(self):
        kart = self._kart()
        b = kart.bildirim if kart is not None else None
        if kart is not None:
            kart.gizle()
        metin = self.mantik.ertele(b)
        if metin:
            self.pencere.statusBar().showMessage(metin, 8000)

    def _oturum_basladi(self):
        self.mantik.ders_basladi()
        kart = self._kart()
        if kart is not None:
            kart.gizle()

    def durdur(self):
        self.zaman.stop()
        self._ilk.stop()


def bagla(pencere, ana_sayfa_adi):
    """MainWindow'dan bir kez cagrilir. Hata pencereyi bozmaz."""
    try:
        d = OdakBaslangiciDenetcisi(pencere, ana_sayfa_adi)
    except Exception as e:                           # noqa: BLE001
        _log.warning(f"[OdakBaslangici] baglanamadi: {e}")
        return None
    pencere.odak_baslangici = d
    return d
