"""Molalar sayfasinin arayuz kurulumu: baslik, hareket listesi ve sag sutun (mixin)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QComboBox, QPushButton, QDoubleSpinBox, QFrame, QScrollArea,
)

from ui.pages.molalar_bilesenler import BakiyeCizgisi, MetrikKarti, Segment, bilgi_simgesi, etiket, kart, seffaf
from ui.pages.molalar_sayfa_sabitleri import CEZA_IPUCU, ICERIK_AZAMI, SAG_SUTUN, SUZGECLER


class MolalarKurulumu:
    """BreaksPage karisimi: yalniz kurulum; durum BreaksPage'dedir."""

    # ---------------------------------------------------------- arayuz
    def _build_ui(self):
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        self.kaydirma = QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setFrameShape(QFrame.NoFrame)
        self.kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydirma.viewport().setObjectName("tp")
        dis.addWidget(self.kaydirma)

        tutucu = seffaf(QWidget())
        sar = QHBoxLayout(tutucu)
        self._sayfa_sar = sar
        sar.setContentsMargins(32, 24, 32, 24)
        icerik = seffaf(QWidget())
        icerik.setMaximumWidth(ICERIK_AZAMI)
        root = QVBoxLayout(icerik)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        sar.addWidget(icerik, 100)
        sar.addStretch(1)
        self.kaydirma.setWidget(tutucu)

        # --- baslik + ders secici
        head = QHBoxLayout()
        head.setSpacing(16)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(etiket("Molalar", "mlBaslik"))
        titles.addWidget(etiket("Bakiye, ihtiyaç molaları ve cezalar", "mlAltBaslik"))
        head.addLayout(titles)
        head.addStretch()
        self.combo = QComboBox()
        self.combo.setMinimumWidth(180)
        self.combo.setCursor(Qt.PointingHandCursor)
        self.combo.currentIndexChanged.connect(self._refresh)
        head.addWidget(self.combo, 0, Qt.AlignTop)
        root.addLayout(head)
        root.addSpacing(8)

        # --- metrik kartlari
        self.card_balance = MetrikKarti("Mola bakiyesi", "Kazanılan − kullanılan",
                                        "Kazanılan − kullanılan")
        self.card_used = MetrikKarti("Bugün kullanılan", "Planlı molalar")
        self.card_need = MetrikKarti("İhtiyaç molası", "Bugün", "Bakiyeden düşmez")
        self.card_debt = MetrikKarti("Mola borcu", "Eksiye düşen bakiye")
        self._stat_cards = [self.card_balance, self.card_used, self.card_need, self.card_debt]
        self.stats_grid = QGridLayout()
        self.stats_grid.setSpacing(12)
        for i, card in enumerate(self._stat_cards):
            self.stats_grid.addWidget(card, 0, i)
            self.stats_grid.setColumnStretch(i, 1)
        root.addLayout(self.stats_grid)

        # --- govde: Hareketler | sag sutun
        self.govde = QGridLayout()
        self.govde.setSpacing(12)
        self.hareket_karti = self._build_hareketler()
        self.sag_sutun = self._build_sag_sutun()
        self.govde.addWidget(self.hareket_karti, 0, 0)
        self.govde.addWidget(self.sag_sutun, 0, 1, Qt.AlignTop)
        self.govde.setColumnStretch(0, 1)
        root.addLayout(self.govde, 1)

    def _build_hareketler(self):
        k, lay = kart()
        k.setMinimumHeight(420)
        bas = QHBoxLayout()
        bas.setSpacing(12)
        bas.addWidget(etiket("Hareketler", "mlKartBaslik"))
        bas.addStretch()
        self.suzgec = Segment(SUZGECLER)
        self.suzgec.secildi.connect(lambda _k: self._listeyi_doldur())
        bas.addWidget(self.suzgec)
        lay.addLayout(bas)
        lay.addSpacing(12)
        self.liste_kaydirma = QScrollArea()
        self.liste_kaydirma.setWidgetResizable(True)
        self.liste_kaydirma.setFrameShape(QFrame.NoFrame)
        self.liste_kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.liste_kaydirma.viewport().setObjectName("tp")
        self.liste_ic = seffaf(QWidget())
        self.liste_lay = QVBoxLayout(self.liste_ic)
        self.liste_lay.setContentsMargins(0, 0, 4, 0)
        self.liste_lay.setSpacing(0)
        self.liste_kaydirma.setWidget(self.liste_ic)
        lay.addWidget(self.liste_kaydirma, 1)
        return k

    def _build_sag_sutun(self):
        sag = seffaf(QWidget())
        sag.setFixedWidth(SAG_SUTUN)
        v = QVBoxLayout(sag)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)

        # bakiye cizgisi (veri < 2 gunse gizli)
        self.bakiye_karti, bl = kart()
        bl.addWidget(etiket("Bakiye · son 7 gün", "mlKartBaslik"))
        bl.addSpacing(4)
        self.bakiye_cizgisi = BakiyeCizgisi()
        bl.addWidget(self.bakiye_cizgisi)
        self.bakiye_karti.setVisible(False)
        v.addWidget(self.bakiye_karti)

        # izinsiz mola cezasi
        ck, cl = kart()
        bas = QHBoxLayout()
        bas.setSpacing(6)
        bas.addWidget(etiket("İzinsiz mola cezası", "mlKartBaslik"))
        bas.addWidget(bilgi_simgesi(CEZA_IPUCU))
        bas.addStretch()
        cl.addLayout(bas)
        cl.addSpacing(12)
        cl.addWidget(etiket("İzinsiz süre", "mlEtiket"))
        cl.addSpacing(6)
        self.pen_spin = QDoubleSpinBox()
        self.pen_spin.setRange(0.1, 120)
        self.pen_spin.setDecimals(1)
        self.pen_spin.setSuffix(" dk")
        self.pen_spin.setValue(5)
        # Oklar QSS ile gizli (NoButtons + stilli kenar Qt'de girdiyi 1 px'e dusuruyor)
        self.pen_spin.setFixedHeight(32)
        self.pen_spin.valueChanged.connect(self._update_penalty_preview)
        cl.addWidget(self.pen_spin)
        cl.addSpacing(8)
        cips = QHBoxLayout()
        cips.setSpacing(6)
        self.pen_chips = {}
        for mins in (5, 10, 15, 30):
            b = QPushButton(f"{mins} dk")
            b.setObjectName("mlCip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, val=mins: self.pen_spin.setValue(val))
            cips.addWidget(b)
            self.pen_chips[mins] = b
        cips.addStretch()
        cl.addLayout(cips)
        cl.addSpacing(12)
        self.pen_preview = etiket("", "mlEtiket", wrap=True)
        cl.addWidget(self.pen_preview)
        cl.addSpacing(12)
        self.pen_btn = QPushButton("Ceza uygula")
        self.pen_btn.setObjectName("mlIkincil")
        self.pen_btn.setCursor(Qt.PointingHandCursor)
        self.pen_btn.clicked.connect(self._apply_penalty)
        cl.addWidget(self.pen_btn)
        self.pen_feedback = etiket("", "mlEtiket", wrap=True)
        self.pen_feedback.setVisible(False)
        cl.addSpacing(8)
        cl.addWidget(self.pen_feedback)
        v.addWidget(ck)
        v.addStretch()
        self._cip_isaretle()
        return sag
