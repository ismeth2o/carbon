"""22 Aralik incelemesinin kullanici onayli bes acigi: eklenti REFERENCES denetimi, borc gevsetmesi, asim cezasi, cekirdek
seri gecmisi. (Koc giris adresleri: tests/test_asama5_arayuz.py::test_hassas_sayfa_sezgisi.) Gecici DB, sahte saat."""
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from core import ayar_gevsetme as ag
from core.eklenti_sema import sema_dogrula
from services.debt_service import BASLANGIC_ONEK
from tests.test_cekirdek_saat_ve_yazma_hatasi import Dunya, d, iki_saat   # noqa: F401

TZ = timezone(timedelta(hours=3))
GUN = 86400


# ---- eklenti semasi
def _tablo(govde):
    return f"CREATE TABLE IF NOT EXISTS ek_a_t({govde})"


@pytest.mark.parametrize("govde", [
    "x INTEGER REFERENCES 'courses'(id)", "x INTEGER REFERENCES'courses'(id)", 'x INTEGER REFERENCES"courses"(id)',
    "x INTEGER references\n'courses'", "x INTEGER REFERENCES 'ek_a_t'", 'x INTEGER REFERENCES "ek_a_t"" x"',
    "x INTEGER, FOREIGN KEY(x) REFERENCES 'work_sessions'(id) ON DELETE CASCADE", "x INTEGER REFERENCES courses(id)",
    "x INTEGER DEFAULT 0x1REFERENCES courses(id)", "x INTEGER DEFAULT 0XfReferences courses(id)",
    "x INTEGER REFERENCES /* y */ 'courses'", "x INTEGER REFERENCES", "x INTEGER REFERENCES ek_a_ş(id)",
    '"a\'b" INTEGER REFERENCES courses(id), "c\'d" TEXT',
])
def test_baska_tabloya_references_hicbir_yazimla_gecmez(govde):
    with pytest.raises(ValueError):
        sema_dogrula(_tablo(govde), "a")


def test_tirnak_icine_gizlenen_yasak_sozcuk_gecmez():
    with pytest.raises(ValueError):
        sema_dogrula('CREATE TABLE IF NOT EXISTS ek_a_t("a\'b" TEXT DEFAULT (SELECT 1), "c\'d" TEXT)', "a")


@pytest.mark.parametrize("govde", [
    "x INTEGER DEFAULT 0x1F REFERENCES ek_a_u(id)", "x TEXT DEFAULT '0x1REFERENCES'",
    "x INTEGER REFERENCES ek_a_u(id)", 'x INTEGER REFERENCES "ek_a_u"(id)',
    "x TEXT DEFAULT 'REFERENCES courses'", '"references" TEXT', "x INTEGER REFERENCES ek_a_u",
])
def test_kendi_tablosuna_references_ve_masum_metin_gecer(govde):
    ifadeler, tablolar = sema_dogrula(_tablo(govde), "a")
    assert tablolar == ["ek_a_t"]
    sqlite3.connect(":memory:").execute(ifadeler[0])


# ---- borc tavani / devri
@pytest.mark.parametrize("anahtar,siki,gevsek", [("work.debt_max_minutes", 60, 0), ("work.carry_over_enabled", True, False)])
def test_borc_gevsetmesi_bugunun_borcunu_silemez(iki_saat, anahtar, siki, gevsek):   # noqa: F811
    w = iki_saat
    st = w.s.settings
    st.set(anahtar, siki)
    r = ag.degistir(st, anahtar, gevsek)
    assert r.durum == ag.ERTELENDI
    borc = w.s.debts
    w.saat.t += GUN
    w.saat.m += GUN                                          # yarin: bugunun borcu eski kuralla hesaplanir
    assert borc._ayar(anahtar, None) == siki
    w.saat.t += GUN
    w.saat.m += GUN                                          # obur gun: yeni kural
    assert borc._ayar(anahtar, None) == gevsek
    assert ag.degistir(st, anahtar, siki).durum == ag.HEMEN  # siki yon hemen


@pytest.mark.parametrize("anahtar,siki,gevsek", [("work.debt_max_minutes", 60, 0), ("work.carry_over_enabled", True, False)])
def test_uygulama_acilmadan_vade_gecse_de_eski_gunun_borcu_silinmez(iki_saat, monkeypatch, anahtar, siki, gevsek):   # noqa: F811
    w = iki_saat
    st, borc = w.s.settings, w.s.debts
    st.set(anahtar, siki)
    ilk = borc.bugun()
    w.db.conn.execute("DELETE FROM debts")
    w.db.conn.execute("INSERT INTO debts (course_id, amount, reason, created_at) VALUES (NULL,0,?,?)",
                      (BASLANGIC_ONEK + ilk.isoformat(), w.s.clock.now_iso()))
    w.db.conn.commit()
    monkeypatch.setattr(borc, "eksik_hesapla", lambda gun: {None: 1200})
    assert ag.degistir(st, anahtar, gevsek).durum == ag.ERTELENDI
    w.saat.t += 3 * GUN                                      # 2. gun uygulama hic acilmadi
    w.saat.m += 3 * GUN
    borc._son_islenen = None
    borc.carry_over_missing()
    assert borc._ayar(anahtar, None) == gevsek
    dk = {g: sum((borc.borc_gunu(ilk + timedelta(days=g + 1)) or {}).values()) for g in range(3)}
    assert dk == {0: 1200, 1: 0, 2: 0}                       # gevsetme ertesi gunun borcundan baslar


