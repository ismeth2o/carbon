"""Site engeli eklentisi (Python tarafi): alan adi dogrulama, hazir gruplar, site listesi modeli, imzali istek
istemcisi, oturum karar motoru (sureli izin, 30 sn + onayli kapatma), olay baglantisi ve gecici arayuz.
Yardimci (SYSTEM gorevi) burada CALISTIRILMAZ; istemci yalniz tmp_path altindaki sahte ProgramData klasorune yazar.
Gercek hosts dosyasina, kayit defterine ve derslik.db'ye dokunulmaz."""
import hashlib
import hmac
import importlib
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import model as md
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu

KOK = Path(__file__).resolve().parent.parent
ANAHTAR_HEX = "ab" * 32


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def kayitlar():
    from ui import ayar_bolumleri as ab
    kopya = list(ab.AYAR_BOLUMLERI)
    yield
    ab.AYAR_BOLUMLERI[:] = kopya
    oy.varsayilan().temizle()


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
    def __init__(self, kurulu=True):
        self.cagrilar = []
        self.kurulu = kurulu
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return self.kurulu

    def son(self):
        return self.cagrilar[-1] if self.cagrilar else None


def _motor(ayar=None, mod="bos", kurulu=True):
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(kurulu), ayar=ayar if ayar is not None else Ayar(),
                        mod=[mod])
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat, mod_f=lambda: c.mod[0])
    return c


def _kurulu_klasor(tmp_path):
    k = tmp_path / "OpusSiteEngel"
    (k / "istek").mkdir(parents=True)
    (k / "anahtar.txt").write_text(ANAHTAR_HEX + "\r\n", encoding="ascii")
    return k


# ----------------------------------------------------------------------------- alan adlari
@pytest.mark.parametrize("girdi,beklenen", [
    ("YouTube.com", "youtube.com"),
    ("https://www.reddit.com/r/x?y=1", "www.reddit.com"),
    ("ornek.com.", "ornek.com"),
    ("ornek.com:8080", "ornek.com"),
    ("çiçek.com", "çiçek.com".encode("idna").decode()),
    ("a-b.co.uk", "a-b.co.uk"),
])
def test_gecerli_alanlar(girdi, beklenen):
    assert al.alan_adi_dogrula(girdi) == (True, beklenen)


@pytest.mark.parametrize("girdi", [
    "", "   ", "localhost", "ornek", "1.2.3.4", "::1", "[::1]:80", "*.ornek.com", "kullanici@ornek.com",
    "-ornek.com", "ornek-.com", "orn ek.com", "ornek.c0m", "ornek..com", "a" * 64 + ".com", "ornek.com\nevil.com",
    "ornek.com:abc", "update.microsoft.com", "windowsupdate.com", "fbcdn.net", "www.googlevideo.com", "google.com",
    "c:\\windows", "ornek_alt.com", None,
])
def test_gecersiz_ya_da_korumali_alanlar(girdi):
    ok, mesaj = al.alan_adi_dogrula(girdi)
    assert not ok and isinstance(mesaj, str) and mesaj


def test_paylasilan_altyapi_alt_alanlari_varsayilan_red_yalniz_izin_listesi():
    for a in al.IZINLI_ALT_ALANLAR:
        assert al.alan_adi_dogrula(a) == (True, a)
    for a in ("accounts.google.com", "dl.google.com", "update.googleapis.com", "fonts.gstatic.com", "web.whatsapp.com",
              "mmg.whatsapp.net", "static.xx.fbcdn.net", "x.cloudfront.net", "ocsp.pki.goog", "ocsp.usertrust.com",
              "download.mozilla.org", "az764295.vo.msecnd.net", "foo.azureedge.net", "update.eset.com",
              "fonts.googleapis.com"):
        assert al.alan_adi_dogrula(a)[0] is False, a


@pytest.mark.parametrize("girdi", ["İNSTAGRAM.COM", "İnstagram.com", "INSTAGRAM.COM"])
def test_turkce_buyuk_i_duz_i_olur(girdi):
    assert al.alan_adi_dogrula(girdi) == (True, "instagram.com")


def test_hazir_gruplar_paylasilan_altyapi_icermez_ve_gecerli():
    beklenen = {"youtube": al.HEDEF_TELEFON, "instagram": al.HEDEF_IKISI, "x": al.HEDEF_IKISI,
                "tiktok": al.HEDEF_IKISI}
    assert {k: g["hedef"] for k, g in al.HAZIR_GRUPLAR.items()} == beklenen
    for g in al.HAZIR_GRUPLAR.values():
        for a in g["alanlar"]:
            assert al.alan_adi_dogrula(a) == (True, a), a
            assert a not in ("fbcdn.net", "googlevideo.com", "gstatic.com", "googleapis.com", "whatsapp.net")


