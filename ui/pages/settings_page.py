"""Ayarlar sayfasi: solda kategori sutunu (200 px, arama + kategoriler), sagda secili kategorinin bolumleri.

Bolumler ui/ayar_bolumleri kaydindan gelir; hangi kategoriye dusecekleri ui/ayar_kategorileri esleme tablosundadir
(tanimsiz eklenti bolumu -> "Eklentiler"). Tum bolumler sayfa acilirken kurulur (gizli kategoriler dahil), bu yuzden
tek "Kaydet" butun cekirdek kategorileri birlikte dogrular ve yazar (eski davranis). Aninda uygulanan kategorilerde
(Odak korumasi, Koc, Eklentiler) Kaydet cubugu gosterilmez. Bir bolumun fabrikasi hata verirse sayfa acilir, bolum
yerinde hata metni gorunur.
"""
import logging

from PySide6.QtCore import Qt, QTimer, QEvent, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QLineEdit, QListWidget, QListWidgetItem, QSpinBox,
    QPushButton, QScrollArea, QFrame, QSizePolicy, QStackedWidget, QButtonGroup,
)

from ui import ayar_bolumleri
from ui.duz_metin import duz_etiket, ipucu_ayarla
from ui import ayar_kategorileri as ak
import ui.eklenti_ayarlari  # noqa: F401  (Eklentiler bolumunu kaydeder)
import ui.baslangic_ayarlari  # noqa: F401  (Baslangic bolumunu kaydeder)
import ui.p9_ayarlari  # noqa: F401  (P9: Hedef, Mola ve asim, Oturum, Gun, Kamera, Yatis, Sinav bolumleri)
import ui.seri_ayarlari  # noqa: F401  (koc onerileri Paket B: Seriler bolumu)
import ui.uygulama_ayarlari  # noqa: F401  (Genel > Uygulama: kılavuz + açık kaynak lisansları)
from ui import tokens as _tokens
from ui.tokens import COLORS as _C
from ui.pages.ayarlar_sabitleri import _ICERIK_GENISLIK, _SUTUN_GENISLIK, _VURGU_MS, _ROL, TEMA_NOTU, _QSS  # noqa: F401
from ui.pages.ayarlar_gezinme import AyarlarGezinme
from ui.pages.ayarlar_kayit import AyarlarKayit

_log = logging.getLogger("derstakip.ui.pages.settings_page")


