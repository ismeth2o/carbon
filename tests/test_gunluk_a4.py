"""Gunluk kullanim eklemeleri (PC, 2026-12-12): koc cumlesi motoru + ortak vektorler, /v2/durum seri/mola/koc alanlari,
niyet "Dolu gelsin" modu, mola hatirlatmasi zamanlamasi, "Masaya oturdum" karti karari.
Qt'siz; gecici veritabani (tmp_path). Gercek derslik.db'ye ve uygulama ayarlarina dokunulmaz."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.clock import Clock
from core.durum_api import DurumAPI
from database.db import Database
from database.migrations import migrate
from services import koc_cumlesi as kc
from services import masaya_oturdum as mo
from services import mola_hatirlatma as mh
from services.container import ServiceContainer
from services.oturum_meta_servisi import (NIYET_DOLU, NIYET_SOR, NIYET_SORMA, niyet_ayar_degeri, niyet_modu)

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent
VEKTOR = KOK / "tests" / "vektorler" / "koc_cumle.json"


class Depo(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


# ---------------------------------------------------------------- koc cumlesi
def test_vektor_dosyasi_semasi_ve_tablo_aynen():
    d = json.loads(VEKTOR.read_text(encoding="utf-8"))
    assert set(d) == {"cumleler", "vakalar", "secim"}
    assert d["cumleler"] == {k: list(v) for k, v in kc.CUMLELER.items()}
    assert set(d["cumleler"]) == {"erken_birakti", "kisa_oturum", "geride", "hedef_tamam", "ders_bitti"}
    for v in d["vakalar"]:
        assert set(v) == {"durum", "dk", "ders", "gun_sirasi", "gunluk_sira", "beklenen"}
        assert isinstance(v["dk"], int) and isinstance(v["gun_sirasi"], int) and isinstance(v["gunluk_sira"], int)


def test_koc_vektor_kopyalari_bayt_bayt_ayni():
    """K-TEL-10: PC ve telefon ayni vektor dosyasini kosar (secim bolumu dahil); kopyalar ayrismasin."""
    tel = KOK / "telefon" / "app" / "src" / "test" / "resources" / "vektorler" / "koc_cumle.json"
    assert VEKTOR.read_bytes() == tel.read_bytes()


def test_secim_vakalari_pc_oturum_durumuyla_ayni():
    """Telefonla ortak `secim` bolumu: oturum sonu durum secimi PC ile ayni (hedef dakika katlarinda)."""
    d = json.loads(VEKTOR.read_text(encoding="utf-8"))
    assert d["secim"]
    for v in d["secim"]:
        assert v["hedef_sn"] % 60 == 0
        assert kc.oturum_durumu(v["net_sn"], v["hedef_sn"] // 60, v["gun_tamam"]) == (v["durum"], v["dk"]), v


def test_vektorler_pc_motoruyla_ayni():
    d = json.loads(VEKTOR.read_text(encoding="utf-8"))
    for v in d["vakalar"]:
        assert kc.cumle(v["durum"], v["dk"], v["ders"], v["gun_sirasi"], v["gunluk_sira"]) == v["beklenen"], v


def test_vektorler_her_cumleyi_kapsar():
    d = json.loads(VEKTOR.read_text(encoding="utf-8"))
    for durum, sablonlar in kc.CUMLELER.items():
        for i in range(4):
            assert any(v["durum"] == durum and (v["gun_sirasi"] + v["gunluk_sira"]) % 4 == i for v in d["vakalar"]), \
                (durum, i)


def test_cumle_secimi_ve_yer_tutucular():
    g = date(2026, 12, 12).toordinal()
    assert kc.sira(g, 0) == g % 4
    i = (4 - g % 4) % 4                         # gunluk_sira = i -> sira 0
    assert kc.cumle("erken_birakti", 12, "", g, i) == "12 dakika eksik bıraktın. Bahane değil, süre konuşur. Geri dön."
    assert kc.cumle("ders_bitti", 0, "Kimya", g, i) == "Kimya bitti. Sıradakine geç, mola uzamasın."
    assert kc.cumle("ders_bitti", 0, "A {dk}", g, i) == "A {dk} bitti. Sıradakine geç, mola uzamasın."  # dk once
    assert kc.cumle("geride", 30, "", g, i + 3) == "30 dakika borç. Ertelemek borcu büyütür."
    with pytest.raises(ValueError):
        kc.cumle("yok", 0, "", g, 0)
    # ayni gun ardisik dort gosterim ayni durumda tekrar etmez
    assert len({kc.cumle("hedef_tamam", 0, "", g, n) for n in range(4)}) == 4


def test_metinler_hakaretsiz_ve_tablodaki_gibi():
    yasak = ("aptal", "salak", "tembel", "beceriksiz", "geri zekal", "ezik")
    for sablonlar in kc.CUMLELER.values():
        assert len(sablonlar) == 4
        for s in sablonlar:
            assert not any(y in s.lower() for y in yasak)


@pytest.mark.parametrize("net_sn,hedef,tamam,beklenen", [
    (300, None, False, ("kisa_oturum", 0)),
    (599, 25, True, ("kisa_oturum", 0)),
    (600, 25, False, ("erken_birakti", 15)),
    (1499, 25, True, ("erken_birakti", 1)),
    (1500, 25, True, ("hedef_tamam", 0)),
    (1500, 25, False, ("ders_bitti", 0)),
    (3600, None, False, ("ders_bitti", 0)),
    (3600, "bozuk", False, ("ders_bitti", 0)),
])
def test_oturum_durumu(net_sn, hedef, tamam, beklenen):
    assert kc.oturum_durumu(net_sn, hedef, tamam) == beklenen


def test_gun_durumu():
    assert kc.gun_durumu(180, 60) == ("geride", 120)
    assert kc.gun_durumu(180, 180) == ("hedef_tamam", 0)
    assert kc.gun_durumu(0, 0) == ("hedef_tamam", 0)
    assert kc.gun_durumu(5000, 0) == ("geride", 1440)


def test_gunluk_sayac_kalici_ve_gun_degisince_sifir():
    depo, gun = Depo(), {"d": date(2026, 12, 12)}
    k = kc.KocCumlesi(depo, bugun=lambda: gun["d"])
    g = gun["d"].toordinal()
    ilk = [k.sec("hedef_tamam") for _ in range(5)]
    assert ilk == [kc.cumle("hedef_tamam", 0, "", g, n) for n in range(5)]
    assert depo[kc.GUNLUK_AYAR] == {"tarih": "2026-12-12", "n": {"hedef_tamam": 5}}     # K-PC-4: durum basina
    gun["d"] = date(2026, 12, 13)
    assert k.gunluk_sira() == 0
    assert k.sec("geride", 40) == kc.cumle("geride", 40, "", gun["d"].toordinal(), 0)
    depo[kc.GUNLUK_AYAR] = {"tarih": "2026-12-13", "n": True}           # bozuk deger -> 0
    assert k.gunluk_sira() == 0


# ---------------------------------------------------------------- /v2/durum alanlari
@pytest.fixture
def servisler(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 6, 12, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.clock = clock
    yield s
    db.close()


def _makine(mola=False, ihtiyac=False, asim=False, kalan=0, planlanan=0):
    d = SimpleNamespace(mola_modu=mola, ihtiyac_modu=ihtiyac, asim_aktif=asim,
                        bitis_ts=1000.0 if (mola or ihtiyac or asim) else None, planlanan_sn=planlanan,
                        aktif_oturum=None, mod="MOLA" if mola else "BOS")
    return SimpleNamespace(durum=d, kalan_sn=lambda: kalan)


def test_durum_api_seri_koc_ve_mola_yok(servisler):
    api = DurumAPI(servisler)
    seri = api.telefon_seri()
    assert set(seri) == {"gun", "bugun_tuttu"} and seri["gun"] == 0 and seri["bugun_tuttu"] is False
    assert api.mola_durumu() is None                                         # ana sayfa yok
    koc = api.koc_durumu()
    assert set(koc) == {"durum", "eksik_dk"} and koc["durum"] in ("geride", "hedef_tamam")
    assert 0 <= koc["eksik_dk"] <= 1440
    b = api.bugun_detay()                                                    # K-PC-3: saniyelerden, yukari yuvarlama
    eksik = -(-(b["hedef_sn"] - b["toplam_sn"]) // 60)
    assert koc == ({"durum": "hedef_tamam", "eksik_dk": 0} if eksik <= 0 else {"durum": "geride", "eksik_dk": eksik})
    json.dumps({"seri": seri, "koc": koc})


def test_durum_api_seri_ust_sinir(servisler, monkeypatch):
    api = DurumAPI(servisler)
    hs = api._hedef_servisi()
    monkeypatch.setattr(hs, "seri_ozeti", lambda gun=None: {"seri": 99999, "bugun_tuttu": 1})
    assert api.telefon_seri() == {"gun": 3650, "bugun_tuttu": True}
    monkeypatch.setattr(hs, "seri_ozeti", lambda gun=None: {"seri": -3, "bugun_tuttu": 0})
    assert api.telefon_seri() == {"gun": 0, "bugun_tuttu": False}


@pytest.mark.parametrize("makine,beklenen", [
    (_makine(mola=True, kalan=600, planlanan=900), {"bitis": "2026-12-06T12:10:00+03:00", "sure_sn": 900}),
    (_makine(ihtiyac=True, kalan=120, planlanan=300), {"bitis": "2026-12-06T12:02:00+03:00", "sure_sn": 300}),
    (_makine(mola=True, kalan=99999, planlanan=99999), {"bitis": "2026-12-06T18:00:00+03:00", "sure_sn": 21600}),
    (_makine(mola=True, kalan=0, planlanan=600), None),
    (_makine(asim=True), None),
    (_makine(), None),
])
def test_durum_api_mola(servisler, makine, beklenen):
    sayfa = SimpleNamespace(_makine=makine)
    api = DurumAPI(servisler, ana_sayfa=lambda: sayfa).izinli({"oturum_yazma"})
    assert api.mola_durumu() == beklenen
    if beklenen:
        bitis = datetime.fromisoformat(beklenen["bitis"])
        assert bitis.utcoffset() == timedelta(hours=3)
        assert bitis - servisler.clock.now() <= timedelta(hours=6) and 0 < beklenen["sure_sn"] <= 6 * 3600


def test_servis_durum_eski_api_ile_none(servisler):
    """Ek metotlari olmayan (eski) API'de alanlar None: telefon eski davranir; uc nokta bozulmaz."""
    from eklentiler.telefon_esitleme.servis import _ek_alan
    eski = SimpleNamespace()
    assert _ek_alan(eski, "telefon_seri") is None
    patlayan = SimpleNamespace(mola_durumu=lambda: 1 / 0)
    assert _ek_alan(patlayan, "mola_durumu") is None


