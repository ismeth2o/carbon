"""Gunluk kullanim eklemeleri (2026-12-12) guvenlik incelemesi: regresyon testleri.

- /v2/durum `mola.bitis` ayni mola icin her istekte AYNI (saniye alti fazdan bagimsiz): telefon PC molasini bitis
  dizgesiyle tanir; bitis 1 sn oynayinca "1 dk kaldi" / "bitti" bildirimi iki kez cikiyordu.
- /v2/durum ek alanlari telefonun sozlesme dogrulamasindan gecer ve uc noktayi salt okunur birakir.
Gecici veritabani; gercek derslik.db'ye dokunulmaz.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from core.clock import Clock
from core.durum_api import DurumAPI
from core.oturum_makinesi import OturumMakinesi
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)


@pytest.fixture
def servisler(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(T0)
    s = ServiceContainer(db, clock)
    s.clock = clock
    yield s
    db.close()


def _molada(servisler, bitis_sn, planlanan=900, ihtiyac=False):
    m = OturumMakinesi(saat=servisler.clock.now)
    if ihtiyac:
        m.durum.ihtiyac_modu = True
    else:
        m.durum.mola_modu = True
    m.durum.planlanan_sn = planlanan
    m.durum.bitis_ts = T0.timestamp() + bitis_sn
    return m, DurumAPI(servisler, ana_sayfa=lambda: SimpleNamespace(_makine=m))


@pytest.mark.parametrize("ihtiyac", [False, True])
def test_ayni_molanin_bitisi_saniye_alti_fazda_oynamaz(servisler, ihtiyac):
    _m, api = _molada(servisler, 600.4, ihtiyac=ihtiyac)
    gorulen = set()
    for ms in (0, 200, 599, 700, 999, 90_300, 180_650, 590_100):
        servisler.clock.set_fake(T0 + timedelta(milliseconds=ms))
        gorulen.add(api.mola_durumu()["bitis"])
    assert gorulen == {"2026-12-06T12:10:00+03:00"}


def test_mola_bitisi_kalan_sn_sinirini_asmaz(servisler):
    """Saat geri alininca kalan_sn() planlanana kirpilir: bitis de kirpilmis kalandan ileri gitmez."""
    m, api = _molada(servisler, 600.0, planlanan=300)
    d = api.mola_durumu()
    assert d["bitis"] == "2026-12-06T12:05:00+03:00" and d["sure_sn"] == 300
    m.durum.bitis_ts = T0.timestamp() + 99999          # bozuk / cok ileri bitis: en cok 6 saat
    m.durum.planlanan_sn = 99999
    d = api.mola_durumu()
    assert datetime.fromisoformat(d["bitis"]) - T0 <= timedelta(hours=6) and d["sure_sn"] == 6 * 3600


def test_mola_bitti_ya_da_makine_saati_okunamazsa(servisler):
    m, api = _molada(servisler, 0.4)
    servisler.clock.set_fake(T0 + timedelta(seconds=1))
    assert api.mola_durumu() is None                    # suresi dolmus (asim) mola bildirilmez

    def patla():
        raise RuntimeError("saat yok")
    m2, api2 = _molada(servisler, 120.0)
    servisler.clock.set_fake(T0)
    m2.simdi = patla
    m2.kalan_sn = lambda: 120
    assert api2.mola_durumu() == {"bitis": "2026-12-06T12:02:00+03:00", "sure_sn": 900}


def _telefon_kabul_eder(cevap):
    """telefon ag/DurumEkleri.kt kurallari (sozlesme): tip ve aralik."""
    simdi = datetime.fromisoformat(cevap["simdi"])
    seri, koc, mola = cevap["seri"], cevap["koc"], cevap["mola"]
    assert type(seri["gun"]) is int and 0 <= seri["gun"] <= 3650 and isinstance(seri["bugun_tuttu"], bool)
    assert koc["durum"] in ("geride", "hedef_tamam") and type(koc["eksik_dk"]) is int and 0 <= koc["eksik_dk"] <= 1440
    if mola is not None:
        bitis = datetime.fromisoformat(mola["bitis"])
        assert bitis.utcoffset() is not None and len(mola["bitis"]) <= 40
        assert type(mola["sure_sn"]) is int and 1 <= mola["sure_sn"] <= 6 * 3600
        assert simdi - timedelta(hours=6) <= bitis <= simdi + timedelta(hours=6)
        assert bitis <= simdi + timedelta(seconds=mola["sure_sn"] + 60)


def _db_izi(db):
    c = db.conn
    tablolar = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    return {t: sorted(repr(tuple(x)) for x in c.execute(f'SELECT * FROM "{t}"').fetchall()) for t in tablolar}


def test_durum_ucu_ek_alanlar_sozlesmede_ve_salt_okunur(servisler):
    from eklentiler.telefon_esitleme.servis import EsitlemeServisi
    m, api = _molada(servisler, 600.7)
    api = api.izinli({"oturum_yazma"})
    servis = EsitlemeServisi(api, lambda: None, lambda *a, **k: None, lambda *a, **k: [], pc_adi="PC",
                             saat=lambda: servisler.clock.now().timestamp())
    iz_once = _db_izi(servisler.db)
    for ms in (100, 900, 45_500):
        servisler.clock.set_fake(T0 + timedelta(milliseconds=ms))
        kod, cevap = servis.isle("GET", "/v2/durum", b"")
        assert kod == 200
        _telefon_kabul_eder(cevap)
        assert cevap["mola"]["bitis"] == "2026-12-06T12:10:01+03:00"
    for metot in ("POST", "PUT", "DELETE"):
        kod, _ = servis.isle(metot, "/v2/durum", b'{"mola": null, "seri": {"gun": 3650, "bugun_tuttu": true}}')
        assert kod in (404, 405)
    assert m.durum.mola_modu and m.durum.bitis_ts == T0.timestamp() + 600.7 and m.durum.planlanan_sn == 900
    assert _db_izi(servisler.db) == iz_once                                   # GET de yazma denemesi de DB'ye dokunmaz
