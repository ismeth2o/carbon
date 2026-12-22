"""Saatli engel (takvim): saf kurallar, servis (gecici DB), site engeli motoru/sunucusu ve /v2/takvim-engel ucu.
Kesinlik: suren pencere kisaltilamaz, azaltma ertelenir, saat geri/ileri alinsa da kural bozulmaz, telefon yazimi
hemen gevsetemez. Gercek derslik.db, yardimci ve hosts dosyasina dokunulmaz (sahte istemci, gecici DB)."""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import model as md
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu
from eklentiler.site_engeli.takvim import TakvimSunucusu, saat_coz
from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
CRS = 2                                      # 2026-12-09 Carsamba (0 = Pazartesi)


def an(gun, sa, dk=0):
    """2026-12-<gun> sa:dk (+03:00) epoch sn."""
    return int(datetime(2026, 12, gun, sa, dk, tzinfo=TZ).timestamp())


# ------------------------------------------------------------------ saf kurallar
def test_gun_aritmetigi():
    assert tk.hafta_gunu(tk.gun_indeksi(an(7, 12))) == 0          # 7 Aralik 2026 Pazartesi
    assert tk.hafta_gunu(tk.gun_indeksi(an(9, 0))) == CRS
    assert tk.hafta_gunu(tk.gun_indeksi(an(13, 23, 59))) == 6
    assert tk.gece_yarisi(tk.gun_indeksi(an(9, 15))) == an(9, 0)
    assert tk.gevsetme_ani(an(9, 15)) == an(10, 0)
    assert tk.gevsetme_ani(an(9, 23, 30)) == an(11, 0)             # en az 1 saat sonraki gece yarisi
    assert tk.gevsetme_ani(an(9, 23, 0)) == an(10, 0)


def test_dogrula_birlestirir_ve_reddeder():
    assert tk.pencereleri_dogrula([[2, 1080, 1140], [2, 1020, 1080], [0, 600, 660]]) == ((0, 600, 660), (2, 1020, 1140))
    assert tk.pencereleri_dogrula([[1, 1320, 1440]]) == ((1, 1320, 1440),)
    with pytest.raises(tk.KuralHatasi):
        tk.pencereleri_dogrula([[2, 1020, 1030]])                  # 15 dk'dan kisa
    with pytest.raises(tk.KuralHatasi):
        tk.pencereleri_dogrula([[2, 1020, 1000]])
    with pytest.raises(tk.KuralHatasi):
        tk.pencereleri_dogrula([[2, i * 60, i * 60 + 30] for i in range(7)])     # gunde 6'dan fazla
    for kotu in ([[7, 0, 60]], [[0, -1, 60]], [[0, 0, 1441]], [[0, "1", 60]], [[0, True, 60]], [[0, 0]],
                 "x", [[0, 0, 60]] * 61, [[0, 1.5, 60]]):
        with pytest.raises(tk.BicimHatasi):
            tk.pencereleri_dogrula(kotu)


def test_saat_coz():
    assert saat_coz("17:00") == 1020
    assert saat_coz("00:00", bitis=True) == 1440 and saat_coz("24:00", bitis=True) == 1440
    assert saat_coz("24:00") is None and saat_coz("7") is None and saat_coz("12:60") is None


def test_ekleme_hemen_azaltma_ertelenir():
    simdi = an(9, 10)
    s, kod, _ = tk.duzenle_hesapla([], ((CRS, 1020, 1140),), simdi)
    assert kod == tk.HEMEN and tk.aktif_pencere(s, an(9, 17, 30))["bit"] == 1140
    s2, kod, gecerli = tk.duzenle_hesapla(s, (), simdi + 60)      # hepsini kaldir
    assert kod == tk.ERTELENDI and gecerli == an(10, 0)
    assert tk.aktif_pencere(s2, an(9, 18)) is not None             # bugun aynen
    assert tk.aktif_pencere(s2, an(16, 18)) is None                # gelecek Carsamba yok
    assert tk.zaman_metni(gecerli, simdi) == "yarından itibaren"