# ---------------------------------------------------------------- niyet "Dolu gelsin"
@pytest.mark.parametrize("deger,mod", [
    (None, NIYET_DOLU), ("dolu", NIYET_DOLU), (" DOLU ", NIYET_DOLU), (True, NIYET_SOR), ("true", NIYET_SOR),
    ("sor", NIYET_SOR), (1, NIYET_SOR), (False, NIYET_SORMA), ("false", NIYET_SORMA), ("0", NIYET_SORMA),
    ("sorma", NIYET_SORMA)])
def test_niyet_modu_eski_degerleri_korur(deger, mod):
    assert niyet_modu(deger) == mod


def test_niyet_ayar_degeri_eski_kodla_uyumlu():
    assert niyet_ayar_degeri(NIYET_SOR) is True and niyet_ayar_degeri(NIYET_SORMA) is False
    assert niyet_ayar_degeri(NIYET_DOLU) == "dolu"
    for mod in (NIYET_SOR, NIYET_SORMA, NIYET_DOLU):
        assert niyet_modu(niyet_ayar_degeri(mod)) == mod


def test_yeni_kurulum_varsayilani_dolu(servisler):
    assert niyet_modu(servisler.settings.get("oturum.niyet_sor")) == NIYET_DOLU
    servisler.settings.set("oturum.niyet_sor", True)                          # eski kayit: sor (bos)
    assert niyet_modu(servisler.settings.get("oturum.niyet_sor")) == NIYET_SOR


