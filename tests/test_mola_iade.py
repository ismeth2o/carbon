"""Erken bitirilen molada yalnizca kullanilan sure sayilir; kullanilmayan kisim bakiyede kalir."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core.clock import Clock
from core.gun import mantiksal_bugun
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages.main_page import MainPage


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    # Genel mola havuzu course_id=0 kullanir; FK'yi gercek DB'deki gibi gevset
    db.conn.execute("PRAGMA foreign_keys = OFF")
    s = ServiceContainer(db, Clock())
    c = {"id": 1}  # mola havuzu genel (course_id=0); ders kaydi gerekmez
    s.breaks.add_earned(0, 900, reason="work")  # 15 dk mola hakki
    page = MainPage(s)
    page.timer.stop()
    page.current_course_id = c["id"]
    return s, page


def _kullanilan(s):
    """Net kullanilan mola suresi = dusulenler - iadeler."""
    rows = s.db.conn.execute(
        "SELECT amount_seconds, reason FROM break_movements").fetchall()
    dus = sum(-r[0] for r in rows if r[1] == "planned_break")
    iade = sum(r[0] for r in rows if r[1] == "break_refund")
    return dus - iade


@pytest.mark.parametrize("cikis", ["_resume_session", "_stop_session", "_reset_current_timer"])
def test_erken_biten_molada_sadece_kullanilan_sure_sayilir(ortam, cikis):
    s, page = ortam
    page._use_break()
    assert s.breaks.balance(0) == 0
    page._break_remaining = 600  # 15 dk'nin 5 dk'si kullanildi
    getattr(page, cikis)()
    assert _kullanilan(s) == 300
    assert s.breaks.balance(0) == 600  # kullanilmayan 10 dk hakta kaldi


def test_tam_kullanilan_molada_tam_sure_sayilir(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 0  # sure doldu (tick bitirdi)
    page._resume_session()
    assert _kullanilan(s) == 900
    assert s.breaks.balance(0) == 0


def test_ihtiyac_molasi_bakiyeye_dokunmaz(ortam):
    s, page = ortam
    page._use_need_break()
    assert page._need_break_mode
    page._break_remaining = 100
    page._resume_session()
    assert s.breaks.balance(0) == 900


def test_gunluk_kayit_iadeyi_kullanimdan_dusar(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    tarih = mantiksal_bugun(s.clock, s.settings).isoformat()      # takvim tarihi degil MANTIKSAL gun (00:00-04:00 arasi dun)
    earned, used = s.daily_log._break_stats_for_day(tarih)
    assert used == 300
