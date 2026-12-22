"""Guvenlik G08 (Asama 3): saatli engel acil hakki kaydi ve gevsetme gunlugu.

1. Veri birlestirme araci ANA'daki acil kaydini "KOPYA'da silinmis" sayip atmamali (yoksa o gunun hakki geri gelir).
2. Gevsetme gunlugu saat oyunuyla silinmemeli / aynadan dusurulmemeli: kayit ani duvar saati degil, tahmin + yuksek su;
   yazarken zamana gore budama yok.
Sahte saat, gecici DB; gercek derslik.db'ye dokunulmaz.
"""
import sqlite3

from araclar import veri_birlestir as vb
from core.gevsetme_gunlugu import ACIL, AYAR, EN_FAZLA, YARIN, GevsetmeGunlugu
from database.db import Database
from database.migrations import migrate
from services import takvim_engel_servisi as tk
from tests.test_asama3_acil_hak import HER_GUN, Ayar, IkiSahte, _servis, an


def test_birlestirme_acil_kaydini_ayrilmadan_once_diye_atmaz(tmp_path):
    ana = Database(str(tmp_path / "ana.db"))
    migrate(ana)
    c = ana.conn
    c.execute("INSERT INTO courses(id, name) VALUES (1, 'Mat')")
    c.execute("INSERT INTO work_sessions(id, course_id, started_at, ended_at, net_seconds) "
              "VALUES (1, 1, '2026-12-12T09:00:00+03:00', NULL, 0)")
    c.commit()
    out = sqlite3.connect(str(tmp_path / "kopya.db"))
    c.backup(out)                                          # kopya oturum surerken alindi
    out.close()
    c.execute("INSERT INTO takvim_acil(kapsam, gun, an, kaynak, olusturma) "
              "VALUES ('site', '2026-12-12', ?, 'pc', '2026-12-12T10:00:00+03:00')", (an(12, 10),))
    c.execute("UPDATE work_sessions SET ended_at = '2026-12-12T12:00:00+03:00' WHERE id = 1")
    c.commit()
    r = vb.birlestir(tmp_path / "ana.db", tmp_path / "kopya.db", tmp_path / "cikti.db")
    assert r["ayrilma"] == "2026-12-12T12:00:00+03:00"     # ayrilma acil kullanimindan sonra
    assert r["tablolar"]["takvim_acil"]["eklenen"] == 1
    satir = sqlite3.connect(str(tmp_path / "cikti.db")).execute("SELECT gun FROM takvim_acil").fetchall()
    assert satir == [("2026-12-12",)]
    assert "zaman" not in vb.KURALLAR["takvim_acil"]


def _kurulum(tmp_path):
    s = IkiSahte(an(7, 9))
    ayar = Ayar()
    srv = _servis(tmp_path, s, ayar)
    assert srv.duzenle(HER_GUN)["kod"] == tk.HEMEN
    s.ilerle(an(9, 17, 30) - s.t)
    assert srv.acil_kullan()["kod"] == tk.ACIL_TAMAM
    return s, ayar, srv


def test_saat_ileri_alinip_yazilan_gevsetme_acil_kaydini_silmez(tmp_path):
    s, ayar, srv = _kurulum(tmp_path)
    assert srv.duzenle(HER_GUN + [[3, 0, 30]])["kod"] == tk.HEMEN          # kukla pencere
    s.t += 40 * 86400                                                         # surecte 40 gun ileri
    assert srv.duzenle(HER_GUN, kaynak="pc")["kod"] == tk.ERTELENDI
    s.t -= 40 * 86400
    kayitlar = ayar[AYAR]
    assert [k["tur"] for k in kayitlar] == [ACIL, YARIN]
    assert all(k["an"] <= s.t for k in kayitlar)                             # ileri duvar saati yazilmadi
    assert "acil hak" in GevsetmeGunlugu(ayar, saat=s.duvar).ozet_satiri()


def test_saat_geri_alinip_yazilan_gevsetme_aynada_gorunur(tmp_path):
    s, ayar, srv = _kurulum(tmp_path)
    s.t -= 40 * 86400                                                         # surecte 40 gun geri
    assert srv.duzenle([[g, 1020, 1080] for g in range(7)], kaynak="pc")["kod"] == tk.ERTELENDI
    s.t += 40 * 86400
    satir = GevsetmeGunlugu(ayar, saat=s.duvar).ozet_satiri()
    assert "acil hak" in satir and "1 değişiklik" in satir


def test_saat_geri_yeniden_acilista_kayit_ani_yuksek_sudan(tmp_path):
    s, ayar, srv = _kurulum(tmp_path)
    s.t -= 3 * 86400                                                          # geri al + yeniden ac
    srv2 = _servis(tmp_path, s, ayar)
    assert srv2.duzenle([[g, 1020, 1080] for g in range(7)], kaynak="pc")["kod"] == tk.ERTELENDI
    assert ayar[AYAR][-1]["an"] >= an(9, 17, 30)


def test_gunluk_yazarken_zamana_gore_budamaz_yalniz_sayi_siniri():
    a = Ayar()
    t = [an(1, 10)]
    g = GevsetmeGunlugu(a, saat=lambda: t[0])
    g.ekle(ACIL)
    t[0] += 400 * 86400
    g.ekle(YARIN)
    assert [k["tur"] for k in a[AYAR]] == [ACIL, YARIN]
    for _ in range(EN_FAZLA + 5):
        g.ekle(YARIN)
    assert len(a[AYAR]) == EN_FAZLA


def test_bozuk_acil_satiri_ikinci_hak_vermez(tmp_path):
    """Bugunun satiri elle bozulup okunamaz olsa da UNIQUE(kapsam, gun) ikinci kaydi engeller."""
    s, ayar, srv = _kurulum(tmp_path)
    c = srv.db.conn
    c.execute("UPDATE takvim_acil SET an = 'bozuk'")                        # satir okunamaz -> hak gorunur
    c.commit()
    assert srv.acil_kullan()["kod"] == tk.HAK_YOK                            # UNIQUE(kapsam, gun) tutar