def test_son_niyet(servisler):
    s = servisler
    kimya = s.courses.create("Kimya", "#38bdf8")
    kid = kimya["id"] if isinstance(kimya, dict) else kimya
    meta = s.oturum_meta
    assert meta.son_niyet(kid) is None
    o1 = s.work.start(kid)["id"]
    s.work.stop(o1)
    meta.niyet_kaydet(o1, "organik", 25, "Telefon gelirse → ekranı ters çevir, molada bakarım")
    o2 = s.work.start(kid)["id"]
    s.work.stop(o2)
    meta.niyet_kaydet(o2, None, None, None)                                  # bos niyet atlanir
    assert meta.son_niyet(kid) == {"konu": "organik",
                                   "eger_ise": "Telefon gelirse → ekranı ters çevir, molada bakarım"}
    o3 = s.work.start(kid)["id"]
    s.work.stop(o3)
    meta.niyet_kaydet(o3, "türev", None, None)
    meta.oturum_sonu_kaydet(o3, yoksay=True)                                  # yoksayilan atlanir
    assert meta.son_niyet(kid)["konu"] == "organik"


# ---------------------------------------------------------------- mola hatirlatmasi
def _calistir(h, tur, sure, kimlik=5000.0, bas=0, adim_sayisi=None, bitis_sonrasi="asim"):
    """sure saniyelik molayi 1 sn adimlarla yurutur; bitince tur None olur. Donus: [(an, olaylar)]."""
    olaylar = []
    for t in range(bas, sure + 3):
        kalan = max(0, sure - t)
        if t >= sure + 1:
            o = h.adim(None, None, 0, 0, 1_000_000 + t)
        else:
            o = h.adim(tur, kimlik, kalan, sure, 1_000_000 + t)
        if o:
            olaylar.append((t, o))
    return olaylar


