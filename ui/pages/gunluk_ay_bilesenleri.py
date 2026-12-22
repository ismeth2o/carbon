"""Ay bakisinin kucuk bilesenleri: akis yerlesimi, tiklanir satir, cubuk ve ay izgarasi."""
import calendar
from datetime import date

from core.gun import servis_bugunu

from PySide6.QtWidgets import QWidget, QLayout, QSizePolicy
from PySide6.QtCore import Qt, Signal, QSize, QRectF, QRect, QPoint
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from ui.pages.gunluk_ay_yardimci import WEEKDAYS


# --- kucuk bilesenler -------------------------------------------------------------
class _FlowLayout(QLayout):
    """Etiketler tasmasin diye satir kaydiran yerlesim."""

    def __init__(self, parent=None, hspace=6, vspace=6):
        super().__init__(parent)
        self._items, self._h, self._v = [], hspace, vspace
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _do(self, rect, test):
        x, y, lh = rect.x(), rect.y(), 0
        for it in self._items:
            sz = it.sizeHint()
            nx = x + sz.width()
            if nx > rect.right() + 1 and lh > 0:
                x, y, lh = rect.x(), y + lh + self._v, 0
                nx = x + sz.width()
            if not test:
                it.setGeometry(QRect(QPoint(x, y), sz))
            x = nx + self._h
            lh = max(lh, sz.height())
        return y + lh - rect.y()


class _Row(QWidget):
    """Tiklanabilir, klavye ile odaklanabilir (Tab) satir."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_StyledBackground, True)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class _Bar(QWidget):
    def __init__(self, ratio, colors):
        super().__init__()
        self._r, self._c = ratio, colors
        self.setFixedHeight(4)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._c["bg_selected"]))
        p.drawRoundedRect(self.rect(), 2, 2)
        w = int(self.width() * self._r)
        if w > 0:
            p.setBrush(QColor(self._c["text_secondary"]))
            p.drawRoundedRect(QRect(0, 0, max(w, 4), 4), 2, 2)


class _MonthGrid(QWidget):
    """Ay takvimi: notlu gunde 4 px nokta, bugun 1 px cerceve, secili gun bg_selected, gelecek soluk; pazartesi baslar."""
    HEAD_H, ROW_H, GAP = 24, 34, 2

    def __init__(self, colors):
        super().__init__()
        self.c = colors
        self.year = self.month = None
        self.dots = set()
        self.bugun = None  # mantiksal bugun (MonthOverview atar); None ise takvim gunu
        self.secili = None  # Gun gorunumundeki tarih (varsa)
        self._first, self._ndays = 0, 0
        self.setFixedHeight(self.HEAD_H + 5 * (self.ROW_H + self.GAP))

    def set_data(self, year, month, dots):
        self.year, self.month, self.dots = year, month, set(dots)
        self._first, self._ndays = calendar.monthrange(year, month)
        rows = (self._first + self._ndays + 6) // 7
        self.setFixedHeight(self.HEAD_H + rows * (self.ROW_H + self.GAP))
        self.update()

    def paintEvent(self, e):
        if self.year is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cw = self.width() / 7.0
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(self.c["text_secondary"]))
        for i, name in enumerate(WEEKDAYS):
            p.drawText(QRectF(i * cw, 0, cw, self.HEAD_H), Qt.AlignCenter, name)
        today = self.bugun or servis_bugunu(None)      # mantiksal gun (04:00)
        for d in range(1, self._ndays + 1):
            idx = self._first + d - 1
            r, c = divmod(idx, 7)
            cell = QRectF(c * cw + 1, self.HEAD_H + r * (self.ROW_H + self.GAP), cw - 2, self.ROW_H)
            dt = date(self.year, self.month, d)
            if dt == self.secili:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(self.c["menu_secili"]))    # Kâğıt: secili gun yesil zemin
                p.drawRoundedRect(cell, 6, 6)
            if dt == today:
                p.setPen(QPen(QColor(self.c["text_secondary"]), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(cell.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            p.setPen(QColor(self.c["text_muted"] if dt > today else self.c["text_primary"]))
            p.drawText(QRectF(cell.left(), cell.top() + 4, cell.width(), 18), Qt.AlignCenter, str(d))
            if d in self.dots:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(self.c["text_secondary"]))
                p.drawEllipse(QRectF(cell.center().x() - 2, cell.top() + 24, 4, 4))
        p.end()
