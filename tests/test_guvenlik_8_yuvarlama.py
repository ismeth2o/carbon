"""Guvenlik 8: ilerleme yuzdesi yuvarlamasi.

round() ile hedefin %99,5'i "%100" gorunuyordu (kilit hala kapali, "kalan 1 dk · %100"); yan panel ayni gun asagi
yuvarladigi icin %99 diyordu. Artik tum hedef yuzdeleri core.gun.ilerleme_yuzdesi ile hesaplanir: en yakin tam sayi,
ama %100 yalniz hedef gercekten bitince gorunur.
"""
import pytest

from core.gun import ilerleme_yuzdesi
from services.program_servisi import ilerleme_hesapla


@pytest.mark.parametrize("yapilan,hedef,beklenen", [
    (0, 3600, 0), (3599, 3600, 99), (3582, 3600, 99), (3600, 3600, 100), (7200, 3600, 100),
    (1, 3600, 0), (100, 0, 0), (None, 3600, 0), (2, 3, 67), (1, 3, 33), (5, 8, 63), (-5, 100, 0),
])
def test_yuvarlanir_bitmeden_99_tavanli(yapilan, hedef, beklenen):
    assert ilerleme_yuzdesi(yapilan, hedef) == beklenen


def test_tavansiz():
    assert ilerleme_yuzdesi(150, 100, tavan=None) == 150


def test_program_ilerlemesi_bitmeden_yuz_gostermez():
    r = ilerleme_hesapla({1: 60}, {1: 3590})              # 10 sn kaldi
    assert r["tamam"] is False and r["kalan_sn"] == 10 and r["yuzde"] == 99
    r = ilerleme_hesapla({1: 60}, {1: 3600})
    assert r["tamam"] is True and r["yuzde"] == 100


def test_istatistik_hedef_yuzdesi_yan_panelle_ayni(tmp_path):
    from datetime import datetime, timezone, timedelta
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer

    TZ = timezone(timedelta(hours=3))

    class _Saat:
        def __init__(self, dt):
            self.dt = dt

        def now(self):
            return self.dt

        def now_iso(self):
            return self.dt.isoformat(timespec="seconds")

        def today_str(self):
            return self.dt.date().isoformat()

    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    sv = ServiceContainer(db, _Saat(datetime(2026, 12, 2, 20, 0, tzinfo=TZ)))
    db.conn.execute("INSERT OR IGNORE INTO courses(id, name, color) VALUES (1, 'Kimya', '#ff0000')")
    hedef_sn = int(sv.settings.get("work.daily_goal_minutes", 240)) * 60
    db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (1, ?, ?, ?)",
                    ("2026-12-02T10:00:00+03:00", "2026-12-02T15:00:00+03:00", hedef_sn - 30))
    db.conn.commit()
    ozet = sv.stats.get_summary("2026-12-02", "2026-12-02")
    assert ozet["goal_pct"] == 99
