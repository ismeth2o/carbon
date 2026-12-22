"""Koc sayfasinin arayuz kurulumu (ust cubuk, sohbet alani, hazir sorular, giris kutusu)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ui.tokens import COLORS, DURUM, RADIUS, SPACING, TYPO
from .giris_kutusu import GirisKutusu
from .sayfa_sabitleri import HAZIR_SORULAR, MOD_SECENEKLERI, YUKSEK_UYARISI, CIP_YUKSEKLIK


class SayfaKurulumu:
    """KocSayfasi'na karistirilir: arayuz kurulumu."""

    # ---- arayuz
    def _kur(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(SPACING["page_margin"], SPACING["page_margin"], SPACING["page_margin"],
                             SPACING["page_margin"])
        v.setSpacing(SPACING["section_gap"])
        ust = QHBoxLayout()
        baslik = QLabel("Koç")
        baslik.setObjectName("pageTitle")
        baslik.setStyleSheet(f"font-size: {TYPO['size_title']}px; font-weight: 600; color: {COLORS['text_primary']}; "
                             f"background: transparent;")
        ust.addWidget(baslik)
        ust.addStretch(1)
        self.lbl_model = QLabel("")
        self.lbl_model.setObjectName("kocModelEtiketi")
        self.lbl_model.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; "
                                     f"background: transparent;")
        self.cmb_model = QComboBox()
        self.cmb_model.setObjectName("kocModelSecici")
        self.cmb_model.setToolTip("Düşük: Sonnet, ucuz ve dar. Yüksek: Opus + Chrome, pahalı.")
        for anahtar, ad in MOD_SECENEKLERI:
            self.cmb_model.addItem(ad, anahtar)
        self.cmb_model.currentIndexChanged.connect(self._model_degisti)
        self.lbl_internet = QLabel("")
        self.lbl_internet.setObjectName("kocInternetEtiketi")
        self.lbl_internet.setToolTip("Koç'un bu modda internete ne kadar erişebildiği.")
        self.lbl_internet.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px; "
                                        f"border: 1px solid {COLORS['border']}; border-radius: {RADIUS['sm']}px; "
                                        f"padding: 1px {SPACING['xs']}px; background: transparent;")
        ust.addWidget(self.lbl_internet)
        ust.addWidget(self.lbl_model)
        ust.addWidget(self.cmb_model)
        self.btn_gecmis = QPushButton("Geçmiş")
        self.btn_gecmis.setObjectName("kocGecmis")
        self.btn_gecmis.setCursor(Qt.PointingHandCursor)
        self.btn_gecmis.setStyleSheet(self._ikincil_stil())
        self.btn_gecmis.setToolTip("Geçmiş sohbetler: aç, devam et ya da sil.")
        self.btn_gecmis.clicked.connect(self.gecmisi_ac)
        self.btn_gecmis.setVisible(self.gecmis is not None)
        ust.addWidget(self.btn_gecmis)
        self.btn_yeni = QPushButton("Yeni sohbet")
        self.btn_yeni.setObjectName("kocYeniSohbet")
        self.btn_yeni.setCursor(Qt.PointingHandCursor)
        self.btn_yeni.setStyleSheet(self._ikincil_stil())
        self.btn_yeni.clicked.connect(self.yeni_sohbet)
        ust.addWidget(self.btn_yeni)
        v.addLayout(ust)
        self.lbl_uyari = QLabel(YUKSEK_UYARISI)
        self.lbl_uyari.setObjectName("kocYuksekUyari")
        self.lbl_uyari.setWordWrap(True)
        self.lbl_uyari.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; "
                                     f"background: transparent;")
        v.addWidget(self.lbl_uyari)
        self._model_goster(self._istemci_modu())

        self.kaydirma = QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setFrameShape(QFrame.NoFrame)
        self.kaydirma.setStyleSheet("background: transparent;")
        self.icerik = QWidget()
        self.icerik.setStyleSheet("background: transparent;")
        self.sohbet = QVBoxLayout(self.icerik)
        self.sohbet.setContentsMargins(0, 0, SPACING["xs"], 0)
        self.sohbet.setSpacing(SPACING["sm"])
        self.sohbet.addStretch(1)
        self.kaydirma.setWidget(self.icerik)
        v.addWidget(self.kaydirma, 1)

        self.hazir_alani = QWidget()               # hazir soru cipleri: yalniz sohbet bosken gorunur
        self.hazir = QHBoxLayout(self.hazir_alani)
        self.hazir.setContentsMargins(0, 0, 0, 0)
        self.hazir.setSpacing(SPACING["xs"])
        self.btn_hazir = []
        for s in HAZIR_SORULAR:
            b = QPushButton(s)
            b.setObjectName("kocHazirSoru")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(CIP_YUKSEKLIK)
            b.setStyleSheet(self._cip_stili())
            b.clicked.connect(lambda _=False, s=s: self.gonder(s))
            self.hazir.addWidget(b)
            self.btn_hazir.append(b)
        self.hazir.addStretch(1)
        v.addWidget(self.hazir_alani)

        bekle = QHBoxLayout()
        self.lbl_bekle = QLabel("Koç düşünüyor…")
        self.lbl_bekle.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; "
                                     f"background: transparent;")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        self.bar.setMaximumWidth(160)
        self.bar.setStyleSheet(f"QProgressBar {{ background: {COLORS['bg_selected']}; border: none; "
                               f"border-radius: 2px; }} QProgressBar::chunk {{ background: {DURUM['calisma']}; "
                               f"border-radius: 2px; }}")
        self.btn_iptal = QPushButton("İptal")
        self.btn_iptal.setCursor(Qt.PointingHandCursor)
        self.btn_iptal.setStyleSheet(self._ikincil_stil())
        self.btn_iptal.clicked.connect(self.iptal_et)
        for w in (self.lbl_bekle, self.bar, self.btn_iptal):
            bekle.addWidget(w)
        bekle.addStretch(1)
        self.bekle_alani = QWidget()
        self.bekle_alani.setLayout(bekle)
        bekle.setContentsMargins(0, 0, 0, 0)
        self.bekle_alani.setVisible(False)
        v.addWidget(self.bekle_alani)

        self.giris_kutusu = GirisKutusu("Koç'a yaz…")
        self.giris = self.giris_kutusu.metin
        self.btn_gonder = self.giris_kutusu.btn_gonder
        self.btn_mikrofon = self.giris_kutusu.btn_mikrofon
        self.giris_kutusu.gonder.connect(self.gonder)
        v.addWidget(self.giris_kutusu)
