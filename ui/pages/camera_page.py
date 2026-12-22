"""Kamera Denetleyici - goruntu uygulama icinde.

takipkamera/denetci.py AYRI bir alt surecte calisir (YOLO/MediaPipe coker ya da takilirsa uygulama ayakta kalir).
Alt surec pencere acmaz; cizimli kareleri paylasilan bellege yazar (takipkamera/kare_paylasim.py), bu sayfa
en yeni kareyi bir zamanlayiciyla okuyup onizleme alanina cizer. Olaylar eskisi gibi camera_events tablosuna
yazilir ve services/kamera_koprusu.py tarafindan okunur.

Kapanis: Durdur -> paylasilan bellekte durdur bayragi + stdin borusu kapatilir; alt surec kamerayi birakip cikar.
Uygulama kapanirken (aboutToQuit) ayni yol beklenerek calisir; uygulama cokerse de stdin borusu kapanir ve
alt surec kendiliginden cikar. Belirli surede cikmazsa oldurulur.
"""
import logging
import os
import subprocess
import sys
import time
from collections import deque

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton,
    QComboBox, QCheckBox, QSizePolicy
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap

from services import kamera_goruntu as kg
from ui.tokens import COLORS as C, DURUM_YAZI

PROJE_KOKU = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
KAMERA_DIZINI = os.path.join(PROJE_KOKU, "takipkamera")
LOG_DOSYASI = os.path.join(KAMERA_DIZINI, "denetci_son.log")   # alt surecin son calismasinin ciktisi

KARE_ARALIGI_MS = 8          # sayfa gorunurken paylasilan bellek yoklama araligi (~125 Hz; kamera ~30 FPS)
GIZLI_KARE_ARALIGI_MS = 200  # sayfa gorunmezken: cizim yok, yalniz surec/goruntu bekcisi (saniyede 5 uyanma)
DURMA_BEKLEME_SN = 5.0       # Durdur sonrasi alt surecin kendiliginden cikmasi icin sure
KAPANIS_BEKLEME_SN = 3.0     # uygulama kapanirken bekleme
BEKCI_ARALIGI_SN = 0.5       # goruntu bekcisi yoklama araligi (kare gelmiyorsa kullaniciya soylenir)
GORUNTU_YOK_KODU = 4         # takipkamera/denetci.py: kamera acildi ama kare vermiyor

# Durum rozetleri (Kâğıt: acik zemin + koyu yazi + ince renkli kenar)
_ROZET = "border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700;"
_ROZET_KAPALI = f"background: {C['kirmizi_zemin']}; color: {C['danger']}; border: 1px solid {C['danger']}; {_ROZET}"
_ROZET_AKTIF = (f"background: {C['serit_ok']}; color: {DURUM_YAZI['calisma']}; "
                f"border: 1px solid {DURUM_YAZI['calisma']}; {_ROZET}")

KAPALI_METNI = "\U0001F4F9\n\nKamera kapalı\n\nBaşlatmak için düğmeye tıkla"
HAZIR_METNI = "Hazır. Kayıt yapılmaz."
DURDU_METNI = "Kamera süreci durdu"
_log = logging.getLogger("derstakip.ui.pages.camera_page")


def _kare_paylasim():
    if KAMERA_DIZINI not in sys.path:
        sys.path.insert(0, KAMERA_DIZINI)
    import kare_paylasim
    return kare_paylasim


def _log_sonu(satir=3):
    """Alt surec beklenmedik biterse kullaniciya gosterilecek son satirlar."""
    try:
        with open(LOG_DOSYASI, encoding="utf-8", errors="replace") as f:
            satirlar = [s.strip() for s in f.read().splitlines() if s.strip()]
        return " | ".join(satirlar[-satir:])
    except OSError:
        return ""


