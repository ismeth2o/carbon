"""Site engeli: dersten BAGIMSIZ, elle (kaydirarak) baslatilan engel. Motor + model + sunucu API'si
(elle_baslat, elle_durum, nedenler, kapatma_turu, rozet "elle", paylasim_ozeti nedenleri).
Sahte istemci ya da gecici klasordeki gercek istemci kullanilir: yardimci, hosts, ProgramData ve derslik.db'ye
dokunulmaz."""
import json
import time
from types import SimpleNamespace

import pytest

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import model as md
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import sunucu as sn
from eklentiler.site_engeli.sunucu import ListeSunucusu


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))         # gercek ayar gibi: kopya saklanir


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

    def yardimci_durumu(self):
        kod = ist.TAMAM if self.kurulu else ist.KURULU_DEGIL
        return {"kod": kod, "aktif": kod == ist.TAMAM, "bitis": None, "alan_sayisi": 0, "hata": None}

    def son(self):
        return self.cagrilar[-1] if self.cagrilar else None


def _kur(ayar=None, saat=None, kurulu=True, istemci=None):
    c = SimpleNamespace(saat=saat or Saat(), ayar=Ayar() if ayar is None else ayar)
    c.istemci = istemci or SahteIstemci(kurulu)
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.s = ListeSunucusu(c.motor)
    return c


def _hhmm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def _engelli_mi(c):
    return c.istemci.son() is not None and c.istemci.son()[0] == "engelle"


def _kapat(c):
    assert c.s.kapatma_baslat()
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    return c.s.kapatma_onayla()


# ----------------------------------------------------------------------------- baslatma
def test_suresiz_elle_engel_baslar():
    c = _kur()
    assert c.s.elle_durum() == {"aktif": False, "kaynak": None, "bitis": None, "kalan_dk": None}
    assert c.s.elle_baslat(None) == (True, "")
    assert _engelli_mi(c) and c.istemci.son()[2] == mt.SURELI_IZIN_SN
    assert "instagram.com" in c.istemci.son()[1]
    assert c.s.elle_durum() == {"aktif": True, "kaynak": "elle", "bitis": None, "kalan_dk": None}
    assert c.motor.engel_aktif()
    assert not c.s.kapatma_mumkun() and not c.s.kapatma_dugmesi_gorunur()   # elle engel 30 sn akisina girmez
    assert c.s.nedenler() == [{"kaynak": "elle", "bitis": None}]
    r = c.s.rozet_durumu()
    assert r["tur"] == "elle" and r["bitis"] is None
    assert r["metin"] == f"{r['sayi']} site engelli · sen kapatana kadar" and r["sayi"] > 0
    assert c.motor.neden == "Engel sürüyor."


def test_sureli_elle_engel_ve_bitis():
    c = _kur()
    assert c.s.elle_baslat(25) == (True, "")
    bitis = int(c.saat.t) + 25 * 60
    d = c.s.elle_durum()
    assert d == {"aktif": True, "kaynak": "elle", "bitis": _hhmm(bitis), "kalan_dk": 25}
    r = c.s.rozet_durumu()
    assert r["tur"] == "elle" and r["bitis"] == _hhmm(bitis)
    assert r["metin"] == f"{r['sayi']} site engelli · {_hhmm(bitis)}{sn.saat_eki(_hhmm(bitis))} kadar"
    assert c.s.nedenler() == [{"kaynak": "elle", "bitis": bitis}]
    c.saat.t += 30                                   # 24.5 dk kaldi -> yukari yuvarlanir
    assert c.s.elle_durum()["kalan_dk"] == 25


