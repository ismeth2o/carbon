"""Dorduncu tur: ihtiyac molasi hakki (gun siniri, molada tekrar basma, normal molayla cakisma) ve borc devri
(gun degisimi/00:00-04:00, genel borc, Yuksek %20 binmesi). xfail(strict=True) = dogrulanmis acik sorun."""
import os
from datetime import date, datetime, timedelta, timezone
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages.main_page import MainPage

from tests.test_p3_hedef import hedef_plan_modu  # noqa: E402,F401  (P3: borc/kilit beklentileri plan modunda)

pytestmark = pytest.mark.usefixtures("hedef_plan_modu")

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


def _kur(tmp_path, an):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(an)
    s = ServiceContainer(db, clock)
    c = s.courses.create("Mat", "#38bdf8")
    cid = c["id"] if isinstance(c, dict) else c
    return s, cid, clock


@pytest.fixture
def ortam(tmp_path, app):
    s, cid, clock = _kur(tmp_path, datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s.breaks.add_earned(0, 900, reason="work")
    page = MainPage(s)
    page.timer.stop()
    page.current_course_id = cid
    return s, page, clock


def _satirlar(s):
    return s.db.conn.execute("SELECT used_seconds, overdue_seconds FROM need_breaks ORDER BY id").fetchall()


# ------------------------------------------------------------ A) ihtiyac molasi
def test_ucuncu_hak_reddedilir_ikinci_basma_hak_harcamaz(ortam):
    s, page, _ = ortam
    page._use_need_break()
    page._use_need_break()                  # molada tekrar basma: yeni kayit yok
    assert len(_satirlar(s)) == 1
    page._stop_session()
    page._use_need_break()
    page._stop_session()
    page._use_need_break()                  # 3. hak
    assert not page._need_break_mode
    assert len(_satirlar(s)) == 2


def test_erken_bitisde_gercek_sure_yazilir(ortam):
    s, page, _ = ortam
    page._use_need_break()
    page._break_remaining = 200             # 100 sn kullanildi
    page._stop_session()
    assert _satirlar(s)[0][0] == 100


def test_gun_siniri_saat_4(tmp_path, app):
    s, cid, clock = _kur(tmp_path, datetime(2026, 12, 2, 3, 59, 0, tzinfo=TZ))
    s.breaks.log_need_break(cid, 300)
    s.breaks.log_need_break(cid, 300)
    assert s.breaks.need_break_count_today() == 2
    clock.advance(61)                       # 04:00:01 -> yeni gun
    assert s.breaks.need_break_count_today() == 0
    s.breaks.log_need_break(cid, 300)
    assert s.breaks.need_break_count_today() == 1


def test_asim_varken_ihtiyac_molasi_ceza_yazar_hak_harcar(ortam):
    s, page, _ = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    tik(page)
    page._use_need_break()
    assert page._need_break_mode and len(_satirlar(s)) == 1
    n = s.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0]
    assert n == 1


def test_normal_mola_surerken_ihtiyac_molasi_bakiyeyi_kaybettirmez(ortam):
    s, page, _ = ortam
    page._use_break()                       # 900 dusuldu
    page._break_remaining = 600
    page._use_need_break()                  # reddedilir: mola suruyor
    assert page._break_mode and not page._need_break_mode
    assert not page.btn_ihtiyac.isEnabled()
    assert s.breaks.need_break_count_today() == 0   # hak harcanmadi
    page._stop_session()                    # kalan 600 sn iade
    assert s.breaks.balance(0) == 600
    assert page.btn_ihtiyac.isEnabled()     # mola bitince yeniden acik
    page._use_need_break()
    assert page._need_break_mode


# ------------------------------------------------------------ B) borc
def _borc_ortam(tmp_path, an):
    from services.program_servisi import ProgramServisi
    s, cid, clock = _kur(tmp_path, an)
    s.debts.program.sablon_kaydet({(1, cid): 60, (2, cid): 60}, date(2026, 11, 30))   # sal, car
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) "
                      "VALUES (?,?,?,?)",
                      (cid, "2026-12-01T10:00:00+03:00", "2026-12-01T10:30:00+03:00", 1800))
    s.db.conn.commit()
    return s, cid, clock


