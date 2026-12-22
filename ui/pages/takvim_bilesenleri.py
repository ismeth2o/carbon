"""Takvim sayfasinin yapi taslari (ui/pages/calendar_page'den ayrildi): calisma verisi
kaynagi, gun hucresi ve not penceresi. Not / yapilacak deposu database/takvim_deposu.py'dadir."""
from datetime import date
from core.gun import servis_bugunu
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QSizePolicy, QTextEdit, QDialog, QLineEdit, QComboBox,
)
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QPainter, QColor, QFont
from database.takvim_deposu import TakvimDeposu
from ui import mesaj_kutusu

from ui.tokens import COLORS as C, FONTS as F, SPACING as S, SIZES as Z
from ui.components import PillButton, make_font

ICON_DIR = (Path(__file__).resolve().parents[2] / "assets" / "icons").as_posix()

_GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
_AYLAR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
          "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


# Yerel not / yapilacak deposu database/ katmaninda; eski ad (LocalStore) korunur.
LocalStore = TakvimDeposu


# ============================================================
# Calisma verisi arayuzu (kronometre entegrasyonu)  -- DEGISMEDI
# ============================================================
def oturum_saniyesi(o):
    """Takvim oturumunun suresi (sn). Toplam saniyeden alinip bir kez yuvarlanir: Istatistik ile ayni sayi."""
    sn = o.get("duration_seconds")
    return int(sn if sn is not None else (o.get("duration_minutes") or 0) * 60)


class WorkDataSource:
    def get_sessions_for_date(self, target_date: date) -> list:
        return []

    def get_breaks_for_date(self, target_date: date) -> dict:
        return {"earned_minutes": 0, "used_minutes": 0, "needed_minutes": 0}

    def get_daily_target_minutes(self) -> int:
        return 0

    def get_daily_work_minutes(self, d):
        return sum(s.get("duration_minutes", 0) for s in self.get_sessions_for_date(d))

    def get_daily_break_minutes(self, d):
        b = self.get_breaks_for_date(d)
        return b.get("earned_minutes", 0) + b.get("used_minutes", 0)

    def get_daily_general_minutes(self, d):
        return self.get_daily_work_minutes(d) + self.get_daily_break_minutes(d)


# ============================================================
# Yardimcilar
# ============================================================
def _hline():
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {C['border']};")
    return f


def _caption(text, wrap=False):
    l = QLabel(text)
    l.setTextFormat(Qt.PlainText)                 # ders adi gibi kullanici metni de buradan gecer
    l.setStyleSheet(f"font-size: {F['size_hint']}px; color: {C['text_secondary']}; background: transparent;")
    l.setWordWrap(wrap)
    return l


_CHECK_STYLE = f"""
QCheckBox {{ color: {C['text_primary']}; font-size: {F['size_body']}px; spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 8px;
                        border: 1.5px solid {C['text_secondary']}; background: transparent; }}
QCheckBox::indicator:checked {{ background: {C['accent_btn']}; border: 1.5px solid {C['accent_btn']};
                                image: url({ICON_DIR}/check.svg); }}
"""

_INPUT_STYLE = (f"background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']}; "
                f"border-radius: 8px; padding: 8px 12px; font-size: {F['size_body']}px;")


class DayCell(QWidget):
    """Takvim hucresi: sayi + (varsa) oturum noktalari. Cerceve yok."""
    clicked = Signal(object)

    def __init__(self, d, in_month, selected, today, dots, parent=None):
        super().__init__(parent)
        self._d, self._in_month = d, in_month
        self._selected, self._today, self._dots = selected, today, min(dots, 3)
        self._hover = False
        self.setFixedHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self._d)
        super().mouseReleaseEvent(e)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)

        p.setPen(Qt.NoPen)
        if self._selected:
            p.setBrush(QColor(C["accent_btn"]))
            p.drawRoundedRect(r, 10, 10)
        elif self._hover:
            p.setBrush(QColor(C["bg_hover"]))
            p.drawRoundedRect(r, 10, 10)

        if self._selected:
            col = C["accent_text"]
        elif self._today:
            col = C["accent"]
        elif self._in_month:
            col = C["text_primary"]
        else:
            col = C["disabled_text"]
        strong = self._selected or self._today
        p.setFont(make_font(F["size_body"], QFont.Weight.DemiBold if strong else QFont.Weight.Normal))
        p.setPen(QColor(col))
        p.drawText(QRectF(r.x(), r.y() + 8, r.width(), 20), Qt.AlignCenter, str(self._d.day))

        if self._dots:
            size, gap = 4, 4
            total = self._dots * size + (self._dots - 1) * gap
            x = r.center().x() - total / 2
            y = r.bottom() - 11
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent_text"] if self._selected else C["accent"]))
            for i in range(self._dots):
                p.drawEllipse(QRectF(x + i * (size + gap), y, size, size))


