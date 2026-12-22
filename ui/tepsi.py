"""Sistem tepsisi simgesi: "Aç" ve "Çıkış" menusu; pencereyi kapatinca arka planda calismaya devam etme (P-otomatik baslatma).

Pencere (MainWindow) bu nesneyi `pencere.tepsi` olarak tutar; closeEvent X'i, ayar aciksa, tepsiye kucultmeye cevirir.
"""
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

BALON_BASLIK = "Carbon"
BALON_METNI = "Uygulama arka planda çalışmaya devam ediyor"
BALON_AYARI = "general.tepsi_balonu_gosterildi"


class Tepsi:
    def __init__(self, pencere):
        self.pencere = pencere
        self.kullanilabilir = QSystemTrayIcon.isSystemTrayAvailable()
        self.simge = None
        self.menu = None
        if not self.kullanilabilir:
            return
        ikon = pencere.windowIcon()
        if ikon.isNull():
            ikon = QApplication.style().standardIcon(QStyle.SP_ComputerIcon)
        self.simge = QSystemTrayIcon(ikon, pencere)
        self.simge.setToolTip("Carbon")
        self.menu = QMenu()
        self.eylem_ac = QAction("Aç", self.menu)
        self.eylem_ac.triggered.connect(pencere.pencereyi_goster)
        self.eylem_cikis = QAction("Çıkış", self.menu)
        self.eylem_cikis.triggered.connect(pencere.cikis_yap)
        self.menu.addAction(self.eylem_ac)
        self.menu.addAction(self.eylem_cikis)
        self.simge.setContextMenu(self.menu)
        self.simge.activated.connect(self._etkinlesti)
        self.simge.messageClicked.connect(pencere.pencereyi_goster)   # balona tiklayinca pencere (ve bekleyen kart)

    def _etkinlesti(self, neden):
        if neden in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.pencere.pencereyi_goster()

    def goster(self):
        if self.simge is not None:
            self.simge.show()

    def gizle(self):
        if self.simge is not None:
            self.simge.hide()

    def ilk_balon(self):
        """Pencere ilk kez tepsiye kucultuldugunde bir kez bilgi balonu. True: gosterildi."""
        ayarlar = self.pencere.services.settings
        try:
            if ayarlar.get(BALON_AYARI, False):
                return False
            ayarlar.set(BALON_AYARI, True)
        except Exception:
            return False
        self._balon_goster()
        return True

    def _balon_goster(self):
        if self.simge is not None:
            self.simge.showMessage(BALON_BASLIK, BALON_METNI, QSystemTrayIcon.Information, 5000)
