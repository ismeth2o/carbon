"""Ayarlar > Site engeli bolumu (spec-I A5 + D2 + kullanici ekleri). Veri yalniz bellekte (derslik.db'ye yazilmaz)."""
import re
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QSize
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QApplication, QFrame, QVBoxLayout

from eklentiler.site_engeli import gorunum as gr
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu

KOK = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _satir(kimlik, ad, alanlar, hazir=True, pc=True, telefon=True, bekleyen=None):
    return {"kimlik": kimlik, "ad": ad, "harf": ad[:1].upper(), "alanlar": list(alanlar), "hazir": hazir, "pc": pc,
            "telefon": telefon, "bekleyen": bekleyen or {"pc": False, "telefon": False}}


class SahteSunucu:
    """Sozlesmedeki ListeSunucusu API'sinin bellek ici taklidi."""

    def __init__(self):
        self.satirlar_ = [
            _satir("youtube", "YouTube", [f"y{i}.com" for i in range(10)], pc=False),
            _satir("instagram", "Instagram", ["instagram.com", "ig.me"]),
            _satir("x", "X / Twitter", ["x.com", "twitter.com"]),
            _satir("tiktok", "TikTok", ["tiktok.com"], pc=False, telefon=False),
            _satir("reddit_com", "reddit.com", ["reddit.com", "redd.it"], hazir=False, telefon=False),
        ]
        self.acik_ = True
        self.ders = False
        self.kapatildi = False
        self.pc_durum = "hazir"
        self.bitis = None
        self.cagrilar = []
        self.dinleyiciler = []
        self.cihaz_donusu = None
        self.ekle_donusu = (True, "")

    def dinle(self, fn):
        self.dinleyiciler.append(fn)

    def birak_dinle(self, fn):
        if fn in self.dinleyiciler:
            self.dinleyiciler.remove(fn)

    def bildir(self):
        for fn in list(self.dinleyiciler):
            fn()

    def grup_satirlari(self):
        return [dict(s) for s in self.satirlar_]

    def cihaz_ozeti(self):
        return {"pc": {"sayi": sum(s["pc"] for s in self.satirlar_), "durum": self.pc_durum},
                "telefon": {"sayi": sum(s["telefon"] for s in self.satirlar_), "durum": "hazir_degil"}}

    def rozet_durumu(self):
        return {"tur": "engelli" if self.ders else "kapali", "sayi": 0, "bitis": self.bitis, "metin": ""}

    def ders_icin_kapatildi(self):
        return self.kapatildi

    def kapatma_dugmesi_gorunur(self):
        return self.ders

    def durum_metni(self):
        return "Şu an: engel yok. ayrıntı"

    def bilgi_notu(self):
        return ""

    def acik(self):
        return self.acik_

    def acik_ayarla(self, v):
        self.acik_ = v

    def cihaz_ayarla(self, kimlik, cihaz, acik):
        self.cagrilar.append(("cihaz", kimlik, cihaz, acik))
        for s in self.satirlar_:
            if s["kimlik"] == kimlik:
                s[cihaz] = acik
        return self.cihaz_donusu

    def ekle_tek(self, metin):
        self.cagrilar.append(("ekle", metin))
        if self.ekle_donusu[0]:
            self.satirlar_.append(_satir(metin, metin, [metin], hazir=False, telefon=False))
        return self.ekle_donusu

    def sil(self, kimlik):
        self.cagrilar.append(("sil", kimlik))
        self.satirlar_ = [s for s in self.satirlar_ if s["kimlik"] != kimlik]
        return True

    def hazirlari_geri_yukle(self):
        self.cagrilar.append(("hazir",))
        return 0

    dolu = False

    def liste_dolu(self):
        return self.dolu


def _bolum(s=None):
    s = s or SahteSunucu()
    return s, gr.SiteAyarBolumu(s)