# ============================================================
# Not dialogu
# ============================================================
class NoteDialog(QDialog):
    NOTE_TYPES = [
        ("daily",  "Günlük not"),
        ("course", "Ders notu"),
        ("review", "Gün sonu değerlendirmesi"),
    ]

    def __init__(self, parent=None, selected_date=None, note=None):
        super().__init__(parent)
        self.selected_date = selected_date or servis_bugunu(None)     # mantiksal gun (04:00)
        self.note = note
        self.result_data = None
        self.setWindowTitle("Notu düzenle" if note else "Yeni not")
        self.setMinimumWidth(480)
        self.setMinimumHeight(440)

        v = QVBoxLayout(self)
        v.setSpacing(S["xs"])
        v.setContentsMargins(S["lg"], S["lg"], S["lg"], S["lg"])

        header = QLabel("Notu düzenle" if note else "Yeni not")
        header.setObjectName("pageTitle")
        v.addWidget(header)
        v.addSpacing(S["xs"])

        v.addWidget(_caption("Not türü"))
        self.type_combo = QComboBox()
        self.type_combo.setFixedHeight(Z["combo_height"])
        for k, l in self.NOTE_TYPES:
            self.type_combo.addItem(l, k)
        v.addWidget(self.type_combo)

        self.course_label = _caption("Ders")
        self.course_combo = QComboBox()
        self.course_combo.setEditable(True)
        self.course_combo.setFixedHeight(Z["combo_height"])
        for c in ["Matematik", "Fizik", "Kimya", "Biyoloji", "Türkçe", "Tarih", "Coğrafya"]:
            self.course_combo.addItem(c)
        self.course_combo.setCurrentIndex(-1)
        v.addWidget(self.course_label)
        v.addWidget(self.course_combo)

        v.addWidget(_caption("Başlık"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Kısa başlık")
        self.title_edit.setStyleSheet(_INPUT_STYLE)
        v.addWidget(self.title_edit)

        v.addWidget(_caption("İçerik"))
        self.content_edit = QTextEdit()
        self.content_edit.setPlaceholderText("Notun içeriği...")
        self.content_edit.setStyleSheet(_INPUT_STYLE)
        v.addWidget(self.content_edit, 1)

        v.addSpacing(S["xs"])
        btns = QHBoxLayout()
        btns.addStretch()
        cancel = PillButton("İptal")
        ok = PillButton("Kaydet", "primary")
        ok.clicked.connect(self._accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        v.addLayout(btns)

        self.type_combo.currentIndexChanged.connect(self._on_type_changed)
        self._on_type_changed()

        if note:
            idx = self.type_combo.findData(note.get("note_type") or "daily")
            if idx >= 0: self.type_combo.setCurrentIndex(idx)
            if note.get("course"): self.course_combo.setCurrentText(note["course"])
            self.title_edit.setText(note.get("title") or "")
            self.content_edit.setPlainText(note.get("content") or "")

    def _on_type_changed(self):
        is_c = self.type_combo.currentData() == "course"
        self.course_label.setVisible(is_c)
        self.course_combo.setVisible(is_c)

    def _accept(self):
        content = self.content_edit.toPlainText().strip()
        if not content:
            mesaj_kutusu.uyari(self, "İçerik boş", "Not için birkaç kelime yazıp yeniden kaydedebilirsin.")
            return
        ntype = self.type_combo.currentData()
        course = self.course_combo.currentText().strip() or None if ntype == "course" else None
        self.result_data = {
            "title": self.title_edit.text().strip() or None,
            "content": content, "note_type": ntype, "course": course,
        }
        self.accept()