class SettingsPage(AyarlarGezinme, AyarlarKayit, QWidget):
    def __init__(self, services, on_theme_change=None, arayuz_deposu=None):
        """arayuz_deposu: tema seciminin yazildigi QSettings benzeri depo (value/setValue); None -> uygulamanin
        arayuz deposu (ui/arayuz_ayarlari). Testler gecici depo verir."""
        super().__init__()
        self.services = services
        self.on_theme_change = on_theme_change
        self._arayuz_deposu = arayuz_deposu
        self.bolumler = {}               # anahtar -> bolum widget'i
        self.bolum_basliklari = {}       # anahtar -> gorunen baslik (kayit hatasi mesajinda)
        self.bolum_hatalari = {}         # anahtar -> hata metni
        self.bolum_kategorileri = {}     # anahtar -> kategori kimligi
        self.kategori_sayfalari = {}     # kategori kimligi -> QScrollArea
        self.arama_dizini = []           # (etiket, kategori kimligi, widget)
        self.aktif_kategori = None
        self._son_kategori = ak.VARSAYILAN
        self._build()

    # ------------------------------------------------------------------ kurulum
    def _build(self):
        self.setStyleSheet(_QSS)
        dis = QHBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(0)

        # Sol: kategori sutunu
        sutun = QFrame()
        sutun.setObjectName("ayarKategoriSutun")
        sutun.setFixedWidth(_SUTUN_GENISLIK)
        sv = QVBoxLayout(sutun)
        sv.setContentsMargins(12, 20, 12, 12)
        sv.setSpacing(0)
        baslik = QLabel("Ayarlar")
        baslik.setObjectName("ayarSutunBaslik")
        baslik.setContentsMargins(10, 4, 0, 12)
        sv.addWidget(baslik)
        self.arama = QLineEdit()
        self.arama.setObjectName("ayarArama")
        self.arama.setPlaceholderText("Ayarlarda ara")
        self.arama.setClearButtonEnabled(True)
        self.arama.textChanged.connect(self._arama_degisti)
        self.arama.installEventFilter(self)
        sv.addWidget(self.arama)
        sv.addSpacing(8)
        self.kategori_listesi = QListWidget()
        self.kategori_listesi.setObjectName("ayarKategoriler")
        self.kategori_listesi.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.kategori_listesi.setTextElideMode(Qt.ElideRight)
        self.kategori_listesi.itemClicked.connect(self._oge_secildi)
        self.kategori_listesi.itemActivated.connect(self._oge_secildi)
        self.kategori_listesi.currentItemChanged.connect(self._gecerli_degisti)
        sv.addWidget(self.kategori_listesi, 1)
        dis.addWidget(sutun)

        # Sag: kategori icerigi + Kaydet cubugu
        sag = QWidget()
        rv = QVBoxLayout(sag)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        self.yigin = QStackedWidget()
        rv.addWidget(self.yigin, 1)
        self.kaydet_cubugu = QFrame()
        self.kaydet_cubugu.setObjectName("ayarKaydetCubugu")
        self.kaydet_cubugu.setFixedHeight(56)
        alt = QHBoxLayout(self.kaydet_cubugu)
        alt.setContentsMargins(24, 0, 24, 0)
        self.degisiklik_etiketi = QLabel("")
        self.degisiklik_etiketi.setObjectName("ayarDegisiklik")
        alt.addWidget(self.degisiklik_etiketi)
        alt.addStretch(1)
        self.save_btn = QPushButton("Kaydet")
        self.save_btn.setObjectName("primary")
        self.save_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.save_btn.setMinimumWidth(96)
        self.save_btn.clicked.connect(self._save)
        alt.addWidget(self.save_btn)
        rv.addWidget(self.kaydet_cubugu)
        dis.addWidget(sag, 1)

        # Icerik: once cekirdek satirlar, sonra kayitli bolumler kategorilere dagitilir
        parcalar = {k.kimlik: [] for k in ak.KATEGORILER}    # kimlik -> [(baslik|None, widget)]
        tema, hedef = self._cekirdek_kartlari()
        parcalar[ak.CEKIRDEK_SATIR_KATEGORI["tema"]].append((None, tema))
        parcalar[ak.CEKIRDEK_SATIR_KATEGORI["gunluk_hedef"]].append((None, hedef))
        bolumler = sorted(ayar_bolumleri.ayar_bolumleri(),
                          key=lambda b: ak.KATEGORI_ICI_ONCELIK.get(b.anahtar, 1000))   # kararli: sira korunur
        for b in bolumler:
            w = self._bolum_kur(b)
            if w is None:
                continue
            kim = ak.kategori_bul(b.anahtar)
            self.bolum_kategorileri[b.anahtar] = kim
            parcalar[kim].append((b.baslik, self._kart(w)))
            self._dizine_ekle(b.baslik, kim, w)

        for k in ak.KATEGORILER:
            if not parcalar[k.kimlik] and not k.cekirdek:
                continue                                    # bos eklenti kategorisi (or. Koç yuklu degil) gizli
            self.kategori_sayfalari[k.kimlik] = self._kategori_sayfasi(k, parcalar[k.kimlik])
            self.yigin.addWidget(self.kategori_sayfalari[k.kimlik])
        self._kategorileri_listele()
        self._izlenen = self._izlenen_girdiler()
        self._ilk_degerler = self._girdi_degerleri()
        self._ilk_gunluk_hedef = self.goal_spin.value()
        for g in self._izlenen:
            self._degisim_sinyali(g).connect(self._degisiklik_denetle)
        QWidget.setTabOrder(self.kategori_listesi, self.arama)      # acilista odak arama kutusuna dusmesin
        self.kategoriye_git(self._son_kategori)

    def _cekirdek_kartlari(self):
        """Tema (Genel) ve Gunluk hedef (Hedef) satirlari: bolum kaydi olmayan, sayfanin kendi alanlari."""
        from ui.p9_ayarlari import ETIKET_GENISLIK

        def satir(etiket, girdi):
            h = QHBoxLayout()
            h.setSpacing(24)
            lbl = QLabel(etiket)
            lbl.setMinimumWidth(ETIKET_GENISLIK)
            lbl.setStyleSheet("font-size: 13px;")
            h.addWidget(lbl)
            h.addWidget(girdi)
            h.addStretch()
            return h, lbl

        # Tema: Aydinlik / Karanlik. Secim hemen arayuz deposuna yazilir (Kaydet beklemez); uygulama yeniden
        # acilinca gelir (tokenlar acilista okunur).
        self.tema_secici = QWidget()
        self.tema_secici.setObjectName("temaSec")
        self.tema_secici.setAttribute(Qt.WA_StyledBackground, True)
        self.tema_secici.setAccessibleName("Tema")
        sl = QHBoxLayout(self.tema_secici)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self.tema_grubu = QButtonGroup(self.tema_secici)
        self.tema_grubu.setExclusive(True)
        self.tema_dugmeleri = {}
        for kod in _tokens.TEMALAR:
            b = QPushButton(_tokens.TEMA_ADLARI[kod])
            b.setObjectName("temaSecOge")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(f"Tema: {_tokens.TEMA_ADLARI[kod]}")
            self.tema_grubu.addButton(b)
            sl.addWidget(b)
            self.tema_dugmeleri[kod] = b
            b.clicked.connect(lambda _=False, k=kod: self.tema_sec(k))
        kayitli = _tokens.kayitli_tema(self._arayuz_deposu)
        self.tema_dugmeleri[kayitli].setChecked(True)
        self.tema_notu = QLabel(TEMA_NOTU)
        self.tema_notu.setObjectName("temaNotu")
        self.tema_notu.setWordWrap(True)
        self.tema_notu.setVisible(kayitli != _tokens.TEMA)
        tema_kutu = QWidget()
        tv = QVBoxLayout(tema_kutu)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(6)
        tl, lbl_tema = satir("Tema", self.tema_secici)
        tv.addLayout(tl)
        tv.addWidget(self.tema_notu)

        self.goal_spin = QSpinBox()
        self.goal_spin.setRange(0, 1440)
        from core.ayar_gevsetme import istenen_deger      # ertelenmis gevsetme varsa istenen deger gorunur
        self.goal_spin.setValue(int(istenen_deger(self.services.settings, "work.daily_goal_minutes", 240)))
        self.goal_spin.setFixedWidth(180)
        hedef_kutu = QWidget()
        gl, lbl_hedef = satir("Günlük hedef (dk)", self.goal_spin)
        hedef_kutu.setLayout(gl)
        gl.setContentsMargins(0, 0, 0, 0)
        # Aciklama paragrafi yerine ipucu (minimal); metin korunur
        self.goal_aciklama = QLabel("Uyarlanır modda hedef son günlerden hesaplanır.")
        self.goal_aciklama.setVisible(False)
        for w in (lbl_hedef, self.goal_spin):
            ipucu_ayarla(w, self.goal_aciklama.text())
        self.arama_dizini.append(("Tema", ak.CEKIRDEK_SATIR_KATEGORI["tema"], lbl_tema))
        self.arama_dizini.append(("Günlük hedef (dk)", ak.CEKIRDEK_SATIR_KATEGORI["gunluk_hedef"], lbl_hedef))
        return self._kart(tema_kutu), self._kart(hedef_kutu)

    def secili_tema(self):
        """Tema secicide isaretli tema ("acik" | "koyu")."""
        return next((k for k, b in self.tema_dugmeleri.items() if b.isChecked()), _tokens.VARSAYILAN_TEMA)

    def tema_sec(self, kod):
        """Temayi secer ve hemen kaydeder (yalniz arayuz deposu: gorunum/tema; zamanlayici, engel, esitleme ve
        guvenlik ayarlarina dokunmaz). Etkin temadan farkliysa yeniden acilis notu gorunur."""
        kod = _tokens.tema_normalle(kod)
        self.tema_dugmeleri[kod].setChecked(True)
        try:
            _tokens.tema_kaydet(kod, self._arayuz_deposu)
        except Exception as e:
            _log.warning(f"[Ayarlar] tema kaydedilemedi: {e}")
            self.tema_notu.setText("Tema şu an kaydedilemedi; biraz sonra yeniden deneyebilirsin.")
            self.tema_notu.setVisible(True)
            return False
        self.tema_notu.setText(TEMA_NOTU)
        self.tema_notu.setVisible(kod != _tokens.TEMA)
        return True

    def _bolum_kur(self, b):
        try:
            w = b.fabrika(self.services)
        except Exception as e:
            metin = f"{type(e).__name__}: {e}"
            self.bolum_hatalari[b.anahtar] = metin
            _log.warning(f"[Ayarlar] '{b.anahtar}' bolumu kurulamadi: {metin}")
            # ham istisna metni yalniz kayda ve bolum_hatalari'na; kullaniciya sakin, duz metin
            w = duz_etiket("Bu bölüm açılamadı. Ayrıntı kayıt dosyasında (kayitlar/carbon.log).", sar=True)
            w.setStyleSheet(f"color: {_C['danger']};")
            return w
        if w is not None:
            self.bolumler[b.anahtar] = w
            self.bolum_basliklari[b.anahtar] = b.baslik
        return w

    @staticmethod
    def _kart(w):
        grup = QFrame()                                      # yumusak koseli grup karti (stil: theme.py #ayarGrup)
        grup.setObjectName("ayarGrup")
        gl = QVBoxLayout(grup)
        gl.setContentsMargins(16, 12, 16, 12)
        gl.addWidget(w)
        return grup

    def _kategori_sayfasi(self, k, parcalar):
        kaydirma = QScrollArea()
        kaydirma.setWidgetResizable(True)
        kaydirma.setFrameShape(QFrame.NoFrame)
        kaydirma.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        icerik = QWidget()
        kaydirma.setWidget(icerik)
        sutun = QHBoxLayout(icerik)
        sutun.setContentsMargins(24, 20, 24, 24)
        govde = QWidget()
        govde.setMaximumWidth(_ICERIK_GENISLIK)
        sutun.addWidget(govde, 100)
        sutun.addStretch(1)
        v = QVBoxLayout(govde)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        baslik = QLabel(k.ad)
        baslik.setObjectName("ayarKategoriBaslik")
        v.addWidget(baslik)
        v.addSpacing(4)
        basliklilar = [p for p in parcalar if p[0]]
        ilk = True
        for bolum_basligi, kart in parcalar:
            if bolum_basligi and len(basliklilar) > 1:       # birden cok bolum varsa bolum basligi
                if not ilk:
                    v.addSpacing(12)                         # bolumler arasi 24 (12 + aralik)
                b = QLabel(bolum_basligi)
                b.setObjectName("ayarBolumBasligi")
                v.addWidget(b)
            v.addWidget(kart)
            ilk = False
        v.addStretch()
        return kaydirma

    def _dizine_ekle(self, bolum_basligi, kim, w):
        """Arama dizini: bolum basligi + bolumdeki ayar etiketleri (AlanBolumu tanimlari, onay kutulari, kisa
        sabit etiketler). Sayi iceren ya da uzun/kayan metinler (durum satirlari) dizine girmez."""
        self.arama_dizini.append((bolum_basligi, kim, w))
        gorulen = {bolum_basligi.casefold()}
        tanimlar = getattr(w, "tanimlar", None)
        etiketler = {a.etiket for a in tanimlar.values()} if isinstance(tanimlar, dict) else None
        for c in w.findChildren(QWidget):
            if isinstance(c, QCheckBox):
                metin = c.text()
            elif isinstance(c, QLabel) and not c.wordWrap():
                metin = c.text()
                if etiketler is not None and metin not in etiketler:
                    continue
            else:
                continue
            metin = (metin or "").strip()
            if (not metin or len(metin) > 48 or "<" in metin or any(ch.isdigit() for ch in metin)
                    and (etiketler is None or metin not in etiketler)):
                continue
            if metin.casefold() in gorulen:
                continue
            gorulen.add(metin.casefold())
            self.arama_dizini.append((metin, kim, c))

    # ------------------------------------------------------------------ kategori sutunu
    def _kategorileri_listele(self):
        liste = self.kategori_listesi
        liste.blockSignals(True)
        liste.clear()
        for k in ak.KATEGORILER:
            if k.kimlik not in self.kategori_sayfalari:
                continue
            if k.ayrac_once and liste.count():
                self._ayrac_ekle()
            oge = QListWidgetItem(k.ad)
            oge.setData(_ROL, ("kategori", k.kimlik))
            oge.setSizeHint(QSize(0, 38))                # prototip .setcats satiri: 38 px
            liste.addItem(oge)
            if k.kimlik == self.aktif_kategori:
                liste.setCurrentItem(oge)
        liste.blockSignals(False)

    def _ayrac_ekle(self):
        oge = QListWidgetItem()
        oge.setFlags(Qt.NoItemFlags)
        oge.setSizeHint(QSize(0, 17))
        self.kategori_listesi.addItem(oge)
        kap = QWidget()
        kap.setObjectName("ayarAyracKap")
        h = QVBoxLayout(kap)
        h.setContentsMargins(10, 8, 10, 8)
        cizgi = QFrame()
        cizgi.setObjectName("ayarAyrac")
        cizgi.setFixedHeight(1)
        h.addWidget(cizgi)
        self.kategori_listesi.setItemWidget(oge, kap)

    def showEvent(self, olay):
        super().showEvent(olay)
        if self.degisiklik_sayisi() == 0:                     # baska ekranda degisen deger (or. serit) bayat gorunmesin
            self._formu_tazele()
        if self.arama.hasFocus() and not self.arama.text():   # sayfa acilinca odak arama kutusunda kalmasin
            self.kategori_listesi.setFocus(Qt.OtherFocusReason)

    def eventFilter(self, nesne, olay):
        if (nesne is self.arama and olay.type() == QEvent.ShortcutOverride and olay.key() == Qt.Key_Escape
                and self.arama.text()):
            olay.accept()                                     # pencerenin Esc kisayolu yerine arama temizlenir
            return True
        if nesne is self.arama and olay.type() == QEvent.KeyPress:
            tus = olay.key()
            liste = self.kategori_listesi
            if tus == Qt.Key_Escape and self.arama.text():
                self.arama.clear()
                return True
            if self.arama.text() and tus in (Qt.Key_Down, Qt.Key_Up):
                adim = 1 if tus == Qt.Key_Down else -1
                i = liste.currentRow() + adim
                while 0 <= i < liste.count():
                    if liste.item(i).flags() & Qt.ItemIsEnabled:
                        liste.setCurrentRow(i)
                        break
                    i += adim
                return True
            if self.arama.text() and tus in (Qt.Key_Return, Qt.Key_Enter):
                self._oge_secildi(liste.currentItem())
                return True
        return super().eventFilter(nesne, olay)