def test_genislet_yaygin_alt_alanlar_tekrarsiz_ve_sinirli():
    g = al.genislet(["youtube.com", "www.youtube.com", "i.ytimg.com", "bozuk", "update.microsoft.com"])
    assert g[:4] == ["youtube.com", "www.youtube.com", "m.youtube.com", "mobile.youtube.com"]
    assert "i.ytimg.com" in g and "www.i.ytimg.com" not in g
    assert len(g) == len(set(g)) and not any("microsoft" in a or a == "bozuk" for a in g)
    cok = al.genislet([f"site{i}.com" for i in range(400)])
    assert len(cok) == al.EN_FAZLA_ALAN


def test_alanlari_ayristir():
    g, h = al.alanlari_ayristir("reddit.com, redd.it\nreddit.com; www.reddit.com")
    assert g == ["reddit.com", "redd.it", "www.reddit.com"] and h == []
    g, h = al.alanlari_ayristir("reddit.com, 1.1.1.1")
    assert g == ["reddit.com"] and h


# ----------------------------------------------------------------------------- model
def test_varsayilan_liste_ve_pc_alanlari():
    liste = md.SiteListesi(Ayar())
    s = liste.siteler()
    assert [x["kimlik"] for x in s] == ["youtube", "instagram", "x", "tiktok"]
    pc = liste.pc_alanlari()
    assert "instagram.com" in pc and "tiktok.com" in pc and "x.com" in pc
    assert "youtube.com" not in pc                       # YouTube varsayilan: yalniz telefon
    assert [x["ad"] for x in liste.telefon_listesi()] == ["YouTube", "Instagram", "X / Twitter", "TikTok"]


def test_model_ekle_sil_hedef_aktif_surum():
    a = Ayar()
    liste = md.SiteListesi(a)
    ok, _ = liste.ekle("Reddit", "reddit.com, redd.it", al.HEDEF_PC)
    assert ok and liste.surum() == 1
    r = liste.bul("reddit")
    assert r["alanlar"] == ["reddit.com", "redd.it"] and r["hedef"] == "pc" and r["aktif"] and r["hazir"] is None
    assert liste.ekle("Reddit", "old.reddit.com", "pc")[0] and liste.bul("reddit_2") is not None
    assert liste.ekle("YouTube", "ornek.org", "pc")[0] and liste.bul("youtube_2") is not None   # hazir kimlik korunur
    assert liste.ekle("Kotu", "1.2.3.4", "pc") == (False, "IP adresi eklenemez; alan adı yaz (ör. ornek.com).")
    assert not liste.ekle("Kotu", "kotu.com", "tablet")[0]
    assert not liste.ekle("Bos", "  ", "pc")[0]
    assert liste.hedef_ayarla("youtube", al.HEDEF_IKISI) and "youtube.com" in liste.pc_alanlari()
    assert not liste.hedef_ayarla("youtube", "tablet")
    assert liste.aktif_ayarla("youtube", False) and "youtube.com" not in liste.pc_alanlari()
    assert liste.sil("instagram") and liste.bul("instagram") is None and not liste.sil("instagram")
    assert liste.hazir_gruplari_geri_yukle() == 1 and liste.bul("instagram")["hedef"] == al.HEDEF_IKISI
    assert liste.hazir_gruplari_geri_yukle() == 0
    s0 = liste.surum()
    assert not liste.aktif_ayarla("yok_boyle", True) and liste.surum() == s0


def test_model_bozuk_ayar_dogrulanir():
    a = Ayar(siteler=[
        {"kimlik": "iyi", "ad": "İyi", "alanlar": ["iyi.com", "1.2.3.4", "microsoft.com"], "hedef": "pc"},
        {"kimlik": "../kotu", "ad": "x", "alanlar": ["kotu.com"]},
        {"kimlik": "bos", "alanlar": ["update.microsoft.com"]},
        {"kimlik": "iyi", "alanlar": ["tekrar.com"]},
        "metin", None, {"kimlik": "hedefsiz", "alanlar": "tek.com"},
        {"kimlik": "garip", "alanlar": ["garip.com"], "hedef": "uzay", "aktif": "0"},
    ], surum="bozuk")
    liste = md.SiteListesi(a)
    s = liste.siteler()
    assert [x["kimlik"] for x in s] == ["iyi", "garip"]
    assert s[0]["alanlar"] == ["iyi.com"] and s[1]["hedef"] == al.HEDEF_IKISI and s[1]["aktif"] is False
    assert liste.surum() == 0