def test_suren_pencere_kisaltilamaz_silinemez():
    s, _, _ = tk.duzenle_hesapla([], ((CRS, 1020, 1140),), an(9, 10))
    simdi = an(9, 17, 30)                                          # pencere icinde
    for istenen in ((CRS, 1020, 1080),), (), ((CRS, 1080, 1140),):
        s2, kod, gecerli = tk.duzenle_hesapla(s, istenen, simdi)
        assert kod == tk.ERTELENDI and gecerli >= an(10, 0)
        assert tk.aktif_pencere(s2, an(9, 18, 59))["bit_an"] == an(9, 19)
        assert tk.etkin_takvim(s2, simdi) == ((CRS, 1020, 1140),)
    # uzatma hemen
    s3, kod, _ = tk.duzenle_hesapla(s, ((CRS, 1020, 1200),), simdi)
    assert kod == tk.HEMEN and tk.aktif_pencere(s3, an(9, 19, 30)) is not None


def test_bekleyen_azaltma_one_cekilmez_artirma_hemen():
    s, _, _ = tk.duzenle_hesapla([], ((CRS, 1020, 1140), (3, 1020, 1140)), an(9, 10))
    s, kod, g1 = tk.duzenle_hesapla(s, ((CRS, 1020, 1140),), an(9, 23, 30))  # Persembe'yi kaldir (gece yarisi < 1 sa)
    assert kod == tk.ERTELENDI and g1 == an(11, 0)
    assert tk.aktif_pencere(s, an(10, 17, 30)) is not None          # Persembe 10 Aralik hala engelli
    # bekleyen varken yeni bir ekleme: azaltma tarihi korunur, ekleme hemen
    s, kod, g2 = tk.duzenle_hesapla(s, ((CRS, 1020, 1140), (4, 600, 660)), an(10, 0, 10))
    assert kod == tk.ERTELENDI and g2 == g1
    assert tk.aktif_pencere(s, an(11, 10, 30)) is not None          # Cuma 10:00 eklendi
    assert tk.aktif_pencere(s, an(10, 17, 30)) is not None
    # daha da gevsetmek bekleyen tarihi erkene cekmez
    s, kod, g3 = tk.duzenle_hesapla(s, (), an(10, 0, 20))
    assert kod == tk.ERTELENDI and g3 >= g1


def test_saat_geri_alinirsa_en_eski_surum_ileri_alinirsa_kural_ayni():
    s, _, _ = tk.duzenle_hesapla([], ((CRS, 1020, 1140),), an(9, 10))
    assert tk.aktif_pencere(s, an(2, 17, 30)) is not None           # ilk surumden once: ilk surum (engel kalir)
    s2, _, gecerli = tk.duzenle_hesapla(s, (), an(9, 17, 30))
    assert tk.aktif_pencere(s2, an(9, 17, 30) - 7 * 86400) is not None   # bir hafta geri: yine engelli
    assert tk.aktif_pencere(s2, gecerli + 7 * 86400 + 18 * 3600) is None  # ileri: yalniz gecerli'den sonra kalkar


def test_sonraki_sinir_ve_metinler():
    s, _, _ = tk.duzenle_hesapla([], ((CRS, 1020, 1140),), an(9, 10))
    assert tk.sonraki_sinir(s, an(9, 10)) == an(9, 17)
    assert tk.sonraki_sinir(s, an(9, 17, 30)) == an(9, 19)
    d = tk.durum_metinleri(s, an(9, 10))
    assert d["siradaki"] == "Saatli engel 17:00'de açılacak" and not d["aktif"]
    assert tk.durum_metinleri(s, an(9, 17, 5))["metin"] == "Saatli engel: 17:00–19:00 arası açık"
    assert tk.durum_metinleri(s, an(9, 20))["siradaki"] == "Saatli engel Çarşamba 17:00'de açılacak"
    assert tk.saatte("16:30") == "16:30'da" and tk.saatte("13:00") == "13:00'te"
    assert tk.gun_metni([0, 1, 2, 3, 4]) == "Hafta içi" and tk.gun_metni([0, 2]) == "Pzt, Çar"
    assert tk.gun_metni([1, 2, 3, 5]) == "Sal–Per, Cmt"
    assert tk.gruplu_satirlar(((0, 1020, 1140), (1, 1020, 1140)))[0]["metin"] == "Pzt, Sal · 17:00–19:00"


# ------------------------------------------------------------------ servis (gecici DB)
class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")


class Saat:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def srv():
    saat = Saat(an(9, 10))
    s = tk.TakvimEngelServisi(DB(), saat=saat)
    s.zaman = saat
    yield s
    s.db.conn.close()


