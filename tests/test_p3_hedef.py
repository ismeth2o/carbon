"""P3: uyarlanir (gercekci) hedef, cekirdek hedef, seri/dondurma, hedefi kucult, kilit ve borcun etkin hedefe baglanmasi,
hedef.mod='plan' ile eski davranis (sahte saat + gecici DB; derslik.db'ye dokunmaz)."""
import os
import re
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QLabel

from services.debt_service import DebtService
from services.hedef_servisi import HedefServisi, etkin_hedef_hesapla, payla, yuvarla
from tests.test_program_sayfasi import BUGUN, FIZ, MAT, _Gecici, _ortam, _sayfa, app   # noqa: F401  (BUGUN = Pazartesi)


@pytest.fixture
def hedef_plan_modu(monkeypatch):
    """Eski testleri korur: varsayilan hedef.mod'u 'plan' yapar (SettingsManager DEFAULTS + ayarsiz servis varsayilani)."""
    import services.hedef_servisi as h
    import settings.manager as m
    monkeypatch.setitem(m.DEFAULTS, "hedef.mod", "plan")
    monkeypatch.setattr(h, "VARSAYILAN_MOD", "plan")
    yield


class _Ayar:
    def __init__(self, **kw):
        self.d = {"general.day_start_hour": 4, "work.daily_goal_minutes": 240, "work.carry_over_enabled": True}
        self.d.update(kw)

    def get(self, k, v=None):
        return self.d.get(k, v)


class _Saat:
    def now_iso(self):
        return "2026-11-09T09:00:00+03:00"


PLAN_505 = {(0, MAT): 300, (0, FIZ): 205}            # Pazartesi plani 505 dk
GECMIS_171 = [120, 150, 171, 190, 200, 0, 0]          # BUGUN-1 .. BUGUN-7: aktif medyan 171


def _cal(s, cid, gun, dk, saat="10:00"):
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (cid, f"{gun.isoformat()}T{saat}:00+03:00", int(dk * 60)))
    s.db.conn.commit()


def _kur(plan=PLAN_505, gecmis=GECMIS_171, bugun=BUGUN, **ayar):
    s = _ortam(plan=plan, bugun=bugun)
    s.ayar = _Ayar(**ayar)
    for i, dk in enumerate(gecmis or []):
        if dk:
            _cal(s, MAT, bugun - timedelta(days=i + 1), dk)
    s.hs = HedefServisi(s.db, s.ayar, program=s.prg, bugun_fonksiyonu=s.saat)
    s.prg.hedef = s.hs
    return s


def _borclu(s):
    s.db.conn.execute("CREATE TABLE IF NOT EXISTS debts (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER, amount REAL, "
                      "reason TEXT, created_at TEXT)")
    s.db.conn.commit()
    s.borc = DebtService(s.db, s.ayar, _Saat(), program=s.prg, bugun_fonksiyonu=s.saat)
    s.prg.borc_saglayici = s.borc.etkin_borc_gunu
    return s


def _satir_sayisi(s, tablo):
    return s.db.conn.execute(f"SELECT COUNT(*) FROM {tablo}").fetchone()[0]


# ----------------------------------------------------------------------------- saf hesap
def test_medyan_carpan_ve_yuvarlama():
    h = etkin_hedef_hesapla([120, 150, 171, 190, 200], 505)
    assert h["medyan_dk"] == 171 and h["etkin_dk"] == 190 and h["yeterli_veri"]      # 171 x 1.1 = 188 -> 190
    assert yuvarla(188.1) == 190 and yuvarla(187.4) == 185


def test_aktif_olmayan_gunler_medyana_girmez():
    h = etkin_hedef_hesapla([0, 0, 0, 2, 120, 150, 171, 190, 200], 505)              # 0 ve <5 dk gunler sayilmaz
    assert h["aktif_gun"] == 5 and h["medyan_dk"] == 171 and h["etkin_dk"] == 190