def test_gece_00_04_arasi_dunun_borcu_kilide_yansir(tmp_path, app):
    """Program/kilit/borc ayni mantiksal gunu kullanir: 01:00 hala dunun gunudur (dunun eksigi o gun acik, kilit dunun
    hedefine gore); 04:00'ten sonra yeni gun baslar ve dunun eksigi borc olarak hedefe + kilide yansir."""
    s, cid, clock = _borc_ortam(tmp_path, datetime(2026, 12, 1, 12, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    clock.set_fake(datetime(2026, 12, 2, 1, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    o = s.debts.program.kilit_ozeti(seviye="orta")
    assert s.debts.program.ilerleme()["tarih"] == "2026-12-01" and o["borc_sn"] == 0
    assert o["kilitli"] and o["kalan_sn"] == 1800                      # dunun kalan 30 dk'si hala yapilabilir
    clock.set_fake(datetime(2026, 12, 2, 4, 0, 1, tzinfo=TZ))
    s.debts.carry_over_missing()
    o = s.debts.program.kilit_ozeti(seviye="orta")
    assert o["borc_sn"] == 1800 and o["kilitli"] and o["kalan_sn"] == 5400      # carsamba 60 + borc 30


def test_gece_01_00_calismasi_onceki_mantiksal_gune_sayilir(tmp_path, app):
    s, cid, clock = _borc_ortam(tmp_path, datetime(2026, 12, 1, 12, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                      (cid, "2026-12-02T01:00:00+03:00", "2026-12-02T01:30:00+03:00", 1800))
    s.db.conn.commit()
    clock.set_fake(datetime(2026, 12, 2, 1, 40, 0, tzinfo=TZ))
    o = s.debts.program.kilit_ozeti(seviye="orta")
    assert o["kilitli"] is False and s.debts.program.ilerleme()["tamam"] is True       # 30 + 30 = 60 dk (sali)
    clock.set_fake(datetime(2026, 12, 2, 4, 0, 1, tzinfo=TZ))
    s.debts.carry_over_missing()
    assert s.debts.program.ilerleme()["borc_sn"] == 0                                  # dun tamamlandi, borc yok


def test_gun_degisimi_04_00dan_sonra_borc_islenir(tmp_path, app):
    s, cid, clock = _borc_ortam(tmp_path, datetime(2026, 12, 1, 12, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    clock.set_fake(datetime(2026, 12, 2, 4, 0, 1, tzinfo=TZ))
    s.debts.carry_over_missing()            # mola_kilidi her 10 sn bunu cagirir
    o = s.debts.program.kilit_ozeti(seviye="orta")
    assert o["borc_sn"] == 1800 and o["kilitli"]
    assert s.db.conn.execute("SELECT COUNT(*) FROM debts WHERE reason='deficit:2026-12-01'").fetchone()[0] == 1


def test_yuksek_yuzde20_borcun_ustune_binmez(tmp_path, app):
    s, cid, clock = _borc_ortam(tmp_path, datetime(2026, 12, 1, 12, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    clock.set_fake(datetime(2026, 12, 2, 5, 0, 0, tzinfo=TZ))
    s.debts.carry_over_missing()
    # %20 yalniz plan hedefine biner, borcun ustune binmez: 60*1.2 + 30 = 102 dk = 6120 sn
    assert s.debts.program.kilit_ozeti(seviye="siki")["kalan_sn"] == 6120


def test_genel_borc_planli_gunde_hedefe_kilide_eklenir_ve_tasinir(tmp_path, app):
    """Genel (course_id NULL) borc planli gunde plan hedefleriyle orantili derslere dagitilir: hedefe, kilide yansir,
    eksik kalirsa ders bazli devreder."""
    s, cid, clock = _kur(tmp_path, datetime(2026, 12, 3, 12, 0, 0, tzinfo=TZ))
    s.debts.program.sablon_kaydet({(2, cid): 60}, date(2026, 11, 30))                 # yalniz carsamba plani
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (NULL, 3600, 'deficit:2026-12-01', 'x')")
    s.db.conn.commit()                                                                # sali (plansiz) -> car'a genel borc
    ilr = s.debts.program.ilerleme(date(2026, 12, 2))
    assert ilr["borc_sn"] == 3600 and ilr["hedef_sn"] == 7200 and ilr["genel_borc_sn"] == 0
    o = s.debts.program.kilit_ozeti(date(2026, 12, 2), "orta")
    assert o["kilitli"] and o["kalan_sn"] == 7200                                      # plan 60 + genel borc 60 dk
    assert s.debts.eksik_hesapla(date(2026, 12, 2)) == {cid: 7200}                    # eksik ders bazli devreder

