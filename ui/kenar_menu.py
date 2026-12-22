"""Sol ana menu: arama kutusu + gruplu sayfa listesi (Ders / Takip / Araçlar) + altta sabit Ayarlar.

Tasarim kurallari: ui/TASARIM.md. Stil ui/theme.py (#kenarMenu, #menuArama, #menuListe).

Eski QListWidget#sidebar API'sinin kullanilan kismi korunur (ui/koc_kapisi, eklenti kodlari, testler):
    setCurrentRow(i), currentRow(), count(), item(i).text(), currentRowChanged(int)
Satir numarasi = pencere.pages sirasi = QStackedWidget dizini (ekrandaki gruplu sira bundan bagimsizdir;
grup basliklari dizini kaydirmaz). item(i).text() sozluk anahtarini (KenarSayfasi.ad) dondurur.
"""
from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QLabel, QLineEdit, QListWidget, QListWidgetItem, QAbstractItemView,
                               QVBoxLayout, QWidget)

from core.metin_anahtari import arama_anahtari
from ui.tokens import COLORS as C, SIZES as Z
from ui.duz_metin import ipucu_metni

AYARLAR = "Ayarlar"                 # altta sabit
BASLIKSIZ = ""                      # en ustte, grup basligi olmayan (Ana menü)
GRUPLAR = ("Ders", "Takip", "Araçlar")
VARSAYILAN_EKLENTI_GRUBU = "Araçlar"
OGE_YUKSEKLIK = 34
SIMGE = 16

# grup=None olan kayitlar icin varsayilan grup + grup ici sira (spec tablosu)
_CEKIRDEK_DUZEN = {
    "Ana Menü": (BASLIKSIZ, 0),
    "Dersler": ("Ders", 0), "Program": ("Ders", 1), "Molalar": ("Ders", 2), "Takvim": ("Ders", 3),
    "İstatistikler": ("Takip", 0), "Haftam": ("Takip", 1), "Günlük Kayıt Defteri": ("Takip", 2),
    "Bildirimler": ("Takip", 3),
    "Kamera": ("Araçlar", 0),
}
_GRUP_SONU = {"Koç"}                # eklenti sayfalarindan sonra gelir (Araçlar'in sonu)

