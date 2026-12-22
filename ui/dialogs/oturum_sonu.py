"""Oturum sonu penceresi (P5): odak 1-5, bitti / yarim kaldi / takildim, istege bagli kisa not.

Enter = Kaydet, Esc = Atla. 60 sn'den kisa oturumda once "Yanlislikla mi basladi?" sorulur (Evet -> yoksay=1; kayit silinmez).

OturumSonuDialog.sonuc: {"odak": int|None, "sonuc": "bitti"|"yarim"|"takildim"|None, "not": str,
+ yalniz doluysa "soru", "dogru", "neden", "devam"} ya da None (atla).
Koc onerileri (2026-12-03): istege bagli cozulen soru / dogru sayisi; niyetteki hedef suresine ulasilmadan bitirilen
oturumda (yarim) istege bagli kisa neden secimi ve "15 dk daha" dugmesi (devam=True; kayit yine yazilir).
Giris noktasi: oturum_sonu_al(parent, oturum, servis, settings, ek_servis=None) - ayar `oturum.sonu_sor` kapaliysa hicbir
pencere acmaz.
"""
import logging
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

from services.calisma_verisi_servisi import EK_SURE_DK, SORU_UST, YARIM_NEDENLERI

from ui.tokens import COLORS, RADIUS, SPACING, TYPO
from ui.duz_metin import duz_yap, ipucu_ayarla
from ui.sayi_alani import SayiAlani

_log = logging.getLogger("derstakip.ui.dialogs.oturum_sonu")

KISA_OTURUM_SN = 60
SONUCLAR = (("bitti", "Bitti"), ("yarim", "Yarım kaldı"), ("takildim", "Takıldım"))

_QSS = f"""
QPushButton#chip {{
    background: {COLORS["fill"]}; color: {COLORS["text_primary"]};
    border: 1px solid {COLORS["text_secondary"]}; border-radius: {RADIUS["lg"]}px;
    padding: 6px {SPACING["sm"]}px; font-size: {TYPO["size_label"]}px;
}}
QPushButton#chip:hover {{ background: {COLORS["fill_hover"]}; color: {COLORS["text_primary"]}; }}
QPushButton#chip:checked {{
    background: {COLORS["ink"]}; color: {COLORS["ink_yazi"]};
    border: 1px solid {COLORS["ink"]};
}}
QPushButton#chip:focus {{ border: 2px solid {COLORS["focus"]}; padding: 5px {SPACING["sm"] - 1}px; }}
QLabel#sonBaslik {{ font-size: {TYPO["size_title"]}px; font-weight: 600; color: {COLORS["text_primary"]}; }}
QLabel#sonEtiket {{ font-size: {TYPO["size_label"]}px; color: {COLORS["text_secondary"]}; }}
QLabel#kocCumlesi {{ font-size: {TYPO["size_label"]}px; font-weight: 600; color: {COLORS["text_primary"]};
    border-left: 3px solid {COLORS["accent"]}; padding-left: {SPACING["xs"]}px; }}
"""


def _chip(metin):
    b = QPushButton(metin)
    b.setObjectName("chip")
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    b.setFocusPolicy(Qt.TabFocus)             # klavyeyle secilebilir; tiklama odagi tasimaz
    return b


def _dk_metni(net_sn):
    dk = int(net_sn or 0) // 60
    return f"{dk} dk çalıştın" if dk >= 1 else "Kısa bir oturum oldu"