def test_borc_ayarlari_ayarlar_formu_yolundan_da_ertelenir(d):   # noqa: F811
    st = d.s.settings
    once = ag.anlik_degerler(st)
    st.set("work.carry_over_enabled", False)
    st.set("work.debt_max_minutes", 0)
    st.set("hedef.carpan", 1.5)
    sonuc = {k: r.durum for k, r in ag.sonradan_uygula(st, once)}
    assert sonuc == {"work.carry_over_enabled": ag.ERTELENDI, "work.debt_max_minutes": ag.ERTELENDI, "hedef.carpan": ag.HEMEN}
    assert st.get("work.carry_over_enabled") is True and st.get("work.debt_max_minutes") == 60


# ---- asim cezasi
def _katsayi(w, k):
    w.s.courses.update_settings(w.ders, unauthorized_penalty_multiplier=k)


def _ceza(w):
    return w.db.conn.execute("SELECT COALESCE(SUM(-amount_seconds), 0) FROM break_movements WHERE reason='penalty'").fetchone()[0]


def _asima_gir(w):
    w.baslat()
    w.gec(3600)                                              # 600 sn mola hakki
    w.u(w.m.mola_kullan())


def test_asim_surerken_dusurulen_katsayi_o_asima_uygulanmaz(d):   # noqa: F811
    _asima_gir(d)
    d.gec(600 + 300)
    _katsayi(d, 0.5)
    d.gec(300)
    d.u(d.m.devam())
    assert _ceza(d) == pytest.approx(1200, abs=40)           # 600 sn x 2


def test_asimdan_once_dusurulen_ve_asimda_yukseltilen_katsayi_gecerli(d):   # noqa: F811
    _asima_gir(d)
    d.gec(100)
    _katsayi(d, 1.0)                                         # asim baslamadan: gecerli
    d.gec(500 + 300)
    d.u(d.m.devam())
    assert _ceza(d) == pytest.approx(300, abs=20)


# ---- cekirdek hedef gecmisi
def _calis(w, gun, dk):
    w.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                      (w.ders, f"{gun}T10:00:00+03:00", f"{gun}T12:00:00+03:00", dk * 60))
    w.db.conn.commit()


def test_cekirdegi_yukseltmek_gecmis_seriyi_silmez(d):   # noqa: F811
    h, st = d.s.daily_log.hedef, d.s.settings
    bugun = h.bugun()
    for i in range(1, 11):
        _calis(d, (bugun - timedelta(days=i)).isoformat(), 40)
    assert h.seri() == 10
    st.set("hedef.cekirdek_dk", 90)
    assert h.seri() == 10                                    # gecmis gunler 30 dk ile degerlendirilir
    _calis(d, bugun.isoformat(), 40)
    assert h.seri() == 10                                    # bugun icin yeni esik: 40 < 90
    _calis(d, bugun.isoformat(), 60)
    assert h.seri() == 11
    assert h.cekirdek_gunu(bugun) == 90 and h.cekirdek_gunu(bugun - timedelta(days=1)) == 30


def test_cekirdegi_dusurmek_tutulmamis_gunu_tutmus_yapmaz(d):   # noqa: F811
    h, st = d.s.daily_log.hedef, d.s.settings
    st.set("hedef.cekirdek_dk", 60)
    st.set("hedef.cekirdek_gecmisi", '[["", 60]]')          # bugune dek 60 gecerliydi
    bugun = h.bugun()
    for i in range(1, 6):
        _calis(d, (bugun - timedelta(days=i)).isoformat(), 40)
    assert h.seri() == 0
    st.set("hedef.cekirdek_dk", 30)
    assert h.seri() == 0


def test_ayni_gun_iki_degisiklikte_son_deger_ve_bozuk_kayit(d):   # noqa: F811
    from services.hedef_seri import CEKIRDEK_GECMISI
    h, st = d.s.daily_log.hedef, d.s.settings
    assert h._cekirdek_gecmisi() == [("", 30)]                # acilista yazildi (ServiceContainer)
    st.set("hedef.cekirdek_dk", 90)
    h.seri()
    st.set("hedef.cekirdek_dk", 45)
    b = h.bugun().isoformat()
    assert h._cekirdek_gecmisi() == [("", 30), (b, 45)]
    st.set("hedef.cekirdek_dk", 30)
    assert h._cekirdek_gecmisi() == [("", 30)]
    for bozuk in ("{", "[1]", "null", '[["2026"]]'):
        st.set(CEKIRDEK_GECMISI, bozuk)
        assert h.cekirdek_gunu(date(2026, 1, 1)) == 30
        assert st.get(CEKIRDEK_GECMISI) == bozuk              # okuma yazmaz