def test_az_veride_plan_kesri():
    h = etkin_hedef_hesapla([100, 120, 140, 160], 505)                                # 4 aktif gun < 5
    assert not h["yeterli_veri"] and h["etkin_dk"] == 200                             # 505 x 0.4 = 202 -> 200
    assert etkin_hedef_hesapla([], 420)["etkin_dk"] == 170                            # 168 -> 170


def test_kademeli_artis_en_fazla_yuzde10_dusus_en_fazla_yuzde15():
    assert etkin_hedef_hesapla([300] * 7, 505, onceki_dk=150)["etkin_dk"] == 165
    assert etkin_hedef_hesapla([300] * 7, 505, onceki_dk=150)["kademeli_sinir"] is True
    assert etkin_hedef_hesapla([50] * 7, 505, onceki_dk=150)["etkin_dk"] == 130       # dusus %15 ile sinirli (PM karari): 150 x 0.85 = 127.5 -> 130; eskiden 55 (sinirsiz)


def test_alt_sinir_cekirdek_ust_sinir_plan():
    assert etkin_hedef_hesapla([10] * 7, 505)["etkin_dk"] == 30
    assert etkin_hedef_hesapla([10] * 7, 505, cekirdek_dk=45)["etkin_dk"] == 45
    assert etkin_hedef_hesapla([300] * 7, 100)["etkin_dk"] == 100
    assert etkin_hedef_hesapla([300] * 7, 0)["etkin_dk"] == 0                          # hic hedef yoksa 0


def test_payla_toplami_korur():
    assert payla(190, {MAT: 300, FIZ: 205}) == {MAT: 113, FIZ: 77}
    p = payla(97, {1: 1, 2: 1, 3: 1})
    assert sum(p.values()) == 97 and sorted(p.values()) == [32, 32, 33]


# ----------------------------------------------------------------------------- servis: etkin hedef
def test_servis_14_gunluk_pencere_bugunu_ve_eski_gunleri_saymaz():
    s = _kur()
    _cal(s, MAT, BUGUN, 400)                                                          # bugun pencere disi
    _cal(s, MAT, BUGUN - timedelta(days=15), 999)                                     # 15 gun once pencere disi
    _cal(s, MAT, BUGUN - timedelta(days=1), 0.5, "03:30")                             # 03:30 -> 2 gun onceye sayilir (gece)
    h = s.hs.hesapla(BUGUN)
    assert h["aktif_gun"] == 5 and h["medyan_dk"] == 171 and h["etkin_dk"] == 190 and h["plan_dk"] == 505


def test_gunluk_hedef_idempotent_gun_icinde_ziplamaz():
    s = _kur()
    assert s.hs.etkin_hedef(BUGUN) == 190
    _cal(s, MAT, BUGUN - timedelta(days=6), 400)
    _cal(s, MAT, BUGUN - timedelta(days=7), 400)                                      # veri degisti
    assert s.hs.hesapla(BUGUN)["etkin_dk"] != 190
    assert s.hs.etkin_hedef(BUGUN) == 190 and _satir_sayisi(s, "hedef_gecmisi") == 1
    r = s.db.conn.execute("SELECT tarih, etkin_dk, plan_dk, kucultuldu_dk FROM hedef_gecmisi").fetchone()
    assert tuple(r) == ("2026-11-09", 190, 505, None)


def test_geriye_donuk_hedef_gecmisi_yazilmaz_bosluk_doldurulur():
    s = _kur()
    s.hs.etkin_hedef(BUGUN - timedelta(days=3))                                       # baslangictan once: yazilmaz
    assert _satir_sayisi(s, "hedef_gecmisi") == 0
    s.hs.etkin_hedef(BUGUN)                                                           # baslangic = BUGUN
    s.hs.etkin_hedef(BUGUN + timedelta(days=1))                                       # gelecek: yazilmaz
    assert _satir_sayisi(s, "hedef_gecmisi") == 1
    s.saat.d = BUGUN + timedelta(days=3)
    s.hs.etkin_hedef(BUGUN + timedelta(days=1))                                       # baslangic sonrasi bosluk: yazilir
    assert _satir_sayisi(s, "hedef_gecmisi") == 2