def test_kisa_molada_yalniz_bitti():
    h = mh.MolaHatirlatici()
    assert _calistir(h, mh.MOLA, 540) == [(540, [(mh.MOLA, mh.BITTI)])]


def test_uzun_molada_bir_dk_kala_ve_bitti():
    h = mh.MolaHatirlatici()
    assert _calistir(h, mh.MOLA, 600) == [(540, [(mh.MOLA, mh.BIR_DK)]), (600, [(mh.MOLA, mh.BITTI)])]


def test_ihtiyac_molasi_bitti_metni():
    h = mh.MolaHatirlatici()
    assert _calistir(h, mh.IHTIYAC, 300) == [(300, [(mh.IHTIYAC, mh.BITTI)])]
    assert "İhtiyaç" in mh.metin(mh.IHTIYAC, mh.BITTI) and "1 dakika" in mh.metin(mh.MOLA, mh.BIR_DK)


def test_makine_asima_gecince_kalan_sifir_gorulmese_de_bitti():
    """Makine 1 sn kala -> asim (mola_modu False) gecisi: adim kalan=0'i hic gormeden de 'bitti' gelir."""
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 1, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 101.0) == [(mh.MOLA, mh.BITTI)]
    assert h.adim(None, None, 0, 0, 102.0) == []


def test_erken_devamda_bildirim_yok():
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 300, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 101.0) == []                              # kullanici Devam'a basti


def test_uyku_sonrasi_tek_bitti_ve_gec_acilista_bir_dk_atlanir():
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 600, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 2000.0) == [(mh.MOLA, mh.BITTI)]          # uykuda bitti, uyaninca bir kez
    h2 = mh.MolaHatirlatici()
    assert h2.adim(mh.MOLA, 2.0, 10, 900, 100.0) == []                        # 10 sn kala acildi: 1 dk uyarisi yok
    assert h2.adim(mh.MOLA, 2.0, 0, 900, 110.0) == [(mh.MOLA, mh.BITTI)]