# ----------------------------------------------------------------------------- yerlesim ve metinler
def test_hazir_gruplar_ve_eklenenler_ayri(app):
    s, w = _bolum()
    assert list(w._kutucuklar) == ["youtube", "instagram", "x", "tiktok"]
    assert list(w._satirlar) == ["reddit_com"] and w.lbl_bos.isHidden()
    yt = w._kutucuklar["youtube"]
    assert yt.ozet_metni == "10 adres · Yalnız telefon"
    assert w._kutucuklar["instagram"].ozet_metni == "2 adres · Telefon + PC"
    assert w._kutucuklar["tiktok"].ozet_metni == "1 adres · Engel yok"
    assert "y9.com" in yt.toolTip() and "YouTube" in yt.toolTip()        # ipucunda adreslerin tam listesi
    assert w.lbl_aciklama.text() == gr.ACIKLAMA
    assert w.lbl_ipucu.text() == gr.IPUCU_NORMAL
    assert w.btn_hazir.isHidden() and w.btn_kapat.isHidden()           # hazir gruplarin hepsi var, ders yok
    assert w.txt_site.placeholderText() == "Site adresi, ör. twitch.tv"


def test_cihaz_dugmeleri_etiketli_ve_durumu_gosterir(app):
    _s, w = _bolum()
    d = w._kutucuklar["youtube"].cihazlar.dugmeler
    assert d["telefon"].text() == "Telefon" and d["pc"].text() == "PC"
    assert d["telefon"].isChecked() and not d["pc"].isChecked()
    assert d["telefon"].toolTip() == "Telefonda engelli"
    assert d["pc"].toolTip() == "Bilgisayarda engel yok"
    assert d["pc"].accessibleName() == "YouTube: Bilgisayar"
    assert d["pc"].objectName() == "cihazDugmesi" and d["pc"].height() == 28


def test_pasif_kutucuk_harf_karosu(app):
    _s, w = _bolum()
    tt = w._kutucuklar["tiktok"]
    assert tt.harf.text() == "T" and tt.harf.property("pasif") == "1" and tt.lbl_ad.property("pasif") == "1"
    assert gr.C["fill"] in tt.harf.styleSheet()
    yt = w._kutucuklar["youtube"]
    assert yt.harf.property("pasif") == "0" and gr.harf_tonu("youtube") in yt.harf.styleSheet()


def test_harf_tonlari_tokenlardan_turetilir_ve_dusuk_doygun():
    from PySide6.QtGui import QColor
    tonlar = {k: gr.harf_tonu(k) for k in ("youtube", "instagram", "x", "tiktok", "baska")}
    assert tonlar["x"] == tonlar["baska"] == gr.C["bg_selected"]
    assert len({tonlar["youtube"], tonlar["instagram"], tonlar["tiktok"], tonlar["x"]}) == 4
    from ui import tokens
    for t in tonlar.values():
        c = QColor(t)
        if tokens.KOYU:
            assert c.lightness() < 110 and c.hsvSaturation() < 140          # koyu temada hafif
        else:
            assert c.lightness() > 150 and c.hsvSaturation() < 140          # Kâğıt (aydınlık) temada açık, yumuşak ton


@pytest.mark.parametrize("saat,beklenen", [("18:30", "18:30'a kadar"), ("17:45", "17:45'e kadar"),
                                           ("20:00", "20:00'ye kadar"), ("09:06", "09:06'ya kadar"),
                                           ("10:00", "10:00'a kadar"), ("13:00", "13:00'e kadar"), ("", "")])
def test_saat_yonelme_eki(saat, beklenen):
    assert gr.kadar(saat) == beklenen


# ----------------------------------------------------------------------------- eylemler
def test_cihaz_dugmesine_tiklamak_sunucuya_gider(app):
    s, w = _bolum()
    w._kutucuklar["youtube"].cihazlar.dugmeler["pc"].click()
    assert s.cagrilar[-1] == ("cihaz", "youtube", "pc", True)
    assert w._kutucuklar["youtube"].ozet_metni == "10 adres · Telefon + PC"
    s.cihaz_donusu = gr.BEKLEYEN
    w._satirlar["reddit_com"].cihazlar.dugmeler["pc"].click()
    assert s.cagrilar[-1] == ("cihaz", "reddit_com", "pc", False) and w.lbl_ipucu.text() == gr.BEKLEYEN


