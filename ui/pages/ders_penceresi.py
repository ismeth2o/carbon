"""Ders ekleme / duzenleme penceresi (Dersler sayfasi, spec-dersler-program.md)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractSpinBox, QColorDialog, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QSpinBox, QVBoxLayout,
)
from ui.pages.stats_tokenlar import YEDEK_DERS_RENKLERI
from ui.tokens import COLORS as C, RADIUS
from ui.duz_metin import ipucu_ayarla
from ui.pages.dersler_bilesenleri import (
    AILE, VARSAYILAN, CEZA_IPUCU, ODUL_IPUCU, dugme_qss, dugme, etiket, KatsayiKutusu, SayiAlani, RenkOrnegi,
)


class DersPenceresi(QDialog):
    """Ders ekleme (D3) ve duzenleme penceresi. kaydet_fn(veri) True donerse pencere kapanir;
    sil_fn() True donerse (duzenleme) pencere silindi sonucuyla kapanir."""

    SILINDI = 2

    def __init__(self, parent=None, ders=None, ayarlar=None, ad="", renk=None, kaydet_fn=None, sil_fn=None):
        super().__init__(parent)
        self.duzenleme = ders is not None
        self.kaydet_fn = kaydet_fn
        self.sil_fn = sil_fn
        self.setObjectName("dersPencere")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedWidth(420)
        baslik = (ders or {}).get("name") if self.duzenleme else "Yeni ders"
        self.setWindowTitle(baslik)
        self.setAccessibleName(baslik)
        self.setStyleSheet(self._qss())

        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        kap = QFrame()
        kap.setObjectName("dpKap")
        dis.addWidget(kap)
        lay = QVBoxLayout(kap)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)

        self.lbl_baslik = etiket(baslik, "dpBaslik")
        lay.addWidget(self.lbl_baslik)

        # Ad
        self.ad_girdi = QLineEdit(ad or (ders or {}).get("name", ""))
        self.ad_girdi.setPlaceholderText("Örn. Matematik")
        self.ad_girdi.setAccessibleName("Ders adı")
        self.ad_girdi.setMaxLength(60)
        lay.addLayout(self._alan("Ad", self.ad_girdi))

        # Renk
        renk_satir = QHBoxLayout()
        renk_satir.setSpacing(0)
        self.ornekler = []
        for r in YEDEK_DERS_RENKLERI:
            o = RenkOrnegi(r)
            o.clicked.connect(lambda _=False, rr=r: self.renk_sec(rr))
            self.ornekler.append(o)
            renk_satir.addWidget(o)
        self.ozel_ornek = RenkOrnegi(C["ders_varsayilan"])
        self.ozel_ornek.setVisible(False)
        self.ozel_ornek.clicked.connect(lambda _=False: self.renk_sec(self.ozel_ornek.renk))
        renk_satir.addWidget(self.ozel_ornek)
        renk_satir.addSpacing(4)
        self.btn_diger = dugme("Diğer…", "dMetin", ipucu="Başka renk seç")
        self.btn_diger.clicked.connect(self._diger_renk)
        renk_satir.addWidget(self.btn_diger)
        renk_satir.addStretch()
        lay.addLayout(self._alan("Renk", renk_satir, layout=True))

        # 2 x 2 sayi izgarasi
        ayar = ayarlar or {}
        self.spin_work = self._sayi(1, 300, int(ayar.get("work_minutes", VARSAYILAN["work"])), "Çalışma süresi")
        self.spin_break = self._sayi(1, 120, int(ayar.get("break_minutes", VARSAYILAN["break"])), "Mola süresi")
        self.spin_mult = KatsayiKutusu(1.0, 5.0)
        self.spin_mult.setValue(float(ayar.get("unauthorized_penalty_multiplier", VARSAYILAN["penalty"])))
        self.spin_reward = KatsayiKutusu(0.5, 5.0)
        self.spin_reward.setValue(float(ayar.get("reward_multiplier", VARSAYILAN["reward"])))
        # Acilistaki (kirpilmis olabilecek) gosterim degerleri: kullanicinin dokunmadigi alan kayitli degeriyle korunur
        self._ilk = self._sayilar()
        for s, ad_, ip in ((self.spin_mult, "Ceza katsayısı", CEZA_IPUCU), (self.spin_reward, "Ödül katsayısı", ODUL_IPUCU)):
            s.setAccessibleName(ad_)
            ipucu_ayarla(s, ip)
        izgara = QGridLayout()
        izgara.setHorizontalSpacing(16)
        izgara.setVerticalSpacing(12)
        izgara.addLayout(self._alan("Çalışma", self.spin_work), 0, 0)
        izgara.addLayout(self._alan("Mola", self.spin_break), 0, 1)
        izgara.addLayout(self._alan("Ceza katsayısı", self.spin_mult, ipucu=CEZA_IPUCU), 1, 0)
        izgara.addLayout(self._alan("Ödül katsayısı", self.spin_reward, ipucu=ODUL_IPUCU), 1, 1)
        lay.addLayout(izgara)

        # Alt sira
        alt = QHBoxLayout()
        alt.setSpacing(8)
        self.btn_sil = None
        if self.duzenleme:
            self.btn_sil = dugme("Sil", "dTehlike", ipucu="Dersi sil")
            self.btn_sil.clicked.connect(self._sil)
            alt.addWidget(self.btn_sil)
        alt.addStretch()
        self.btn_vazgec = dugme("Vazgeç")
        self.btn_vazgec.setAutoDefault(False)
        self.btn_vazgec.clicked.connect(self.reject)
        self.btn_kaydet = dugme("Kaydet" if self.duzenleme else "Ekle", "dBirincil")
        self.btn_kaydet.setDefault(True)
        self.btn_kaydet.clicked.connect(self._kaydet)
        alt.addWidget(self.btn_vazgec)
        alt.addWidget(self.btn_kaydet)
        lay.addLayout(alt)

        self.ad_girdi.textChanged.connect(self._ad_degisti)
        self.renk_sec(renk or (ders or {}).get("color") or YEDEK_DERS_RENKLERI[0])
        self._ad_degisti()
        self.ad_girdi.setFocus()

    def _qss(self):
        return dugme_qss() + f"""