def test_ardisik_iki_mola_ayri_sayilir():
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 50, 900, 0.0) == [(mh.MOLA, mh.BIR_DK)]
    assert h.adim(mh.MOLA, 1.0, 40, 900, 10.0) == []
    assert h.adim(mh.MOLA, 2.0, 50, 900, 20.0) == [(mh.MOLA, mh.BIR_DK)]     # yeni mola (yeni bitis ani)


def test_makine_durumu():
    from core.oturum_makinesi import OturumDurumu
    d = OturumDurumu()
    assert mh.makine_durumu(d) == (None, None, 0)
    d.mola_modu, d.bitis_ts, d.planlanan_sn = True, 123.0, 900
    assert mh.makine_durumu(d) == (mh.MOLA, 123.0, 900)
    d.mola_modu, d.ihtiyac_modu = False, True
    assert mh.makine_durumu(d)[0] == mh.IHTIYAC
    d.ihtiyac_modu, d.asim_aktif = False, True
    assert mh.makine_durumu(d) == (None, None, 0)


# ---------------------------------------------------------------- "Masaya oturdum" karti
def test_masaya_oturdum_gunluk_tavan_ve_kosullar():
    depo, gun = Depo(), {"d": date(2026, 12, 12)}
    m = mo.MasayaOturdum(depo, bugun=lambda: gun["d"])
    assert m.acik() is True                                                   # varsayilan acik
    assert m.dene(ders_suruyor=True) is False and m.bugun_gosterilen() == 0
    assert m.dene(False, kart_acik=True) is False
    assert [m.dene(False) for _ in range(5)] == [True, True, True, False, False]
    assert depo[mo.AYAR_SAYAC] == {"tarih": "2026-12-12", "n": 3}
    gun["d"] = date(2026, 12, 13)
    assert m.dene(False) is True
    depo[mo.AYAR_ACIK] = False
    assert m.acik() is False and m.dene(False) is False
    depo[mo.AYAR_ACIK] = "1"
    assert m.acik() is True


def test_masaya_oturdum_onerilen_ders_ve_metin():
    dersler = [{"id": 1, "name": "Kimya"}, {"id": 2, "name": "Fizik"}]
    bloklar = [{"ders_id": 2, "baslangic": "14:00", "bitis": "15:00"}]
    assert mo.onerilen_ders(bloklar, 14 * 60 + 10, None, dersler) == (2, "Fizik")      # suren blok
    assert mo.onerilen_ders(bloklar, 9 * 60, None, dersler) == (2, "Fizik")            # bugun sonraki blok
    assert mo.onerilen_ders([], 9 * 60, 1, dersler) == (1, "Kimya")                    # son secilen
    assert mo.onerilen_ders([], 9 * 60, None, []) is None
    assert mo.metin("Fizik") == "Masaya oturdun. Fizik ile başlayalım mı?"
    assert mo.metin(None).startswith("Masaya oturdun.")


def test_wts_kilit_acildi_mesaji():
    assert mo.kilit_acildi_mi(mo.WM_WTSSESSION_CHANGE, mo.WTS_SESSION_UNLOCK)
    assert not mo.kilit_acildi_mi(mo.WM_WTSSESSION_CHANGE, 0x7)              # kilitlendi
    assert not mo.kilit_acildi_mi(0x0010, mo.WTS_SESSION_UNLOCK)


# ================================================================ guvenlik turu duzeltmeleri (DUZELTILECEK.md K-PC-1..7)
class _Saat:
    def __init__(self, dt):
        self.dt = dt

    def now(self):
        return self.dt


def _kart(depo, saat):
    from core.gun import mantiksal_bugun
    return mo.MasayaOturdum(depo, bugun=lambda: mantiksal_bugun(saat, depo))


def test_kpc1_kart_yatis_penceresinde_hak_harcamaz():
    depo = Depo({"general.yatis_saati": "00:30", "general.day_start_hour": 4})
    saat = _Saat(datetime(2026, 12, 13, 1, 15, tzinfo=TZ))
    m = _kart(depo, saat)
    assert m.dene(False, simdi=saat.now()) is False and mo.AYAR_SAYAC not in depo       # sayac degismez
    depo["general.yatis_hatirlatma"] = False                                              # yatis hatirlatmasi kapali
    assert m.dene(False, simdi=saat.now()) is True
    assert depo[mo.AYAR_SAYAC] == {"tarih": "2026-12-12", "n": 1}                         # 01:15 -> mantiksal dun
    depo["general.yatis_hatirlatma"] = "1"
    saat.dt = datetime(2026, 12, 13, 4, 0, tzinfo=TZ)                                     # pencere bitti, yeni gun
    assert m.dene(False, simdi=saat.now()) is True
    assert depo[mo.AYAR_SAYAC] == {"tarih": "2026-12-13", "n": 1}