def test_paylasim_ozeti_asama2_bicimi():
    liste = md.SiteListesi(Ayar())
    o = liste.paylasim_ozeti(True, 1_800_000_180)
    assert set(o) == {"aktif", "bitis_zamani", "liste", "surum"}
    assert o["aktif"] is True and o["bitis_zamani"] == 1_800_000_180 and o["surum"] == 0
    assert liste.paylasim_ozeti(False, 123)["bitis_zamani"] is None


# ----------------------------------------------------------------------------- istemci
def test_istemci_kurulu_degilse_yazmaz(tmp_path):
    i = ist.YardimciIstemcisi(klasor=tmp_path / "yok", saat=Saat())
    assert not i.kurulu_mu()
    assert i.engelle(["ornek.com"], 180) is False and i.son_hata
    assert not (tmp_path / "yok").exists()


def test_istemci_bozuk_anahtar_kurulu_sayilmaz(tmp_path):
    k = _kurulu_klasor(tmp_path)
    (k / "anahtar.txt").write_text("zz" * 32, encoding="ascii")
    assert not ist.YardimciIstemcisi(klasor=k).kurulu_mu()


def test_istemci_imzali_sureli_istek(tmp_path):
    k = _kurulu_klasor(tmp_path)
    saat = Saat()
    i = ist.YardimciIstemcisi(klasor=k, saat=saat)
    assert i.kurulu_mu()
    assert i.engelle(["Instagram.com", "1.2.3.4", "update.microsoft.com"], 99999)
    istek = json.loads((k / "istek" / "istek.json").read_text(encoding="ascii"))
    assert set(istek) == {"surum", "sira", "komut", "bitis", "alanlar", "imza"}
    assert istek["komut"] == "engelle" and istek["surum"] == 1
    assert istek["bitis"] == int(saat.t) + ist.EN_UZUN_IZIN_SN          # 900 sn ile sinirli
    assert istek["alanlar"] == ["instagram.com", "www.instagram.com", "m.instagram.com", "mobile.instagram.com"]
    metin = f"1|{istek['sira']}|engelle|{istek['bitis']}|{','.join(istek['alanlar'])}"
    assert istek["imza"] == hmac.new(bytes.fromhex(ANAHTAR_HEX), metin.encode(), hashlib.sha256).hexdigest()
    assert istek["sira"] == int(saat.t * 1000)
    ilk = istek["sira"]
    assert i.temizle()                                    # ayni saatte bile sira artar
    t = json.loads((k / "istek" / "istek.json").read_text(encoding="ascii"))
    assert t["komut"] == "temizle" and t["alanlar"] == [] and t["bitis"] == 0 and t["sira"] == ilk + 1
    assert t["imza"] == hmac.new(bytes.fromhex(ANAHTAR_HEX), f"1|{ilk + 1}|temizle|0|".encode(),
                                 hashlib.sha256).hexdigest()
    assert [p.name for p in (k / "istek").iterdir()] == ["istek.json"]   # gecici dosya kalmadi


def test_istemci_bos_liste_temizle_gonderir(tmp_path):
    k = _kurulu_klasor(tmp_path)
    i = ist.YardimciIstemcisi(klasor=k, saat=Saat())
    assert i.engelle(["bozuk"], 180)
    assert json.loads((k / "istek" / "istek.json").read_text())["komut"] == "temizle"


def test_istemci_durum_okur(tmp_path):
    k = _kurulu_klasor(tmp_path)
    i = ist.YardimciIstemcisi(klasor=k)
    assert i.durum() is None
    (k / "durum.json").write_text('{"aktif": true, "bitis": 5}', encoding="utf-8")
    assert i.durum() == {"aktif": True, "bitis": 5}
    (k / "durum.json").write_text("[bozuk", encoding="utf-8")
    assert i.durum() is None


def test_varsayilan_klasor_programdata(monkeypatch):
    monkeypatch.setenv("ProgramData", r"D:\PD")
    assert ist.varsayilan_klasor() == Path(r"D:\PD") / "OpusSiteEngel"


# ----------------------------------------------------------------------------- motor
def test_oturum_basinda_engel_bitince_temizle():
    c = _motor()
    assert not c.motor.uygula()
    assert c.istemci.cagrilar == []                       # gereksizken tekrar temizle gonderilmez
    assert c.motor.oturum_basladi({"oturum_id": 1})
    kom, alanlar, sure = c.istemci.son()
    assert kom == "engelle" and sure == mt.SURELI_IZIN_SN and "instagram.com" in alanlar
    assert "youtube.com" not in alanlar
    assert c.motor.bitis_zamani == int(c.saat.t) + mt.SURELI_IZIN_SN
    n = len(c.istemci.cagrilar)
    c.motor.uygula()
    assert len(c.istemci.cagrilar) == n                   # ayni durumda tekrar gonderilmez
    assert not c.motor.oturum_bitti({"oturum_id": 1})
    assert c.istemci.son() == ("temizle",) and c.motor.bitis_zamani is None


