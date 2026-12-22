"""Site engeli (Python tarafi) kalite testleri: uc durumlar, saat degisimi, oturum/liste etkilesimi, istemci hatalari.
Gercek hosts / ProgramData / derslik.db'ye dokunulmaz (istemci tmp_path'e yazar ya da sahte istemci kullanilir)."""
import hashlib
import hmac
import json
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu

ANAHTAR_HEX = "cd" * 32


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
    def __init__(self, temizle_sonuc=True):
        self.cagrilar = []
        self.temizle_sonuc = temizle_sonuc
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return self.temizle_sonuc

    def kurulu_mu(self):
        return True

    def son(self):
        return self.cagrilar[-1] if self.cagrilar else None


def _motor(mod="bos", istemci=None):
    c = SimpleNamespace(saat=Saat(), istemci=istemci or SahteIstemci(), ayar=Ayar(), mod=[mod])
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat, mod_f=lambda: c.mod[0])
    c.sunucu = ListeSunucusu(c.motor)
    return c


def _kurulu_klasor(tmp_path):
    k = tmp_path / "OpusSiteEngel"
    (k / "istek").mkdir(parents=True)
    (k / "anahtar.txt").write_text(ANAHTAR_HEX, encoding="ascii")
    return k


# ----------------------------------------------------------------------------- alan adlari: garip girdiler
@pytest.mark.parametrize("girdi", ["youtube\u3002com", "\uff59outube.com", "youtube.com\u200b", "you\u00adtube.com",
                                   "YOUTUBE.COM.", "https://YouTube.com:443/watch?v=1#t"])
def test_unicode_ve_yapistirilan_bicimler_normalize(girdi):
    assert al.alan_adi_dogrula(girdi) == (True, "youtube.com")


@pytest.mark.parametrize("girdi", ["", "   ", None, 123, "*.youtube.com", "user@youtube.com", "youtube", "a..com",
                                   "-a.com", "a-.com", "a_b.com", "127.0.0.1", "::1", "[::1]:80", "youtube.com:abc",
                                   "a" * 64 + ".com", "xn--.com", "x.local", "wpad", "c:\\windows",
                                   "www.google.com", "whatsapp.net", "update.microsoft.com"])
def test_gecersiz_garip_girdiler_reddedilir(girdi):
    ok, mesaj = al.alan_adi_dogrula(girdi)
    assert ok is False and isinstance(mesaj, str) and mesaj


def test_turkce_buyuk_i_ile_yazilan_alan_sessizce_baska_alana_donmemeli():
    """Turkce klavyede CapsLock ile 'INSTAGRAM.COM' -> 'İNSTAGRAM.COM' yazilir. Su an kabul edilip
    'xn--instagram-5jf.com' olarak kaydediliyor: engel instagram.com'a hic uygulanmaz ve kullanici bunu fark etmez.
    Beklenen: instagram.com'a cevrilmeli ya da aciklayici bir mesajla reddedilmeli."""
    for girdi in ("İNSTAGRAM.COM", "İnstagram.com"):
        ok, sonuc = al.alan_adi_dogrula(girdi)
        assert (ok and sonuc == "instagram.com") or not ok, sonuc


def test_genislet_600_siniri_asilmaz_ve_idempotent():
    alanlar = [f"site{i}.com" for i in range(300)]
    g = al.genislet(alanlar)
    assert len(g) == al.EN_FAZLA_ALAN and len(set(g)) == len(g)
    assert al.genislet(g) == g


def test_bos_ve_yalniz_gecersiz_liste():
    assert al.genislet([]) == []
    assert al.genislet(["", "127.0.0.1", "google.com"]) == []
    assert al.alanlari_ayristir("") == ([], [])
    assert al.alanlari_ayristir(None) == ([], [])


# ----------------------------------------------------------------------------- liste bos / oturumda degisim
def test_bos_liste_ile_oturum_engel_gondermez():
    c = _motor()
    for s in c.motor.liste.siteler():
        c.motor.liste.sil(s["kimlik"])
    assert c.motor.liste.siteler() == []           # bos liste varsayilana geri donmez
    assert c.motor.oturum_basladi() is False
    assert all(x[0] != "engelle" for x in c.istemci.cagrilar)