def test_kademeli_artis_onceki_gun_kaydindan():
    s = _kur()
    s.db.conn.execute("CREATE TABLE IF NOT EXISTS hedef_gecmisi(tarih TEXT PRIMARY KEY, etkin_dk INTEGER NOT NULL, "
                      "plan_dk INTEGER NOT NULL DEFAULT 0, kucultuldu_dk INTEGER NULL) WITHOUT ROWID")
    s.db.conn.execute("INSERT INTO hedef_gecmisi VALUES ('2026-11-08', 100, 240, NULL)")
    s.db.conn.commit()
    assert s.hs.etkin_hedef(BUGUN) == 110                                             # 190 yerine en fazla +%10


def test_plan_payi_dagitimi_ve_plani_asmaz():
    s = _kur()
    assert s.hs.ders_hedefleri(BUGUN) == {MAT: 113, FIZ: 77}
    s2 = _kur(plan={(0, MAT): 60, (0, FIZ): 30})                                      # plan 90 < 190: plan aynen
    assert s2.hs.ders_hedefleri(BUGUN) == {MAT: 60, FIZ: 30} and s2.hs.etkin_hedef(BUGUN) == 90


def test_plansiz_gunde_ust_sinir_genel_hedef():
    s = _kur(plan=None, **{"work.daily_goal_minutes": 150})
    assert s.hs.etkin_hedef(BUGUN) == 150 and s.hs.ders_hedefleri(BUGUN) == {}


def test_ayarlar_cekirdek_ve_carpan():
    s = _kur(**{"hedef.carpan": 1.3, "hedef.cekirdek_dk": 20})
    assert s.hs.hesapla(BUGUN)["etkin_dk"] == 220 and s.hs.cekirdek_dk() == 20       # 171 x 1.3 = 222 -> 220


# ----------------------------------------------------------------------------- hedefi kucult
def test_hedefi_kucult_yalniz_kucultur_cekirdegin_altina_inmez():
    s = _kur()
    assert s.hs.hedefi_kucult(BUGUN, 60) == 60 and s.hs.etkin_hedef(BUGUN) == 60
    assert s.hs.hedefi_kucult(BUGUN, 120) == 60                                       # buyutmez
    assert s.hs.hedefi_kucult(BUGUN, 5) == 30                                         # en az cekirdek
    r = s.db.conn.execute("SELECT etkin_dk, kucultuldu_dk FROM hedef_gecmisi").fetchone()
    assert tuple(r) == (190, 30)                                                       # onerilen deger korunur
    with pytest.raises(ValueError):
        s.hs.hedefi_kucult(BUGUN - timedelta(days=1), 40)
    assert s.hs.ders_hedefleri(BUGUN) == {MAT: 18, FIZ: 12}


def test_kucultulen_gun_yarina_kademeli_tabani_dusurmez():
    s = _kur()
    s.hs.hedefi_kucult(BUGUN, 30)
    s.saat.d = BUGUN + timedelta(days=1)
    assert s.hs._onceki_etkin(BUGUN + timedelta(days=1)) == 190


# ----------------------------------------------------------------------------- cekirdek / seri / dondurma
SERI_BUGUN = date(2026, 11, 26)                     # Persembe


def _seri_ortam(gunler, bugun=SERI_BUGUN):
    s = _kur(plan=None, gecmis=None, bugun=bugun)
    for g, dk in gunler.items():
        _cal(s, MAT, g, dk)
    return s


def test_cekirdek_tuttu():
    s = _seri_ortam({SERI_BUGUN: 29})
    assert s.hs.cekirdek_tuttu(SERI_BUGUN) is False
    _cal(s, MAT, SERI_BUGUN, 1)
    assert s.hs.cekirdek_tuttu(SERI_BUGUN) is True


