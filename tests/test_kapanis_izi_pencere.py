"""Kapanis izi ana pencereye bagli (DAVRANIS; eskiden main_window.py kaynagi aranarak): acilista calisma baslar
(temiz=0), canli zamanlayici kurulur, Cikis'ta eklentiler kalkmadan ONCE o anki engellerle temiz=1 yazilir; sonraki
acilista engel surerken yapilan kapanis kayda gecer."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from core import kapanis_izi as ki  # noqa: E402
from core.clock import Clock  # noqa: E402
from database.db import Database  # noqa: E402
from database.migrations import migrate  # noqa: E402
from services.container import ServiceContainer  # noqa: E402


def _durum(db):
    return db.conn.execute("SELECT temiz, engeller FROM kapanis_izi_durum WHERE id = 1").fetchone()


def test_acilis_canli_ve_cikis_eklentilerden_once(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    for ad in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Ok))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, c)
    from ui.main_window import MainWindow
    w = MainWindow(s)
    try:
        assert _durum(db)[0] == 0                                        # acilis: calisiyor (temiz degil)
        assert w._canli_zamani.isActive() and w._canli_zamani.interval() == ki.CANLI_ARALIK_MS
        eklentiler_kalkti = []
        monkeypatch.setattr(w.eklentiler, "kaldir_hepsi", lambda: eklentiler_kalkti.append(True))
        monkeypatch.setattr(w, "_suren_engeller", lambda: [] if eklentiler_kalkti else ["site"])
        w._kapanis_temizligi()
        temiz, engeller = _durum(db)
        assert temiz == 1 and "site" in engeller and eklentiler_kalkti   # engeller eklentiler kalkmadan
        assert not w._canli_zamani.isActive()
    finally:
        w.close()
    # sonraki acilis: engel surerken yapilan cikis kayda gecer
    kayit = ki.KapanisIzi(db).acilis()
    assert kayit is not None and kayit["nasil"] == ki.NASIL_CIKIS and kayit["engeller"] == ["site"]
    db.close()
