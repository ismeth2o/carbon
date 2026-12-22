"""Seri hesabi gun basina sorgu atmaz; sonuc gun gun hesapla ayni."""
import random
from datetime import date, datetime, timedelta, timezone

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.program_servisi import ProgramServisi

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 10)


@pytest.fixture(params=["uyarlanir", "elle", "plan"])
def ortam(tmp_path, request):
    db = Database(str(tmp_path / "s.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 10, 12, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    sv.settings.set("hedef.mod", request.param)
    sv.settings.set("hedef.cekirdek_dk", 40)
    ids = []
    for ad in ("Mat", "Fiz", "Kim"):
        c = sv.courses.create(ad, "#38bdf8")
        ids.append(c["id"] if isinstance(c, dict) else c)
    prg = ProgramServisi.servislerden(sv)
    r = random.Random(3)
    # iki sablon surumu, rastgele gun istisnalari, gecmis hedef kayitlari (kucultmeli), rastgele calisma
    prg.sablon_kaydet({(g, ids[g % 3]): 30 + 10 * g for g in range(6)}, BUGUN - timedelta(days=200 + BUGUN.weekday()))
    prg.sablon_kaydet({(g, ids[(g + 1) % 3]): 20 for g in range(7)}, BUGUN - timedelta(days=70 + BUGUN.weekday()))
    for i in range(1, 190):
        d = BUGUN - timedelta(days=i)
        if r.random() < 0.1:
            prg.gun_istisnasi_kaydet(d, {ids[0]: r.choice([0, 15, 35, 90])}, zaman="2026-01-01T00:00:00+03:00")
        if r.random() < 0.5:
            db.conn.execute("INSERT OR IGNORE INTO hedef_gecmisi(tarih, etkin_dk, plan_dk, kucultuldu_dk) VALUES (?,?,?,?)",
                            (d.isoformat(), r.choice([30, 45, 60, 120]), 60, r.choice([None, None, 35])))
        if r.random() < 0.8:
            db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                            (r.choice(ids), f"{d.isoformat()}T10:00:00+03:00", f"{d.isoformat()}T12:00:00+03:00",
                             r.choice([600, 1800, 2400, 2700, 4000])))
    db.conn.commit()
    return sv, prg.hedef


def _gun_gun(hs, bas, bit):
    sonuc, d = {}, bas
    while d < bit:
        sonuc[d] = hs._etkin_cekirdek(d)
        d += timedelta(days=1)
    return sonuc


def test_toplu_esikler_gun_gun_hesapla_ayni(ortam):
    _, hs = ortam
    bas = BUGUN - timedelta(days=185)
    assert hs._seri_esikleri(bas, BUGUN) == _gun_gun(hs, bas, BUGUN)


def test_seri_sorgu_sayisi_gun_sayisina_bagli_degil(ortam):
    sv, hs = ortam
    sorgular = []
    sv.db.conn.set_trace_callback(sorgular.append)
    try:
        oz = hs.seri_ozeti()
    finally:
        sv.db.conn.set_trace_callback(None)
    secim = [q for q in sorgular if q.lstrip().upper().startswith("SELECT")]
    assert len(secim) < 40, len(secim)                 # eskiden ~700 (180 gun x 4)
    assert oz["seri"] >= 0
