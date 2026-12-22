"""Borc devri testleri icin Qt'SIZ ortam: tests/ortam_program ustune debts tablosu + DebtService.

tests/test_borc_devri.py ve tests/test_telefon_esitleme_servis.py kullanir (arayuz modulune bagimli degil)."""
from datetime import timedelta

from services.debt_service import DebtService
from tests.ortam_program import BUGUN, FIZ, MAT, _ortam   # noqa: F401  (BUGUN = Pazartesi)

PZT, SAL, CAR, PER = BUGUN, BUGUN + timedelta(days=1), BUGUN + timedelta(days=2), BUGUN + timedelta(days=3)
PLAN = {(0, MAT): 60, (1, MAT): 60, (2, MAT): 60, (3, MAT): 60}


class _Ayarlar:
    def __init__(self, **kw):
        self.d = {"work.carry_over_enabled": True, "work.debt_max_minutes": 240, "work.daily_goal_minutes": 240,
                  "general.day_start_hour": 4}
        self.d.update(kw)

    def get(self, k, v=None):
        return self.d.get(k, v)


class _Saat:
    def now_iso(self):
        return "2026-11-10T09:00:00+03:00"


def _kur(plan=PLAN, calisma=None, bugun=SAL, **ayar):
    s = _ortam(plan=plan, calisma=calisma, bugun=bugun)
    s.db.conn.execute("CREATE TABLE debts (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER, amount REAL, reason TEXT, created_at TEXT)")
    s.db.conn.commit()
    gun = {"d": bugun}
    ayarlar = _Ayarlar(**ayar)
    borc = DebtService(s.db, ayarlar, _Saat(), program=s.prg, bugun_fonksiyonu=lambda: gun["d"])
    s.prg.borc_saglayici = borc.etkin_borc_gunu
    s.borc, s.gun, s.ayarlar = borc, gun, ayarlar
    return s


def _satirlar(s):
    return s.db.conn.execute("SELECT course_id, amount, reason FROM debts ORDER BY id").fetchall()


def _cal(cid, gun, dk):
    return (cid, gun.isoformat(), dk * 60)
