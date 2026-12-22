"""Deneme sonucu girisi (koc onerileri 2026-12-03): tarih, tur (TYT/AYT), ders bazinda dogru/yanlis; net otomatik.

DenemeDialog(servis).exec() -> kaydedilirse servis.deneme_ekle cagrilir, self.kayit dolar. Renk/olcu tokenlardan.
"""
from datetime import date

from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from services.calisma_verisi_servisi import DENEME_AD_UZUNLUK, DENEME_TURLERI, net_hesapla
from ui.tokens import COLORS, SPACING, TYPO
from ui.duz_metin import ipucu_ayarla


class DenemeDialog(QDialog):
    def __init__(self, servis, parent=None, bugun=None):
        super().__init__(parent)
        self.servis = servis
        self.kayit = None
        self.setWindowTitle("Deneme sonucu")
        self.setModal(True)
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        v.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        v.setSpacing(SPACING["sm"])
        ust = QFormLayout()
        self.tarih = QLineEdit((bugun or date.today()).isoformat())
        self.tarih.setPlaceholderText("YYYY-AA-GG")
        self.tur = QComboBox()
        for t in DENEME_TURLERI:
            self.tur.addItem(t, t)
        self.tur.currentIndexChanged.connect(self._dersleri_kur)
        self.ad = QLineEdit()
        self.ad.setMaxLength(DENEME_AD_UZUNLUK)
        self.ad.setPlaceholderText("Deneme adı (isteğe bağlı)")
        ust.addRow("Tarih", self.tarih)
        ust.addRow("Tür", self.tur)
        ust.addRow("Ad", self.ad)
        v.addLayout(ust)
        self.ders_alani = QWidget()
        self.ders_form = QFormLayout(self.ders_alani)
        self.ders_form.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.ders_alani)
        self.lbl_net = QLabel("")
        self.lbl_hata = QLabel("")
        self.lbl_hata.setWordWrap(True)
        self.lbl_hata.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px;")
        v.addWidget(self.lbl_net)
        v.addWidget(self.lbl_hata)
        alt = QHBoxLayout()
        vazgec = QPushButton("Vazgeç")
        vazgec.setObjectName("text")
        vazgec.clicked.connect(self.reject)
        self.btn_kaydet = QPushButton("Kaydet")
        self.btn_kaydet.setObjectName("primary")
        self.btn_kaydet.setDefault(True)
        self.btn_kaydet.clicked.connect(self.kaydet)
        alt.addWidget(vazgec)
        alt.addStretch(1)
        alt.addWidget(self.btn_kaydet)
        v.addLayout(alt)
        self.alanlar = {}
        self._dersleri_kur()

    def _dersleri_kur(self, _i=None):
        while self.ders_form.rowCount():
            self.ders_form.removeRow(0)
        self.alanlar = {}
        for ad, soru in self.servis.deneme_dersleri(self.tur.currentData()):
            satir = QHBoxLayout()
            d, y = QSpinBox(), QSpinBox()
            for x, ipucu in ((d, "doğru"), (y, "yanlış")):
                x.setRange(0, soru)
                ipucu_ayarla(x, f"{ad} {ipucu} (en fazla {soru} soru)")
                x.valueChanged.connect(self._net_guncelle)
            satir.addWidget(QLabel("D"))
            satir.addWidget(d)
            satir.addWidget(QLabel("Y"))
            satir.addWidget(y)
            self.ders_form.addRow(f"{ad} ({soru})", satir)
            self.alanlar[ad] = (d, y)
        self._net_guncelle()

    def degerler(self):
        return {ad: (d.value(), y.value()) for ad, (d, y) in self.alanlar.items() if d.value() or y.value()}

    def _net_guncelle(self, _v=None):
        net = sum(net_hesapla(d, y) for d, y in self.degerler().values())
        self.lbl_net.setText(f"Toplam net: {net:.2f}".replace(".", ","))

    def kaydet(self):
        try:
            self.kayit = self.servis.deneme_ekle(self.tarih.text().strip(), self.tur.currentData(), self.degerler(),
                                                 ad=self.ad.text())
        except ValueError as e:
            self.lbl_hata.setText(str(e))
            return False
        self.accept()
        return True
