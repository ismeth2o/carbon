"""Oturum basi niyet penceresi (P4): konu, sure, eger-o zaman plani.

Donus (NiyetDialog.sonuc / niyet_al): {"konu": str, "hedef_dk": int|None, "eger_ise": str|None, "hizli": bool} ya da None (atla).
hedef_dk None = SURESIZ (varsayilan): sayac kullanici durdurana kadar akar. Sure secilirse 5-300 dk (adim 5).
niyet_al ayrica IPTAL doner: pencere X ile kapatildi -> oturum BASLAMAZ (Esc ve 'Atla' = niyetsiz basla, None).
"Dolu gelsin" modu (ayar oturum.niyet_sor = "dolu", yeni kurulumda varsayilan): pencere dersin son niyetiyle (konu +
eger-o zaman) dolu gelir, odak konu alanindadir; Enter varsayilan "Başla" dugmesini tek basista calistirir.
"""


class _Iptal:
    def __repr__(self):
        return "IPTAL"

    def __bool__(self):
        return False


IPTAL = _Iptal()        # bool(IPTAL) False: eski 'if niyet:' kontrolleri niyet yok gibi davranir
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSpinBox, QVBoxLayout, QWidget)

from ui.tokens import COLORS, RADIUS, SPACING, TYPO
from ui.duz_metin import duz_yap

HAZIR_EGER_ISE = [
    "Telefon gelirse → ekranı ters çevir, molada bakarım",
    "Dikkatim dağılırsa → aklımdakini not edip devam ederim",
    "Zorlanırsam → 2 dk örneğe bakarım, sonra tekrar denerim",
]
SURELER = (5, 25, 50)
HIZLI_DK = 5
SURE_ALT_DK = 5
SURE_UST_DK = 300        # 5 saat
SURE_ADIM_DK = 5

_CHIP_QSS = f"""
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
QLabel#niyetBaslik {{ font-size: {TYPO["size_title"]}px; font-weight: 600; color: {COLORS["text_primary"]}; }}
QLabel#niyetEtiket {{ font-size: {TYPO["size_label"]}px; color: {COLORS["text_secondary"]}; }}
"""


def _chip(metin, parent=None):
    b = QPushButton(metin, parent)
    b.setObjectName("chip")
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    return b


