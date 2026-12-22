"""Ayarlar > Telefon karti: ac/kapa, eslestir (kod + 5 dk), baglanmak isteyen telefonu onayla/reddet, esli cihaz
(ad, son IP, son esitleme), eslestirmeyi kaldir.

Onay: PC 6 haneli dogrulama kodunu GOSTERMEZ; kullanici telefonunda gorunen kodu buraya yazar (Onayla yalniz 6 rakam
yazilinca acilir). Yanlis kod tek denemede eslestirmeyi iptal eder (denetleyici.onayla)."""
import logging
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from ui.tokens import COLORS as C, DURUM_ASIM, DURUM_ASIM_YAZI, FONTS as F, RADIUS as R, SPACING as S, kart_qss

from .olaylar import kart_satirlari

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

ACMA = "Telefonla eşitle"
ESLESTIR = "Telefon eşleştir"
VAZGEC = "Vazgeç"
KALDIR = "Eşleştirmeyi kaldır"
KALDIR_SORU = "Eşleştirme kaldırılsın mı?"
ONAYLA = "Onayla"
REDDET = "Reddet"
ONCEKINE_DON = "Önceki telefona dön"
ONCEKINI_KES = "Öncekini kes"
DOGRULAMA_IPUCU = "123 456"


def aday_metni(aday):
    """Dogrulama kodu BURADA GOSTERILMEZ: kullanici telefonundakini yazar (kodu goren yabanci cihaz onaylanamaz)."""
    return (f"Bir telefon bağlanmak istiyor: {aday['ad']} ({aday['ip']})\n"
            "Telefonunda görünen 6 haneli kodu yaz. Kod tutmazsa güvenlik için iptal edilir.")


def dogrulama_yazildi(metin):
    """Kutudaki metin tam 6 rakam mi (bosluk/tire serbest)."""
    k = "".join(ch for ch in (metin or "") if ch not in " -\t")   # denetleyici.dogrulama_normalle ile ayni
    return len(k) == 6 and all("0" <= ch <= "9" for ch in k)


def esli_metni(d):
    son = _saat_metni(d.son_esitleme())
    parcalar = [f"son eşitleme {son}" if son else "henüz eşitlenmedi"]
    if d.son_ip():
        parcalar.append(d.son_ip())
    return f"{d.cihaz_adi() or 'Telefon'} · " + " · ".join(parcalar)


def durum_seridi(d):
    """Durum satirinin serit turu (prototip PC2): 'ok' yesil (calisiyor), 'uyari' amber (hata), 'gri' (kapali/bekliyor)."""
    if d.acik() and d.hata:
        return "uyari"
    if d.acik() and d.calisiyor():
        return "ok"
    return "gri"


_SERIT_ADI = {"ok": "telSeritOk", "uyari": "telSeritUyari", "gri": "telSeritGri"}


def _stil():
    serit = f"border-radius: {R['md']}px; padding: 8px 12px; font-size: {F['size_label']}px; color: {C['text_primary']};"
    return f"""
    QLabel#telSeritOk {{ background: {C["serit_ok"]}; {serit} }}
    QLabel#telSeritGri {{ background: {C["serit"]}; {serit} }}
    QLabel#telSeritUyari {{ background: {C["amber_zemin"]}; border: 1px solid {DURUM_ASIM}; {serit} }}
    QFrame#telKart {{ {kart_qss()} }}
    QLabel#telIkincil {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; background: transparent; }}
    QLabel#telHata {{ font-size: {F["size_hint"]}px; color: {DURUM_ASIM_YAZI}; background: transparent; }}
    QLabel#telKod {{ font-family: "Cascadia Mono", "Consolas", monospace; font-size: {F["size_page_title"]}px;
        font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; background: {C["serit"]};
        border-radius: {R["md"]}px; padding: 8px 14px; }}
    QWidget#telIc {{ background: transparent; }}
    QPushButton#telDugme {{ border-radius: {R["btn"]}px; padding: 0 14px; min-height: 30px; }}
    """


def _saat_metni(iso):
    """ISO -> 'bugün 21:15' / '6 Ara 21:15'; bos/bozuksa ''."""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso))
    except ValueError:
        return ""
    aylar = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
    if dt.date() == datetime.now(dt.tzinfo).date():
        return f"bugün {dt:%H:%M}"
    return f"{dt.day} {aylar[dt.month - 1]} {dt:%H:%M}"


def durum_metni(d):
    """Denetleyiciden tek satir durum."""
    if not d.acik():
        return "Kapalı"
    if d.hata:
        return d.hata
    if d.calisiyor():
        return f"Açık · {d.sunucu.adres}:{d.port()}"
    return "Eşleştirince açılır" if not d.esli_mi() else "Bekliyor"


