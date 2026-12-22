"""P9: Ayarlar bolumleri (Hedef, Mola ve asim, Oturum, Gun, Kamera, Yatis hatirlatmasi, Masaya oturdum, Sinav tarihi).

Her bolum ui/ayar_bolumleri kaydi uzerinden Ayarlar sayfasina eklenir. Bolumler kendi kaydetme mantigini tasimaz;
ayar sayfasinin tek "Kaydet" dugmesi once her bolumun dogrula() metodunu (hata listesi), hatasizsa kaydet() metodunu
cagirir. Alan degerleri core/ayar_dogrulama ile dogrulanir (sayi araligi, SS:DD, YYYY-AA-GG).
"""
import logging
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QSpinBox,
                               QVBoxLayout, QWidget)

from core import ayar_dogrulama as ad
from core.oturum_makinesi import IHTIYAC_GUNLUK_HAK
from settings.manager import DEFAULTS
from ui.ayar_bolumleri import ayar_bolumu_kaydet
from ui.tokens import AYAR_COLORS, COLORS, SPACING, TYPO
from ui.duz_metin import ipucu_ayarla

_log = logging.getLogger("derstakip.ui.p9_ayarlari")

_ACIK = ("1", "true", "evet", "on", "acik")
_ALAN_QSS = ""          # girdiler tema QSS'ini kullanir (ui/theme.py: yumusak koseli, sade); satir ici stil yok
_ALAN_GENISLIK = 180
ETIKET_GENISLIK = 260     # tum ayar gruplarinda girdiler ayni sutundan baslar


def _bool(v):
    return v is True or str(v).strip().lower() in _ACIK


class Alan:
    """Tek ayar alani tanimi. tur: bool | int | float | combo | saat | tarih."""

    def __init__(self, anahtar, tur, etiket, aciklama="", alt=0, ust=0, adim=1, secenekler=(), varsayilan=None,
                 kontrol=None, oku=None, yaz=None):
        self.anahtar, self.tur, self.etiket, self.aciklama = anahtar, tur, etiket, aciklama
        self.alt, self.ust, self.adim, self.secenekler = alt, ust, adim, list(secenekler)
        self.varsayilan = DEFAULTS.get(anahtar) if varsayilan is None else varsayilan
        self.kontrol = kontrol                # saat alanlarinda ek dogrulayici: kontrol(ham, etiket) -> normal deger
        self.oku = oku                        # kayitli deger -> girdi degeri (orn. eski bool -> combo secenegi)
        self.yaz = yaz                        # dogrulanmis girdi degeri -> yazilacak deger


def bekleyeni_birak(ayarlar, anahtar, deger, varsayilan=None):
    """Kullanici alani yururlukteki degere geri cevirdiyse ertelenmis gevsetmeden vazgecmistir: bekleyen istek silinir."""
    from core import ayar_gevsetme as ag
    if ag.ayni_mi(anahtar, ayarlar.get(anahtar, varsayilan), deger):
        ag.bekleyeni_iptal(ayarlar, anahtar)