def test_bekleyen_dugme_kesik_ve_not_gorunur(app):
    s = SahteSunucu()
    s.ders = True
    s.satirlar_[3]["bekleyen"] = {"pc": True, "telefon": False}
    s.satirlar_[4]["pc"] = False
    s.satirlar_[4]["bekleyen"] = {"pc": True, "telefon": False}
    _s, w = _bolum(s)
    tt = w._kutucuklar["tiktok"]
    d = tt.cihazlar.dugmeler["pc"]
    assert d.property("bekliyor") == "1" and not d.isChecked() and d.toolTip() == gr.BEKLEYEN
    assert not tt.not_.isHidden() and w._kutucuklar["youtube"].not_.isHidden()
    r = w._satirlar["reddit_com"]
    assert not r.not_.isHidden() and r.lbl_alanlar.isHidden()          # bekleyen satirda alan adlari yerine not
    assert w.lbl_ipucu.text() == gr.IPUCU_DERS
    s.satirlar_[3]["bekleyen"] = {"pc": False, "telefon": False}
    s.bildir()
    assert d.property("bekliyor") == "0" and tt.not_.isHidden()


def test_tek_girdi_ile_ekleme_ve_hata(app):
    s, w = _bolum()
    w._ekle()                                                              # bos: sunucuya gitmez
    assert not s.cagrilar
    s.ekle_donusu = (False, "IP adresi eklenemez.")
    w.txt_site.setText("10.0.0.1")
    w.btn_ekle.click()
    assert not w.lbl_hata.isHidden() and w.lbl_hata.text() == "IP adresi eklenemez."
    assert w.txt_site.text() == "10.0.0.1"
    w.txt_site.textEdited.emit("1")                                       # yazinca kaybolur
    assert w.lbl_hata.isHidden()
    s.ekle_donusu = (True, "")
    w.txt_site.setText("twitch.tv")
    w.txt_site.returnPressed.emit()                                       # Enter = Ekle
    assert s.cagrilar[-1] == ("ekle", "twitch.tv") and w.txt_site.text() == ""
    assert list(w._satirlar) == ["reddit_com", "twitch.tv"]


def test_sil_ve_bos_durum(app):
    s, w = _bolum()
    w._satirlar["reddit_com"].btn_sil.click()
    assert s.cagrilar[-1] == ("sil", "reddit_com") and not w._satirlar
    assert not w.lbl_bos.isHidden() and w.lbl_bos.text() == "Henüz site eklemedin. Örn. reddit.com"


def test_eksik_hazir_grup_varsa_geri_getir_gorunur(app):
    s = SahteSunucu()
    s.satirlar_ = s.satirlar_[1:]
    _s, w = _bolum(s)
    assert not w.btn_hazir.isHidden() and len(w._kutucuklar) == 3
    w.btn_hazir.click()
    assert s.cagrilar[-1] == ("hazir",) and w.lbl_ipucu.text() == "Hazır grupların hepsi zaten listede."
    s.dolu = True
    w.btn_hazir.click()
    assert w.lbl_ipucu.text().startswith("Liste dolu")


def test_ozellik_kapaliyken_devre_disi(app):
    s, w = _bolum()
    w.chk_acik.setChecked(False)
    assert s.acik_ is False and not w.govde.isEnabled() and w.chk_acik.isEnabled()
    assert w.kart_pc.lbl_durum.text() == w.kart_telefon.lbl_durum.text() == "Site engeli kullanılmıyor"
    assert not w._kutucuklar["x"].cihazlar.dugmeler["pc"].isEnabled()


