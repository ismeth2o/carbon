"""Silinen / suren ders kurallari DAVRANIS olarak (eskiden main_page.py / courses_page.py kaynagi aranarak):
silinen derste oturum baslamaz ve ana sayfa kutudaki derse gecer; oturumu suren ders silinemez; oturum makineyi
atlayan bir durdurmayla kapanmaz (Durdur sonrasi makine BOS)."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from core import oturum_makinesi as om  # noqa: E402
from core.clock import Clock  # noqa: E402
from database.db import Database  # noqa: E402
from database.migrations import migrate  # noqa: E402
from services.container import ServiceContainer  # noqa: E402

TZ = timezone(timedelta(hours=3))


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    mesajlar = []
    for ad in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: mesajlar.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    s = ServiceContainer(db, c)
    kimya = s.courses.create("Kimya", "#38bdf8")["id"]
    fizik = s.courses.create("Fizik", "#f59e0b")["id"]
    from ui.main_window import MainWindow
    w = MainWindow(s)
    ana = w.pages["Ana Menü"]
    ana.timer.stop()
    yield s, w, ana, kimya, fizik, mesajlar
    w.close()
    db.close()


def _sec(ana, cid):
    ana.course_combo.setCurrentIndex(ana.course_combo.findData(cid))
    ana.current_course_id = cid


def test_silinen_derste_oturum_baslamaz(ortam):
    s, w, ana, kimya, fizik, mesajlar = ortam
    _sec(ana, kimya)
    s.courses.delete(kimya)                                   # baska sayfadan / telefondan silindi
    ana._start_session()
    assert s.work.get_active() is None and ana._makine.durum.mod == om.BOS
    assert any("artık listede yok" in m for m in mesajlar)
    assert ana.current_course_id == fizik                     # kutuda gorunen (var olan) derse gecildi


def test_oturumu_suren_ders_silinemez_ve_durdur_makineden_gecer(ortam):
    s, w, ana, kimya, fizik, mesajlar = ortam
    _sec(ana, kimya)
    ana._start_session()
    assert s.work.get_active() is not None and ana._makine.durum.mod != om.BOS
    dersler = next(p for p in w.pages.values() if type(p).__name__ == "CoursesPage")
    assert dersler.delete_course_by_id(kimya) is False
    assert s.courses.get(kimya) is not None and any("oturum ya da mola sürüyor" in m for m in mesajlar)
    ana._stop_session()
    assert s.work.get_active() is None and ana._makine.durum.mod == om.BOS   # sayac ve kayit birlikte kapandi
    assert dersler.delete_course_by_id(kimya) is True and s.courses.get(kimya) is None
