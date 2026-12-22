"""araclar/yedekle.py: kopyalama, haric tutma, SQLite tutarli kopya, son 10 yedek, yalniz otomatik_ klasorleri silinir."""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from araclar import yedekle as y


def _proje(kok):
    (kok / "core").mkdir(parents=True)
    (kok / "core" / "a.py").write_text("x = 1", encoding="utf-8")
    (kok / "core" / "__pycache__").mkdir()
    (kok / "core" / "__pycache__" / "a.pyc").write_bytes(b"0")
    (kok / ".pytest_cache").mkdir()
    (kok / ".pytest_cache" / "v").write_text("1")
    (kok / "models").mkdir()
    for ad in ("m.pt", "m.task", "m.tflite", "kilit.lock"):
        (kok / "models" / ad).write_bytes(b"agir")
    (kok / "README.md").write_text("merhaba", encoding="utf-8")
    db = sqlite3.connect(kok / "derslik.db")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE t(a)")
    db.execute("INSERT INTO t VALUES (42)")
    db.commit()                                   # WAL dosyasi acik kalir
    return db


def test_yedek_kopyalar_ve_haric_tutar(tmp_path):
    kok, hedef = tmp_path / "proje", tmp_path / "opus_surumler"
    db = _proje(kok)
    s = y.yedekle(kok, hedef, simdi=datetime(2026, 12, 2, 10, 0, 0))
    db.close()
    d = hedef / "otomatik_20261202-100000"
    assert s["hedef"] == str(d) and (d / "core" / "a.py").read_text(encoding="utf-8") == "x = 1"
    assert (d / "README.md").is_file()
    assert not (d / "core" / "__pycache__").exists() and not (d / ".pytest_cache").exists()
    assert list((d / "models").iterdir()) == []
    assert not list(d.glob("*.db-wal")) and not list(d.glob("*.db-shm"))
    c = sqlite3.connect(d / "derslik.db")
    assert c.execute("SELECT a FROM t").fetchone() == (42,)                 # WAL'deki veri dahil, tutarli
    c.close()
    assert "derslik.db" in s["sqlite"]
    # kaynak degismedi
    k = sqlite3.connect(kok / "derslik.db")
    assert k.execute("SELECT COUNT(*) FROM t").fetchone() == (1,)
    k.close()


def test_son_on_yedek_tutulur_yalniz_otomatik_silinir(tmp_path):
    kok, hedef = tmp_path / "proje", tmp_path / "opus_surumler"
    kok.mkdir()
    (kok / "a.txt").write_text("1")
    hedef.mkdir()
    for ad in ("elle_surum_1", "baska", "otomatik_eski", "otomatik_20260101-000000x"):
        (hedef / ad).mkdir()
        (hedef / ad / "dosya").write_text("dokunma")
    t0 = datetime(2026, 12, 1, 8, 0, 0)
    for i in range(12):
        y.yedekle(kok, hedef, simdi=t0 + timedelta(minutes=i))
    otomatik = sorted(p.name for p in hedef.iterdir() if y.KALIP.fullmatch(p.name))
    assert len(otomatik) == 10 and otomatik[0] == "otomatik_20261201-080200" and otomatik[-1] == "otomatik_20261201-081100"
    for ad in ("elle_surum_1", "baska", "otomatik_eski", "otomatik_20260101-000000x"):     # kalip disi: dokunulmadi
        assert (hedef / ad / "dosya").read_text() == "dokunma"


def test_hedef_proje_icinde_olamaz_ve_yarim_yedek_kalmaz(tmp_path, monkeypatch):
    kok = tmp_path / "proje"
    kok.mkdir()
    (kok / "a.txt").write_text("1")
    with pytest.raises(ValueError):
        y.yedekle(kok, kok / "yedek")
    def bozuk(k, h):
        raise RuntimeError("disk dolu")
    monkeypatch.setattr(y.shutil, "copy2", bozuk)
    with pytest.raises(RuntimeError):
        y.yedekle(kok, tmp_path / "s", simdi=datetime(2026, 12, 2))
    assert list((tmp_path / "s").iterdir()) == []


def test_varsayilanlar():
    assert y.VARSAYILAN_HEDEF == Path(y.__file__).resolve().parent.parent.parent / "opus_surumler"
    assert y.TUT == 10


def test_buyuk_ve_turetilmis_klasorler_yedege_girmez_kullanici_verisi_girer(tmp_path):
    kok, hedef = tmp_path / "proje", tmp_path / "opus_surumler"
    db = _proje(kok)
    db.close()
    for klasor in (".venv/Lib/site-packages", "venv/bin", ".git/objects", "telefon/app/build/outputs",
                   "telefon/.gradle/8.0", "node_modules/x"):
        (kok / klasor).mkdir(parents=True)
        (kok / klasor / "agir.bin").write_bytes(b"x" * 10)
    for veri in ("veri_aktarim/2026-12-01.md", "koc/oneriler/gelen/o.json", "kayitlar/carbon.log",
                 "telefon/app/src/main/A.kt"):
        (kok / veri).parent.mkdir(parents=True, exist_ok=True)
        (kok / veri).write_text("veri", encoding="utf-8")
    s = y.yedekle(kok, hedef, simdi=datetime(2026, 12, 3, 9, 0, 0))
    d = Path(s["hedef"])
    for yok in (".venv", "venv", ".git", "telefon/app/build", "telefon/.gradle", "node_modules"):
        assert not (d / yok).exists(), yok
    for var in ("veri_aktarim/2026-12-01.md", "koc/oneriler/gelen/o.json", "kayitlar/carbon.log",
                "telefon/app/src/main/A.kt", "derslik.db"):
        assert (d / var).is_file(), var


def test_boyut_siniri_asilinca_yedek_iptal_ve_yarim_klasor_silinir(tmp_path):
    kok, hedef = tmp_path / "proje", tmp_path / "opus_surumler"
    kok.mkdir()
    (kok / "beklenmeyen_buyuk").mkdir()
    for i in range(5):
        (kok / "beklenmeyen_buyuk" / f"{i}.bin").write_bytes(b"x" * 1000)
    with pytest.raises(y.YedekBoyutHatasi):
        y.yedekle(kok, hedef, simdi=datetime(2026, 12, 3, 9, 0, 0), boyut_siniri=2500)
    assert not (hedef / "otomatik_20261203-090000").exists()
