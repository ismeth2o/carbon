"""Acilista aktif_durum kaydi yoksa / baska oturuma aitse acik calisma parcasi kaybolmaz.

Son canli an bilinmiyorsa yedek canlilik izi (kapanis_izi_durum.son_canli, ~60 sn'de bir) kullanilir; o da yoksa
eskisi gibi parca baslangicinda kapatilir (kapali sure asla calisma sayilmaz). Qt'siz, gecici DB.
"""
from datetime import datetime, timedelta, timezone

import pytest

from core import oturum_makinesi as om
from core.clock import Clock
from core.kapanis_izi import KapanisIzi
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.mola_asim_servisi import MolaAsimServisi

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 10, 9, tzinfo=TZ)


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "y.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(T0)
    sv = ServiceContainer(db, clock)
    c = sv.courses.create("Mat", "#38bdf8")
    sv.cid = c["id"] if isinstance(c, dict) else c
    return sv


def _ac(s, kayit, iz_once=False):
    """Uygulama yeniden acildi: yeni servis kapsayicisi + makine, geri yukleme uygulanir. iz_once: yeni surecin kapanis
    izi (KapanisIzi.acilis, son canli = simdi) geri yuklemeden ONCE yazilir (sira bagimliligi olmamali)."""
    yeni = ServiceContainer(s.db, s.clock)
    if iz_once:
        KapanisIzi(s.db, saat=lambda: s.clock.now().timestamp()).acilis()
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(yeni, m)
    servis.uygula(m.geri_yukle(kayit, yeni.work.get_active()))
    return m


def _iz(s, an):
    iz = KapanisIzi(s.db, saat=lambda: an.timestamp())
    iz.acilis()
    iz.canli()


def test_kayit_yokken_yedek_iz_son_canli_ana_kadar_sayar(s):
    o = s.work.start(s.cid)
    _iz(s, T0 + timedelta(hours=2, minutes=-1))            # onceki calismanin son canli izi: 1 sa 59 dk
    s.clock.set_fake(T0 + timedelta(hours=5))               # 3 saat kapali kaldi
    m = _ac(s, None)                                        # aktif_durum yazilamamisti
    assert m.durum.duraklatildi and m.durum.elle_duraklatti
    assert s.work.compute_net_seconds(o["id"]) == 2 * 3600 - 60
    assert s.breaks.balance(0) == (2 * 3600 - 60) // 6      # odul de o ana kadar


def test_kayit_baska_oturuma_aitse_de_yedek_iz(s):
    o = s.work.start(s.cid)
    _iz(s, T0 + timedelta(minutes=50))
    s.clock.set_fake(T0 + timedelta(hours=1))
    kayit = {"mod": om.CALISMA, "ders_id": s.cid, "oturum_id": o["id"] + 99, "bitis_ts": None, "planlanan_sn": 0,
             "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": (T0 + timedelta(minutes=55)).timestamp()}
    _ac(s, kayit)
    assert s.work.compute_net_seconds(o["id"]) == 50 * 60


def test_iz_de_yoksa_parca_baslangicinda_kapanir(s):
    o = s.work.start(s.cid)
    s.clock.set_fake(T0 + timedelta(hours=3))
    _ac(s, None)
    assert s.work.compute_net_seconds(o["id"]) == 0


def test_iz_parca_baslangicindan_once_ya_da_ileride_ise_sinirlanir(s):
    _iz(s, T0 - timedelta(hours=1))                         # eski calismaya ait iz: parca baslangicina kirpilir
    o = s.work.start(s.cid)
    s.clock.set_fake(T0 + timedelta(hours=1))
    _ac(s, None)
    assert s.work.compute_net_seconds(o["id"]) == 0
    s.work.resume(o["id"])
    _iz(s, T0 + timedelta(hours=9))                         # saat ileri alinmisken yazilmis iz: simdiye kirpilir
    s.clock.set_fake(T0 + timedelta(hours=2))
    _ac(s, None)
    assert s.work.compute_net_seconds(o["id"]) == 3600


def test_yeni_surecin_izi_once_yazilsa_da_onceki_son_canli_kullanilir(s):
    """Geri yukleme ile kapanis izinin acilisi arasindaki sira kapali sureyi calisma saydirmaz."""
    o = s.work.start(s.cid)
    _iz(s, T0 + timedelta(minutes=40))                      # onceki calismanin son canli ani
    s.clock.set_fake(T0 + timedelta(hours=4))
    _ac(s, None, iz_once=True)                              # yeni surec izi (son canli = simdi) once yazdi
    assert s.work.compute_net_seconds(o["id"]) == 40 * 60   # 4 saat degil
