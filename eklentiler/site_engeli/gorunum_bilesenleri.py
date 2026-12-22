"""Site engeli ayar bolumunun bilesenleri (gorunum'den ayrildi): cihaz dugmeleri, hazir grup kutucuklari, site ve
grup satirlari, cihaz karti."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QFontMetrics, QIcon, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QToolButton, QVBoxLayout,
    QWidget,
)

from ui.tokens import COLORS as C, DURUM_ASIM, DURUM_CALISMA
from ui.tokens import SIZES as Z, SPACING as S
from ui.duz_metin import ipucu_ayarla, ipucu_metni
from . import alanlar as al

from .gorunum_ortak import (
    BEKLEYEN, SILINDI, KUR_IPUCU, GRUP_SITE_YOK, GRUP_SITE_SEC, CIHAZ_ADI, CIHAZ_KISA, _CIHAZ_SIMGE, pixmap,
    harf_tonu, hedef_ozeti, _etiket, _simge_etiketi, _yeniden_cilala,
)

class CihazDugmesi(QToolButton):
    """Spec-I 0.4: aç/kapa cihaz dugmesi (simge + kisa etiket). `istendi(cihaz, acik)` yalniz kullanici tiklayinca."""

    def __init__(self, cihaz, site_adi, istendi, parent=None):
        super().__init__(parent)
        self.cihaz = cihaz
        self._istendi = istendi
        self._bekliyor = False
        self.setObjectName("cihazDugmesi")
        self.setCheckable(True)
        self.setText(CIHAZ_KISA[cihaz])
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setFixedHeight(Z["button_height_sm"])
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{site_adi}: {CIHAZ_ADI[cihaz]}")
        self._simge_kur()
        self.clicked.connect(lambda acik: self._istendi(self.cihaz, acik))

    def _simge_kur(self):
        s = _CIHAZ_SIMGE[self.cihaz]
        ikon = QIcon()
        bos = C["text_muted"]
        ikon.addPixmap(pixmap(s, 16, bos), QIcon.Normal, QIcon.Off)
        ikon.addPixmap(pixmap(s, 16, bos if self._bekliyor else C["text_primary"]), QIcon.Normal, QIcon.On)
        ikon.addPixmap(pixmap(s, 16, C["disabled_text"]), QIcon.Disabled, QIcon.Off)
        ikon.addPixmap(pixmap(s, 16, C["disabled_text"]), QIcon.Disabled, QIcon.On)
        self.setIcon(ikon)
        self.setIconSize(QSize(16, 16))

    def ayarla(self, acik, bekliyor):
        self.blockSignals(True)
        self.setChecked(bool(acik))
        self.blockSignals(False)
        if bekliyor != self._bekliyor:
            self._bekliyor = bekliyor
            self.setProperty("bekliyor", "1" if bekliyor else "0")
            self._simge_kur()
            _yeniden_cilala(self)
        ad = CIHAZ_ADI[self.cihaz]
        if bekliyor:
            self.setToolTip(BEKLEYEN)
        elif acik:
            self.setToolTip(ipucu_metni(f"{ad}da engelli"))
        else:
            self.setToolTip(ipucu_metni(f"{ad}da engel yok"))

    @property
    def bekliyor(self):
        return self._bekliyor


class _CihazSatiri(QWidget):
    def __init__(self, site_adi, istendi, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["xxs"])
        self.dugmeler = {c: CihazDugmesi(c, site_adi, istendi) for c in ("telefon", "pc")}
        for d in self.dugmeler.values():
            h.addWidget(d)
        h.addStretch(1)

    def ayarla(self, s):
        for c, d in self.dugmeler.items():
            d.ayarla(s.get(c), bool(s.get("bekleyen", {}).get(c)))


class _BekleyenNot(QWidget):
    """saat 12 px + "Ders bitince gecerli olacak" (12 px text_secondary)."""

    def __init__(self, sar=True, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["xxs"])
        h.addWidget(_simge_etiketi("saat", 12, C["text_secondary"]), 0, Qt.AlignTop)
        self.lbl = _etiket(BEKLEYEN)
        self.lbl.setWordWrap(sar)
        h.addWidget(self.lbl, 1)

    def metin(self, silindi):
        self.lbl.setText(SILINDI if silindi else BEKLEYEN)


class GrupKutucugu(QFrame):
    """Hazir grup kutucugu (spec-I 1.3 + ekler: adres sayisi/hedef ozeti satiri, renkli harf karosu)."""

    def __init__(self, s, istendi, parent=None):
        super().__init__(parent)
        self.setObjectName("ayarGrup")
        self.kimlik = s["kimlik"]
        v = QVBoxLayout(self)
        # yanlar 10 (spec 12): etiketli iki cihaz dugmesi 640 sutunda 4 kutucuga sigsin
        v.setContentsMargins(10, S["sm"], 10, S["sm"])
        v.setSpacing(S["sm"])
        ust = QHBoxLayout()
        ust.setSpacing(S["xs"])
        self.harf = _etiket(ad="siteHarf")
        self.harf.setFixedSize(24, 24)
        self.harf.setAlignment(Qt.AlignCenter)
        ust.addWidget(self.harf)
        self.lbl_ad = _etiket(ad="siteAd")
        self.lbl_ad.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        ust.addWidget(self.lbl_ad, 1)
        bas = QVBoxLayout()                          # harf + ad, altinda tam genislikte "n adres · hedef" satiri
        bas.setSpacing(S["xxs"])
        bas.addLayout(ust)
        self.lbl_ozet = _etiket()
        self.lbl_ozet.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bas.addWidget(self.lbl_ozet)
        v.addLayout(bas)
        self.cihazlar = _CihazSatiri(s["ad"], lambda c, a: istendi(self.kimlik, c, a))
        v.addWidget(self.cihazlar)
        self.not_ = _BekleyenNot()
        v.addWidget(self.not_)
        v.addStretch(1)                              # satirdaki komsu kutucuk uzarsa icerik ustte kalir
        self.ayarla(s)

    def ayarla(self, s):
        self._ad = s["ad"]
        silindi = bool(s.get("silindi"))
        pasif = silindi or not (s.get("pc") or s.get("telefon"))
        self.harf.setText(s.get("harf") or s["ad"][:1])
        self.harf.setProperty("pasif", "1" if pasif else "0")
        self.harf.setStyleSheet(f"background: {C['fill'] if pasif else harf_tonu(self.kimlik)};")
        self.lbl_ad.setProperty("pasif", "1" if pasif else "0")
        _yeniden_cilala(self.lbl_ad)
        _yeniden_cilala(self.harf)
        alanlar = list(s.get("alanlar") or [])
        self.ozet_metni = f"{len(alanlar)} adres · {hedef_ozeti(s.get('telefon'), s.get('pc'))}"
        kapsam = al.pc_kapsam_notu(alanlar)
        self.setToolTip(ipucu_metni("\n".join([s["ad"], *alanlar] + ([kapsam] if kapsam else []))))
        self.cihazlar.ayarla(s)
        self.cihazlar.setEnabled(not silindi)
        self.not_.metin(silindi)
        self.not_.setVisible(silindi or any((s.get("bekleyen") or {}).values()))
        self._adi_sigdir()

    def _adi_sigdir(self):
        for lbl, metin in ((self.lbl_ad, self._ad), (self.lbl_ozet, self.ozet_metni)):
            lbl.setText(QFontMetrics(lbl.font()).elidedText(metin, Qt.ElideRight, max(lbl.width(), 40)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._adi_sigdir()


class SiteSatiri(QWidget):
    """Eklenen site satiri: kure · ad + alan adlari (ya da bekleyen not) · cihaz dugmeleri · sil."""

    def __init__(self, s, istendi, sil, parent=None):
        super().__init__(parent)
        self.kimlik = s["kimlik"]
        self.setMinimumHeight(48)
        h = QHBoxLayout(self)
        h.setContentsMargins(S["md"], S["xs"], S["md"], S["xs"])
        h.setSpacing(S["sm"])
        h.addWidget(_simge_etiketi("kure", 16, C["text_secondary"]))
        metin = QVBoxLayout()
        metin.setSpacing(0)
        self.lbl_ad = _etiket(ad="siteSatirAd")
        self.lbl_alanlar = _etiket()
        self.silindi = False
        self.lbl_alanlar.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.not_ = _BekleyenNot(sar=False)
        metin.addWidget(self.lbl_ad)
        metin.addWidget(self.lbl_alanlar)
        metin.addWidget(self.not_)
        h.addLayout(metin, 1)
        self.cihazlar = _CihazSatiri(s["ad"], lambda c, a: istendi(self.kimlik, c, a))
        self.cihazlar.layout().takeAt(self.cihazlar.layout().count() - 1)    # satirda sona yaslanir
        h.addWidget(self.cihazlar)
        self.btn_sil = QToolButton()
        self.btn_sil.setObjectName("siteSil")
        self.btn_sil.setFixedSize(Z["button_height_sm"], Z["button_height_sm"])
        ikon = QIcon(pixmap("cop", 16, C["text_secondary"]))
        ikon.addPixmap(pixmap("cop", 16, C["text_primary"]), QIcon.Active)
        ikon.addPixmap(pixmap("cop", 16, C["disabled_text"]), QIcon.Disabled)
        self.btn_sil.setIcon(ikon)
        self.btn_sil.setToolTip("Listeden kaldır")
        self.btn_sil.setAccessibleName(f"{s['ad']}: listeden kaldır")
        self.btn_sil.setCursor(Qt.PointingHandCursor)
        self.btn_sil.clicked.connect(lambda: sil(self.kimlik))
        h.addWidget(self.btn_sil)
        self.ayarla(s)

    def ayarla(self, s):
        self.lbl_ad.setText(s["ad"])
        alanlar = list(s.get("alanlar") or [])
        self._alanlar = ", ".join(alanlar)
        kapsam = al.pc_kapsam_notu(alanlar)          # PC'de hangi adlar engellenir (telefon tum alt alanlari)
        self.setToolTip(ipucu_metni("\n".join(alanlar + ([kapsam] if kapsam else []))))
        self.silindi = bool(s.get("silindi"))        # ders sirasinda silindi: soluk, ders bitince kalkar
        self.lbl_ad.setProperty("pasif", "1" if self.silindi else "0")
        _yeniden_cilala(self.lbl_ad)
        bekliyor = self.silindi or any((s.get("bekleyen") or {}).values())
        self.lbl_alanlar.setVisible(not bekliyor)
        self.not_.metin(self.silindi)
        self.not_.setVisible(bekliyor)
        self.cihazlar.ayarla(s)
        self.cihazlar.setEnabled(not self.silindi)
        self.btn_sil.setVisible(not self.silindi)
        self._sigdir()

    def _sigdir(self):
        w = max(self.lbl_alanlar.width(), 40)
        self.lbl_alanlar.setText(QFontMetrics(self.lbl_alanlar.font()).elidedText(self._alanlar, Qt.ElideRight, w))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._sigdir()


def grup_ozeti(g):
    """Grup satirinin ikinci satiri: "3 site · Telefon + PC" | "3 site · 2'si engelli" | "Site yok"."""
    n = g.get("sayi", 0)
    if not n:
        return GRUP_SITE_YOK
    k = g.get("engelli_sayi", 0)
    if g.get("aktif") and not (g.get("pc") or g.get("telefon")):
        return f"{n} site · farklı cihazlar"      # hepsi engelli ama ortak cihaz yok (biri telefon, biri PC)
    if k and k < n:
        return f"{n} site · {k}'{_iyelik(k)} engelli"
    if g.get("aktif"):
        return f"{n} site · {hedef_ozeti(g.get('telefon'), g.get('pc'))}"
    return f"{n} site · Engel yok"


def _iyelik(n):
    """2'si, 3'ü, 4'ü, 6'sı, 10'u ... (son okunan sayinin ünlüsü)."""
    son = {0: "u", 1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
    if n % 10:
        return son[n % 10]
    return {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}.get((n // 10) % 10, "ü")


class GrupEngelDugmesi(QToolButton):
    """Grup satirindaki tek dokunus: tum sitelerin engeli (cihaz dugmesi stilinde, kalkan + kisa metin)."""

    def __init__(self, grup_adi, istendi, parent=None):
        super().__init__(parent)
        self.setObjectName("cihazDugmesi")
        self.setCheckable(True)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setFixedHeight(Z["button_height_sm"])
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{grup_adi}: tüm sitelerin engeli")
        ikon = QIcon()
        ikon.addPixmap(pixmap("kalkan", 16, C["text_muted"]), QIcon.Normal, QIcon.Off)
        ikon.addPixmap(pixmap("kalkan", 16, C["text_primary"]), QIcon.Normal, QIcon.On)
        ikon.addPixmap(pixmap("kalkan", 16, C["disabled_text"]), QIcon.Disabled, QIcon.Off)
        ikon.addPixmap(pixmap("kalkan", 16, C["disabled_text"]), QIcon.Disabled, QIcon.On)
        self.setIcon(ikon)
        self.setIconSize(QSize(16, 16))
        self.clicked.connect(lambda acik: istendi(acik))

    def ayarla(self, g):
        aktif = bool(g.get("aktif"))
        self.blockSignals(True)
        self.setChecked(aktif)
        self.blockSignals(False)
        self.setText("Engelli" if aktif else "Engel yok")
        self.setToolTip("Tüm sitelerde engeli kaldır" if aktif else "Gruptaki tüm siteleri engelle")
        self.setEnabled(bool(g.get("sayi")))


class GrupSatiri(QWidget):
    """Kullanici grubu: harf · ad + ozet · [Engelli] [Telefon][PC] · Düzenle · sil; altinda acilir duzenleme alani
    (ad, uye siteler + Çıkar, siteyi gruba ekle). Tum eylemler `bolum` (SiteAyarBolumu) uzerinden sunucuya gider."""

    def __init__(self, g, bolum, parent=None):
        super().__init__(parent)
        self.kimlik = g["kimlik"]
        self.bolum = bolum
        self._g = g
        self._secenekler = None
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)
        ust = QWidget()
        ust.setMinimumHeight(48)
        h = QHBoxLayout(ust)
        h.setContentsMargins(S["md"], S["xs"], S["md"], S["xs"])
        h.setSpacing(S["sm"])
        self.harf = _etiket(ad="siteHarf")
        self.harf.setFixedSize(24, 24)
        self.harf.setAlignment(Qt.AlignCenter)
        h.addWidget(self.harf)
        metin = QVBoxLayout()
        metin.setSpacing(0)
        self.lbl_ad = _etiket(ad="siteSatirAd")
        self.lbl_ad.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_ozet = _etiket()
        self.lbl_ozet.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.not_ = _BekleyenNot(sar=False)
        metin.addWidget(self.lbl_ad)
        metin.addWidget(self.lbl_ozet)
        metin.addWidget(self.not_)
        h.addLayout(metin, 1)
        self.btn_engel = GrupEngelDugmesi(g["ad"], lambda a: bolum._grup_engel(self.kimlik, a))
        h.addWidget(self.btn_engel)
        self.cihazlar = _CihazSatiri(g["ad"], lambda c, a: bolum._grup_cihaz(self.kimlik, c, a))
        self.cihazlar.layout().takeAt(self.cihazlar.layout().count() - 1)
        h.addWidget(self.cihazlar)
        self.btn_duzenle = QPushButton("Düzenle")
        self.btn_duzenle.setObjectName("siteKucuk")
        self.btn_duzenle.setCheckable(True)
        self.btn_duzenle.setAccessibleName(f"{g['ad']}: düzenle")
        self.btn_duzenle.toggled.connect(self._duzen_ac)
        h.addWidget(self.btn_duzenle)
        self.btn_sil = QToolButton()
        self.btn_sil.setObjectName("siteSil")
        self.btn_sil.setFixedSize(Z["button_height_sm"], Z["button_height_sm"])
        ikon = QIcon(pixmap("cop", 16, C["text_secondary"]))
        ikon.addPixmap(pixmap("cop", 16, C["text_primary"]), QIcon.Active)
        ikon.addPixmap(pixmap("cop", 16, C["disabled_text"]), QIcon.Disabled)
        self.btn_sil.setIcon(ikon)
        self.btn_sil.setToolTip("Grubu sil, siteler listede kalır")
        self.btn_sil.setAccessibleName(f"{g['ad']}: grubu sil")
        self.btn_sil.setCursor(Qt.PointingHandCursor)
        self.btn_sil.clicked.connect(lambda: bolum._grup_sil(self.kimlik))
        h.addWidget(self.btn_sil)
        kok.addWidget(ust)

        # acilir duzenleme alani
        self.duzen = QWidget()
        self.duzen.setObjectName("grupDuzen")
        self.duzen.setAttribute(Qt.WA_StyledBackground, True)
        dv = QVBoxLayout(self.duzen)
        dv.setContentsMargins(S["md"] + 24 + S["sm"], S["xs"], S["md"], S["sm"])
        dv.setSpacing(S["xs"])
        ad_satiri = QHBoxLayout()
        ad_satiri.setSpacing(S["xs"])
        self.txt_ad = QLineEdit()
        self.txt_ad.setObjectName("grupAdGirdi")
        self.txt_ad.setMaxLength(40)
        self.txt_ad.setAccessibleName("Grup adı")
        self.txt_ad.returnPressed.connect(self._adi_kaydet)
        self.txt_ad.textEdited.connect(lambda _t: self.hata(""))
        self.btn_ad = QPushButton("Adı kaydet")
        self.btn_ad.setObjectName("siteKucuk")
        self.btn_ad.clicked.connect(self._adi_kaydet)
        ad_satiri.addWidget(self.txt_ad, 1)
        ad_satiri.addWidget(self.btn_ad)
        dv.addLayout(ad_satiri)
        self.uye_kutusu = QVBoxLayout()
        self.uye_kutusu.setSpacing(2)
        dv.addLayout(self.uye_kutusu)
        ekle = QHBoxLayout()
        ekle.setSpacing(S["xs"])
        self.cmb_site = QComboBox()
        self.cmb_site.setObjectName("grupSiteSec")
        self.cmb_site.setAccessibleName("Gruba eklenecek site")
        self.btn_uye_ekle = QPushButton("Ekle")
        self.btn_uye_ekle.setObjectName("siteKucuk")
        self.btn_uye_ekle.clicked.connect(self._uye_ekle)
        ekle.addWidget(self.cmb_site, 1)
        ekle.addWidget(self.btn_uye_ekle)
        dv.addLayout(ekle)
        self.lbl_hata = _etiket(ad="siteHata")
        self.lbl_hata.setWordWrap(True)
        self.lbl_hata.hide()
        dv.addWidget(self.lbl_hata)
        self.duzen.hide()
        kok.addWidget(self.duzen)
        self.ayarla(g, [])

    # ---- gorunum
    def ayarla(self, g, secenekler):
        """g: sunucu.gruplar() ogesi; secenekler: [(site kimligi, gorunen ad)] gruba eklenebilecek siteler."""
        self._g = g
        bos = not g.get("sayi")
        pasif = bos or not g.get("engelli_sayi")
        self.harf.setText(g.get("harf") or g["ad"][:1])
        self.harf.setProperty("pasif", "1" if pasif else "0")
        self.harf.setStyleSheet(f"background: {C['fill'] if pasif else C['bg_selected']};")
        self.lbl_ad.setProperty("pasif", "1" if pasif else "0")
        _yeniden_cilala(self.harf)
        _yeniden_cilala(self.lbl_ad)
        self._ozet = grup_ozeti(g)
        bekliyor = any((g.get("bekleyen") or {}).values())
        self.lbl_ozet.setVisible(not bekliyor)
        self.not_.metin(False)
        self.not_.setVisible(bekliyor)
        self.setToolTip(ipucu_metni("\n".join([g["ad"], *g.get("adlar", [])])))
        self.btn_engel.ayarla(g)
        self.cihazlar.ayarla(g)
        self.cihazlar.setEnabled(not bos)
        self._uyeleri_kur(g)
        if secenekler != self._secenekler:
            self._secenekler = list(secenekler)
            self.cmb_site.clear()
            self.cmb_site.addItem(GRUP_SITE_SEC, None)
            for k, ad in secenekler:
                self.cmb_site.addItem(ad, k)
        self.cmb_site.setEnabled(bool(secenekler))
        self.btn_uye_ekle.setEnabled(bool(secenekler))
        if not self.txt_ad.hasFocus():
            self.txt_ad.setText(g["ad"])
        self._sigdir()

    def _uyeleri_kur(self, g):
        anahtar = list(zip(g.get("siteler", []), g.get("adlar", [])))
        if anahtar == getattr(self, "_uye_anahtar", None):
            return
        self._uye_anahtar = anahtar
        while self.uye_kutusu.count():
            w = self.uye_kutusu.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        if not anahtar:
            self.uye_kutusu.addWidget(_etiket("Bu grupta henüz site yok."))
        for k, ad in anahtar:
            satir = QWidget()
            sh = QHBoxLayout(satir)
            sh.setContentsMargins(0, 0, 0, 0)
            sh.setSpacing(S["xs"])
            sh.addWidget(_simge_etiketi("kure", 16, C["text_secondary"]))
            sh.addWidget(_etiket(ad, "siteSatirAd"), 1)
            b = QPushButton("Çıkar")
            b.setObjectName("siteKucuk")
            b.setAccessibleName(f"{ad}: gruptan çıkar")
            b.setToolTip("Gruptan çıkar, site listede kalır")
            b.clicked.connect(lambda _c=False, s=k: self.bolum._gruptan_cikar(s))
            sh.addWidget(b)
            self.uye_kutusu.addWidget(satir)

    def _sigdir(self):
        for lbl, metin in ((self.lbl_ad, self._g["ad"]), (self.lbl_ozet, self._ozet)):
            lbl.setText(QFontMetrics(lbl.font()).elidedText(metin, Qt.ElideRight, max(lbl.width(), 40)))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._sigdir()

    @property
    def acik(self):
        return self.btn_duzenle.isChecked()

    def duzen_ac(self, acik=True):
        self.btn_duzenle.setChecked(acik)

    def _duzen_ac(self, acik):
        self.duzen.setVisible(acik)
        self.btn_duzenle.setText("Bitti" if acik else "Düzenle")
        if not acik:
            self.hata("")
            self.txt_ad.setText(self._g["ad"])

    def hata(self, metin):
        self.lbl_hata.setText(metin or "")
        self.lbl_hata.setVisible(bool(metin))

    # ---- eylemler
    def _adi_kaydet(self):
        self.bolum._grup_adlandir(self.kimlik, self.txt_ad.text())

    def _uye_ekle(self):
        site = self.cmb_site.currentData()
        if site is None:
            self.cmb_site.setFocus()
            return
        self.bolum._gruba_ekle(self.kimlik, site)


class CihazKarti(QFrame):
    """Spec-I 1.2: silüet 32 · ad / durum (+ istege bagli kisa ikincil bilgi) · istege bagli "Kur…"."""

    def __init__(self, cihaz, kur=None, parent=None):
        super().__init__(parent)
        self.setObjectName("ayarGrup")
        self.cihaz = cihaz
        self.setMinimumHeight(64)
        self.kok = QVBoxLayout(self)                 # ust satir + istege bagli alt alan (telefon Wi-Fi engeli)
        self.kok.setContentsMargins(S["md"], S["sm"], S["md"], S["sm"])
        self.kok.setSpacing(S["xs"])
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["sm"])
        self.kok.addLayout(h)
        self.silu = QLabel()
        self.silu.setFixedSize(32, 32)
        h.addWidget(self.silu)
        yazi = QVBoxLayout()
        yazi.setSpacing(2)
        yazi.addWidget(_etiket(CIHAZ_ADI[cihaz], "siteAd"))
        durum = QHBoxLayout()
        durum.setSpacing(6)
        self.isaret = QLabel()                       # nokta (6 px) ya da kalkan (12 px)
        durum.addWidget(self.isaret, 0, Qt.AlignVCenter)
        self.lbl_durum = _etiket()
        durum.addWidget(self.lbl_durum, 1)
        yazi.addLayout(durum)
        self.lbl_ek = _etiket()
        yazi.addWidget(self.lbl_ek)
        h.addLayout(yazi, 1)
        self.btn_kur = None
        if kur is not None:
            self.btn_kur = QPushButton("Kur…")
            self.btn_kur.setObjectName("siteKucuk")
            self.btn_kur.setToolTip(KUR_IPUCU)
            self.btn_kur.clicked.connect(kur)
            h.addWidget(self.btn_kur)
        self._hal = None

    def ayarla(self, durum, ek="", hazir=True, isaret=None, amber=False, kur=False, ipucu=""):
        """isaret: None | "calisma" | "asim" | "kalkan"."""
        hal = (durum, ek, hazir, isaret, amber, kur, ipucu, self.isEnabled())
        if hal == self._hal:
            return
        self._hal = hal
        renk = C["disabled_text"] if not self.isEnabled() else (C["text_secondary"] if hazir else C["text_muted"])
        self.silu.setPixmap(pixmap(_CIHAZ_SIMGE[self.cihaz], 32, renk, kesik=not hazir))
        self.lbl_durum.setText(durum)
        self.lbl_durum.setObjectName("siteDurumAmber" if amber else "siteIkincil")
        _yeniden_cilala(self.lbl_durum)
        if isaret == "kalkan":
            self.isaret.setStyleSheet("")
            self.isaret.setFixedSize(12, 12)
            self.isaret.setPixmap(pixmap("kalkan", 12, C["text_secondary"]))
        elif isaret in ("calisma", "asim"):
            self.isaret.setPixmap(QPixmap())
            self.isaret.setFixedSize(6, 6)
            self.isaret.setStyleSheet(f"background: {DURUM_CALISMA if isaret == 'calisma' else DURUM_ASIM}; "
                                      "border-radius: 3px;")
        self.isaret.setVisible(isaret is not None)
        self.lbl_ek.setText(ek)
        self.lbl_ek.setVisible(bool(ek))
        if self.btn_kur is not None:
            self.btn_kur.setVisible(kur)
        ipucu_ayarla(self, ipucu)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.EnabledChange and self._hal is not None:
            h, self._hal = self._hal, None
            self.ayarla(*h[:7])
