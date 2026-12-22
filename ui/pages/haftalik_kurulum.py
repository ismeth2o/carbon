"""Haftam sayfasinin arayuz kurulumu: stil, kart / etiket yardimcilari ve sayfa iskeleti (mixin)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ui.tokens import COLORS as C, DURUM_ASIM_YAZI, DURUM_CALISMA_YAZI, TYPO, kart_qss
from ui.pages.haftalik_bilesenleri import (
    ARALIK, GunCubuklari, ICERIK_AZAMI, IC_BOSLUK, KENAR_UST, KENAR_YAN, _Lejant, _Simge, _font,
)


class HaftalikKurulumu:
    """HaftalikPage karisimi: yalniz kurulum; durum HaftalikPage'dedir."""

    @staticmethod
    def _qss():
        return (
            f"QWidget#hfSeffaf, QWidget#hfSatir {{ background: transparent; }}"
            f"QFrame#hfKart, QFrame#hfSerit {{ {kart_qss()} }}"
            f"QFrame#hfKart QLabel, QFrame#hfSerit QLabel {{ background: transparent; }}"
            f"QLabel#hfBaslik {{ font-size: 20px; font-weight: 600; color: {C['text_primary']}; }}"
            f"QLabel#hfAltBaslik {{ font-size: 13px; color: {C['text_secondary']}; }}"
            f"QLabel#hfKartBaslik {{ font-size: 14px; font-weight: 600; color: {C['text_primary']}; }}"
            f"QLabel#hfEtiket, QLabel#hfIkincil {{ font-size: 12px; color: {C['text_secondary']}; }}"
            f"QLabel#hfSeritGri {{ font-size: 12px; color: {C['text_primary']}; background: {C['serit']}; "
            f"border-radius: 10px; padding: 8px 10px; }}"
            f"QLabel#hfDeger {{ font-size: 24px; font-weight: 600; color: {C['text_primary']}; "
            f"font-family: {TYPO['family_mono']}; }}"
            f"QLabel#hfDeger[bos=\"true\"] {{ color: {C['text_muted']}; }}"
            f"QLabel#hfBasari {{ font-size: 13px; color: {C['text_primary']}; }}"
            f"QLabel#hfGovde {{ font-size: 13px; color: {C['text_primary']}; }}"
            f"QLabel#hfPay {{ font-size: 12px; color: {C['text_secondary']}; }}"
            f"QLabel#hfOneri {{ font-size: 18px; font-weight: 600; color: {C['text_primary']}; }}"
            f"QLabel#hfOneri[bos=\"true\"] {{ color: {C['text_muted']}; }}"
            f"QLabel#hfOnay {{ font-size: 12px; color: {C['text_secondary']}; }}"
            f"QLabel#hfOnay[hata=\"true\"] {{ color: {DURUM_ASIM_YAZI}; }}"
            f"QScrollArea {{ background: transparent; border: none; }}")

    # ---------------------------------------------------------------- kurulum
    @staticmethod
    def _kart(ic=IC_BOSLUK, ad="hfKart"):
        k = QFrame()
        k.setObjectName(ad)                    # sade kart: kenarsiz, yumusak kose (QSS yukarida)
        lay = QVBoxLayout(k)
        lay.setContentsMargins(ic, ic, ic, ic)
        lay.setSpacing(ARALIK)
        return k, lay

    @staticmethod
    def _etiket(metin="", ad="hfIkincil", sar=True):
        l = QLabel(metin)
        l.setTextFormat(Qt.PlainText)    # ders adlari HTML olarak yorumlanmaz; bicimli sayilar acikca RichText
        l.setObjectName(ad)
        l.setWordWrap(sar)
        return l

    @staticmethod
    def _seffaf(w=None):
        w = w or QWidget()
        w.setObjectName("hfSeffaf")
        return w

    def _baslik_satiri(self, metin, ipucu=""):
        """Kart basligi (14/600) + istege bagli (i) ipucu simgesi."""
        kap = self._seffaf()
        h = QHBoxLayout(kap)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        l = self._etiket(metin, "hfKartBaslik", sar=False)
        h.addWidget(l)
        bilgi = None
        if ipucu is not None:
            bilgi = _Simge("bilgi", 14, ipucu=ipucu)
            bilgi.setVisible(bool(ipucu))
            h.addWidget(bilgi, 0, Qt.AlignVCenter)
        h.addStretch(1)
        return kap, h, bilgi

    def _kur(self):
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        kay = QScrollArea()
        kay.setWidgetResizable(True)
        kay.setFrameShape(QFrame.NoFrame)
        kay.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        kay.viewport().setObjectName("hfSeffaf")
        dis.addWidget(kay)
        tutucu = self._seffaf()
        self._sar = QHBoxLayout(tutucu)
        self._sar.setContentsMargins(KENAR_YAN, KENAR_UST, KENAR_YAN, KENAR_UST)
        icerik = self._seffaf()
        icerik.setMaximumWidth(ICERIK_AZAMI)
        self._sar.addWidget(icerik, 100)
        self._sar.addStretch(1)
        self._sar.setAlignment(icerik, Qt.AlignTop)
        kay.setWidget(tutucu)
        v = QVBoxLayout(icerik)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(ARALIK)

        # 1) Baslik + tarih araligi
        bas = QVBoxLayout()
        bas.setSpacing(4)
        baslik = self._etiket("Haftam", "hfBaslik", sar=False)
        self.lbl_aralik = self._etiket("", "hfAltBaslik", sar=False)
        bas.addWidget(baslik)
        bas.addWidget(self.lbl_aralik)
        v.addLayout(bas)
        v.addSpacing(ARALIK)

        # 2) Basari seridi (44 px): daire-tik + tek cumle
        serit = QFrame()
        serit.setObjectName("hfSerit")
        serit.setMinimumHeight(44)
        serit.setAccessibleName("Bu haftanın başarısı")
        sl = QHBoxLayout(serit)
        sl.setContentsMargins(IC_BOSLUK, 10, IC_BOSLUK, 10)
        sl.setSpacing(10)
        self.ikon_basari = _Simge("tik_daire", 16, DURUM_CALISMA_YAZI)
        self.lbl_basari = self._etiket("", "hfBasari")
        # Erisilebilirlik / eski sozlesme: serit adi gorunmez bir etikette durur (ekranda kalabalik yapmaz)
        self._lbl_basari_ad = self._etiket("Bu haftanın başarısı", "hfIkincil", sar=False)
        self._lbl_basari_ad.setVisible(False)
        sl.addWidget(self.ikon_basari, 0, Qt.AlignVCenter)
        sl.addWidget(self.lbl_basari, 1)
        sl.addWidget(self._lbl_basari_ad)
        v.addWidget(serit)

        # 3) Dort metrik karti
        self.kart_izgara = QGridLayout()
        self.kart_izgara.setSpacing(ARALIK)
        self.kutu = {}
        self._metrik_kartlari = []
        for ad, baslik_ad in (("toplam", "Toplam"), ("odak", "Odak puanı"), ("seri", "Seri"), ("blok", "Bloklar")):
            k, l = self._kart(ic=0)
            l.setContentsMargins(IC_BOSLUK, 14, IC_BOSLUK, 14)
            l.setSpacing(2)
            k.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)     # dar pencerede ezilmesin
            l.addWidget(self._etiket(baslik_ad, "hfEtiket", sar=False))
            buyuk = self._etiket("—", "hfDeger", sar=False)
            buyuk.setTextFormat(Qt.RichText)     # yalniz sayi + bicim (" / 5"); kullanici metni girmez
            buyuk.setFont(_font(24, kalin=True, tabular=True))
            buyuk.setMinimumHeight(32)
            kucuk = self._etiket()
            l.addWidget(buyuk)
            l.addWidget(kucuk)
            self.kutu[ad] = (buyuk, kucuk)
            self._metrik_kartlari.append(k)
        self.lbl_toplam = self.kutu["toplam"][1]        # eski ad: toplam / ortalama satiri
        v.addLayout(self.kart_izgara)

        # 4) Grafik karti "Son 7 gün"
        k, l = self._kart()
        l.setSpacing(4)
        ust = QHBoxLayout()
        ust.setSpacing(ARALIK)
        sol = QVBoxLayout()
        sol.setSpacing(2)
        sol.addWidget(self._etiket("Son 7 gün", "hfKartBaslik", sar=False))
        self.lbl_saat = self._etiket("", "hfIkincil")
        sol.addWidget(self.lbl_saat)
        ust.addLayout(sol, 1)
        ust.addWidget(_Lejant(), 0, Qt.AlignTop)
        l.addLayout(ust)
        l.addSpacing(8)
        self.cubuklar = GunCubuklari()
        self.cubuklar.setProperty("lejant", "Çubuk: net çalışma (dk). Çizgi: o günün hedefi. Canlı oturum ve "
                                            "yoksayılan kayıtlar sayılmaz.")
        l.addWidget(self.cubuklar)
        v.addWidget(k)

        # 4b) Haftalik ayna (Asama 3, fikir 4): durtu haritasi + cumle + gri gevsetme satiri (ui/pages/haftalik_ayna.py)
        from ui.pages.haftalik_ayna import HaftalikAynaKarti
        self.ayna_karti = HaftalikAynaKarti(self.services)
        v.addWidget(self.ayna_karti)

        # 5) Alt iki kart: ders paylari (1.35fr) + gelecek hafta hedefi (1fr)
        self.alt_izgara = QGridLayout()
        self.alt_izgara.setSpacing(ARALIK)
        self.pay_karti, self.l_paylar = self._kart()
        self.l_paylar.setSpacing(ARALIK)
        bk, bh, _ = self._baslik_satiri("Ders payları", "Çubuk gerçekleşen pay, beyaz çizgi plan payı.")
        bh.addWidget(self._etiket("gerçekleşen · plan", "hfIkincil", sar=False))
        self.l_paylar.addWidget(bk)
        self.paylar_alani = QVBoxLayout()
        self.paylar_alani.setSpacing(4)
        self.l_paylar.addLayout(self.paylar_alani)
        self.l_paylar.addStretch(1)

        self.hedef_karti, l = self._kart()
        l.setSpacing(4)
        bk, _, self.ikon_oneri = self._baslik_satiri("Gelecek hafta hedefi", "")
        l.addWidget(bk)
        l.addSpacing(4)
        self.lbl_oneri = self._etiket("", "hfOneri")
        self.lbl_oneri_alt = self._etiket("Birkaç gün çalışınca bir hedef önerilir.", "hfIkincil")
        self.lbl_oneri_aciklama = self._etiket()
        self.lbl_oneri_aciklama.setVisible(False)          # uzun gerekce: (i) ve lbl_oneri ipucunda
        l.addWidget(self.lbl_oneri)
        l.addWidget(self.lbl_oneri_alt)
        l.addWidget(self.lbl_oneri_aciklama)
        l.addSpacing(8)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        satir.addStretch(1)
        self.btn_degistir = QPushButton("Değiştir")
        self.btn_degistir.setObjectName("text")
        self.btn_degistir.setFixedHeight(32)
        self.btn_degistir.clicked.connect(self.hedef_degistir)
        self.btn_onayla = QPushButton("Onayla")
        self.btn_onayla.setObjectName("primary")
        self.btn_onayla.setFixedHeight(32)
        self.btn_onayla.clicked.connect(self.hedef_onayla)
        satir.addWidget(self.btn_degistir)
        satir.addWidget(self.btn_onayla)
        l.addLayout(satir)
        self.onay_satiri = self._seffaf()
        oh = QHBoxLayout(self.onay_satiri)
        oh.setContentsMargins(0, 8, 0, 0)
        oh.setSpacing(6)
        self.ikon_onay = _Simge("tik", 14, DURUM_CALISMA_YAZI)
        self.lbl_onay = self._etiket("", "hfOnay")
        oh.addWidget(self.ikon_onay, 0, Qt.AlignVCenter)
        oh.addWidget(self.lbl_onay, 1)
        l.addWidget(self.onay_satiri)
        l.addStretch(1)
        v.addLayout(self.alt_izgara)
        v.addStretch(1)
        self._yerlestir()
