import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def pencere(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    s.courses.create("Kimya", "#38bdf8")
    s.breaks.add_earned(0, 900, reason="work")
    w = MainWindow(s)
    w.pages["Ana Menü"].timer.stop()
    w.show()
    yield w
    w.close()


def _bekle():
    QTest.qWait(300)


@pytest.mark.yavas
def test_oturumla_odak_girer_esc_cikar(pencere):
    w = pencere
    ana = w.pages["Ana Menü"]
    assert w.sidebar.isVisible() and not w.odak_aktif
    ana._start_session()
    _bekle()
    assert w.odak_aktif and ana.odak_aktif
    assert w.sidebar.isHidden()
    assert ana.sum_work.isHidden() or not ana.sum_work.isVisible()
    QTest.keyClick(w, Qt.Key_Escape)
    _bekle()
    assert not w.odak_aktif and w.sidebar.isVisible()


def test_oturum_bitince_cikar(pencere):
    w = pencere
    ana = w.pages["Ana Menü"]
    ana._start_session()
    _bekle()
    assert w.odak_aktif
    ana._stop_session()
    _bekle()
    assert not w.odak_aktif and w.sidebar.isVisible()


@pytest.mark.yavas
def test_mola_baslayinca_cikar(pencere):
    w = pencere
    ana = w.pages["Ana Menü"]
    ana._start_session()
    _bekle()
    ana._use_break()
    QTest.qWait(700)                      # odak kontrol zamanlayicisi 500 ms
    assert not w.odak_aktif and w.sidebar.isVisible()


def test_ayar_kapaliysa_odak_girilmez(pencere):
    w = pencere
    w.services.settings.set("general.odak_modu", "0")
    w.pages["Ana Menü"]._start_session()
    _bekle()
    assert not w.odak_aktif and w.sidebar.isVisible()


def test_mini_pencere_varsayilan_kapali_ve_acilir(pencere):
    w = pencere
    assert w.mini is None
    w.services.settings.set("general.mini_pencere", "1")
    w._mini_guncelle()
    assert w.mini is not None and w.mini.isVisible()
    assert (w.mini.width(), w.mini.height()) == (220, 96)
    assert w.mini.windowFlags() & Qt.WindowStaysOnTopHint
    ana = w.pages["Ana Menü"]
    ana._start_session()
    w.mini.guncelle()
    assert w.mini.btn.text() == "Duraklat"
    w.mini._eylem()
    assert ana._paused and w.mini.btn.text() == "Devam"
    w.services.settings.set("general.mini_pencere", "0")
    w._mini_guncelle()
    assert not w.mini.isVisible()


def test_halka_durum_renkleri(pencere):
    from ui.tokens import DURUM_CALISMA, DURUM_MOLA, DURUM_ASIM
    ana = pencere.pages["Ana Menü"]
    ana._start_session()
    assert ana.circular_timer.durum_rengi() == DURUM_CALISMA
    ana._use_break()
    assert ana.circular_timer.durum_rengi() == DURUM_MOLA
    assert ana.b_resume.variant == "primary" and ana.b_start.variant == "ghost"