def test_duraklatma_ve_mola_engeli_kaldirmaz(app, tmp_path):
    c = _motor()
    eklenti = importlib.import_module("eklentiler.site_engeli.eklenti")
    yol = oy.OlayYolu()
    bilgi = ey.EklentiBilgisi(kimlik="site_engeli", yol=tmp_path, izinler=["site_engelleme"])
    baglam = ey.EklentiBaglami(bilgi, yol, None, ey.ServisKaydi(), Ayar())
    m = eklenti.kur(baglam, istemci=c.istemci, saat=c.saat)
    try:
        yol.yayinla(oy.OTURUM_BASLADI, {"oturum_id": 1, "ders_id": 2})
        assert m.engel_aktif() and c.istemci.son()[0] == "engelle"
        n = len(c.istemci.cagrilar)
        yol.yayinla(oy.OTURUM_DURAKLATILDI, {"oturum_id": 1, "ders_id": 2, "neden": "kullanici"})
        yol.yayinla(oy.MOLA_BASLADI, {"tur": "mola", "ders_id": 2, "sure_sn": 300})
        assert m.engel_aktif() and len(c.istemci.cagrilar) == n
        yol.yayinla(oy.OTURUM_BITTI, {"oturum_id": 1, "ders_id": 2, "net_sn": 60})
        assert not m.engel_aktif() and c.istemci.son() == ("temizle",)
        yol.yayinla(oy.OTURUM_BASLADI, {"oturum_id": 3, "ders_id": 2})
        assert m.zamanlayici.isActive() and m.zamanlayici.interval() == mt.YENILEME_SN * 1000
        c.saat.t += 10
        yol.yayinla(oy.UYGULAMA_KAPANIYOR, {})            # oturumda kapanis: temizle yok, son sureli yenileme
        assert c.istemci.son()[0] == "engelle" and c.istemci.son()[2] == mt.SURELI_IZIN_SN
        assert m.bitis_zamani == int(c.saat.t) + mt.SURELI_IZIN_SN
        n = len(c.istemci.cagrilar)
    finally:
        baglam.geri_al()
    assert not m.zamanlayici.isActive() and len(c.istemci.cagrilar) == n   # birak bir kez; temizle gitmez
    assert ("temizle",) not in c.istemci.cagrilar[-1:]
    assert yol.dinleyici_sayisi(oy.OTURUM_BASLADI) == 0


def test_sureli_izin_yenilenir():
    c = _motor()
    c.motor.oturum_basladi()
    c.saat.t += mt.YENILEME_SN
    assert c.motor.yenile()
    assert c.istemci.son()[0] == "engelle" and c.motor.bitis_zamani == int(c.saat.t) + mt.SURELI_IZIN_SN
    c.motor.oturum_bitti()
    n = len(c.istemci.cagrilar)
    assert not c.motor.yenile() and len(c.istemci.cagrilar) == n     # oturum yokken yenileme gonderilmez


def test_oturumda_artirma_hemen_azaltma_oturum_sonunda():
    c = _motor()
    c.motor.oturum_basladi()
    s = ListeSunucusu(c.motor)
    assert s.ekle("Reddit", "reddit.com", "pc")[0]
    assert "reddit.com" in c.istemci.son()[1]                     # artirma hemen
    for k in ("instagram", "x", "tiktok", "reddit"):
        s.aktif_ayarla(k, False)
    assert ("temizle",) not in c.istemci.cagrilar and c.motor.engel_aktif()
    assert "instagram.com" in c.motor.etkin_alanlar() and c.motor.bekleyen_azaltma_var_mi()
    assert "Ders bitince geçerli olacak" in s.bilgi_notu() and "Ders bitince geçerli olacak" in s.durum_metni()
    c.motor.oturum_bitti()
    assert c.istemci.son() == ("temizle",)
    c.motor.oturum_basladi()                                       # sonraki oturumda azaltma gecerli
    assert not c.motor.engel_aktif() and c.motor.neden == "Bilgisayar için etkin site yok."


