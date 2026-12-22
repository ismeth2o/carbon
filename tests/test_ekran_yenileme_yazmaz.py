"""Ekran yenileme yollari veri yazmaz: borc devri ve vadesi gelen gevsetmeler gun_degisti olayinda (ve mola karari
aninda) yapilir; Program sayfasinin 30 sn'lik yenilemesi ve 10 sn'lik kilit tazelemesi yalniz okur."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture
def pencere(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Ok))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 1, 10, 0, tzinfo=TZ))
    s = ServiceContainer(db, c)
    s.courses.create("Kimya", "#38bdf8")
    from ui.main_window import MainWindow
    w = MainWindow(s)
    w.pages["Ana Menü"].timer.stop()
    yazimlar = []
    monkeypatch.setattr(s.debts, "carry_over_missing", lambda: yazimlar.append("borc") or 0)
    import core.ayar_gevsetme as ag
    asil = ag.uygula_vadesi_gelenler
    monkeypatch.setattr(ag, "uygula_vadesi_gelenler", lambda ham, simdi=None: yazimlar.append("gevsetme") or asil(ham, simdi))
    yield w, s, yazimlar
    w.close()
    db.close()


def test_program_sayfasi_ve_kilit_tazelemesi_yazmaz(pencere):
    from ui.pages.program_mola_kilidi import mola_dugmesini_guncelle
    w, s, yazimlar = pencere
    program = next(p for p in w.pages.values() if type(p).__name__ == "ProgramPage")
    program.yenile()
    mola_dugmesini_guncelle(w.pages["Ana Menü"])
    # (etkin_deger okumasi vadesi gelmemis bekleyenler icin bir sey yazmaz; burada yalniz borc devri sayilir)
    assert "borc" not in yazimlar


def test_gun_degisince_borc_devri_ve_gevsetmeler_islenir(pencere):
    w, s, yazimlar = pencere
    w.olay_yolu.yayinla(oy.GUN_DEGISTI, {"onceki": "2026-12-01", "yeni": "2026-12-02"})
    assert yazimlar[:2] == ["borc", "gevsetme"]


def test_mola_karari_aninda_gun_bakimi_yapilir(pencere):
    from ui.pages.program_mola_kilidi import mola_kilitli_kontrol
    w, s, yazimlar = pencere
    mola_kilitli_kontrol(w.pages["Ana Menü"])
    assert "borc" in yazimlar