def test_servis_yazar_okur_ve_budar(srv):
    r = srv.duzenle([[CRS, 1020, 1140]])
    assert r["tamam"] and r["kod"] == tk.HEMEN
    assert srv.aktif(an(9, 17, 30))["bas"] == 1020
    srv.zaman.t = an(9, 17, 30)
    r = srv.duzenle([])
    assert r["kod"] == tk.ERTELENDI and "yarından itibaren" in r["mesaj"]
    assert srv.aktif() is not None
    o = srv.ozet()
    assert o["bekleyen"] and o["metin"] == "Saatli engel: 17:00–19:00 arası açık"
    srv.zaman.t = an(12, 10)
    assert srv.aktif(an(16, 17, 30)) is None
    assert len(tk.budanmis(srv.surumler(), srv.simdi())) == 1
    assert srv.duzenle([])["kod"] == tk.DEGISIKLIK_YOK


def test_servis_kural_izin_ve_imza(srv):
    r = srv.duzenle([[CRS, 1020, 1025]])
    assert not r["tamam"] and r["kod"] == tk.KURAL and "15 dakika" in r["mesaj"]
    srv.duzenle([[CRS, 1020, 1140]])
    once = srv.surumler()
    r = srv.duzenle([], gevsetme_izni=False)                     # izinsiz gevsetme: hic yazilmaz
    assert r["kod"] == tk.IZIN_YOK and srv.surumler() == once
    assert srv.duzenle([[CRS, 1020, 1200]], gevsetme_izni=False)["kod"] == tk.HEMEN   # artirma izinsiz de olur
    assert srv.duzenle([[CRS, 600, 700]], taban_imza="0" * 16)["kod"] == tk.DEGISTI
    with pytest.raises(tk.BicimHatasi):
        srv.duzenle("hepsi")


def test_bozuk_satir_atlanir(srv):
    srv.duzenle([[CRS, 1020, 1140]])
    srv.db.conn.execute("INSERT INTO takvim_engel(kapsam, gecerli_baslangic, pencereler, olusturma_zamani) "
                        "VALUES ('site', '2026-12-09T11:00:00+03:00', '[[9,0,60]]', 'x')")
    assert srv.aktif(an(9, 17, 30)) is not None


def test_migrate_ve_birlestirme_kurali(tmp_path):
    from araclar.veri_birlestir import KURALLAR
    from database.db import Database
    from database.migrations import migrate
    d = Database(str(tmp_path / "m.db"))
    migrate(d)
    migrate(d)
    assert "takvim_engel" in {r[0] for r in d.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    d.close()
    assert KURALLAR["takvim_engel"]["grup"] == ("kapsam",)


# ------------------------------------------------------------------ site engeli motoru
class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class SahteIstemci:
    def __init__(self):
        self.cagrilar = []
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return True

    def yardimci_durumu(self):
        return {"kod": ist.TAMAM, "aktif": True, "bitis": None, "alan_sayisi": 0, "hata": None}

    def son(self):
        return self.cagrilar[-1] if self.cagrilar else None


class Api:
    """durum_api'nin saatli engel parcasi (gercek servis, gecici DB)."""

    def __init__(self, servis, gevsetme=True):
        self.s = servis
        self.gevsetme = gevsetme

    def takvim_engel_ozeti(self):
        return self.s.ozet()

    def takvim_engel_simdi(self, an_=None):
        return self.s.aktif(an_)

    def takvim_gevsetme_izni(self):
        return self.gevsetme

    def takvim_engel_duzenle(self, pencereler, taban_imza=None):
        return self.s.duzenle(pencereler, gevsetme_izni=self.gevsetme, taban_imza=taban_imza)


def _motor(srv, acik=True):
    ayar = Ayar()
    c = SimpleNamespace(istemci=SahteIstemci(), ayar=ayar, saat=srv.zaman, srv=srv, api=Api(srv))
    c.motor = mt.SiteEngelMotoru(ayar, istemci=c.istemci, saat=srv.zaman, takvim_f=c.api.takvim_engel_simdi)
    c.motor.liste.ekle("", "reddit.com", "ikisi")
    c.motor.acik_ayarla(acik)
    c.s = ListeSunucusu(c.motor)
    c.s.takvim = TakvimSunucusu(c.api, c.motor)
    return c


def test_pencere_gelince_ders_yokken_engel_acilir_bitince_kalkar(srv):
    c = _motor(srv)
    assert c.s.takvim.ekle([CRS], "17:00", "19:00")[0]
    assert c.istemci.son() == ("temizle",) and not c.motor.engel_aktif()
    srv.zaman.t = an(9, 17, 0)
    c.motor.yenile()
    son = c.istemci.son()
    assert son[0] == "engelle" and "reddit.com" in son[1] and son[2] == mt.SURELI_IZIN_SN
    assert [n["kaynak"] for n in c.motor.nedenler()] == [md.KAYNAK_TAKVIM]
    assert c.motor.neden == "Saatli engel sürüyor."
    r = c.s.rozet_durumu()
    assert r["tur"] == "takvim" and r["metin"] == "Saatli engel: 17:00–19:00 arası açık"
    srv.zaman.t = an(9, 18, 58)
    c.motor.yenile()
    assert c.istemci.son()[2] == 120                              # izin pencere sonunu asmaz
    srv.zaman.t = an(9, 19, 0)
    c.motor.yenile()
    assert c.istemci.son() == ("temizle",)


def test_pencerede_kapatilamaz_anahtar_ve_liste_azaltma_bekler(srv):
    c = _motor(srv)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 30)
    c.motor.yenile()
    assert c.motor.kapatma_turu() is None and not c.motor.kapatma_baslat()
    c.motor.acik_ayarla(False)                                     # anahtari kapatmak engeli kaldirmaz
    assert c.istemci.son()[0] == "engelle" and "reddit.com" in c.istemci.son()[1]
    s = c.motor.liste.siteler()[0]
    c.motor.liste.sil(s["kimlik"])
    c.motor.liste_degisti()
    assert c.istemci.son()[0] == "engelle" and "reddit.com" in c.istemci.son()[1]   # silinen site pencere boyunca
    ok, mesaj = c.s.takvim.kaldir(c.s.takvim.satirlar()[0]["anahtar"])   # saati kaldir: ertelenir
    assert ok and "yarından itibaren" in mesaj
    assert c.motor.engel_aktif() and c.istemci.son()[0] == "engelle"
    assert "yarından itibaren" in c.s.takvim.bekleyen_metni()