# ---------------------------------------------------------------------------------------------- simgeler
# 16 x 16 cizgi simgeler (final-masaustu.html <symbol>); renk @R@ ile degistirilir
_SVG = {
    "ana": '<path d="M2.5 7.2 8 2.5l5.5 4.7V13a.8.8 0 0 1-.8.8H10V10H6v3.8H3.3a.8.8 0 0 1-.8-.8z"/>',
    "ders": '<path d="M8 4.2C6.6 3 4.6 2.6 2.5 2.8v9.6c2.1-.2 4.1.2 5.5 1.4 1.4-1.2 3.4-1.6 5.5-1.4V2.8C11.4 2.6 '
            '9.4 3 8 4.2zM8 4.2v9.6"/>',
    "program": '<path d="M5.5 4h8M5.5 8h8M5.5 12h8"/><circle cx="2.8" cy="4" r=".6" fill="@R@"/>'
               '<circle cx="2.8" cy="8" r=".6" fill="@R@"/><circle cx="2.8" cy="12" r=".6" fill="@R@"/>',
    "mola": '<path d="M3 6.5h8v3a3.5 3.5 0 0 1-3.5 3.5h-1A3.5 3.5 0 0 1 3 9.5z"/>'
            '<path d="M11 7.5h.8a1.7 1.7 0 0 1 0 3.4H11M5.8 2.2v2M8.3 2.2v2"/>',
    "takvim": '<rect x="2.5" y="3.5" width="11" height="10" rx="2"/><path d="M2.5 6.8h11M5.5 2v3M10.5 2v3"/>',
    "gunluk": '<rect x="3" y="2.2" width="10" height="11.6" rx="2"/><path d="M5.8 5.5h4.4M5.8 8h4.4M5.8 10.5h2.4"/>',
    "istatistik": '<path d="M3 13.5V9M6.3 13.5V5.5M9.7 13.5V7.5M13 13.5V3"/>',
    "hafta": '<rect x="2" y="3" width="12" height="10" rx="2"/><path d="M6 3v10M10 3v10"/>',
    "bildirim": '<path d="M4 11V7.5a4 4 0 0 1 8 0V11l1 1.4H3z"/><path d="M6.6 14.2a1.6 1.6 0 0 0 2.8 0"/>',
    "kamera": '<rect x="1.8" y="4.5" width="9" height="7" rx="2"/><path d="M10.8 7 14.2 5v6l-3.4-2"/>',
    "koc": '<path d="M3.5 3h9a1.5 1.5 0 0 1 1.5 1.5v5a1.5 1.5 0 0 1-1.5 1.5H8.2L5 13.4V11H3.5A1.5 1.5 0 0 1 2 '
           '9.5v-5A1.5 1.5 0 0 1 3.5 3z"/>',
    "ayar": '<path d="M2 4h2.4M7.6 4H14M2 8h6.4M11.6 8H14M2 12h1.4M6.6 12H14"/><circle cx="6" cy="4" r="1.6"/>'
            '<circle cx="10" cy="8" r="1.6"/><circle cx="5" cy="12" r="1.6"/>',
    "eklenti": '<rect x="2.5" y="2.5" width="4.5" height="4.5" rx="1.2"/><rect x="9" y="2.5" width="4.5" '
               'height="4.5" rx="1.2"/><rect x="2.5" y="9" width="4.5" height="4.5" rx="1.2"/>'
               '<path d="M11.25 9v4.5M9 11.25h4.5"/>',
    "ara": '<circle cx="7" cy="7" r="4.5"/><path d="M10.4 10.4 14 14"/>',
    "kapat": '<path d="M4 4l8 8M12 4l-8 8"/>',
}
_SAYFA_SIMGESI = {
    "Ana Menü": "ana", "Dersler": "ders", "Program": "program", "Molalar": "mola", "Takvim": "takvim",
    "Günlük Kayıt Defteri": "gunluk", "İstatistikler": "istatistik", "Haftam": "hafta", "Bildirimler": "bildirim",
    "Kamera": "kamera", "Koç": "koc", AYARLAR: "ayar",
}


def _simge_pixmap(ad, renk, boyut=SIMGE):
    from PySide6.QtSvg import QSvgRenderer
    govde = _SVG.get(ad, _SVG["eklenti"]).replace("@R@", renk)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="%s" '
           'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (renk, govde))
    ekran = QGuiApplication.primaryScreen()
    oran = max(1.0, ekran.devicePixelRatio() if ekran is not None else 1.0)
    pm = QPixmap(int(boyut * oran), int(boyut * oran))
    pm.setDevicePixelRatio(oran)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p)
    p.end()
    return pm


def menu_simgesi(ad, boyut=SIMGE):
    """Hal renkli simge: normal text_secondary, secili text_primary, pasif disabled_text (spec bolum 2)."""
    ikon = QIcon()
    for mod, renk in ((QIcon.Normal, C["text_secondary"]), (QIcon.Active, C["text_secondary"]),
                      (QIcon.Selected, C["text_primary"]), (QIcon.Disabled, C["disabled_text"])):
        ikon.addPixmap(_simge_pixmap(ad, renk, boyut), mod)
    return ikon


# ---------------------------------------------------------------------------------------------- arama
def katla(metin):
    """Turkce buyuk/kucuk harf + aksan duyarsiz karsilastirma anahtari ("İstat" ~ "istat" ~ "ISTAT")."""
    return arama_anahtari(metin).strip()


def gorunen_ad(kayit):
    return kayit.gorunen or kayit.ad


def grup_ve_sira(kayit):
    """(grup, grup ici siralama anahtari). Cekirdek varsayilani -> eklenti (sira) -> Koç en sonda."""
    if kayit.ad in _CEKIRDEK_DUZEN:
        grup, i = _CEKIRDEK_DUZEN[kayit.ad]
        anahtar = (0, i)
    elif kayit.ad in _GRUP_SONU:
        grup, anahtar = "Araçlar", (2, 0)
    else:
        grup, anahtar = VARSAYILAN_EKLENTI_GRUBU, (1, kayit.sira)
    if kayit.grup is not None:
        grup = kayit.grup
    return grup, anahtar