def test_kpc1_gunluk_tavan_mantiksal_gune_bagli():
    depo = Depo()
    saat = _Saat(datetime(2026, 12, 12, 23, 50, tzinfo=TZ))
    m = _kart(depo, saat)
    assert [m.dene(False, simdi=saat.now()) for _ in range(4)] == [True, True, True, False]
    saat.dt = datetime(2026, 12, 13, 0, 10, tzinfo=TZ)            # takvim gunu degisti, mantiksal gun ayni
    assert m.dene(False, simdi=saat.now()) is False and depo[mo.AYAR_SAYAC]["n"] == 3
    saat.dt = datetime(2026, 12, 13, 9, 0, tzinfo=TZ)
    assert m.dene(False, simdi=saat.now()) is True


def test_kpc1_yatista_mi_bozuk_ayarda_kart_calisir():
    simdi = datetime(2026, 12, 13, 1, 0, tzinfo=TZ)
    assert mo.yatista_mi(simdi, Depo()) is True
    assert mo.yatista_mi(None, Depo()) is False
    assert mo.yatista_mi(datetime(2026, 12, 12, 15, 0, tzinfo=TZ), Depo()) is False

    class Bozuk:
        def get(self, *_a):
            raise RuntimeError("okunamadi")
    assert mo.yatista_mi(simdi, Bozuk()) is False


def test_kpc2_kipli_pencere_ve_durdur_hak_harcamaz():
    depo = Depo()
    m = mo.MasayaOturdum(depo, bugun=lambda: date(2026, 12, 12))
    simdi = datetime(2026, 12, 12, 15, 0, tzinfo=TZ)
    assert m.dene(False, simdi=simdi, kipli_acik=True) is False and mo.AYAR_SAYAC not in depo
    assert m.dene(False, simdi=simdi, durdu=True) is False and mo.AYAR_SAYAC not in depo
    assert m.dene(False, simdi=simdi) is True and depo[mo.AYAR_SAYAC]["n"] == 1
    assert mo.tetik_engeli(simdi, depo) is False


def test_kpc2_kilit_iletisi_yalniz_kayitli_pencereye():
    w, u = mo.WM_WTSSESSION_CHANGE, mo.WTS_SESSION_UNLOCK
    assert mo.kilit_acildi_mi_pencere(w, u, 0x1234, 0x1234)
    assert not mo.kilit_acildi_mi_pencere(w, u, 0x9999, 0x1234)                          # baska pencere: sahte
    assert not mo.kilit_acildi_mi_pencere(w, u, 0, 0)                                    # kayit yok
    assert not mo.kilit_acildi_mi_pencere(w, u, None, 0x1234)
    assert not mo.kilit_acildi_mi_pencere(w, 0x7, 0x1234, 0x1234)


def _detay_api(servisler, biten, canli, hedef_dk):
    api = DurumAPI(servisler)
    api.bugun_detay = lambda: {"toplam_sn": biten + canli, "hedef_sn": hedef_dk * 60, "dersler": []}
    return api


def test_kpc3_koc_saniyelerden_ve_hedefsiz_none(servisler):
    assert _detay_api(servisler, 3570, 30, 60).koc_durumu() == {"durum": "hedef_tamam", "eksik_dk": 0}
    assert _detay_api(servisler, 3000, 0, 60).koc_durumu() == {"durum": "geride", "eksik_dk": 10}
    assert _detay_api(servisler, 3001, 0, 60).koc_durumu() == {"durum": "geride", "eksik_dk": 10}   # yukari
    assert _detay_api(servisler, 0, 0, 0).koc_durumu() is None
    assert _detay_api(servisler, 0, 0, 100000).koc_durumu()["eksik_dk"] == 1440
    api = DurumAPI(servisler)
    assert api.koc_durumu(bugun={"toplam_sn": 59, "hedef_sn": 120}) == {"durum": "geride", "eksik_dk": 2}


