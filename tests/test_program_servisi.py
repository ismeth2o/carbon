"""Program veri katmani birim testleri (gercek SQLite + mevcut StatsService ile)."""
import math
import sqlite3
from datetime import date, timedelta

import pytest

from services.program_servisi import (
    YUKSEK_EK_ORAN, seviye_kilit_hesapla, dusuruyor_mu, IPTAL_SEBEPLERI, ISARET_DERS_ID, ProgramServisi, etkin_plan_hesapla, ilerleme_hesapla,
    mola_kilitli_mi_hesapla, pazartesi_bul, plan_dogrula,
)
from services.stats_service import StatsService

PZT = date(2026, 11, 2)            # Pazartesi
MAT, FIZ, KIM = 1, 2, 3           # ders id'leri


# ----------------------------------------------------------------------------- yardimcilar
class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE courses(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL DEFAULT '#4F8EF7',
                             icon TEXT, is_archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '');
        CREATE TABLE work_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL, started_at TEXT NOT NULL,
                                   ended_at TEXT, net_seconds INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'completed', notes TEXT);
        INSERT INTO courses(name) VALUES ('Matematik'),('Fizik'),('K\u0130MYA');
        """)


class Ayar:
    def get(self, k, v=None):
        return "240" if k == "work.daily_goal_minutes" else v


class Ders:
    def __init__(self, db):
        self.db = db
        self.aktif_idleri = None

    def list_active(self):
        satirlar = self.db.conn.execute("SELECT id, name, color FROM courses ORDER BY id").fetchall()
        return [dict(r) for r in satirlar if self.aktif_idleri is None or r["id"] in self.aktif_idleri]


class Bugun:
    def __init__(self, d):
        self.d = d

    def __call__(self):
        return self.d


@pytest.fixture
def ortam():
    db = DB()
    stats = StatsService(db, None, Ayar(), None)
    ders = Ders(db)
    bugun = Bugun(PZT + timedelta(days=2))        # carsamba
    from services.program_servisi import _mantiksal_okuyucu         # uretimdeki gun toplami okuyucusu
    srv = ProgramServisi(db, calisma_okuyucu=_mantiksal_okuyucu(db, lambda: 4), ders_listesi=ders.list_active,
                         bugun_fonksiyonu=bugun)
    srv.db_, srv.ders_, srv.bugun_ = db, ders, bugun
    return srv


def calisma_ekle(srv, tarih, ders_id, saniye, saat="10:00:00"):
    srv.db_.conn.execute(
        "INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
        (ders_id, f"{tarih}T{saat}+03:00", f"{tarih}T{saat}+03:00", saniye))
    srv.db_.conn.commit()


def gun(hafta, i):                  # PZT'den 'hafta' hafta sonrasinin i. gunu
    return PZT + timedelta(weeks=hafta, days=i)


# ----------------------------------------------------------------------------- saf fonksiyonlar
def test_pazartesi_bul():
    assert pazartesi_bul("2026-11-08") == date(2026, 11, 2)      # Pazar -> onceki Pazartesi
    assert pazartesi_bul(date(2026, 11, 9)) == date(2026, 11, 9)
    assert pazartesi_bul("2026-11-15") == date(2026, 11, 9)


def test_saf_sablon_surum_secimi():
    satirlar = [(0, MAT, 60, "2026-11-02"), (0, MAT, 90, "2026-11-16"), (1, FIZ, 45, "2026-11-02")]
    assert etkin_plan_hesapla("2026-11-02", satirlar, []) == {MAT: 60}
    assert etkin_plan_hesapla("2026-11-09", satirlar, []) == {MAT: 60}           # yeni surumden onceki hafta (Pzt)
    assert etkin_plan_hesapla("2026-11-15", satirlar, []) == {}                  # Pazar: sablonda yok
    assert etkin_plan_hesapla("2026-11-16", satirlar, []) == {MAT: 90}           # yeni surumun ilk gunu
    assert etkin_plan_hesapla("2026-11-17", satirlar, []) == {}                  # yeni surumde Sali yok (eski surum KULLANILMAZ)
    assert etkin_plan_hesapla("2026-10-26", satirlar, []) == {}                  # ilk surumden once plan yok


def test_saf_istisna_tum_gunun_yerine_gecer():
    satirlar = [(0, MAT, 60, "2026-11-02"), (0, FIZ, 30, "2026-11-02")]
    ist = [("2026-11-02", KIM, 20, "x"), ("2026-11-02", MAT, 0, "x")]
    assert etkin_plan_hesapla("2026-11-02", satirlar, [(a, b, c) for a, b, c, _ in ist]) == {KIM: 20}
    assert etkin_plan_hesapla("2026-11-09", satirlar, [(a, b, c) for a, b, c, _ in ist]) == {MAT: 60, FIZ: 30}


def test_saf_bos_gun_isareti_ve_sifir_hedef():
    assert etkin_plan_hesapla("2026-11-02", [(0, MAT, 60, "2026-11-02")], [("2026-11-02", ISARET_DERS_ID, 0)]) == {}
    assert etkin_plan_hesapla("2026-11-02", [(0, ISARET_DERS_ID, 0, "2026-11-02")], []) == {}


def test_saf_gecersiz_ders_suzulur():
    assert etkin_plan_hesapla("2026-11-02", [(0, MAT, 60, "2026-11-02"), (0, 9, 30, "2026-11-02")], [], gecerli_dersler={MAT}) == {MAT: 60}


def test_saf_ilerleme_ders_basina_sinirli():
    r = ilerleme_hesapla({MAT: 60, FIZ: 30}, {MAT: 6000, FIZ: 600})       # Mat 100 dk (hedef 60), Fiz 10 dk
    assert r["sayilan_sn"] == 3600 + 600 and r["kalan_sn"] == 1200 and r["yuzde"] == round(4200 / 5400 * 100)
    assert r["tamam"] is False
    assert [d["tamam"] for d in r["dersler"]] == [True, False]


def test_saf_kilit_matrisi():
    bos = ilerleme_hesapla({}, {})
    assert mola_kilitli_mi_hesapla(bos) is False                                        # plan yok
    eksik = ilerleme_hesapla({MAT: 60}, {MAT: 3599})
    assert mola_kilitli_mi_hesapla(eksik) is True
    assert mola_kilitli_mi_hesapla(ilerleme_hesapla({MAT: 60}, {MAT: 3600})) is False   # tam sinir: acik
    assert mola_kilitli_mi_hesapla(ilerleme_hesapla({MAT: 60}, {MAT: 3599}, iptal=True)) is False
    for seviye, beklenen in (("hafif", False), ("orta", True), ("siki", True), ("bilinmeyen", True)):
        assert mola_kilitli_mi_hesapla(eksik, seviye) is beklenen
    tam = ilerleme_hesapla({MAT: 60}, {MAT: 3600})                                       # hedef tam: yalniz Yuksek kilitli
    assert [mola_kilitli_mi_hesapla(tam, s) for s in ("hafif", "orta", "siki")] == [False, False, True]
    assert seviye_kilit_hesapla(eksik, "hafif")[:2] == (False, True)                     # Dusuk: kilit yok, uyari var
    assert seviye_kilit_hesapla(tam, "siki") == (True, False, math.ceil(3600 * YUKSEK_EK_ORAN))
    esik = math.ceil(3600 * (1 + YUKSEK_EK_ORAN))
    assert seviye_kilit_hesapla(ilerleme_hesapla({MAT: 60}, {MAT: esik}), "siki")[0] is False


@pytest.mark.parametrize("hedef", [{(0, MAT): -1}, {(0, MAT): 1.5}, {(7, MAT): 10}, {(-1, MAT): 10},
                                   {(0, MAT): 1000, (0, FIZ): 441}, {(0, MAT): True}])
def test_plan_dogrula_hatalari(hedef):
    with pytest.raises(ValueError):
        plan_dogrula(hedef)


def test_plan_dogrula_gecerli_sinir():
    assert plan_dogrula({(0, MAT): 1000, (0, FIZ): 440, (1, MAT): 0})                   # tam 24 saat serbest


# ----------------------------------------------------------------------------- tablolar: yalniz ekleme
def test_mevcut_tablolara_dokunulmaz():
    db = DB()
    once = {r["name"]: r["sql"] for r in db.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    ProgramServisi(db)
    ProgramServisi(db)                                                                   # ikinci kurulum sorunsuz (idempotent)
    sonra = {r["name"]: r["sql"] for r in db.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    yeni = set(sonra) - set(once)
    assert yeni == {"program_sablon", "program_istisna", "program_iptal"}              # yalniz 3 yeni tablo
    assert all(sonra[k] == v for k, v in once.items())                                   # eski tablo SQL'i birebir ayni


def test_oturum_verisi_degismez(ortam):
    calisma_ekle(ortam, "2026-11-04", MAT, 1234)
    once = ortam.db_.conn.execute("SELECT * FROM work_sessions").fetchall()
    ortam.sablon_kaydet({(2, MAT): 60}, "2026-11-02")
    ortam.sadece_bu_hafta_kaydet({(2, MAT): 30})
    ortam.gunu_iptal_et("2026-11-04", "Hastal\u0131k")
    ortam.mola_kilitli_mi(), ortam.ilerleme(), ortam.hafta_plani("2026-11-04")
    assert [tuple(r) for r in ortam.db_.conn.execute("SELECT * FROM work_sessions")] == [tuple(r) for r in once]


# ----------------------------------------------------------------------------- sablon surumleme
def test_sablon_her_hafta_tekrarlanir(ortam):
    ortam.sablon_kaydet({(2, MAT): 90, (2, FIZ): 45, (4, KIM): 60}, PZT)
    for hafta in range(12):
        assert ortam.etkin_plan(gun(hafta, 2)) == {MAT: 90, FIZ: 45}
        assert ortam.etkin_plan(gun(hafta, 4)) == {KIM: 60}
        assert ortam.etkin_plan(gun(hafta, 0)) == {}


def test_gecmis_haftalar_sablon_duzenlemesinde_degismez(ortam):
    ortam.sablon_kaydet({(2, MAT): 90}, gun(0, 0))
    gecmis = [ortam.hafta_plani(gun(w, 0))["planlar"] for w in range(0, 3)]
    ortam.bu_haftadan_itibaren_kaydet({(2, MAT): 30, (3, FIZ): 60}, bugun=gun(3, 2))        # 3. haftadan itibaren
    assert [ortam.hafta_plani(gun(w, 0))["planlar"] for w in range(0, 3)] == gecmis
    assert ortam.etkin_plan(gun(3, 2)) == {MAT: 30}
    assert ortam.etkin_plan(gun(5, 3)) == {FIZ: 60}
    assert ortam.etkin_plan(gun(2, 2)) == {MAT: 90}                                          # onceki hafta eski plan


def test_ayni_hafta_yeniden_kayit_yerine_gecer(ortam):
    ortam.bu_haftadan_itibaren_kaydet({(2, MAT): 90}, bugun=gun(1, 1))
    ortam.bu_haftadan_itibaren_kaydet({(2, FIZ): 20}, bugun=gun(1, 4))                      # ayni hafta tekrar
    assert ortam.etkin_plan(gun(1, 2)) == {FIZ: 20}
    n = ortam.db_.conn.execute("SELECT COUNT(DISTINCT gecerli_baslangic) FROM program_sablon").fetchone()[0]
    assert n == 1


def test_plani_tamamen_temizleme_gecmisi_korur(ortam):
    ortam.sablon_kaydet({(2, MAT): 60}, gun(0, 0))
    ortam.sablon_kaydet({}, gun(2, 0))                                                       # bos surum
    assert ortam.etkin_plan(gun(1, 2)) == {MAT: 60}
    assert ortam.etkin_plan(gun(2, 2)) == {}
    assert ortam.etkin_plan(gun(9, 2)) == {}
    assert ortam.mola_kilitli_mi(gun(9, 2)) is False


def test_surum_pazartesiye_hizalanir(ortam):
    v = ortam.sablon_kaydet({(0, MAT): 10}, gun(1, 5))                                       # Cumartesi verildi
    assert v == gun(1, 0).isoformat()


def test_sablon_ve_hafta_hedefleri_tabanlari(ortam):
    ortam.sablon_kaydet({(2, MAT): 60, (4, FIZ): 30}, PZT)
    ortam.sadece_bu_hafta_kaydet({(2, MAT): 15}, bugun=gun(0, 2))
    assert ortam.sablon_hedefleri(gun(0, 2)) == {(2, MAT): 60, (4, FIZ): 30}                 # istisnasiz sablon
    assert ortam.hafta_hedefleri(gun(0, 0)) == {(2, MAT): 15}                                # etkin: istisna Cuma'yi da bosaltir


def test_gecersiz_kayit_veritabanini_degistirmez(ortam):
    ortam.sablon_kaydet({(2, MAT): 60}, PZT)
    with pytest.raises(ValueError):
        ortam.sablon_kaydet({(2, MAT): 900, (2, FIZ): 900}, gun(1, 0))
    with pytest.raises(ValueError):
        ortam.sadece_bu_hafta_kaydet({(2, MAT): -5})
    assert ortam.db_.conn.execute("SELECT COUNT(DISTINCT gecerli_baslangic) FROM program_sablon").fetchone()[0] == 1
    assert ortam.db_.conn.execute("SELECT COUNT(*) FROM program_istisna").fetchone()[0] == 0


# ----------------------------------------------------------------------------- istisna ("sadece bu hafta")
def test_sadece_bu_hafta_yalniz_bugun_ve_sonrasini_etkiler(ortam):
    ortam.sablon_kaydet({(i, MAT): 60 for i in range(7)}, PZT)
    yazilan = ortam.sadece_bu_hafta_kaydet({(i, FIZ): 25 for i in range(7)}, bugun=gun(0, 2))     # carsamba
    assert yazilan == [gun(0, i).isoformat() for i in range(2, 7)]
    assert ortam.etkin_plan(gun(0, 0)) == {MAT: 60} and ortam.etkin_plan(gun(0, 1)) == {MAT: 60}   # gecmis gunler ayni
    assert all(ortam.etkin_plan(gun(0, i)) == {FIZ: 25} for i in range(2, 7))
    assert all(ortam.etkin_plan(gun(w, i)) == {MAT: 60} for w in (1, 2, 8) for i in range(7))      # diger haftalar ayni


def test_istisna_bos_gun_ve_kayit_zamani(ortam):
    ortam.sablon_kaydet({(2, MAT): 60, (3, MAT): 60}, PZT)
    ortam.sadece_bu_hafta_kaydet({(3, MAT): 60}, bugun=gun(0, 2), zaman="2026-11-04T09:00:00")      # carsamba bosaltilir
    assert ortam.etkin_plan(gun(0, 2)) == {} and ortam.etkin_plan(gun(0, 3)) == {MAT: 60}
    z = ortam.db_.conn.execute("SELECT DISTINCT zaman FROM program_istisna").fetchall()
    assert [r[0] for r in z] == ["2026-11-04T09:00:00"]                                              # loglanir
    assert ortam.etkin_plan(gun(1, 2)) == {MAT: 60}                                                  # ertesi hafta sablon


def test_istisna_ayni_gun_yeniden_yazilir(ortam):
    ortam.sadece_bu_hafta_kaydet({(2, MAT): 10, (2, FIZ): 5}, bugun=gun(0, 2))
    ortam.sadece_bu_hafta_kaydet({(2, KIM): 7}, bugun=gun(0, 2))
    assert ortam.etkin_plan(gun(0, 2)) == {KIM: 7}


# ----------------------------------------------------------------------------- iptal
def test_gunu_iptal_et(ortam):
    ortam.sablon_kaydet({(2, MAT): 60}, PZT)
    d = gun(0, 2)
    assert ortam.mola_kilitli_mi(d) is True
    assert ortam.gunu_iptal_et(d, "Hastal\u0131k", zaman="2026-11-04T08:00:00") is True
    assert ortam.mola_kilitli_mi(d) is False and ortam.iptal_mi(d)
    assert ortam.iptal_kaydi(d) == {"tarih": d.isoformat(), "sebep": "Hastal\u0131k", "zaman": "2026-11-04T08:00:00"}
    assert ortam.mola_kilitli_mi(gun(1, 2)) is True                                                  # ertesi hafta etkilenmez
    assert ortam.gunu_iptal_et(d, "S\u0131nav") is False                                                  # ikinci iptal: ilk kayit korunur
    assert ortam.iptal_kaydi(d)["sebep"] == "Hastal\u0131k"
    assert ortam.kilit_ozeti(d)["sebep"] == "Bug\u00fcn iptal edildi."


@pytest.mark.parametrize("sebep", IPTAL_SEBEPLERI)
def test_gecerli_iptal_sebepleri(ortam, sebep):
    assert ortam.gunu_iptal_et(gun(0, 2), sebep)


def test_gecersiz_iptal_sebebi(ortam):
    with pytest.raises(ValueError):
        ortam.gunu_iptal_et(gun(0, 2), "canim istemedi")
    assert ortam.db_.conn.execute("SELECT COUNT(*) FROM program_iptal").fetchone()[0] == 0


# ----------------------------------------------------------------------------- ilerleme + kilit sinirlari (gercek StatsService)
def test_kilit_tam_sinir_ve_toplama(ortam):
    ortam.sablon_kaydet({(2, MAT): 60}, PZT)
    d = gun(0, 2)
    assert ortam.mola_kilitli_mi(d) is True                                                          # hic calisma yok
    calisma_ekle(ortam, d.isoformat(), MAT, 1800)
    calisma_ekle(ortam, d.isoformat(), MAT, 1799, "14:00:00")
    assert ortam.mola_kilitli_mi(d) is True                                                          # 3599 sn: hala kilitli
    calisma_ekle(ortam, d.isoformat(), MAT, 1, "16:00:00")
    assert ortam.mola_kilitli_mi(d) is False                                                         # 3600 sn: acildi
    assert ortam.ilerleme(d)["yuzde"] == 100 and ortam.ilerleme(d)["kalan_sn"] == 0


def test_birden_cok_ders_herhangi_biri_eksikse_kilitli(ortam):
    ortam.sablon_kaydet({(2, MAT): 30, (2, FIZ): 30}, PZT)
    d = gun(0, 2)
    calisma_ekle(ortam, d.isoformat(), MAT, 5000)                                                    # Mat hedefin cok ustunde
    assert ortam.mola_kilitli_mi(d) is True                                                          # Fizik eksik: fazla Mat kapatmaz
    ozet = ortam.kilit_ozeti(d)
    assert ozet["kalan_sn"] == 1800 and ozet["yuzde"] == 50 and ozet["sebep"] == "Program bitince a\u00e7\u0131l\u0131r."
    calisma_ekle(ortam, d.isoformat(), FIZ, 1800, "15:00:00")
    assert ortam.mola_kilitli_mi(d) is False
    assert ortam.kilit_ozeti(d)["sebep"] == "Program tamamland\u0131."


def test_baska_ders_calismasi_hedefi_kapatmaz(ortam):
    ortam.sablon_kaydet({(2, MAT): 30}, PZT)
    calisma_ekle(ortam, gun(0, 2).isoformat(), KIM, 7200)                                           # planda olmayan ders
    assert ortam.mola_kilitli_mi(gun(0, 2)) is True


def test_plan_yok_veya_sifir_hedef_kilitsiz(ortam):
    assert ortam.mola_kilitli_mi(gun(0, 2)) is False                                                 # hic sablon yok
    ortam.sablon_kaydet({(2, MAT): 0}, PZT)
    assert ortam.mola_kilitli_mi(gun(0, 2)) is False                                                 # yalniz sifir hedef


def test_arsivlenmis_ders_kilidi_takmaz(ortam):
    ortam.sablon_kaydet({(2, MAT): 30, (2, FIZ): 30}, PZT)
    d = gun(0, 2)
    calisma_ekle(ortam, d.isoformat(), MAT, 1800)
    assert ortam.mola_kilitli_mi(d) is True
    ortam.ders_.aktif_idleri = {MAT, KIM}                                                            # Fizik arsivlendi/silindi
    assert ortam.etkin_plan(d) == {MAT: 30}
    assert ortam.mola_kilitli_mi(d) is False


def test_gece_yarisi_gune_ozgu(ortam):
    ortam.sablon_kaydet({(2, MAT): 30, (3, MAT): 30}, PZT)
    carsamba, persembe = gun(0, 2), gun(0, 3)
    calisma_ekle(ortam, carsamba.isoformat(), MAT, 1800, "23:59:00")                                 # 23:59'da basladi: Carsamba'ya yazilir
    assert ortam.mola_kilitli_mi(carsamba) is False                                                  # gece yarisina kadar acik
    assert ortam.mola_kilitli_mi(persembe) is True                                                   # gece yarisindan sonra yeni gun: tekrar kilitli
    assert ortam.ilerleme(persembe)["dersler"][0]["yapilan_sn"] == 0                                 # onceki gunun calismasi sayilmaz


def test_bugun_varsayilani_saatle_degisir(ortam):
    ortam.sablon_kaydet({(2, MAT): 30, (3, MAT): 30}, PZT)
    ortam.bugun_.d = gun(0, 2)
    calisma_ekle(ortam, gun(0, 2).isoformat(), MAT, 1800)
    assert ortam.mola_kilitli_mi() is False
    ortam.bugun_.d = gun(0, 3)                                                                       # saat gece yarisini gecti
    assert ortam.mola_kilitli_mi() is True and ortam.ilerleme()["tarih"] == gun(0, 3).isoformat()


def test_istisna_ile_hedef_dusurme_kilidi_degistirir_ama_kayitlidir(ortam):
    ortam.sablon_kaydet({(2, MAT): 120}, PZT)
    d = gun(0, 2)
    calisma_ekle(ortam, d.isoformat(), MAT, 3600)
    assert ortam.mola_kilitli_mi(d) is True
    ortam.sadece_bu_hafta_kaydet({(2, MAT): 60}, bugun=d, zaman="Z")                                 # bilincli dusurme (Sadece bu hafta)
    assert ortam.mola_kilitli_mi(d) is False
    assert ortam.db_.conn.execute("SELECT COUNT(*) FROM program_istisna WHERE zaman = 'Z'").fetchone()[0] >= 1


def test_seviyeler_servis_uzerinden(ortam):
    ortam.sablon_kaydet({(2, MAT): 30}, PZT)
    assert [ortam.mola_kilitli_mi(gun(0, 2), s) for s in ("hafif", "orta", "siki")] == [False, True, True]
    oz = ortam.kilit_ozeti(gun(0, 2), "hafif")
    assert oz["kilitli"] is False and oz["uyari"] is True and oz["kalan_sn"] == 1800
    assert ortam.kilit_ozeti(gun(0, 2), "orta")["uyari"] is False


def test_ders_sirasi_ders_listesine_gore(ortam):
    ortam.sablon_kaydet({(2, KIM): 10, (2, MAT): 20, (2, FIZ): 30}, PZT)
    assert list(ortam.etkin_plan(gun(0, 2))) == [MAT, FIZ, KIM]                                       # ders listesi sirasi


def test_servislerden_mevcut_servisleri_kullanir():
    class Saat:
        def now_iso(self):
            return "2026-11-04T10:00:00+03:00"

    class S:
        pass
    s = S()
    s.db = DB()
    s.stats = StatsService(s.db, None, Ayar(), None)
    s.courses = Ders(s.db)
    s.clock = Saat()
    srv = ProgramServisi.servislerden(s)
    assert srv.bugun() == date(2026, 11, 4)
    srv.sablon_kaydet({(2, MAT): 30}, srv.bugun())
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (1, '2026-11-04T09:00:00+03:00', 900)")
    assert srv.mola_kilitli_mi() is True and srv.ilerleme()["kalan_sn"] == 900


# ----------------------------------------------------------------------------- Adim 4: bugunu sessizce dusurme korumasi
def test_dusuruyor_mu_matrisi():
    assert dusuruyor_mu({MAT: 60}, {MAT: 30}) is True
    assert dusuruyor_mu({MAT: 60}, {}) is True                                    # ders kaldirildi
    assert dusuruyor_mu({MAT: 60}, {MAT: 60}) is False
    assert dusuruyor_mu({MAT: 60}, {MAT: 90}) is False                            # arttirmak dusurmek degil
    assert dusuruyor_mu({MAT: 60}, {MAT: 60, FIZ: 30}) is False                   # ders eklemek dusurmek degil
    assert dusuruyor_mu({}, {MAT: 10}) is False
    assert dusuruyor_mu({MAT: 60, FIZ: 30}, {MAT: 90, FIZ: 10}) is True           # biri artarken digeri dusuyorsa dusuruyor


def test_guvenli_kayit_bugunu_dusurmez_ertesi_gunden_gecerli(ortam):
    ortam.sablon_kaydet({(2, MAT): 120, (3, MAT): 120}, PZT)
    d = gun(0, 2)                                                                  # carsamba = bugun
    calisma_ekle(ortam, d.isoformat(), MAT, 3600)
    assert ortam.mola_kilitli_mi(d) is True
    sonuc = ortam.bu_haftadan_itibaren_guvenli_kaydet({(2, MAT): 60, (3, MAT): 60}, bugun=d, zaman="Z1")
    assert sonuc == {"surum": PZT.isoformat(), "bugun_sabitlendi": True}
    assert ortam.etkin_plan(d) == {MAT: 120}                                       # bugun ESKI plan
    assert ortam.mola_kilitli_mi(d) is True                                        # sessizce acilmadi
    assert ortam.etkin_plan(gun(0, 3)) == {MAT: 60}                                # yarin yeni sablon
    assert ortam.etkin_plan(gun(5, 2)) == {MAT: 60}
    assert ortam.db_.conn.execute("SELECT DISTINCT zaman FROM program_istisna").fetchall()[0][0] == "Z1"   # loglandi


@pytest.mark.parametrize("yeni", [{(2, MAT): 180}, {(2, MAT): 120}, {(2, MAT): 120, (2, FIZ): 30}])
def test_guvenli_kayit_arttirma_ekleme_degisiklik_yok_sabitlemez(ortam, yeni):
    ortam.sablon_kaydet({(2, MAT): 120}, PZT)
    sonuc = ortam.bu_haftadan_itibaren_guvenli_kaydet(yeni, bugun=gun(0, 2))
    assert sonuc["bugun_sabitlendi"] is False
    assert ortam.db_.conn.execute("SELECT COUNT(*) FROM program_istisna").fetchone()[0] == 0
    assert ortam.etkin_plan(gun(0, 2)) == {cid: dk for (g, cid), dk in yeni.items() if g == 2}


def test_guvenli_kayit_ders_kaldirma_sabitler(ortam):
    ortam.sablon_kaydet({(2, MAT): 60, (2, FIZ): 30}, PZT)
    sonuc = ortam.bu_haftadan_itibaren_guvenli_kaydet({(2, MAT): 60}, bugun=gun(0, 2))      # Fizik kaldirildi
    assert sonuc["bugun_sabitlendi"] is True and ortam.etkin_plan(gun(0, 2)) == {MAT: 60, FIZ: 30}


def test_guvenli_kayit_mevcut_istisnayi_bozmaz(ortam):
    ortam.sablon_kaydet({(2, MAT): 120}, PZT)
    ortam.sadece_bu_hafta_kaydet({(2, MAT): 30}, bugun=gun(0, 2), zaman="ONCEKI")           # bilincli dusurme, loglu
    sonuc = ortam.bu_haftadan_itibaren_guvenli_kaydet({(2, MAT): 15}, bugun=gun(0, 2))
    assert sonuc["bugun_sabitlendi"] is True       # istisna korunur ve artik kullaniciya soylenir (guvenlik 8: sessiz degil)
    assert ortam.etkin_plan(gun(0, 2)) == {MAT: 30}
    assert ortam.etkin_plan(gun(1, 2)) == {MAT: 15}                                          # ertesi hafta yeni sablon


def test_gun_istisnasi_yalniz_o_gunu_etkiler(ortam):
    ortam.sablon_kaydet({(2, MAT): 60, (3, MAT): 60}, PZT)
    assert ortam.gun_istisnasi_kaydet(gun(0, 2), {FIZ: 45}, zaman="Z2") == gun(0, 2).isoformat()
    assert ortam.etkin_plan(gun(0, 2)) == {FIZ: 45}
    assert ortam.etkin_plan(gun(0, 3)) == {MAT: 60} and ortam.etkin_plan(gun(1, 2)) == {MAT: 60}
    ortam.gun_istisnasi_kaydet(gun(0, 2), {})                                                # bos gun
    assert ortam.etkin_plan(gun(0, 2)) == {}
    ortam.gun_istisnasi_kaydet(gun(0, 2), {KIM: 5})                                          # tekrar yazilir
    assert ortam.etkin_plan(gun(0, 2)) == {KIM: 5}


@pytest.mark.parametrize("plan", [{MAT: -5}, {MAT: 1000, FIZ: 500}, {MAT: 1.5}])
def test_gun_istisnasi_dogrulama(ortam, plan):
    with pytest.raises(ValueError):
        ortam.gun_istisnasi_kaydet(gun(0, 2), plan)
    assert ortam.db_.conn.execute("SELECT COUNT(*) FROM program_istisna").fetchone()[0] == 0
