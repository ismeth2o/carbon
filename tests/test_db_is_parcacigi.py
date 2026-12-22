"""Ortak SQLite baglantisi ana is parcacigina aittir: baska is parcacigindan kullanim (kilitsiz eszamanli erisim)
sessiz kalmaz; carbon.log'a bir kez yazilir, CARBON_DB_SIKI=1 iken hata olur. Arka plan bilesenleri veriye
kuyruklu sinyalle ana is parcacigindan erisir."""
import logging
import threading

import pytest

from database.db import BaskaIsParcacigiHatasi, Database, SIKI_ORTAM
from database.migrations import migrate


def _baska_parcacikta(fn):
    sonuc = {}

    def calis():
        try:
            sonuc["deger"] = fn()
        except Exception as e:                       # noqa: BLE001
            sonuc["hata"] = e
    t = threading.Thread(target=calis, name="deneme-arka-plan")
    t.start()
    t.join(10)
    return sonuc


def test_ana_is_parcacigi_serbest(tmp_path, monkeypatch):
    monkeypatch.setenv(SIKI_ORTAM, "1")
    db = Database(str(tmp_path / "a.db"))
    migrate(db)
    assert db.fetch_one("SELECT 1 AS x") == {"x": 1}
    db.close()


def test_baska_is_parcacigi_siki_modda_hata(tmp_path, monkeypatch):
    monkeypatch.setenv(SIKI_ORTAM, "1")
    db = Database(str(tmp_path / "a.db"))
    db.conn
    s = _baska_parcacikta(lambda: db.fetch_one("SELECT 1 AS x"))
    assert isinstance(s.get("hata"), BaskaIsParcacigiHatasi) and "deneme-arka-plan" in str(s["hata"])
    db.close()


def test_baska_is_parcacigi_normalde_bir_kez_kayda_yazilir(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv(SIKI_ORTAM, raising=False)
    db = Database(str(tmp_path / "a.db"))
    db.conn
    with caplog.at_level(logging.WARNING, logger="derstakip.db"):
        def iki_kez():
            db.fetch_one("SELECT 1 AS x")
            return db.fetch_one("SELECT 2 AS x")
        s = _baska_parcacikta(iki_kez)
    assert s.get("deger") == {"x": 2}                                     # calismaya devam eder (kirilmaz)
    uyarilar = [r for r in caplog.records if "başka iş parçacığından" in r.getMessage()]
    assert len(uyarilar) == 1 and "deneme-arka-plan" in uyarilar[0].getMessage()
    db.close()


def test_kapatip_yeniden_acinca_yeni_sahip(tmp_path, monkeypatch):
    monkeypatch.setenv(SIKI_ORTAM, "1")
    db = Database(str(tmp_path / "a.db"))
    db.conn
    db.close()
    s = _baska_parcacikta(lambda: db.fetch_one("SELECT 3 AS x"))          # baglantiyi bu is parcacigi acar
    assert s.get("deger") == {"x": 3}
