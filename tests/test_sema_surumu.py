"""Surumlu gocler (PRAGMA user_version)."""
import sqlite3

import pytest

from database.db import Database
from database.migrations import GOCLER, migrate, sema_surumu
from database.schema import SCHEMA_VERSION


def _kolonlar(db, tablo):
    return {r[1] for r in db.conn.execute(f"PRAGMA table_info({tablo})")}


def test_sifirdan_veritabani_son_surumde(tmp_path):
    db = Database(str(tmp_path / "a.db"))
    assert migrate(db) == SCHEMA_VERSION == GOCLER[-1][0]
    assert sema_surumu(db) == SCHEMA_VERSION
    assert {"yoksay"} <= _kolonlar(db, "oturum_meta") and "ref_event_id" in _kolonlar(db, "penalties")
    assert migrate(db) == SCHEMA_VERSION                      # tekrar calismasi zararsiz


def test_eski_surumsuz_veritabanina_eksik_kolonlar_eklenir_veri_korunur(tmp_path):
    yol = tmp_path / "eski.db"
    c = sqlite3.connect(str(yol))
    c.executescript("""
        CREATE TABLE penalties (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER, seconds INTEGER,
                                reason TEXT, created_at TEXT);
        INSERT INTO penalties(course_id, seconds, reason, created_at) VALUES (1, 30, 'x', '2025-01-01');
        CREATE TABLE oturum_meta(session_id INTEGER PRIMARY KEY, konu TEXT);
        INSERT INTO oturum_meta(session_id, konu) VALUES (7, 'turev');""")
    c.commit()
    c.close()
    db = Database(str(yol))
    assert sema_surumu(db) == 0
    migrate(db)
    assert sema_surumu(db) == SCHEMA_VERSION
    assert {"ts", "penalty_seconds", "unauthorized_seconds", "multiplier", "deducted_seconds", "debt_seconds",
            "ref_event_id"} <= _kolonlar(db, "penalties")
    assert tuple(db.conn.execute("SELECT course_id, seconds, penalty_seconds, ts FROM penalties").fetchone()) == \
        (1, 30, 0, "")
    assert tuple(db.conn.execute("SELECT session_id, konu, yoksay FROM oturum_meta").fetchone()) == (7, "turev", 0)
    from services.hedef_servisi import yoksay_kosulu
    assert yoksay_kosulu(db.conn) != ("", "")                 # yoksay artik her zaman uygulanir


def test_daha_yeni_surumun_veritabanina_dokunulmaz(tmp_path):
    db = Database(str(tmp_path / "yeni.db"))
    db.conn.execute("PRAGMA user_version = 99")
    db.conn.commit()
    assert migrate(db) == 99 and sema_surumu(db) == 99


def test_goc_adimi_hata_verirse_surum_ilerlemez(tmp_path, monkeypatch):
    import database.migrations as M
    db = Database(str(tmp_path / "h.db"))

    def bozuk(conn):
        conn.execute("CREATE TABLE yarim(x)")
        raise RuntimeError("goc yarida")
    monkeypatch.setattr(M, "GOCLER", [(2, bozuk)])
    with pytest.raises(RuntimeError):
        M.migrate(db)
    assert sema_surumu(db) == 0
    assert db.conn.execute("SELECT 1 FROM sqlite_master WHERE name='yarim'").fetchone() is None   # geri alindi
