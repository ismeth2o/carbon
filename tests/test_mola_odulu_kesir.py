"""Mola odulu parca parca verilirken kesir oturum boyunca tasinir.

Eskiden her calisma parcasi once saniyeye, sonra odul ayri yuvarlaniyordu: 60/10 oraninda 3 sn'lik parca 0 sn,
4 sn'lik parca 1 sn odul aliyordu (kamera titremesinde bakiye asagi ya da yukari kayiyordu).
"""
from datetime import datetime, timedelta, timezone

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "m.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 10, 10, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    c = sv.courses.create("Mat", "#38bdf8")                # varsayilan 60 dk calisma / 10 dk mola
    sv.cid = c["id"] if isinstance(c, dict) else c
    return sv


def _titreyen_oturum(s, parca_sn, adet, ara_sn=1):
    o = s.work.start(s.cid)
    for i in range(adet):
        s.clock.advance(parca_sn)
        s.work.pause(o["id"])
        s.clock.advance(ara_sn)
        if i < adet - 1:
            s.work.resume(o["id"])
    s.work.stop(o["id"])
    return o["id"]


@pytest.mark.parametrize("parca_sn, adet, beklenen", [
    (3, 20, 10),        # 60 sn calisma -> 10 sn (eskiden 0)
    (4, 15, 10),        # 60 sn calisma -> 10 sn (eskiden 15)
    (7, 30, 35),        # 210 sn -> 35 sn
    (1, 59, 9),         # 59 sn -> 9,83: verilmeyen kesir < 1 sn
])
def test_parcali_odul_toplam_net_sureye_gore(s, parca_sn, adet, beklenen):
    _titreyen_oturum(s, parca_sn, adet)
    assert s.breaks.balance(0) == beklenen


def test_tek_parca_eskisi_gibi(s):
    o = s.work.start(s.cid)
    s.clock.advance(3600)
    s.work.stop(o["id"])
    assert s.breaks.balance(0) == 600


def test_kesir_baska_oturuma_tasinmaz(s):
    _titreyen_oturum(s, 5, 1)                               # 5 sn -> 0,83: verilmez
    assert s.breaks.balance(0) == 0
    _titreyen_oturum(s, 5, 1)                               # yeni oturum: onceki kesir atildi
    assert s.breaks.balance(0) == 0
    assert s.work._odul_artigi == {}


def test_farkli_oran_kesirli_odul(s):
    s.courses.update_settings(s.cid, break_minutes=7, reward_multiplier=1.0)
    assert s.courses.get_settings_at(s.cid)["break_minutes"] == 7
    _titreyen_oturum(s, 2, 90)                              # 180 sn x 7/60 = 21 (parca basina 0,23)
    assert s.breaks.balance(0) == 21