def test_eklenti_anahtari_oturumda_kapatilinca_oturum_sonunda_gecerli():
    c = _motor()
    c.motor.acik_ayarla(False)
    c.motor.oturum_basladi()
    assert not c.motor.engel_aktif() and c.motor.neden == "Site engeli kullanılmıyor."
    c.motor.acik_ayarla(True)                                      # oturumda acmak (artirma) hemen
    assert c.istemci.son()[0] == "engelle"
    c.motor.acik_ayarla(False)                                     # oturumda kapatmak: oturum sonunda
    assert c.istemci.son()[0] == "engelle" and c.motor.engel_aktif()
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()
    assert c.istemci.son() == ("temizle",) and c.motor.neden == "Site engeli kullanılmıyor."


def test_kapatma_30_sn_ve_onay_gerekir():
    c = _motor()
    assert not c.motor.kapatma_baslat()                   # oturum yokken kapatilacak bir sey yok
    c.motor.oturum_basladi()
    assert not c.motor.kapatma_onayla()                   # baslatilmadan olmaz
    assert c.motor.kapatma_baslat() and c.motor.kapatma_kalan_sn() == 30
    c.saat.t += 29
    assert c.motor.kapatma_kalan_sn() == 1 and not c.motor.kapatma_onayla() and c.motor.engel_aktif()
    c.motor.kapatma_baslat()                              # ikinci basma sayaci sifirlamaz
    assert c.motor.kapatma_kalan_sn() == 1
    c.saat.t += 1
    assert c.motor.kapatma_onayla() and not c.motor.engel_aktif()
    assert c.istemci.son() == ("temizle",) and c.motor.neden == "Bu ders için engeli kapattın."
    c.saat.t += 60
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",)
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()                              # sonraki oturumda engel geri gelir
    assert c.istemci.son()[0] == "engelle"


def test_kapatma_iptal_sayaci_sifirlar():
    c = _motor()
    c.motor.oturum_basladi()
    c.motor.kapatma_baslat()
    c.saat.t += 31
    c.motor.kapatma_iptal()
    assert not c.motor.kapatma_onayla() and c.motor.engel_aktif()


def test_acilista_suren_oturum_algilanir_yoksa_temizlenir():
    c = _motor(mod="duraklama")
    c.motor.uygulama_acildi()
    assert c.motor.oturum_aktif and c.istemci.son()[0] == "engelle"
    m = _motor(mod="mola")                                         # oturumsuz mola: engel yok
    m.motor.uygulama_acildi()
    assert not m.motor.oturum_aktif
    m2 = _motor(mod="mola")                                        # oturum icinde mola: engel var
    m2.motor._oturum_var_f = lambda: True
    m2.motor.uygulama_acildi()
    assert m2.motor.oturum_aktif and m2.istemci.son()[0] == "engelle"
    c2 = _motor(mod="bos")
    c2.motor.uygulama_acildi()
    assert not c2.motor.oturum_aktif and c2.istemci.son() == ("temizle",)


def test_mod_okunamazsa_bos_sayilir():
    c = _motor()
    c.motor._mod_f = lambda: 1 / 0
    c.motor.uygulama_acildi()
    assert not c.motor.oturum_aktif


def test_istemci_hatasi_uygulamayi_bozmaz():
    c = _motor()

    def patla(*_a):
        raise OSError("disk")
    c.istemci.engelle = patla
    assert c.motor.oturum_basladi() is True               # hata yutulur, loglanir


def test_motor_paylasim_ozeti():
    c = _motor()
    assert c.motor.paylasim_ozeti()["aktif"] is False
    c.motor.oturum_basladi()
    o = c.motor.paylasim_ozeti()
    assert o["aktif"] and o["bitis_zamani"] == int(c.saat.t) + mt.SURELI_IZIN_SN
    assert [x["ad"] for x in o["liste"]][0] == "YouTube"


# ----------------------------------------------------------------------------- eklenti bilgisi / arayuz
def test_eklenti_bilgisi_ast_ile_okunur():
    b = ey.bilgi_oku(KOK / "eklentiler" / "site_engeli" / "__init__.py")
    assert b["ad"] == "Site engeli" and b["izinler"] == ["site_engelleme"]


def test_sunucu_durum_metni_kurulu_degil():
    c = _motor(kurulu=False)
    s = ListeSunucusu(c.motor)
    assert "yardımcı henüz kurulmadı" in s.durum_metni()
    assert not s.kapatma_dugmesi_gorunur()
    c.motor.oturum_basladi()
    assert s.kapatma_dugmesi_gorunur() and "yardımcı kurulunca" in s.durum_metni()
    c.istemci.kurulu = True
    assert "engelli" in s.durum_metni() and "kurulmadı" not in s.durum_metni()