# ----------------------------------------------------------------------------- cihaz kartlari
def test_cihaz_karti_halleri(app):
    s, w = _bolum()
    assert w.kart_telefon.lbl_durum.text() == "3 site · henüz bağlı değil"
    assert w.kart_pc.lbl_durum.text() == "3 site · ders başlayınca engellenir"
    assert w.kart_pc.toolTip() == "Şu an: engel yok. ayrıntı" and w.kart_pc.btn_kur.isHidden()
    s.pc_durum = "kurulu_degil"
    w.yenile()
    assert w.kart_pc.lbl_durum.text() == "Yardımcı kurulu değil" and not w.kart_pc.btn_kur.isHidden()
    assert w.kart_pc.lbl_ek.text() == "Kurulum gerekli" and w.kart_pc.btn_kur.toolTip() == gr.KUR_IPUCU
    s.pc_durum = "sorun"
    w.yenile()
    assert w.kart_pc.lbl_durum.text() == "Yardımcı yanıt vermiyor"
    assert w.kart_pc.lbl_durum.objectName() == "siteDurumAmber" and not w.kart_pc.isaret.isHidden()
    s.pc_durum, s.ders, s.bitis = "hazir", True, "18:30"
    w.yenile()
    assert w.kart_pc.lbl_durum.text() == "3 site engelli · ders bitene kadar"
    assert w.kart_pc.lbl_ek.text() == "18:30'a kadar" and not w.btn_kapat.isHidden()
    s.kapatildi = True
    w.yenile()
    assert w.kart_pc.lbl_durum.text() == "Bu ders için kapattın"
    for x in s.satirlar_:
        x["pc"] = x["telefon"] = False
    s.kapatildi = s.ders = False
    w.yenile()
    assert w.kart_pc.lbl_durum.text() == w.kart_telefon.lbl_durum.text() == "Site yok"


def test_kur_dugmesi_klasoru_acar(app, monkeypatch):
    acilan = []
    monkeypatch.setattr(gr.QDesktopServices, "openUrl", lambda u: acilan.append(u.toLocalFile()) or True)
    s = SahteSunucu()
    s.pc_durum = "kurulu_degil"
    _s, w = _bolum(s)
    w.kart_pc.btn_kur.click()
    assert acilan and acilan[0].replace("\\", "/").endswith("site_engeli/yardimci")
    assert w.lbl_ipucu.text() == gr.KUR_MESAJ


def test_kapatma_gorunum_ders_uzerinden(app, monkeypatch):
    cagri = []
    sahte = types.ModuleType("eklentiler.site_engeli.gorunum_ders")
    sahte.kapatma_penceresi_ac = lambda sunucu, ebeveyn: cagri.append((sunucu, ebeveyn))
    monkeypatch.setitem(sys.modules, "eklentiler.site_engeli.gorunum_ders", sahte)
    s = SahteSunucu()
    s.ders = True
    _s, w = _bolum(s)
    assert w.btn_kapat.text() == "Bu ders için engeli kapat…" and w.btn_hazir.isHidden()
    w.btn_kapat.click()
    assert cagri == [(s, w)]
    assert not hasattr(gr, "KapatmaPenceresi")


# ----------------------------------------------------------------------------- duzen
def test_dar_pencerede_iki_sutun(app):
    _s, w = _bolum()
    w.resizeEvent(QResizeEvent(QSize(420, 600), QSize(640, 600)))
    assert w._sutun == 2 and w.izgara.getItemPosition(w.izgara.indexOf(w._kutucuklar["x"]))[:2] == (1, 0)
    assert w.kartlar.getItemPosition(w.kartlar.indexOf(w.kart_pc))[:2] == (1, 0)
    w.resizeEvent(QResizeEvent(QSize(2000, 600), QSize(420, 600)))  # offscreen testte yazi tipi yok: kutucuklar genis
    assert w._sutun == 4 and w.izgara.getItemPosition(w.izgara.indexOf(w._kutucuklar["tiktok"]))[:2] == (0, 3)