def test_sureli_izin_elle_bitisini_asmaz_ve_sure_dolunca_kalkar():
    c = _kur()
    c.s.elle_baslat(25)
    assert c.istemci.son()[2] == mt.SURELI_IZIN_SN
    c.saat.t += 24 * 60                              # 60 sn kaldi
    c.motor.yenile()
    assert c.istemci.son()[0] == "engelle" and c.istemci.son()[2] == 60
    assert c.motor.bitis_zamani == int(c.saat.t) + 60
    c.saat.t += 60                                   # sure doldu
    assert c.s.elle_durum()["aktif"] is False and not c.motor.engel_aktif()
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",)
    assert c.ayar[md.NEDEN_AYARI] == []              # ayardan da silindi
    assert c.s.rozet_durumu()["tur"] == "kapali" and c.motor.neden == "Ders yok."


@pytest.mark.parametrize("sure", [0, -5, 1441, True, "25", 2.5])
def test_gecersiz_sure_reddedilir(sure):
    c = _kur()
    ok, metin = c.s.elle_baslat(sure)
    assert ok is False and metin == sn.ELLE_RED["gecersiz_sure"]
    assert c.istemci.cagrilar == [] and c.s.elle_durum()["aktif"] is False


def test_yardimci_kurulu_degilse_baslamaz():
    c = _kur(kurulu=False)
    assert c.s.elle_baslat(None) == (False, sn.ELLE_RED["kurulu_degil"])
    assert md.NEDEN_AYARI not in c.ayar


def test_ozellik_kullanilmiyorsa_baslamaz():
    c = _kur()
    c.ayar["acik"] = False
    assert c.s.elle_baslat(25) == (False, sn.ELLE_RED["kullanilmiyor"])
    assert c.s.elle_durum()["aktif"] is False


def test_bilgisayar_sitesi_yoksa_baslamaz():
    c = _kur()
    for s in c.motor.liste.siteler():
        c.motor.liste.hedef_ayarla(s["kimlik"], "telefon")
    assert c.s.elle_baslat(None) == (False, sn.ELLE_RED["liste_bos"])


def test_suren_engel_yalniz_uzatilir():
    c = _kur()
    assert c.s.elle_baslat(50)[0]
    assert c.s.elle_baslat(25) == (False, sn.ELLE_RED["kisaltma"])
    assert c.s.elle_durum()["kalan_dk"] == 50
    c.saat.t += 30 * 60                              # 20 dk kaldi; 25 dk artik uzatma
    assert c.s.elle_baslat(25) == (True, "")
    assert c.s.elle_durum()["kalan_dk"] == 25
    assert c.s.elle_baslat(None) == (True, "")       # suresize cevirmek uzatmadir
    assert c.s.elle_baslat(50) == (False, sn.ELLE_RED["kisaltma"])
    assert c.s.elle_baslat(None) == (False, sn.ELLE_RED["kisaltma"])
    assert c.s.elle_durum()["bitis"] is None


def test_elle_baslatilabilir_nedenleri():
    assert _kur().s.elle_baslatilabilir() == (True, "")
    assert _kur(kurulu=False).s.elle_baslatilabilir() == (False, "Başlatmak için önce yardımcıyı kur.")
    c = _kur()
    c.ayar["acik"] = False
    assert c.s.elle_baslatilabilir() == (False, "Site engeli Ayarlar'da kapalı.")
    c = _kur()
    for s in c.motor.liste.siteler():
        c.motor.liste.aktif_ayarla(s["kimlik"], False)
    assert c.s.elle_baslatilabilir() == (False, "Listede bilgisayarda engellenecek site yok.")
    c = _kur()
    c.istemci.son_hata = "İstek yazılamadı: disk"   # yardimci sorunu (rozet "sorun")
    assert c.s.elle_baslatilabilir() == (False, "Yardımcı yanıt verince başlatabilirsin.")
    assert c.s.elle_baslat(None) == (False, sn.ELLE_RED["sorun"])
    c = _kur()
    c.motor.oturum_basladi()
    assert c.s.elle_baslatilabilir()[0] is False
    c = _kur()
    c.s.elle_baslat(25)
    assert c.s.elle_baslatilabilir() == (False, "Engel zaten açık.")
    assert all(m.endswith(".") and "\n" not in m for m in sn.ELLE_RED.values())


