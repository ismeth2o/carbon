"""araclar/veri_birlestir.py: sentetik ANA/KOPYA ile birlestirme (gercek derslik.db'ye dokunmaz).

Senaryo: ortak gecmis (ayrilmadan once) -> ANA ve KOPYA ayni id'lerle FARKLI kayitlar ekler (id cakismasi)."""
import hashlib
import sqlite3

import pytest

from araclar import veri_birlestir as vb
from database.db import Database
from database.migrations import migrate

T0 = "2026-12-03T20:00:00.000000+03:00"      # ortak oturum
T0_BIT = "2026-12-03T21:00:00.000000+03:00"  # ayrilma ani (eslesen en gec zaman)


def _yaz(conn, sql, *p):
    return conn.execute(sql, p).lastrowid


def _ortak(yol):
    db = Database(yol)
    migrate(db)
    c = db.conn
    c.execute("PRAGMA foreign_keys = OFF")
    _yaz(c, "INSERT INTO courses(id, name) VALUES (1, 'Mat')")
    _yaz(c, "INSERT INTO courses(id, name) VALUES (2, 'Fiz')")
    _yaz(c, "INSERT INTO work_sessions(id, course_id, started_at, ended_at, net_seconds) VALUES (1, 1, ?, ?, 3600)", T0, T0_BIT)
    _yaz(c, "INSERT INTO timeline_events(session_id, start_ts, end_ts, event_type, course_id) VALUES (1, ?, ?, 'work', 1)",
         T0, T0_BIT)
    _yaz(c, "INSERT INTO break_movements(course_id, ts, amount_seconds, reason, ref_id) VALUES (0, ?, 600, 'work', NULL)", T0_BIT)
    # silinmis derse (99) bagli eski satir ve course_id'de metin tutan kamera olayi (gercek veride boyle)
    _yaz(c, "INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (99, '2026-11-01T10:00:00+03:00', 10, 'work')")
    _yaz(c, "INSERT INTO camera_events(event_type, course_id, message, ts) VALUES ('person_lost', 'Vucut 7 sn gorulmedi', NULL, "
            "'2026-12-03 17:30:00')")
    _yaz(c, "INSERT INTO debts(course_id, amount, reason, created_at) VALUES (NULL, 0, 'baslangic:2026-12-01', ?)", T0)
    _yaz(c, "INSERT INTO debts(course_id, amount, reason, created_at) VALUES (1, 300, 'deficit:2026-12-02', ?)", T0)
    _yaz(c, "INSERT INTO seri_kaydi(tarih, cekirdek_tuttu, donduruldu) VALUES ('2026-12-02', 1, 0)")
    _yaz(c, "INSERT INTO app_settings(key, value) VALUES ('ortak.ayar', '1')")
    c.commit()
    return db


def _kopyala(kaynak_db, hedef):
    out = sqlite3.connect(hedef)
    kaynak_db.conn.backup(out)
    out.close()
    db = Database(hedef)
    db.conn.execute("PRAGMA foreign_keys = OFF")
    return db


def _ana_ekle(c, gun="2026-12-04", sn=6277):
    """ANA'da ayrilmadan sonra: yeni ders + o derste oturum (zaman cizelgesi, meta, mola, bildirim, turetilmis borc)."""
    cid = _yaz(c, "INSERT INTO courses(name) VALUES ('Kim')")
    bas, bit = f"{gun}T19:30:00.000000+03:00", f"{gun}T21:30:00.000000+03:00"
    sid = _yaz(c, "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?, ?, ?, ?)", cid, bas, bit, sn)
    _yaz(c, "INSERT INTO timeline_events(session_id, start_ts, end_ts, event_type, course_id) VALUES (?, ?, ?, 'work', ?)",
         sid, bas, bit, cid)
    _yaz(c, "INSERT INTO oturum_meta(session_id, konu, yoksay, olusturma_ts) VALUES (?, 'ANA konusu', 0, ?)", sid, bas)
    _yaz(c, "INSERT INTO break_movements(course_id, ts, amount_seconds, reason, ref_id) VALUES (0, ?, 482, 'work', ?)", bit, bit)
    _yaz(c, "INSERT INTO notifications(notif_type, category, title, created_at) VALUES ('camera_ozet', 'camera', 'Ozet', ?)", bit)
    _yaz(c, "INSERT INTO debts(course_id, amount, reason, created_at) VALUES (1, 999, 'deficit:2026-12-04', ?)", bit)
    _yaz(c, "INSERT INTO app_settings(key, value) VALUES ('yalniz.ana', '1')")
    c.commit()
    return sid


