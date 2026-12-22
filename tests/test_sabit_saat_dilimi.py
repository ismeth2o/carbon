"""Uygulama zamanlari OS saat diliminden bagimsiz, sabit +03 (G15 K01).

Windows saat dilimi degistirilse de: kapanis izi metni, program kayit zamanlari (telefonun epoch zamaniyla siralanir),
saatsiz 'bugun' ve kapanis hatirlatmasi +03'e gore. Testler sureci gecici olarak baska bir OS diliminde calistirir.
"""
import os
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from core import gun as G
from core import kapanis_izi as ki
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture
def os_dilimi(monkeypatch):
    """Sureci New York saat dilimine alir (yalniz tzset olan sistemlerde)."""
    if not hasattr(time, "tzset"):
        pytest.skip("tzset yok (Windows)")
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def test_kapanis_izi_metni_os_diliminden_bagimsiz(os_dilimi):
    an = int(datetime(2026, 12, 12, 1, 30, tzinfo=TZ).timestamp())     # +03 01:30 = New York'ta onceki gun 17:30
    simdi = int(datetime(2026, 12, 12, 9, 0, tzinfo=TZ).timestamp())
    assert ki.gun_metni(an, simdi) == "bugün"
    k = {"kapanis_an": an, "kapali_sn": 7 * 3600 + 30 * 60}
    assert ki.kapanis_metni(k, simdi) == "Uygulama engel sürerken kapandı (bugün 01:30) ve 7 sa 30 dk kapalı kaldı."


def test_saatsiz_mantiksal_bugun_gun_basini_uygular(monkeypatch):
    monkeypatch.setattr(G, "tr_simdi", lambda: datetime(2026, 12, 12, 2, 0, tzinfo=TZ))
    assert G.mantiksal_bugun(None) == date(2026, 12, 11)               # 04:00'ten once: onceki gun
    monkeypatch.setattr(G, "tr_simdi", lambda: datetime(2026, 12, 12, 5, 0, tzinfo=TZ))
    assert G.mantiksal_bugun(None) == date(2026, 12, 12)


def test_tr_simdi_metin_bicimi(os_dilimi):
    dilimli, dilimsiz = G.tr_simdi_metin(), G.tr_simdi_metin(dilimli=False)
    assert dilimli.endswith("+03:00") and len(dilimsiz) == 19
    fark = abs(datetime.fromisoformat(dilimli).timestamp() - time.time())
    assert fark < 5                                                     # dogru an (OS dilimi New York olsa da)
    assert dilimsiz == dilimli[:19]


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "z.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 10, 12, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    c = sv.courses.create("Mat", "#38bdf8")
    sv.cid = c["id"] if isinstance(c, dict) else c
    return sv


def test_program_kayit_zamani_epoch_ile_dogru_siralanir(s, os_dilimi):
    from services.program_servisi import ProgramServisi
    from services.program_uzak import son_degisiklik
    prg = ProgramServisi.servislerden(s)
    once = time.time()
    prg.gunu_iptal_et(date(2026, 12, 10), "Diğer")
    z = prg.iptal_kaydi(date(2026, 12, 10))["zaman"]
    assert z.endswith("+03:00")
    assert abs(son_degisiklik(prg, date(2026, 12, 10)) - once) < 5     # telefonun epoch zamaniyla ayni olcek


def test_kapanis_hatirlatmasi_gece_yarisindan_sonra_da(s):
    from services.kapanis_servisi import KapanisServisi
    o = s.work.start(s.cid)
    s.clock.set_fake(datetime(2026, 12, 10, 13, tzinfo=TZ))
    s.work.stop(o["id"])
    k = KapanisServisi(s.db, s.settings, s.clock, s.courses)
    assert k.hatirlatma_zamani_mi(datetime(2026, 12, 10, 23, 0, tzinfo=TZ)) is False      # 23:30'dan once
    assert k.hatirlatma_zamani_mi(datetime(2026, 12, 10, 23, 45, tzinfo=TZ)) is True
    assert k.hatirlatma_zamani_mi(datetime(2026, 12, 11, 1, 0, tzinfo=TZ)) is True        # mantiksal gun hala 10'u
    # baska dilimde verilen an +03'e cevrilir: 22:15Z = 01:15 (+03)
    assert k.hatirlatma_zamani_mi(datetime(2026, 12, 10, 22, 15, tzinfo=timezone.utc)) is True
    assert k.hatirlatma_zamani_mi(datetime(2026, 12, 11, 5, 0, tzinfo=TZ)) is False       # yeni gun, calisma yok