def test_elle_baslat_dinleyicileri_haberdar_eder():
    c = _kur()
    cagri = []
    c.s.dinle(lambda: cagri.append(1))
    c.s.elle_baslat(None)
    assert cagri
    n = len(cagri)
    c.s.elle_baslat(None)                            # reddedilen istek bildirmez
    assert len(cagri) == n


# ----------------------------------------------------------------------------- durdurma (elle: tek tik) / kapatma (ders: 30 sn)
def test_elle_engel_tek_tikla_hemen_durur():
    c = _kur()
    c.s.elle_baslat(None)
    assert c.s.kapatma_turu() is None and c.s.kapatma_baslat() is False
    cagri = []
    c.s.dinle(lambda: cagri.append(1))
    assert c.s.elle_durdur() is None
    assert c.istemci.son() == ("temizle",) and cagri
    assert c.s.elle_durum()["aktif"] is False and c.ayar[md.NEDEN_AYARI] == []
    assert c.s.rozet_durumu()["tur"] == "kapali" and not c.motor.engel_aktif()
    n = len(c.istemci.cagrilar)
    c.s.elle_durdur()                                # engel yokken zararsiz
    assert len(c.istemci.cagrilar) == n


def test_elle_durdur_ders_engelini_birakmaz():
    c = _kur()
    c.s.elle_baslat(25)
    c.motor.oturum_basladi()
    c.s.elle_durdur()
    assert _engelli_mi(c) and c.motor.engel_aktif() and c.s.nedenler() == [{"kaynak": "ders", "bitis": None}]
    assert c.s.kapatma_turu() == "ders" and c.s.rozet_durumu()["tur"] == "engelli"
    assert c.s.kapatma_baslat() and c.s.kapatma_onayla() is False        # ders icin 30 sn kurali aynen
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    assert c.s.kapatma_onayla() is True and c.istemci.son() == ("temizle",)


def test_ders_kapatma_metni_degismedi():
    c = _kur()
    c.motor.oturum_basladi()
    assert c.s.kapatma_turu() == "ders"
    c.s.kapatma_baslat()
    assert c.s.kapatma_metni() == ("Engeli kapatmak için 30 sn bekleyelim. Bu arada derse dönmek istersen "
                                   "vazgeçebilirsin.")
    c.saat.t += mt.KAPATMA_BEKLEME_SN
    assert c.s.kapatma_metni() == "Hazırsan onayla; engel yalnız bu ders için kalkar."


# ----------------------------------------------------------------------------- ders ile birlesme
def test_elle_engel_suruyorken_ders_baslar_ve_biter():
    c = _kur()
    c.s.elle_baslat(None)
    c.motor.oturum_basladi()
    assert [n["kaynak"] for n in c.s.nedenler()] == ["ders", "elle"]
    assert c.s.rozet_durumu()["tur"] == "engelli"
    assert c.s.kapatma_turu() == "ders"              # 30 sn akisi yalniz ders engeli icin
    c.motor.oturum_bitti()
    assert _engelli_mi(c) and c.motor.engel_aktif()  # ders bitti, elle engel suruyor
    assert c.s.rozet_durumu()["tur"] == "elle" and c.s.nedenler() == [{"kaynak": "elle", "bitis": None}]


def test_ders_suruyorken_elle_baslatilmaz():
    """spec-IV §6: ders surerken (bu ders icin kapatilmis olsa da) blok gizli; elle_baslat da reddeder."""
    c = _kur()
    c.motor.oturum_basladi()
    assert c.s.elle_baslatilabilir() == (False, sn.ELLE_RED["ders"])
    assert c.s.elle_baslat(50) == (False, sn.ELLE_RED["ders"])
    _kapat(c)
    assert c.s.elle_baslat(None) == (False, sn.ELLE_RED["ders"])
    assert c.s.elle_durum()["aktif"] is False and c.s.rozet_durumu()["metin"] == sn.ROZET_METINLERI["elle"]
    c.motor.oturum_bitti()
    assert c.s.elle_baslatilabilir() == (True, "")


