"""Koc sohbet giris kutusu (ChatGPT / Claude tarzi): yuvarlak, cok satirli, buyuyen kutu; icinde sagda mikrofon ve
yuvarlak Gonder (yukari ok). Renk/olcu ui/tokens'tan; sabit hex yok.

- Enter gonderir, Shift+Enter yeni satir.
- Gonder metin bosken pasif gorunur (tiklama bir sey yapmaz); mesgulken setEnabled(False) ile kapanir.
- Mikrofon: giris kutusu odaktayken Windows'un yerlesik sesle yazmasini (Win+H) tetikler. Yalniz klavye kisayolu
  gonderilir (ek paket yok, ag yok, dosya yok); desteklenmezse sessizce hicbir sey yapmaz.
"""
import sys

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QPlainTextEdit, QSizePolicy

from ui.tokens import COLORS, SPACING, TYPO
from ui.duz_metin import ipucu_ayarla

DUGME = 32                 # yuvarlak dugme capi
EN_FAZLA_SATIR = 6         # bu kadar satirdan sonra kutu buyumez, kaydirir
KOSE_EN_FAZLA = 24         # tek satirda tam yuvarlak; buyuyunce bu yaricapta kalir


VK_WIN, VK_H, TUS_BIRAK = 0x5B, 0x48, 0x0002


def _tus_dizisi(olaylar):
    """[(vk, bayrak), ...] -> ctypes INPUT dizisi (yalniz klavye olaylari)."""
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class MOUSEINPUT(ctypes.Structure):          # birlesimin boyu icin (INPUT en buyuk uyeye gore olculur)
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    dizi = (INPUT * len(olaylar))()
    for i, (vk, bayrak) in enumerate(olaylar):
        dizi[i].type = 1                         # INPUT_KEYBOARD
        dizi[i].u.ki = KEYBDINPUT(vk, 0, bayrak, 0, 0)
    return dizi, ctypes.sizeof(INPUT)


def _gonder_tuslar(olaylar):
    """SendInput ile tek dizi; gonderilen olay sayisini dondurur."""
    import ctypes
    dizi, boy = _tus_dizisi(olaylar)
    return int(ctypes.windll.user32.SendInput(len(olaylar), dizi, boy))


def sesle_yaz_tetikle(gonderici=None):
    """Windows sesle yazma (Win+H) tek SendInput dizisiyle. Basariliysa True; Windows degilse ya da olmazsa False
    (sessiz). Dizi yarida kalirsa birakma olaylari finally icinde yeniden gonderilir (Win tusu takili kalmasin)."""
    if sys.platform != "win32" and gonderici is None:
        return False
    gonder = gonderici or _gonder_tuslar
    dizi = [(VK_WIN, 0), (VK_H, 0), (VK_H, TUS_BIRAK), (VK_WIN, TUS_BIRAK)]
    giden = 0
    try:
        giden = gonder(dizi)
        return giden == len(dizi)
    except Exception:                            # noqa: BLE001 - desteklenmiyorsa sessizce gec
        return False
    finally:
        if giden != len(dizi):
            try:
                gonder([(VK_H, TUS_BIRAK), (VK_WIN, TUS_BIRAK)])
            except Exception:                    # noqa: BLE001
                pass


class SohbetGirisi(QPlainTextEdit):
    """Cok satirli giris; Enter -> gonder_istegi, Shift+Enter -> yeni satir. QLineEdit uyumlu text()/setText()."""
    gonder_istegi = Signal()
    yukseklik_degisti = Signal()
    odak_degisti = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("kocGiris")
        self.setTabChangesFocus(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(0)
        self.setStyleSheet(f"QPlainTextEdit {{ background: transparent; color: {COLORS['text_primary']}; "
                           f"border: none; padding: 0; font-size: {TYPO['size_body']}px; "
                           f"selection-background-color: {COLORS['accent_btn']}; }}")
        self.textChanged.connect(self._boyutla)
        QTimer.singleShot(0, self._boyutla)
        self._boyutla()

    # QLineEdit ile ayni kullanim (eski kod ve testler)
    def text(self):
        return self.toPlainText()

    def setText(self, metin):
        self.setPlainText(str(metin))

    def satir_sayisi(self):
        return max(1, int(round(self.document().size().height())))

    def _boyutla(self):
        satir = min(self.satir_sayisi(), EN_FAZLA_SATIR)
        h = satir * self.fontMetrics().lineSpacing() + 2 * self.frameWidth() + 4
        if self.height() != h or self.minimumHeight() != h:
            self.setFixedHeight(h)
            self.yukseklik_degisti.emit()
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if self.satir_sayisi() > EN_FAZLA_SATIR
                                        else Qt.ScrollBarAlwaysOff)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._boyutla)          # genislik degisince sarma degisir

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.odak_degisti.emit()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.odak_degisti.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            e.accept()
            self.gonder_istegi.emit()
            return
        super().keyPressEvent(e)


