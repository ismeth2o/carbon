"""Site engeli: Ayarlar > Site engeli bolumu (spec-I: A5 "once hazir gruplar" + D2 "iki cihaz").

Tum kararlar sunucu.ListeSunucusu'nda; bu dosya yalniz widget kurar, sunucuyu cagirir ve sunucunun
`dinle` bildirimiyle yenilenir. Renk/olcu yalniz ui/tokens.py'den (sabit hex yok). Kapatma penceresi
gorunum_ders.kapatma_penceresi_ac'tadir (Parca II).
"""
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QDesktopServices  # noqa: F401  (testler gorunum.QDesktopServices yamalar)
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ui.tokens import COLORS as C, DURUM_ASIM, DURUM_CALISMA, DURUM_MOLA, HATA
from ui.tokens import SIZES as Z, SPACING as S

from .gorunum_ortak import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    ACIKLAMA, BEKLEYEN, SILINDI, KULLANILMIYOR, IPUCU_NORMAL, IPUCU_DERS, BOS_LISTE, YER_TUTUCU, KUR_IPUCU,
    KUR_MESAJ, TEL_WIFI, TEL_WIFI_IPUCU, TEL_WIFI_ILETIYOR, GRUPLAR_BASLIK, GRUP_YER_TUTUCU, GRUP_OLUSTUR,
    GRUP_SITE_YOK, GRUP_SITE_SEC, GRUP_SILINDI, telefon_kurulum_metni, CIHAZ_ADI, CIHAZ_KISA, MESAJ_SN, _TON,
    _TON_ORANI, _CIHAZ_SIMGE, pixmap, _karisim, harf_tonu, hedef_ozeti, kadar, _stil, _etiket, _simge_etiketi,
    _nokta, _kart, _yeniden_cilala)
from .gorunum_bilesenleri import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    CihazDugmesi, _CihazSatiri, _BekleyenNot, GrupKutucugu, SiteSatiri, grup_ozeti, _iyelik, GrupEngelDugmesi,
    GrupSatiri, CihazKarti)
from .gorunum_telefon_wifi import TelefonWifiAlani
from .gorunum_yenile import BolumTazeleme
from .gorunum_eylemler import BolumEylemleri

_log = logging.getLogger("derstakip.eklenti.site_engeli")