def test_sureli_elle_ders_boyunca_ve_sonrasinda_surer():
    c = _kur()
    assert c.s.elle_baslat(50) == (True, "")
    c.motor.oturum_basladi()
    assert c.istemci.son()[2] == mt.SURELI_IZIN_SN
    c.saat.t += 10 * 60
    c.motor.oturum_bitti()
    assert _engelli_mi(c)
    assert c.s.elle_durum()["kalan_dk"] == 40 and c.s.rozet_durumu()["tur"] == "elle"


def test_ders_ve_elle_birlikte_onay_yalniz_ders_engelini_kapatir():
    c = _kur()
    c.s.elle_baslat(None)
    c.motor.oturum_basladi()
    assert _kapat(c) is True
    assert c.s.ders_icin_kapatildi() and c.s.elle_durum()["aktif"]
    assert _engelli_mi(c) and c.motor.engel_aktif()  # elle engel suruyor
    assert c.s.kapatma_turu() is None and c.s.rozet_durumu()["tur"] == "elle"
    c.s.elle_durdur()
    assert c.istemci.son() == ("temizle",) and not c.motor.engel_aktif()
    assert c.s.rozet_durumu()["metin"] == sn.ROZET_METINLERI["elle"]   # "bu ders için kapalı"
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()                         # sonraki derste engel yine gelir
    assert _engelli_mi(c)


# ----------------------------------------------------------------------------- azaltma kurali
def test_elle_engelde_azaltma_engel_bitince_gecerli():
    c = _kur()
    c.s.elle_baslat(None)
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.ELLE_BEKLEME_METNI
    assert "instagram.com" in c.istemci.son()[1]     # engel suruyor
    assert c.s.bilgi_notu() == sn.ELLE_BEKLEME_METNI
    assert sn.ELLE_BEKLEME_METNI in c.s.durum_metni()
    satir = next(r for r in c.s.grup_satirlari() if r["kimlik"] == "instagram")
    assert satir["pc"] is False and satir["bekleyen"]["pc"] is True
    c.motor.yenile()
    assert "instagram.com" in c.istemci.son()[1]
    c.s.elle_durdur()                                # ders yok: azaltma hemen gecerli
    assert c.motor.bekleyen_cihazlar() == {} and c.s.bilgi_notu() == ""
    c.s.elle_baslat(None)
    assert "instagram.com" not in c.istemci.son()[1]


def test_ders_suruyorken_elle_durdurulursa_azaltma_ders_bitince():
    c = _kur()
    c.s.elle_baslat(None)
    c.motor.oturum_basladi()
    c.s.cihaz_ayarla("instagram", "pc", False)
    c.s.elle_durdur()
    assert "instagram.com" in c.istemci.son()[1]
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.BEKLEME_METNI


def test_elle_engelde_artirma_hemen():
    c = _kur()
    c.s.elle_baslat(None)
    assert c.s.ekle_tek("twitch.tv") == (True, al.ekleme_notu(["twitch.tv"]))
    assert "twitch.tv" in c.istemci.son()[1]


def test_elle_engelde_ozelligi_kapatmak_engeli_birakmaz():
    c = _kur()
    c.s.elle_baslat(25)
    c.s.acik_ayarla(False)
    assert c.motor.engel_aktif() and _engelli_mi(c) and "instagram.com" in c.istemci.son()[1]


def test_ders_bitse_de_elle_suruyorsa_azaltma_bekler():
    c = _kur()
    c.s.elle_baslat(None)
    c.motor.oturum_basladi()
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.ELLE_BEKLEME_METNI
    c.motor.oturum_bitti()
    assert "instagram.com" in c.istemci.son()[1]
    c.motor.yenile()
    assert "instagram.com" in c.istemci.son()[1]


def test_yalniz_derste_bekleme_metni_degismedi():
    c = _kur()
    c.motor.oturum_basladi()
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.BEKLEME_METNI


