"""Ozel "bos" metinli (specialValueText) sayi kutusu: tiklayip hemen yazilabilir.

Duz QSpinBox'ta "—" yazisinin yanina yazilan rakam gecersiz sayilip kaybolur. Burada odak gelince ve bosken her
tiklamada metnin tamami secilir: ilk rakam "—" isaretinin yerine gecer.
"""
from PySide6.QtCore import QEvent, QTimer
from PySide6.QtWidgets import QSpinBox


class SayiAlani(QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lineEdit().installEventFilter(self)

    def focusInEvent(self, olay):
        super().focusInEvent(olay)
        QTimer.singleShot(0, self, self.selectAll)          # tiklamanin imleci yerlestirmesinden sonra

    def eventFilter(self, nesne, olay):
        if olay.type() == QEvent.MouseButtonRelease and self.value() == self.minimum():
            self.selectAll()
        return super().eventFilter(nesne, olay)
