"""'5 dk ile başla' oturumunun 5. dakikasında gösterilen küçük soru (P4).

sonuc: "devam" | "uzat" | "bitir" | None (pencere kapatıldıysa; oturum olduğu gibi sürer).
Tetikleme ana ekran entegrasyonunda yapılır.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ui.tokens import COLORS, SPACING, TYPO

UZAT_DK = 25


class BesDkSorusu(QDialog):
    def __init__(self, parent=None, uzat_dk=UZAT_DK):
        super().__init__(parent)
        self.setWindowTitle("Güzel başladın")
        self.setModal(True)
        self.setMinimumWidth(380)
        self.sonuc = None
        self.uzat_dk = int(uzat_dk)

        k = QVBoxLayout(self)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["sm"])
        b = QLabel("Güzel başladın.")
        b.setStyleSheet(f"font-size: {TYPO['size_title']}px; font-weight: 600; color: {COLORS['text_primary']};")
        s = QLabel(f"Devam mı, {self.uzat_dk}'e uzatalım mı?")
        s.setStyleSheet(f"font-size: {TYPO['size_body']}px; color: {COLORS['text_secondary']};")
        k.addWidget(b)
        k.addWidget(s)
        k.addSpacing(SPACING["xs"])

        alt = QHBoxLayout()
        alt.setSpacing(SPACING["sm"])
        self.btn_bitir = QPushButton("Bitir")
        self.btn_bitir.setObjectName("text")
        self.btn_bitir.setAutoDefault(False)
        self.btn_bitir.clicked.connect(lambda: self._sec("bitir"))
        self.btn_devam = QPushButton("Devam")
        self.btn_devam.setAutoDefault(False)
        self.btn_devam.clicked.connect(lambda: self._sec("devam"))
        self.btn_uzat = QPushButton(f"{self.uzat_dk}'e uzat")
        self.btn_uzat.setObjectName("primary")
        self.btn_uzat.setAutoDefault(True)
        self.btn_uzat.setDefault(True)
        self.btn_uzat.clicked.connect(lambda: self._sec("uzat"))
        alt.addWidget(self.btn_bitir)
        alt.addStretch(1)
        alt.addWidget(self.btn_devam)
        alt.addWidget(self.btn_uzat)
        k.addLayout(alt)

    def _sec(self, ne):
        self.sonuc = ne
        self.accept()


def bes_dk_sor(parent=None, uzat_dk=UZAT_DK):
    """Soruyu gösterir; "devam" | "uzat" | "bitir" | None döner."""
    d = BesDkSorusu(parent, uzat_dk)
    d.exec()
    return d.sonuc
