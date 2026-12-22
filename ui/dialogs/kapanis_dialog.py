"""Gunluk kapanis karti (P5).

Bolumler: Bugun ne bitti (coklu), Yarim kalan (coklu), En zor olan (hazir secenek + kisa metin), Yarin ilk is
(ders + konu onerisi), ruh hali (5 seviye). Kaydet -> KapanisServisi.kapanis_kaydet (daily_notes alanlari + gun_ozeti).
Ruh hali dusukse ayni pencerede destekleyici mesaj ve "yarin cekirdek 20 dk" teklifi gosterilir.

KapanisDialog.sonuc: kapanis_kaydet donusu + {"cekirdek_kabul": bool} ya da None (Atla).
Giris noktasi: kapanis_al(parent, servis, gun=None).
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from services.kapanis_servisi import CEKIRDEK_DK, RUH_HALLERI
from ui.tokens import COLORS, RADIUS, SPACING, TYPO
from ui.duz_metin import duz_yap, ipucu_ayarla

_QSS = f"""
QPushButton#chip {{
    background: {COLORS["fill"]}; color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["text_secondary"]}; border-radius: {RADIUS["lg"]}px;
    padding: 6px {SPACING["sm"]}px; text-align: left; font-size: {TYPO["size_label"]}px;
}}
QPushButton#chip:hover {{ background: {COLORS["fill_hover"]}; color: {COLORS["text_primary"]}; }}
QPushButton#chip:checked {{
    background: {COLORS["ink"]}; color: {COLORS["ink_yazi"]};
    border: 1px solid {COLORS["ink"]};
}}
QPushButton#chip:focus {{ border: 2px solid {COLORS["focus"]}; }}
QLabel#kapBaslik {{ font-size: {TYPO["size_title"]}px; font-weight: 600; color: {COLORS["text_primary"]}; }}
QLabel#kapEtiket {{ font-size: {TYPO["size_label"]}px; color: {COLORS["text_secondary"]}; }}
QLabel#kapDestek {{ font-size: {TYPO["size_body"]}px; color: {COLORS["text_primary"]}; }}
QScrollArea {{ border: none; background: transparent; }}
"""


def _chip(metin, tek_satir=True):
    b = QPushButton(metin)
    b.setObjectName("chip")
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    b.setFocusPolicy(Qt.TabFocus)             # klavyeyle secilebilir; tiklama odagi tasimaz
    ipucu_ayarla(b, metin)
    b.setMinimumHeight(32)
    return b


class KapanisDialog(QDialog):
    def __init__(self, servis, gun=None, parent=None):
        super().__init__(parent)
        self.servis = servis
        self.gun = servis._gun(gun)
        self.setWindowTitle("Günü kapat")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.setStyleSheet(_QSS)
        self.sonuc = None

        self.sayfalar = QStackedWidget()
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.addWidget(self.sayfalar)
        self.sayfalar.addWidget(self._form_sayfasi())
        self._destek_sayfasi = None

    # ------------------------------------------------------------------ form
    @staticmethod
    def _etiket(metin, ad="kapEtiket"):
        e = duz_yap(QLabel(metin))
        e.setObjectName(ad)
        e.setWordWrap(True)
        return e

    def _chip_blok(self, secenekler, tekli=False):
        """Hazir secenek dugmeleri (2 sutun). (kapsayici, dugme listesi) doner."""
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(SPACING["xs"])
        dugmeler = []
        for i, s in enumerate(secenekler[:8]):
            b = _chip(s)
            g.addWidget(b, i // 2, i % 2)
            dugmeler.append(b)
        if tekli:
            for b in dugmeler:
                b.clicked.connect(lambda isaret, d=b: self._tekli(dugmeler, d, isaret))
        return w, dugmeler

    @staticmethod
    def _tekli(dugmeler, secilen, isaret):
        if isaret:
            for b in dugmeler:
                if b is not secilen:
                    b.setChecked(False)

    def _form_sayfasi(self):
        s = self.servis.secenekler(self.gun)
        sayfa = QWidget()
        k = QVBoxLayout(sayfa)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["sm"])
        k.addWidget(self._etiket("Günü kapatalım", "kapBaslik"))

        ic = QWidget()
        il = QVBoxLayout(ic)
        il.setContentsMargins(0, 0, SPACING["xs"], 0)
        il.setSpacing(SPACING["sm"])

        il.addWidget(self._etiket("Bugün ne bitti?"))
        w, self.bitti_dugmeleri = self._chip_blok(s["bitti"])
        il.addWidget(w)

        il.addWidget(self._etiket("Yarım kalan"))
        w, self.yarim_dugmeleri = self._chip_blok(s["yarim"])
        il.addWidget(w)
        self.yarim_metin = QLineEdit()
        self.yarim_metin.setPlaceholderText("Yarım kalan bir şey varsa yaz (isteğe bağlı)")
        self.yarim_metin.setMaxLength(120)
        il.addWidget(self.yarim_metin)

        il.addWidget(self._etiket("En zor olan"))
        w, self.zor_dugmeleri = self._chip_blok(s["zor"])
        il.addWidget(w)
        self.zor_metin = QLineEdit()
        self.zor_metin.setPlaceholderText("Ya da kısaca yaz (isteğe bağlı)")
        self.zor_metin.setMaxLength(120)
        il.addWidget(self.zor_metin)

        il.addWidget(self._etiket("Yarın ilk iş"))
        w, self.yarin_dugmeleri = self._chip_blok(self.servis.yarin_secenekleri(self.gun), tekli=True)
        il.addWidget(w)
        self.yarin_metin = QLineEdit()
        self.yarin_metin.setPlaceholderText("Ders ve konu (örn. Kimya · mol kavramı)")
        self.yarin_metin.setMaxLength(120)
        self.yarin_metin.textEdited.connect(lambda _t: [b.setChecked(False) for b in self.yarin_dugmeleri])
        il.addWidget(self.yarin_metin)

        il.addWidget(self._etiket("Bugün nasıldın?"))
        self.ruh_grup = QButtonGroup(self)
        self.ruh_grup.setExclusive(True)
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["xs"])
        self.ruh_dugmeleri = {}
        for n, ad in RUH_HALLERI.items():
            b = _chip(ad)
            self.ruh_grup.addButton(b, n)
            satir.addWidget(b)
            self.ruh_dugmeleri[n] = b
        il.addLayout(satir)
        il.addStretch(1)

        kay = QScrollArea()
        kay.setWidgetResizable(True)
        kay.setWidget(ic)
        kay.setMinimumHeight(440)
        k.addWidget(kay)

        alt = QHBoxLayout()
        alt.setSpacing(SPACING["sm"])
        self.btn_atla = QPushButton("Atla")
        self.btn_atla.setObjectName("text")
        self.btn_atla.setAutoDefault(False)
        self.btn_atla.clicked.connect(self.reject)
        self.btn_kaydet = QPushButton("Kaydet")
        self.btn_kaydet.setObjectName("primary")
        self.btn_kaydet.setAutoDefault(True)
        self.btn_kaydet.setDefault(True)
        self.btn_kaydet.clicked.connect(self._kaydet)
        alt.addWidget(self.btn_atla)
        alt.addStretch(1)
        alt.addWidget(self.btn_kaydet)
        k.addLayout(alt)
        return sayfa

    # ------------------------------------------------------------------ davranis
    @staticmethod
    def _secili(dugmeler):
        return [b.text() for b in dugmeler if b.isChecked()]

    def secili_ruh_hali(self):
        n = self.ruh_grup.checkedId()
        return n if n > 0 else None

    def _kaydet(self):
        yarin = self.yarin_metin.text().strip() or next(iter(self._secili(self.yarin_dugmeleri)), "")
        yarim = self._secili(self.yarim_dugmeleri) + ([self.yarim_metin.text()] if self.yarim_metin.text().strip() else [])
        sonuc = self.servis.kapanis_kaydet(
            self.gun, bitti=self._secili(self.bitti_dugmeleri), yarim=yarim,
            zor=self._secili(self.zor_dugmeleri), zor_metin=self.zor_metin.text(),
            yarin=yarin, ruh_hali=self.secili_ruh_hali())
        sonuc["cekirdek_kabul"] = False
        self.sonuc = sonuc
        if sonuc.get("destek_mesaji"):
            self._destek_goster(sonuc)
        else:
            self.accept()

    def _destek_goster(self, sonuc):
        sayfa = QWidget()
        k = QVBoxLayout(sayfa)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["md"])
        self.destek_etiketi = self._etiket(sonuc["destek_mesaji"], "kapDestek")
        k.addWidget(self.destek_etiketi)
        alt = QHBoxLayout()
        alt.setSpacing(SPACING["sm"])
        self.btn_hayir = QPushButton("Şimdilik böyle kalsın")
        self.btn_hayir.setObjectName("text")
        self.btn_hayir.setAutoDefault(False)
        self.btn_hayir.clicked.connect(self.accept)
        self.btn_cekirdek = QPushButton(f"Yarın {sonuc.get('cekirdek_dk', CEKIRDEK_DK)} dk ile başla")
        self.btn_cekirdek.setObjectName("primary")
        self.btn_cekirdek.setAutoDefault(True)
        self.btn_cekirdek.setDefault(True)
        self.btn_cekirdek.clicked.connect(lambda: self._cekirdek_kabul(sonuc))
        alt.addStretch(1)
        alt.addWidget(self.btn_hayir)
        alt.addWidget(self.btn_cekirdek)
        k.addLayout(alt)
        self.sayfalar.addWidget(sayfa)
        self.sayfalar.setCurrentWidget(sayfa)

    def _cekirdek_kabul(self, sonuc):
        self.servis.yarin_cekirdek_kabul(self.gun, sonuc.get("cekirdek_dk", CEKIRDEK_DK))
        self.sonuc["cekirdek_kabul"] = True
        self.accept()

    def reject(self):
        # Atla (Esc): form sayfasindaysa kayit yok; destek sayfasindayken kayit zaten yapildi.
        if self.sayfalar.currentIndex() == 0:
            self.sonuc = None
        super().reject()


def kapanis_al(parent, servis, gun=None):
    """Kapanis kartini gosterir; kayit kendi icinde yazilir. Donus: sonuc sozlugu ya da None (atla)."""
    dlg = KapanisDialog(servis, gun, parent)
    dlg.exec()
    return dlg.sonuc
