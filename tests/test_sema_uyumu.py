"""schema.py / migrate() ile gercek derslik.db arasindaki uyum testleri."""
import sqlite3
from pathlib import Path

import pytest

from database.db import Database
from database.migrations import migrate
from database import repositories as R

ROOT = Path(__file__).resolve().parent.parent
REAL_DB = ROOT / "derslik.db"


@pytest.fixture
def db(tmp_path):
    d = Database(str(tmp_path / "bos.db"))
    migrate(d)
    yield d
    d.close()


def test_migrate_tekrar_calisabilir(db):
    migrate(db)  # ikinci kez hata vermemeli


def test_courses_ve_ayarlar(db):
    cid = R.CoursesRepo(db).create("Mat", "#fff", None)
    assert R.CoursesRepo(db).get(cid)["name"] == "Mat"
    assert R.CoursesRepo(db).list_active()
    R.CourseSettingsRepo(db).insert(cid, "2000-01-01", 60, 10, 2.0, 1, 240, 1000, "{}")
    assert R.CourseSettingsRepo(db).get_at(cid, "2030-01-01")["work_minutes"] == 60
    r = R.SettingsRepo(db)
    r.set("a", 1)
    assert r.get("a") == "1" and r.all() == {"a": "1"}


def test_oturum_timeline_mola(db):
    cid = R.CoursesRepo(db).create("Fiz", "#000", None)
    s = R.WorkSessionsRepo(db)
    sid = s.create(cid, "2025-01-01T10:00:00")
    assert s.get_running()["id"] == sid
    t = R.TimelineRepo(db)
    eid = t.open_event(sid, "2025-01-01T10:00:00", "work", cid)
    assert t.get_open_for_session(sid)["id"] == eid
    t.close_event(eid, "2025-01-01T10:30:00")
    assert len(t.list_for_session(sid)) == 1
    s.finish(sid, "2025-01-01T10:30:00", 1800)
    assert s.get_running() is None
    b = R.BreaksRepo(db)
    b.add(0, "2025-01-01T10:30:00", 300)
    b.add(0, "2025-01-01T10:31:00+03:00", -100)
    assert b.balance(0) == 200
    assert len(b.list_for_course(0)) == 2


def test_eski_tablolar_semada_kalir(db):
    """Kullanilmayan eski servisler (program takvimi, notlar, etkinlikler) kaldirildi; tablolari gercek derslik.db
    ile uyum ve veri birlestirme (araclar/veri_birlestir.py) icin semada kalir."""
    kolonlar = lambda t: {r[1] for r in db.conn.execute(f"PRAGMA table_info({t})")}
    assert {"course_id", "day_of_week", "start_time", "end_time"} <= kolonlar("schedules")
    assert {"course_id", "title", "content", "created_at"} <= kolonlar("notes")
    assert {"course_id", "name", "started_at", "solved"} <= kolonlar("activities")
    assert {"course_id", "amount", "reason", "created_at"} <= kolonlar("debts")
    assert {"ts", "penalty_seconds", "unauthorized_seconds"} <= kolonlar("penalties")


def test_servis_tablolari_sifirdan_var(db):
    from services.container import ServiceContainer
    sv = ServiceContainer(db)
    c = sv.courses.create("Kimya", "#123456")
    sv.breaks.log_need_break(c["id"], 60)
    assert sv.breaks.need_break_total_today(c["id"]) >= 0
    sv.penalties._insert_report_row(c["id"], "2025-01-01T10:00:00", 10, 2.0, 20, 0, 20, None)
    names = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for t in ("notifications", "need_breaks", "camera_events", "daily_notes", "daily_tasks",
              "program_sablon", "program_istisna", "program_iptal"):
        assert t in names