QFrame#dpKap {{ background: {C['bg_sidebar']}; border: 1px solid {C['ink']}; border-right: 2px solid {C['kenar_golge']};
    border-bottom: 3px solid {C['kenar_golge']}; border-radius: {RADIUS['lg']}px; }}
QFrame#dpKap QLabel {{ background: transparent; font-family: {AILE}; color: {C['text_primary']}; }}
QLabel#dpBaslik {{ font-size: 15px; font-weight: 600; }}
QLabel#dpEtiket {{ font-size: 12px; color: {C['text_secondary']}; }}
QFrame#dpKap QLineEdit {{
    background: {C['bg_input']}; border: 1px solid {C['border_strong']}; border-radius: {RADIUS['sm']}px; padding: 0 12px;
    min-height: 30px; max-height: 30px; color: {C['text_primary']}; font-family: {AILE}; font-size: 13px;
}}
QFrame#dpKap QLineEdit:focus {{ border: 1px solid {C['focus']}; }}
QFrame#dpSayi {{ background: {C['bg_input']}; border: 1px solid {C['border_strong']}; border-radius: {RADIUS['sm']}px; }}
QFrame#dpSayi[odak="true"] {{ border: 1px solid {C['focus']}; }}
QFrame#dpSayi QSpinBox, QFrame#dpSayi QDoubleSpinBox {{
    background: transparent; border: none; padding: 0 0 0 11px; min-height: 28px; color: {C['text_primary']};
    font-family: {AILE}; font-size: 13px;
}}
QFrame#dpSayi QSpinBox::up-button, QFrame#dpSayi QSpinBox::down-button,
QFrame#dpSayi QDoubleSpinBox::up-button, QFrame#dpSayi QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QFrame#dpSayi QAbstractSpinBox::up-arrow, QFrame#dpSayi QAbstractSpinBox::down-arrow {{ width: 0; height: 0; }}
QPushButton#dpOk {{ background: transparent; border: none; border-radius: {RADIUS['btn_sm']}px; padding: 0;
    min-height: 24px; max-height: 24px; }}