def test_anahtar_kapaliyken_de_pencere_engeller(srv):
    c = _motor(srv, acik=False)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 1)
    c.motor.yenile()
    assert c.istemci.son()[0] == "engelle" and "reddit.com" in c.istemci.son()[1]


def test_kapanista_pencere_sonuna_dek_en_fazla_15_dk(srv):
    c = _motor(srv)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 30)
    c.motor.yenile()
    c.motor.birak()
    assert c.istemci.son()[0] == "engelle" and c.istemci.son()[2] == ist.EN_UZUN_IZIN_SN
    c2 = _motor(srv)
    srv.zaman.t = an(9, 18, 55)
    c2.motor.birak()
    assert c2.istemci.son()[2] == 300


def test_ders_kapatilsa_da_saatli_engel_kalir(srv):
    c = _motor(srv)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 30)
    c.motor.oturum_basladi()
    assert c.motor.kapatma_turu() == md.KAYNAK_DERS
    assert c.motor.kapatma_baslat()
    srv.zaman.t += mt.KAPATMA_BEKLEME_SN
    assert c.motor.kapatma_onayla()
    assert c.motor.engel_aktif() and c.istemci.son()[0] == "engelle"
    assert c.s.rozet_durumu()["tur"] == "takvim"


def test_paylasim_ozeti_takvim_nedeni(srv):
    c = _motor(srv)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 30)
    oz = c.motor.paylasim_ozeti()
    assert oz["aktif"] and any(n["kaynak"] == "takvim" for n in oz["nedenler"])
    assert oz["liste"] and oz["liste"][0]["ad"]


# ------------------------------------------------------------------ /v2/takvim-engel (gercek DurumAPI)
def _kur(tmp_path, izinler, motor=None):
    from core.clock import Clock
    from core.durum_api import DurumAPI
    from database.db import Database
    from database.migrations import migrate
    from eklentiler.telefon_esitleme.servis import EsitlemeServisi
    from services.container import ServiceContainer
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 9, 10, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.clock = clock
    api = DurumAPI(s).izinli(izinler)
    satirlar = []
    s.servis = EsitlemeServisi(api, lambda: motor, lambda t, r: satirlar.append(r), lambda t, k, n: [],
                               saat=lambda: clock.now().timestamp())
    s.api, s.db_ = api, db
    return s


