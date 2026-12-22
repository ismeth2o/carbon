"""Ayarlar sayfasinda gezinme ve arama: bolume / kategoriye gitme, arama sonuclari, vurgulama (mixin)."""
from html import escape

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QListWidgetItem

from core.metin_anahtari import arama_anahtari
from ui.duz_metin import ipucu_ayarla
from ui import ayar_kategorileri as ak
from ui.tokens import COLORS as _C
from ui.pages.ayarlar_sabitleri import _ROL, _VURGU_MS


class AyarlarGezinme:
    """SettingsPage karisimi: gezinme ve arama; durum SettingsPage'dedir."""

    def bolume_git(self, anahtar):
        """Bolumun kategorisini acar ve bolume kaydirir (or. site engeli rozetinden). Donus: bulundu mu."""
        kim = self.bolum_kategorileri.get(anahtar)
        if kim is None or not self.kategoriye_git(kim):
            return False
        hedef = self.bolumler.get(anahtar)
        sayfa = self.kategori_sayfalari[kim]
        if hedef is not None:
            QTimer.singleShot(0, lambda: self._gorunur_yap(sayfa, hedef))
        return True

    @staticmethod
    def _gorunur_yap(sayfa, hedef):
        try:
            sayfa.ensureWidgetVisible(hedef, 0, 48)
        except RuntimeError:                                  # widget bu arada silindiyse
            pass

    def kategoriye_git(self, ad):
        """Kategori kimligi ya da gorunen adiyla kategoriyi ac. Bilinmeyen/bos kategori -> False."""
        k = ak.kategori(ad)
        if k is None or k.kimlik not in self.kategori_sayfalari:
            return False
        self.aktif_kategori = self._son_kategori = k.kimlik
        self.yigin.setCurrentWidget(self.kategori_sayfalari[k.kimlik])
        self._cubugu_guncelle()
        if not self.arama.text():
            liste = self.kategori_listesi
            for i in range(liste.count()):
                if liste.item(i).data(_ROL) == ("kategori", k.kimlik):
                    liste.blockSignals(True)
                    liste.setCurrentRow(i)
                    liste.blockSignals(False)
                    break
        return True

    def _gecerli_degisti(self, oge, _onceki=None):
        if oge is not None and not self.arama.text():
            veri = oge.data(_ROL)
            if veri and veri[0] == "kategori":
                self.kategoriye_git(veri[1])

    def _oge_secildi(self, oge):
        veri = oge.data(_ROL) if oge is not None else None
        if not veri:
            return
        if veri[0] == "kategori":
            self.kategoriye_git(veri[1])
        elif veri[0] == "sonuc":
            self._sonuca_git(veri[1], self.arama_dizini[veri[2]][2])

    # ------------------------------------------------------------------ arama
    def ara(self, metin):
        """Etiketi metni iceren (buyuk/kucuk harf duyarsiz) dizin kayitlari: [(etiket, kategori kimligi, widget)]."""
        aranan = arama_anahtari(metin).strip()
        if not aranan:
            return []
        return [kayit for kayit in self.arama_dizini if aranan in arama_anahtari(kayit[0])]

    def _arama_degisti(self, metin):
        if not metin.strip():
            self._kategorileri_listele()
            return
        liste = self.kategori_listesi
        liste.blockSignals(True)
        liste.clear()
        aranan = arama_anahtari(metin).strip()
        ilk = None
        for i, (etiket, kim, _w) in enumerate(self.arama_dizini):
            if aranan not in arama_anahtari(etiket):
                continue
            oge = QListWidgetItem()
            oge.setData(_ROL, ("sonuc", kim, i))
            ipucu_ayarla(oge, etiket)
            oge.setSizeHint(QSize(0, 46))
            liste.addItem(oge)
            liste.setItemWidget(oge, self._sonuc_widget(etiket, ak.kategori(kim).ad, aranan))
            ilk = ilk or oge
        if ilk is None:
            oge = QListWidgetItem()
            oge.setFlags(Qt.NoItemFlags)
            oge.setSizeHint(QSize(0, 32))
            liste.addItem(oge)
            yok = QLabel("Sonuç yok")
            yok.setObjectName("ayarSonucYok")
            yok.setContentsMargins(10, 0, 0, 0)
            liste.setItemWidget(oge, yok)
        else:
            liste.setCurrentItem(ilk)
        liste.blockSignals(False)

    @staticmethod
    def _sonuc_widget(etiket, kategori_adi, aranan):
        w = QWidget()
        w.setObjectName("ayarSonuc")
        w.setAttribute(Qt.WA_TransparentForMouseEvents)
        v = QVBoxLayout(w)
        v.setContentsMargins(10, 4, 10, 4)
        v.setSpacing(0)
        bas = arama_anahtari(etiket).find(aranan)
        if bas >= 0:
            son = bas + len(aranan)
            zengin = (escape(etiket[:bas]) + "<span style='font-weight:600'>" + escape(etiket[bas:son])
                      + "</span>" + escape(etiket[son:]))
        else:
            zengin = escape(etiket)
        ad = QLabel(zengin)
        ad.setObjectName("ayarSonucAd")
        ad.setTextFormat(Qt.RichText)
        kat = QLabel(kategori_adi)
        kat.setObjectName("ayarSonucKat")
        v.addWidget(ad)
        v.addWidget(kat)
        return w

    def _sonuca_git(self, kim, hedef):
        """Sonuctan kategoriye git, satiri gorunur yap ve ~1,5 sn bg_hover zeminle vurgula; arama temizlenir."""
        self.arama.blockSignals(True)
        self.arama.clear()
        self.arama.blockSignals(False)
        self._kategorileri_listele()
        self.kategoriye_git(kim)
        sayfa = self.kategori_sayfalari.get(kim)
        if hedef is not None and hedef in self.bolumler.values() and hedef.parentWidget() is not None:
            hedef = hedef.parentWidget()                      # bolum basligi sonucu: bolumun karti
        if sayfa is not None and hedef is not None:
            sayfa.ensureWidgetVisible(hedef, 0, 48)
            self._vurgula(hedef)

    @staticmethod
    def _vurgula(w):
        """Yalniz hedef widget'i (cocuklari degil) ~1,5 sn bg_hover zeminle vurgular: ozellik secicisi kullanilir."""
        eski = w.styleSheet()
        sinif = w.metaObject().className()
        kural = f"background: {_C['bg_hover']}; border-radius: 6px;"
        if "{" in eski:
            yeni = f'{eski}\n{sinif}[ayarVurgu="true"] {{ {kural} }}'
        else:                                                 # secicisiz eski stil yalniz bu widget'a aitti
            yeni = f'{sinif}[ayarVurgu="true"] {{ {eski} {kural} }}'
        w.setProperty("ayarVurgu", True)
        w.setStyleSheet(yeni)

        def geri():
            try:
                w.setProperty("ayarVurgu", False)
                w.setStyleSheet(eski)
            except RuntimeError:                              # widget bu arada silindiyse
                pass
        QTimer.singleShot(_VURGU_MS, geri)