def test_seri_haftada_bir_dondurma_tek_bos_gun_sifirlamaz():
    g = lambda gun: date(2026, 11, gun)
    s = _seri_ortam({g(17): 40, g(19): 35, g(21): 30, g(22): 31, g(24): 45, g(25): 50, g(26): 10})
    # 18 (hafta 47) dondurulur; 20 ayni haftada ikinci bos gun -> seri sifirlanir; 23 (hafta 48) dondurulur
    o = s.hs.seri_ozeti(SERI_BUGUN)
    assert o["seri"] == 4 and o["bugun_tuttu"] is False                               # 21, 22, (23), 24, 25
    assert o["dondurma_kullanildi"] is True and o["dondurma_tarihi"] == "2026-11-23"
    assert o["dondurma_hakki_var"] is False                                           # bu haftanin hakki kullanildi
    _cal(s, MAT, SERI_BUGUN, 25)
    assert s.hs.seri(SERI_BUGUN) == 5


def test_iki_bos_gun_seriyi_sifirlar_bugun_bitmeden_seri_bozulmaz():
    g = lambda gun: date(2026, 11, gun)
    s = _seri_ortam({g(22): 40, g(23): 40})
    assert s.hs.seri(SERI_BUGUN) == 0                                                 # 24 ve 25 bos
    s2 = _seri_ortam({g(23): 40, g(24): 40, g(25): 40})
    assert s2.hs.seri(SERI_BUGUN) == 3 and s2.hs.seri_ozeti(SERI_BUGUN)["dondurma_kullanildi"] is False
    assert s2.hs.seri_ozeti(SERI_BUGUN)["dondurma_hakki_var"] is True


def test_seri_kaydi_yalniz_baslangictan_sonra_yazilir():
    g = lambda gun: date(2026, 11, gun)
    s = _seri_ortam({g(21): 30, g(22): 31, g(24): 45, g(25): 50})
    s.hs.seri_ozeti(SERI_BUGUN)
    assert _satir_sayisi(s, "seri_kaydi") == 0                                        # ozellik henuz baslamadi
    s.db.conn.execute("INSERT INTO hedef_gecmisi VALUES ('2026-11-22', 100, 240, NULL)")      # baslangic = 22 Kas
    s.db.conn.commit()
    s.hs.seri_ozeti(SERI_BUGUN)
    satirlar = [tuple(r) for r in s.db.conn.execute("SELECT * FROM seri_kaydi ORDER BY tarih")]
    assert satirlar == [("2026-11-22", 1, 0), ("2026-11-23", 0, 1), ("2026-11-24", 1, 0), ("2026-11-25", 1, 0)]
    s.hs.seri_ozeti(SERI_BUGUN)
    assert _satir_sayisi(s, "seri_kaydi") == 4                                        # idempotent


# ----------------------------------------------------------------------------- kilit etkin hedefle
def test_orta_kilit_etkin_hedefle_acilir_plan_modunda_kilitli():
    s = _kur()
    _cal(s, MAT, BUGUN, 113)
    _cal(s, FIZ, BUGUN, 77)
    o = s.prg.kilit_ozeti(BUGUN, "orta")
    assert o["kilitli"] is False and o["mod"] == "uyarlanir" and o["etkin_dk"] == 190 and o["plan_dk"] == 505
    assert o["sebep"] == "Bugünkü hedef tamamlandı."
    s.ayar.d["hedef.mod"] = "plan"
    o2 = s.prg.kilit_ozeti(BUGUN, "orta")
    assert o2["kilitli"] is True and o2["mod"] == "plan" and o2["kalan_sn"] == (505 - 190) * 60
    assert o2["sebep"] == "Program bitince açılır."


