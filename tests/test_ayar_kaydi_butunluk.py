"""Ayarlar > Kaydet hepsi-ya-hic: bir bolumun kaydi patlarsa once yazilan bolumler geri alinir, kullaniciya
hangi bolumun kaydedilemedigi soylenir (neden yalniz kayit dosyasina yazilir) ve form "kaydedilmemis" kalir."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox

from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path, app, monkeypatch):
    mesajlar = {"critical": [], "information": [], "warning": []}
    for tur in mesajlar:
        monkeypatch.setattr(QMessageBox, tur, staticmethod(
            lambda *a, _t=tur, **k: mesajlar[_t].append((a[1], a[2])) or QMessageBox.Ok))
    db = Database(str(tmp_path / "a.db"))
    migrate(db)
    s = ServiceContainer(db)
    s.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    from ui.pages.settings_page import SettingsPage
    sayfa = SettingsPage(s)
    yield s, sayfa, mesajlar
    sayfa.close()
    db.close()


def test_bir_bolum_patlarsa_hicbir_sey_yazilmaz_ve_kullaniciya_soylenir(ortam, monkeypatch, caplog):
    s, sayfa, mesajlar = ortam
    once_db = s.settings.repo.all()
    once_hedef = s.settings.get("work.daily_goal_minutes")
    sayfa.goal_spin.setValue(once_hedef + 30)                 # cekirdek alan degisti
    bolumler = list(sayfa.bolumler.items())
    yazan = next(w for _, w in bolumler if hasattr(w, "kaydet"))
    asil = yazan.kaydet
    yazan.kaydet = lambda: (s.settings.set("test.yarim_yazildi", 1), asil())[1]   # once biri yazar...
    patlayan_ad, patlayan = [(k, w) for k, w in bolumler if hasattr(w, "kaydet") and w is not yazan][-1]
    monkeypatch.setattr(patlayan, "kaydet", lambda: (_ for _ in ()).throw(OSError("disk dolu")))  # ...sonra biri patlar

    assert sayfa._save() is False
    # kalici depo ve onbellek kayittan onceki halinde
    assert s.settings.repo.all() == once_db
    assert s.settings.get("work.daily_goal_minutes") == once_hedef
    assert s.settings.get("test.yarim_yazildi") is None
    # kullanici hangi bolumun kaydedilemedigini ve hicbir seyin uygulanmadigini gorur; basari mesaji yok
    assert mesajlar["information"] == []
    (baslik, metin), = mesajlar["critical"]
    assert baslik == "Kaydedilemedi"
    assert sayfa.bolum_basliklari[patlayan_ad] in metin
    assert "disk dolu" not in metin and "disk dolu" in caplog.text        # ham istisna yalniz kayda
    assert "Hiçbir değişiklik uygulanmadı" in metin
    # form hala kaydedilmemis degisiklik tasiyor (kullanici yeniden deneyebilir)
    assert sayfa._girdi_degerleri() != sayfa._ilk_degerler


def test_basarili_kayit_hepsini_yazar(ortam):
    s, sayfa, mesajlar = ortam
    yeni = s.settings.get("work.daily_goal_minutes") + 30
    sayfa.goal_spin.setValue(yeni)
    assert sayfa._save() is True
    assert mesajlar["critical"] == [] and mesajlar["information"]
    assert sayfa._girdi_degerleri() == sayfa._ilk_degerler


def test_geri_yukle_eklenen_anahtari_siler_degiseni_dondurur(tmp_path):
    db = Database(str(tmp_path / "g.db"))
    migrate(db)
    s = ServiceContainer(db)
    s.settings.set("a.b", 1)
    kopya = s.settings.anlik_kopya()
    s.settings.set("a.b", 2)
    s.settings.set("yeni.anahtar", {"x": [1]})
    s.settings.geri_yukle(kopya)
    assert s.settings.get("a.b") == 1 and s.settings.get("yeni.anahtar") is None
    # yeniden acilista da ayni (kalici depo geri alindi)
    from settings.manager import SettingsManager
    taze = SettingsManager(db)
    assert taze.get("a.b") == 1 and taze.get("yeni.anahtar") is None
    db.close()