class SiteAyarBolumu(QWidget, BolumTazeleme, BolumEylemleri):
    """Ayarlar > Site engeli. Ad ve kurucu imzasi sabit (eklenti.py kaydi)."""

    DAR = 560

    def __init__(self, sunucu, parent=None):
        super().__init__(parent)
        self.sunucu = sunucu
        self.setStyleSheet(_stil())
        self.setMinimumWidth(320)                    # dar sutunda 2 sutuna gecebilsin (4 sutun en azini dayatma)
        self._sutun = 4
        self._kutucuklar = {}
        self._satirlar = {}
        self._dis_sadelesti = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # 1.1 baslik satiri (bolum basligi "Site engeli" Ayarlar sayfasinda): aciklama · onay kutusu
        ust = QHBoxLayout()
        ust.setSpacing(S["sm"])
        self.lbl_aciklama = _etiket(ACIKLAMA, "siteAciklama")
        self.lbl_aciklama.setWordWrap(True)
        ust.addWidget(self.lbl_aciklama, 1)
        self.chk_acik = QCheckBox("Site engelini kullan")
        self.chk_acik.setChecked(sunucu.acik())
        self.chk_acik.toggled.connect(self._acik)
        ust.addWidget(self.chk_acik, 0, Qt.AlignTop)
        v.addLayout(ust)
        v.addSpacing(S["xs"])

        # 1.2 cihaz kartlari (engel ders sonuna dek surerken ozellik kapatilsa da durumu gosterir)
        self.kart_telefon = CihazKarti("telefon")
        self.tel_wifi = None
        if getattr(sunucu, "telefon_dns", None) is not None:
            self.tel_wifi = TelefonWifiAlani(sunucu.telefon_dns, degisti=lambda: self._kartlari_guncelle())
            self.kart_telefon.kok.addWidget(self.tel_wifi)
        self.kart_pc = CihazKarti("pc", kur=self.kurulum_ac)
        self.kartlar = QGridLayout()
        self.kartlar.setSpacing(S["xs"])
        v.addLayout(self.kartlar)
        v.addSpacing(S["md"])

        # tarayici korumasi n/m (Asama 3 fikir 5): DoH / proxy yalniz okunur denetlenir (gorunum_tarayici.py)
        from .gorunum_tarayici import TarayiciKorumasiAlani
        self.tarayici_alani = TarayiciKorumasiAlani()
        v.addWidget(self.tarayici_alani)
        v.addSpacing(S["md"])

        # saatli engel (2026-12-12): anahtar kapaliyken de duzenlenebilir (pencere icinde engel yine acilir)
        self.takvim_alani = None
        if getattr(sunucu, "takvim", None) is not None:
            from .gorunum_takvim import TakvimAlani
            self.takvim_alani = TakvimAlani(sunucu.takvim, degisti=lambda: getattr(sunucu, "tazele", lambda: None)())
            v.addWidget(self.takvim_alani)
            v.addSpacing(S["md"])

        self.govde = QWidget()                       # onay kutusu kapaliyken liste devre disi
        g = QVBoxLayout(self.govde)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(0)
        v.addWidget(self.govde)

        # kullanici gruplari (sunucu destekliyorsa): grup satirlari + yeni grup girdisi
        self._grup_satirlari = {}
        self.grup_alani = QWidget()
        ga = QVBoxLayout(self.grup_alani)
        ga.setContentsMargins(0, 0, 0, 0)
        ga.setSpacing(0)
        ga.addWidget(_etiket(GRUPLAR_BASLIK, "sectionTitle"))
        ga.addSpacing(S["xs"])
        self.grup_karti = _kart()
        gk = QVBoxLayout(self.grup_karti)
        gk.setContentsMargins(0, 0, 0, 0)
        gk.setSpacing(0)
        self.grup_kutusu = QVBoxLayout()
        self.grup_kutusu.setSpacing(0)
        gk.addLayout(self.grup_kutusu)
        yeni = QHBoxLayout()
        yeni.setContentsMargins(S["md"], S["xs"], S["md"], S["xs"])
        yeni.setSpacing(S["xs"])
        self.txt_grup = QLineEdit()
        self.txt_grup.setObjectName("siteGirdi")
        self.txt_grup.setMaxLength(40)
        self.txt_grup.setPlaceholderText(GRUP_YER_TUTUCU)
        self.txt_grup.setAccessibleName("Yeni grup adı")
        self.txt_grup.returnPressed.connect(self._grup_olustur)
        self.txt_grup.textEdited.connect(lambda _t: self._grup_hatasi(""))
        self.btn_grup = QPushButton(GRUP_OLUSTUR)
        self.btn_grup.setObjectName("siteEkle")
        self.btn_grup.clicked.connect(self._grup_olustur)
        yeni.addWidget(self.txt_grup, 1)
        yeni.addWidget(self.btn_grup)
        gk.addLayout(yeni)
        self.lbl_grup_hata = _etiket(ad="siteHata")
        self.lbl_grup_hata.setWordWrap(True)
        self.lbl_grup_hata.setContentsMargins(S["md"], 0, S["md"], S["xs"])
        self.lbl_grup_hata.hide()
        gk.addWidget(self.lbl_grup_hata)
        ga.addWidget(self.grup_karti)
        ga.addSpacing(S["md"])
        g.addWidget(self.grup_alani)
        self.grup_alani.setVisible(hasattr(sunucu, "gruplar"))

        # 1.3 hazir gruplar
        g.addWidget(_etiket("Hazır gruplar", "sectionTitle"))
        g.addSpacing(S["xs"])
        self.izgara = QGridLayout()
        self.izgara.setSpacing(S["xs"])
        g.addLayout(self.izgara)
        g.addSpacing(S["md"])

        # 1.4 eklenen siteler
        g.addWidget(_etiket("Senin eklediklerin", "sectionTitle"))
        g.addSpacing(S["xs"])
        self.grup = _kart()
        gv = QVBoxLayout(self.grup)
        gv.setContentsMargins(0, 0, 0, 0)
        gv.setSpacing(0)
        self.satir_kutusu = QVBoxLayout()
        self.satir_kutusu.setSpacing(0)
        gv.addLayout(self.satir_kutusu)
        self.lbl_bos = _etiket(BOS_LISTE, "siteBos")
        self.lbl_bos.setContentsMargins(S["md"], S["sm"], S["md"], 0)
        gv.addWidget(self.lbl_bos)
        ekle = QHBoxLayout()
        ekle.setContentsMargins(S["md"], S["xs"], S["md"], S["xs"])
        ekle.setSpacing(S["xs"])
        self.txt_site = QLineEdit()
        self.txt_site.setObjectName("siteGirdi")
        self.txt_site.setPlaceholderText(YER_TUTUCU)
        self.txt_site.setAccessibleName("Eklenecek site adresi")
        self.txt_site.returnPressed.connect(self._ekle)
        self.txt_site.textEdited.connect(lambda _t: self._hata(""))
        self.btn_ekle = QPushButton("Ekle")
        self.btn_ekle.setObjectName("siteEkle")
        self.btn_ekle.clicked.connect(self._ekle)
        ekle.addWidget(self.txt_site, 1)
        ekle.addWidget(self.btn_ekle)
        gv.addLayout(ekle)
        self.lbl_hata = _etiket(ad="siteHata")
        self.lbl_hata.setWordWrap(True)
        self.lbl_hata.setContentsMargins(S["md"], 0, S["md"], S["xs"])
        self.lbl_hata.hide()
        gv.addWidget(self.lbl_hata)
        g.addWidget(self.grup)
        g.addSpacing(S["sm"])

        # 1.5 alt satir
        alt = QHBoxLayout()
        alt.setSpacing(S["sm"])
        self.lbl_ipucu = _etiket(ad="siteIpucu")
        self.lbl_ipucu.setWordWrap(True)
        alt.addWidget(self.lbl_ipucu, 1)
        self.btn_hazir = QPushButton("Hazır grupları geri getir")
        self.btn_kapat = QPushButton("Bu ders için engeli kapat…")
        for b, fn in ((self.btn_hazir, self._hazir), (self.btn_kapat, self.kapatma_ac)):
            b.setObjectName("text")
            b.setFixedHeight(Z["button_height_sm"])
            b.clicked.connect(fn)
            alt.addWidget(b, 0, Qt.AlignTop)
        v.addLayout(alt)                             # liste devre disiyken de "Bu ders için engeli kapat…" kullanilabilir

        self._mesaj_metni = ""
        self._mesaj_zaman = QTimer(self)
        self._mesaj_zaman.setSingleShot(True)
        self._mesaj_zaman.timeout.connect(lambda: self._mesaj(""))
        self._hata_zaman = QTimer(self)
        self._hata_zaman.setSingleShot(True)
        self._hata_zaman.timeout.connect(lambda: self._hata(""))
        self._hata_zaman.timeout.connect(lambda: self._grup_hatasi(""))

        self._dinleyici = self.yenile
        dinle = getattr(sunucu, "dinle", None)
        if dinle is not None:
            dinle(self._dinleyici)
            birak = getattr(sunucu, "birak_dinle", None)
            if birak is not None:
                self.destroyed.connect(lambda *_a, b=birak, f=self._dinleyici: b(f))
        else:                                        # eski sunucu
            sunucu.dinleyiciler.append(self._dinleyici)
        self.zaman = QTimer(self)                    # yedek yoklama: yardimci yaniti (durum.json) sonradan gelir
        self.zaman.setInterval(5000)
        self.zaman.timeout.connect(self._durum_tazele)
        self.zaman.start()
        self._kartlari_yerlestir()
        self.yenile()

    # ---- yerlesim
    def _kartlari_yerlestir(self):
        for k in (self.kart_telefon, self.kart_pc):
            self.kartlar.removeWidget(k)
        if self._sutun == 4:
            self.kartlar.addWidget(self.kart_telefon, 0, 0)
            self.kartlar.addWidget(self.kart_pc, 0, 1)
        else:
            self.kartlar.addWidget(self.kart_telefon, 0, 0)
            self.kartlar.addWidget(self.kart_pc, 1, 0)
        for i in range(2):
            self.kartlar.setColumnStretch(i, 1 if self._sutun == 4 or i == 0 else 0)

    def _izgarayi_diz(self):
        for k in self._kutucuklar.values():
            self.izgara.removeWidget(k)
        for i, k in enumerate(self._kutucuklar.values()):
            self.izgara.addWidget(k, i // self._sutun, i % self._sutun)
        for i in range(4):
            self.izgara.setColumnStretch(i, 1 if i < self._sutun else 0)

    def _sutun_sayisi(self, genislik):
        """4 sutun: genislik >= DAR ve kutucuklarin en dar hali sigiyorsa; degilse 2."""
        en_dar = max((k.minimumSizeHint().width() for k in self._kutucuklar.values()), default=0)
        return 4 if genislik >= max(self.DAR, 4 * en_dar + 3 * S["xs"]) else 2

    def resizeEvent(self, e):
        super().resizeEvent(e)
        sutun = self._sutun_sayisi(e.size().width())
        if sutun != self._sutun:
            self._sutun = sutun
            self._kartlari_yerlestir()
            self._izgarayi_diz()

    def showEvent(self, e):
        super().showEvent(e)
        self._dis_karti_sadelestir()

    def _dis_karti_sadelestir(self):
        """Ayarlar sayfasi her bolumu bir QFrame#ayarGrup kartina koyar; bu bolum kendi kartlarini cizdigi icin
        (spec-I: kartlar pencere zemininde) yalniz KENDI dis kartini seffaf ve kenarsiz yapar."""
        if self._dis_sadelesti:
            return
        p = self.parentWidget()
        if p is None or p.objectName() != "ayarGrup":
            return
        self._dis_sadelesti = True
        p.setProperty("siteEngeli", "1")
        p.setStyleSheet('QFrame#ayarGrup[siteEngeli="1"] { background: transparent; border: none; }')
        if p.layout() is not None:
            p.layout().setContentsMargins(0, 0, 0, 0)
