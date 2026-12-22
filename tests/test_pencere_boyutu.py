"""Kucuk ekranda ana pencere ekrandan tasmaz (1366x768, %125 olcek). Gecici veritabani kullanilir."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from core import olay_yolu as oy
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import kenar_sayfalari as ks
from ui import main_window as mw
from ui import pencere_boyutu as pb

KUCUK = (1093, 566)                 # 1366x768 / 1,25, 48 birimlik gorev cubugu dusulmus


def test_genis_ekranda_boyut_degismez():
    assert pb.ilk_boyut([(1920, 1032)]) == pb.ILK_BOYUT
    assert pb.en_dar_genislik([(1920, 1032)]) == pb.EN_DAR_ICERIK
    assert pb.ilk_boyut([]) == pb.ILK_BOYUT and pb.en_dar_genislik([]) == pb.EN_DAR_ICERIK


def test_kucuk_ekran_ve_ikinci_ekran():
    assert pb.ilk_boyut([KUCUK, (1920, 1032)]) == (1093, 566 - pb.BASLIK_PAYI)
    assert pb.en_dar_genislik([(1920, 1032), KUCUK]) == 1093


@pytest.fixture
def kucuk_pencere(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    oy.varsayilan().temizle()
    monkeypatch.setenv("CARBON_TAKVIM_DB", str(tmp_path / "takvim.db"))
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    monkeypatch.setattr(mw, "ekran_alanlari", lambda: [KUCUK])
    db = Database(str(tmp_path / "ders.db"))
    migrate(db)
    w = mw.MainWindow(ServiceContainer(db))
    w.pages["Ana Menü"].timer.stop()
    w.show()
    app.processEvents()
    yield w
    w.close()
    oy.varsayilan().temizle()


def test_pencere_kucuk_ekrana_sigar(kucuk_pencere):
    w = kucuk_pencere
    assert w.width() <= KUCUK[0] and w.minimumSizeHint().width() <= KUCUK[0]
    assert w.height() <= KUCUK[1] and w.minimumSizeHint().height() <= KUCUK[1]
    for ad, sayfa in w.pages.items():
        assert sayfa.minimumSizeHint().width() + w.sidebar.width() <= KUCUK[0], ad
