"""Mini her zaman ustte pencere (~220x96): sayac + ders + tek eylem (Duraklat/Devam).
Yalniz gorunum; oturum islemlerini ana sayfanin mevcut metotlarina (_pause_session/_resume_session) devreder.
Ayar: general.mini_pencere (varsayilan kapali). Suruklenen konum general.mini_pencere_konum'a yazilir ve bir sonraki
acilista (ekranda gorunuyorsa) geri yuklenir."""
import logging
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.components import PillButton
from ui.tokens import COLORS as C, DURUM_CALISMA, DURUM_MOLA, DURUM_ASIM
from ui.duz_metin import duz_yap

_log = logging.getLogger("derstakip.ui.mini_pencere")

BOYUT = (220, 96)
KONUM_AYARI = "general.mini_pencere_konum"
GUNCELLEME_MS = 500
_RENK = {"CALISMA": DURUM_CALISMA, "MOLA": DURUM_MOLA, "IHTIYAC": DURUM_MOLA, "ASIM": DURUM_ASIM}


class MiniPencere(QWidget):
    def __init__(self, sayfa):
        super().__init__(None, Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.sayfa = sayfa
        self.setObjectName("miniPencere")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedSize(*BOYUT)
        self._surukle = None

        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(2)
        ust = QHBoxLayout()
        self.lbl_sayac = QLabel("00:00")
        self.lbl_sayac.setObjectName("miniSayac")
        ust.addWidget(self.lbl_sayac)
        ust.addStretch()
        self.btn = PillButton("Duraklat", "ghost")
        self.btn.setFixedHeight(28)
        self.btn.setMinimumWidth(80)
        self.btn.clicked.connect(self._eylem)
        ust.addWidget(self.btn)
        v.addLayout(ust)
        self.lbl_ders = duz_yap(QLabel(""))
        self.lbl_ders.setObjectName("miniDers")
        v.addWidget(self.lbl_ders)

        self._zaman = QTimer(self)
        self._zaman.setInterval(GUNCELLEME_MS)
        self._zaman.timeout.connect(self.guncelle)   # yalniz gorunurken calisir (showEvent / hideEvent); sayac icin
        sinyaller = getattr(sayfa, "sinyaller", None)
        if sinyaller is not None:                    # durum degisimi (Duraklat/Mola/Asim) yoklamayi beklemeden gorunur
            sinyaller.mod_degisti.connect(self._mod_degisti)
        self._konumu_yukle()
        self.guncelle()

    def showEvent(self, e):
        super().showEvent(e)
        self.guncelle()                         # gizliyken kacan degisiklik hemen gorunsun
        self._zaman.start()

    def hideEvent(self, e):
        # Ayar kapatilinca pencere yalniz gizlenir: gizliyken zamanlayici ve sinyal guncellemesi bosuna calismaz.
        self._zaman.stop()
        super().hideEvent(e)

    def _mod_degisti(self, _mod):
        if self.isVisible():
            self.guncelle()

    def _ayarlar(self):
        return getattr(getattr(self.sayfa, "services", None), "settings", None)

    def _konumu_yukle(self):
        ayarlar = self._ayarlar()
        if ayarlar is None:
            return
        try:
            x, y = (int(v) for v in ayarlar.get(KONUM_AYARI, None) or ())
        except (TypeError, ValueError):
            return
        from PySide6.QtCore import QPoint, QRect
        from PySide6.QtGui import QGuiApplication
        alan = QRect(QPoint(x, y), self.size())
        # Ekran duzeni degistiyse (ikinci ekran cikarildi) pencere gorunmeyen yere acilmasin
        if any(e.availableGeometry().intersects(alan) for e in QGuiApplication.screens()):
            self.move(x, y)

    def _konumu_kaydet(self):
        ayarlar = self._ayarlar()
        if ayarlar is None:
            return
        try:
            ayarlar.set(KONUM_AYARI, [int(self.x()), int(self.y())])
        except Exception as e:                  # noqa: BLE001 - konum kaydi pencereyi bozmasin
            _log.warning(f"[MiniPencere] konum kaydedilemedi: {e}")

    def _mod(self):
        try:
            return self.sayfa._makine.durum.mod
        except Exception:
            return "BOS"

    def guncelle(self):
        mod = self._mod()
        self._mod_son = mod
        self.lbl_sayac.setText(self.sayfa.circular_timer.time_text)
        ad = getattr(self.sayfa, "calisan_ders_adi", None)
        self.lbl_ders.setText(ad() if callable(ad) else self.sayfa.course_combo.currentText())
        if mod == "CALISMA":
            self.btn.setText("Duraklat")
            self.btn.setEnabled(True)
        elif mod in ("DURAKLAMA", "MOLA", "IHTIYAC", "ASIM"):
            self.btn.setText("Devam")
            self.btn.setEnabled(True)
        else:
            self.btn.setText("Duraklat")
            self.btn.setEnabled(False)
        self.update()

    def _eylem(self):
        mod = self._mod()
        if mod == "CALISMA":
            self.sayfa._pause_session()
        elif mod in ("DURAKLAMA", "MOLA", "IHTIYAC", "ASIM"):
            self.sayfa._resume_session()
        self.guncelle()

    def paintEvent(self, e):
        super().paintEvent(e)
        renk = _RENK.get(getattr(self, "_mod_son", "BOS"), C["text_muted"])
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(renk))
        p.drawEllipse(self.width() - 22, self.height() - 20, 8, 8)

    # Cercevesiz pencereyi surukleyerek tasima
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._surukle = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._surukle is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._surukle)

    def mouseReleaseEvent(self, e):
        if self._surukle is not None:
            self._konumu_kaydet()
        self._surukle = None