def test_oturum_acikken_site_eklenince_yeni_alanlar_hemen_gider():
    c = _motor()
    c.motor.oturum_basladi()
    ok, _ = c.sunucu.ekle("Reddit", "reddit.com", al.HEDEF_PC)
    assert ok
    assert c.istemci.son()[0] == "engelle" and "reddit.com" in c.istemci.son()[1]
    assert "www.reddit.com" in c.istemci.son()[1]


def test_oturum_acikken_telefon_hedefli_ekleme_pc_istegi_degistirmez():
    c = _motor()
    c.motor.oturum_basladi()
    n = len(c.istemci.cagrilar)
    assert c.sunucu.ekle("Reddit", "reddit.com", al.HEDEF_TELEFON)[0]
    assert len(c.istemci.cagrilar) == n


# Kullanici istegi: ders sirasinda engeli kapatmak 30 sn bekleme + onay ister (anlik durtuyle kapatilamamali).
# Su an asagidaki ayar degisiklikleri oturum surerken engeli BEKLEMESIZ kaldiriyor.
@pytest.mark.parametrize("eylem", ["ana_anahtar", "tum_siteler_kapali", "tum_siteler_silindi", "hedef_telefon"])
def test_oturumda_ayar_degisikligi_30_sn_beklemesini_atlamamali(eylem):
    c = _motor()
    c.motor.oturum_basladi()
    assert c.istemci.son()[0] == "engelle"
    pc = [s["kimlik"] for s in c.motor.liste.siteler() if al.hedef_pc_mi(s["hedef"])]
    if eylem == "ana_anahtar":
        c.sunucu.acik_ayarla(False)
    elif eylem == "tum_siteler_kapali":
        for k in pc:
            c.sunucu.aktif_ayarla(k, False)
    elif eylem == "tum_siteler_silindi":
        for k in pc:
            c.sunucu.sil(k)
    else:
        for k in pc:
            c.sunucu.hedef_ayarla(k, al.HEDEF_TELEFON)
    assert ("temizle",) not in c.istemci.cagrilar, f"{eylem}: engel 30 sn beklemeden kalkti"


# ----------------------------------------------------------------------------- oturum olayi gelmeden biten durumlar
@pytest.mark.parametrize("acilis_modu", ["mola", "asim", "ihtiyac"])
def test_oturumsuz_mola_ile_acilista_engel_takili_kalmamali(acilis_modu):
    """Oturum makinesi ders oturumu OLMADAN da mola/asim/ihtiyac moduna girebilir (mola_kullan yalniz ders_id ister).
    Uygulama bu modda yeniden acilinca uygulama_acildi engeli baslatiyor; mola bitince oturum_bitti YAYINLANMADIGI icin
    engel uygulama kapanana dek (60 sn'lik yenilemelerle) surer. Beklenen: mod 'bos'a donunce engel kalkmali."""
    c = _motor(mod=acilis_modu)
    c.motor.uygulama_acildi()
    c.mod[0] = "bos"                                 # mola durduruldu; oturum yoktu -> oturum_bitti gelmez
    c.saat.t += mt.YENILEME_SN
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",), "mod bos olmasina ragmen engel yenilendi"


def test_gun_sifirlaninca_oturum_bitti_gelmeden_engel_kalkmali():
    """oturum_makinesi.gun_sifirlandi aktif oturumu Sinyal('oturum_bitti') olmadan siler."""
    c = _motor(mod="calisma")
    c.motor.oturum_basladi()
    c.mod[0] = "bos"
    c.saat.t += mt.YENILEME_SN
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",)


def test_yeniden_acilista_suren_oturum_engeli_geri_gelir():
    c = _motor(mod="duraklama")
    assert c.motor.uygulama_acildi() is True
    assert c.istemci.son()[0] == "engelle"


