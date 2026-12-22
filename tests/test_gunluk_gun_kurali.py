"""Gunluk sayfasi gun toplamini hedef / borc / program / seri ile AYNI kuralla hesaplar.

- Oturum TUMUYLE basladigi mantiksal gune sayilir (gun basi 04:00 sinirinda bolunmez; kasitli kural).
- yoksay=1 oturum listede gorunur (silinebilsin) ama toplama girmez.
- Calisan oturumun o ana kadarki net suresi hedef seridindeki gibi sayilir.
- Hedef = hedef seridindeki gun hedefi (uyarlanir/elle/plan), work.daily_goal_minutes degil.
Qt'siz, gecici DB.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.program_servisi import ProgramServisi

TZ = timezone(timedelta(hours=3))


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "g.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 10, 12, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    c = sv.courses.create("Mat", "#38bdf8")
    sv.cid = c["id"] if isinstance(c, dict) else c
    return sv


def _oturum(s, bas, dakika, duraklama_dk=0):
    """bas'ta baslar; dakika calisir (ortada duraklama_dk duraklama); durur. -> oturum id"""
    s.clock.set_fake(bas)
    o = s.work.start(s.cid)
    yarim = dakika * 60 // 2
    s.clock.advance(yarim)
    if duraklama_dk:
        s.work.pause(o["id"])
        s.clock.advance(duraklama_dk * 60)
        s.work.resume(o["id"])
    s.clock.advance(dakika * 60 - yarim)
    s.work.stop(o["id"])
    return o["id"]


def _hedef(s):
    return ProgramServisi.servislerden(s).hedef


def test_gun_basini_asan_oturum_bolunmez_basladigi_gune_sayilir(s):
    _oturum(s, datetime(2026, 12, 9, 3, 0, tzinfo=TZ), 120)             # 03:00-05:00 -> 8 Aralik mantiksal gunu
    s.clock.set_fake(datetime(2026, 12, 9, 12, tzinfo=TZ))
    dl, h = s.daily_log, _hedef(s)
    assert dl.get_daily_summary("2026-12-08")["total_work_seconds"] == 7200
    assert dl.get_daily_summary("2026-12-09")["total_work_seconds"] == 0
    assert h.gunluk_toplamlar(date(2026, 12, 8), date(2026, 12, 9)) == {date(2026, 12, 8): 7200}
    liste = dl.get_daily_work_sessions("2026-12-08")
    assert [(x["start_time"], x["end_time"], x["work_seconds"]) for x in liste] == [("03:00", "05:00", 7200)]
    assert dl.get_daily_work_sessions("2026-12-09") == []


def test_duraklama_dusulur_ve_yoksay_toplama_girmez(s):
    a = _oturum(s, datetime(2026, 12, 10, 9, tzinfo=TZ), 60, duraklama_dk=15)
    b = _oturum(s, datetime(2026, 12, 10, 11, tzinfo=TZ), 30)
    s.oturum_meta.oturum_sonu_kaydet(b, yoksay=1)
    s.clock.set_fake(datetime(2026, 12, 10, 13, tzinfo=TZ))
    oz = s.daily_log.get_daily_summary("2026-12-10")
    assert oz["total_work_seconds"] == 3600 == _hedef(s).gunluk_toplamlar(date(2026, 12, 10), date(2026, 12, 10))[
        date(2026, 12, 10)]
    assert oz["sessions_count"] == 1 and oz["by_course"][0]["seconds"] == 3600
    liste = {x["session_id"]: x for x in s.daily_log.get_daily_work_sessions("2026-12-10")}
    assert liste[a]["work_seconds"] == 3600 and not liste[a]["yoksay"]
    assert liste[b]["yoksay"] and liste[b]["work_seconds"] == 1800       # gorunur (silinebilir) ama sayilmaz
    assert liste[a]["start_time"] == "09:00" and liste[a]["end_time"] == "10:15"


def test_calisan_oturum_hedef_seridiyle_ayni(s):
    _oturum(s, datetime(2026, 12, 10, 8, tzinfo=TZ), 40)
    s.clock.set_fake(datetime(2026, 12, 10, 10, tzinfo=TZ))
    o = s.work.start(s.cid)
    s.clock.advance(25 * 60)
    oz = s.daily_log.get_daily_summary("2026-12-10")
    serit = _hedef(s).hedef_ozeti()
    assert oz["total_work_seconds"] == 65 * 60
    assert oz["total_work_seconds"] // 60 == serit["yapilan_dk"]
    suren = [x for x in s.daily_log.get_daily_work_sessions("2026-12-10") if x["session_id"] == o["id"]][0]
    assert suren["status"] == "devam ediyor" and suren["work_seconds"] == 25 * 60


def test_hedef_hedef_seridindeki_gun_hedefi(s):
    s.settings.set("work.daily_goal_minutes", 240)
    s.settings.set("hedef.mod", "elle")
    s.settings.set("hedef.elle_dk", 90)
    _oturum(s, datetime(2026, 12, 10, 9, tzinfo=TZ), 45)
    s.clock.set_fake(datetime(2026, 12, 10, 12, tzinfo=TZ))
    oz = s.daily_log.get_daily_summary("2026-12-10")
    serit = _hedef(s).hedef_ozeti()
    assert oz["goal_seconds"] == serit["hedef_dk"] * 60 == 90 * 60
    assert oz["goal_pct"] == serit["yuzde"] == 50


def test_gecmis_gun_hedefi_yazmadan_okunur_ve_kucultme_gorunur(s):
    h = _hedef(s)
    dun = h.etkin_hedef()                                           # 10 Aralik (bugun) kaydi
    kucuk = h.hedefi_kucult(None, h.cekirdek_dk())
    assert kucuk == h.cekirdek_dk() < dun
    s.clock.set_fake(datetime(2026, 12, 11, 12, tzinfo=TZ))        # ertesi gun: 10 Aralik artik gecmis
    once = s.db.conn.execute("SELECT COUNT(*) FROM hedef_gecmisi").fetchone()[0]
    assert s.daily_log.get_daily_summary("2026-12-10")["goal_seconds"] == kucuk * 60
    assert s.daily_log.get_daily_summary("2026-12-05")["goal_seconds"] == h.plan_dk(date(2026, 12, 5)) * 60
    assert s.db.conn.execute("SELECT COUNT(*) FROM hedef_gecmisi").fetchone()[0] == once   # okuma yazmaz


def test_hedef_servisi_yoksa_genel_hedef(s):
    s.daily_log.hedef = None
    s.settings.set("work.daily_goal_minutes", 120)
    assert s.daily_log.get_daily_summary("2026-12-10")["goal_seconds"] == 7200