class AlanBolumu(QWidget):
    def __init__(self, services, alanlar, not_metni="", ek_widgetlar=()):
        super().__init__()
        self.services = services
        self.tanimlar = {a.anahtar: a for a in alanlar}
        self.alanlar = {}                     # anahtar -> girdi widget'i
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(SPACING["xs"])
        if not_metni:
            v.addWidget(self._yardim(not_metni))
        form = QFormLayout()
        form.setHorizontalSpacing(SPACING["lg"])
        form.setVerticalSpacing(SPACING["sm"])
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        for a in alanlar:
            w = self._girdi(a)
            self.alanlar[a.anahtar] = w
            # Minimal: aciklama paragrafi yerine ipucu (fareyle uzerine gelince); bilgi kaybolmaz
            if a.aciklama:
                ipucu_ayarla(w, a.aciklama)
            if a.tur == "bool":
                form.addRow(w)
            else:
                etiket = QLabel(a.etiket)
                etiket.setStyleSheet(f"font-size: {TYPO['size_label']}px;")
                etiket.setMinimumWidth(ETIKET_GENISLIK)
                if a.aciklama:
                    ipucu_ayarla(etiket, a.aciklama)
                form.addRow(etiket, w)
        v.addLayout(form)
        for w in ek_widgetlar:
            v.addWidget(w)
        self._ilk_ham = self._hamlar()

    def _hamlar(self):
        return {k: self._ham(a) for k, a in self.tanimlar.items()}

    def degisenler(self):
        """Kullanicinin bu formda degistirdigi anahtarlar (son yukleme / kayittan beri)."""
        return [k for k, v in self._hamlar().items() if v != self._ilk_ham[k]]

    def tazele(self):
        """Alanlari kayitli degerlerden yeniden doldurur (deger baska ekrandan degismis olabilir)."""
        for k, a in self.tanimlar.items():
            self._doldur(self.alanlar[k], a, self._kayitli(a))
        self._ilk_ham = self._hamlar()

    @staticmethod
    def _yardim(metin):
        l = QLabel(metin)
        l.setWordWrap(True)
        l.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px; background: transparent;")
        return l

    def _kayitli(self, a):
        from core.ayar_gevsetme import istenen_deger      # ertelenmis gevsetme varsa alanda istenen deger gorunur
        deger = istenen_deger(self.services.settings, a.anahtar, a.varsayilan)
        return a.oku(deger) if a.oku is not None else deger

    def _girdi(self, a):
        mevcut = self._kayitli(a)
        if a.tur == "bool":
            w = QCheckBox(a.etiket)
        elif a.tur == "int":
            w = QSpinBox()
            w.setRange(a.alt, a.ust)
            w.setSingleStep(a.adim)
            w.setStyleSheet(_ALAN_QSS)
            w.setFixedWidth(_ALAN_GENISLIK)
        elif a.tur == "float":
            w = QDoubleSpinBox()
            w.setRange(a.alt, a.ust)
            w.setSingleStep(a.adim)
            w.setDecimals(2)
            w.setStyleSheet(_ALAN_QSS)
            w.setFixedWidth(_ALAN_GENISLIK)
        elif a.tur == "combo":
            w = QComboBox()
            for veri, metin in a.secenekler:
                w.addItem(metin, veri)
            w.setStyleSheet(_ALAN_QSS)
            w.setFixedWidth(_ALAN_GENISLIK)
        else:                                  # saat | tarih
            w = QLineEdit()
            w.setPlaceholderText("SS:DD" if a.tur == "saat" else "YYYY-AA-GG (boş bırakılabilir)")
            w.setFixedWidth(_ALAN_GENISLIK)
            w.setStyleSheet(_ALAN_QSS)
        self._doldur(w, a, mevcut)
        return w

    @staticmethod
    def _doldur(w, a, mevcut):
        if a.tur == "bool":
            w.setChecked(_bool(mevcut))
        elif a.tur in ("int", "float"):
            cevir = float if a.tur == "float" else (lambda x: int(float(x)))
            try:
                w.setValue(cevir(mevcut))
            except (TypeError, ValueError):
                w.setValue(cevir(a.varsayilan))
        elif a.tur == "combo":
            i = w.findData(mevcut)
            varsayilan = a.oku(a.varsayilan) if a.oku is not None else a.varsayilan
            w.setCurrentIndex(i if i >= 0 else max(0, w.findData(varsayilan)))
        else:
            w.setText(str(mevcut if mevcut is not None else ""))

    def _ham(self, a):
        w = self.alanlar[a.anahtar]
        if a.tur == "bool":
            return w.isChecked()
        if a.tur in ("int", "float"):
            return w.value()
        if a.tur == "combo":
            return w.currentData()
        return w.text()

    def degerler(self):
        """{anahtar: normallestirilmis deger}; gecersiz alanda ValueError(mesaj)."""
        sonuc = {}
        for a in self.tanimlar.values():
            ham = self._ham(a)
            if a.tur == "bool":
                sonuc[a.anahtar] = bool(ham)
            elif a.tur == "int":
                sonuc[a.anahtar] = ad.tam_sayi(ham, a.alt, a.ust, a.etiket)
            elif a.tur == "float":
                sonuc[a.anahtar] = ad.ondalik(ham, a.alt, a.ust, a.etiket)
            elif a.tur == "combo":
                sonuc[a.anahtar] = ad.secenek_dogrula(ham, [s[0] for s in a.secenekler], a.etiket)
                if a.yaz is not None:
                    sonuc[a.anahtar] = a.yaz(sonuc[a.anahtar])
            elif a.tur == "saat":
                sonuc[a.anahtar] = (a.kontrol or ad.saat_dogrula)(ham, a.etiket)
            else:
                sonuc[a.anahtar] = ad.tarih_dogrula(ham, a.etiket)
        return sonuc

    def dogrula(self):
        """Hata mesajlari listesi (bos = gecerli)."""
        hatalar = []
        for a in self.tanimlar.values():
            try:
                ham = self._ham(a)
                if a.tur == "int":
                    ad.tam_sayi(ham, a.alt, a.ust, a.etiket)
                elif a.tur == "float":
                    ad.ondalik(ham, a.alt, a.ust, a.etiket)
                elif a.tur == "saat":
                    (a.kontrol or ad.saat_dogrula)(ham, a.etiket)
                elif a.tur == "tarih":
                    ad.tarih_dogrula(ham, a.etiket)
            except ValueError as e:
                hatalar.append(str(e))
        return hatalar

    def kaydet(self):
        """YALNIZ formda degistirilen alanlari yazar; degisen anahtarlarin listesini dondurur. Gecersizse ValueError.
        Dokunulmamis alan yazilmaz: form acikken baska ekrandan (or. ana sayfa seridi) secilen deger geri alinmasin."""
        degerler = self.degerler()
        dokunulan = set(self.degisenler())
        degisen = []
        for k, v in degerler.items():
            if k not in dokunulan:
                continue
            bekleyeni_birak(self.services.settings, k, v, self.tanimlar[k].varsayilan)
            if self.services.settings.get(k, self.tanimlar[k].varsayilan) != v:
                degisen.append(k)
            self.services.settings.set(k, v)
        return degisen


