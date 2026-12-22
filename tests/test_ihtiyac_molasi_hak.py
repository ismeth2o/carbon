"""Ihtiyac molasi gunluk hakki (2): tek kaynak need_breaks, gun siniri general.day_start_hour."""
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

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def mesajlar(monkeypatch):
    liste = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda ust, b, m, *a, **k: liste.append(m)))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda ust, b, m, *a, **k: liste.append(m)))
    return liste


def _kur(db_yolu, an):
    db = Database(str(db_yolu))
    migrate(db)
    clock = Clock()
    clock.set_fake(an)
    s = ServiceContainer(db, clock)
    page = MainPage(s)
    page.timer.stop()
    page.current_course_id = 1
    return s, page, clock


def _kullan(page):
    page._use_need_break()
    girdi = page._need_break_mode
    if girdi:
        page._stop_session()
    return girdi


def test_uc_deneme_ucuncusu_reddedilir_mesaj_gosterilir(tmp_path, app, mesajlar):
    s, page, _ = _kur(tmp_path / "a.db", datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    assert [_kullan(page) for _ in range(3)] == [True, True, False]
    assert any("Bugünkü 2 ihtiyaç molası hakkın doldu" in m for m in mesajlar)
    assert s.breaks.need_break_count_today() == 2


def test_kalan_hak_etiketi_azalir(tmp_path, app, mesajlar):
    s, page, _ = _kur(tmp_path / "b.db", datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    yazilar = []

    class _E:
        def setText(self, t):
            yazilar.append(t)
    page.lbl_course = _E()
    page._use_need_break()
    assert "kalan hak: 1" in yazilar[-1]
    page._stop_session()
    page._use_need_break()
    assert "kalan hak: 0" in yazilar[-1]


def test_gun_siniri_gun_basi_saatine_gore(tmp_path, app, mesajlar):
    s, page, clock = _kur(tmp_path / "c.db", datetime(2026, 12, 1, 3, 0, tzinfo=TZ))  # 04:00'dan once -> dunun gunu
    _kullan(page)
    _kullan(page)
    assert _kullan(page) is False
    clock.set_fake(datetime(2026, 12, 1, 3, 59, tzinfo=TZ))
    assert s.breaks.need_break_count_today() == 2
    clock.set_fake(datetime(2026, 12, 1, 4, 0, tzinfo=TZ))      # yeni gun basladi
    assert s.breaks.need_break_count_today() == 0
    assert _kullan(page) is True


def test_gun_basi_ayari_degisince_sinir_degisir(tmp_path, app, mesajlar):
    s, page, clock = _kur(tmp_path / "d.db", datetime(2026, 12, 1, 5, 0, tzinfo=TZ))
    s.settings.set("general.day_start_hour", 6)
    _kullan(page)
    clock.set_fake(datetime(2026, 12, 1, 5, 59, tzinfo=TZ))
    assert s.breaks.need_break_count_today() == 1
    clock.set_fake(datetime(2026, 12, 1, 6, 0, tzinfo=TZ))
    assert s.breaks.need_break_count_today() == 0


def test_yeniden_acilinca_sayim_korunur(tmp_path, app, mesajlar):
    an = datetime(2026, 12, 1, 10, 0, tzinfo=TZ)
    s, page, _ = _kur(tmp_path / "e.db", an)
    _kullan(page)
    _kullan(page)
    s.db.close()
    s2, page2, _ = _kur(tmp_path / "e.db", an + timedelta(hours=1))
    assert s2.breaks.need_break_count_today() == 2
    assert _kullan(page2) is False


def test_erken_biten_ihtiyac_molasinda_yalniz_kullanilan_sure_yazilir(tmp_path, app, mesajlar):
    s, page, _ = _kur(tmp_path / "f.db", datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    page._use_need_break()
    page._break_remaining = 120   # 3 dk kullanildi
    page._resume_session()
    assert s.breaks.need_break_total_today(1) == 180


def test_mola_sayfasi_ihtiyac_karti_bugunku_sayiyi_gosterir(tmp_path, app, mesajlar):
    from ui.pages.breaks_page import BreaksPage
    s, page, _ = _kur(tmp_path / "g.db", datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    page._use_need_break()
    page._break_remaining = 1
    tik(page)                  # 5 dk tam kullanildi
    page._use_need_break()
    page._break_remaining = 120
    page._resume_session()        # 3 dk kullanildi
    bp = BreaksPage(s)
    bp.combo.clear()
    bp.combo.addItem("Genel", 1)
    bp._refresh()
    assert bp.card_need.value_label.text() == "2 kez · 8 dk"