# ----------------------------------------------------------------------------- temizle basarisizsa
def test_temizle_yazilamazsa_sonraki_yenilemede_yeniden_denenmeli():
    """os.replace Windows'ta yardimci dosyayi o an okurken PermissionError verebilir. Motor temizle sonucuna
    bakmadan engel_gonderildi=False yapiyor; bir daha denenmiyor, engel 180 sn'ye kadar kaliyor ve arayuz
    'engel yok' diyor. Beklenen: basarisiz temizle bir sonraki yenilemede tekrar gonderilir."""
    ist_ = SahteIstemci(temizle_sonuc=False)
    c = _motor(istemci=ist_)
    c.motor.oturum_basladi()
    c.motor.oturum_bitti()
    n = sum(1 for x in ist_.cagrilar if x == ("temizle",))
    ist_.temizle_sonuc = True
    c.saat.t += mt.YENILEME_SN
    c.motor.yenile()
    assert sum(1 for x in ist_.cagrilar if x == ("temizle",)) == n + 1


# ----------------------------------------------------------------------------- saat degisimi
def test_kapatma_sayaci_saat_geri_alininca_sisip_kilitte_birakmamali():
    """Bekleme duvar saatiyle (time.time) olculuyor. Saat geri alinirsa (elle ya da NTP) kalan sure 30 sn'yi asar:
    kullanici '3630 sn bekleyelim' gorur. Beklenen: kalan hicbir zaman 30 sn'yi gecmemeli (monotonic saat)."""
    c = _motor()
    c.motor.oturum_basladi()
    assert c.motor.kapatma_baslat()
    c.saat.t -= 3600
    assert c.motor.kapatma_kalan_sn() <= mt.KAPATMA_BEKLEME_SN


def test_kapatma_30_sn_dolmadan_onaylanamaz_dolunca_onaylanir():
    c = _motor()
    c.motor.oturum_basladi()
    c.motor.kapatma_baslat()
    c.saat.t += 29.4
    assert c.motor.kapatma_onayla() is False
    c.saat.t += 0.6
    assert c.motor.kapatma_onayla() is True
    assert c.istemci.son() == ("temizle",)
    c.saat.t += mt.YENILEME_SN
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",) and not c.motor.engel_aktif()
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()                         # sonraki oturumda engel geri gelir
    assert c.istemci.son()[0] == "engelle"


def test_istemci_sira_saat_geri_gitse_de_kesin_artar(tmp_path):
    # Tolerans (120 sn) icinde geri giden saatte sira yine kesin artar. Daha buyuk geri almada sira saate doner
    # (yardimci +-120 sn disindaki sirayi reddeder ve kendi son_sira'sini ayni kuralla sifirlar).
    saat = Saat()
    i = ist.YardimciIstemcisi(klasor=_kurulu_klasor(tmp_path), saat=saat)
    assert i.engelle(["youtube.com"], 180)
    s1 = json.loads(i.istek_yolu.read_text(encoding="ascii"))["sira"]
    saat.t -= 60
    assert i.temizle()
    d = json.loads(i.istek_yolu.read_text(encoding="ascii"))
    assert d["sira"] > s1
    saat.t -= 3600
    assert i.temizle()
    assert json.loads(i.istek_yolu.read_text(encoding="ascii"))["sira"] == int(saat.t * 1000)
    metin = f"1|{d['sira']}|temizle|0|"
    assert d["imza"] == hmac.new(bytes.fromhex(ANAHTAR_HEX), metin.encode(), hashlib.sha256).hexdigest()


def test_istemci_sure_siniri_ve_bitis(tmp_path):
    saat = Saat()
    i = ist.YardimciIstemcisi(klasor=_kurulu_klasor(tmp_path), saat=saat)
    i.engelle(["youtube.com"], 10_000)
    assert json.loads(i.istek_yolu.read_text(encoding="ascii"))["bitis"] == int(saat.t) + ist.EN_UZUN_IZIN_SN
    i.engelle(["youtube.com"], 1)
    assert json.loads(i.istek_yolu.read_text(encoding="ascii"))["bitis"] == int(saat.t) + 30


def test_istemci_replace_hatasi_false_doner_gecici_dosya_kalmaz(tmp_path, monkeypatch):
    i = ist.YardimciIstemcisi(klasor=_kurulu_klasor(tmp_path), saat=Saat())

    def bozuk(*_a, **_k):
        raise PermissionError("dosya kullanımda")
    monkeypatch.setattr(ist.os, "replace", bozuk)
    assert i.engelle(["youtube.com"], 180) is False
    assert i.son_hata and "yazılamadı" in i.son_hata
    assert list((i.klasor / "istek").iterdir()) == []