def _kopya_ekle(c):
    """KOPYA'da ayrilmadan sonra: ayni id'lerle baska oturum + mola harcamasi + turetilmis borclar."""
    bas, bit = "2026-12-06T14:00:00.000000+03:00", "2026-12-06T16:00:00.000000+03:00"
    sid = _yaz(c, "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (1, ?, ?, 7229)", bas, bit)
    _yaz(c, "INSERT INTO timeline_events(session_id, start_ts, end_ts, event_type, course_id) VALUES (?, ?, ?, 'work', 1)",
         sid, bas, bit)
    _yaz(c, "INSERT INTO oturum_meta(session_id, konu, yoksay, olusturma_ts) VALUES (?, 'KOPYA konusu', 0, ?)", sid, bas)
    _yaz(c, "INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (0, ?, -300, 'planned_break')", bas)
    _yaz(c, "INSERT INTO debts(course_id, amount, reason, created_at) VALUES (1, 111, 'deficit:2026-12-05', ?)", bas)
    _yaz(c, "INSERT INTO seri_kaydi(tarih, cekirdek_tuttu, donduruldu) VALUES ('2026-12-05', 0, 0)")
    c.commit()
    return sid


def _ozet(yol):
    c = sqlite3.connect(yol)
    try:
        return {t: sorted(map(repr, c.execute(f'SELECT * FROM "{t}"')))
                for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        c.close()


def _sha(yol):
    return hashlib.sha256(open(yol, "rb").read()).hexdigest()


@pytest.fixture
def ikili(tmp_path):
    ortak = _ortak(tmp_path / "ortak.db")
    ana = _kopyala(ortak, tmp_path / "ana.db")
    kopya = _kopyala(ortak, tmp_path / "kopya.db")
    ortak.conn.close()
    ana_sid = _ana_ekle(ana.conn)
    kopya_sid = _kopya_ekle(kopya.conn)
    assert ana_sid == kopya_sid                      # id cakismasi gercekten var
    yield tmp_path, ana, kopya
    ana.conn.close()
    kopya.conn.close()


def _calistir(tmp_path, ad="cikti.db"):
    cikti = tmp_path / ad
    rapor = vb.birlestir(tmp_path / "ana.db", tmp_path / "kopya.db", cikti)
    return cikti, rapor, sqlite3.connect(cikti)


def test_ana_kayitlari_yeni_id_ve_esli_fk_ile_eklenir(ikili):
    tmp_path, _, _ = ikili
    cikti, rapor, c = _calistir(tmp_path)
    try:
        assert rapor["integrity_check"] == "ok" and rapor["foreign_key_check"] == 0
        assert rapor["ayrilma"].startswith("2026-12-03T21:00:00")
        oturumlar = c.execute("SELECT w.id, c.name, w.started_at, w.net_seconds FROM work_sessions w "
                              "JOIN courses c ON c.id = w.course_id ORDER BY w.started_at").fetchall()
        assert [(o[1], o[3]) for o in oturumlar] == [("Mat", 3600), ("Kim", 6277), ("Mat", 7229)]
        ana_sid = oturumlar[1][0]
        assert len({o[0] for o in oturumlar}) == 3
        # cocuk kayitlar yeni oturum id'sine baglandi; KOPYA'nin ayni id'li kaydi bozulmadi
        assert c.execute("SELECT konu FROM oturum_meta WHERE session_id=?", (ana_sid,)).fetchone()[0] == "ANA konusu"
        assert c.execute("SELECT konu FROM oturum_meta WHERE session_id=?", (oturumlar[2][0],)).fetchone()[0] == "KOPYA konusu"
        tl = c.execute("SELECT t.course_id, w.course_id FROM timeline_events t JOIN work_sessions w ON w.id = t.session_id "
                       "WHERE t.session_id=?", (ana_sid,)).fetchall()
        assert len(tl) == 1 and tl[0][0] == tl[0][1]
        assert c.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0] == 3
        # mola bakiyesi = ortak 600 + KOPYA -300 + ANA 482 (+ yetim 99 dersi satiri tek kez)
        assert c.execute("SELECT SUM(amount_seconds) FROM break_movements WHERE course_id=0").fetchone()[0] == 782
        assert c.execute("SELECT COUNT(*) FROM break_movements WHERE course_id=99").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM camera_events").fetchone()[0] == 1
        assert c.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 1
        # ayarlar yalniz KOPYA'dan
        assert c.execute("SELECT COUNT(*) FROM app_settings WHERE key='yalniz.ana'").fetchone()[0] == 0
    finally:
        c.close()


