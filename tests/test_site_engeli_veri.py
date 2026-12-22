"""Site engeli yeni tasarim VERI katmani: simgeler.py ve ListeSunucusu'nun yeni API'si (cihaz_ozeti, grup_satirlari,
cihaz_ayarla, ekle_tek, rozet_durumu, ders_icin_kapatildi, dinle/birak_dinle/tazele).
Sahte istemci kullanilir: yardimci, hosts, ProgramData ve derslik.db'ye dokunulmaz."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import simgeler as sg
from eklentiler.site_engeli import sunucu as sn
from eklentiler.site_engeli.sunucu import ListeSunucusu


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class SahteIstemci:
    def __init__(self, kurulu=True, kod=None):
        self.cagrilar = []
        self.kurulu = kurulu
        self.kod = kod                               # None: yardimci_durumu yok gibi davran (kurulum bilgisi)
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return self.kurulu

    def yardimci_durumu(self):
        kod = self.kod or (ist.TAMAM if self.kurulu else ist.KURULU_DEGIL)
        return {"kod": kod, "aktif": kod == ist.TAMAM, "bitis": None, "alan_sayisi": 0, "hata": None}


def _kur(kurulu=True, kod=None):
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(kurulu, kod), ayar=Ayar())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.s = ListeSunucusu(c.motor)
    return c


def _satir(c, kimlik):
    return next(r for r in c.s.grup_satirlari() if r["kimlik"] == kimlik)


def _son_alanlar(c):
    return next(x[1] for x in reversed(c.istemci.cagrilar) if x[0] == "engelle")


# ----------------------------------------------------------------------------- simgeler
@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("ad", ["kalkan", "telefon", "bilgisayar", "saat", "kure", "cop"])
@pytest.mark.parametrize("boyut", [12, 16, 32])
def test_simge_cizilir(app, ad, boyut):
    pm = sg.pixmap(ad, boyut, "#F5F5F7")
    img = pm.toImage()
    assert not pm.isNull()
    assert round(pm.width() / pm.devicePixelRatio()) == boyut
    boyali = [img.pixelColor(x, y) for x in range(img.width()) for y in range(img.height())
              if img.pixelColor(x, y).alpha() > 200]
    assert boyali, "simge boş çizildi"
    assert not sg.simge(ad, boyut, "#F5F5F7").isNull()


def test_simge_rengi_verilen_token(app):
    img = sg.pixmap("saat", 32, "#0A84FF").toImage()
    renkler = {img.pixelColor(x, y).name() for x in range(img.width()) for y in range(img.height())
               if img.pixelColor(x, y).alpha() == 255}
    assert renkler == {"#0a84ff"}


def test_simge_buyuk_siluet_ve_kesikli():
    assert 'viewBox="0 0 32 32"' in sg.svg_metni("telefon", 32, "#fff")
    assert 'viewBox="0 0 16 16"' in sg.svg_metni("telefon", 16, "#fff")
    assert 'viewBox="0 0 16 16"' in sg.svg_metni("kalkan", 32, "#fff")       # kalkanin buyugu yok
    assert 'stroke-dasharray="3 2.5"' in sg.svg_metni("bilgisayar", 32, "#fff", kesikli=True)
    assert "currentColor" not in sg.svg_metni("kalkan", 12, "#fff")


def test_simge_gecersiz_girdi():
    with pytest.raises(ValueError):
        sg.svg_metni("yok", 16, "#fff")
    metin = sg.svg_metni("saat", 16, '"/><script>x</script>')       # renk SVG'ye ham girmez
    assert "script" not in metin and sg._YEDEK_RENK.lower() in metin.lower()


# ----------------------------------------------------------------------------- grup_satirlari / cihaz_ozeti
def test_grup_satirlari_bicimi():
    c = _kur()
    r = c.s.grup_satirlari()
    assert [x["kimlik"] for x in r] == list(al.HAZIR_GRUPLAR)
    yt = r[0]
    assert set(yt) == {"kimlik", "ad", "harf", "alanlar", "hazir", "pc", "telefon", "bekleyen", "silindi"}
    assert yt["silindi"] is False
    assert yt["harf"] == "Y" and yt["hazir"] is True and "youtube.com" in yt["alanlar"]
    assert (yt["pc"], yt["telefon"]) == (False, True)                       # varsayilan: YouTube telefon
    assert (_satir(c, "x")["pc"], _satir(c, "x")["telefon"]) == (True, True)
    assert yt["bekleyen"] == {"pc": False, "telefon": False}


def test_harf_turkce():
    assert sn._harf("instagram") == "İ" and sn._harf("  ölçü") == "Ö" and sn._harf("...") == "?"


def test_cihaz_ozeti_ders_disi():
    c = _kur()
    o = c.s.cihaz_ozeti()
    assert o == {"pc": {"sayi": 3, "durum": "hazir"}, "telefon": {"sayi": 4, "durum": "hazir_degil"}}
    c.s.acik_ayarla(False)
    assert c.s.cihaz_ozeti()["pc"]["sayi"] == 0 and c.s.cihaz_ozeti()["telefon"]["sayi"] == 0


@pytest.mark.parametrize("kurulu,kod,beklenen", [
    (False, None, "kurulu_degil"), (True, ist.BEKLENIYOR, "bekleniyor"), (True, ist.YANIT_YOK, "sorun"),
    (True, ist.REDDETTI, "sorun"), (True, ist.HATA, "sorun"), (True, ist.TAMAM, "hazir")])
def test_cihaz_ozeti_pc_durumu(kurulu, kod, beklenen):
    c = _kur(kurulu, kod)
    assert c.s.cihaz_ozeti()["pc"]["durum"] == beklenen


def test_cihaz_ozeti_istemci_son_hatasi_sorun():
    c = _kur()
    c.istemci.son_hata = "dosya kullanımda"
    assert c.s.cihaz_ozeti()["pc"]["durum"] == "sorun"


# ----------------------------------------------------------------------------- cihaz_ayarla
@pytest.mark.parametrize("bas,cihaz,acik,hedef,aktif", [
    (("telefon", True), "pc", True, "ikisi", True),
    (("telefon", True), "telefon", False, "telefon", False),       # ikisi de bos: aktif False, hedef son degerinde
    (("ikisi", True), "telefon", False, "pc", True),
    (("ikisi", True), "pc", False, "telefon", True),
    (("pc", False), "telefon", True, "telefon", True),             # pasif siteye tek dugme: aktif + o cihaz
    (("telefon", False), "pc", True, "pc", True),
])
def test_cihaz_ayarla_model_eslemesi(bas, cihaz, acik, hedef, aktif):
    c = _kur()
    c.motor.liste.hedef_aktif_ayarla("youtube", *bas)
    assert c.s.cihaz_ayarla("youtube", cihaz, acik) is None                 # ders disi: hemen gecerli
    s = c.motor.liste.bul("youtube")
    assert (s["hedef"], s["aktif"]) == (hedef, aktif)


def test_cihaz_ayarla_tek_kayit_ve_gecersiz():
    c = _kur()
    surum = c.motor.liste.surum()
    c.s.cihaz_ayarla("youtube", "pc", True)
    assert c.motor.liste.surum() == surum + 1                               # hedef+aktif tek yazimda
    c.s.cihaz_ayarla("youtube", "pc", True)                                 # ayni durum: yazilmaz
    assert c.motor.liste.surum() == surum + 1
    assert c.s.cihaz_ayarla("olmayan", "pc", True) is None
    with pytest.raises(ValueError):
        c.s.cihaz_ayarla("youtube", "tablet", True)


def test_ders_sirasinda_pc_azaltma_bekler_artirma_hemen():
    c = _kur()
    c.motor.oturum_basladi()
    assert "instagram.com" in _son_alanlar(c)
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.BEKLEME_METNI
    assert _satir(c, "instagram")["pc"] is False                            # kullanicinin secimi kaydedildi
    assert _satir(c, "instagram")["bekleyen"] == {"pc": True, "telefon": False}
    assert "instagram.com" in _son_alanlar(c)                               # ama ders bitene dek engelli
    assert c.s.cihaz_ozeti()["pc"]["sayi"] == 3 and c.s.rozet_durumu()["sayi"] == 3
    # artirici: hemen
    assert c.s.cihaz_ayarla("youtube", "pc", True) is None
    assert "youtube.com" in _son_alanlar(c)
    assert _satir(c, "youtube")["bekleyen"]["pc"] is False
    # geri acmak bekleyeni kaldirir
    assert c.s.cihaz_ayarla("instagram", "pc", True) is None
    assert _satir(c, "instagram")["bekleyen"]["pc"] is False
    # ders bitince azaltma gecerli
    c.s.cihaz_ayarla("instagram", "pc", False)
    c.motor.oturum_bitti()
    assert _satir(c, "instagram")["bekleyen"] == {"pc": False, "telefon": False}
    assert c.istemci.cagrilar[-1] == ("temizle",)
    c.motor.oturum_basladi()
    assert "instagram.com" not in _son_alanlar(c)


def test_ders_sirasinda_telefon_azaltma_bekler():
    c = _kur()
    c.motor.oturum_basladi()
    assert c.s.cihaz_ayarla("youtube", "telefon", False) == sn.BEKLEME_METNI
    assert _satir(c, "youtube")["bekleyen"] == {"pc": False, "telefon": True}
    assert c.s.cihaz_ozeti()["telefon"]["sayi"] == 4
    assert "YouTube" in [x["ad"] for x in c.motor.paylasim_ozeti()["liste"]]
    assert c.s.cihaz_ayarla("tiktok", "telefon", True) is None              # zaten acik: artirici degil, bekleme yok


def test_silinen_site_ders_bitene_dek_sayilir():
    c = _kur()
    c.motor.oturum_basladi()
    c.s.sil("tiktok")
    assert "tiktok.com" in _son_alanlar(c)
    assert c.s.rozet_durumu()["sayi"] == 3
    assert c.motor.bekleyen_cihazlar()["tiktok"]["pc"] is True
    r = _satir(c, "tiktok")                                                 # silindi satiri: sayilar satirlarla tutarli
    assert r["silindi"] is True and (r["pc"], r["telefon"]) == (False, False)
    assert r["bekleyen"] == {"pc": True, "telefon": True} and r["ad"] == "TikTok" and r["hazir"] is True
    assert sum(1 for x in c.s.grup_satirlari() if x["pc"] or x["bekleyen"]["pc"]) == c.s.cihaz_ozeti()["pc"]["sayi"]
    assert c.s.cihaz_ayarla("tiktok", "pc", True) is None                   # silinmis: degisiklik yok
    c.motor.oturum_bitti()
    assert c.s.rozet_durumu()["sayi"] == 2
    assert all(not x["silindi"] for x in c.s.grup_satirlari())


def test_ana_anahtar_ders_sirasinda_kapatilinca_rozet_acik_kalir():
    c = _kur()
    c.motor.oturum_basladi()
    c.s.acik_ayarla(False)
    r = c.s.rozet_durumu()
    assert r["tur"] == "engelli" and r["sayi"] == 3
    assert all(x["bekleyen"]["pc"] for x in c.s.grup_satirlari() if x["kimlik"] != "youtube")


def test_kapatilinca_bekleyen_temizlenir():
    c = _kur()
    c.motor.oturum_basladi()
    c.s.cihaz_ayarla("x", "pc", False)
    c.s.kapatma_baslat()
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    assert c.s.kapatma_onayla()
    assert c.s.ders_icin_kapatildi()
    assert not any(x["bekleyen"]["pc"] or x["bekleyen"]["telefon"] for x in c.s.grup_satirlari())
    assert c.s.cihaz_ayarla("instagram", "pc", False) is None              # engel yok: bekleme yok


# ----------------------------------------------------------------------------- ekle_tek
def test_ekle_tek_ad_ilk_alan_hedef_ikisi():
    c = _kur()
    assert c.s.ekle_tek("https://www.Twitch.tv/oyun") == (True, al.ekleme_notu(["twitch.tv"]))
    s = c.motor.liste.siteler()[-1]
    assert s["ad"] == "twitch.tv" and s["alanlar"] == ["twitch.tv"] and s["hedef"] == "ikisi" and s["aktif"]


def test_ekle_tek_hatalar():
    c = _kur()
    ok, m = c.s.ekle_tek("")
    assert not ok and m
    ok, m = c.s.ekle_tek("microsoft.com")                                   # korumali
    assert not ok and m
    ok, m = c.s.ekle_tek("youtube.com")
    assert (ok, m) == (False, sn.ZATEN_VAR)
    assert c.s.ekle_tek("reddit.com")[0]
    assert c.s.ekle_tek("reddit.com") == (False, sn.ZATEN_VAR)


def test_ekle_tek_ders_sirasinda_hemen_engeller():
    c = _kur()
    c.motor.oturum_basladi()
    c.s.ekle_tek("reddit.com")
    assert "reddit.com" in _son_alanlar(c)


# ----------------------------------------------------------------------------- rozet / kapatildi
def test_rozet_halleri():
    c = _kur()
    r = c.s.rozet_durumu()
    assert r == {"tur": "kapali", "sayi": 3, "bitis": None, "metin": sn.ROZET_METINLERI["kapali"]}
    c.motor.oturum_basladi()
    r = c.s.rozet_durumu()
    assert r["tur"] == "engelli" and r["metin"] == "Site engeli açık · 3 site"
    c.istemci.kod = ist.YANIT_YOK
    assert c.s.rozet_durumu()["tur"] == "sorun"
    c.istemci.kod = ist.BEKLENIYOR
    assert c.s.rozet_durumu()["tur"] == "engelli"
    assert not c.s.ders_icin_kapatildi()
    c.s.kapatma_baslat()
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    c.s.kapatma_onayla()
    r = c.s.rozet_durumu()
    assert r["tur"] == "kapali" and r["metin"] == sn.ROZET_METINLERI["elle"]
    c.motor.oturum_bitti()
    assert not c.s.ders_icin_kapatildi()
    assert c.s.rozet_durumu()["metin"] == sn.ROZET_METINLERI["kapali"]


def test_rozet_kurulu_degil():
    c = _kur(kurulu=False)
    assert c.s.rozet_durumu()["tur"] == "kurulu_degil"
    c.motor.oturum_basladi()
    assert c.s.rozet_durumu()["tur"] == "kurulu_degil"


# ----------------------------------------------------------------------------- dinleyiciler
def test_dinle_birak_dinle():
    c = _kur()
    sayac = []
    fn = lambda: sayac.append(1)                                            # noqa: E731
    c.s.dinle(fn)
    c.s.dinle(fn)                                                           # ikinci kez eklenmez
    c.s.cihaz_ayarla("youtube", "pc", True)
    assert len(sayac) == 1
    c.s.ekle_tek("reddit.com")
    assert len(sayac) == 2
    c.s.birak_dinle(fn)
    c.s.birak_dinle(fn)                                                     # yoksa sorun degil
    c.s.sil("youtube")
    assert len(sayac) == 2


def test_dinleyici_hatasi_digerlerini_bozmaz():
    c = _kur()
    cagrildi = []

    def silinmis():
        raise RuntimeError("Internal C++ object already deleted")

    def bozuk():
        raise ValueError("x")

    c.s.dinle(silinmis)
    c.s.dinle(bozuk)
    c.s.dinle(lambda: cagrildi.append(1))
    c.s.acik_ayarla(False)
    assert cagrildi == [1]
    assert silinmis not in c.s.dinleyiciler and bozuk in c.s.dinleyiciler


def test_tazele_yalniz_degisince_bildirir_ve_yenileme_tetikler():
    c = _kur()
    sayac = []
    c.s.dinle(lambda: sayac.append(1))
    c.s.tazele()
    sayac.clear()
    assert c.s.tazele() is False and sayac == []
    c.istemci.kod = ist.YANIT_YOK                                           # yardimci durumu degisti
    c.motor.yenile()                                                        # 60 sn yenilemesi tazele'yi cagirir
    assert sayac == [1]
    c.motor.yenile()
    assert sayac == [1]


def test_mevcut_api_korunur():
    c = _kur()
    for ad in ("satirlar", "ekle", "bilgi_notu", "sil", "hedef_ayarla", "aktif_ayarla", "hazirlari_geri_yukle", "acik",
               "acik_ayarla", "kapatma_dugmesi_gorunur", "durum_metni", "kapatma_baslat", "kapatma_kalan_sn",
               "kapatma_mumkun", "kapatma_metni", "kapatma_onayla", "kapatma_iptal"):
        assert callable(getattr(c.s, ad))
    assert c.s.BEKLEME_SN == mt.KAPATMA_BEKLEME_SN and isinstance(c.s.dinleyiciler, list)


def test_kelime_sozlugu_sunucu_metinleri():
    """Duzeltme turu 1 sozlugu: kullanici metinlerinde 'oturum' yok; bekleyen azaltma metni tek."""
    c = _kur()
    c.motor.oturum_basladi()
    c.s.cihaz_ayarla("x", "pc", False)
    metinler = [c.s.durum_metni(), c.s.bilgi_notu(), c.s.kapatma_metni(), c.motor.neden, sn.SINIR_UYARISI,
                *sn.ROZET_METINLERI.values()]
    assert sn.AZALTMA_NOTU == sn.BEKLEME_METNI == "Ders bitince geçerli olacak"
    assert c.s.bilgi_notu() == sn.BEKLEME_METNI and sn.BEKLEME_METNI in c.s.durum_metni()
    assert not [m for m in metinler if "oturum" in m.lower()]
    c.s.kapatma_baslat()
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    c.s.kapatma_onayla()
    assert "oturum" not in (c.s.kapatma_metni() + c.motor.neden).lower()
    c2 = _kur()
    c2.s.acik_ayarla(False)
    c2.motor.oturum_basladi()
    assert c2.motor.neden == "Site engeli kullanılmıyor." and "oturum" not in c2.s.durum_metni().lower()
