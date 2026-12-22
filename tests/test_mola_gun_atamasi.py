"""Mola hareketlerinin gun ozetlerinde AIT OLDUKLARI gune sayilmasi (bakiye degismez, yalniz gun ozeti).

Gercek ServiceContainer + OturumMakinesi + MolaAsimServisi akisi (tests/test_cekirdek_tur3._Ortam): 60 dk calisma =
10 dk mola. Gun baslangici 04:00; 19 Aralik 04:00'ten once baslayan is 18 Aralik'a sayilir.
"""
import sqlite3

import pytest

from core import oturum_makinesi as om
from core.gun import mantiksal_gun_araligi
from database.db import Database
from database.migrations import GOCLER, migrate, sema_surumu
from services.mola_siniflama import aralik_ozeti
from tests.test_cekirdek_tur3 import _Ortam, _t

DUN, BUGUN = "2026-12-18", "2026-12-19"


def _ozet(o, gun):
    return aralik_ozeti(o.db.conn, *mantiksal_gun_araligi(gun, o.s.settings))


def _calis(o, dk):
    ot = o.baslat()
    o.bekle(dk * 60)
    return ot


def test_gun_sinirini_asan_molanin_iadesi_dusumle_ayni_gune_sayilir(tmp_path):
    o = _Ortam(tmp_path / "a.db", an=_t(19, 1, 50))
    _calis(o, 120)                                            # 01:50-03:50 (dunun calismasi), 20 dk mola hakki
    o.ui(o.m.mola_kullan())                                   # 03:50: 20 dk dusulur
    assert o.m.durum.mod == om.MOLA
    o.bekle(15 * 60)                                          # 04:05: gun basi gecti, 5 dk erken donus
    o.ui(o.m.devam())
    assert o.s.breaks.balance(0) == 5 * 60                    # bakiye: iade yazildi
    dun, bugun = _ozet(o, DUN), _ozet(o, BUGUN)
    assert dun.kullanilan == 15 * 60                          # dusum - iade ayni gunde (eskiden 20 dk, iade kayip)
    assert dun.kazanilan == 20 * 60
    assert bugun.kullanilan == 0


def test_dun_silinen_oturumun_odul_iptali_dunun_kazancindan_duser(tmp_path):
    o = _Ortam(tmp_path / "b.db", an=_t(18, 15))
    dunku = _calis(o, 60)
    o.ui(o.m.durdur())
    o.clock.set_fake(_t(19, 10))
    o.yeniden_ac()                                            # ertesi gun uygulama yeniden acildi
    bugunku = _calis(o, 60)
    o.ui(o.m.durdur())
    assert _ozet(o, DUN).kazanilan == 600 and _ozet(o, BUGUN).kazanilan == 600
    o.s.daily_log.delete_work_session(dunku["id"])
    assert o.s.breaks.balance(0) == 600                       # dunku odul bakiyeden geri alindi
    assert _ozet(o, DUN).kazanilan == 0                       # eskiden 10 dk kalirdi
    assert _ozet(o, BUGUN).kazanilan == 600                   # eskiden bugunun kazancindan dusulurdu (0)
    assert o.s.work.sessions.get(bugunku["id"]) is not None


def test_gece_yarisini_kesintisiz_asan_oturumun_odulu_oturumun_gunune_sayilir(tmp_path):
    o = _Ortam(tmp_path / "c.db", an=_t(19, 3))
    ot = _calis(o, 120)                                       # 03:00-05:00 kesintisiz: oturum 18 Aralik'a sayilir
    o.ui(o.m.durdur())
    assert o.s.work.sessions.get(ot["id"])["net_seconds"] == 7200
    assert _ozet(o, DUN).kazanilan == 20 * 60                 # odul 05:00'te yazildi ama oturumun gunu
    assert _ozet(o, BUGUN).kazanilan == 0


def test_koc_gun_ozeti_molayi_iadeyle_gunluk_ile_ayni_sayar(tmp_path):
    from core.durum_api import DurumAPI
    o = _Ortam(tmp_path / "d.db", an=_t(19, 10))
    _calis(o, 60)
    o.ui(o.m.mola_kullan())                                   # 10 dk dusulur
    o.bekle(2 * 60)
    o.ui(o.m.devam())                                         # 8 dk iade
    detay = DurumAPI(o.s).izinli([]).gun_ozeti_detay(BUGUN)
    assert detay["mola"]["adet"] == 1
    assert detay["mola"]["dk"] == 2 == _ozet(o, BUGUN).kullanilan // 60
    assert o.s.daily_log._break_stats_for_day(BUGUN)[1] == 2 * 60      # Gunluk sayfasiyla ayni


def test_kaynak_ani_olmayan_eski_hareketler_yazildiklari_gune_sayilir(tmp_path):
    o = _Ortam(tmp_path / "e.db", an=_t(19, 10))
    o.db.conn.execute("INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES "
                      "(0, ?, 600, 'work'), (0, ?, -300, 'planned_break')", (_t(19, 3).isoformat(), _t(19, 9).isoformat()))
    assert _ozet(o, DUN).kazanilan == 600 and _ozet(o, BUGUN).kullanilan == 300