def test_kpc3_servis_durum_koc_none_ve_hesap_tekrari(servisler, monkeypatch):
    from eklentiler.telefon_esitleme.servis import EsitlemeServisi
    api = DurumAPI(servisler)
    hs = api._hedef_servisi()
    sayac = {"seri": 0, "hedef": 0}
    seri_asil, hedef_asil = hs.seri_ozeti, hs.hedef_ozeti

    def seri(*a, **k):
        sayac["seri"] += 1
        return seri_asil(*a, **k)

    def hedef(*a, **k):
        sayac["hedef"] += 1
        return hedef_asil(*a, **k)
    monkeypatch.setattr(hs, "seri_ozeti", seri)
    monkeypatch.setattr(hs, "hedef_ozeti", hedef)
    srv = EsitlemeServisi(api, lambda: None, lambda *a, **k: None, lambda *a, **k: [], pc_adi="PC",
                          saat=lambda: servisler.clock.now().timestamp())
    d, c = srv.durum()
    assert d == 200 and sayac["seri"] <= 2 and sayac["hedef"] <= 1, sayac
    b = c["bugun"]
    assert c["koc"] == (None if b["hedef_sn"] <= 0 else api.koc_durumu(b))
    monkeypatch.setattr(api, "bugun_detay", lambda: {"toplam_sn": 0, "hedef_sn": 0, "dersler": []})
    assert srv.durum()[1]["koc"] is None                                       # hedef 0: "Hedef tamam" gitmez


def test_kpc3_ek_alan_eski_imza_none():
    from eklentiler.telefon_esitleme.servis import _ek_alan
    eski = SimpleNamespace(koc_durumu=lambda: {"durum": "geride", "eksik_dk": 1})   # arguman almayan eski uygulama
    assert _ek_alan(eski, "koc_durumu", {"toplam_sn": 0}) is None
    assert _ek_alan(eski, "koc_durumu") == {"durum": "geride", "eksik_dk": 1}


def test_kpc4_koc_sayaci_durum_basina():
    depo = Depo()
    k = kc.KocCumlesi(depo, bugun=lambda: date(2026, 12, 12))
    erkenler = []
    for i in range(5):
        if i % 2 == 0:
            erkenler.append(k.sec(kc.ERKEN_BIRAKTI, 10))
        else:
            k.sec(kc.DERS_BITTI, 0, "Fizik")
    assert len(set(erkenler)) == 3, erkenler
    assert depo[kc.GUNLUK_AYAR] == {"tarih": "2026-12-12", "n": {kc.ERKEN_BIRAKTI: 3, kc.DERS_BITTI: 2}}
    assert k.gunluk_sira(durum=kc.ERKEN_BIRAKTI) == 3 and k.gunluk_sira() == 5


def test_kpc4_eski_bicim_cokmez_sifirdan():
    depo = Depo({kc.GUNLUK_AYAR: {"tarih": "2026-12-12", "n": 3}})
    k = kc.KocCumlesi(depo, bugun=lambda: date(2026, 12, 12))
    assert k.gunluk_sira(durum=kc.GERIDE) == 0
    g = date(2026, 12, 12).toordinal()
    assert k.sec(kc.GERIDE, 5) == kc.cumle(kc.GERIDE, 5, "", g, 0)
    depo[kc.GUNLUK_AYAR] = {"tarih": "2026-12-12", "n": {kc.GERIDE: -1, "yok": 4, kc.KISA_OTURUM: True}}
    assert k.gunluk_sira(durum=kc.GERIDE) == 0 and k.gunluk_sira(durum=kc.KISA_OTURUM) == 0
    assert k.gunluk_sira() == 0