def test_elle_suresi_dolunca_bekleyen_azaltma_uygulanir():
    c = _kur()
    c.s.elle_baslat(25)
    c.s.cihaz_ayarla("instagram", "pc", False)
    c.saat.t += 25 * 60
    c.motor.yenile()
    assert c.motor.bekleyen_cihazlar() == {}
    c.s.elle_baslat(25)
    assert "instagram.com" not in c.istemci.son()[1]


# ----------------------------------------------------------------------------- kalicilik ve kapanis
def test_yeniden_acilista_suresi_dolmamis_engel_devam_eder():
    ayar, saat = Ayar(), Saat()
    c = _kur(ayar, saat)
    c.s.elle_baslat(50)
    c.motor.birak()
    assert c.istemci.son()[0] == "engelle"           # kapanis: temizle yok, <=3 dk icinde kalkar
    saat.t += 20 * 60
    c2 = _kur(ayar, saat)
    c2.motor.uygulama_acildi()
    assert _engelli_mi(c2) and c2.s.elle_durum()["kalan_dk"] == 30


def test_yeniden_acilista_suresiz_engel_devam_eder():
    ayar, saat = Ayar(), Saat()
    c = _kur(ayar, saat)
    c.s.elle_baslat(None)
    saat.t += 3 * 24 * 3600
    c2 = _kur(ayar, saat)
    c2.motor.uygulama_acildi()
    assert _engelli_mi(c2) and c2.s.elle_durum() == {"aktif": True, "kaynak": "elle", "bitis": None,
                                                      "kalan_dk": None}


def test_yeniden_acilista_suresi_dolan_engel_temizlenir():
    ayar, saat = Ayar(), Saat()
    c = _kur(ayar, saat)
    c.s.elle_baslat(25)
    saat.t += 26 * 60
    c2 = _kur(ayar, saat)
    c2.motor.uygulama_acildi()
    assert c2.istemci.son() == ("temizle",) and ayar[md.NEDEN_AYARI] == []


def test_kapanista_suresi_dolmus_elle_engel_temizler():
    c = _kur()
    c.s.elle_baslat(25)
    c.saat.t += 25 * 60
    c.motor.birak()
    assert c.istemci.son() == ("temizle",)


def test_kapanista_sureli_izin_elle_bitisini_asmaz():
    c = _kur()
    c.s.elle_baslat(25)
    c.saat.t += 24 * 60
    c.motor.birak()
    assert c.istemci.son()[0] == "engelle" and c.istemci.son()[2] == 60


# ----------------------------------------------------------------------------- telefon ozeti (Asama 2)
def test_paylasim_ozeti_nedenleri_tasir():
    c = _kur()
    o = c.motor.paylasim_ozeti()
    assert o["aktif"] is False and o["nedenler"] == []
    c.s.elle_baslat(25)
    o = c.motor.paylasim_ozeti()
    assert o["aktif"] is True and o["nedenler"] == [{"kaynak": "elle", "bitis": int(c.saat.t) + 1500}]
    assert o["bitis_zamani"] == int(c.saat.t) + mt.SURELI_IZIN_SN
    assert "YouTube" in [x["ad"] for x in o["liste"]]
    c.motor.oturum_basladi()
    assert [n["kaynak"] for n in c.motor.paylasim_ozeti()["nedenler"]] == ["ders", "elle"]


# ----------------------------------------------------------------------------- model
def test_model_nedenler_bozuk_ayari_ayiklar():
    liste = md.SiteListesi(Ayar({md.NEDEN_AYARI: [
        "bozuk", {"kaynak": "bilinmeyen", "bitis": None}, {"kaynak": "elle", "bitis": "yarin"},
        {"kaynak": "elle", "bitis": True}, {"kaynak": "elle", "bitis": 100, "baslangic": 50},
        {"kaynak": "elle", "bitis": None}]}))
    assert liste.nedenler() == [{"kaynak": "elle", "bitis": 100, "baslangic": 50}]
    assert liste.nedenler(simdi=100) == []
    assert md.SiteListesi(Ayar({md.NEDEN_AYARI: "x"})).nedenler() == []
    assert md.SiteListesi(Ayar()).nedenler() == []


