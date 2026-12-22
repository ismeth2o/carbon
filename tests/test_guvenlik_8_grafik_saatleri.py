"""Guvenlik 8: Istatistik saatlik grafigi (gece yarisi, saat dilimi, 24 siniri).

- Gun 04:00'te baslarken 23:30-01:30 oturumu tamamiyla 23:00 kovasina yaziliyordu (gece yarisi takvime gore kesiliyordu).
- Bitis damgasi baska saat diliminde (UTC) yazilmissa saatler 3 saat kayiyordu (dilim atiliyordu, cevrilmiyordu).
- 23:00 ipucu "23:00 - 24:00" yaziyordu; grafik penceresi gece saatlerini gunun basina koyuyordu.
"""
import sqlite3

import pytest

from services import stats_grafik_veri as sg


class _DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE courses(id INTEGER PRIMARY KEY, name TEXT, color TEXT);
        CREATE TABLE work_sessions(id INTEGER PRIMARY KEY, course_id INTEGER, started_at TEXT, ended_at TEXT,
                                   net_seconds INTEGER);
        INSERT INTO courses VALUES (1, 'Kimya', '#ff0000');
        """)

    def ekle(self, bas, bit, net):
        self.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (1,?,?,?)",
                          (bas, bit, net))


GUN = ("2026-12-01T04:00:00+03:00", "2026-12-02T04:00:00+03:00")      # mantiksal gun (04:00 baslangic)


def test_gece_yarisini_asan_oturum_kendi_saatlerine_yazilir():
    db = _DB()
    db.ekle("2026-12-01T23:30:00+03:00", "2026-12-02T01:30:00+03:00", 7200)
    t = sg.saatlik_dakika(db, *GUN)["toplam"]
    assert t[23] == pytest.approx(1800) and t[0] == pytest.approx(3600) and t[1] == pytest.approx(1800)
    assert sum(t) == pytest.approx(7200)


def test_mantiksal_gun_sonunu_asan_kisim_son_saate():
    db = _DB()
    db.ekle("2026-12-02T03:00:00+03:00", "2026-12-02T05:00:00+03:00", 7200)  # 04:00'te gun biter
    t = sg.saatlik_dakika(db, *GUN)["toplam"]
    assert t[3] == pytest.approx(7200) and t[4] == 0 and sum(t) == pytest.approx(7200)


def test_gun_baslangici_gece_yarisi_eski_davranis():
    db = _DB()
    db.ekle("2026-12-01T23:30:00+03:00", "2026-12-02T00:30:00+03:00", 3600)
    t = sg.saatlik_dakika(db, "2026-12-01T00:00:00+03:00", "2026-12-02T00:00:00+03:00")["toplam"]
    assert t[23] == pytest.approx(3600)


def test_farkli_saat_dilimindeki_bitis_cevrilir():
    db = _DB()
    db.ekle("2026-12-01T10:00:00+03:00", "2026-12-01T08:00:00+00:00", 3600)   # 11:00 +03
    t = sg.saatlik_dakika(db, *GUN)["toplam"]
    assert t[10] == pytest.approx(3600) and sum(t) == pytest.approx(3600)
    assert sg._yerel_zaman("2026-12-01T07:00:00Z").hour == 10
    assert sg._yerel_zaman("2026-12-01T07:00:00").hour == 7                      # dilimsiz: oldugu gibi


def test_ipucu_24_yazmaz_ve_pencere_gun_sirasinda():
    assert sg.saat_araligi_etiketi(23) == "23:00 – 00:00"
    assert sg.saat_sirasi(4)[:2] == [4, 5] and sg.saat_sirasi(4)[-1] == 3
    toplam = [0.0] * 24
    toplam[23] = toplam[1] = 60.0
    p = sg.saat_penceresi(toplam, 4)
    assert p.index(23) < p.index(0) < p.index(1) and p[-1] in (2, 3) and len(p) >= 8
    toplam = [0.0] * 24
    toplam[10] = 60.0
    assert sg.saat_penceresi(toplam, 4) == list(range(7, 15))                  # eski pencereyle ayni
    assert sg.saat_penceresi([0.0] * 24, 4) == []