def test_yuksek_kilit_etkin_x12_arti_borc():
    s = _kur()
    _cal(s, MAT, BUGUN, 113)
    _cal(s, FIZ, BUGUN, 77)
    o = s.prg.kilit_ozeti(BUGUN, "siki")
    assert o["kilitli"] is True and o["kalan_sn"] == (8136 - 6780) + (5544 - 4620)  # ceil(dk*60*1.2) - yapilan
    ilr = s.prg.ilerleme(BUGUN)
    assert [(x["ders_id"], x["hedef_dk"], x["plan_dk"]) for x in ilr["dersler"]] == [(MAT, 113, 300), (FIZ, 77, 205)]


def test_kucultulen_hedef_kilidi_acar():
    s = _kur()
    _cal(s, MAT, BUGUN, 40)
    _cal(s, FIZ, BUGUN, 30)
    assert s.prg.kilit_ozeti(BUGUN, "orta")["kilitli"] is True
    s.hs.hedefi_kucult(BUGUN, 60)                                                    # MAT 36, FIZ 24
    assert s.prg.kilit_ozeti(BUGUN, "orta")["kilitli"] is False


# ----------------------------------------------------------------------------- borc etkin hedefle
def test_borc_etkin_hedefe_gore_ve_tavan_60():
    s = _borclu(_kur())
    s.borc.carry_over_missing()                                                      # baslangic: BUGUN (hedef + borc)
    _cal(s, MAT, BUGUN, 100)
    _cal(s, FIZ, BUGUN, 77)
    s.saat.d = BUGUN + timedelta(days=1)
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(BUGUN + timedelta(days=1)) == {MAT: 463, FIZ: 317}       # toplam 190-177=13 dk, plan payiyla
    s2 = _borclu(_kur())
    s2.borc.carry_over_missing()
    s2.saat.d = BUGUN + timedelta(days=1)
    s2.borc.carry_over_missing()                                                     # hic calisilmadi: 190 dk eksik
    b = s2.borc.borc_gunu(BUGUN + timedelta(days=1))
    assert sum(b.values()) <= 3600 and set(b) == {MAT, FIZ}                           # varsayilan tavan 60 dk


def test_yuksek_seviyede_borc_ders_bazli():
    s = _borclu(_kur())
    s.prg.seviye_saglayici = lambda: "siki"
    s.borc.carry_over_missing()
    _cal(s, MAT, BUGUN, 100)
    _cal(s, FIZ, BUGUN, 90)                                                          # toplam tamam ama MAT 13 dk eksik
    s.saat.d = BUGUN + timedelta(days=1)
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(BUGUN + timedelta(days=1)) == {MAT: 13 * 60}


def test_orta_toplam_tamamsa_borc_yok_fazla_ders_acigi_kapatir():
    s = _borclu(_kur())
    s.borc.carry_over_missing()
    _cal(s, MAT, BUGUN, 190)
    s.saat.d = BUGUN + timedelta(days=1)
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(BUGUN + timedelta(days=1)) == {}


def test_orta_toplam_bazli_yuksek_ders_bazli_kilit():
    from services.program_servisi import SEBEP_DERS_BAZLI
    s = _kur()
    _cal(s, MAT, BUGUN, 190)                                                         # FIZ hic yok, toplam 190
    assert s.prg.kilit_ozeti(BUGUN, "orta")["kilitli"] is False
    assert s.prg.kilit_ozeti(BUGUN, "hafif")["uyari"] is False
    ilr = s.prg.ilerleme(BUGUN)
    assert ilr["tamam"] and ilr["yuzde"] == 100 and ilr["kalan_sn"] == 0
    o = s.prg.kilit_ozeti(BUGUN, "siki")
    assert o["kilitli"] is True and o["sebep"] == SEBEP_DERS_BAZLI and o["kalan_sn"] == 5544     # FIZ 77 x 1.2
    s2 = _kur()
    _cal(s2, MAT, BUGUN, 150)
    o2 = s2.prg.kilit_ozeti(BUGUN, "orta")
    assert o2["kilitli"] and o2["kalan_sn"] == 40 * 60 and o2["sebep"] == "Bugünkü hedefin toplamı bitince açılır."
    s2.ayar.d["hedef.mod"] = "plan"                                                 # plan modu: ders bazli, eski
    assert s2.prg.kilit_ozeti(BUGUN, "orta")["kalan_sn"] == (505 - 150) * 60