# ---- hedef gevsetmesi ve gecmis gunun borcu (22 Aralik bagimsiz degerlendirme)
def _dunun_borcu(w, ilk, gun_sayisi=1):
    w.saat.t += gun_sayisi * GUN
    w.saat.m += gun_sayisi * GUN
    ag.uygula_vadesi_gelenler(w.s.settings)
    w.s.debts._son_islenen = None
    w.s.debts.carry_over_missing()
    return sum(w.s.debts.borc_gunu(ilk + timedelta(days=1)).values()) // 60


def _calis(w, gun, dk):
    w.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                      (w.ders, f"{gun}T10:00:00+03:00", f"{gun}T12:00:00+03:00", dk * 60))
    w.db.conn.commit()


@pytest.mark.parametrize("gun_sayisi", [1, 3])
@pytest.mark.parametrize("mod,anahtar,yeni,calisma", [
    ("uyarlanir", "work.daily_goal_minutes", 0, 0), ("plan", "work.daily_goal_minutes", 0, 0),
    ("plan", "hedef.mod", "uyarlanir", 100),
])
def test_hedef_gevsetmesi_dunun_borcunu_silmez(iki_saat, mod, anahtar, yeni, calisma, gun_sayisi):   # noqa: F811
    w = iki_saat
    st, borc = w.s.settings, w.s.debts
    st.set("hedef.mod", mod)
    borc._son_islenen = None
    borc.carry_over_missing()
    ilk = borc.bugun()
    w.s.daily_log.hedef.etkin_hedef()
    if calisma:
        _calis(w, ilk, calisma)
    assert ag.degistir(st, anahtar, yeni).durum == ag.ERTELENDI
    assert _dunun_borcu(w, ilk, gun_sayisi) == 60
    assert str(st.get(anahtar)) == str(yeni)                 # gevsetmenin kendisi yine ertesi gun gecerli


@pytest.mark.parametrize("saat", [0, 3, 4, 5, 8])
@pytest.mark.parametrize("mod", ["plan", "uyarlanir"])
def test_gun_baslangici_degisse_de_dunun_borcu_silinmez_sonraki_gun_haksiz_borc_almaz(iki_saat, mod, saat):   # noqa: F811
    w = iki_saat
    st, b = w.s.settings, w.s.debts
    st.set("hedef.mod", mod)
    b._son_islenen = None
    b.carry_over_missing()
    ilk = b.bugun()
    w.s.daily_log.hedef.etkin_hedef()
    assert ag.degistir(st, "work.daily_goal_minutes", 0).durum == ag.ERTELENDI
    st.set("general.day_start_hour", saat)
    assert _dunun_borcu(w, ilk, 1) == 60
    if mod == "plan":                                   # hedefi 0 olan sonraki gunun kendi eksigi yok
        with b._gunun_kurallari(ilk + timedelta(days=1)):
            assert w.s.daily_log.hedef._ayar("work.daily_goal_minutes", 240) == 0


def test_kapali_gunlerde_gelen_borc_o_gunun_tavaniyla_kirpilir(iki_saat):   # noqa: F811
    w = iki_saat
    borc, hedef = w.s.debts, w.s.daily_log.hedef
    ilk = borc.bugun()
    hedef.etkin_hedef()
    assert _dunun_borcu(w, ilk) == 60
    ikinci = borc.bugun()
    _calis(w, ikinci, hedef.etkin_hedef())                   # hedef tam, dunku borc odenmedi
    assert ag.degistir(w.s.settings, "work.debt_max_minutes", 0).durum == ag.ERTELENDI
    assert _dunun_borcu(w, ikinci, 3) == 60


def test_art_arda_gevsetmede_her_gun_kendi_degerini_gorur():
    class Ayar(dict):
        def set(self, k, v):
            self[k] = v
    st, k = Ayar({"hedef.carpan": 2.0}), "hedef.carpan"
    for i, v in ((1, 1.5), (2, 1.0)):
        st.set(ag.BEKLEYEN_ANAHTARI, f'{{"{k}": {{"deger": {v}, "gecerli": {i * GUN}}}}}')
        ag.uygula_vadesi_gelenler(st, simdi=i * GUN)
    assert [ag.andaki_deger(st, k, an) for an in (GUN - 1, GUN, 2 * GUN - 1, 2 * GUN)] == [2.0, 1.5, 1.5, 1.0]