class YuvarlakDugme(QAbstractButton):
    """Yuvarlak simge dugmesi: tur 'gonder' (dolu, yukari ok) ya da 'mikrofon' (saydam, mikrofon)."""

    def __init__(self, tur, ipucu, parent=None):
        super().__init__(parent)
        self.tur = tur
        self.bos = tur == "gonder"               # gonder: metin yokken pasif gorunur
        self.setFixedSize(DUGME, DUGME)
        self.setCursor(Qt.PointingHandCursor)
        ipucu_ayarla(self, ipucu)
        self.setAccessibleName(ipucu)
        self.setFocusPolicy(Qt.TabFocus)

    def sizeHint(self):
        return QSize(DUGME, DUGME)

    def bos_ayarla(self, bos):
        if self.bos != bool(bos):
            self.bos = bool(bos)
            self.update()

    def pasif_mi(self):
        return not self.isEnabled() or (self.tur == "gonder" and self.bos)

    def renkler(self):
        """(dolgu, simge) renk adlari; dolgu None = saydam."""
        if self.tur == "gonder":
            if self.pasif_mi():
                return "disabled_bg", "disabled_text"
            if self.isDown():
                return "accent_btn_pressed", "accent_text"
            if self.underMouse():
                return "accent_btn_hover", "accent_text"
            return "accent_btn", "accent_text"
        if not self.isEnabled():
            return None, "disabled_text"
        if self.isDown():
            return "fill_pressed", "text_primary"
        if self.underMouse():
            return "fill_hover", "text_primary"
        return None, "text_secondary"

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dolgu, simge = self.renkler()
        r = QRectF(0.5, 0.5, DUGME - 1, DUGME - 1)
        if dolgu:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS[dolgu]))
            p.drawEllipse(r)
        if self.hasFocus():
            p.setPen(QPen(QColor(COLORS["focus"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(1, 1, -1, -1))
        kalem = QPen(QColor(COLORS[simge]), 2)
        kalem.setCapStyle(Qt.RoundCap)
        kalem.setJoinStyle(Qt.RoundJoin)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        c = DUGME / 2
        if self.tur == "gonder":                 # yukari ok
            p.drawLine(QPointF(c, c + 6), QPointF(c, c - 6))
            yol = QPainterPath(QPointF(c - 5, c - 1))
            yol.lineTo(c, c - 6)
            yol.lineTo(c + 5, c - 1)
            p.drawPath(yol)
        else:                                    # mikrofon
            kalem.setWidthF(1.6)
            p.setPen(kalem)
            p.drawRoundedRect(QRectF(c - 3, c - 9, 6, 11), 3, 3)
            yay = QPainterPath(QPointF(c - 6, c - 2))
            yay.arcTo(QRectF(c - 6, c - 8, 12, 12), 180, 180)
            p.drawPath(yay)
            p.drawLine(QPointF(c, c + 4), QPointF(c, c + 8))
        p.end()


class GirisKutusu(QFrame):
    """Yuvarlak kutu: [SohbetGirisi][mikrofon][gonder]. gonder sinyali metni tasir (bosluklari kirpilmis)."""
    gonder = Signal(str)

    def __init__(self, yer_tutucu="Koç'a yaz…", parent=None):
        super().__init__(parent)
        self.setObjectName("kocGirisKutusu")
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.metin = SohbetGirisi(self)
        self.metin.setPlaceholderText(yer_tutucu)
        self.btn_mikrofon = YuvarlakDugme("mikrofon", "Sesle yaz", self)
        self.btn_mikrofon.setObjectName("kocMikrofon")
        self.btn_gonder = YuvarlakDugme("gonder", "Gönder", self)
        self.btn_gonder.setObjectName("kocGonder")
        h = QHBoxLayout(self)
        h.setContentsMargins(SPACING["md"], SPACING["xs"], SPACING["xs"], SPACING["xs"])
        h.setSpacing(SPACING["xxs"])
        h.addWidget(self.metin, 1, Qt.AlignVCenter)
        h.addWidget(self.btn_mikrofon, 0, Qt.AlignBottom)
        h.addWidget(self.btn_gonder, 0, Qt.AlignBottom)
        self.metin.textChanged.connect(self._metin_degisti)
        self.metin.gonder_istegi.connect(self._gonder)
        self.metin.yukseklik_degisti.connect(self.update)
        self.metin.odak_degisti.connect(self.update)
        self.btn_gonder.clicked.connect(self._gonder)
        self.btn_mikrofon.clicked.connect(self.sesle_yaz)
        self.sesle_yaz_fn = sesle_yaz_tetikle   # testler degistirir
        self._metin_degisti()

    def _metin_degisti(self):
        self.btn_gonder.bos_ayarla(not self.metin.text().strip())

    def _gonder(self):
        m = self.metin.text().strip()
        if m and self.btn_gonder.isEnabled():
            self.gonder.emit(m)

    def sesle_yaz(self):
        """Once giris kutusuna odaklan, sonra (olay dongusu odaklamayi bitirince) Win+H."""
        if not self.metin.isEnabled():
            return
        self.metin.setFocus(Qt.OtherFocusReason)
        QTimer.singleShot(60, self._sesle_yaz_gonder)

    def _sesle_yaz_gonder(self):
        """Yalniz pencere etkin ve yazi kutusu odaktaysa: Win+H baska bir uygulamaya gitmesin."""
        if not (self.window().isActiveWindow() and self.metin.hasFocus()):
            return
        try:
            self.sesle_yaz_fn()
        except Exception:                        # noqa: BLE001 - sessiz
            pass

    def kose(self):
        return min(self.height() / 2, KOSE_EN_FAZLA)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        odak = self.metin.hasFocus()
        p.setPen(QPen(QColor(COLORS["text_muted"] if odak else COLORS["border"]), 1))
        p.setBrush(QColor(COLORS["fill"]))
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        k = self.kose()
        p.drawRoundedRect(r, k, k)
        p.end()

    def focusInEvent(self, e):
        self.metin.setFocus()
        super().focusInEvent(e)

    def mousePressEvent(self, e):               # kutunun bos yerine tiklamak da yaziya odaklar
        self.metin.setFocus()
        super().mousePressEvent(e)