class YanlislikDialog(QDialog):
    """60 sn'den kisa oturum icin 'Yanlislikla mi basladi?'. sonuc: True (evet) / False (hayir)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Oturum")
        self.setModal(True)
        self.setMinimumWidth(340)
        self.setStyleSheet(_QSS)
        self.sonuc = False
        k = QVBoxLayout(self)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["sm"])
        b = QLabel("Yanlışlıkla mı başladı?")
        b.setObjectName("sonBaslik")
        e = QLabel("Bir dakikadan kısa sürdü. Evet dersen bu oturum istatistiklerde sayılmaz, kayıt silinmez.")
        e.setObjectName("sonEtiket")
        e.setWordWrap(True)
        k.addWidget(b)
        k.addWidget(e)
        alt = QHBoxLayout()
        self.btn_hayir = QPushButton("Hayır")
        self.btn_hayir.setAutoDefault(False)
        self.btn_hayir.clicked.connect(self._hayir)
        self.btn_evet = QPushButton("Evet")
        self.btn_evet.setObjectName("primary")
        self.btn_evet.setAutoDefault(True)
        self.btn_evet.setDefault(True)
        self.btn_evet.clicked.connect(self._evet)
        alt.addStretch(1)
        alt.addWidget(self.btn_hayir)
        alt.addWidget(self.btn_evet)
        k.addLayout(alt)

    def _evet(self):
        self.sonuc = True
        self.accept()

    def _hayir(self):
        self.sonuc = False
        self.accept()

    def reject(self):                      # Esc: normal akisa devam (Hayir)
        self.sonuc = False
        super().reject()


class OturumSonuDialog(QDialog):
    def __init__(self, ders_adi="", net_sn=0, parent=None, yarim=False, hedef_dk=None, koc_cumlesi=None):
        super().__init__(parent)
        self.setWindowTitle("Oturum sonu")
        self.setModal(True)
        self.setMinimumWidth(420)
        self.setStyleSheet(_QSS)
        self.sonuc = None

        k = QVBoxLayout(self)
        k.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["md"])
        k.setSpacing(SPACING["sm"])

        baslik = duz_yap(QLabel("Oturum bitti" + (f" · {ders_adi}" if ders_adi else "")))
        baslik.setObjectName("sonBaslik")
        k.addWidget(baslik)
        k.addWidget(self._etiket(_dk_metni(net_sn)))
        self.lbl_koc = None
        if koc_cumlesi:                         # gunluk kullanim is 5: yerel koc cumlesi (services/koc_cumlesi)
            self.lbl_koc = duz_yap(QLabel(str(koc_cumlesi)))
            self.lbl_koc.setObjectName("kocCumlesi")
            self.lbl_koc.setWordWrap(True)
            k.addWidget(self.lbl_koc)

        k.addWidget(self._etiket("Odağın nasıldı?  (1 dağınık, 5 çok iyi)"))
        self.odak_grup = QButtonGroup(self)
        self.odak_grup.setExclusive(True)
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["xs"])
        self.odak_dugmeleri = {}
        for n in range(1, 6):
            b = _chip(str(n))
            b.setMinimumWidth(44)
            self.odak_grup.addButton(b, n)
            satir.addWidget(b)
            self.odak_dugmeleri[n] = b
        satir.addStretch(1)
        k.addLayout(satir)

        k.addWidget(self._etiket("Nasıl gitti?"))
        self.sonuc_grup = QButtonGroup(self)
        self.sonuc_grup.setExclusive(True)
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["xs"])
        self.sonuc_dugmeleri = {}
        for i, (kod, metin) in enumerate(SONUCLAR):
            b = _chip(metin)
            b.setProperty("kod", kod)
            self.sonuc_grup.addButton(b, i)
            satir.addWidget(b)
            self.sonuc_dugmeleri[kod] = b
        satir.addStretch(1)
        k.addLayout(satir)

        # Yarim oturum: hedef suresine ulasilmadan bitti -> istege bagli neden + "15 dk daha"
        self.yarim = bool(yarim)
        self.neden_grup = QButtonGroup(self)
        self.neden_grup.setExclusive(True)
        self.neden_dugmeleri = {}
        self.btn_devam = None
        if self.yarim:
            hedef = f" ({int(hedef_dk)} dk hedefin vardı)" if hedef_dk else ""
            k.addWidget(self._etiket(f"Erken bitti{hedef}. İstersen nedenini seç; zorunlu değil."))
            satir = QHBoxLayout()
            satir.setSpacing(SPACING["xs"])
            for i, (kod, metin) in enumerate(YARIM_NEDENLERI):
                b = _chip(metin)
                b.setProperty("kod", kod)
                self.neden_grup.addButton(b, i)
                satir.addWidget(b)
                self.neden_dugmeleri[kod] = b
            satir.addStretch(1)
            k.addLayout(satir)

        # Istege bagli: cozulen soru ve dogru sayisi (0 = girilmedi)
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["xs"])
        satir.addWidget(self._etiket("Soru (isteğe bağlı)"))
        self.soru_alani = SayiAlani()
        self.soru_alani.setRange(0, SORU_UST)
        self.soru_alani.setSpecialValueText("—")
        self.soru_alani.setToolTip("Bu oturumda çözdüğün soru sayısı. Boş bırakabilirsin.")
        self.soru_alani.setAccessibleName("Çözülen soru sayısı")
        satir.addWidget(self.soru_alani)
        satir.addWidget(self._etiket("Doğru"))
        self.dogru_alani = SayiAlani()
        self.dogru_alani.setRange(0, SORU_UST)
        self.dogru_alani.setSpecialValueText("—")
        self.dogru_alani.setToolTip("Doğru sayısı (soru sayısından büyük olamaz).")
        self.dogru_alani.setAccessibleName("Doğru sayısı")
        self.soru_alani.valueChanged.connect(lambda v: self.dogru_alani.setMaximum(max(0, int(v))))
        self.dogru_alani.setMaximum(0)
        satir.addWidget(self.dogru_alani)
        satir.addStretch(1)
        k.addLayout(satir)

        self.not_alani = QLineEdit()
        self.not_alani.setPlaceholderText("Kısa bir not (isteğe bağlı)")
        self.not_alani.setMaxLength(160)
        k.addWidget(self.not_alani)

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
        if self.yarim:
            self.btn_devam = QPushButton(f"{EK_SURE_DK} dk daha")
            self.btn_devam.setAutoDefault(False)
            ipucu_ayarla(self.btn_devam, f"Kaydet ve aynı derste {EK_SURE_DK} dakikalık kısa bir oturum başlat.")
            self.btn_devam.clicked.connect(lambda: self._kaydet(devam=True))
            alt.addWidget(self.btn_devam)
        alt.addWidget(self.btn_kaydet)
        k.addSpacing(SPACING["xs"])
        k.addLayout(alt)
        self.setFocusPolicy(Qt.StrongFocus)     # acilista odak pencerede: 1-5 tuslari soru alanina gitmesin
        self.setFocus()

    @staticmethod
    def _etiket(metin):
        e = duz_yap(QLabel(metin))
        e.setObjectName("sonEtiket")
        return e

    def keyPressEvent(self, olay):
        # 1-5 tuslari odagi secer (not alani yazarken devre disi)
        if not self.not_alani.hasFocus() and Qt.Key_1 <= olay.key() <= Qt.Key_5:
            self.odak_dugmeleri[olay.key() - Qt.Key_0].setChecked(True)
            return
        super().keyPressEvent(olay)

    def secili_odak(self):
        n = self.odak_grup.checkedId()
        return n if n > 0 else None

    def secili_sonuc(self):
        b = self.sonuc_grup.checkedButton()
        return b.property("kod") if b else None

    def secili_neden(self):
        b = self.neden_grup.checkedButton()
        return b.property("kod") if b else None

    def soru_dogru(self):
        """(soru, dogru): 0 = girilmedi (None)."""
        soru = int(self.soru_alani.value()) or None
        dogru = int(self.dogru_alani.value()) if soru else None
        return soru, dogru

    def _kaydet(self, devam=False):
        soru, dogru = self.soru_dogru()
        self.sonuc = {"odak": self.secili_odak(), "sonuc": self.secili_sonuc(), "not": self.not_alani.text().strip()}
        # yeni alanlar yalniz doluysa eklenir (eski sonuc bicimi korunur)
        ek = {"soru": soru, "dogru": dogru, "neden": self.secili_neden() if self.yarim else None}
        self.sonuc.update({k: v for k, v in ek.items() if v is not None})
        if devam:
            self.sonuc["devam"] = True
        self.accept()

    def reject(self):
        self.sonuc = None
        super().reject()


def oturum_sonu_al(parent, oturum, servis, settings=None, ek_servis=None, koc_cumlesi=None):
    """Durdur'da cagrilir. oturum: {"id", "ders_adi"/"name", "net_sn"/"net_seconds", "hedef_dk" (istege bagli)};
    servis: OturumMetaServisi; ek_servis: CalismaVerisiServisi (soru/dogru/neden; None = yazilmaz);
    koc_cumlesi: pencerede gosterilecek yerel koc cumlesi (None = gosterilmez).
    Kaydi kendisi yazar. Donus: {"yoksay": True} | {"odak","sonuc","not","soru","dogru","neden","devam"} | None."""
    try:
        sor = settings.get("oturum.sonu_sor", True) if settings is not None else True
    except Exception:
        sor = True
    if sor is False or str(sor).lower() in ("false", "0"):
        return None
    oturum = oturum or {}
    sid = oturum.get("id")
    if sid is None:
        return None
    net = oturum.get("net_sn", oturum.get("net_seconds", 0)) or 0
    ad = oturum.get("ders_adi") or oturum.get("name") or ""
    if int(net) < KISA_OTURUM_SN:
        y = YanlislikDialog(parent)
        y.exec()
        if y.sonuc:
            servis.oturum_sonu_kaydet(sid, yoksay=True)
            return {"yoksay": True}
    hedef_dk = oturum.get("hedef_dk")
    yarim = ek_servis is not None and ek_servis.yarim_mi(net, hedef_dk)
    dlg = OturumSonuDialog(ad, net, parent, yarim=yarim, hedef_dk=hedef_dk, koc_cumlesi=koc_cumlesi)
    dlg.exec()
    s = dlg.sonuc
    if s is None:
        return None
    servis.oturum_sonu_kaydet(sid, odak_puani=s["odak"], sonuc=s["sonuc"], not_metni=s["not"])
    if ek_servis is not None and (s.get("soru") is not None or s.get("neden") is not None):
        try:
            ek_servis.oturum_sonu_ek_kaydet(sid, yarim_neden=s.get("neden"), soru=s.get("soru"), dogru=s.get("dogru"))
        except ValueError as e:                 # gecersiz sayi: ana kayit yine yazildi
            _log.warning(f"[OturumSonu] ek bilgi kaydedilmedi: {e}")
    return s
