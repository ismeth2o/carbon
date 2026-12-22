"""P2: mantiksal gun (general.day_start_hour, varsayilan 04:00) istatistik, takvim, gunluk kayit, ana ozet ve grafiklerde.

Kural: calisma BASLADIGI mantiksal gune sayilir (istatistik/ozet/grafik/gunluk kayit toplamlari); takvim ve gunluk kayit
saat bloklari gun sinirini asan oturumu SINIRDAN boler. Testler gecici DB kullanir.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timezone, timedelta

import pytest

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from core import gun as G
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.calendar_adapter import CalendarAdapter
from services.stats_grafik_veri import gunluk_ders_serisi, saatlik_dakika
from ui.pages.ana import yan_panel

TZ = timezone(timedelta(hours=3))


class _Saat:
    def __init__(self, dt):
        self.dt = dt

    def now(self):
        return self.dt

    def now_iso(self):
        return self.dt.isoformat()


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    db.conn.execute("PRAGMA foreign_keys = OFF")
    sv = ServiceContainer(db, _Saat(datetime(2026, 12, 2, 12, 0, tzinfo=TZ)))
    db.conn.execute("INSERT OR IGNORE INTO courses(id, name, color) VALUES (1, 'Kimya', '#ff0000')")
    db.conn.commit()
    return sv


def _oturum(s, bas, bit, net):
    cur = s.db.conn.execute(
        "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (1, ?, ?, ?)", (bas, bit, net))
    sid = cur.lastrowid
    s.db.conn.execute(
        "INSERT INTO timeline_events(session_id, start_ts, end_ts, event_type, course_id) VALUES (?, ?, ?, 'work', 1)",
        (sid, bas, bit))
    s.db.conn.commit()
    return sid


def _mola(s, ts, amount, reason="planned_break"):
    s.db.conn.execute("INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (1, ?, ?, ?)",
                      (ts, amount, reason))
    s.db.conn.commit()


def test_gun_yardimcilari():
    assert G.mantiksal_gun_araligi("2026-12-01") == ("2026-12-01T04:00:00+03:00", "2026-12-02T04:00:00+03:00")
    assert G.mantiksal_gun_araligi(date(2026, 12, 1), {"general.day_start_hour": 0}) == (
        "2026-12-01T00:00:00+03:00", "2026-12-02T00:00:00+03:00")
    assert G.mantiksal_aralik("2026-12-01", "2026-12-03")[1] == "2026-12-04T04:00:00+03:00"
    assert G.ts_mantiksal_gun("2026-12-02T01:00:00+03:00") == "2026-12-01"
    assert G.ts_mantiksal_gun("2026-12-02T03:59:59+03:00") == "2026-12-01"
    assert G.ts_mantiksal_gun("2026-12-02T04:00:01+03:00") == "2026-12-02"
    assert G.ts_mantiksal_gun("2026-12-02T01:00:00+03:00", {"general.day_start_hour": 0}) == "2026-12-02"
    assert G.ts_mantiksal_gun(None) == "" and G.ts_mantiksal_gun("bozuk") == ""


def test_istatistik_gece_calismasi_onceki_gune(s):
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    _oturum(s, "2026-12-02T04:00:01+03:00", "2026-12-02T04:30:01+03:00", 1800)
    d1 = s.stats.get_summary("2026-12-01", "2026-12-01")
    d2 = s.stats.get_summary("2026-12-02", "2026-12-02")
    assert d1["total_seconds"] == 3600 and d2["total_seconds"] == 1800
    seri = s.stats.get_daily_work_series("2026-12-01", "2026-12-02")
    assert seri["seconds"] == [3600, 1800]
    assert [x["total_seconds"] for x in s.stats.get_subject_breakdown("2026-12-01", "2026-12-01")] == [3600]
    assert s.stats.get_subject_distribution("2026-12-02", "2026-12-02")[0]["seconds"] == 1800
    assert s.stats.get_all_time_range() == ("2026-12-01", "2026-12-02")


def test_istatistik_bugun_araligi_mantiksal(s):
    s.clock.dt = datetime(2026, 12, 2, 1, 0, tzinfo=TZ)
    assert s.stats.get_today_range() == ("2026-12-01", "2026-12-01")
    s.clock.dt = datetime(2026, 12, 2, 4, 0, 1, tzinfo=TZ)
    assert s.stats.get_today_range() == ("2026-12-02", "2026-12-02")
    assert s.stats.get_last_n_days_range(3)[1] == "2026-12-02"


def test_day_start_0_eski_davranis(s):
    s.settings.set("general.day_start_hour", 0)
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    assert s.stats.get_summary("2026-12-02", "2026-12-02")["total_seconds"] == 3600
    assert s.stats.get_summary("2026-12-01", "2026-12-01")["total_seconds"] == 0
    s.clock.dt = datetime(2026, 12, 2, 1, 0, tzinfo=TZ)
    assert s.stats.get_today_range() == ("2026-12-02", "2026-12-02")
    assert s.stats._date_range_params("2026-12-02", "2026-12-02") == (
        "2026-12-02T00:00:00+03:00", "2026-12-03T00:00:00+03:00")


def test_grafik_verisi(s):
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    bas, bit = s.stats._date_range_params("2026-12-01", "2026-12-01")
    seri = gunluk_ders_serisi(s.db, bas, bit, ["2026-12-01"], s.settings)
    assert seri[0]["saniye"] == [3600]
    saat = saatlik_dakika(s.db, bas, bit)
    assert sum(saat["toplam"]) == pytest.approx(3600) and saat["toplam"][1] == pytest.approx(3600)
    bas2, bit2 = s.stats._date_range_params("2026-12-02", "2026-12-02")
    assert sum(saatlik_dakika(s.db, bas2, bit2)["toplam"]) == 0


def test_ana_ozet(s):
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    _mola(s, "2026-12-02T01:30:00+03:00", -300)
    _mola(s, "2026-12-02T05:00:00+03:00", -900)
    assert yan_panel.bugun_ozeti_oku(s.db, "2026-12-01", s.settings) == (3600, 300)
    assert yan_panel.bugun_ozeti_oku(s.db, "2026-12-02", s.settings) == (0, 900)
    assert yan_panel.ders_sureleri_oku(s.db, "2026-12-01", s.settings) == {1: 3600}
    s.clock.dt = datetime(2026, 12, 2, 1, 0, tzinfo=TZ)
    assert yan_panel.bugun_kodu(s) == "2026-12-01"
    s.clock.dt = datetime(2026, 12, 2, 4, 0, 1, tzinfo=TZ)
    assert yan_panel.bugun_kodu(s) == "2026-12-02"
    s.settings.set("general.day_start_hour", 0)
    assert yan_panel.bugun_ozeti_oku(s.db, "2026-12-02", s.settings) == (3600, 300 + 900)


def test_takvim(s):
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    _mola(s, "2026-12-02T01:30:00+03:00", -300)
    _mola(s, "2026-12-02T05:00:00+03:00", -900)
    k = CalendarAdapter(s)
    assert k.get_daily_work_minutes(date(2026, 12, 1)) == 60
    assert k.get_daily_work_minutes(date(2026, 12, 2)) == 0
    assert k.get_breaks_for_date(date(2026, 12, 1))["used_minutes"] == 5
    assert k.get_breaks_for_date(date(2026, 12, 2))["used_minutes"] == 15
    # saat blogu yerel saati gosterir (UTC'ye cevrilmez)
    assert k.get_sessions_for_date(date(2026, 12, 1))[0]["started_at"].hour == 1


def test_takvim_gun_siniri_asan_oturum_basladigi_gune_sayilir(s):
    """Takvim de diger ekranlar gibi kesintisiz oturumu basladigi gune sayar (eskiden 30 + 30)."""
    _oturum(s, "2026-12-02T03:30:00+03:00", "2026-12-02T04:30:00+03:00", 3600)
    k = CalendarAdapter(s)
    assert k.get_daily_work_minutes(date(2026, 12, 1)) == 60
    assert k.get_daily_work_minutes(date(2026, 12, 2)) == 0
    assert s.stats.get_summary("2026-12-01", "2026-12-01")["total_seconds"] == 3600
    blok = k.get_sessions_for_date(date(2026, 12, 1))[0]
    assert blok["ended_at"].hour == 4 and blok["ended_at"].minute == 0     # cizim gun sonunda kesilir


def test_takvim_duraklamayi_ve_yoksayi_diger_ekranlarla_ayni_sayar(s):
    _oturum(s, "2026-12-02T10:00:00+03:00", "2026-12-02T12:00:00+03:00", 3600)   # 1 sa duraklama
    _oturum(s, "2026-12-02T13:00:00+03:00", "2026-12-02T13:40:00+03:00", 2400)
    sid = s.db.conn.execute("SELECT MAX(id) FROM work_sessions").fetchone()[0]
    s.oturum_meta.oturum_sonu_kaydet(sid, yoksay=1)
    k = CalendarAdapter(s)
    assert k.get_daily_work_minutes(date(2026, 12, 2)) == 60
    assert s.stats.get_summary("2026-12-02", "2026-12-02")["total_seconds"] == 3600


def test_gunluk_kayit(s):
    _oturum(s, "2026-12-02T01:00:00+03:00", "2026-12-02T02:00:00+03:00", 3600)
    _oturum(s, "2026-12-02T04:00:01+03:00", "2026-12-02T04:30:01+03:00", 1800)
    _mola(s, "2026-12-02T01:30:00+03:00", -300)
    s.db.conn.execute("INSERT INTO penalties(course_id, ts, penalty_seconds) VALUES (1, '2026-12-02T02:00:00+03:00', 120)")
    s.db.conn.commit()
    d1 = s.daily_log.get_daily_summary("2026-12-01")
    d2 = s.daily_log.get_daily_summary("2026-12-02")
    assert d1["total_work_seconds"] == 3600 and d2["total_work_seconds"] == 1800
    assert d1["break_used_seconds"] == 300 and d2["break_used_seconds"] == 0
    assert d1["penalty_seconds"] == 120 and d2["penalty_seconds"] == 0
    assert s.daily_log.get_daily_work_sessions("2026-12-01")[0]["start_time"] == "01:00"
    s.settings.set("general.day_start_hour", 0)
    assert s.daily_log.get_daily_summary("2026-12-02")["total_work_seconds"] == 5400
    assert s.daily_log.get_daily_summary("2026-12-01")["total_work_seconds"] == 0


def test_gunluk_kayit_sayfasi_bugun_mantiksal(s):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from ui.pages.daily_log_page import DailyLogPage
    s.clock.dt = datetime(2026, 12, 2, 1, 0, tzinfo=TZ)
    assert DailyLogPage(s).current_date == date(2026, 12, 1)


def test_ana_ozet_ceza_mola_sayilmaz(s):
    """Ana sayfa 'Bugün -> Mola' Molalar sayfasıyla aynı: ceza kullanılan mola değildir."""
    _mola(s, "2026-12-02T10:00:00+03:00", -300)
    _mola(s, "2026-12-02T11:00:00+03:00", -600, reason="penalty")
    assert yan_panel.bugun_ozeti_oku(s.db, "2026-12-02", s.settings)[1] == 300