class _SayfaOgesi:
    """item(i) uyumu: eski QListWidgetItem gibi text() sozluk anahtarini verir."""

    def __init__(self, ad, gorunen):
        self._ad, self._gorunen = ad, gorunen

    def text(self):
        return self._ad

    def gorunen(self):
        return self._gorunen


_SATIR = Qt.UserRole + 1           # oge -> pages dizini (satir); baslik / hata ogelerinde yok


class _MenuListesi(QListWidget):
    def __init__(self, ad):
        super().__init__()
        self.setObjectName(ad)
        self.setFrameShape(QFrame.NoFrame)
        self.setIconSize(QSize(SIMGE, SIMGE))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.ElideRight)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSpacing(1)                         # oge arasi 2
        self.setUniformItemSizes(False)


class KenarMenu(QFrame):
    """kayitlar: basariyla kurulan KenarSayfasi kayitlari, pencere.pages sirasiyla.
    hatalar: [(KenarSayfasi, hata metni)] kurulamayan eklenti sayfalari (pasif, ipucunda hata)."""
    currentRowChanged = Signal(int)

    def __init__(self, kayitlar, hatalar=(), parent=None):
        super().__init__(parent)
        self.setObjectName("kenarMenu")
        self.setFixedWidth(Z["sidebar_width"])
        self._kayitlar = list(kayitlar)
        self._satir = -1
        self._araniyor = False
        self._ogeler = {}                          # satir -> QListWidgetItem
        self._basliklar = []

        v = QVBoxLayout(self)
        v.setContentsMargins(12, 16, 12, 12)
        v.setSpacing(0)

        self.arama = QLineEdit()
        self.arama.setObjectName("menuArama")
        self.arama.setPlaceholderText("Ara")
        self.arama.setFixedHeight(34)              # prototip .side .srch
        self.arama.addAction(QAction(menu_simgesi("ara"), "", self.arama), QLineEdit.LeadingPosition)
        self._temizle = QAction(menu_simgesi("kapat", 12), "Temizle", self.arama)
        self._temizle.setToolTip("Aramayı temizle")
        self._temizle.triggered.connect(self.arama.clear)
        self.arama.addAction(self._temizle, QLineEdit.TrailingPosition)
        self._temizle.setVisible(False)            # addAction'dan sonra: yalniz metin varken gorunur
        self.arama.textChanged.connect(self._suz)
        self.arama.returnPressed.connect(self._sonucu_ac)
        self.arama.installEventFilter(self)
        v.addWidget(self.arama)
        v.addSpacing(8)

        self.liste = _MenuListesi("menuListe")
        v.addWidget(self.liste, 1)

        self.ayrac = QFrame()
        self.ayrac.setObjectName("menuAyrac")
        self.ayrac.setFixedHeight(1)
        v.addSpacing(8)
        v.addWidget(self.ayrac)
        v.addSpacing(8)
        self.alt = _MenuListesi("menuAlt")
        self.alt.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.alt)

        self._doldur(hatalar)
        self.liste.currentItemChanged.connect(lambda o, _e: self._oge_secildi(o))
        self.alt.currentItemChanged.connect(lambda o, _e: self._oge_secildi(o))
        self.liste.itemClicked.connect(self._oge_tiklandi)
        self.liste.itemActivated.connect(self._oge_tiklandi)
        self.alt.itemClicked.connect(self._oge_tiklandi)
        # acilista odak arama kutusuna dusmesin (mavi kenar): sekme sirasi liste -> arama -> Ayarlar
        QWidget.setTabOrder(self.liste, self.arama)
        QWidget.setTabOrder(self.arama, self.alt)

    # ------------------------------------------------------------------ kurulum
    def _sayfa_ogesi(self, kayit, satir=None, hata=None):
        o = QListWidgetItem(menu_simgesi(_SAYFA_SIMGESI.get(kayit.ad, "eklenti")), gorunen_ad(kayit))
        o.setSizeHint(QSize(0, OGE_YUKSEKLIK))
        o.setData(Qt.UserRole, kayit.ad)
        if satir is not None:
            o.setData(_SATIR, satir)
        if hata:
            o.setFlags(Qt.NoItemFlags)             # Kurulamadi: secilemez, disabled_text
            o.setToolTip(ipucu_metni(f"Bu sayfa açılamadı: {hata}"))
        return o

    def _baslik(self, metin):
        o = QListWidgetItem()
        o.setFlags(Qt.NoItemFlags)
        etiket = QLabel(metin)
        etiket.setObjectName("menuGrupBasligi")
        o.setSizeHint(QSize(0, 34))                # 12 ust + 16 satir + 4 alt (+ oge arasi)
        self.liste.addItem(o)
        self.liste.setItemWidget(o, etiket)
        return o

    def _doldur(self, hatalar):
        gruplar = {}
        for satir, k in enumerate(self._kayitlar):
            if k.ad == AYARLAR:
                o = self._sayfa_ogesi(k, satir)
                self.alt.addItem(o)
                self._ogeler[satir] = o
                continue
            grup, anahtar = grup_ve_sira(k)
            gruplar.setdefault(grup, []).append((anahtar, satir, k, None))
        for k, hata in hatalar:
            if k.ad == AYARLAR:
                continue
            grup, anahtar = grup_ve_sira(k)
            gruplar.setdefault(grup, []).append((anahtar, None, k, hata))
        if not self.alt.count():
            self.ayrac.hide()
            self.alt.hide()
        self.alt.setFixedHeight(self.alt.count() * (OGE_YUKSEKLIK + 2))

        self._sonuc_basligi = self._baslik("Sayfalar")
        self._sonuc_basligi.setHidden(True)
        sira = [BASLIKSIZ, *GRUPLAR] + sorted(g for g in gruplar if g not in (BASLIKSIZ, *GRUPLAR))
        for grup in sira:
            ogeler = sorted(gruplar.get(grup, []), key=lambda t: t[0])
            if not ogeler:
                continue
            if grup != BASLIKSIZ:
                self._basliklar.append(self._baslik(grup))
            for _anahtar, satir, k, hata in ogeler:
                o = self._sayfa_ogesi(k, satir, hata)
                self.liste.addItem(o)
                if satir is not None:
                    self._ogeler[satir] = o
        self._sonuc_yok = QListWidgetItem("Sonuç yok")
        self._sonuc_yok.setFlags(Qt.NoItemFlags)
        self._sonuc_yok.setSizeHint(QSize(0, 28))
        self.liste.addItem(self._sonuc_yok)
        self._sonuc_yok.setHidden(True)

    # ------------------------------------------------------------------ QListWidget uyumu
    def count(self):
        return len(self._kayitlar)

    def item(self, satir):
        if 0 <= satir < len(self._kayitlar):
            k = self._kayitlar[satir]
            return _SayfaOgesi(k.ad, gorunen_ad(k))
        return None

    def currentRow(self):
        return self._satir

    def setCurrentRow(self, satir):
        if not 0 <= satir < len(self._kayitlar):
            return
        self._vurgula(satir)
        if satir != self._satir:
            self._satir = satir
            self.currentRowChanged.emit(satir)

    def sayfaya_git(self, ad):
        """Ada gore sayfa acar. Donus: sayfa menude var mi."""
        for satir, k in enumerate(self._kayitlar):
            if k.ad == ad:
                self.setCurrentRow(satir)
                return True
        return False

    def satir_ogesi(self, satir):
        """Ekrandaki QListWidgetItem (test / erisilebilirlik icin)."""
        return self._ogeler.get(satir)

    # ------------------------------------------------------------------ secim
    def _vurgula(self, satir):
        o = self._ogeler.get(satir)
        if o is None:
            return
        hedef, diger = (self.alt, self.liste) if o.listWidget() is self.alt else (self.liste, self.alt)
        for lw in (hedef, diger):
            lw.blockSignals(True)
        try:
            diger.setCurrentItem(None)
            diger.clearSelection()
            hedef.setCurrentItem(o)
        finally:
            for lw in (hedef, diger):
                lw.blockSignals(False)

    def _oge_secildi(self, oge):
        if self._araniyor or oge is None:
            return                                 # aramada ok tuslari yalniz vurgular; Enter / tik acar
        satir = oge.data(_SATIR)
        if satir is not None:
            self.setCurrentRow(satir)

    def _oge_tiklandi(self, oge):
        satir = oge.data(_SATIR) if oge is not None else None
        if satir is None:
            return
        if self._araniyor:
            self.arama.clear()                     # liste geri gelir, acilan sayfa secili
        self.setCurrentRow(satir)
        self._vurgula(satir)

    # ------------------------------------------------------------------ arama
    def _eslesir(self, oge, anahtar):
        ad = oge.data(Qt.UserRole) or ""
        return anahtar in katla(oge.text()) or anahtar in katla(ad)

    def gorunen_sonuclar(self):
        """Aramada gorunen, acilabilir ogeler (ekrandaki sirayla; altta sabit Ayarlar dahil)."""
        sonuc = [self.liste.item(i) for i in range(self.liste.count())
                 if not self.liste.item(i).isHidden() and self.liste.item(i).data(_SATIR) is not None]
        if self._araniyor:
            anahtar = katla(self.arama.text())
            sonuc += [self.alt.item(i) for i in range(self.alt.count()) if self._eslesir(self.alt.item(i), anahtar)]
        return sonuc

    def _suz(self, metin):
        anahtar = katla(metin)
        self._araniyor = bool(anahtar)
        self._temizle.setVisible(bool(metin))
        for b in self._basliklar:
            b.setHidden(self._araniyor)
        ilk = None
        for i in range(self.liste.count()):
            o = self.liste.item(i)
            if o is self._sonuc_yok or o is self._sonuc_basligi or o in self._basliklar:
                continue
            gizli = self._araniyor and not self._eslesir(o, anahtar)
            o.setHidden(gizli)
            if not gizli and ilk is None and o.data(_SATIR) is not None:
                ilk = o
        if not self._araniyor:
            self._sonuc_basligi.setHidden(True)
            self._sonuc_yok.setHidden(True)
            self._vurgula(self._satir)
            return
        ayar_eslesti = any(self._eslesir(self.alt.item(i), anahtar) for i in range(self.alt.count()))
        self._sonuc_basligi.setHidden(ilk is None)
        self._sonuc_yok.setHidden(ilk is not None or ayar_eslesti)
        self.liste.blockSignals(True)
        self.liste.setCurrentItem(ilk)             # ilk sonuc secili (sayfa degismez)
        if ilk is None:
            self.liste.clearSelection()
        self.liste.blockSignals(False)
        if ilk is not None:
            self.liste.scrollToItem(ilk)

    def _sonucu_ac(self):
        if not self._araniyor:
            return
        o = self.liste.currentItem()
        if o is None or o.isHidden() or o.data(_SATIR) is None:
            sonuclar = self.gorunen_sonuclar()
            o = sonuclar[0] if sonuclar else None
        self._oge_tiklandi(o)

    def _sonuclarda_gez(self, adim):
        sonuclar = [o for o in self.gorunen_sonuclar() if o.listWidget() is self.liste]
        if not sonuclar:
            return
        simdiki = self.liste.currentItem()
        i = sonuclar.index(simdiki) if simdiki in sonuclar else -1
        yeni = sonuclar[max(0, min(len(sonuclar) - 1, i + adim))]
        self.liste.blockSignals(True)
        self.liste.setCurrentItem(yeni)
        self.liste.blockSignals(False)
        self.liste.scrollToItem(yeni)

    def eventFilter(self, nesne, olay):
        if nesne is self.arama:
            t = olay.type()
            if t == QEvent.ShortcutOverride and olay.key() == Qt.Key_Escape and self.arama.text():
                olay.accept()                      # pencerenin Esc kisayolu (odak modu) yerine arama temizlenir
                return True
            if t == QEvent.KeyPress:
                if olay.key() == Qt.Key_Escape and self.arama.text():
                    self.arama.clear()
                    return True
                if self._araniyor and olay.key() in (Qt.Key_Down, Qt.Key_Up):
                    self._sonuclarda_gez(1 if olay.key() == Qt.Key_Down else -1)
                    return True
        return super().eventFilter(nesne, olay)