class NiyetDialog(QDialog):
    def __init__(self, ders_adi, son_konular=None, ders_dk=60, parent=None, son_secenek_etiketi="Ders ayarı",
                 dolu=None):
        super().__init__(parent)
        self.setWindowTitle("Oturum niyeti")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setStyleSheet(_CHIP_QSS)
        self.sonuc = None
        self.iptal = False          # pencere X ile kapatildi -> oturum baslamasin
        self._ders_dk = int(ders_dk) if ders_dk else 60
        self._ilk_dk = self._sinirla(self._ders_dk)

        k = QVBoxLayout(self)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["sm"])

        baslik = duz_yap(QLabel(str(ders_adi or "Ders")))
        baslik.setObjectName("niyetBaslik")
        k.addWidget(baslik)

        # --- konu
        k.addWidget(self._etiket("Ne çalışacaksın?"))
        self.konu = QLineEdit()
        self.konu.setPlaceholderText("Örn. türev soruları, 3. ünite tekrarı (boş bırakabilirsin)")
        self.konu.setMaxLength(120)
        k.addWidget(self.konu)
        self.konu_chipleri = []
        son = [s for s in (son_konular or []) if s][:5]
        if son:
            satir = QHBoxLayout()
            satir.setSpacing(SPACING["xs"])
            for s in son:
                b = QPushButton(s)
                b.setObjectName("chip")
                b.setAutoDefault(False)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, m=s: self.konu.setText(m))
                satir.addWidget(b)
                self.konu_chipleri.append(b)
            satir.addStretch(1)
            k.addLayout(satir)

        # --- sure
        k.addWidget(self._etiket("Ne kadar?"))
        self.sure_grup = QButtonGroup(self)
        self.sure_grup.setExclusive(True)
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["xs"])
        self.sure_dugmeleri = {}
        secenekler = [(f"{d} dk", d) for d in SURELER] + [(f"{son_secenek_etiketi} ({self._ders_dk} dk)", self._ders_dk)]
        for i, (metin, dk) in enumerate(secenekler):
            b = _chip(metin)
            b.setProperty("dk", dk)
            self.sure_grup.addButton(b, i)
            satir.addWidget(b)
            self.sure_dugmeleri[i] = b
        satir.addStretch(1)
        k.addLayout(satir)
        self.sure_dugmeleri[len(secenekler) - 1].setChecked(True)
        self.sure_grup.buttonClicked.connect(self._chip_tiklandi)
        satir2 = QHBoxLayout()
        satir2.setSpacing(SPACING["xs"])
        self.chk_suresiz = QCheckBox("Süre belirleme (sen durdurana kadar)")
        self.chk_suresiz.setChecked(True)                 # varsayilan: suresiz
        self.chk_suresiz.toggled.connect(self._suresiz_degisti)
        self.sure_kutu = QSpinBox()
        self.sure_kutu.setRange(SURE_ALT_DK, SURE_UST_DK)
        self.sure_kutu.setSingleStep(SURE_ADIM_DK)
        self.sure_kutu.setSuffix(" dk")
        self.sure_kutu.setValue(self._ilk_dk)
        self.sure_kutu.valueChanged.connect(self._kutu_degisti)
        satir2.addWidget(self.chk_suresiz)
        satir2.addStretch(1)
        satir2.addWidget(self.sure_kutu)
        k.addLayout(satir2)
        self._suresiz_degisti(True)

        # --- eger-o zaman
        k.addWidget(self._etiket("Takılırsan ne yapacaksın? (isteğe bağlı)"))
        self.eger_grup = QButtonGroup(self)
        self.eger_grup.setExclusive(False)
        self.eger_dugmeleri = []
        for m in HAZIR_EGER_ISE:
            b = _chip(m)
            b.clicked.connect(lambda isaret, dugme=b: self._eger_secildi(dugme, isaret))
            self.eger_grup.addButton(b)
            self.eger_dugmeleri.append(b)
            k.addWidget(b)
        self.kendi = QLineEdit()
        self.kendi.setPlaceholderText("Ya da kendi planını yaz: Eğer ... olursa, ... yaparım")
        self.kendi.setMaxLength(160)
        self.kendi.textEdited.connect(self._kendi_yazildi)
        k.addWidget(self.kendi)

        # --- dugmeler
        alt = QHBoxLayout()
        alt.setSpacing(SPACING["sm"])
        self.btn_atla = QPushButton("Atla")
        self.btn_atla.setObjectName("text")
        self.btn_atla.setAutoDefault(False)
        self.btn_atla.clicked.connect(self.reject)
        self.btn_hizli = QPushButton("5 dk ile başla")
        self.btn_hizli.setAutoDefault(False)
        self.btn_hizli.clicked.connect(self._hizli)
        self.btn_basla = QPushButton("Başla")
        self.btn_basla.setObjectName("primary")
        self.btn_basla.setAutoDefault(True)
        self.btn_basla.setDefault(True)
        self.btn_basla.clicked.connect(self._basla)
        alt.addWidget(self.btn_atla)
        alt.addStretch(1)
        alt.addWidget(self.btn_hizli)
        alt.addWidget(self.btn_basla)
        k.addSpacing(SPACING["xs"])
        k.addLayout(alt)
        if dolu:
            self.doldur(dolu)

    def doldur(self, niyet):
        """"Dolu gelsin": son niyetin konusu ve eger-o zaman plani yazilir; konu secili gelir (yazmaya baslayan
        degistirir), Enter = Başla."""
        konu = str((niyet or {}).get("konu") or "")[:self.konu.maxLength()]
        self.konu.setText(konu)
        eger = str((niyet or {}).get("eger_ise") or "").strip()
        if eger:
            hazir = next((b for b in self.eger_dugmeleri if b.text() == eger), None)
            if hazir is not None:
                hazir.setChecked(True)
                self._eger_secildi(hazir, True)
            else:
                self.kendi.setText(eger[:self.kendi.maxLength()])
                self._kendi_yazildi(self.kendi.text())
        self.konu.selectAll()
        self.konu.setFocus()
        self.btn_basla.setDefault(True)

    @staticmethod
    def _etiket(metin):
        e = duz_yap(QLabel(metin))
        e.setObjectName("niyetEtiket")
        return e

    # --- davranis
    def _eger_secildi(self, dugme, isaret):
        for b in self.eger_dugmeleri:
            if b is not dugme:
                b.setChecked(False)
        if isaret:
            self.kendi.clear()

    def _kendi_yazildi(self, metin):
        if metin.strip():
            for b in self.eger_dugmeleri:
                b.setChecked(False)

    @staticmethod
    def _sinirla(dk):
        dk = max(SURE_ALT_DK, min(SURE_UST_DK, int(dk)))
        return dk // SURE_ADIM_DK * SURE_ADIM_DK

    def _chipleri_birak(self):
        """Suresiz secilince sure dugmelerinin secimi kalkar (exclusive grup gecici acilir)."""
        self.sure_grup.setExclusive(False)
        for b in self.sure_dugmeleri.values():
            b.setChecked(False)
        self.sure_grup.setExclusive(True)

    def _suresiz_degisti(self, isaret):
        self.sure_kutu.setEnabled(not isaret)
        if isaret:
            self._chipleri_birak()

    def _chip_tiklandi(self, b):
        """Hazir sure secimi = sure belirlemek (suresiz kalkar, kutu degeri dugmeye esitlenir)."""
        self.sure_kutu.blockSignals(True)
        self.sure_kutu.setValue(self._sinirla(int(b.property("dk"))))
        self.sure_kutu.blockSignals(False)
        if self.chk_suresiz.isChecked():
            self.chk_suresiz.blockSignals(True)
            self.chk_suresiz.setChecked(False)
            self.chk_suresiz.blockSignals(False)
            self.sure_kutu.setEnabled(True)

    def _kutu_degisti(self, _v):
        self._chipleri_birak()

    def suresiz_mi(self):
        return self.chk_suresiz.isChecked()

    def secili_sure(self):
        """Secili sure (dk, 5-300); suresiz modda da kutudaki deger doner (hedef_dk icin suresiz_mi'ye bak)."""
        return int(self.sure_kutu.value())

    def secili_eger_ise(self):
        kendi = self.kendi.text().strip()
        if kendi:
            return kendi
        for b in self.eger_dugmeleri:
            if b.isChecked():
                return b.text()
        return None

    def _bitir(self, hedef_dk, hizli):
        self.sonuc = {"konu": self.konu.text().strip(), "hedef_dk": None if hedef_dk is None else int(hedef_dk),
                      "eger_ise": self.secili_eger_ise(), "hizli": bool(hizli)}
        self.accept()

    def _basla(self):
        self._bitir(None if self.suresiz_mi() else self.secili_sure(), False)

    def _hizli(self):
        self._bitir(HIZLI_DK, True)

    def reject(self):
        """Esc ve 'Atla': niyetsiz basla (sonuc None)."""
        self.sonuc = None
        super().reject()

    def closeEvent(self, e):
        """Pencere kapatma (X) = IPTAL: oturum baslamaz. (Esc/Atla reject() ile gelir, closeEvent'e ugramaz.)"""
        if self.sonuc is None:
            self.iptal = True
        super().closeEvent(e)