def test_ayar_bolumu_ekle_hedef_aktif_sil(app):
    # Yeni Ayarlar arayuzu (spec-I): liste/hedef menusu/"Etkin" yerine kutucuk + cihaz dugmeleri, tek girdi, satirda sil.
    from eklentiler.site_engeli.gorunum import SiteAyarBolumu
    c = _motor()
    s = ListeSunucusu(c.motor)
    w = SiteAyarBolumu(s)
    assert len(w._kutucuklar) == 4 and not w._satirlar and not w.btn_kapat.isVisibleTo(w)
    w.txt_site.setText("reddit.com, 10.0.0.1")
    w._ekle()
    assert not w._satirlar and w.lbl_hata.text().startswith("IP adresi")
    w.txt_site.setText("reddit.com")
    w._ekle()
    assert len(w._satirlar) == 1 and w.txt_site.text() == "" and c.ayar["siteler"][-1]["hedef"] == "ikisi"
    yt = w._kutucuklar["youtube"].cihazlar.dugmeler          # YouTube: hazir hedef telefon
    yt["pc"].click()
    yt["telefon"].click()
    assert c.motor.liste.bul("youtube")["hedef"] == "pc" and c.motor.liste.bul("youtube")["aktif"]
    yt["pc"].click()
    assert not c.motor.liste.bul("youtube")["aktif"] and w._kutucuklar["youtube"].ozet_metni.endswith("Engel yok")
    kimlik = next(iter(w._satirlar))
    w._satirlar[kimlik].btn_sil.click()
    assert not w._satirlar and c.motor.liste.bul(kimlik) is None
    c.motor.oturum_basladi()
    w.yenile()
    assert w.btn_kapat.isVisibleTo(w)


def _kapatma_onaya_getir(p, c):
    c.saat.t += 30
    p._sayim_bitti()                                      # halka bosaldi -> "karar"
    p.btn_ikincil.click()                                 # -> "onay"
    assert p.hal == "onay"
    p._onay_zamani -= 1                                   # cift tik korumasini gec


def test_kapatma_penceresi_geri_sayim_ve_onay(app):
    # Kapatma penceresi gorunum_ders'e tasindi (spec-II); ayni davranis: 30 sn dolmadan ve son onay olmadan engel kalkmaz.
    from eklentiler.site_engeli.gorunum_ders import KapatmaPenceresi
    c = _motor()
    c.motor.oturum_basladi()
    s = ListeSunucusu(c.motor)
    p = KapatmaPenceresi(s, sure_ms=60_000)
    assert p.hal == "sayim" and not p.btn_ikincil.isEnabled()
    p.btn_ikincil.click()
    assert c.motor.engel_aktif()
    p._hal_uygula("onay")                                 # arayuz atlatilsa bile motor 30 sn dolmadan reddeder
    p._onay_zamani -= 1
    p.btn_ikincil.click()
    assert c.motor.engel_aktif()
    p = KapatmaPenceresi(s, sure_ms=60_000)
    _kapatma_onaya_getir(p, c)
    p.reject()                                            # onay verilmezse engel kalir
    assert c.motor.engel_aktif()
    p = KapatmaPenceresi(s, sure_ms=60_000)
    _kapatma_onaya_getir(p, c)
    p.btn_ikincil.click()
    assert not c.motor.engel_aktif() and c.istemci.son() == ("temizle",)


def test_kapatma_penceresi_vazgec(app):
    from eklentiler.site_engeli.gorunum_ders import KapatmaPenceresi
    c = _motor()
    c.motor.oturum_basladi()
    p = KapatmaPenceresi(ListeSunucusu(c.motor))
    p.reject()
    assert not c.motor.kapatma_bekliyor() and c.motor.engel_aktif()


# ----------------------------------------------------------------------------- duzeltme turu 1
def test_mod_bos_gorulunce_oturum_biter_mod_bilgisi_yoksa_olaylara_guvenilir():
    c = _motor(mod="calisma")
    c.motor.oturum_basladi()
    c.mod[0] = "duraklama"
    c.motor.yenile()
    assert c.motor.engel_aktif()
    c.mod[0] = "bos"
    c.motor.yenile()
    assert not c.motor.oturum_aktif and c.istemci.son() == ("temizle",)
    d = _motor(mod="bos")                                          # mod hic bos disi gorulmedi
    d.motor.oturum_basladi()
    d.motor.yenile()
    assert d.motor.engel_aktif() and d.istemci.son()[0] == "engelle"


def test_basarisiz_engelle_yenilemede_tekrar_gonderilir():
    c = _motor()
    sonuc = [False]
    eski = c.istemci.engelle
    c.istemci.engelle = lambda a, s: (eski(a, s), sonuc[0])[1]
    c.motor.oturum_basladi()
    assert not c.motor.engel_gonderildi and c.motor.bitis_zamani is None
    n = len(c.istemci.cagrilar)
    c.motor.uygula()                                               # basarisiz oldugu icin tekrar dener
    assert len(c.istemci.cagrilar) == n + 1
    sonuc[0] = True
    c.motor.yenile()
    assert c.motor.engel_gonderildi