QPushButton#dpOk:hover {{ background: {C['fill_hover']}; }}
"""

    def _alan(self, metin, w, ipucu=None, layout=False):
        v = QVBoxLayout()
        v.setSpacing(6)
        e = etiket(metin, "dpEtiket")
        if ipucu:
            ipucu_ayarla(e, ipucu)
        v.addWidget(e)
        if layout:
            v.addLayout(w)
        else:
            if isinstance(w, QLineEdit):
                w.setFixedHeight(32)
            elif isinstance(w, QAbstractSpinBox):
                w = SayiAlani(w)
            v.addWidget(w)
        return v

    def _sayi(self, alt, ust, deger, ad):
        s = QSpinBox()
        s.setRange(alt, ust)
        s.setValue(max(alt, min(ust, deger)))
        s.setSuffix(" dk")
        s.setAccessibleName(ad)
        return s

    # ------------------------------------------------------------------ renk
    def renk_sec(self, renk):
        renk = QColor(renk).name().upper() if QColor(renk).isValid() else YEDEK_DERS_RENKLERI[0]
        self.secilen_renk = renk
        bulundu = False
        for o in self.ornekler:
            secili = o.renk.upper() == renk
            bulundu = bulundu or secili
            o.setChecked(secili)
        if not bulundu:
            self.ozel_ornek.renk = renk
            ipucu_ayarla(self.ozel_ornek, renk)
            self.ozel_ornek.setVisible(True)
        self.ozel_ornek.setChecked(not bulundu)
        self.ozel_ornek.update()

    def _diger_renk(self):
        r = QColorDialog.getColor(QColor(self.secilen_renk), self, "Ders rengi seç")
        if r.isValid():
            self.renk_sec(r.name())

    # ------------------------------------------------------------------ sonuc
    def _ad_degisti(self, *_):
        self.btn_kaydet.setEnabled(bool(self.ad_girdi.text().strip()))

    def _sayilar(self):
        return {"work_minutes": int(self.spin_work.value()), "break_minutes": int(self.spin_break.value()),
                "penalty_multiplier": round(float(self.spin_mult.value()), 2),
                "reward_multiplier": round(float(self.spin_reward.value()), 2)}

    def degisen_ayarlar(self):
        """Kullanicinin pencerede degistirdigi sayi alanlari {anahtar: yeni_deger}."""
        simdi = self._sayilar()
        return {k: v for k, v in simdi.items() if v != self._ilk[k]}

    def veri(self):
        return {
            "degisen": self.degisen_ayarlar(),
            "name": self.ad_girdi.text().strip(),
            "color": self.secilen_renk,
            "work_minutes": int(self.spin_work.value()),
            "break_minutes": int(self.spin_break.value()),
            "penalty_multiplier": float(self.spin_mult.value()),
            "reward_multiplier": float(self.spin_reward.value()),
        }

    def _kaydet(self):
        if not self.btn_kaydet.isEnabled():
            return
        if self.kaydet_fn is None or self.kaydet_fn(self.veri()):
            self.accept()

    def _sil(self):
        if self.sil_fn is not None and self.sil_fn():
            self.done(self.SILINDI)

    def showEvent(self, e):
        super().showEvent(e)
        ust = self.parentWidget()
        if ust is not None:
            pen = ust.window()
            m = pen.geometry().center()
            self.adjustSize()
            self.move(m.x() - self.width() // 2, m.y() - self.height() // 2)
        self.ad_girdi.setFocus()
