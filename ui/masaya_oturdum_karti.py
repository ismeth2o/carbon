""""Masaya oturdum" kose karti (gunluk kullanim sozlesmesi, is 8): arayuz. Karar mantigi services/masaya_oturdum.py.

PC acilisinda ve Windows oturum kilidi acilinca (WTSRegisterSessionNotification + yerel olay suzgeci; yalniz Windows'ta,
baska platformda ve testlerde kurulmaz), ders yoksa ekranin sag alt kosesinde kucuk bir kart: onerilen ders + "Başla".
Gunde (mantiksal gun, 04:00) en cok 3 kez, 60 sn sonra kendiliginden kaybolur; Ayarlar > "Masaya oturdum kartı" ile
kapatilabilir. Yatis penceresinde, baska bir kipli pencere acikken ve durdurulduktan sonra gosterilmez (hak harcanmaz).
"Başla" pencereyi one getirir ve NORMAL baslatma akisini (niyet penceresi dahil) calistirir; mola/asim surerken (Başlat
kapali) hicbir sey yapmaz. Kart hicbir engeli kaldirmaz, hak vermez, hedef/seviye/molayi degistirmez.
"""
import logging
import sys

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from services import masaya_oturdum as mo
from services.odak_baslangici import ders_secimini_uygula
from ui.tokens import COLORS as C, RADIUS, SIZES, SPACING as S
from ui.duz_metin import duz_yap

_log = logging.getLogger("derstakip.ui.masaya_oturdum_karti")

ACILIS_GECIKME_MS = 4000
KENAR_PAYI = 24


class KoseKarti(QWidget):
    """Cercevesiz, her zaman ustte, odak calmayan kucuk pencere."""

    def __init__(self, basla, kapat):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setObjectName("masayaOturdumKart")
        self.ders_id = None
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        cerceve = QFrame()
        cerceve.setObjectName("masayaOturdumCerceve")
        cerceve.setStyleSheet(
            f"QFrame#masayaOturdumCerceve {{ background: {C['bg_sidebar']}; border: 1px solid {C['ink']};"
            f" border-left: 3px solid {C['accent']}; border-right: 2px solid {C['kenar_golge']};"
            f" border-bottom: 3px solid {C['kenar_golge']}; border-radius: {RADIUS['lg']}px; }}"
            f" QLabel {{ color: {C['text_primary']}; font-size: 13px; background: transparent; }}")
        h = QHBoxLayout(cerceve)
        h.setContentsMargins(S["md"], S["sm"], S["sm"], S["sm"])
        h.setSpacing(S["sm"])
        self.lbl = duz_yap(QLabel())
        self.lbl.setWordWrap(True)
        self.lbl.setMinimumWidth(220)
        self.btn_basla = QPushButton("Başla")
        self.btn_basla.setObjectName("primary")
        self.btn_kapat = QPushButton("×")
        self.btn_kapat.setObjectName("text")
        self.btn_kapat.setAccessibleName("Kapat")
        self.btn_kapat.setToolTip("Kapat")
        for b in (self.btn_basla, self.btn_kapat):
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(SIZES["button_height"])
        self.btn_kapat.setFixedWidth(SIZES["button_height"])
        self.btn_basla.clicked.connect(basla)
        self.btn_kapat.clicked.connect(kapat)
        h.addWidget(self.lbl, 1)
        h.addWidget(self.btn_basla, 0, Qt.AlignVCenter)
        h.addWidget(self.btn_kapat, 0, Qt.AlignVCenter)
        dis.addWidget(cerceve)

    def goster(self, metin, ders_id):
        self.ders_id = ders_id
        self.lbl.setText(metin)
        self.setAccessibleName(metin)
        self.adjustSize()
        ekran = QApplication.primaryScreen()
        if ekran is not None:
            alan = ekran.availableGeometry()
            self.move(alan.right() - self.width() - KENAR_PAYI, alan.bottom() - self.height() - KENAR_PAYI)
        self.show()

    def acik(self):
        return self.isVisible()


class _OturumSuzgeci:
    """Windows: WM_WTSSESSION_CHANGE / WTS_SESSION_UNLOCK gelince geri cagirir. Baska platformda hic kurulmaz."""

    @staticmethod
    def kur(pencere, geri):
        if sys.platform != "win32":
            return None
        try:
            import ctypes
            from ctypes import wintypes
            from PySide6.QtCore import QAbstractNativeEventFilter

            class Suzgec(QAbstractNativeEventFilter):
                def nativeEventFilter(self, tur, ileti):
                    try:
                        if bytes(tur) == b"windows_generic_MSG":
                            m = wintypes.MSG.from_address(int(ileti))
                            if mo.kilit_acildi_mi_pencere(m.message, m.wParam, m.hwnd,
                                                          getattr(self, "hwnd_degeri", 0)):
                                QTimer.singleShot(0, geri)
                    except Exception:                    # noqa: BLE001 - olay dongusu asla bozulmaz
                        pass
                    return False, 0

            hwnd = wintypes.HWND(int(pencere.winId()))
            if not ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, 0):   # NOTIFY_FOR_THIS_SESSION
                _log.info(f"[MasayaOturdum] kilit bildirimi kaydedilemedi (GetLastError={ctypes.GetLastError()})")
                return None
            s = Suzgec()
            s.hwnd = hwnd                                # suzgec kurulmadan once: ilk iletide oznitelik hazir
            s.hwnd_degeri = int(hwnd.value or 0)
            QApplication.instance().installNativeEventFilter(s)
            return s
        except Exception as e:                           # noqa: BLE001
            _log.warning(f"[MasayaOturdum] kilit bildirimi kurulamadi: {e}")
            return None

    @staticmethod
    def kaldir(s):
        if s is None:
            return
        try:
            import ctypes
            QApplication.instance().removeNativeEventFilter(s)
            ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(s.hwnd)
        except Exception as e:                           # noqa: BLE001
            _log.warning(f"[MasayaOturdum] kilit bildirimi kaldirilamadi: {e}")