def test_turetilmis_borc_ve_seri_yeniden_hesaplamaya_birakilir(ikili):
    tmp_path, _, _ = ikili
    _, rapor, c = _calistir(tmp_path)
    try:
        nedenler = sorted(r[0] for r in c.execute("SELECT reason FROM debts"))
        # ANA'nin deficit'i alinmaz; ilk yeni gun (12-04) ve sonrasi KOPYA deficit'leri silinir; oncesi ve baslangic kalir
        assert nedenler == ["baslangic:2026-12-01", "deficit:2026-12-02"]
        assert [r[0] for r in c.execute("SELECT tarih FROM seri_kaydi")] == ["2026-12-02"]
        assert rapor["_turetilmis"]["ilk_gun"] == "2026-12-04"
    finally:
        c.close()


def test_kaynaklar_degismez_ve_iki_calisma_ayni_sonucu_verir(ikili):
    tmp_path, ana, kopya = ikili
    ana.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    kopya.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    once = (_sha(tmp_path / "ana.db"), _sha(tmp_path / "kopya.db"))
    c1, _, k1 = _calistir(tmp_path, "c1.db")
    c2, _, k2 = _calistir(tmp_path, "c2.db")
    k1.close()
    k2.close()
    assert (_sha(tmp_path / "ana.db"), _sha(tmp_path / "kopya.db")) == once
    assert _ozet(c1) == _ozet(c2)
    assert not (tmp_path / "c1.db.yarim").exists()
    with pytest.raises(vb.BirlestirmeHatasi):
        vb.birlestir(tmp_path / "ana.db", tmp_path / "kopya.db", c1)          # CIKTI uzerine yazilmaz
    with pytest.raises(vb.BirlestirmeHatasi):
        vb.birlestir(tmp_path / "ana.db", tmp_path / "kopya.db", tmp_path / "kopya.db")


def test_kopyada_silinen_eski_kayit_geri_gelmez(ikili):
    tmp_path, _, kopya = ikili
    kopya.conn.execute("DELETE FROM break_movements WHERE course_id=99")
    kopya.conn.commit()
    _, rapor, c = _calistir(tmp_path)
    try:
        assert c.execute("SELECT COUNT(*) FROM break_movements WHERE course_id=99").fetchone()[0] == 0
        assert rapor["tablolar"]["break_movements"]["silinmis_sayildi"] == 1
    finally:
        c.close()


def test_sonradan_iki_tarafa_eklenenler_de_alinir(ikili):
    """Tasima aninda yeniden calisma: aradaki yeni kayitlar (her iki tarafta) eksiksiz, tekrarsiz gelir."""
    tmp_path, ana, kopya = ikili
    c1, _, k = _calistir(tmp_path, "ilk.db")
    k.close()
    _yaz(ana.conn, "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (2, "
                   "'2026-12-07T10:00:00+03:00', '2026-12-07T11:00:00+03:00', 3000)")
    ana.conn.commit()
    _yaz(kopya.conn, "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (2, "
                     "'2026-12-07T12:00:00+03:00', '2026-12-07T13:00:00+03:00', 1000)")
    kopya.conn.commit()
    _, _, c = _calistir(tmp_path, "son.db")
    try:
        assert c.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 5
        assert c.execute("SELECT SUM(net_seconds) FROM work_sessions").fetchone()[0] == 3600 + 6277 + 7229 + 3000 + 1000
        assert c.execute("SELECT COUNT(*) FROM courses WHERE name='Kim'").fetchone()[0] == 1
    finally:
        c.close()


def test_komut_satiri(ikili, capsys):
    tmp_path, _, _ = ikili
    kod = vb.main([str(tmp_path / "ana.db"), str(tmp_path / "kopya.db"), str(tmp_path / "cli.db")])
    assert kod == 0 and "integrity_check=ok" in capsys.readouterr().out
    assert vb.main([str(tmp_path / "yok.db"), str(tmp_path / "kopya.db"), str(tmp_path / "cli2.db")]) == 2