def test_yoksay_oturumlar_hedef_seri_kilit_ve_borcta_sayilmaz():
    s = _kur()
    s.db.conn.execute("CREATE TABLE oturum_meta(session_id INTEGER PRIMARY KEY, yoksay INTEGER DEFAULT 0)")
    _cal(s, MAT, BUGUN - timedelta(days=6), 400)                                     # 6 aktif gun -> medyan degisir
    sid = s.db.conn.execute("SELECT MAX(id) FROM work_sessions").fetchone()[0]
    s.db.conn.execute("INSERT INTO oturum_meta(session_id, yoksay) VALUES (?, 1)", (sid,))
    s.db.conn.commit()
    assert s.hs.hesapla(BUGUN)["medyan_dk"] == 171                                  # yoksay oturumu sayilmadi
    from services.program_servisi import ProgramServisi, _mantiksal_okuyucu
    oku = _mantiksal_okuyucu(s.db, lambda: 4)
    _cal(s, MAT, BUGUN, 50)
    sid2 = s.db.conn.execute("SELECT MAX(id) FROM work_sessions").fetchone()[0]
    s.db.conn.execute("INSERT INTO oturum_meta(session_id, yoksay) VALUES (?, 1)", (sid2,))
    _cal(s, MAT, BUGUN, 35)
    s.db.conn.commit()
    assert oku(BUGUN.isoformat()) == {MAT: 35 * 60}                                  # kilit/borc okuyucusu
    assert s.hs.yapilan_dk(BUGUN) == 35 and s.hs.cekirdek_tuttu(BUGUN)
    s.db.conn.execute("DROP TABLE oturum_meta")
    assert oku(BUGUN.isoformat()) == {MAT: 85 * 60}                                  # tablo yoksa hepsi sayilir


def test_borc_baslangictan_onceki_gunler_ve_eski_satirlar_uygulanmaz():
    s = _borclu(_kur(bugun=BUGUN + timedelta(days=2)))                               # Carsamba ilk calisma
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (?, 14400, 'deficit:2026-11-10', 'x')", (MAT,))
    s.db.conn.commit()                                                                # plana gore yazilmis eski borc
    s.borc.carry_over_missing()
    assert s.borc.etkin_borc_gunu(BUGUN + timedelta(days=2)) == {}
    assert s.borc.eksik_hesapla(BUGUN) == {}                                          # baslangictan once: borc yok
    s.ayar.d["hedef.mod"] = "plan"
    assert s.borc.etkin_borc_gunu(BUGUN + timedelta(days=2)) == {None: 14400}        # plan modu: eski davranis (Car plansiz)


def test_plansiz_gun_borcu_etkin_hedefe_gore():
    s = _borclu(_kur(plan=None, **{"work.daily_goal_minutes": 420}))
    s.borc.carry_over_missing()
    assert s.hs.etkin_hedef(BUGUN) == 190
    _cal(s, MAT, BUGUN, 170)
    s.saat.d = BUGUN + timedelta(days=1)
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(BUGUN + timedelta(days=1)) == {None: 20 * 60}


def test_plan_modu_borc_eski_davranis_birebir():
    s = _borclu(_kur(**{"hedef.mod": "plan", "work.debt_max_minutes": 240}))
    s.borc.carry_over_missing()
    _cal(s, MAT, BUGUN, 100)
    s.saat.d = BUGUN + timedelta(days=1)
    s.borc.carry_over_missing()
    eski = _borclu(_kur(**{"work.debt_max_minutes": 240}))
    eski.prg.hedef = None                                                             # hedef servisi hic yok = eski kod yolu
    eski.borc.carry_over_missing()
    _cal(eski, MAT, BUGUN, 100)
    eski.saat.d = BUGUN + timedelta(days=1)
    eski.borc.carry_over_missing()
    assert s.borc.borc_gunu(BUGUN + timedelta(days=1)) == eski.borc.borc_gunu(BUGUN + timedelta(days=1))
    assert s.prg.ilerleme(BUGUN + timedelta(days=1))["mod"] == "plan"