def test_model_neden_ekle_kaldir():
    ayar = Ayar()
    liste = md.SiteListesi(ayar)
    with pytest.raises(ValueError):
        liste.neden_ekle("ders", None, 1)            # ders nedeni ayarda tutulmaz
    liste.neden_ekle("elle", 500, 100)
    liste.neden_ekle("elle", None, 100)              # ayni kaynak: degistirir
    assert ayar[md.NEDEN_AYARI] == [{"kaynak": "elle", "bitis": None, "baslangic": 100}]
    assert liste.neden_kaldir("zamanlama") is False
    assert liste.neden_kaldir() is True and liste.nedenler() == []
    liste.neden_ekle("elle", 500, 100)
    assert liste.suresi_dolanlari_temizle(499) is False
    assert liste.suresi_dolanlari_temizle(500) is True and ayar[md.NEDEN_AYARI] == []
    assert md.KAYNAK_ELLE in md.KALICI_KAYNAKLAR and md.KAYNAK_DERS not in md.KALICI_KAYNAKLAR


def test_bozuk_neden_ayari_motoru_bozmaz():
    c = _kur(Ayar({md.NEDEN_AYARI: [{"kaynak": "elle", "bitis": {"a": 1}}]}))
    c.motor.uygulama_acildi()
    assert c.istemci.son() == ("temizle",) and c.s.elle_durum()["aktif"] is False


# ----------------------------------------------------------------------------- metinler
@pytest.mark.parametrize("hhmm, ek", [("21:40", "'a"), ("21:00", "'e"), ("21:30", "'a"), ("21:06", "'ya"),
                                      ("09:02", "'ye"), ("10:00", "'a"), ("20:00", "'ye"), ("00:00", "'a"),
                                      ("12:50", "'ye"), ("13:09", "'a"), ("22:05", "'e"), ("18:07", "'ye")])
def test_saat_eki(hhmm, ek):
    assert sn.saat_eki(hhmm) == ek


def test_elle_metinleri_turkce_ve_sozluge_uygun():
    c = _kur()
    c.s.elle_baslat(25)
    c.s.cihaz_ayarla("instagram", "pc", False)
    metinler = [c.s.durum_metni(), c.s.bilgi_notu(), c.s.kapatma_metni(), c.motor.neden, c.s.rozet_durumu()["metin"],
                sn.ELLE_BEKLEME_METNI, *sn.ELLE_RED.values()]
    assert not [m for m in metinler if "oturum" in m.lower()]
    assert "engel sürüyor" in c.s.durum_metni()
    assert all(m.strip() for m in metinler)


# ----------------------------------------------------------------------------- gercek istemci (gecici klasor)
def test_gercek_istemci_gecici_klasorde_imzali_istek_yazar(tmp_path):
    (tmp_path / "istek").mkdir()
    (tmp_path / "anahtar.txt").write_text("ab" * 32, encoding="ascii")
    saat = Saat()
    istemci = ist.YardimciIstemcisi(klasor=tmp_path, saat=saat)
    c = _kur(saat=saat, istemci=istemci)
    assert c.s.elle_baslat(25) == (True, "")
    istek = json.loads((tmp_path / "istek" / "istek.json").read_text(encoding="ascii"))
    assert istek["komut"] == "engelle" and istek["bitis"] == int(saat.t) + mt.SURELI_IZIN_SN
    assert len(istek["alanlar"]) <= 600 and istek["bitis"] - int(saat.t) <= 900
    saat.t += 24 * 60 + 50                           # 10 sn kaldi: istemci en az 30 sn gonderir
    c.motor.yenile()
    istek = json.loads((tmp_path / "istek" / "istek.json").read_text(encoding="ascii"))
    assert istek["komut"] == "engelle" and istek["bitis"] == int(saat.t) + 30