# ---------------------------------------------------------------- bolum fabrikalari
def _elle_varsayilan(services):
    """hedef.elle_dk kayitli degilse: mevcut work.daily_goal_minutes (10-900 icindeyse) ya da 180."""
    try:
        v = int(float(services.settings.get("work.daily_goal_minutes", ad.ELLE_HEDEF_VARSAYILAN_DK)))
        if ad.ELLE_HEDEF_ALT_DK <= v <= ad.ELLE_HEDEF_UST_DK:
            return v
    except (TypeError, ValueError, AttributeError):
        pass
    return ad.ELLE_HEDEF_VARSAYILAN_DK


def hedef_bolumu(services):
    return AlanBolumu(services, [
        Alan("hedef.mod", "combo", "Hedef modu",
             secenekler=[("uyarlanir", "Uyarlanır"), ("plan", "Plan"), ("elle", "Elle (ben belirlerim)")],
             aciklama="Uyarlanır son günlerine bakar, Plan planına, Elle sana göre."),
        Alan("hedef.elle_dk", "int", "Elle günlük hedef (dk)", alt=ad.ELLE_HEDEF_ALT_DK, ust=ad.ELLE_HEDEF_UST_DK,
             adim=5, varsayilan=_elle_varsayilan(services),
             aciklama="Yalnızca Elle modunda geçerli (10-900 dk)."),
        Alan("hedef.cekirdek_dk", "int", "Çekirdek hedef (dk)", alt=5, ust=240, adim=5,
             aciklama="Zor günde bile tutmak istediğin en az süre."),
        Alan("hedef.carpan", "float", "Artış çarpanı", alt=0.5, ust=3.0, adim=0.05,
             aciklama="Uyarlanır hedefin ne kadar artacağı (1,10 = hafif)."),
        Alan("work.debt_max_minutes", "int", "Borç üst sınırı (dk)", alt=0, ust=1440, adim=5,
             aciklama="Devreden borcun en yüksek değeri."),
        Alan("work.carry_over_enabled", "bool", "Eksik kalan süreyi ertesi güne devret"),
    ])