def test_plan_modu_ilerleme_eski_ile_ayni():
    s = _kur(**{"hedef.mod": "plan"})
    _cal(s, MAT, BUGUN, 50)
    a = s.prg.ilerleme(BUGUN)
    s.prg.hedef = None
    b = s.prg.ilerleme(BUGUN)
    assert a == b


def test_hedef_servisi_hata_verirse_plan_kullanilir():
    s = _kur()
    s.hs.ders_hedefleri = lambda *a, **k: 1 / 0
    assert s.prg.ilerleme(BUGUN)["etkin_dk"] == 505 and s.prg.ilerleme(BUGUN)["mod"] == "plan"


# ----------------------------------------------------------------------------- ayarlar / sema
def test_varsayilan_ayarlar_ve_kayitli_deger_korunur(tmp_path):
    from database.db import Database
    from database.migrations import migrate
    from settings.manager import DEFAULTS, SettingsManager
    assert DEFAULTS["hedef.mod"] == "uyarlanir" and DEFAULTS["hedef.cekirdek_dk"] == 30 and DEFAULTS["hedef.carpan"] == 1.1
    assert DEFAULTS["work.debt_max_minutes"] == 60
    db = Database(str(tmp_path / "a.db"))
    migrate(db)
    SettingsManager(db).set("work.debt_max_minutes", 240)
    assert SettingsManager(db).get("work.debt_max_minutes") == 240                    # kullanicinin kayitli degeri
    tablolar = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"seri_kaydi", "hedef_gecmisi"} <= tablolar
    db.close()