def test_surum_5_goci_eski_tabloya_kaynak_kolonu_ve_gun_indeksi_ekler(tmp_path):
    yol = tmp_path / "eski.db"
    c = sqlite3.connect(str(yol))
    c.execute("CREATE TABLE break_movements (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL, "
              "ts TEXT NOT NULL, amount_seconds INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL, ref_id TEXT)")
    c.execute("INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (0, '2026-12-19T10:00:00+03:00', "
              "60, 'work')")
    c.execute("PRAGMA user_version = 4")
    c.commit()
    c.close()
    db = Database(str(yol))
    assert migrate(db) == GOCLER[-1][0] == 5 == sema_surumu(db)
    kolonlar = [r[1] for r in db.conn.execute("PRAGMA table_info(break_movements)")]
    assert kolonlar[-1] == "kaynak_ts"
    plan = " ".join(str(r[-1]) for r in db.conn.execute(
        "EXPLAIN QUERY PLAN SELECT amount_seconds FROM break_movements WHERE COALESCE(kaynak_ts, ts) >= ? "
        "AND COALESCE(kaynak_ts, ts) < ?", ("a", "b")))
    assert "idx_break_movements_gun" in plan
    assert db.conn.execute("SELECT COUNT(*) FROM break_movements").fetchone()[0] == 1
    db.close()


def test_el_yapimi_tabloda_kaynak_kolonu_yoksa_hareket_yine_yazilir(tmp_path):
    from database.repositories import BreaksRepo

    class _Db:
        conn = sqlite3.connect(":memory:")

    _Db.conn.execute("CREATE TABLE break_movements (id INTEGER PRIMARY KEY, course_id INTEGER, ts TEXT, "
                     "amount_seconds INTEGER, reason TEXT, ref_id TEXT)")
    BreaksRepo(_Db).add(0, "2026-12-19T10:00:00+03:00", 60, "work", "oturum:1", kaynak_ts="2026-12-18T23:00:00+03:00")
    assert _Db.conn.execute("SELECT amount_seconds, ref_id FROM break_movements").fetchall() == [(60, "oturum:1")]


@pytest.mark.parametrize("gecerli", [False, True])
def test_yoksay_ve_geri_alma_duzeltmesi_oturumun_gunune_yazilir(tmp_path, gecerli):
    o = _Ortam(tmp_path / "f.db", an=_t(18, 15))
    ot = _calis(o, 60)
    o.ui(o.m.durdur())
    o.clock.set_fake(_t(19, 10))
    o.s.breaks.oturum_odulunu_ayarla(ot["id"], False)
    if gecerli:
        o.s.breaks.oturum_odulunu_ayarla(ot["id"], True)
    assert _ozet(o, DUN).kazanilan == (600 if gecerli else 0)
    assert _ozet(o, BUGUN) == aralik_ozeti(o.db.conn, "x", "x")   # bugun hicbir sey yok


def test_telefondan_ertesi_gun_gelen_mola_telefondaki_oturumun_gunune_sayilir(tmp_path):
    from core.durum_api import DurumAPI
    o = _Ortam(tmp_path / "g.db", an=_t(19, 10))
    api = DurumAPI(o.s).izinli({"oturum_yazma"})
    uuid = "0123abcd-0000-4000-8000-000000000001"
    assert api.dis_mola_dus(uuid, 1200, _t(18, 15).isoformat(), _t(18, 16).isoformat(), 1800) == 1200
    assert _ozet(o, DUN).kullanilan == 1200 and _ozet(o, BUGUN).kullanilan == 0


def test_gunu_sifirla_silinen_calisan_oturumun_bellek_izlerini_atar(tmp_path):
    o = _Ortam(tmp_path / "h.db", an=_t(19, 10))
    ot = o.baslat()
    o.bekle(95)                                               # kesirli odul tasimasi olusur
    o.ui(o.m.duraklat())
    o.ui(o.m.devam())
    o.bekle(30)
    assert ot["id"] in o.s.work._canli
    silinen = o.srv.bugunu_sil(BUGUN)
    o.ui(o.m.gun_sifirlandi(silinen))
    assert ot["id"] in silinen
    assert ot["id"] not in o.s.work._canli and ot["id"] not in o.s.work._odul_artigi
    assert ot["id"] not in o.s.work._acilis_m


def test_ihtiyac_molasi_sayisi_ve_toplami_ayni_araligi_kullanir(tmp_path):
    """Saat ilerideyken yazilmis (ileri tarihli) ihtiyac molasi hem hakkin sayiminda hem bugunku toplamda gorunur."""
    o = _Ortam(tmp_path / "i.db", an=_t(19, 10))
    br = o.s.breaks
    br.log_need_break(o.cid, 300)
    o.db.conn.execute("INSERT INTO need_breaks(course_id, ts, used_seconds, overdue_seconds) VALUES (?,?,?,?)",
                      (o.cid, _t(21, 10).isoformat(), 120, 30))
    o.db.conn.commit()
    assert br.need_break_count_today() == 2
    assert br.need_break_total_today() == 450 == br.need_break_total_today(o.cid)