def _seviye_metni():
    try:
        from ui.arayuz_ayarlari import arayuz_ayarlari
        from services.program_servisi import ZORLAMA_SEVIYELERI
        from core.ayar_gevsetme import etkin_deger
        kod = str(etkin_deger(arayuz_ayarlari(), "program/zorlama_seviyesi", "orta"))
        seviye = dict((k, a) for k, a, _ in ZORLAMA_SEVIYELERI).get(kod, "Orta")
    except Exception:
        seviye = "Orta"
    return f"Zorlama seviyesi: {seviye} · Program sayfasından değişir"


class _MolaBolumu(AlanBolumu):
    def tazele(self):
        super().tazele()
        self.lbl_seviye.setText(_seviye_metni())     # seviye Program sayfasinda degismis olabilir


def mola_bolumu(services):
    bilgi = AlanBolumu._yardim(_seviye_metni())
    b = _MolaBolumu(services, [
        Alan("break.need_break_daily_quota", "int", "Günlük ihtiyaç molası hakkı", alt=0, ust=10,
             varsayilan=IHTIYAC_GUNLUK_HAK),
        Alan("break.kapali_asim_ust_sinir_dk", "int", "Uygulama kapalıyken aşım üst sınırı (dk)", alt=0, ust=240,
             aciklama="Kapalıyken biriken aşım bunu geçmez."),
    ], ek_widgetlar=[bilgi])
    b.lbl_seviye = bilgi
    return b


def oturum_bolumu(services):
    from services.oturum_meta_servisi import NIYET_SECENEKLERI, niyet_ayar_degeri, niyet_modu
    return AlanBolumu(services, [
        Alan("oturum.niyet_sor", "combo", "Oturum başında niyet", secenekler=NIYET_SECENEKLERI,
             oku=niyet_modu, yaz=niyet_ayar_degeri,
             aciklama="Dolu gelsin: son niyetin yazılı gelir, Enter'a basınca hemen başlar."),
        Alan("oturum.sonu_sor", "bool", "Oturum sonunda odak puanını sor"),
        Alan("general.odak_modu", "bool", "Oturumda odak modu (kenar çubuğu sönsün)"),
        Alan("general.mini_pencere", "bool", "Mini her zaman üstte pencere"),
    ])


GUN_UYARI_METNI = "Değişiklik hemen geçerli olur; bugünün kayıtları kayabilir."


def gun_bolumu(services):
    uyari = AlanBolumu._yardim("")
    uyari.setVisible(False)
    b = AlanBolumu(services, [
        Alan("general.day_start_hour", "int", "Gün başlangıç saati", alt=0, ust=12,
             aciklama="Bu saatten önceki çalışma önceki güne sayılır."),
        Alan("kapanis.hatirlat", "bool", "Gün sonu kapanış hatırlatması"),
        Alan("kapanis.saat", "saat", "Kapanış saati"),
    ], ek_widgetlar=[uyari])
    b.lbl_uyari = uyari
    kayitli = b.alanlar["general.day_start_hour"].value()

    def guncelle(deger):
        if int(deger) != kayitli:
            uyari.setText(GUN_UYARI_METNI)
            uyari.setVisible(True)
        else:
            uyari.setVisible(False)

    b.alanlar["general.day_start_hour"].valueChanged.connect(guncelle)
    return b


def kamera_bolumu(services):
    return AlanBolumu(services, [
        Alan("camera.asim_otomatik_donus", "bool", "Aşımda kamera ile otomatik dönüş",
             aciklama="Masaya dönünce aşım biter."),
    ])


def yatis_bolumu(services):
    return AlanBolumu(services, [
        Alan("general.yatis_hatirlatma", "bool", "Geç saatte nazik yatış hatırlatması",
             aciklama="Yatış saatinden sonra bir kez hatırlatılır."),
        Alan("general.yatis_saati", "saat", "Yatış saati", kontrol=ad.yatis_saati_dogrula,
             aciklama="SS:DD biçiminde, 20:00 ile 03:59 arası (ör. 00:30)."),
    ])