def test_kpc5_son_saniyelerde_devam_balon_yok():
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 2, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 100.5, asim=False) == []                   # 1,5 sn kala Devam
    h = mh.MolaHatirlatici()
    assert h.adim(mh.MOLA, 1.0, 1, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 101.0, asim=True) == [(mh.MOLA, mh.BITTI)]  # dogal bitis: asim
    assert h.adim(None, None, 0, 0, 102.0, asim=True) == []                    # tek balon
    h = mh.MolaHatirlatici()                                                   # uykuda bitti, asim suruyor
    assert h.adim(mh.MOLA, 1.0, 600, 900, 100.0) == []
    assert h.adim(None, None, 0, 0, 2000.0, asim=True) == [(mh.MOLA, mh.BITTI)]


def test_kpc5_ihtiyac_molasi_zaman_payi_kurali():
    """Ihtiyac molasi dolunca asima gecmez (modlar kapanir): asim False olsa da dogal bitiste balon gelir."""
    h = mh.MolaHatirlatici()
    assert h.adim(mh.IHTIYAC, 1.0, 1, 300, 100.0) == []
    assert h.adim(None, None, 0, 0, 101.0, asim=False) == [(mh.IHTIYAC, mh.BITTI)]
    h = mh.MolaHatirlatici()
    assert h.adim(mh.IHTIYAC, 1.0, 120, 300, 100.0) == []
    assert h.adim(None, None, 0, 0, 101.0, asim=False) == []                  # erken Devam


def test_kpc5_gercek_makine_asim_ile():
    from core.oturum_makinesi import OturumMakinesi
    t = {"s": datetime(2026, 12, 12, 15, 0, tzinfo=TZ)}
    m = OturumMakinesi(saat=lambda: t["s"])
    m.durum.mola_modu, m.durum.planlanan_sn = True, 900
    m.durum.bitis_ts = t["s"].timestamp() + 1.5
    h = mh.MolaHatirlatici()

    def adim():
        tur, kimlik, sure = mh.makine_durumu(m.durum)
        return h.adim(tur, kimlik, m.kalan_sn() if tur else 0, sure, t["s"].timestamp(), asim=m.durum.asim_suruyor())
    assert adim() == []
    m.durum.mola_modu, m.durum.bitis_ts = False, None                          # Devam: mola erken bitti
    assert adim() == []
    m.durum.mola_modu, m.durum.bitis_ts = True, t["s"].timestamp() + 1.5
    assert adim() == []
    t["s"] += timedelta(seconds=3)
    m.yenile()                                                                 # sure doldu -> asim
    assert m.durum.asim_suruyor() and adim() == [(mh.MOLA, mh.BITTI)]


def test_kpc6_silinen_ders_secilmez():
    from services.odak_baslangici import ders_secimini_uygula

    class Combo:
        secili = None

        def findData(self, v):
            return {1: 0, 2: 1}.get(v, -1)

        def setCurrentIndex(self, i):
            self.secili = i
    ana = SimpleNamespace(course_combo=Combo(), current_course_id=1)
    assert ders_secimini_uygula(ana, 7) is False and ana.current_course_id == 1 and ana.course_combo.secili is None
    assert ders_secimini_uygula(ana, None) is False and ana.current_course_id == 1
    assert ders_secimini_uygula(ana, 2) is True and ana.current_course_id == 2 and ana.course_combo.secili == 1
    # Kartlarin bu yolu kullandigi gercek pencerede sinanir: tests/test_masaya_oturdum_karti.py


def test_kpc7_durum_dolgusu():
    from eklentiler.telefon_esitleme import ag
    a = json.dumps({"mola": None}).encode()
    b = json.dumps({"mola": {"bitis": "2026-12-12T15:10:00+03:00", "sure_sn": 900}}).encode()
    da, db_ = ag.durum_dolgusu(a), ag.durum_dolgusu(b)
    assert len(da) == len(db_) == ag.DURUM_DOLGU_KOVA
    assert json.loads(da) == {"mola": None} and da.rstrip(b" ") == a
    tam = b"x" * 1024
    assert ag.durum_dolgusu(tam) == tam                                         # zaten katiysa dokunulmaz
    assert len(ag.durum_dolgusu(b"x" * 1025)) == 1536