def test_istemci_replace_kisa_sureli_kilitte_yeniden_dener(tmp_path, monkeypatch):
    k = _kurulu_klasor(tmp_path)
    uyumalar = []
    i = ist.YardimciIstemcisi(klasor=k, saat=Saat(), uyu=uyumalar.append)
    gercek = os.replace
    kalan = [2]

    def kilitli(a, b):
        if kalan[0]:
            kalan[0] -= 1
            raise PermissionError(5, "Erişim engellendi")
        return gercek(a, b)
    monkeypatch.setattr(ist.os, "replace", kilitli)
    assert i.engelle(["ornek.com"], 180) is True and len(uyumalar) == 2
    kalan[0] = 99
    assert i.temizle() is False and len(uyumalar) == 2 + ist.YAZMA_DENEME - 1


def _durum_yaz(k, **d):
    (k / "durum.json").write_text(json.dumps(d), encoding="utf-8")


def test_yardimci_durumu_gercek_yanita_dayanir(tmp_path):
    k = _kurulu_klasor(tmp_path)
    mono = Saat(100.0)
    saat = Saat()
    i = ist.YardimciIstemcisi(klasor=k, saat=saat, monoton=mono)
    assert ist.YardimciIstemcisi(klasor=tmp_path / "yok").yardimci_durumu()["kod"] == ist.KURULU_DEGIL
    assert i.yardimci_durumu()["kod"] == ist.BEKLENIYOR             # henuz istek yok, durum.json yok
    i.engelle(["ornek.com"], 180)
    sira = i.son_gonderilen[0]
    assert i.yardimci_durumu()["kod"] == ist.BEKLENIYOR
    mono.t += ist.YANIT_BEKLEME_SN
    assert i.yardimci_durumu()["kod"] == ist.YANIT_YOK              # yardimci calismiyor
    _durum_yaz(k, surum=1, aktif=False, bitis=None, alan_sayisi=0, son_sira=sira - 5, son_hata="imza gecersiz\x07")
    y = i.yardimci_durumu()
    assert y["kod"] == ist.REDDETTI and y["hata"] == "imza gecersiz"
    _durum_yaz(k, surum=1, aktif=True, bitis=int(saat.t) + 180, alan_sayisi=4, son_sira=sira, son_hata=None)
    y = i.yardimci_durumu()
    assert y["kod"] == ist.TAMAM and y["aktif"] and y["alan_sayisi"] == 4


def test_durum_metni_yardimci_yanitina_gore(tmp_path):
    k = _kurulu_klasor(tmp_path)
    mono = Saat(100.0)
    saat = Saat()
    i = ist.YardimciIstemcisi(klasor=k, saat=saat, monoton=mono)
    m = mt.SiteEngelMotoru(Ayar(), istemci=i, saat=saat)
    s = ListeSunucusu(m)
    m.oturum_basladi()
    assert "birkaç saniye" in s.durum_metni()
    mono.t += 10
    assert "yanıt vermiyor" in s.durum_metni() and "engellenmemiş olabilir" in s.durum_metni()
    _durum_yaz(k, surum=1, aktif=False, bitis=None, alan_sayisi=0, son_sira=0, son_hata="sira eski")
    assert "uygulayamadı" in s.durum_metni() and "sira eski" in s.durum_metni()
    _durum_yaz(k, surum=1, aktif=True, bitis=int(saat.t) + 180, alan_sayisi=12, son_sira=i.son_gonderilen[0],
               son_hata=None)
    assert "engelli (12 alan adı" in s.durum_metni()


def test_600_siniri_asilinca_uyari():
    c = _motor()
    s = ListeSunucusu(c.motor)
    ok, mesaj = True, ""
    for n in range(40):
        alanlar = ", ".join(f"s{n}x{j}.com" for j in range(4))
        ok, mesaj = s.ekle(f"Site {n}", alanlar, "pc")
        assert ok
    assert c.motor.sinir_asildi() and "sınırını aşıyor" in mesaj and "sınırını aşıyor" in s.durum_metni()


def test_kapatma_sayaci_gercek_saatte_monotonic():
    m = mt.SiteEngelMotoru(Ayar(), istemci=SahteIstemci())
    import time as _t
    assert m._monoton is _t.monotonic