def gunluk_bolumu(services):
    """Gunluk kullanim (2026-12-12): acilabilir/kapanabilir "Masaya oturdum" kose karti."""
    from services import masaya_oturdum as mo
    return AlanBolumu(services, [
        Alan(mo.AYAR_ACIK, "bool", "Masaya oturdum kartı", varsayilan=mo.VARSAYILAN_ACIK,
             aciklama="Bilgisayar açılınca ya da kilit açılınca, ders yoksa köşede önerilen dersle “Başla” kartı. "
                      f"Günde en çok {mo.GUNLUK_TAVAN} kez, {mo.GORUNME_SN} sn sonra kaybolur."),
    ])


def _deneme_paneli(services):
    """Sinav bolumu eki: "Deneme sonucu gir" + son denemenin kisa ozeti (koc onerileri 2026-12-03)."""
    from PySide6.QtWidgets import QHBoxLayout, QPushButton
    from services.calisma_verisi_servisi import CalismaVerisiServisi
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    cv = CalismaVerisiServisi.servislerden(services)
    lbl = QLabel("")
    lbl.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px; background: transparent;")

    def yenile():
        son = cv.denemeler(1)
        lbl.setText(f"Son deneme: {son[0]['tur']} {son[0]['tarih']} · {son[0]['toplam_net']:.2f} net".replace(".", ",", 1)
                    if son else "Henüz deneme sonucu yok.")

    def ac():
        from ui.dialogs.deneme_dialog import DenemeDialog
        if DenemeDialog(cv, w).exec():
            yenile()
    b = QPushButton("Deneme sonucu gir")
    b.setObjectName("denemeGir")
    b.clicked.connect(ac)
    h.addWidget(b)
    h.addWidget(lbl, 1)
    yenile()
    w.dugme, w.etiket, w.yenile, w.servis = b, lbl, yenile, cv
    return w


def sinav_bolumu(services):
    from services.calisma_verisi_servisi import AYT_ALANLARI, IHMAL_VARSAYILAN_GUN, SINAVLAR
    ekler = []
    try:
        ekler.append(_deneme_paneli(services))
    except Exception as e:                       # noqa: BLE001 - deneme paneli olmadan da bolum calisir
        _log.warning(f"[Ayarlar] deneme paneli: {e}")
    return AlanBolumu(services, [
        Alan("general.sinav_tarihi", "tarih", "Sınav tarihi",
             aciklama="İsteğe bağlı; ana ekranda kalan gün görünür."),
        Alan("profil.sinav", "combo", "Hazırlandığın sınav", secenekler=SINAVLAR, varsayilan="yks",
             aciklama="Koç önerilerini buna göre yapar."),
        Alan("profil.ayt_alani", "combo", "AYT alanı", secenekler=AYT_ALANLARI, varsayilan="yok",
             aciklama="AYT deneme girişindeki dersler bu alana göre gelir."),
        Alan("hatirlatma.ihmal_gun", "int", "Ders hatırlatması (gün)", alt=1, ust=30, varsayilan=IHMAL_VARSAYILAN_GUN,
             aciklama="Bu kadar gün çalışılmayan ders önerilir."),
    ], ek_widgetlar=ekler)


for _anahtar, _baslik, _fab, _sira in (
        ("hedef", "Hedef", hedef_bolumu, 10), ("mola_asim", "Mola ve aşım", mola_bolumu, 20),
        ("oturum", "Oturum", oturum_bolumu, 30), ("gun", "Gün", gun_bolumu, 40),
        ("kamera", "Kamera", kamera_bolumu, 50), ("yatis", "Yatış hatırlatması", yatis_bolumu, 60),
        ("gunluk", "Masaya oturdum", gunluk_bolumu, 65),
        ("sinav", "Sınav tarihi", sinav_bolumu, 70)):
    ayar_bolumu_kaydet(_anahtar, _baslik, _fab, sira=_sira)
