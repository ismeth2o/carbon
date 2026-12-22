"""Ders silme borc gecmisini bozmaz, oturum ek satirlarini yetim birakmaz.

Karar: ders silinince oturumlari (gecmisi) silinir (uyari bunu soyler), ama borc zinciri korunur: islenmis gunler
islenmis kalir (yeniden hesaplanmaz), diger derslerin borcu degismez. Qt'siz, gecici DB.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
PZT = date(2026, 12, 7)


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "d.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 7, 12, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    sv.settings.set("hedef.mod", "plan")
    a = sv.courses.create("Mat", "#38bdf8")
    b = sv.courses.create("Fiz", "#eab308")
    sv.mat = a["id"] if isinstance(a, dict) else a
    sv.fiz = b["id"] if isinstance(b, dict) else b
    from services.program_servisi import ProgramServisi
    ProgramServisi.servislerden(sv).sablon_kaydet({(g, sv.mat): 60 for g in range(7)} | {(0, sv.fiz): 30}, PZT)
    return sv


def _gun_gec(s, d):
    s.clock.set_fake(datetime(d.year, d.month, d.day, 12, tzinfo=TZ))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()


def _devirler(s):
    return [tuple(r) for r in s.db.conn.execute(
        "SELECT course_id, amount, reason FROM debts WHERE reason LIKE 'deficit:%' ORDER BY reason, course_id")]


def test_silinen_dersin_tek_borclu_gunu_islenmis_kalir_diger_borclar_degismez(s):
    _gun_gec(s, PZT + timedelta(days=1))          # Pzt: Mat 60 + Fiz 30 eksik (tavan 60 dk orantili: 40 + 20)
    o = s.work.start(s.fiz)                       # Sal: Fiz borcu (20 dk) kapatilir, Mat eksik kalir
    s.clock.advance(20 * 60)
    s.work.stop(o["id"])
    _gun_gec(s, PZT + timedelta(days=2))
    once = _devirler(s)
    assert {r[0] for r in once if r[2] == f"deficit:{PZT}"} == {s.mat, s.fiz}
    assert {r[0] for r in once if r[2] == f"deficit:{PZT + timedelta(days=1)}"} == {s.mat}
    s.courses.delete(s.mat)
    sonra = _devirler(s)
    assert [r for r in sonra if r[2] == f"deficit:{PZT}"] == [r for r in once if r[2] == f"deficit:{PZT}" and r[0] == s.fiz]
    sal = [r for r in sonra if r[2] == f"deficit:{PZT + timedelta(days=1)}"]
    assert sal == [(None, 0.0, f"deficit:{PZT + timedelta(days=1)}")]          # islendi isareti: gun yeniden hesaplanmaz
    s.debts._son_islenen = None
    s.debts.carry_over_missing()
    assert _devirler(s) == sonra


def test_ders_silinince_oturum_ekleri_silinir_ihtiyac_kaydi_kalir(s):
    o = s.work.start(s.mat)
    s.clock.advance(600)
    s.work.stop(o["id"])
    s.oturum_meta.oturum_sonu_kaydet(o["id"], odak_puani=4, not_metni="not")
    s.breaks.log_need_break(s.mat, 300)
    diger = s.work.start(s.fiz)
    s.clock.advance(60)
    s.work.stop(diger["id"])
    s.oturum_meta.oturum_sonu_kaydet(diger["id"], odak_puani=3)
    s.courses.delete(s.mat)
    meta = {r[0] for r in s.db.conn.execute("SELECT session_id FROM oturum_meta")}
    assert meta == {diger["id"]}
    assert s.db.conn.execute("SELECT COUNT(*) FROM oturum_notu WHERE session_id = ?", (o["id"],)).fetchone()[0] == 0
    assert s.breaks.need_break_count_today() == 1


def test_gunlukten_oturum_silinince_ekleri_de_silinir(s):
    o = s.work.start(s.mat)
    s.clock.advance(600)
    s.work.stop(o["id"])
    s.oturum_meta.oturum_sonu_kaydet(o["id"], odak_puani=4, yoksay=1, not_metni="x")
    assert s.daily_log.delete_work_session(o["id"]) is True
    for tablo in ("oturum_meta", "oturum_notu"):
        assert s.db.conn.execute(f"SELECT COUNT(*) FROM {tablo}").fetchone()[0] == 0
