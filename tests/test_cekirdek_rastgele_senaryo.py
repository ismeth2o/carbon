"""Rastgele kullanim dizileri: saat ileri/geri, uyku, kamera, mola ve veritabani yazma hatalari karisik.

Degismez: diziden sonra kaydedilen net sure, makinenin "calisiyor" dedigi sureye esittir (yazma hatasindaki tekrar deneme
payi kadar fark olabilir), acik oturum kalmaz ve makine ile kayit ayni durumdadir. Sabit tohumlar: sonuc hep aynidir.
"""
import random
import sqlite3

import pytest

from tests.test_cekirdek_saat_ve_yazma_hatasi import Dunya

ISLER = ["gec", "gec", "uyku", "ileri", "geri", "person_lost", "person_seen", "phone_seen", "phone_gone",
         "duraklat", "devam", "mola_kullan", "ihtiyac_kullan", "sifirla"]
PAY_SN = 130                                    # en cok uc geri alinan yazma, 10 sn'lik adimlar ve kamera gecikmesi


def _hata_araya_sok(timeline):
    """timeline.close_event / open_event: kalan[0] kez 'database is locked'."""
    kalan = [0]

    def sar(asil):
        def f(*a, **k):
            if kalan[0] > 0:
                kalan[0] -= 1
                raise sqlite3.OperationalError("database is locked")
            return asil(*a, **k)
        return f
    for ad in ("close_event", "open_event"):
        setattr(timeline, ad, sar(getattr(timeline, ad)))
    return kalan


def _kayit_duraklatik_mi(d):
    r = d.db.conn.execute("SELECT id FROM work_sessions WHERE ended_at IS NULL").fetchone()
    if r is None:
        return None
    return d.db.conn.execute("SELECT COUNT(*) FROM timeline_events WHERE session_id=? AND event_type='work' AND "
                             "end_ts IS NULL", (r[0],)).fetchone()[0] == 0


def _dizi(d, tohum, hatali):
    r = random.Random(tohum)
    kalan, gercek, iz = _hata_araya_sok(d.s.work.timeline), 0, []

    def gec(sn):
        nonlocal gercek
        for _ in range(0, sn, 10):
            calisiyor = d.m._calisiyor()
            d.gec(10)
            gercek += 10 * calisiyor
    d.baslat()
    for _ in range(14):
        op = r.choice(ISLER + (["hata"] * 3 if hatali else []))
        iz.append(op)
        if op == "gec":
            gec(r.choice([60, 300, 1200]))
        elif op == "uyku":
            d.uyu(r.choice([600, 7200, 30000]))
        elif op in ("ileri", "geri"):
            d.saat.t += r.choice([90, 3600, 20000, 90000]) * (1 if op == "ileri" else -1)
            gec(20)
        elif op == "hata":
            kalan[0] = r.choice([1, 2, 3])
        else:
            d.u(d.m.kamera(op) if "_" in op and op.split("_")[0] in ("person", "phone") else getattr(d.m, op)())
            gec(10)
    kalan[0] = 0
    gec(60)                                     # hata gecti: bekleyen yazmalar tamamlanmis olmali
    ayni = _kayit_duraklatik_mi(d)
    calisiyor = d.m._calisiyor()
    d.u(d.m.durdur())
    acik = d.db.conn.execute("SELECT COUNT(*) FROM work_sessions WHERE ended_at IS NULL").fetchone()[0]
    return (d.net() or 0) - gercek, acik, ayni, calisiyor, iz


@pytest.mark.parametrize("hatali", [False, True], ids=["hatasiz", "yazma_hatali"])
@pytest.mark.parametrize("tohum", range(24))
def test_rastgele_dizide_kayit_makineyle_ayni_kalir(tmp_path, tohum, hatali):
    d = Dunya(tmp_path / "s.db")
    try:
        fark, acik, duraklatik, calisiyor, iz = _dizi(d, tohum, hatali)
    finally:
        d.db.close()
    assert abs(fark) <= PAY_SN, (fark, iz)
    assert acik == 0, iz
    if duraklatik is not None:
        assert duraklatik == (not calisiyor), iz
