"""Program/borc testleri icin Qt'SIZ ortam (bellek ici SQLite + ProgramServisi + StatsService).

ProgramServisi URETIMDEKI kurucuyla (ProgramServisi.servislerden) kurulur: gun toplami uretimdeki okuyucudan
(services/calisma_sorgusu; yoksay=1 haric, mantiksal gun) gelir. hedef.mod = 'plan' (eski plan
davranisi), zorlama seviyesi 'orta' (QSettings okunmaz).

tests/test_program_sayfasi.py (Qt) ile Qt'siz borc testleri (test_borc_devri, test_telefon_esitleme_servis) bu ortami
paylasir; Qt'siz testler arayuz modulunu yuklemeden calisir (Qt olmayan ortamda da).
"""
import sqlite3
from datetime import date, datetime, time, timedelta, timezone

from services.program_servisi import ProgramServisi
from services.stats_service import StatsService

TR = timezone(timedelta(hours=3))

BUGUN = date(2026, 11, 9)           # Pazartesi (mockup ile ayni)
MAT, FIZ, KIM, BIY, TUR, TAR = 2, 3, 1, 4, 5, 6
DERSLER = [("K\u0130MYA", "#1E3A8A"), ("Matematik", "#14B8A6"), ("Fizik", "#EAB308"),
           ("Biyoloji", "#22C55E"), ("T\u00fcrk\u00e7e", "#EC4899"), ("Tarih", "#F97316")]
MOCKUP_PLAN = {
    (0, KIM): 60, (0, MAT): 90, (0, FIZ): 45, (0, BIY): 45, (0, TUR): 30,
    (1, MAT): 90, (1, FIZ): 60, (1, BIY): 45,
    (2, KIM): 60, (2, MAT): 60, (2, TUR): 45,
    (3, FIZ): 90, (3, BIY): 60, (3, TUR): 30, (3, TAR): 45,
    (4, KIM): 60, (4, MAT): 90, (4, BIY): 45,
    (5, MAT): 120, (5, TAR): 60,
}


class _DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE courses(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL DEFAULT '#4F8EF7',
                             icon TEXT, is_archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '');
        CREATE TABLE work_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL, started_at TEXT NOT NULL,
                                   ended_at TEXT, net_seconds INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'completed', notes TEXT);""")


class _Ayar:
    def __init__(self, **kw):
        self.d = {"work.daily_goal_minutes": "240", "hedef.mod": "plan", "general.day_start_hour": 4}
        self.d.update(kw)

    def get(self, k, v=None):
        return self.d.get(k, v)


class _Dersler:
    def __init__(self, db):
        self.db = db

    def list_active(self):
        return [dict(r) for r in self.db.conn.execute("SELECT id, name, color FROM courses ORDER BY id")]


class _Servisler:
    pass


class _Saat:
    def __init__(self, d):
        self.d = d

    def __call__(self):
        return self.d


class _Clock:
    """Uygulama saati yerine: mantiksal bugun = _Saat.d (oglen 12:00, +03)."""
    _fake = True

    def __init__(self, saat):
        self.saat = saat

    def now(self):
        return datetime.combine(self.saat.d, time(12), TR)

    def now_iso(self):
        return self.now().isoformat()


class _Gecici:
    """QSettings yerine bellek ici ayar (testler kayit defterine yazmasin)."""
    def __init__(self):
        self.d = {}

    def value(self, k, v=None):
        return self.d.get(k, v)

    def setValue(self, k, v):
        self.d[k] = v


def _ortam(ders_sayisi=6, plan=None, bugun=BUGUN, calisma=None):
    s = _Servisler()
    s.db = _DB()
    for ad, renk in DERSLER[:ders_sayisi]:
        s.db.conn.execute("INSERT INTO courses(name, color) VALUES (?,?)", (ad, renk))
    s.db.conn.commit()
    s.settings = _Ayar()
    s.stats = StatsService(s.db, None, s.settings, None)
    s.courses = _Dersler(s.db)
    saat = _Saat(bugun)
    s.clock = _Clock(saat)
    prg = ProgramServisi.servislerden(s)
    prg.seviye_saglayici = None                     # 'orta' (gercek QSettings okunmasin)
    s.saat, s.prg = saat, prg
    if plan:
        prg.sablon_kaydet(plan, BUGUN - timedelta(days=BUGUN.weekday()))
    for (cid, tarih, sn) in (calisma or []):
        s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)", (cid, f"{tarih}T10:00:00+03:00", sn))
    s.db.conn.commit()
    return s
