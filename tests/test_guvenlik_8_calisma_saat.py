"""Tur 8: sistem saati ileri/geri alinarak calisma suresi sisirilemez, ihtiyac molasi hakki cogaltilamaz
(services/work_service.py, services/break_service.py, services/mola_asim_servisi.py).

Sahte duvar + monotonik saat, gecici SQLite (tmp_path). Qt yok; gercek derslik.db'ye dokunulmaz.
"""
from datetime import datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from core import oturum_makinesi as om
from database.db import Database
from database.migrations import migrate
from services.break_service import BreakService
from services.course_service import CourseService
from services.mola_asim_servisi import MolaAsimServisi
from services.work_service import WorkService
from settings.manager import SettingsManager

TZ = timezone(timedelta(hours=3))
BAS = datetime(2026, 12, 16, 10, 0, tzinfo=TZ).timestamp()


class Saat:
    """Gercek core.clock.Clock gibi davranir (_fake None) ama duvar ve monotonik elle surulur."""
    _fake = None

    def __init__(self, t=BAS):
        self.t = float(t)
        self.m = 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    def now(self):
        return datetime.fromtimestamp(self.t, TZ)

    def now_iso(self):
        return self.now().isoformat()

    def mono(self):
        return self.m


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    saat = Saat()
    ayar = SettingsManager(db)
    dersler = CourseService(db, ayar, saat)
    dersler.create("Mat", "#3366ff")
    iki = gs.IkiSaat(duvar=lambda: saat.t, monoton=saat.mono)
    molalar = BreakService(db, saat, ayar, iki_saat=iki)
    work = WorkService(db, dersler, molalar, saat, monoton=saat.mono)
    yield db, saat, work, molalar, None
    db.close()


def _cid(ortam):
    db, *_ = ortam
    return db.conn.execute("SELECT id FROM courses ORDER BY id LIMIT 1").fetchone()[0]


def test_saat_ileri_alininca_kapanan_calisma_sismez(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(600)                       # 10 dk gercek calisma
    saat.t += 3 * 3600                     # saat 3 saat ileri alindi
    assert work.compute_net_seconds(s["id"]) == 600      # acikken okunan sure de sismez
    bitti = work.stop(s["id"])
    assert bitti["net_seconds"] == 600


def test_saat_ileri_alininca_bitis_zamani_da_sinirli(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(600)
    saat.t += 3 * 3600                     # saat 3 saat ileri alindi
    bitti = work.stop(s["id"])
    bas = datetime.fromisoformat(bitti["started_at"])
    assert (datetime.fromisoformat(bitti["ended_at"]) - bas).total_seconds() == 600


def test_her_saniye_azar_azar_ileri_alma_da_sisirmez(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    for _ in range(120):
        saat.ilerle(1)
        saat.t += 50                       # esik altinda kucuk ileri sicramalar
    work.pause(s["id"])
    saat.ilerle(30)
    work.resume(s["id"])
    saat.ilerle(60)
    assert work.stop(s["id"])["net_seconds"] == 180


def test_kazanilan_mola_da_sismez(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(600)
    saat.t += 5 * 3600
    work.pause(s["id"])
    # 10 dk calismanin karsiligi (varsayilan 60 dk calisma / 10 dk mola): 100 sn
    assert molalar.balance(0) == 100


def test_saat_geri_alininca_sure_sismez(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(600)
    saat.t -= 3600                         # geri alindi
    saat.ilerle(600)
    assert work.stop(s["id"])["net_seconds"] <= 1200


def test_normal_akista_sure_ayni(ortam):
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(900)
    work.pause(s["id"])
    saat.ilerle(300)
    work.resume(s["id"])
    saat.ilerle(900)
    assert work.stop(s["id"])["net_seconds"] == 1800


def test_onceki_surecten_kalan_acik_olay_duvar_saatiyle_kapanir(ortam):
    """Monotonigi bilinmeyen (onceki surec) olay: eski davranis."""
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    work._acilis_m.clear()                 # uygulama yeniden acildi
    saat.ilerle(1200)
    assert work.stop(s["id"])["net_seconds"] == 1200


def test_uyku_kirpmasi_da_monotonikle_sinirli(ortam):
    """OturumuDuraklatAt (uyku/kapanis) saat ileri alinmis bir son canli anla da calismayi sisirmez."""
    db, saat, work, molalar, _ = ortam
    s = work.start(_cid(ortam))
    saat.ilerle(300)
    sv = type("S", (), {"work": work})()
    servis = MolaAsimServisi(sv, om.OturumMakinesi(saat=lambda: datetime.fromtimestamp(saat.t, TZ)))
    servis.uygula([om.OturumuDuraklatAt(s["id"], saat.t + 7200)])   # son canli an 2 saat ileride
    assert work.compute_net_seconds(s["id"]) == 300


def test_sahte_saatli_testlerde_denetim_kapali(tmp_path):
    from core.clock import Clock
    db = Database(str(tmp_path / "f.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 16, 10, tzinfo=TZ))
    ayar = SettingsManager(db)
    dersler = CourseService(db, ayar, c)
    dersler.create("Mat", "#3366ff")
    cid = db.conn.execute("SELECT id FROM courses").fetchone()[0]
    work = WorkService(db, dersler, BreakService(db, c, ayar), c)
    s = work.start(cid)
    c.advance(3600)
    assert work.stop(s["id"])["net_seconds"] == 3600
    db.close()


# ------------------------------------------------------------------ ihtiyac molasi hakki
def test_acikken_saat_ileri_alininca_ihtiyac_hakki_sifirlanmaz(ortam):
    db, saat, work, molalar, _ = ortam
    cid = _cid(ortam)
    molalar.log_need_break(cid, 300)
    molalar.log_need_break(cid, 300)
    assert molalar.need_break_count_today() == 2
    saat.ilerle(60)
    saat.t += 24 * 3600                    # yarina alindi
    assert molalar.need_break_count_today() == 2


def test_ileri_tarihli_ihtiyac_kaydi_bugunun_hakkindan_sayilir(ortam):
    """Saat ilerideyken acilip hak harcanmis, sonra geri alinmis: kayit bugunun hakkindan dusmeye devam eder."""
    db, saat, work, molalar, _ = ortam
    cid = _cid(ortam)
    ileri = Saat(BAS + 24 * 3600)
    ilerideki = BreakService(db, ileri, SettingsManager(db),
                             iki_saat=gs.IkiSaat(duvar=lambda: ileri.t, monoton=ileri.mono))
    ilerideki.log_need_break(cid, 300)
    ilerideki.log_need_break(cid, 300)
    assert molalar.need_break_count_today() == 2


def test_gun_basinda_hak_yine_yenilenir(ortam):
    db, saat, work, molalar, _ = ortam
    cid = _cid(ortam)
    molalar.log_need_break(cid, 300)
    saat.ilerle(19 * 3600)                 # ertesi gun 05:00 (gun basi 04:00), gercek zaman
    assert molalar.need_break_count_today() == 0
