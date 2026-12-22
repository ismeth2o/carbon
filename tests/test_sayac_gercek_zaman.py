"""Regresyon: ana sayac GERCEK QTimer ve GERCEK saatle birebir ilerler (1 sn = 1 sn; 2x sayma yok).

Neden ayri test: diger testler sahte saat kullanir ve page.timer.stop() ile zamanlayiciyi durdurur. Sahte saat donuk
oldugu icin 'tik basina +1 sn kaydirma' ile 'gercek saatin ilerlemesi' ayni anda gerceklesemez; zamanlayicinin hangi
yuvaya bagli oldugu (_yenile mi, eski _tick mi) da hic calismaz. Bu yuzden 'zamanlayici _tick'e (sanal +1 sn) bagli +
saat de ilerliyor' = 2x sayma hatasi sahte saatli testlerde gorunmez; burada gercek olay dongusuyle olculur."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytestmark = pytest.mark.yavas   # gercek saatle 3 sn bekler
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    from ui.dialogs import niyet_dialog
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)


def _sayfa(yol):
    from ui.pages.main_page import MainPage
    db = Database(str(yol))
    migrate(db)
    s = ServiceContainer(db, Clock())          # GERCEK saat
    c = s.courses.create("Mat", "#38bdf8")
    s.breaks.add_earned(0, 900, reason="work")
    p = MainPage(s)                            # zamanlayici CALISIYOR (durdurulmaz)
    p.current_course_id = c["id"] if isinstance(c, dict) else c
    return p


def _sn(metin):
    m, s = metin.split(":")
    return int(m) * 60 + int(s)


def test_sayaclar_gercek_saatle_birebir(app, tmp_path):
    calisma = _sayfa(tmp_path / "a.db")
    mola = _sayfa(tmp_path / "b.db")
    from PySide6.QtCore import Qt
    # Ornekleme <= 500 ms: kaba zamanlayici kaymasinda bile her saniye en az bir kez gosterilir (2 sn atlama yok)
    assert calisma.timer.isActive() and calisma.timer.interval() <= 500
    assert calisma.timer.timerType() == Qt.PreciseTimer
    assert calisma.timer.receivers("2timeout()") == 1          # tek baglanti (cift baglanti = 2x)
    yazilar = []
    gercek = calisma.circular_timer.set_time
    calisma.lbl_time._fn = lambda m: (yazilar.append(m), gercek(m))
    calisma._start_session()
    mola._start_session()
    mola._use_break()
    bas = time.monotonic()
    QTest.qWait(3000)
    gecen = time.monotonic() - bas
    try:
        assert 2.9 <= gecen <= 4.5
        assert 2 <= calisma.elapsed_seconds <= 4
        assert 2 <= _sn(calisma.lbl_time.text()) <= 4
        assert 2 <= 900 - mola._break_remaining <= 4
        assert 2 <= 900 - _sn(mola.lbl_time.text()) <= 4
        assert calisma._makine.kaydirma == 0 and mola._makine.kaydirma == 0   # zamanlayici sanal sure eklemez
        degerler = [_sn(m) for m in yazilar if ":" in m]
        assert all(0 <= b - a <= 1 for a, b in zip(degerler, degerler[1:])), degerler   # atlama yok
    finally:
        for p in (calisma, mola):
            p.timer.stop()
            p.close()
