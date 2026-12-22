"""Kullaniciya gorunen hata / rapor metinleri: kacis hatasi yok (ekranda duz "\\n" gorunmez), Turkce karakterli."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer


def _servisler(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    return ServiceContainer(db, c), c


def test_oturum_baslatilamadi_mesaji_sakin_ve_teknik_ayrintisiz(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QMessageBox
    from ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    s, _ = _servisler(tmp_path)
    s.courses.create("Kimya", "#38bdf8")
    gelen = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda p, b, m, *a, **k: gelen.append((b, m))))
    w = MainWindow(s)
    try:
        ana = w.pages["Ana Menü"]
        ana.timer.stop()
        monkeypatch.setattr(s.work, "start", lambda cid: (_ for _ in ()).throw(RuntimeError("disk dolu")))
        ana._start_session()
        # Teknik ayrinti ("disk dolu") yalniz kayda gider; kullaniciya sakin Turkce metin
        assert gelen == [("Oturum başlatılamadı", "Oturum şu an başlatılamadı. Biraz sonra yeniden deneyebilirsin.")]
        assert "\\n" not in gelen[0][1]
    finally:
        w.close()


def test_gunluk_raporu_turkce_karakterli(tmp_path):
    s, c = _servisler(tmp_path)
    ders = s.courses.create("Kimya", "#38bdf8")
    sid = s.work.start(ders["id"])["id"]
    c.set_fake(datetime(2026, 12, 1, 10, 30, 0, tzinfo=timezone(timedelta(hours=3))))
    s.work.stop(sid)
    s.daily_log.add_task("2026-12-01", "Soru çöz", ders["id"])
    satirlar = s.daily_log.get_daily_report("2026-12-01")["lines"]
    assert "Toplam 30 dk çalışıldı." in satirlar
    assert "En çok Kimya çalışıldı (30 dk)." in satirlar
    assert "1 görevden 0'i tamamlandı." in satirlar
    bos = s.daily_log.get_daily_report("2026-11-20")["lines"]
    assert bos[0] == "Bu gün için çalışma kaydı yok." and "Bu gün için görev eklenmemiş." in bos      # gecmis gun