def test_istemci_anahtar_bom_ya_da_unicode_ise_kurulu_sayilmaz(tmp_path):
    k = _kurulu_klasor(tmp_path)
    (k / "anahtar.txt").write_bytes(b"\xef\xbb\xbf" + ANAHTAR_HEX.encode())
    assert ist.YardimciIstemcisi(klasor=k).kurulu_mu() is False


# ----------------------------------------------------------------------------- duzeltme turu 1: gercek OturumMakinesi + DurumAPI
from core import durum_api as da                     # noqa: E402
from core import oturum_makinesi as om              # noqa: E402


def _gercek(mola=False, oturum=True, ders_id=7):
    """Gercek OturumMakinesi durumu + gercek DurumAPI (ana sayfa sahte) ile motor; eklenti.kur ile ayni baglanti."""
    makine = om.OturumMakinesi()
    d = makine.durum
    d.ders_id = ders_id
    if oturum:
        d.aktif_oturum = {"id": 1, "course_id": ders_id}
    if mola:
        d.mola_modu, d.bitis_ts = True, 9e12
    api = da.DurumAPI(SimpleNamespace(courses={ders_id: {"name": "Mat"}}),
                      ana_sayfa=lambda: SimpleNamespace(_makine=makine))
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(), makine=makine, api=api)
    c.motor = mt.SiteEngelMotoru(Ayar(), istemci=c.istemci, saat=c.saat, mod_f=api.mod,
                                 oturum_var_f=lambda: api.aktif_ders() is not None)
    return c


def _yenile(c):
    c.saat.t += mt.YENILEME_SN
    c.motor.yenile()


def test_gercek_baslat_sonra_gun_sifirlandi_engel_60_sn_icinde_kalkar():
    c = _gercek(oturum=False)
    c.makine.baslat({"id": 1, "course_id": 7})       # Sinyal'den once aktif_oturum kurulur
    assert c.api.mod() == "calisma"
    c.motor.oturum_basladi({"oturum_id": 1})
    assert c.istemci.son()[0] == "engelle"
    c.makine.gun_sifirlandi()                        # oturum_bitti yayinlanmaz
    assert c.api.mod() == "bos"
    _yenile(c)
    assert c.istemci.son() == ("temizle",) and not c.motor.engel_aktif()


def test_gercek_acilista_suren_oturum_sonra_gun_sifirlandi():
    c = _gercek()
    assert c.motor.uygulama_acildi() is True
    c.makine.gun_sifirlandi()
    _yenile(c)
    assert c.istemci.son() == ("temizle",)


def test_gercek_acilista_oturumsuz_mola_engel_baslatmaz():
    c = _gercek(mola=True, oturum=False)
    assert c.api.mod() == "mola"
    assert c.motor.uygulama_acildi() is False
    _yenile(c)
    assert all(x[0] != "engelle" for x in c.istemci.cagrilar)


def test_gercek_acilista_oturumlu_mola_engel_surer_mola_bitince_de_surer():
    c = _gercek(mola=True)
    assert c.motor.uygulama_acildi() is True
    c.makine.durdur()                                # mola biter, ders devam
    assert c.api.mod() in ("calisma", "duraklama")
    _yenile(c)
    assert c.istemci.son()[0] == "engelle"
    c.makine.durum.aktif_oturum = None               # oturum bitti (olay da gelir)
    c.motor.oturum_bitti({})
    assert c.istemci.son() == ("temizle",)


def test_gercek_oturum_icinde_oturumsuz_moda_gecis_engeli_kaldirmaz():
    """Oturum surerken mola: mod 'mola' -> engel surer (mola engeli kaldirmaz)."""
    c = _gercek(oturum=False)
    c.makine.baslat({"id": 1, "course_id": 7})
    c.motor.oturum_basladi({})
    c.makine.durum.mola_modu, c.makine.durum.bitis_ts = True, 9e12
    _yenile(c)
    assert c.istemci.son()[0] == "engelle"


def test_gercek_ana_sayfa_bulunamazsa_olaylara_guvenilir():
    """durum_api ana sayfayi bulamazsa mod hep 'bos' -> mod gozlemi devre disi; oturum_bitti ile kalkar."""
    c = _gercek(oturum=False)
    c.api._ana = lambda: None
    c.motor.oturum_basladi({})
    _yenile(c)
    assert c.istemci.son()[0] == "engelle"
    c.motor.oturum_bitti({})
    assert c.istemci.son() == ("temizle",)


