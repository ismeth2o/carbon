"""Gunluk sayfasinin yapi taslari (ui/pages/daily_log_page'den ayrildi): stil sabitleri, kucuk yardimcilar, oturum /
gorev satirlari, ozet seridi ve haftalik cubuk; not birlestirme (notlari_birlestir)."""

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ui.pages.gunluk_ortak import AILE, PALET, daire_tik, ikon
from ui.tokens import TYPO, kart_qss
from core.sure_bicimi import sure_sn
from ui.duz_metin import ipucu_ayarla

C = PALET
COLORS = PALET          # geriye uyumluluk (eski ad)
IKI_SUTUN_ESIGI = 760   # sayfa genisligi (pencere 980 - menu 220)

PAGE_QSS = f"""
DailyLogPage {{ background: {C['bg_window']}; }}
DailyLogPage QLabel {{ background: transparent; color: {C['text_primary']}; font-family: {AILE}; }}
QWidget#tp {{ background: transparent; }}
QLabel#dateTitle {{ font-size: 20px; font-weight: 600; }}
QLabel#kartBaslik {{ font-size: 14px; font-weight: 600; }}
QLabel#kartYan, QLabel#muted, QLabel#fieldLabel, QLabel#ozetEtiket {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#ozetDeger {{ font-size: 20px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#govde {{ font-size: 13px; }}
QLabel#ipucu {{ font-size: 12px; color: {C['text_muted']}; }}
QFrame#dlKart, QFrame#dlOzet {{ {kart_qss()} }}

QPushButton#dlPrimary {{
    background: {C['accent_btn']}; color: {C['accent_text']}; border: 1px solid {C['accent_btn']};
    border-bottom: 2px solid {C['accent_golge']}; border-radius: 12px;
    padding: 0 16px; min-height: 30px; max-height: 30px; min-width: 56px; font-size: 13px; font-weight: 600;
}}
QPushButton#dlPrimary:hover {{ background: {C['accent_btn_hover']}; }}
QPushButton#dlPrimary:pressed {{ background: {C['accent_btn_pressed']}; }}
QPushButton#dlPrimary:focus {{ border: 1px solid {C['ink']}; border-bottom: 2px solid {C['ink']}; }}
QPushButton#dlPrimary:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#dlGhost {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']}; border-radius: 12px;
    padding: 0 14px; min-height: 30px; max-height: 30px; font-size: 13px; font-weight: 600;
}}
QPushButton#dlGhost:hover {{ background: {C['fill_hover']}; }}
QPushButton#dlGhost:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#dlGhost:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#dlGhost:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#dlIcon {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
QPushButton#dlIcon:hover {{ background: {C['fill_hover']}; }}
QPushButton#dlIcon:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#dlDelete {{ background: transparent; border: none; border-radius: 6px; padding: 0; }}
QPushButton#dlDelete[ust="true"] {{ background: {C['fill_hover']}; }}

QFrame#dlSeg {{ background: {C['bg_sidebar']}; border: 1px solid {C['ink']}; border-radius: 15px; }}
QPushButton#dlMode {{
    background: transparent; color: {C['text_primary']}; border: 1px solid transparent; border-radius: 13px;
    padding: 0 12px; min-height: 26px; max-height: 26px; font-size: 13px; font-weight: 400;
}}
QPushButton#dlMode:hover {{ color: {C['text_primary']}; }}
QPushButton#dlMode:checked {{ background: {C['ink']}; color: {C['ink_yazi']}; font-weight: 600; }}
QPushButton#dlMode:focus {{ border: 1px solid {C['focus']}; }}

QLineEdit#dlInput {{
    background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']};
    border-radius: 8px; padding: 0 12px; min-height: 30px; max-height: 30px; font-size: 13px; font-family: {AILE};
}}
QLineEdit#dlInput:focus {{ border: 1px solid {C['focus']}; }}
QComboBox#dlCombo {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']};
    border-radius: 8px; padding: 0 10px 0 12px; min-height: 30px; max-height: 30px; font-size: 13px;
}}
QComboBox#dlCombo:focus {{ border: 1px solid {C['focus']}; }}
QComboBox#dlCombo::drop-down {{ border: none; width: 24px; }}
QComboBox#dlCombo QAbstractItemView {{
    background: {C['bg_sidebar']}; color: {C['text_primary']}; border: 1px solid {C['ink']};
    selection-background-color: {C['menu_secili']}; selection-color: {C['text_primary']}; outline: 0;
}}
QTextEdit#dlText {{
    background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']};
    border-radius: 8px; padding: 4px 6px; font-size: 13px; font-family: {AILE};
    selection-background-color: {C['accent_btn']}; selection-color: {C['accent_text']};
}}
QTextEdit#dlText:focus {{ border: 1px solid {C['focus']}; }}

QWidget#dlRow {{ background: transparent; border-radius: 8px; }}
QWidget#dlRow:hover {{ background: {C['bg_hover']}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['border_strong']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {C['text_muted']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""

TR_DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
TR_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
STATUS_TR = {"tamamlandi": "Tamamlandı", "devam ediyor": "Devam ediyor"}

NOTE_FIELDS = [
    ("learned", "Bugün ne öğrendim?"),
    ("incomplete", "Neleri tamamlayamadım?"),
    ("difficulties", "Hangi konularda zorlandım?"),
    ("tomorrow_plan", "Yarın ne yapmalıyım?"),
    ("general_note", "Genel günlük notu"),
]


# --- yardimcilar -----------------------------------------------------------------
_fmt = sure_sn                    # core/sure_bicimi (tek kaynak)


AYRAC = "\n\n"


def notlari_birlestir(yuklenen, guncel, ekran):
    """Kaydedilecek notlar. Bir alan sayfa yuklendikten sonra veritabaninda degistiyse (or. Koc ekledi):
    - kullanici o alani degistirmediyse veritabanindaki hal alinir;
    - degistirdiyse ve degisiklik sona ekleme ise, eklenen kisim kullanicinin metninin sonuna korunur;
    - baska turlu cakismada iki metin bos satirla birlestirilir (hicbiri kaybolmaz).
    Donus: (veri, korundu_mu)."""
    out, korundu = dict(ekran), False
    for key, yeni in ekran.items():
        eski = str(yuklenen.get(key) or "")
        db = str(guncel.get(key) or "")
        if db == eski or db == yeni:
            continue
        korundu = True
        if yeni == eski:
            out[key] = db
        elif db.startswith(eski):
            ek = db[len(eski):]
            out[key] = yeni if ek.strip() and ek.strip() in yeni else (yeni.rstrip() + AYRAC + ek.lstrip()).strip()
        else:
            out[key] = (yeni.rstrip() + AYRAC + db.strip()).strip()
    return out, korundu


def _tp(widget):
    widget.setObjectName("tp")
    return widget


def _lbl(text, name=None, wrap=False):
    lbl = QLabel(text)
    lbl.setTextFormat(Qt.PlainText)      # ders / gorev adlari HTML olarak yorumlanmaz (ui/duz_metin.py)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def _hairline():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {C['border']}; border: none;")
    return line


def _dot(color, size=8):
    d = QLabel()
    d.setFixedSize(size, size)
    d.setStyleSheet(f"background: {color}; border-radius: {size // 2}px;")
    return d


def _clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            _clear(item.layout())


def _kart(baslik):
    """Kart: bg_sidebar, radius 10, ic bosluk 16; ust satir baslik + sagda yan alan. (kart, govde, sag_satir)"""
    f = QFrame()
    f.setObjectName("dlKart")
    v = QVBoxLayout(f)
    v.setContentsMargins(16, 16, 16, 16)
    v.setSpacing(12)
    head = QHBoxLayout()
    head.setSpacing(12)
    head.addWidget(_lbl(baslik, "kartBaslik"))
    head.addStretch()
    v.addLayout(head)
    return f, v, head


class _ClickRow(QWidget):
    clicked = Signal()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class _SessionRow(QWidget):
    """Calisma gecmisi satiri (40 px). Sil ikonu yalniz satirin ustundeyken gorunur."""

    def __init__(self, sess, on_delete):
        super().__init__()
        self.setObjectName("dlRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumHeight(40)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(12)

        t = _lbl(f"{sess['start_time']} – {sess['end_time']}", "muted")
        t.setFixedWidth(92)
        name = _lbl(sess["course_name"])
        name.setStyleSheet("font-size: 13px; font-weight: 600;")
        dur = _lbl(_fmt(sess["work_seconds"]))
        dur.setStyleSheet("font-size: 13px; font-weight: 600;")
        dur.setMinimumWidth(48)
        dur.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        status_raw = str(sess["status"])
        if status_raw == "tamamlandi":
            st = QLabel()
            st.setPixmap(daire_tik(C["calisma"], 16))
            st.setFixedSize(16, 16)
            ipucu_ayarla(st, STATUS_TR["tamamlandi"])
        else:
            st = _lbl(STATUS_TR.get(status_raw, status_raw))
            st.setStyleSheet(f"font-size: 12px; color: {C['asim_yazi']};")
        self.durum = st

        self._ic_off = ikon("trash", C["bg_sidebar"], 16)
        self._ic_on = ikon("trash", C["text_secondary"], 16)
        self.btn = QPushButton()
        self.btn.setObjectName("dlDelete")
        self.btn.setFixedSize(28, 28)
        self.btn.setIcon(self._ic_off)
        self.btn.setIconSize(QSize(16, 16))
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setToolTip("Oturumu sil")
        self.btn.clicked.connect(on_delete)
        if status_raw != "tamamlandi":                   # suren oturum silinemez (servis de reddeder)
            self.btn.setEnabled(False)
            self.btn.setToolTip("Süren oturum silinemez; önce Durdur'a bas.")
        self._ust(False)

        h.addWidget(_dot(sess.get("course_color") or C["text_muted"]))
        h.addWidget(t)
        h.addWidget(name, 1)
        h.addWidget(dur)
        h.addWidget(st)
        h.addWidget(self.btn)

    def _ust(self, on):
        self.btn.setIcon(self._ic_on if on else self._ic_off)
        self.btn.setProperty("ust", "true" if on else "false")
        self.btn.style().unpolish(self.btn)
        self.btn.style().polish(self.btn)

    def enterEvent(self, e):
        self._ust(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._ust(False)
        super().leaveEvent(e)


class _TaskRow(_ClickRow):
    def __init__(self, title, course_name, done):
        super().__init__()
        self.setObjectName("dlRow")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMinimumHeight(36)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(12)
        box = QLabel()
        box.setFixedSize(18, 18)
        if done:
            box.setStyleSheet(f"background: {C['text_primary']}; border-radius: 5px;")
            box.setPixmap(ikon("check", C["bg_window"], 14, 2.0).pixmap(QSize(14, 14)))
            box.setAlignment(Qt.AlignCenter)
        else:
            box.setStyleSheet(f"background: transparent; border: 1.5px solid {C['text_secondary']}; border-radius: 5px;")
        lbl = _lbl(title, wrap=True)
        if done:
            f = lbl.font()
            f.setStrikeOut(True)
            lbl.setFont(f)
            lbl.setStyleSheet(f"font-size: 13px; color: {C['text_secondary']};")
        else:
            lbl.setStyleSheet("font-size: 13px;")
        self.box, self.lbl = box, lbl
        h.addWidget(box)
        h.addWidget(lbl, 1)
        if course_name:
            h.addWidget(_lbl(course_name, "muted"))


class _OzetSeridi(QFrame):
    """Tek kart, 5 bolme (1.6fr + 4x1fr), aralarinda 1 px cizgi. Dar pencerede 3 + 2."""
    ORAN = (16, 10, 10, 10, 10)

    def __init__(self):
        super().__init__()
        self.setObjectName("dlOzet")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 14, 0, 14)
        self.grid.setHorizontalSpacing(0)
        self.grid.setVerticalSpacing(16)
        self.cells = []
        self._genis = None

    def ekle(self, w):
        self.cells.append(w)

    def yerlestir(self, genis):
        if genis == self._genis:
            return
        self._genis = genis
        for w in self.cells:
            self.grid.removeWidget(w)
        for c in range(5):
            self.grid.setColumnStretch(c, 0)
        if genis:
            for i, w in enumerate(self.cells):
                self.grid.addWidget(w, 0, i)
                self.grid.setColumnStretch(i, self.ORAN[i])
        else:
            for i, w in enumerate(self.cells):
                self.grid.addWidget(w, i // 3, i % 3)
            for c in range(3):
                self.grid.setColumnStretch(c, 1)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setPen(QColor(C["border"]))
        rows = {}
        for w in self.cells:
            rows.setdefault(w.geometry().top(), []).append(w.geometry())
        for geos in rows.values():
            for g in sorted(geos, key=lambda r: r.left())[1:]:
                p.drawLine(g.left(), g.top(), g.left(), g.bottom())
        p.end()


class _OzetHucre(QWidget):
    def __init__(self, etiket):
        super().__init__()
        self.setObjectName("tp")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 0, 16, 0)
        v.setSpacing(2)
        self.etiket = _lbl(etiket, "ozetEtiket")
        self.deger = _lbl("", "ozetDeger")
        self.deger.setTextFormat(Qt.RichText)
        v.addWidget(self.etiket)
        v.addWidget(self.deger)
        self.v = v

    def ayarla(self, metin, renk=None):
        self.deger.setText(metin)
        self.deger.setStyleSheet(f"color: {renk or C['text_primary']};")


class _Cubuk(QWidget):
    """4 px ilerleme cubugu (iz bg_selected, dolgu DURUM_CALISMA)."""

    def __init__(self):
        super().__init__()
        self.oran = 0.0
        self.setFixedHeight(4)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def ayarla(self, oran):
        self.oran = max(0.0, min(1.0, float(oran)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["bg_selected"]))
        p.drawRoundedRect(self.rect(), 2, 2)
        w = int(self.width() * self.oran)
        if w > 0:
            p.setBrush(QColor(C["calisma"]))
            p.drawRoundedRect(QRect(0, 0, max(w, 4), 4), 2, 2)
        p.end()
