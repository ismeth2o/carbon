"""Guvenlik 8: Program kaydinda "Bu haftadan itibaren" secenegi sessizce uygulanmiyordu.

Bu haftanin kalan gunlerinde (onceki "Sadece bu hafta" kaydindan) ozel gun plani varsa yeni sablon o gunlerde gecerli
olmuyordu; ekranda hicbir sey degismiyor, kullaniciya da bir sey soylenmiyordu. Gelecek hafta icin "itibaren" kaydinda
da o haftanin ozel planlari yeni plani golgeliyordu. Daha sonraki bir haftadan baslayan kayitli program ya da ilerideki
haftalarin ozel planlari silinmez ama kullaniciya soylenir.
"""
import sqlite3
from datetime import date, timedelta

import pytest

from services import program_uzak as pu
from services.program_servisi import ProgramServisi, itibaren_bildirimi

PZT = date(2026, 11, 2)
MAT, FIZ = 1, 2


class _DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE courses(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL DEFAULT '#4F8EF7',
                             icon TEXT, is_archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '');
        INSERT INTO courses(name) VALUES ('Matematik'),('Fizik');
        """)


def gun(hafta, i):
    return PZT + timedelta(weeks=hafta, days=i)


@pytest.fixture
def prg():
    db = _DB()
    dersler = lambda: [dict(r) for r in db.conn.execute("SELECT id, name, color FROM courses ORDER BY id")]
    s = ProgramServisi(db, calisma_okuyucu=lambda t: {}, ders_listesi=dersler, bugun_fonksiyonu=lambda: gun(0, 2))
    s.db_ = db
    return s


def _her_gun(dk, ders=MAT):
    return {(g, ders): dk for g in range(7)}


def test_bu_hafta_ozel_planlari_yeni_plani_sessizce_golgelemez(prg):
    prg.sablon_kaydet(_her_gun(60), PZT)
    prg.sadece_bu_hafta_kaydet(_her_gun(30), bugun=gun(0, 2))            # Car..Paz ozel plan
    sonuc = prg.itibaren_kaydet(_her_gun(90), gun(0, 0), bugun=gun(0, 2))
    assert sonuc["bugun_sabitlendi"] is False
    assert prg.etkin_plan(gun(0, 2)) == {MAT: 90}                          # bugun artti -> uygulandi
    for i in range(3, 7):
        assert prg.etkin_plan(gun(0, i)) == {MAT: 90}                      # eskiden 30 kaliyordu (sessiz)
    assert prg.etkin_plan(gun(0, 0)) == {MAT: 60}                          # gecmis gun degismez
    assert prg.etkin_plan(gun(1, 0)) == {MAT: 90}
    assert itibaren_bildirimi(sonuc) == ""


def test_bugunun_ozel_plani_dusurulmez_ve_soylenir(prg):
    prg.sablon_kaydet(_her_gun(60), PZT)
    prg.sadece_bu_hafta_kaydet(_her_gun(30), bugun=gun(0, 2))
    sonuc = prg.itibaren_kaydet(_her_gun(10), gun(0, 0), bugun=gun(0, 2))
    assert sonuc["bugun_sabitlendi"] is True
    assert prg.etkin_plan(gun(0, 2)) == {MAT: 30}                          # bugun korunur
    assert prg.etkin_plan(gun(0, 3)) == {MAT: 10}                          # yarin yeni plan
    assert "yarından itibaren" in itibaren_bildirimi(sonuc)


def test_gelecek_hafta_ozel_plani_yeni_plani_golgelemez(prg):
    prg.sablon_kaydet(_her_gun(60), PZT)
    prg.sadece_bu_hafta_kaydet(_her_gun(20), bugun=gun(1, 0))              # gelecek hafta "sadece"
    sonuc = prg.itibaren_kaydet(_her_gun(45), gun(1, 0), bugun=gun(0, 2))
    assert all(prg.etkin_plan(gun(1, i)) == {MAT: 45} for i in range(7))
    assert prg.etkin_plan(gun(0, 4)) == {MAT: 60}                          # bu hafta degismez
    assert itibaren_bildirimi(sonuc) == ""


def test_sonraki_kayitli_program_silinmez_ama_soylenir(prg):
    prg.sablon_kaydet(_her_gun(60), PZT)
    prg.sablon_kaydet(_her_gun(120), gun(2, 0))                            # iki hafta sonradan baska program
    prg.sadece_bu_hafta_kaydet(_her_gun(5, FIZ), bugun=gun(1, 0))          # gelecek hafta ozel plan
    sonuc = prg.itibaren_kaydet(_her_gun(90), gun(0, 0), bugun=gun(0, 2))
    assert sonuc["sonraki_surum"] == gun(2, 0).isoformat()
    assert sonuc["ozel_gunler"] and min(sonuc["ozel_gunler"]) == gun(1, 0).isoformat()
    assert prg.etkin_plan(gun(2, 3)) == {MAT: 120}                         # kullanicinin plani silinmedi
    metin = itibaren_bildirimi(sonuc)
    assert "16 Kasım haftasından itibaren" in metin and "9 Kasım" in metin


def test_gecmis_hafta_reddedilir(prg):
    with pytest.raises(ValueError):
        prg.itibaren_kaydet(_her_gun(90), gun(-1, 0), bugun=gun(0, 2))
    assert prg.db_.conn.execute("SELECT COUNT(*) FROM program_sablon").fetchone()[0] == 0


def test_telefon_yolu_ayni_metni_doner():
    sonuc = {"bugun_sabitlendi": True, "sonraki_surum": None, "ozel_gunler": []}
    assert itibaren_bildirimi(sonuc) == pu.M_SABITLENDI