def test_servislerden_hedef_baglanir_ve_varsayilan_uyarlanir(tmp_path):
    from core.clock import Clock
    from database.db import Database
    from database.migrations import migrate
    from datetime import datetime, timezone
    from services.container import ServiceContainer
    from services.program_servisi import ProgramServisi
    db = Database(str(tmp_path / "b.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, c)
    prg = ProgramServisi.servislerden(s)
    assert prg.hedef is not None and prg.uyarlanir_mi() and prg.hedef.bugun() == date(2026, 12, 1)
    assert db.conn.execute("SELECT tarih FROM hedef_gecmisi").fetchall()[0][0] == "2026-12-01"   # acilista sabitlendi
    db.close()


def test_plan_modu_fixture(hedef_plan_modu, tmp_path):
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    from services.program_servisi import ProgramServisi
    db = Database(str(tmp_path / "c.db"))
    migrate(db)
    assert ProgramServisi.servislerden(ServiceContainer(db)).uyarlanir_mi() is False
    db.close()


# ----------------------------------------------------------------------------- arayuz
def _buyuk_harf_yok(metinler):
    return not any(re.search(r"\b[A-ZÇĞİÖŞÜ]{3,}\b", m) for m in metinler if m)


def test_hedef_seridi_bileseni():
    from ui.pages.ana.hedef_seridi import HedefSeridi
    s = _kur()
    _cal(s, MAT, BUGUN, 40)
    w = HedefSeridi(s.hs)
    w.resize(600, 80)
    w.show()
    app.processEvents()
    assert w.lbl_baslik.text() == "Bugünkü hedef: 190 dk"
    assert w.lbl_plan.text() == "Plan: 505 dk" and w.lbl_plan.isVisible()
    assert w.lbl_sayi.text() == "40 / 190 dk"
    assert abs(w.cubuk.cekirdek_orani() - 30 / 190) < 1e-9 and abs(w.cubuk.oran() - 40 / 190) < 1e-9
    assert "Çekirdek 30 dk tamam" in w.lbl_alt.text()
    assert w.btn_kucult.isVisible()
    metinler = [l.text() for l in w.findChildren(QLabel)] + [w.btn_kucult.text()]
    assert _buyuk_harf_yok(metinler)
    assert w.hedefi_kucult(60) == 60 and w.lbl_baslik.text() == "Bugünkü hedef: 60 dk"
    w.close()


def test_hedef_seridi_seri_rozeti_ve_dondurma():
    from ui.pages.ana.hedef_seridi import HedefSeridi
    g = lambda gun: date(2026, 11, gun)
    s = _seri_ortam({g(21): 30, g(22): 31, g(24): 45, g(25): 50})
    w = HedefSeridi(s.hs)
    w.show()
    app.processEvents()
    assert w.lbl_seri.text() == "4 gün" and w.rozet.isVisible() and w.kar.isVisible()
    assert "dondurma" in w.rozet.toolTip()
    w.goster({**w.ozet, "seri": 0, "dondurma_kullanildi": False})
    assert not w.rozet.isVisible()
    w.goster({**w.ozet, "mod": "plan", "hedef_dk": 505, "kucultulebilir": False})
    assert w.lbl_baslik.text() == "Bugünkü hedef: 505 dk" and not w.lbl_plan.isVisible() and not w.btn_kucult.isVisible()
    w.close()


def test_hedef_seridi_harici_kucult_sinyali():
    from ui.pages.ana.hedef_seridi import HedefSeridi
    s = _kur()
    w = HedefSeridi(s.hs, kendi_kucult=False)
    gelen = []
    w.kucult_istendi.connect(gelen.append)
    w.btn_kucult.click()
    assert gelen == [190]


def test_program_sayfasi_etkin_hedef_ve_plan_birlikte():
    s = _kur()
    _cal(s, MAT, BUGUN, 40)
    p = _sayfa(s)
    assert p.lbl_hedef_plan.isVisible() and p.lbl_hedef_plan.text() == "Bugünkü hedef 190 dk · plan 505 dk"
    assert p.lbl_kilit_baslik.text() == "Mola kilitli"
    assert p.lbl_kilit_metin.text().startswith("Bugünkü hedefin toplamı bitince açılır. Kalan 2 sa 30 dk.")
    assert "plan 505 dk" in p.lbl_kilit_metin.text()
    metinler = [l.text() for l in p.bugun_karti.findChildren(QLabel)]
    assert any("40 / 113 dk · plan 300" in m for m in metinler)
    assert p.lbl_seviye_aciklama.text() == "Orta: Bugünkü hedefin toplamı bitince mola açılır."
    p.close()


def test_program_sayfasi_plan_modunda_eski_metinler():
    s = _kur(**{"hedef.mod": "plan"})
    p = _sayfa(s)
    assert not p.lbl_hedef_plan.isVisible()
    assert p.lbl_kilit_metin.text().startswith("Program bitince açılır.")
    p.close()


def test_mola_kilidi_kancasi_etkin_hedef_metni(monkeypatch):
    import ui.pages.program_mola_kilidi as K
    from PySide6.QtWidgets import QPushButton, QWidget
    mesajlar = []
    monkeypatch.setattr(K.mesaj_kutusu.QMessageBox, "information", staticmethod(lambda ust, b, m: mesajlar.append((b, m))))
    s = _kur()
    a = QWidget()
    a.services, a.btn_mola, a._program_servisi = s, QPushButton("Mola"), s.prg
    assert K.mola_kilitli_kontrol(a, _Gecici()) is True
    assert mesajlar[0][0] == "Mola kilitli"
    assert "Bugünkü hedefin toplamı bitince açılır. Kalan 3 sa 10 dk." in mesajlar[0][1]
    assert "Bugünkü hedef 190 dk · plan 505 dk." in mesajlar[0][1]
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is False and "Bugünkü hedef" in a.btn_mola.toolTip()
