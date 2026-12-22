"""Dalga 1 entegrasyonu: niyet penceresi (P4) + 5 dk sorusu + odak modu baglantisi."""
import os
from datetime import datetime, timedelta, timezone
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.dialogs import bes_dk_sorusu, niyet_dialog
from ui.dialogs.niyet_dialog import NiyetDialog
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


def _ana(w):
    return w.pages["Ana Menü"]


def _sahte_niyet(monkeypatch, sonuc, cagrilar=None):
    def kanca(parent, ders, servis, settings):
        if cagrilar is not None:
            cagrilar.append((ders, servis, settings))
        return sonuc
    monkeypatch.setattr(niyet_dialog, "niyet_al", kanca)


def test_oturum_meta_tablosu_olusuyor(pencere):
    db = pencere.services.db
    satir = db.fetch_one("SELECT name FROM sqlite_master WHERE type='table' AND name='oturum_meta'")
    assert satir is not None
    assert pencere.services.oturum_meta is not None


def test_varsayilan_ayarlar(pencere):
    st = pencere.services.settings
    assert st.get("oturum.niyet_sor") == "dolu"            # "Dolu gelsin" (gunluk kullanim 2026-12-12)
    assert st.get("general.odak_modu") is True
    assert st.get("general.mini_pencere") is False
    assert st.get("break.kapali_asim_ust_sinir_dk") == 15


def test_baslat_niyet_penceresini_cagirir_ve_kaydeder(pencere, monkeypatch):
    cagrilar = []
    _sahte_niyet(monkeypatch, {"konu": "türev soruları", "hedef_dk": 50, "eger_ise": "Zorlanırsam → 2 dk örnek",
                               "hizli": False}, cagrilar)
    ana = _ana(pencere)
    ana._start_session()
    assert len(cagrilar) == 1
    ders, servis, settings = cagrilar[0]
    assert ders["name"] and ders["id"] == ana.current_course_id
    assert servis is pencere.services.oturum_meta and settings is pencere.services.settings
    assert ana.active_session
    meta = pencere.services.oturum_meta.get(ana.active_session["id"])
    assert meta["konu"] == "türev soruları" and meta["hedef_dk"] == 50
    assert meta["eger_ise"] == "Zorlanırsam → 2 dk örnek"


def test_atla_ile_oturum_baslar_meta_yok(pencere, monkeypatch):
    _sahte_niyet(monkeypatch, None)
    ana = _ana(pencere)
    ana._start_session()
    assert ana.active_session
    assert pencere.services.oturum_meta.get(ana.active_session["id"]) is None


def test_ayar_kapaliyken_pencere_acilmaz(pencere, monkeypatch):
    acildi = []
    monkeypatch.setattr(NiyetDialog, "exec", lambda self: acildi.append(1) or 0)
    pencere.services.settings.set("oturum.niyet_sor", False)
    ana = _ana(pencere)
    ana._start_session()
    assert ana.active_session and not acildi


def test_ayar_aciksa_gercek_pencere_acilir_atla_gibi_sonlanir(pencere, monkeypatch):
    acildi = []
    monkeypatch.setattr(NiyetDialog, "exec", lambda self: acildi.append(1) or 0)
    ana = _ana(pencere)
    ana._start_session()
    assert acildi == [1] and ana.active_session


def _hizli_oturum(pencere, monkeypatch, secim, sorular):
    _sahte_niyet(monkeypatch, {"konu": "tekrar", "hedef_dk": 5, "eger_ise": None, "hizli": True})

    def sor(parent=None, uzat_dk=25):
        sorular.append(uzat_dk)
        return secim
    monkeypatch.setattr(bes_dk_sorusu, "bes_dk_sor", sor)
    ana = _ana(pencere)
    ana._start_session()
    return ana


def test_bes_dk_sorusu_bir_kez_gelir_devam(pencere, monkeypatch):
    sorular = []
    ana = _hizli_oturum(pencere, monkeypatch, "devam", sorular)
    tik(ana)
    assert sorular == []                       # 5 dk dolmadi
    ana._makine.kaydirma += 300
    tik(ana)
    tik(ana)
    tik(ana)
    assert sorular == [25]                     # yalniz bir kez
    assert ana.active_session
    assert pencere.services.oturum_meta.get(ana.active_session["id"])["hedef_dk"] == 5


def test_bes_dk_uzat_hedefi_25_yapar(pencere, monkeypatch):
    sorular = []
    ana = _hizli_oturum(pencere, monkeypatch, "uzat", sorular)
    sid = ana.active_session["id"]
    ana._makine.kaydirma += 300
    tik(ana)
    meta = pencere.services.oturum_meta.get(sid)
    assert meta["hedef_dk"] == 25 and meta["konu"] == "tekrar"
    assert ana.active_session and sorular == [25]


def test_bes_dk_bitir_oturumu_durdurur(pencere, monkeypatch):
    sorular = []
    ana = _hizli_oturum(pencere, monkeypatch, "bitir", sorular)
    ana._makine.kaydirma += 300
    tik(ana)
    assert not ana.active_session


def test_bes_dk_kapatilirsa_hicbir_sey_olmaz(pencere, monkeypatch):
    sorular = []
    ana = _hizli_oturum(pencere, monkeypatch, None, sorular)
    ana._makine.kaydirma += 300
    tik(ana)
    assert ana.active_session and sorular == [25]


def test_hizli_olmayan_oturumda_bes_dk_sorusu_yok(pencere, monkeypatch):
    _sahte_niyet(monkeypatch, {"konu": "", "hedef_dk": 25, "eger_ise": None, "hizli": False})
    sorular = []
    monkeypatch.setattr(bes_dk_sorusu, "bes_dk_sor", lambda *a, **k: sorular.append(1))
    ana = _ana(pencere)
    ana._start_session()
    ana._makine.kaydirma += 400
    tik(ana)
    assert sorular == []


@pytest.mark.yavas
def test_odak_modu_niyetten_sonra_acilir(pencere, monkeypatch):
    sira = []
    _ana(pencere).sinyaller.oturum_basladi.connect(lambda _o: sira.append("oturum_basladi"))

    def kanca(parent, ders, servis, settings):
        sira.append("niyet")
        assert not pencere.odak_aktif           # niyet penceresi acikken odak modu yok
        assert not _ana(pencere).active_session  # oturum kaydi henuz acilmadi
        return {"konu": "x", "hedef_dk": 25, "eger_ise": None, "hizli": False}
    monkeypatch.setattr(niyet_dialog, "niyet_al", kanca)
    ana = _ana(pencere)
    ana._start_session()
    QTest.qWait(300)
    assert sira == ["niyet", "oturum_basladi"]
    assert pencere.odak_aktif
