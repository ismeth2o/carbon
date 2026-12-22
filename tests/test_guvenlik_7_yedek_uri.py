"""09-B4: yolda `#`, `?` ya da `%` olunca SQLite URI'si bozulup bos yedek / tablosuz CIKTI uretilmemeli."""
import sqlite3
import sys

import pytest

from araclar import veri_birlestir as vb
from araclar import yedekle as y
from tests.test_veri_birlestir import _ana_ekle, _kopya_ekle, _kopyala, _ortak


def _db(yol, satir=3):
    c = sqlite3.connect(yol)
    c.execute("CREATE TABLE t(a)")
    c.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(satir)])
    c.execute("CREATE TABLE u(b)")
    c.execute("INSERT INTO u VALUES ('x')")
    c.commit()
    c.close()


# Windows klasor adinda `?` olamaz; orada `?` yerine Windows'ta gecerli ama URI'de ozel olan `&` ve `=` denenir.
_QM = "a ?b" if sys.platform != "win32" else "a &b=c"


@pytest.mark.parametrize("klasor", ["a #2", _QM, "a %41c"])
def test_yedek_ozel_karakterli_yolda_tam_kopyalar(tmp_path, klasor):
    kok = tmp_path / klasor / "proje"
    kok.mkdir(parents=True)
    _db(kok / "derslik.db")
    once = sorted(p.name for p in (tmp_path / klasor).iterdir())
    s = y.yedekle(kok, tmp_path / "yedekler")
    hedef_db = tmp_path / "yedekler" / s["hedef"].split("/")[-1].split("\\")[-1] / "derslik.db"
    c = sqlite3.connect(hedef_db)
    try:
        assert sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")) == ["t", "u"]
        assert c.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3
    finally:
        c.close()
    assert "derslik.db" in s["sqlite"]
    # yol kesilip yanina bos dosya acilmamali
    assert sorted(p.name for p in (tmp_path / klasor).iterdir()) == once
    assert not (tmp_path / "a ").exists()


def test_ro_uri_kacisli_ve_salt_okunur(tmp_path):
    p = tmp_path / ("x #?%" if sys.platform != "win32" else "x #&=%") / "d.db"
    p.parent.mkdir()
    _db(p)
    uri = y.ro_uri(p)
    assert uri.startswith("file:") and uri.endswith("?mode=ro") and "#" not in uri
    c = sqlite3.connect(uri, uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            c.execute("INSERT INTO t VALUES (9)")
    finally:
        c.close()


def test_yedek_dogrulama_uyusmazsa_hata_ve_yarim_dosya_kalmaz(tmp_path, monkeypatch):
    kaynak = tmp_path / "k.db"
    _db(kaynak)
    hedef = tmp_path / "h.db"
    sayac = []

    def sahte_ozet(conn):                 # kaynak ve hedef farkli ozet verir (yarim kopya benzetimi)
        sayac.append(1)
        return {"t": len(sayac)}

    monkeypatch.setattr(y, "_ozet", sahte_ozet)
    with pytest.raises(y.YedekDogrulamaHatasi):
        y._sqlite_kopya(kaynak, hedef)
    assert not hedef.exists()


def test_yedek_dogrulama_hatasi_tum_yedegi_geri_alir(tmp_path, monkeypatch):
    kok = tmp_path / "proje"
    kok.mkdir()
    _db(kok / "derslik.db")

    def bozuk(kaynak, hedef):
        raise y.YedekDogrulamaHatasi("uyusmuyor")

    monkeypatch.setattr(y, "_sqlite_kopya", bozuk)
    with pytest.raises(y.YedekDogrulamaHatasi):
        y.yedekle(kok, tmp_path / "yedekler")
    assert list((tmp_path / "yedekler").iterdir()) == []


def test_birlestirme_ozel_karakterli_yolda_calisir(tmp_path):
    d = tmp_path / "yedek #2"
    d.mkdir()
    ortak = _ortak(d / "ortak.db")
    ana = _kopyala(ortak, d / "ana.db")
    kopya = _kopyala(ortak, d / "kopya #1.db")
    ortak.conn.close()
    _ana_ekle(ana.conn)
    _kopya_ekle(kopya.conn)
    ana.conn.close()
    kopya.conn.close()
    once = sorted(p.name for p in tmp_path.iterdir())
    rapor = vb.birlestir(d / "ana.db", d / "kopya #1.db", d / "cikti.db")
    assert rapor["integrity_check"] == "ok"
    c = sqlite3.connect(d / "cikti.db")
    try:
        assert c.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] >= 2
    finally:
        c.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == once