def test_kapatma_penceresi_oturum_bitince_onay_kapali(app):
    # Yeni pencere: ders biterse kendiliginden kapanir; engel yokken hic acilmaz (eski: onay dugmesi kapali kalirdi).
    from eklentiler.site_engeli import gorunum_ders as gd
    c = _motor()
    c.motor.oturum_basladi()
    s = ListeSunucusu(c.motor)
    gd.kapatma_penceresi_ac(s)
    p = gd.acik_pencere(s)
    assert p is not None and p.isVisible()
    c.saat.t += 30
    c.motor.oturum_bitti()
    s.tazele()
    assert not p.isVisible() and gd.acik_pencere(s) is None and not c.motor.engel_aktif()
    gd.kapatma_penceresi_ac(s)
    assert gd.acik_pencere(s) is None


def test_eklenti_oturum_ortasinda_acilinca_engel_baslar(app, tmp_path):
    c = _motor()
    eklenti = importlib.import_module("eklentiler.site_engeli.eklenti")
    api = SimpleNamespace(mod=lambda: "calisma", aktif_ders=lambda: {"id": 1, "ad": "Kimya"})
    bilgi = ey.EklentiBilgisi(kimlik="site_engeli", yol=tmp_path, izinler=["site_engelleme"])
    baglam = ey.EklentiBaglami(bilgi, oy.OlayYolu(), api, ey.ServisKaydi(), Ayar())
    m = eklenti.kur(baglam, istemci=c.istemci, saat=c.saat)
    try:
        assert m.oturum_aktif and c.istemci.son()[0] == "engelle"
    finally:
        baglam.geri_al()


# ----------------------------------------------------------------------------- son tur
def test_oturum_yokken_kapanis_temizler_ve_bir_kez_calisir():
    c = _motor()
    c.motor.birak()
    c.motor.birak()
    assert c.istemci.cagrilar == [("temizle",)]
    assert c.motor.yenile() is False and c.motor.uygula() is False and c.istemci.cagrilar == [("temizle",)]


def test_oturumda_eklenti_kapatilinca_engel_suresi_dolunca_kalkar_yeniden_acilis(tmp_path):
    a = Ayar()
    c = _motor(ayar=a, mod="calisma")
    c.motor.oturum_basladi()
    c.motor.birak()
    assert c.istemci.son()[0] == "engelle" and ("temizle",) not in c.istemci.cagrilar
    # 3 dk icinde yeniden acilis: oturum suruyor -> engel devam
    y = _motor(ayar=a, mod="calisma")
    y.motor.uygulama_acildi()
    assert y.istemci.son()[0] == "engelle"
    # oturum yoksa temizlenir
    z = _motor(ayar=a, mod="bos")
    z.motor.uygulama_acildi()
    assert z.istemci.son() == ("temizle",)


def test_normal_bitis_ve_onayli_kapatma_hemen_kaldirir():
    c = _motor()
    c.motor.oturum_basladi()
    c.motor.oturum_bitti()
    assert c.istemci.son() == ("temizle",)


def test_mod_bilinmiyorsa_gun_degisince_ve_6_saatte_oturum_biter():
    c = _motor(mod="bos")                                          # ana sayfa yok: mod hep bos
    c.motor.oturum_basladi()
    c.motor.yenile()
    assert c.motor.engel_aktif()
    c.motor.gun_degisti({"onceki": "2026-12-04", "yeni": "2026-12-05"})
    assert not c.motor.oturum_aktif and c.istemci.son() == ("temizle",)
    d = _motor(mod="bos")
    d.motor.oturum_basladi()
    d.saat.t += mt.MODSUZ_EN_UZUN_OTURUM_SN - 1
    d.motor.yenile()
    assert d.motor.engel_aktif()
    d.saat.t += 2
    d.motor.yenile()
    assert not d.motor.oturum_aktif and d.istemci.son() == ("temizle",)
    e = _motor(mod="calisma")                                      # mod biliniyorsa gun degisimi oturumu bitirmez
    e.motor.oturum_basladi()
    e.motor.gun_degisti({})
    e.saat.t += mt.MODSUZ_EN_UZUN_OTURUM_SN + 10
    e.motor.yenile()
    assert e.motor.engel_aktif()


def test_izin_aciklamasi_turkce():
    assert "siteleri" in ey.IZIN_ACIKLAMALARI["site_engelleme"]


def test_surum2_korumali_ekleri():
    assert al.KORUMALI_SONEKLER[-3:] == ("brave.com", "opera.com", "pool.ntp.org")
    for a in ("ocsp.godaddy.com", "kamusm.gov.tr", "0.tr.pool.ntp.org", "update.avcdn.net"):
        assert al.alan_adi_dogrula(a)[0] is False, a