@pytest.mark.skipif(not REAL_DB.exists(), reason="derslik.db yok")
def test_gercek_db_kopyasinda_migrate_degistirmez(tmp_path):
    """derslik.db'nin KOPYASINDA migrate() sqlite_master'i ve satir sayilarini degistirmemeli."""
    kopya = tmp_path / "kopya.db"
    # asil dosya salt okunur acilir; yedekleme API'si WAL icerigini de tutarli alir
    src = sqlite3.connect(REAL_DB.resolve().as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(str(kopya))
    src.backup(dst)
    src.close()
    dst.close()

    def anlik():
        c = sqlite3.connect(str(kopya))
        sm = c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
        sayilar = {n: c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
                   for (t, n, _, _) in sm if t == "table"}
        c.close()
        return sm, sayilar

    once = anlik()
    from database.migrations import GOC_KOLONLARI
    with sqlite3.connect(str(kopya)) as c0:
        eski_kolonlar = {t: [r[1] for r in c0.execute(f'PRAGMA table_info("{t}")')] for t in GOC_KOLONLARI}
    d = Database(str(kopya))
    migrate(d)
    d.close()
    # Mevcut tablolar/indeksler ve satir sayilari aynen kalmali; yalniz database/ekler'de kayitli YENI tablolar ve
    # surumlu goclerin (database/migrations.GOC_NESNELERI / GOC_KOLONLARI) ekledigi indeks ve kolonlar eklenebilir
    sonra_sm, sonra_sayilar = anlik()
    eklenen = {r[1] for r in sonra_sm} - {r[1] for r in once[0]}
    from database.ekler import EK_SEMALAR
    from database.migrations import GOC_KOLONLARI, GOC_NESNELERI
    ek_metni = " ".join(s for s in EK_SEMALAR if isinstance(s, str))
    assert all(ad in GOC_NESNELERI or f"IF NOT EXISTS {ad}" in ek_metni.replace("\n", " ") for ad in eklenen), eklenen

    # Goc kolon ekledigi tablolarin tanim metni degisir (ALTER TABLE ADD COLUMN): eski kolonlar korunmali, yalniz
    # GOC_KOLONLARI eklenmis olmali.
    degisen = set(GOC_KOLONLARI)
    assert [r for r in sonra_sm if r[1] not in eklenen and r[1] not in degisen] == \
        [r for r in once[0] if r[1] not in degisen]
    c = sqlite3.connect(str(kopya))
    for tablo, kolonlar in GOC_KOLONLARI.items():
        yeni = [r[1] for r in c.execute(f'PRAGMA table_info("{tablo}")')]
        if eski_kolonlar[tablo]:
            assert yeni[:len(eski_kolonlar[tablo])] == eski_kolonlar[tablo], tablo      # eski kolonlar aynen, once
            assert set(yeni) - set(eski_kolonlar[tablo]) <= set(kolonlar), tablo      # yalniz goc kolonlari eklendi
    c.close()
    assert {n: c for n, c in sonra_sayilar.items() if n not in eklenen} == once[1]


@pytest.mark.skipif(not REAL_DB.exists(), reason="derslik.db yok")
def test_sifirdan_sema_gercek_db_ile_ayni_kolonlar(db, tmp_path):
    """Sifirdan olusan her tablo, gercek DB'nin GOC ETTIRILMIS kopyasindaki ayni kolonlara (ad/tip/notnull/pk) sahip
    olmali (surumlu gocler eski veritabanina eksik kolonlari ekler)."""
    kopya = tmp_path / "gercek_kopya.db"
    src = sqlite3.connect(REAL_DB.resolve().as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(str(kopya))
    src.backup(dst)
    src.close()
    dst.close()
    d = Database(str(kopya))
    migrate(d)
    d.close()
    gercek = sqlite3.connect(str(kopya))
    tablolar = [r[0] for r in gercek.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        if not r[0].startswith("calendar_")]
    for t in tablolar:
        g = [r[1:6] for r in gercek.execute(f'PRAGMA table_info("{t}")')]
        y = [r[1:6] for r in db.conn.execute(f'PRAGMA table_info("{t}")')]
        assert g == y, t
    gercek.close()
