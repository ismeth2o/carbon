"""Borc yeniden hesabi TEK ISLEM: hedef servisi bagliyken de (uyarlanir mod) gizli commit yok.

HedefServisi eksik hedef kaydini yazarken kendi commit()'ini, ilk kullanimda executescript'i (ortuk COMMIT) cagirir.
gun_yeniden_hesapla bu kayitlari islem baslamadan sabitler; zincirin ortasinda hata olursa hicbir devir degismez.
Qt'siz, gercek ServiceContainer + gecici DB.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
G1 = date(2026, 12, 7)


def _gun(d, saat=12):
    return datetime(d.year, d.month, d.day, saat, tzinfo=TZ)


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "b.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(_gun(G1))
    sv = ServiceContainer(db, clock)                       # baslangic = G1
    c = sv.courses.create("Mat", "#38bdf8")
    sv.cid = c["id"] if isinstance(c, dict) else c
    for i in range(1, 5):                                  # G1..G4 kapali gecer (calisma yok -> borc)
        clock.set_fake(_gun(G1 + timedelta(days=i)))
        sv.debts._son_islenen = None
        sv.debts.carry_over_missing()
    return sv


def _devirler(s):
    return [tuple(r) for r in s.db.conn.execute(
        "SELECT course_id, amount, reason FROM debts WHERE reason LIKE 'deficit:%' ORDER BY reason, id")]


def test_hata_olursa_hicbir_devir_degismez_hedef_kaydi_eksik_olsa_da(s, monkeypatch):
    hedef = s.debts.program.hedef
    assert s.debts._hedef() is hedef                       # uyarlanir mod: hedef servisi bagli
    once = _devirler(s)
    assert [r[2] for r in once] == [f"deficit:{G1 + timedelta(days=i)}" for i in range(4)]
    # Gecmis gunlerin hedef kaydi yok ve hedef servisi tablolari ilk kez hazirlayacak (executescript)
    s.db.conn.execute("DELETE FROM hedef_gecmisi WHERE tarih > ?", (G1.isoformat(),))
    s.db.conn.commit()
    hedef._tablolar_hazir = False
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                      (s.cid, _gun(G1, 10).isoformat(), _gun(G1, 11).isoformat(), 3600))
    s.db.conn.commit()
    gercek = s.debts.eksik_hesapla

    def bozuk(d):
        if d == G1 + timedelta(days=2):
            raise RuntimeError("yarida")
        return gercek(d)
    monkeypatch.setattr(s.debts, "eksik_hesapla", bozuk)
    assert s.debts.gun_yeniden_hesapla(G1) == 0
    assert _devirler(s) == once                            # G1 ve G2'nin silinen devri geri geldi


def test_hatasiz_yeniden_hesap_yeni_calismayi_yansitir(s):
    once = dict((r[2], r[1]) for r in _devirler(s))
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                      (s.cid, _gun(G1, 10).isoformat(), _gun(G1, 11).isoformat(), 3600))
    s.db.conn.commit()
    assert s.debts.gun_yeniden_hesapla(G1) == 4
    sonra = dict((r[2], r[1]) for r in _devirler(s))
    assert once[f"deficit:{G1}"] == 3600                    # tavan (60 dk)
    assert sonra[f"deficit:{G1}"] < 3600                    # G1'e eklenen 1 saat borcu azaltti