def test_ayarlar_dis_karti_yalniz_bu_bolum_icin_seffaf(app):
    dis = QFrame()
    dis.setObjectName("ayarGrup")
    lay = QVBoxLayout(dis)
    lay.setContentsMargins(16, 12, 16, 12)
    _s, w = _bolum()
    lay.addWidget(w)
    dis.show()
    try:
        assert dis.property("siteEngeli") == "1" and lay.contentsMargins().left() == 0
        assert w.kart_pc.property("siteEngeli") is None                    # ic kartlar kendi zemininde
    finally:
        dis.close()


def test_dinleyici_birakilir(app):
    s, w = _bolum()
    assert len(s.dinleyiciler) == 1
    w.deleteLater()
    QApplication.sendPostedEvents(None, 0)
    from PySide6.QtCore import QEvent
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    assert s.dinleyiciler == []


# ----------------------------------------------------------------------------- gercek sunucu ile
class _Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class _Istemci:
    def __init__(self):
        self.kurulu = True
        self.son_hata = None
        self.cagrilar = []

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return self.kurulu


def test_gercek_sunucu_ile_uctan_uca(app):
    saat = SimpleNamespace(t=1_800_000_000.0)
    m = mt.SiteEngelMotoru(_Ayar(), istemci=_Istemci(), saat=lambda: saat.t, mod_f=lambda: "calisma")
    s = ListeSunucusu(m)
    w = gr.SiteAyarBolumu(s)
    assert list(w._kutucuklar) == ["youtube", "instagram", "x", "tiktok"] and not w._satirlar
    assert w.kart_pc.lbl_durum.text().endswith("ders başlayınca engellenir")
    w.txt_site.setText("reddit.com, redd.it")
    w._ekle()
    assert list(w._satirlar) == [k for k in w._satirlar] and len(w._satirlar) == 1 and w.lbl_hata.isHidden()
    w.txt_site.setText("10.0.0.1")
    w._ekle()
    assert not w.lbl_hata.isHidden() and len(w._satirlar) == 1
    w._kutucuklar["tiktok"].cihazlar.dugmeler["pc"].click()               # ders yok: hemen gecerli
    assert not m.liste.bul("tiktok")["aktif"] or m.liste.bul("tiktok")["hedef"] == "telefon"
    m.oturum_basladi()
    w.yenile()
    assert not w.btn_kapat.isHidden() and w.lbl_ipucu.text() == gr.IPUCU_DERS
    w._kutucuklar["instagram"].cihazlar.dugmeler["pc"].click()            # ders sirasinda azaltma -> bekler
    d = w._kutucuklar["instagram"].cihazlar.dugmeler["pc"]
    assert d.property("bekliyor") == "1" and not w._kutucuklar["instagram"].not_.isHidden()
    m.oturum_bitti()
    w.yenile()
    assert d.property("bekliyor") == "0"


def test_dort_sutun_kutucuklarin_en_darina_gore(app):
    _s, w = _bolum()
    en_dar = max(k.minimumSizeHint().width() for k in w._kutucuklar.values())
    sinir = max(w.DAR, 4 * en_dar + 3 * 8)
    assert w._sutun_sayisi(sinir) == 4 and w._sutun_sayisi(sinir - 1) == 2 and w._sutun_sayisi(w.DAR - 1) == 2


# ----------------------------------------------------------------------------- duzeltme turu 1
def test_ozellik_ders_sirasinda_kapatilinca_engel_suruyor_gosterilir(app):
    s = SahteSunucu()
    s.ders = True
    _s, w = _bolum(s)
    w.chk_acik.setChecked(False)
    assert not w.govde.isEnabled() and w.kart_pc.isEnabled()
    assert w.kart_pc.lbl_durum.text() == "3 site engelli · ders bitene kadar" and w.kart_pc.lbl_ek.text() == gr.BEKLEYEN
    assert w.kart_telefon.lbl_durum.text() == "Site engeli kullanılmıyor"
    assert w.lbl_ipucu.text() == gr.BEKLEYEN and not w.btn_kapat.isHidden() and w.btn_kapat.isEnabled()
    w._mesaj_zaman.timeout.emit()                                         # 4 sn sonra da kalici
    assert w.lbl_ipucu.text() == gr.BEKLEYEN
    s.ders = False                                                        # ders bitti
    s.bildir()
    assert w.kart_pc.lbl_durum.text() == "Site engeli kullanılmıyor" and w.btn_kapat.isHidden()
    assert w.lbl_ipucu.text() == gr.IPUCU_NORMAL