# ----------------------------------------------------------------------------- son tur: Gunu sifirla + kapanis kurali
def test_gercek_gunu_sifirla_duraklatilmis_oturumda_da_60_sn_icinde_kalkar():
    """main_page._reset_today -> makine.gun_sifirlandi (olay yok). Duraklatilmis oturumda da mod 'bos' olur."""
    c = _gercek(oturum=False)
    c.makine.baslat({"id": 1, "course_id": 7})
    c.motor.oturum_basladi({})
    c.makine.durum.duraklatildi = True
    _yenile(c)
    assert c.api.mod() == "duraklama" and c.istemci.son()[0] == "engelle"
    c.makine.gun_sifirlandi()
    assert c.api.mod() == "bos"
    _yenile(c)
    assert c.istemci.son() == ("temizle",) and not c.motor.engel_aktif()


def test_gercek_gunu_sifirla_molada_mola_bitince_kalkar():
    """gun_sifirlandi mola_modu'nu kapatmaz: mod 'mola' kalir, engel mola bitene dek surer, sonra kalkar."""
    c = _gercek(oturum=False)
    c.makine.baslat({"id": 1, "course_id": 7})
    c.motor.oturum_basladi({})
    c.makine.durum.mola_modu, c.makine.durum.bitis_ts = True, 9e12
    _yenile(c)
    c.makine.gun_sifirlandi()
    assert c.api.mod() == "mola"
    _yenile(c)
    assert c.istemci.son()[0] == "engelle"
    c.makine._modlari_kapat()
    assert c.api.mod() == "bos"
    _yenile(c)
    assert c.istemci.son() == ("temizle",)


def _kurulu_eklenti(tmp_path, c):
    import importlib
    from core import eklenti_yukleyici as ey
    from core import olay_yolu as oy
    eklenti = importlib.import_module("eklentiler.site_engeli.eklenti")
    yol = oy.OlayYolu()
    bilgi = ey.EklentiBilgisi(kimlik="site_engeli", yol=tmp_path, izinler=["site_engelleme"])
    baglam = ey.EklentiBaglami(bilgi, yol, c.api, ey.ServisKaydi(), Ayar())
    m = eklenti.kur(baglam, istemci=c.istemci, saat=c.saat)
    return oy, yol, baglam, m


def test_gercek_kapanista_oturum_suruyorsa_son_sureli_engel_gider_temizle_gitmez(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    c = _gercek(oturum=False)
    oy, yol, baglam, m = _kurulu_eklenti(tmp_path, c)
    try:
        c.makine.baslat({"id": 1, "course_id": 7})
        yol.yayinla(oy.OTURUM_BASLADI, {"oturum_id": 1, "ders_id": 7})
        assert c.istemci.son()[0] == "engelle"
        n = len(c.istemci.cagrilar)
        yol.yayinla(oy.UYGULAMA_KAPANIYOR, {})
        yeni = c.istemci.cagrilar[n:]
        assert yeni and all(x[0] == "engelle" and x[2] == mt.SURELI_IZIN_SN for x in yeni)
    finally:
        baglam.geri_al()                             # temizlik -> birak (ikinci kez: etkisiz)
    assert ("temizle",) not in c.istemci.cagrilar[n:]
    # 3 dk icinde yeniden acilis: oturum surmuyorsa (mod bos) temizle gider
    c2 = _gercek(oturum=False)
    c2.istemci = c.istemci
    c2.motor = mt.SiteEngelMotoru(Ayar(), istemci=c.istemci, saat=c2.saat, mod_f=c2.api.mod,
                                  oturum_var_f=lambda: c2.api.aktif_ders() is not None)
    c2.motor.uygulama_acildi()
    assert c.istemci.son() == ("temizle",)


def test_gercek_kapanista_oturum_yoksa_temizle(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    c = _gercek(oturum=False)
    oy, yol, baglam, m = _kurulu_eklenti(tmp_path, c)
    try:
        yol.yayinla(oy.UYGULAMA_KAPANIYOR, {})
        assert c.istemci.son() == ("temizle",)
    finally:
        baglam.geri_al()