@pytest.fixture
def tel(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma"})
    yield s
    s.db_.close()


@pytest.fixture
def tel_izinli(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.db_.close()


def _get(s):
    d, c = s.servis.isle("GET", "/v2/takvim-engel", b"")
    assert d == 200, c
    return c


def _post(s, pencereler, imza=None, ham=None):
    govde = ham if ham is not None else json.dumps({"pencereler": pencereler, "imza": imza or _get(s)["imza"]}).encode()
    return s.servis.isle("POST", "/v2/takvim-engel", govde)


def test_get_bicimi(tel):
    c = _get(tel)
    assert set(c) == {"surum", "simdi", "ofset_dk", "surumler", "imza", "gevsetme_izni", "kurallar",
                      "acil"}                                   # acil: Asama 3 (istege bagli alan)
    assert c["surumler"] == [] and c["ofset_dk"] == 180 and c["gevsetme_izni"] is False
    assert c["kurallar"] == {"en_kisa_dk": 15, "gunluk_en_fazla": 6, "bekleme_dk": 60}


def test_telefon_ekler_hemen_gevsetemez(tel):
    d, c = _post(tel, [[CRS, 1020, 1140]])
    assert d == 200 and c["tamam"] and c["kod"] == "hemen"
    assert c["takvim"]["surumler"][0]["pencereler"] == [[CRS, 1020, 1140]]
    d, c = _post(tel, [])
    assert d == 200 and not c["tamam"] and c["kod"] == "izin_yok"
    assert _get(tel)["surumler"][-1]["pencereler"] == [[CRS, 1020, 1140]]
    d, c = _post(tel, [[CRS, 1020, 1080]])                         # kisaltma da gevsetme
    assert c["kod"] == "izin_yok"


def test_telefon_izinliyken_gevsetme_ertelenir(tel_izinli):
    s = tel_izinli
    _post(s, [[CRS, 1020, 1140]])
    s.clock.set_fake(datetime(2026, 12, 9, 17, 30, tzinfo=TZ))
    d, c = _post(s, [])
    assert d == 200 and c["tamam"] and c["kod"] == "ertelendi" and c["gecerli"] == an(10, 0)
    assert s.api.takvim_engel_simdi() is not None                  # telefon yazimi hemen gevsetmedi
    assert c["takvim"]["gevsetme_izni"] is True


def test_post_bicim_400_ve_bayat_imza(tel):
    imza = _get(tel)["imza"]
    kotu = [{"pencereler": [], "imza": imza, "fazla": 1}, {"pencereler": []}, {"pencereler": [], "imza": "XYZ"},
            {"pencereler": [[CRS, "17", 1140]], "imza": imza}, {"pencereler": [[9, 0, 60]], "imza": imza},
            {"pencereler": [[0, 0, 60]] * 61, "imza": imza}, [1, 2]]
    for g in kotu:
        d, c = tel.servis.isle("POST", "/v2/takvim-engel", json.dumps(g).encode())
        assert d == 400 and c["hata"] == "gecersiz_govde", g
    assert tel.servis.isle("POST", "/v2/takvim-engel", b"{bozuk")[0] == 400
    assert tel.servis.isle("GET", "/v2/takvim-engel?x=1", b"")[0] == 400
    assert tel.servis.isle("GET", "/v2/takvim-engel", b"{}")[0] == 400
    assert tel.servis.isle("PUT", "/v2/takvim-engel", b"")[0] == 405
    d, c = _post(tel, [[CRS, 1020, 1030]])
    assert d == 200 and c["kod"] == "kural"
    _post(tel, [[CRS, 1020, 1140]])
    d, c = _post(tel, [[CRS, 600, 700], [CRS, 1020, 1140]], imza=imza)
    assert c["kod"] == "degisti" and not c["tamam"]
    assert _get(tel)["surumler"][-1]["pencereler"] == [[CRS, 1020, 1140]]


def test_engel_ozeti_neden_takvim(tmp_path, srv):
    c = _motor(srv)
    c.s.takvim.ekle([CRS], "17:00", "19:00")
    srv.zaman.t = an(9, 17, 30)
    s = _kur(tmp_path, {"oturum_yazma"}, motor=c.motor)
    oz = s.servis.engel_ozeti()
    assert oz["etkin"] and oz["neden"] == "takvim"
    s.db_.close()


def test_zaman_metni_ay_eki_dogru():
    simdi = an(9, 10)                                              # 9 Aralik
    assert tk.zaman_metni(an(14, 0), simdi) == "14 Aralık'tan itibaren"
    eylul = datetime(2026, 9, 20, tzinfo=timezone(timedelta(seconds=tk.OFSET_SN))).timestamp()
    eylul_once = datetime(2026, 9, 10, tzinfo=timezone(timedelta(seconds=tk.OFSET_SN))).timestamp()
    assert tk.zaman_metni(eylul, eylul_once) == "20 Eylül'den itibaren"
