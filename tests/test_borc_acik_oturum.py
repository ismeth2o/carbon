"""Acik kalan oturum ve borc devri.

- Gun basindan once baslayip KESINTISIZ suren oturum onceki gune sayilir; bu surecte kesintisiz calisirken o gunun
  devri oturum kapanana kadar bekler (yanlis kalici borc yok).
- Duraklatilmis / uygulama kapaliyken acik kalmis gecmis gun oturumu devri BEKLETMEZ: acilista / gun degisiminde son
  calisma aninda kapatilir ve gun gercek calismayla hemen islenir (eskiden oturum acik kaldikca hic borc yazilmiyordu:
  kacis yolu).
- Kapanan oturumun gununden bugune TUM gunler islenir (7 gunluk geriye bakis siniri yalniz olagan devir icin).
Qt'siz, gecici DB, sahte saat.
"""
import os
from datetime import date, datetime, timedelta, timezone

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.debt_service import DebtService

TR = timezone(timedelta(hours=3))


def _borclar(db):
    return sorted((r[2], r[1]) for r in db.conn.execute("SELECT course_id, amount, reason FROM debts"))


def _devirler(db):
    return [r for r, _ in _borclar(db) if r.startswith("deficit:")]


def _kur(tmp_path, an=datetime(2026, 12, 14, 9, 0, tzinfo=TR)):
    yol = os.path.join(str(tmp_path), "t.db")
    db = Database(yol); migrate(db)
    saat = Clock(); saat.set_fake(an)
    s = ServiceContainer(db, saat)
    s.settings.set("hedef.mod", "plan")           # genel hedef 240 dk
    cid = s.courses.create("Mat", "#fff")["id"]
    return yol, db, saat, s, cid


def test_duraklatilmis_acik_oturum_acilista_kapanir_ve_gun_islenir(tmp_path):
    yol, db, saat, s, cid = _kur(tmp_path)
    o = s.work.start(cid)
    saat.set_fake(datetime(2026, 12, 14, 14, 0, tzinfo=TR))    # 5 saat calisti
    s.work.pause(o["id"])                                       # oturum acik kaldi, uygulama kapandi
    db.close()

    db2 = Database(yol)
    saat.set_fake(datetime(2026, 12, 15, 9, 0, tzinfo=TR))
    s2 = ServiceContainer(db2, saat)
    kayit = s2.work.sessions.get(o["id"])
    assert kayit["net_seconds"] == 5 * 3600                     # son calisma aninda kapandi
    assert kayit["ended_at"] == datetime(2026, 12, 14, 14, 0, tzinfo=TR).isoformat()
    assert ("deficit:2026-12-14", 0.0) in _borclar(db2)          # hemen islendi: 5 sa >= 4 sa hedef, borc yok
    assert s2.work.stop(o["id"])["net_seconds"] == 5 * 3600     # sonradan Durdur: dokunmaz (idempotent)
    assert s2.debts.borc_gunu(date(2026, 12, 15)) == {}


def test_duraklatilmis_oturum_gun_degisiminde_kapanir_eksik_gercek_calismayla(tmp_path):
    yol, db, saat, s, cid = _kur(tmp_path)
    o = s.work.start(cid)
    s.settings.set("work.debt_max_minutes", 600)               # tavan borcu kesmesin
    saat.set_fake(datetime(2026, 12, 14, 10, 0, tzinfo=TR))    # 1 saat calisti
    s.work.pause(o["id"])
    saat.set_fake(datetime(2026, 12, 15, 9, 0, tzinfo=TR))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()                                # gun degisimi (kilit zamanlayicisi)
    assert s.work.sessions.get(o["id"])["ended_at"] is not None
    assert ("deficit:2026-12-14", 3 * 3600.0) in _borclar(db)   # 240 dk - 60 dk = 3 saat borc


def test_acik_birakilan_oturum_borc_sistemini_dondurmaz(tmp_path):
    """Kacis yolu: 1 Aralik'ta 10 dk calis + duraklat, 14 Aralik'a kadar her gun ac."""
    yol, db, saat, s, cid = _kur(tmp_path, datetime(2026, 12, 1, 10, 0, tzinfo=TR))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()
    o = s.work.start(cid)
    saat.advance(600)
    s.work.pause(o["id"])
    for gun in range(2, 15):
        saat.set_fake(datetime(2026, 12, gun, 10, 0, tzinfo=TR))
        s.debts._son_islenen = None
        s.debts.carry_over_missing()
    assert _devirler(db) == [f"deficit:2026-12-{g:02d}" for g in range(1, 14)]
    assert s.debts.etkin_borc_gunu(date(2026, 12, 14)) == {None: 3600}    # tavan (60 dk) kadar borc bugunde
    assert s.work.sessions.get(o["id"])["net_seconds"] == 600


def test_kapanan_oturumun_gununden_itibaren_7_gunden_eski_gunler_de_islenir(tmp_path):
    yol, db, saat, s, cid = _kur(tmp_path, datetime(2026, 12, 1, 10, 0, tzinfo=TR))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()                                # baslangic isareti 1 Aralik
    o = s.work.start(cid)
    saat.advance(600)
    s.work.pause(o["id"])
    db.close()
    db2 = Database(os.path.join(str(tmp_path), "t.db"))         # 12 gun sonra acilis
    saat.set_fake(datetime(2026, 12, 13, 10, 0, tzinfo=TR))
    ServiceContainer(db2, saat)
    assert _devirler(db2) == [f"deficit:2026-12-{g:02d}" for g in range(1, 13)]   # eskiden yalniz 6-12 Aralik


def test_kesintisiz_calisma_gece_yarisi_kurali_devri_bekletir(tmp_path):
    yol, db, saat, s, cid = _kur(tmp_path, datetime(2026, 12, 14, 23, 0, tzinfo=TR))
    s.debts._son_islenen = None
    s.debts.carry_over_missing()
    o = s.work.start(cid)                                      # 23:00 basladi, kesintisiz suruyor
    saat.set_fake(datetime(2026, 12, 15, 5, 0, tzinfo=TR))     # gun basi (04:00) gecti
    s.debts._son_islenen = None
    s.debts.carry_over_missing()
    assert "deficit:2026-12-14" not in _devirler(db)            # calisma suruyor: 14 Aralik bekler
    assert s.work.sessions.get(o["id"])["ended_at"] is None     # kesintisiz oturuma dokunulmaz
    s.work.stop(o["id"])
    assert s.work.sessions.get(o["id"])["net_seconds"] == 6 * 3600   # tumu 14 Aralik'a
    assert ("deficit:2026-12-14", 0.0) in _borclar(db)


def test_baglanmamis_borc_servisinde_eski_acik_oturum_en_fazla_dunu_bekletir(tmp_path):
    """WorkService baglanmamis (yalniz veritabani okuyan) borc servisi: dunden eski acik oturum devri bekletmez."""
    yol, db, saat, s, cid = _kur(tmp_path, datetime(2026, 12, 1, 10, 0, tzinfo=TR))
    db.conn.execute("INSERT INTO work_sessions(course_id, started_at) VALUES (?, ?)",
                    (cid, datetime(2026, 12, 1, 10, 0, tzinfo=TR).isoformat()))
    db.conn.commit()
    saat.set_fake(datetime(2026, 12, 5, 10, 0, tzinfo=TR))
    borc = DebtService(db, s.settings, saat, program=s.debts.program)
    assert borc._acik_oturum_gunu() is None
    saat.set_fake(datetime(2026, 12, 2, 10, 0, tzinfo=TR))
    assert borc._acik_oturum_gunu() == date(2026, 12, 1)