class MasayaOturdumDenetcisi(QObject):
    def __init__(self, pencere, ana_sayfa_adi):
        super().__init__(pencere)
        self.pencere = pencere
        self._ana_adi = ana_sayfa_adi
        self._planli = None
        self._durdu = False
        self.mantik = mo.MasayaOturdum(pencere.services.settings, bugun=self._bugun)
        self.kart = KoseKarti(self.basla, self.gizle)
        self._sure = QTimer(self)
        self._sure.setSingleShot(True)
        self._sure.timeout.connect(self.gizle)
        self._ilk = QTimer(self)
        self._ilk.setSingleShot(True)
        self._ilk.timeout.connect(lambda: self.tetikle(mo.ACILIS))
        self._ilk.start(ACILIS_GECIKME_MS)
        self._suzgec = _OturumSuzgeci.kur(pencere, lambda: self.tetikle(mo.KILIT_ACILDI))
        ana = self._ana()
        if ana is not None:
            ana.sinyaller.oturum_basladi.connect(lambda _o: self.gizle())

    def _ana(self):
        return getattr(self.pencere, "pages", {}).get(self._ana_adi)

    def _simdi(self):
        return self.pencere.services.clock.now()

    def _bugun(self):
        from core.gun import mantiksal_bugun                # gunluk tavan mantiksal gune bagli (00:00'da yeni hak yok)
        s = self.pencere.services
        return mantiksal_bugun(s.clock, s.settings)

    def _ders(self):
        from services.planli_saat_servisi import PlanliSaatServisi
        from ui.pages.ana.ana_gorunum import tr_title
        s = self.pencere.services
        simdi = self._simdi()
        try:
            if self._planli is None:
                self._planli = PlanliSaatServisi.servislerden(s)
            bloklar = self._planli.gun_bloklari(simdi.date())
        except Exception:                                # noqa: BLE001
            bloklar = []
        dersler = [{"id": c["id"], "name": tr_title(c["name"])} for c in s.courses.list_active()]
        son = getattr(self._ana(), "current_course_id", None)
        return mo.onerilen_ders(bloklar, simdi.hour * 60 + simdi.minute, son, dersler)

    def tetikle(self, neden=mo.ACILIS):
        """Acilis / kilit acildi. Gosterildiyse True. Durdurulduysa, kipli pencere (niyet / oturum sonu) aciksa ya da
        yatis penceresindeyse hak harcanmaz."""
        if self._durdu:
            return False
        try:
            if not self.mantik.dene(self.pencere._makine_modu() != "BOS", self.kart.acik(), simdi=self._simdi(),
                                    kipli_acik=QApplication.activeModalWidget() is not None):
                return False
        except Exception as e:                           # noqa: BLE001 - kart uygulamayi bozmaz
            _log.warning(f"[MasayaOturdum] {e}")
            return False
        try:                                             # gunluk hak harcandi: oneri okunamazsa kart yine gorunur
            ders = self._ders()
        except Exception as e:                           # noqa: BLE001
            _log.warning(f"[MasayaOturdum] oneri: {e}")
            ders = None
        self.kart.goster(mo.metin(ders[1] if ders else None), ders[0] if ders else None)
        self._sure.start(mo.GORUNME_SN * 1000)
        return True

    def gizle(self):
        self._sure.stop()
        self.kart.hide()

    def basla(self):
        from core import oturum_makinesi as om
        ders_id = self.kart.ders_id
        self.gizle()
        self.pencere.pencereyi_goster()
        try:
            self.pencere.sidebar.setCurrentRow(list(self.pencere.pages).index(self._ana_adi))
        except Exception:                                # noqa: BLE001
            pass
        ana = self._ana()
        if ana is None or not getattr(ana, "services", None):
            return False
        d = ana._makine.durum
        if d.mod != om.BOS or not d.dugmeler()["baslat"]:
            self.pencere.statusBar().showMessage("Önce mevcut oturumu bitir; sonra başlayabilirsin.", 8000)
            return False
        ders_secimini_uygula(ana, ders_id)               # kart acikken silinen / pasif ders secilmez
        ana._start_session()                             # normal akis: niyet penceresi ("Dolu gelsin") dahil
        return ana._makine.durum.mod != om.BOS

    def durdur(self):
        self._durdu = True                               # kuyruktaki singleShot karti yeniden gostermesin
        self._ilk.stop()
        self.gizle()
        _OturumSuzgeci.kaldir(self._suzgec)
        self._suzgec = None
        self.kart.close()


def bagla(pencere, ana_sayfa_adi):
    """MainWindow'dan bir kez cagrilir. Hata pencereyi bozmaz."""
    try:
        d = MasayaOturdumDenetcisi(pencere, ana_sayfa_adi)
    except Exception as e:                               # noqa: BLE001
        _log.warning(f"[MasayaOturdum] baglanamadi: {e}")
        return None
    pencere.masaya_oturdum = d
    return d
