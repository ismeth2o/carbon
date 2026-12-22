""""Masaya oturdum" kose karti (ui/masaya_oturdum_karti) gercek ana pencerede: durdurulunca, kipli pencere acikken ve
ders surerken kart cikmaz (hak harcanmaz); "Başla" normal baslatma akisini calistirir, kart acikken silinen ders
secilmez. (Eski kaynak metni testinin davranis karsiligi.)"""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.dialogs import niyet_dialog
from ui.main_window import MainWindow

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def pencere(tmp_path, app, monkeypatch):
    oy.varsayilan().temizle()
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.kim = s.courses.create("Kimya", "#38bdf8")["id"]
    s.mat = s.courses.create("Matematik", "#f59e0b")["id"]
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    yield w
    w.close()
    oy.varsayilan().temizle()


def _d(w):
    return w.masaya_oturdum


def test_kart_gosterilir_ve_gunluk_hak_sayilir(pencere):
    d = _d(pencere)
    assert d.tetikle() is True and d.kart.acik() and d.mantik.bugun_gosterilen() == 1


def test_durdurulunca_kart_cikmaz_hak_harcanmaz(pencere):
    d = _d(pencere)
    d.durdur()
    assert d.tetikle() is False and not d.kart.acik() and d.mantik.bugun_gosterilen() == 0


def test_kipli_pencere_acikken_kart_cikmaz(pencere):
    d = _d(pencere)
    kip = QDialog(pencere)
    kip.setModal(True)
    kip.show()
    try:
        assert QApplication.activeModalWidget() is not None
        assert d.tetikle() is False and d.mantik.bugun_gosterilen() == 0
    finally:
        kip.close()


def test_ders_surerken_kart_cikmaz_basla_oturumu_bozmaz(pencere):
    d, ana = _d(pencere), pencere.pages[ANA]
    ana._start_session()
    assert ana.active_session is not None
    assert d.tetikle() is False
    d.kart.ders_id = pencere.services.mat
    assert d.basla() is False and ana.active_session["course_id"] == pencere.services.kim


def test_basla_karttaki_dersle_normal_akisi_calistirir(pencere):
    d, ana = _d(pencere), pencere.pages[ANA]
    assert d.tetikle() is True
    d.kart.ders_id = pencere.services.mat
    assert d.basla() is True
    assert ana.active_session["course_id"] == pencere.services.mat and not d.kart.acik()


def test_kart_acikken_silinen_ders_secilmez(pencere):
    d, ana = _d(pencere), pencere.pages[ANA]
    s = pencere.services
    ana.current_course_id = s.kim
    d.kart.ders_id = 9999                                       # kart acikken silinen / hic olmayan ders
    assert d.basla() is True
    assert ana.active_session["course_id"] == s.kim


@pytest.mark.skipif(os.name == "nt", reason="Windows'ta kilit bildirimi gercekten kaydedilir")
def test_windows_disinda_kilit_suzgeci_kurulmaz(pencere):
    assert _d(pencere)._suzgec is None
