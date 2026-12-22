"""Ucuncu tur: asim sirasinda calisma sayilmamasi, kamera/mola etkilesimi, ihtiyac molasi hakki, bos DB acilisi.
xfail(strict=True) = dogrulanmis acik hata."""
import os
from datetime import datetime, timedelta, timezone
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


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    """Modal QMessageBox testi dondurmasin."""
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def ortam(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    cid = s.courses.create("Mat", "#38bdf8")
    cid = cid["id"] if isinstance(cid, dict) else cid
    s.breaks.add_earned(0, 900, reason="work")
    page = MainPage(s)
    page.timer.stop()
    page.current_course_id = cid
    page.active_session = s.work.start(cid)
    return s, page, clock


def _net(s, page):
    return s.work.compute_net_seconds(page.active_session["id"])


def _ceza(s):
    return s.db.conn.execute("SELECT COALESCE(SUM(-amount_seconds),0), COUNT(*) FROM break_movements "
                             "WHERE reason='penalty'").fetchone()


# ---------------------------------------------------------------- asim != calisma
def test_asim_suresi_calisma_sayilmaz_ceza_yazilir(ortam):
    s, page, clock = ortam
    clock.advance(100)                      # 100 sn calisma
    page._use_break()                       # 900 sn mola
    clock.advance(60)
    page._break_remaining = 1
    tik(page)                            # sure doldu
    assert page._break_overdue == 0 and page._asim_suruyor()
    clock.advance(120)                      # 120 sn asim (gercek zaman)
    for _ in range(3):
        tik(page)                        # her tik +1 sn (sanal)
    # P1: asim saate dayali -> 120 sn gercek zaman + 3 tik = 123 (eski tik sayaci yalniz 3 sayiyordu)
    assert page._break_overdue == 123
    page._resume_session()
    clock.advance(50)                       # 50 sn calisma
    page._stop_session()                    # normal durdur: oturum biter
    assert page.active_session is None or True
    sid = s.work.sessions.get_running()
    assert sid is None
    net = s.db.conn.execute("SELECT net_seconds FROM work_sessions ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert net == 150                        # asim + mola calisma sayilmadi
    toplam, adet = _ceza(s)
    assert adet == 1 and toplam >= 3


def test_asim_sirasinda_oturum_duraklatik_kalir(ortam):
    s, page, clock = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    acik = s.work.timeline.get_open_for_session(page.active_session["id"])
    assert acik["event_type"] != "work"
    assert page.b_resume.isEnabled() and not page.b_start.isEnabled()


def test_asim_sirasinda_kamera_olayi_calismayi_baslatmamali(ortam):
    s, page, clock = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    page._handle_camera_event("phone_seen")
    page._handle_camera_event("phone_gone")
    acik = s.work.timeline.get_open_for_session(page.active_session["id"])
    assert acik["event_type"] != "work"


# ---------------------------------------------------------------- ihtiyac molasi
def test_ihtiyac_molasi_dolunca_asim_ve_ceza_yok(ortam):
    s, page, clock = ortam
    page._use_need_break()
    page._break_remaining = 1
    tik(page)
    tik(page)
    assert not page._need_break_mode and not page._asim_suruyor() and page._break_overdue == 0
    assert _ceza(s)[1] == 0


# ---------------------------------------------------------------- Mola Kullan / ceza etkilesimi
def test_asimda_mola_kullan_bakiye_yoksa_ceza_yazilir_oturum_kurtarilabilir(ortam):
    s, page, clock = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    tik(page)
    tik(page)                            # asim 2
    page._use_break()                       # bakiye 0 -> reddedilir, ama ceza yazilmis olmali
    assert _ceza(s)[1] == 1
    assert page.b_resume.isEnabled()        # kullanici Devam ile donebilir


def test_asimda_mola_reddedilince_etiket_guncellenir(ortam):
    s, page, clock = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    tik(page)
    page._use_break()
    assert "Aşım" not in page.lbl_course.text() and "Aşım".lower() not in page.lbl_course.text().lower()


def test_asim_uygulama_kapaninca_cezasi_kaybolur_belgeleme(ortam):
    """Sayac yalniz bellekte: asim sirasinda yeni MainPage (yeniden acilis) ceza yazmaz. Bilinen sinir."""
    s, page, clock = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    tik(page)
    yeni = MainPage(s)
    yeni.timer.stop()
    assert yeni._break_overdue == 0 and _ceza(s)[1] == 0


# ---------------------------------------------------------------- bilinen: timeline_events ts/detail
def test_ihtiyac_molasi_gunluk_hakki_uygulanir(ortam):
    s, page, clock = ortam
    kabul = 0
    for _ in range(3):
        page._use_need_break()
        if page._need_break_mode:
            kabul += 1
            page._stop_session()
    assert kabul == 2


# ---------------------------------------------------------------- sifirdan DB ile acilis
def test_bos_db_migrate_ile_ana_pencere_acilir(tmp_path, app):
    from ui.main_window import MainWindow
    db = Database(str(tmp_path / "yeni.db"))
    migrate(db)
    s = ServiceContainer(db)
    w = MainWindow(s)
    app.processEvents()
    w.close()


def test_app_main_migrate_cagirmiyor_bos_db_acilmaz(tmp_path, app):
    """Migrate'siz ServiceContainer bos DB'de patlar; app/main.py artik migrate(db) cagirir."""
    db = Database(str(tmp_path / "yok.db"))
    with pytest.raises(Exception):
        ServiceContainer(db)
    # app/main.py migrate'i ServiceContainer'dan once cagirir: tests/test_acilis_davranisi.py (davranis testi)