def test_artiran_degisiklik_not_gostermez_azaltan_gosterir(app):
    s = SahteSunucu()
    s.ders = True
    _s, w = _bolum(s)
    s.cihaz_donusu = gr.BEKLEYEN
    w._kutucuklar["instagram"].cihazlar.dugmeler["pc"].click()
    assert w.lbl_ipucu.text() == gr.BEKLEYEN
    s.cihaz_donusu = None
    w._kutucuklar["youtube"].cihazlar.dugmeler["pc"].click()
    assert "bitince" not in w.lbl_ipucu.text() and w.lbl_ipucu.text() == gr.IPUCU_DERS


def test_kapat_dugmesi_yalniz_engel_devredeyken(app):
    s = SahteSunucu()
    s.ders = True
    _s, w = _bolum(s)
    assert not w.btn_kapat.isHidden()
    s.rozet_durumu = lambda: {"tur": "sorun", "sayi": 3, "bitis": None, "metin": ""}
    w.yenile()
    assert w.btn_kapat.isHidden()
    s.rozet_durumu = lambda: {"tur": "kapali", "sayi": 3, "bitis": None, "metin": ""}    # bu ders icin kapatildi
    w.yenile()
    assert w.btn_kapat.isHidden()


def test_ders_sirasinda_silinen_site_soluk_ve_not(app):
    s = SahteSunucu()
    s.ders = True
    s.satirlar_[4].update(silindi=True, pc=False, bekleyen={"pc": True, "telefon": False})
    _s, w = _bolum(s)
    r = w._satirlar["reddit_com"]
    assert r.silindi and r.lbl_ad.property("pasif") == "1" and r.btn_sil.isHidden()
    assert not r.not_.isHidden() and r.not_.lbl.text() == "Ders bitince kaldırılacak"
    assert not r.cihazlar.isEnabled() and r.lbl_alanlar.isHidden()
    s.satirlar_[0]["silindi"] = True                                      # hazir grup da ayni dille
    s.bildir()
    yt = w._kutucuklar["youtube"]
    assert yt.not_.lbl.text() == gr.SILINDI and not yt.cihazlar.isEnabled() and yt.lbl_ad.property("pasif") == "1"


def test_kelime_sozlugu(app):
    """Kullaniciya gorunen dil: "oturum" degil "ders"; durum "engelli / engel yok" (kapali/acik degil). Modulun metin
    sabitleri ve kurulmus bolumun (hazir gruplar, siteler, ders sirasinda) tum yazilari ve ipuclari sinanir."""
    from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget
    assert gr.hedef_ozeti(False, False) == "Engel yok"
    assert gr.IPUCU_NORMAL == "Silüete tıkla: dolu olan cihazda site engelli."
    metinler = [v for k, v in vars(gr).items() if k.isupper() and isinstance(v, str) and " " in v]
    for ders in (False, True):
        s = SahteSunucu()
        s.ders = ders
        _s, w = _bolum(s)
        for x in [w] + w.findChildren(QWidget):
            metinler.append(x.toolTip())
            if isinstance(x, (QLabel, QAbstractButton)):
                metinler.append(x.text())
    metinler = [m for m in metinler if m]
    assert len(metinler) > 10
    assert not [m for m in metinler if "oturum" in m.lower()]
    assert not [m for m in metinler if re.search(r"\b(kapalı|açık)\b", m.lower())]