def niyet_al(parent, ders, servis, settings, sure_dk=None):
    """Basla'ya basinca cagrilir. Ayar `oturum.niyet_sor` "Sorma" ise pencere acilmaz (None doner); "Dolu gelsin" ise
    pencere dersin son niyetiyle dolu acilir (services/oturum_meta_servisi.niyet_modu).
    ders: {"id", "name"} sozlugu; servis: OturumMetaServisi; settings: SettingsManager (get).
    sure_dk: oneri kartindan gelen onerilen sure; verilirse secili sure secenegi "Öneri (N dk)" olur."""
    from services.oturum_meta_servisi import NIYET_AYARI, NIYET_DOLU, NIYET_SORMA, NIYET_VARSAYILAN, niyet_modu
    try:
        mod = niyet_modu(settings.get(NIYET_AYARI, NIYET_VARSAYILAN)) if settings is not None else NIYET_VARSAYILAN
    except Exception:
        mod = NIYET_VARSAYILAN
    if mod == NIYET_SORMA:
        return None
    ders = ders or {}
    ders_id = ders.get("id")
    try:
        son = servis.son_konular(ders_id, 5)
    except Exception:
        son = []
    dolu = None
    if mod == NIYET_DOLU:
        try:
            dolu = servis.son_niyet(ders_id)
        except Exception:
            dolu = None
    etiket = "Ders ayarı"
    if sure_dk:
        dk, etiket = int(sure_dk), "Öneri"
    else:
        try:
            dk = servis.ders_varsayilan_sure(ders_id)
        except Exception:
            dk = 25
    dlg = NiyetDialog(ders.get("name") or "Ders", son, dk, parent, etiket, dolu=dolu)
    dlg.exec()
    return IPTAL if dlg.iptal else dlg.sonuc