class CameraPage(QWidget):
    def __init__(self, services=None):
        super().__init__()
        self.services = services
        self._surec = None
        self._okuyucu = None
        self._durduruluyor = False
        self._durma_son = 0.0
        self._ilk_kare = False
        self._kare_zamanlari = deque(maxlen=60)
        self.gosterilen_kare = 0          # test/olcum icin
        self._bekci = kg.GoruntuBekcisi()
        self._bekci_son = 0.0
        self._build_ui()

        self._kare_zamanlayici = QTimer(self)
        self._kare_zamanlayici.setTimerType(Qt.PreciseTimer)
        self._kare_zamanlayici.setInterval(KARE_ARALIGI_MS)
        self._kare_zamanlayici.timeout.connect(self._kare_oku)

        self._durma_zamanlayici = QTimer(self)
        self._durma_zamanlayici.setInterval(100)
        self._durma_zamanlayici.timeout.connect(self._durma_kontrol)

        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._uygulama_kapaniyor)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(16)

        top = QHBoxLayout()
        title = QLabel("\U0001F4F7 Kamera Denetleyici")
        title.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {C['text_primary']};")
        top.addWidget(title)
        top.addStretch()
        self.status_badge = QLabel("KAPALI")
        self.status_badge.setStyleSheet(_ROZET_KAPALI)
        top.addWidget(self.status_badge)
        outer.addLayout(top)

        cam_card = QFrame()
        cam_card.setObjectName("card")
        cam_layout = QVBoxLayout(cam_card)
        cam_layout.setContentsMargins(12, 12, 12, 12)
        cam_layout.setSpacing(8)

        self.preview = QLabel(KAPALI_METNI)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(f"""
            background: {C['serit']}; border: 2px dashed {C['border_strong']};
            border-radius: 12px; color: {C['text_secondary']}; font-size: 16px;
        """)
        self.preview.setMinimumHeight(280)      # yer varsa buyur; kucuk ekranda pencereyi ekrandan tasirmaz
        # Kare boyutu yerlesimi buyutmesin: alan yerlesimin verdigi kadar, kare ona olceklenir.
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        cam_layout.addWidget(self.preview, 1)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        cam_lbl = QLabel("Kamera:")
        cam_lbl.setStyleSheet(f"color: {C['text_secondary']}; font-size: 12px;")
        self.cam_combo = QComboBox()
        for i in range(5):
            self.cam_combo.addItem(f"Kamera {i}", i)
        self.cam_combo.setStyleSheet(
            f"background: {C['fill']}; color: {C['text_primary']}; padding: 6px; "
            f"border: 1px solid {C['ink']}; border-radius: 8px;"
        )
        controls.addWidget(cam_lbl)
        controls.addWidget(self.cam_combo)

        self.chk_body = QCheckBox("Vücut")
        self.chk_body.setChecked(True)
        self.chk_hand = QCheckBox("El")
        self.chk_hand.setChecked(True)
        self.chk_phone = QCheckBox("Telefon")
        self.chk_phone.setChecked(True)
        for chk in (self.chk_body, self.chk_hand, self.chk_phone):
            chk.setStyleSheet(f"color: {C['text_primary']}; font-size: 12px;")
            controls.addWidget(chk)
        controls.addStretch()

        self.btn_start = QPushButton("▶ Başlat")
        self.btn_start.setObjectName("primary")
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("■ Durdur")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        controls.addWidget(self.btn_start)
        controls.addWidget(self.btn_stop)
        cam_layout.addLayout(controls)
        outer.addWidget(cam_card, 1)

        self.status_lbl = QLabel(HAZIR_METNI)
        self.status_lbl.setTextFormat(Qt.PlainText)          # alt surec ciktisi HTML sayilmasin
        self.status_lbl.setStyleSheet(f"color: {C['text_secondary']}; font-size: 12px;")
        outer.addWidget(self.status_lbl)

    # ------------------------------------------------------------------ baslat / durdur

    def calisiyor_mu(self):
        return self._surec is not None and self._surec.poll() is None

    def _komut(self, paylasim_adi, ek=()):
        komut = [sys.executable, "-u", "denetci.py", "--paylasim", paylasim_adi,
                 "--index", str(self.cam_combo.currentData() or 0)]
        for ad, chk in (("vucut", self.chk_body), ("el", self.chk_hand), ("telefon", self.chk_phone)):
            komut.append(f"--{ad}" if chk.isChecked() else f"--no-{ad}")
        return komut + list(ek)

    def _start(self, *_, ek_argumanlar=()):     # *_: clicked(bool) argumani yutulur
        if not self.services:
            return
        if self.calisiyor_mu() or self._durduruluyor:
            _log.info("[Camera] Zaten calisiyor")
            return
        if not (self.chk_body.isChecked() or self.chk_hand.isChecked() or self.chk_phone.isChecked()):
            self.status_lbl.setText("En az bir algılama (Vücut / El / Telefon) seçili olmalı.")
            return
        try:
            self._okuyucu = _kare_paylasim().KareOkuyucu()
            ortam = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            # pythonw'da konsol yok: cikti dosyaya gider (None akislara yazma hatasi olmaz), konsol penceresi acilmaz.
            with open(LOG_DOSYASI, "wb") as log:
                self._surec = subprocess.Popen(
                    self._komut(self._okuyucu.ad, ek_argumanlar), cwd=KAMERA_DIZINI, env=ortam,
                    stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            self._kaynaklari_birak()
            _log.exception("kamera sureci baslatilamadi")
            self.status_lbl.setText("Kamera başlatılamadı. Ayrıntı kayıt dosyasında; yeniden deneyebilirsin.")
            return
        self._ilk_kare = False
        self._kare_zamanlari.clear()
        self._bekci.baslat()
        self.preview.setPixmap(QPixmap())
        self.preview.setText("\U0001F4F9\n\nModeller yükleniyor...")
        self.status_lbl.setText("Kamera başlatılıyor (modeller yükleniyor)...")
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self._on_started()
        self._kare_araligini_ayarla()
        self._kare_zamanlayici.start()
        _log.info("[Camera] denetci.py baslatildi (gomulu goruntu)")

    def _durdurma_istegi(self):
        """Alt surece kibarca dur der: paylasilan bellek bayragi + stdin kapanisi."""
        if self._okuyucu is not None:
            try:
                self._okuyucu.durdur_iste()
            except Exception:
                pass
        if self._surec is not None and self._surec.stdin:
            try:
                self._surec.stdin.close()
            except Exception:
                pass

    def _stop(self):
        if self._surec is None or self._durduruluyor:
            return
        self._kare_zamanlayici.stop()
        self._durdurma_istegi()
        self._durduruluyor = True
        self._durma_son = time.monotonic() + DURMA_BEKLEME_SN
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(False)
        self.status_lbl.setText("Kamera durduruluyor...")
        self._durma_zamanlayici.start()       # arayuz donmasin diye bekleme zamanlayiciyla

    def _durma_kontrol(self):
        if self._surec is not None and self._surec.poll() is None:
            if time.monotonic() < self._durma_son:
                return
            _log.info("[Camera] alt surec kendiliginden cikmadi, sonlandiriliyor")
            self._surec.kill()
            try:
                self._surec.wait(2)
            except Exception:
                pass
        self._durma_zamanlayici.stop()
        self._durduruluyor = False
        self._kaynaklari_birak()
        self._on_finished()

    def _uygulama_kapaniyor(self):
        """Uygulama kapanirken: alt sureci bekleyerek kapat, arkada surec kalmasin."""
        self._kare_zamanlayici.stop()
        self._durma_zamanlayici.stop()
        if self._surec is not None:
            self._durdurma_istegi()
            try:
                self._surec.wait(KAPANIS_BEKLEME_SN)
            except subprocess.TimeoutExpired:
                self._surec.kill()
                try:
                    self._surec.wait(2)
                except Exception:
                    pass
        self._kaynaklari_birak()

    def _kaynaklari_birak(self):
        if self._surec is not None and self._surec.stdin:
            try:
                self._surec.stdin.close()
            except Exception:
                pass
        self._surec = None
        if self._okuyucu is not None:
            self._okuyucu.kapat()
            self._okuyucu = None

    # ------------------------------------------------------------------ kare gosterimi

    def _kare_araligini_ayarla(self):
        """Sayfa gorunurken akici onizleme, gizliyken seyrek yoklama (pil/islemci)."""
        ms = KARE_ARALIGI_MS if self.preview.isVisible() else GIZLI_KARE_ARALIGI_MS
        if self._kare_zamanlayici.interval() != ms:
            self._kare_zamanlayici.setInterval(ms)

    def showEvent(self, e):
        super().showEvent(e)
        self._kare_araligini_ayarla()            # sayfaya donulunce bir sonraki yoklamayi beklemeden hizlan

    def _kare_oku(self):
        if self._okuyucu is None:
            return
        self._kare_araligini_ayarla()
        if self.preview.isVisible():         # sayfa gorunmuyorsa cizim maliyeti yok
            kare = self._okuyucu.yeni_kare()
            if kare is not None:
                self._kare_goster(kare)
        if self._surec is not None and self._surec.poll() is not None:
            self._beklenmedik_bitis(self._surec.returncode)
            return
        self._goruntu_denetle()

    def _goruntu_denetle(self):
        """Surec calisiyor ama kare gelmiyorsa / kesildiyse kullaniciya soyler (sayfa gizliyken de)."""
        simdi = time.monotonic()
        if self._okuyucu is None or simdi - self._bekci_son < BEKCI_ARALIGI_SN:
            return
        self._bekci_son = simdi
        try:
            kod = self._bekci.denetle(self._okuyucu.son_sira(), self._okuyucu.durum())
        except Exception as e:                 # noqa: BLE001
            _log.warning(f"[Camera] bekci: {e}")
            return
        if kod in ("goruntu_yok", "kesildi"):
            metin = kg.METINLER[kod]
            self.status_lbl.setText(metin)
            if kod == "goruntu_yok" or not self._ilk_kare:
                self.preview.setPixmap(QPixmap())
                self.preview.setText("\U0001F4F9\n\n" + metin)
            self._kullaniciya_bildir(metin)
        elif kod == "duzeldi":
            self.status_lbl.setText(kg.METINLER["duzeldi"])

    def _kullaniciya_bildir(self, metin):
        """Kamera sayfasi acik olmasa da gorulsun: ana pencerenin durum cubugu."""
        try:
            pencere = self.window()
            cubuk = pencere.statusBar() if hasattr(pencere, "statusBar") else None
            if cubuk is not None:
                cubuk.showMessage(metin, 15000)
        except Exception:                      # noqa: BLE001
            pass

    def _kare_goster(self, kare):
        h, w = kare.shape[:2]
        qimg = QImage(kare.data, w, h, 3 * w, QImage.Format_BGR888)
        hedef = self.preview.contentsRect().size()
        pixmap = QPixmap.fromImage(qimg.scaled(hedef, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.preview.setPixmap(pixmap)
        self.gosterilen_kare += 1
        simdi = time.monotonic()
        self._kare_zamanlari.append(simdi)
        if not self._ilk_kare:
            self._ilk_kare = True
            self.status_lbl.setText(f"Kamera aktif ({w}x{h}). Kayıt yapılmaz.")
        elif self.gosterilen_kare % 30 == 0 and len(self._kare_zamanlari) > 1:
            sure = self._kare_zamanlari[-1] - self._kare_zamanlari[0]
            fps = (len(self._kare_zamanlari) - 1) / sure if sure > 0 else 0.0
            self.status_lbl.setText(f"Kamera aktif ({w}x{h}, ~{fps:.0f} FPS). Kayıt yapılmaz.")

    def _beklenmedik_bitis(self, kod):
        self._kare_zamanlayici.stop()
        _log.info(f"[Camera] denetci.py bitti (kod={kod})")
        self._kaynaklari_birak()
        self._on_finished()
        aciklama = kg.bitis_metni(kod, GORUNTU_YOK_KODU)
        if kod:
            ayrinti = _log_sonu()
            self.status_lbl.setText(f"{aciklama + ' ' if aciklama else ''}{DURDU_METNI} (kod {kod}). {ayrinti}".strip())
            self.preview.setText(f"\U0001F4F9\n\n{DURDU_METNI}\n\nAyrıntı: takipkamera/denetci_son.log")
        else:
            self.status_lbl.setText(aciklama)          # kendiliginden kapandi: "durduruldu" sanilmasin
        self._kullaniciya_bildir(self.status_lbl.text())

    # ------------------------------------------------------------------ durum gosterimi

    def _on_started(self):
        self.status_badge.setText("AKTIF")
        self.status_badge.setStyleSheet(_ROZET_AKTIF)

    def _on_finished(self):
        try:
            if self.services and hasattr(self.services, "notifications"):
                self.services.notifications.kamera_ozeti_yaz()   # kamera durunca birikenler tek ozet olur
        except Exception:
            pass
        self.status_badge.setText("KAPALI")
        self.status_badge.setStyleSheet(_ROZET_KAPALI)
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.preview.setPixmap(QPixmap())
        self.preview.setText(KAPALI_METNI)
        self.status_lbl.setText("Kamera durduruldu.")

    def closeEvent(self, event):
        self._uygulama_kapaniyor()
        super().closeEvent(event)
