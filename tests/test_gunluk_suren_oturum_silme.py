"""Bagimsiz inceleme O1: Gunluk sayfasindan suren oturum silinememeli; gecmis gunden silinen oturum borcu guncellemeli."""
import os
from datetime import datetime, timedelta, timezone

import pytest

from database.db import Database
from database.migrations import migrate
from core.clock import Clock
from services.container import ServiceContainer

TR = timezone(timedelta(hours=3))


def _kur(tmp_path):
    db = Database(os.path.join(str(tmp_path), "t.db")); migrate(db)
    saat = Clock(); saat.set_fake(datetime(2026, 12, 14, 9, 0, tzinfo=TR))
    s = ServiceContainer(db, saat)
    s.settings.set("hedef.mod", "plan")
    s.settings.set("work.debt_max_minutes", 600)
    cid = s.courses.create("Mat", "#fff")["id"]
    return db, saat, s, cid


def test_suren_oturum_silinemez_ve_duraklat_calisir(tmp_path):
    db, saat, s, cid = _kur(tmp_path)
    o = s.work.start(cid)
    saat.set_fake(datetime(2026, 12, 14, 9, 30, tzinfo=TR))
    with pytest.raises(ValueError):
        s.daily_log.delete_work_session(o["id"])
    s.work.pause(o["id"])                                        # eskiden FOREIGN KEY hatasi veriyordu
    s.work.resume(o["id"])
    saat.set_fake(datetime(2026, 12, 14, 10, 0, tzinfo=TR))
    assert s.work.stop(o["id"])["net_seconds"] == 3600


def test_biten_oturum_silinir(tmp_path):
    db, saat, s, cid = _kur(tmp_path)
    o = s.work.start(cid)
    saat.set_fake(datetime(2026, 12, 14, 10, 0, tzinfo=TR))
    s.work.stop(o["id"])
    assert s.daily_log.delete_work_session(o["id"]) is True
    assert db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0
    assert db.conn.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0] == 0


def test_gecmis_gunden_silinen_oturum_borcu_gunceller(tmp_path):
    db, saat, s, cid = _kur(tmp_path)
    o = s.work.start(cid)
    saat.set_fake(datetime(2026, 12, 14, 13, 0, tzinfo=TR))    # 4 saat: hedef tamam
    s.work.stop(o["id"])
    saat.set_fake(datetime(2026, 12, 15, 9, 0, tzinfo=TR))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()
    oku = lambda: [(r[0], r[1]) for r in db.conn.execute("SELECT reason, amount FROM debts WHERE reason LIKE 'deficit:%'")]
    assert oku() == [("deficit:2026-12-14", 0.0)]
    s.daily_log.delete_work_session(o["id"])
    assert oku() == [("deficit:2026-12-14", 4 * 3600.0)]       # calisma silindi: 240 dk eksik
