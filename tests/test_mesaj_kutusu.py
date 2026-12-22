"""Mesaj kutulari (ui/mesaj_kutusu): kullanici metni ekranda harfi harfine gorunur, hata ayrintisi yalniz kayda gider.
Gercek Dersler sayfasi uzerinden sinanir; statik kutular testin kendi yamasiyla yakalanir."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import mesaj_kutusu
from ui.pages.courses_page import CoursesPage

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _ekranda(metin):
    """QMessageBox'in (AutoText) metni nasil gosterecegi: zengin metin sanilirsa HTML olarak cozulur."""
    from PySide6.QtGui import Qt
    if not Qt.mightBeRichText(metin):
        return metin
    d = QTextDocument()
    d.setHtml(metin)
    return d.toPlainText()


@pytest.fixture
def kutular(monkeypatch):
    kayit = []
    for ad in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(
            lambda ust, baslik, metin, *a, _ad=ad, **k: kayit.append((_ad, baslik, metin)) or QMessageBox.Ok))
    return kayit


@pytest.fixture
def sayfa(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 3, 12, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    p = CoursesPage(s)
    yield s, p
    p.close()


def _veri(ad):
    return {"name": ad, "color": "#38bdf8", "work_minutes": 50, "break_minutes": 10, "penalty_multiplier": 1,
            "reward_multiplier": 1}


@pytest.mark.parametrize("metin", ["'<b>Fizik</b>' zaten var", "<img src=x> ve <a href='y'>z</a>", "a < b\nc"])
def test_html_gibi_metin_harfi_harfine_gorunur(app, metin):
    assert _ekranda(mesaj_kutusu.guvenli_metin(metin)).replace("\u2029", "\n") == metin


def test_duz_metin_degismez(app):
    assert mesaj_kutusu.guvenli_metin("Ders eklendi.\nTamam") == "Ders eklendi.\nTamam"


def test_ayni_adli_html_ders_uyarisi_adi_aynen_gosterir(sayfa, kutular):
    s, p = sayfa
    ad = "<b>Fizik</b>"
    assert p._ders_olustur(_veri(ad)) is not False
    assert p._ders_olustur(_veri(ad)) is False
    (_tur, baslik, metin), = kutular
    assert baslik == "Ders zaten var" and ad in _ekranda(metin)


def test_ders_eklenemezse_istisna_metni_kullaniciya_gitmez_kayda_gider(sayfa, kutular, monkeypatch, caplog):
    s, p = sayfa

    def patla(*a, **k):
        raise OSError("disk I/O error near 0x1f")
    monkeypatch.setattr(s.courses, "create", patla)
    with caplog.at_level("ERROR", logger="derstakip.ui"):
        assert p._ders_olustur(_veri("Kimya")) is False
    (tur, baslik, metin), = kutular
    assert baslik == "Ders eklenemedi" and "disk" not in metin and "0x1f" not in metin
    assert "disk I/O error" in caplog.text


def test_hata_istisna_yokken_ayrintiyi_kayda_yazar(app, kutular, caplog):
    with caplog.at_level("ERROR", logger="derstakip.ui"):
        mesaj_kutusu.hata(None, "Kaydedilemedi", "Şu an kaydedilemedi.", ayrinti="kod 7")
    assert kutular == [("critical", "Kaydedilemedi", "Şu an kaydedilemedi.")] and "kod 7" in caplog.text


def test_soru_varsayilan_hayir(app, monkeypatch):
    gelen = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda ust, b, m, dugmeler, varsayilan: gelen.append(varsayilan) or QMessageBox.Yes))
    assert mesaj_kutusu.soru(None, "Sil", "<b>x</b> silinsin mi?") is True
    assert gelen == [QMessageBox.No]