class TelefonKarti(QWidget):
    def __init__(self, denetleyici, parent=None):
        super().__init__(parent)
        self.d = denetleyici
        self.setStyleSheet(_stil())
        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        kart = QFrame()
        kart.setObjectName("telKart")
        dis.addWidget(kart)
        v = QVBoxLayout(kart)
        v.setContentsMargins(S["md"], S["sm"], S["md"], S["sm"])
        v.setSpacing(S["xs"])

        self.chk = QCheckBox(ACMA)
        self.chk.toggled.connect(self._ac_kapa)
        v.addWidget(self.chk)
        self.lbl_durum = QLabel()
        self.lbl_durum.setObjectName("telIkincil")
        self.lbl_durum.setWordWrap(True)
        self.lbl_durum.setTextInteractionFlags(Qt.TextSelectableByMouse)    # adres elle yazilabilsin
        v.addWidget(self.lbl_durum)

        # esli cihaz
        self.esli = QWidget()
        self.esli.setObjectName("telIc")            # kart zemini gorunsun (koyu serit yok)
        e = QHBoxLayout(self.esli)
        e.setContentsMargins(0, 0, 0, 0)
        e.setSpacing(S["sm"])
        self.lbl_esli = QLabel()
        self.lbl_esli.setObjectName("telIkincil")
        self.lbl_esli.setWordWrap(True)
        e.addWidget(self.lbl_esli, 1)
        self.btn_kaldir = QPushButton(KALDIR)
        self.btn_kaldir.setObjectName("telDugme")
        self.btn_kaldir.clicked.connect(self._kaldir)
        e.addWidget(self.btn_kaldir, 0)
        v.addWidget(self.esli)
        self.lbl_olaylar = QLabel()                  # son 3 olay (yeniden eslesme, engel surerken sessizlik), notr
        self.lbl_olaylar.setObjectName("telSeritGri")    # notr gri serit (prototip .graystrip)
        self.lbl_olaylar.setWordWrap(True)
        v.addWidget(self.lbl_olaylar)

        # eslestirme
        self.kod_alani = QWidget()
        self.kod_alani.setObjectName("telIc")            # kart zemini gorunsun (koyu serit yok)
        k = QVBoxLayout(self.kod_alani)
        k.setContentsMargins(0, 0, 0, 0)
        k.setSpacing(S["xs"])
        self.lbl_kod = QLabel()
        self.lbl_kod.setObjectName("telKod")
        self.lbl_kod.setTextInteractionFlags(Qt.NoTextInteraction)          # kopyalanip paylasilmasin
        self.lbl_kod.setAlignment(Qt.AlignCenter)
        k.addWidget(self.lbl_kod)
        self.lbl_kalan = QLabel()
        self.lbl_kalan.setObjectName("telIkincil")
        k.addWidget(self.lbl_kalan)
        v.addWidget(self.kod_alani)

        # onay bekleyen telefon
        self.onay = QWidget()
        self.onay.setObjectName("telIc")            # kart zemini gorunsun (koyu serit yok)
        o = QHBoxLayout(self.onay)
        o.setContentsMargins(0, 0, 0, 0)
        o.setSpacing(S["xs"])
        self.lbl_aday = QLabel()
        self.lbl_aday.setWordWrap(True)
        o.addWidget(self.lbl_aday, 1)
        self.txt_dogrulama = QLineEdit()
        self.txt_dogrulama.setPlaceholderText(DOGRULAMA_IPUCU)
        self.txt_dogrulama.setMaxLength(7)               # "123 456"
        self.txt_dogrulama.setFixedWidth(90)
        self.txt_dogrulama.setAlignment(Qt.AlignCenter)
        self.txt_dogrulama.setToolTip("Telefonunda görünen 6 haneli kod")
        self.txt_dogrulama.textChanged.connect(self._dogrulama_degisti)
        self.txt_dogrulama.returnPressed.connect(self._onayla)
        self.btn_onayla = QPushButton(ONAYLA)
        self.btn_onayla.setObjectName("telDugme")
        self.btn_onayla.setEnabled(False)
        self.btn_onayla.clicked.connect(self._onayla)
        self.btn_reddet = QPushButton(REDDET)
        self.btn_reddet.setObjectName("telDugme")
        self.btn_reddet.clicked.connect(lambda: self._dene(self.d.reddet))
        o.addWidget(self.txt_dogrulama, 0)
        o.addWidget(self.btn_onayla, 0)
        o.addWidget(self.btn_reddet, 0)
        v.addWidget(self.onay)
        self.lbl_uyari = QLabel()
        self.lbl_uyari.setObjectName("telSeritUyari")    # amber serit (prototip .pending, amber)
        self.lbl_uyari.setWordWrap(True)
        v.addWidget(self.lbl_uyari)

        # Yeniden eslesmede eski telefon hala baglaniyor (denetleyici KARAR): geri alma yalniz kullanicinin karariyla.
        self.karar = QWidget()
        self.karar.setObjectName("telIc")
        kr_ = QHBoxLayout(self.karar)
        kr_.setContentsMargins(0, 0, 0, 0)
        kr_.setSpacing(S["xs"])
        self.btn_oncekine_don = QPushButton(ONCEKINE_DON)
        self.btn_oncekine_don.setObjectName("telDugme")
        self.btn_oncekine_don.clicked.connect(lambda: self._dene(self.d.onceki_telefona_don))
        self.btn_oncekini_kes = QPushButton(ONCEKINI_KES)
        self.btn_oncekini_kes.setObjectName("telDugme")
        self.btn_oncekini_kes.clicked.connect(lambda: self._dene(self.d.onceki_telefonu_kes))
        kr_.addWidget(self.btn_oncekini_kes)
        kr_.addWidget(self.btn_oncekine_don)
        kr_.addStretch(1)
        v.addWidget(self.karar)

        satir = QHBoxLayout()
        satir.setSpacing(S["xs"])
        self.btn_eslestir = QPushButton(ESLESTIR)
        self.btn_eslestir.setObjectName("telDugme")
        self.btn_eslestir.clicked.connect(self._eslestir)
        self.btn_vazgec = QPushButton(VAZGEC)
        self.btn_vazgec.setObjectName("telDugme")
        self.btn_vazgec.clicked.connect(lambda: self._dene(self.d.eslestirme_iptal))
        satir.addWidget(self.btn_eslestir)
        satir.addWidget(self.btn_vazgec)
        satir.addStretch(1)
        v.addLayout(satir)

        # Cihaz adi (eslesmemis telefonun istegi dahil), IP ve olay metinleri DISARIDAN gelir: QLabel'in varsayilan
        # AutoText'i "<b>..</b>", "<img ..>" gibi adlari HTML olarak yorumluyordu. Karttaki tum yazilar duz metindir.
        for lbl in self.findChildren(QLabel):
            lbl.setTextFormat(Qt.PlainText)

        self._zaman = QTimer(self)
        self._zaman.setInterval(1000)
        self._zaman.timeout.connect(self.yenile)
        self.d.dinleyiciler.append(self.yenile)
        self.destroyed.connect(lambda *_: self._birak())
        self.yenile()

    def _birak(self):
        try:
            self.d.dinleyiciler.remove(self.yenile)
        except ValueError:
            pass

    def _dene(self, fn):
        try:
            fn()
        except Exception as e:                       # noqa: BLE001
            _log.exception("telefon kartı: %s", e)
        self.yenile()

    def _dogrulama_degisti(self, metin):
        self.btn_onayla.setEnabled(dogrulama_yazildi(metin))

    def _onayla(self):
        metin = self.txt_dogrulama.text()
        if not dogrulama_yazildi(metin):
            return
        self.txt_dogrulama.clear()                       # tek deneme: yanlissa denetleyici her seyi iptal eder
        self._dene(lambda: self.d.onayla(metin))

    def _ac_kapa(self, v):
        self._dene(lambda: self.d.acik_ayarla(bool(v)))

    def _eslestir(self):
        self._dene(self.d.eslestirme_baslat)

    def _kaldir(self):
        if QMessageBox.question(self, KALDIR, KALDIR_SORU) != QMessageBox.Yes:
            return
        self._dene(self.d.eslestirmeyi_kaldir)

    def yenile(self):
        try:
            d = self.d
            acik = d.acik()
            self.chk.blockSignals(True)
            self.chk.setChecked(acik)
            self.chk.blockSignals(False)
            self.lbl_durum.setText(durum_metni(d))
            self.lbl_durum.setObjectName(_SERIT_ADI[durum_seridi(d)])     # yesil / gri / amber serit
            self.lbl_durum.style().unpolish(self.lbl_durum)
            self.lbl_durum.style().polish(self.lbl_durum)
            esli = d.esli_mi()
            self.lbl_esli.setText(esli_metni(d))
            self.esli.setVisible(acik and esli)
            olaylar = kart_satirlari(d.olaylar) if hasattr(d, "olaylar") else []
            self.lbl_olaylar.setText("\n".join(olaylar))
            self.lbl_olaylar.setVisible(acik and bool(olaylar))
            aday = acik and d.aday_bekliyor()
            self.onay.setVisible(aday)
            if aday:
                self.lbl_aday.setText(aday_metni(d.aday))
            elif self.txt_dogrulama.text():
                self.txt_dogrulama.clear()               # aday dustu / iptal: eski yazi bir sonrakine kalmasin
            self.lbl_uyari.setText(d.uyari or "")
            self.lbl_uyari.setVisible(acik and bool(d.uyari))
            karar = getattr(d, "karar_bekliyor", None)
            self.karar.setVisible(acik and callable(karar) and bool(karar()))
            kalan = d.kod_kalan_sn()
            kod_var = acik and kalan > 0
            self.kod_alani.setVisible(kod_var)
            if kod_var:
                self.lbl_kod.setText(d.kod)
                self.lbl_kalan.setText(f"Telefona yaz · {kalan // 60}:{kalan % 60:02d}")
            if kod_var or aday:
                if not self._zaman.isActive():
                    self._zaman.start()
            elif self._zaman.isActive():
                self._zaman.stop()
            self.btn_eslestir.setVisible(acik and not kod_var and not aday)
            self.btn_eslestir.setText(ESLESTIR if not esli else "Başka telefon eşleştir")
            self.btn_vazgec.setVisible(kod_var)
            self.btn_kaldir.setEnabled(not aday)
        except RuntimeError:                         # widget yikildi
            self._birak()
