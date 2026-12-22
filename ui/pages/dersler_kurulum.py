"""Dersler sayfasinin arayuz kurulumu: stil, baslik, metrikler, liste / pay / bos kartlari (mixin)."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ui.pages.dersler_bilesenleri import (
    AILE, HIZLI_ADLAR, VARSAYILAN, Nokta, PayCubugu, SimgeKutusu, dugme, dugme_qss, etiket,
)
from ui.pages.stats_tokenlar import OLCU, YEDEK_DERS_RENKLERI
from ui.tokens import COLORS as C, RADIUS, TYPO, kart_qss
from ui.pages.dersler_satir import SUTUNLAR, _hucre, _kart, _nokta_ikonu, _satir_yerlesimi, _seffaf


class DerslerKurulumu:
    """CoursesPage karisimi: yalniz kurulum; durum CoursesPage'dedir."""

    # ============================================================
    # UI
    # ============================================================
    def _qss(self):
        return dugme_qss() + f"""
CoursesPage {{ background: {C['bg_window']}; }}
CoursesPage QLabel {{ background: transparent; color: {C['text_primary']}; font-family: {AILE}; font-size: 13px; }}
QWidget#tp {{ background: transparent; }}
QLabel#dBaslik {{ font-size: 20px; font-weight: 600; }}
QLabel#dAltYazi, QLabel#dIkincil {{ color: {C['text_secondary']}; }}
QLabel#dKartBaslik {{ font-size: 14px; font-weight: 600; }}
QLabel#dEtiket, QLabel#dYard {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#dMetrik {{ font-size: 24px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#dMetrikOrta {{ font-size: 20px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#dDersAd {{ font-weight: 600; }}
QLabel#dTabloBaslik {{ font-size: 12px; font-weight: 600; color: {C['text_secondary']}; }}
QLabel#dBosBaslik {{ font-size: 15px; font-weight: 600; }}
QLabel#dLejant {{ font-size: 13px; }}
QFrame#dKart {{ {kart_qss()} }}
QWidget#dTabloBasi {{ background: transparent; border-bottom: 1px solid {C['border']}; }}
QFrame#dSatir {{ background: transparent; border: none; border-bottom: 1px solid {C['border']};
    border-radius: 0; }}
QFrame#dSatir[son="true"] {{ border-bottom: 1px solid transparent; }}
QFrame#dSatir:hover {{ background: {C['bg_hover']}; border-bottom: 1px solid transparent;
    border-radius: {RADIUS['btn']}px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['border_strong']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

    def _build_ui(self):
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(self._qss())
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)

        self.kaydirma = QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setFrameShape(QFrame.NoFrame)
        self.kaydirma.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kaydirma.viewport().setObjectName("tp")
        dis.addWidget(self.kaydirma)

        tutucu = _seffaf(QWidget())
        self._sayfa_sar = QHBoxLayout(tutucu)
        self._sayfa_sar.setContentsMargins(OLCU["sayfa_yatay"], OLCU["sayfa_dikey"], OLCU["sayfa_yatay"],
                                           OLCU["sayfa_dikey"])
        icerik = _seffaf(QWidget())
        icerik.setMaximumWidth(OLCU["icerik_azami"])
        self.icerik = QVBoxLayout(icerik)
        self.icerik.setContentsMargins(0, 0, 0, 0)
        self.icerik.setSpacing(16)
        self._sayfa_sar.addWidget(icerik, 100)
        self._sayfa_sar.addStretch(1)
        self.kaydirma.setWidget(tutucu)

        self._baslik()
        self._metrikler()
        self._liste_karti()
        self._pay_karti()
        self._bos_kart()
        self.icerik.addStretch()

    def _baslik(self):
        sat = QHBoxLayout()
        sat.setSpacing(12)
        sol = QVBoxLayout()
        sol.setSpacing(4)
        self.lbl_baslik = etiket("Dersler", "dBaslik")
        self.lbl_alt = etiket("", "dAltYazi")
        sol.addWidget(self.lbl_baslik)
        sol.addWidget(self.lbl_alt)
        sat.addLayout(sol, 1)
        self.btn_ekle = dugme("Ders ekle", "dBirincil", ikon="arti", ipucu="Ders ekle")
        self.btn_ekle.clicked.connect(lambda _=False: self.add_course())
        sat.addWidget(self.btn_ekle, 0, Qt.AlignVCenter)
        self.icerik.addLayout(sat)

    def _metrik(self, baslik):
        kart = QFrame()
        kart.setObjectName("dKart")
        lay = QVBoxLayout(kart)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)
        kart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        e = etiket(baslik, "dEtiket")
        deger_sat = QHBoxLayout()
        deger_sat.setSpacing(8)
        nokta = Nokta(C["text_secondary"], 8)
        nokta.setVisible(False)
        v = etiket("—", "dMetrik")
        deger_sat.addWidget(nokta, 0, Qt.AlignVCenter)
        deger_sat.addWidget(v, 1)
        a = etiket("", "dYard")
        lay.addWidget(e)
        lay.addLayout(deger_sat)
        lay.addWidget(a)
        return {"widget": kart, "title": e, "value": v, "sub": a, "dot": nokta}

    def _metrikler(self):
        self.m_sayi = self._metrik("Ders sayısı")
        self.m_hafta = self._metrik("Bu hafta")
        self.m_en = self._metrik("En çok çalışılan")
        self.m_en["value"].setObjectName("dMetrikOrta")
        self.m_blok = self._metrik("Ortalama blok")
        self._metrik_kartlari = [self.m_sayi, self.m_hafta, self.m_en, self.m_blok]
        self.metrik_kap = _seffaf(QWidget())
        self.metrik_izgara = QGridLayout(self.metrik_kap)
        self.metrik_izgara.setContentsMargins(0, 0, 0, 0)
        self.metrik_izgara.setSpacing(12)
        for i, k in enumerate(self._metrik_kartlari):
            self.metrik_izgara.addWidget(k["widget"], 0, i)
            self.metrik_izgara.setColumnStretch(i, 1)
        self.icerik.addWidget(self.metrik_kap)

    def _liste_karti(self):
        self.liste_karti, lay = _kart()
        lay.setSpacing(0)
        lay.addWidget(etiket("Ders listesi", "dKartBaslik"))
        lay.addSpacing(12)
        self.tablo_basi = QWidget()
        self.tablo_basi.setObjectName("dTabloBasi")
        self.tablo_basi.setAttribute(Qt.WA_StyledBackground, True)
        self.tablo_basi.setFixedHeight(28)
        h = _satir_yerlesimi(self.tablo_basi)
        self.baslik_hucreleri = {}
        for anahtar, metin, gen, saga in SUTUNLAR:
            hc = _hucre(etiket(metin, "dTabloBaslik"), gen, saga, sol_bosluk=8 if anahtar == "ad" else 12)
            self.baslik_hucreleri[anahtar] = hc
            h.addWidget(hc, 16 if gen is None else 0)
        lay.addWidget(self.tablo_basi)
        self.satir_kap = _seffaf(QWidget())
        self.satir_lay = QVBoxLayout(self.satir_kap)
        self.satir_lay.setContentsMargins(0, 0, 0, 0)
        self.satir_lay.setSpacing(0)
        lay.addWidget(self.satir_kap)
        self.list_widget = self.satir_kap           # eski ad (liste kabi)
        self.icerik.addWidget(self.liste_karti)

    def _pay_karti(self):
        self.pay_karti, lay = _kart()
        lay.setSpacing(0)
        bas = QHBoxLayout()
        bas.addWidget(etiket("Bu haftaki pay", "dKartBaslik"), 1)
        self.lbl_pay_toplam = etiket("", "dYard")
        bas.addWidget(self.lbl_pay_toplam)
        lay.addLayout(bas)
        lay.addSpacing(8)
        self.pay_cubugu = PayCubugu()
        lay.addWidget(self.pay_cubugu)
        lay.addSpacing(12)
        self.lbl_lejant = etiket("", "dLejant")
        self.lbl_lejant.setTextFormat(Qt.RichText)
        self.lbl_lejant.setWordWrap(True)
        lay.addWidget(self.lbl_lejant)
        self.icerik.addWidget(self.pay_karti)

    def _bos_kart(self):
        self.bos_karti, lay = _kart(ic=32)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignHCenter)
        lay.addWidget(SimgeKutusu("ders"), 0, Qt.AlignHCenter)
        lay.addSpacing(8)
        lay.addWidget(etiket("İlk dersini ekle", "dBosBaslik"), 0, Qt.AlignHCenter)
        lay.addWidget(etiket("Süreleri ve rengi sonra da değiştirebilirsin.", "dAltYazi"), 0, Qt.AlignHCenter)
        lay.addSpacing(12)
        cipler = QHBoxLayout()
        cipler.setSpacing(8)
        cipler.addStretch()
        self.cipler = []
        for i, ad in enumerate(HIZLI_ADLAR):
            renk = YEDEK_DERS_RENKLERI[i % len(YEDEK_DERS_RENKLERI)]
            b = dugme(ad, "dCip", ipucu=f"{ad} ekle")
            b.setIcon(_nokta_ikonu(renk))
            b.setIconSize(QSize(8, 8))
            b.clicked.connect(lambda _=False, a=ad, r=renk: self.add_course(a, r))
            self.cipler.append(b)
            cipler.addWidget(b)
        cipler.addStretch()
        lay.addLayout(cipler)
        lay.addSpacing(16)
        self.btn_bos_ekle = dugme("Ders ekle", "dBirincil", ikon="arti", ipucu="Ders ekle")
        self.btn_bos_ekle.clicked.connect(lambda _=False: self.add_course())
        lay.addWidget(self.btn_bos_ekle, 0, Qt.AlignHCenter)
        lay.addSpacing(12)
        lay.addWidget(etiket(f"Varsayılan: {VARSAYILAN['work']} dk çalışma · {VARSAYILAN['break']} dk mola", "dYard"),
                      0, Qt.AlignHCenter)
        self.bos_karti.setMinimumHeight(360)
        self.icerik.addWidget(self.bos_karti)
