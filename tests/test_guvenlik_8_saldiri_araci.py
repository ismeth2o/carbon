"""Guvenlik 8: saldiri benzetim araci (araclar/saldiri/).

- Senaryolarin actigi SQLite baglantilari kapatilmiyordu: Windows'ta acik dosya kilitli kaldigi icin gecici klasor
  temizligi PermissionError verip senaryo (yedek/birlestirme dahil) HATA'ya dusuyordu. Artik tum baglantilar
  klasor silinmeden kapanir (ortam.gecici_klasor) ve Ortam.kapat bir adim hata verse de veritabanini kapatir.
- Yedekten geri yukleme ham dosya kopyasiydi (WAL/-wal artigi); artik yedekleme API'siyle tutarli kopya.
- uctan_uca once ice aktarilinca dongusel ice aktarma AttributeError veriyordu.
"""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from araclar.saldiri import ortam as ort
from araclar.saldiri import saldirilar as sd
from araclar.saldiri import uctan_uca as uu

KOK = Path(__file__).resolve().parent.parent


class _Izleyici:
    """sqlite3.connect'i sarar: acilan her baglantiyi kaydeder (kapali mi denetimi icin)."""

    def __init__(self, monkeypatch):
        self.acilan = []
        asil = sqlite3.connect

        def ac(*a, **k):
            c = asil(*a, **k)
            self.acilan.append(c)
            return c
        monkeypatch.setattr(sqlite3, "connect", ac)

    def acik_kalan(self):
        kalan = []
        for c in self.acilan:
            try:
                c.execute("SELECT 1")
                kalan.append(c)
            except sqlite3.ProgrammingError:
                pass
        return kalan


def test_gecici_klasor_baglantilari_kapatir_hata_olsa_da(monkeypatch):
    iz = _Izleyici(monkeypatch)
    with pytest.raises(RuntimeError):
        with ort.gecici_klasor() as (kok, ac):
            ac(kok / "a.db").conn.execute("CREATE TABLE t(x)")
            ac(kok / "b.db")
            yer = kok
            raise RuntimeError("senaryo hatasi")
    assert len(iz.acilan) == 2 and iz.acik_kalan() == []
    assert not yer.exists()


@pytest.mark.parametrize("senaryo", [uu.saat_geri_pencere, uu.yedek_birlestirme_acil])
def test_uctan_uca_senaryolari_baglanti_birakmaz(monkeypatch, senaryo):
    iz = _Izleyici(monkeypatch)
    sonuc = senaryo(None)
    assert sonuc and all(x.sonuc != "HATA" for x in sonuc)
    assert iz.acilan and iz.acik_kalan() == []


def test_saat_hileleri_baglanti_birakmaz(monkeypatch):
    iz = _Izleyici(monkeypatch)
    sd.saat_hileleri(None)
    assert iz.acilan and iz.acik_kalan() == []


def test_ortam_kapat_bir_adim_hata_verse_de_db_kapanir():
    o = ort.Ortam()
    klasor = o.klasor

    def bozuk():
        raise RuntimeError("geri_al hatasi")
    o.s.baglam.geri_al = bozuk
    with pytest.raises(RuntimeError):
        o.kapat()
    assert o.s.db_._c is None                       # baglanti kapandi
    assert not klasor.exists()


def test_yedekten_geri_yukleme_tutarli_ve_artik_wal_temizlenir(tmp_path):
    yedek, hedef = tmp_path / "yedek.db", tmp_path / "hedef.db"
    with sqlite3.connect(str(yedek)) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("CREATE TABLE t(x)")
        c.execute("INSERT INTO t VALUES (1)")
    tut = sqlite3.connect(str(yedek))                # WAL icinde bekleyen veri (checkpoint yok)
    tut.execute("INSERT INTO t VALUES (2)")
    tut.commit()
    hedef.with_name("hedef.db-wal").write_bytes(b"eski artik")
    try:
        uu._yedekten_geri_yukle(yedek, hedef)
    finally:
        tut.close()
    assert not hedef.with_name("hedef.db-wal").exists() or hedef.with_name("hedef.db-wal").read_bytes() != b"eski artik"
    with sqlite3.connect(str(hedef)) as c:
        assert sorted(r[0] for r in c.execute("SELECT x FROM t")) == [1, 2]


def test_uctan_uca_once_ice_aktarilabilir():
    r = subprocess.run([sys.executable, "-c", "from araclar.saldiri import uctan_uca as u; "
                        "from araclar.saldiri import saldirilar as s; "
                        "assert all(f in s.HEPSI for f in u.HEPSI) and len(s.HEPSI) == len(set(s.HEPSI))"],
                       cwd=str(KOK), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
