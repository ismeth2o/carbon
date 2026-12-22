"""Borc devri: hesap, idempotentlik, tavan, kapali ayar, acilmayan gunler, odeme, program sayfasi ve kilit etkisi (gecici DB)."""
import os
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from services.debt_service import DebtService, GERIYE_BAKIS_GUN
from tests.ortam_borc import (BUGUN, CAR, FIZ, MAT, PER, PLAN, PZT, SAL, _Ayarlar, _cal, _kur, _ortam,  # noqa: F401
                              _Saat, _satirlar)


def _sayfa(s):
    """Program sayfasi (Qt) yalniz ekran testinde yuklenir: borc mantigi testleri Qt'siz calisir."""
    pytest.importorskip("PySide6")
    from tests.test_program_sayfasi import _sayfa as sayfa
    return sayfa(s)


def test_eksik_ertesi_gune_ders_bazli_borc_olur():
    s = _kur(calisma=[_cal(MAT, PZT, 20)])
    assert s.borc.carry_over(PZT) == {MAT: 2400}
    assert s.borc.borc_gunu(SAL) == {MAT: 2400}
    assert [tuple(r) for r in _satirlar(s)] == [(MAT, 2400.0, "deficit:2026-11-09")]
    assert s.borc.borc_gunu(PZT) == {} and s.borc.borc_gunu(CAR) == {}


@pytest.mark.parametrize("dk", [60, 75])
def test_tam_veya_fazla_calisma_borc_yazmaz(dk):
    s = _kur(calisma=[_cal(MAT, PZT, dk)])
    assert s.borc.carry_over(PZT) == {}
    assert s.borc.borc_gunu(SAL) == {}
    assert [tuple(r) for r in _satirlar(s)] == [(None, 0.0, "deficit:2026-11-09")]      # 'islendi' isareti, borc degil


def test_baska_dersin_fazlasi_eksigi_kapatmaz():
    s = _kur(plan={(0, MAT): 60, (0, FIZ): 30}, calisma=[_cal(MAT, PZT, 90)])
    assert s.borc.carry_over(PZT) == {FIZ: 1800}


def test_idempotent_ayni_gun_iki_kez_yazilmaz():
    s = _kur(calisma=[_cal(MAT, PZT, 20)])
    s.borc.carry_over(PZT)
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)", (MAT, f"{PZT.isoformat()}T12:00:00+03:00", 1200))
    assert s.borc.carry_over(PZT) == {MAT: 2400}                  # sonradan veri eklense de yeniden hesaplanmaz
    assert len(_satirlar(s)) == 1
    s.borc.carry_over_missing(); s.borc.carry_over_missing()
    assert len([r for r in _satirlar(s) if r[2] == "deficit:2026-11-09"]) == 1


def test_bugun_ve_gelecek_gun_devredilmez():
    s = _kur(bugun=PZT)
    assert s.borc.carry_over(PZT) is None and s.borc.carry_over(SAL) is None and _satirlar(s) == []


def test_ust_sinir_debt_max_minutes():
    s = _kur(plan={(0, MAT): 120}, **{"work.debt_max_minutes": 30})
    assert s.borc.carry_over(PZT) == {MAT: 1800}
    s2 = _kur(plan={(0, MAT): 120, (0, FIZ): 120}, **{"work.debt_max_minutes": 60})
    assert sum(s2.borc.carry_over(PZT).values()) <= 3600 and s2.borc.borc_gunu(SAL)[MAT] == 1800


def test_carry_over_kapaliysa_devir_yok():
    s = _kur(**{"work.carry_over_enabled": False})
    assert s.borc.carry_over(PZT) is None and s.borc.carry_over_missing() == 0 and _satirlar(s) == []


def test_birkac_gun_acilmayinca_gecmis_gunler_sirayla_islenir_ve_borc_zincirlenir():
    s = _kur(bugun=PZT, calisma=[_cal(MAT, SAL, 100)])
    assert s.borc.carry_over_missing() == 0                         # ilk calisma: yalniz baslangic isareti
    s.gun["d"] = PER                                                # Pzt, Sal, Car kapali gecti
    assert s.borc.carry_over_missing() == 3
    # Pzt: 60 eksik -> Sal hedefi 60+60=120, 100 yapildi -> 20 -> Car 60+20=80 yapilmadi -> Per'e 80
    assert s.borc.borc_gunu(SAL) == {MAT: 3600}
    assert s.borc.borc_gunu(CAR) == {MAT: 1200}
    assert s.borc.borc_gunu(PER) == {MAT: 4800}
    assert s.borc.carry_over_missing() == 0                         # ayni gun tekrar islemez


def test_geriye_bakis_siniri_ve_baslangictan_onceki_gunler_borc_olmaz():
    s = _kur(bugun=PZT)
    s.borc.carry_over_missing()                                     # baslangic = PZT
    s.gun["d"] = PZT + timedelta(days=30)
    assert s.borc.carry_over_missing() == GERIYE_BAKIS_GUN
    s2 = _kur(bugun=SAL)
    s2.borc.carry_over_missing()                                    # baslangic = SAL: Pzt (gecmis veri) borca cevrilmez
    s2.gun["d"] = CAR
    s2.borc.carry_over_missing()
    assert s2.borc.borc_gunu(SAL) == {}


def test_borc_odenince_kapanir():
    s = _kur(bugun=PZT)
    s.borc.carry_over_missing()
    s.gun["d"] = CAR
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)", (MAT, f"{SAL.isoformat()}T10:00:00+03:00", 7200))
    s.db.conn.commit()
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(SAL) == {MAT: 3600} and s.borc.borc_gunu(CAR) == {}      # Sal hedef+borc=120 dk tamam


def test_iptal_gunu_yeni_borc_uretmez_gelen_borc_tasinir():
    s = _kur(bugun=PZT)
    s.borc.carry_over_missing()
    s.gun["d"] = CAR
    s.prg.gunu_iptal_et(SAL, "Hastalık")
    s.borc.carry_over_missing()
    assert s.borc.borc_gunu(SAL) == {MAT: 3600} and s.borc.borc_gunu(CAR) == {MAT: 3600}


def test_plansiz_gun_genel_hedefe_gore_toplam_borc():
    s = _kur(plan=None, bugun=PZT, **{"work.daily_goal_minutes": 120})
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)", (MAT, f"{PZT.isoformat()}T10:00:00+03:00", 3000))
    s.db.conn.commit()
    s.gun["d"] = SAL
    assert s.borc.carry_over(PZT) == {None: 4200}
    s3 = _kur(plan=None, bugun=SAL, **{"work.daily_goal_minutes": 0})
    assert s3.borc.carry_over(PZT) == {}


# ----------------------------------------------------------------------------- ekran ve kilit
def test_program_sayfasi_dunden_borcu_gosterir_hedefe_ekler():
    s = _kur(calisma=[_cal(MAT, PZT, 25)])                          # Pzt 35 dk eksik
    s.borc.carry_over(PZT)
    p = _sayfa(s)
    assert p.lbl_borc.isVisible() and p.lbl_borc.text().startswith("Dünden borç: 35 dk")
    assert "hedefine eklendi" in p.lbl_borc.text()
    metinler = [l.text() for l in p.bugun_karti.findChildren(type(p.lbl_borc))]
    assert any("0 / 95 dk" in m for m in metinler)                  # 60 + 35
    s0 = _kur()
    assert _sayfa(s0).lbl_borc.isVisible() is False


def test_borc_hedefe_eklenir_kilit_ona_gore_hesaplanir():
    s = _kur(calisma=[_cal(MAT, PZT, 50), _cal(MAT, SAL, 60)])      # Pzt 10 dk borc; Sal'da yalniz plan (60) yapildi
    s.borc.carry_over(PZT)
    assert s.prg.ilerleme(SAL)["borc_sn"] == 600 and s.prg.ilerleme(SAL)["kalan_sn"] == 600
    oz = {sv: s.prg.kilit_ozeti(SAL, sv) for sv in ("hafif", "orta", "siki")}
    assert oz["orta"]["kilitli"] is True and oz["orta"]["kalan_sn"] == 600 and oz["orta"]["borc_sn"] == 600
    assert oz["hafif"]["kilitli"] is False and oz["hafif"]["uyari"] is True       # Dusuk: yalniz uyari
    assert oz["siki"]["kilitli"] is True
    sb = _kur(calisma=[_cal(MAT, PZT, 60), _cal(MAT, SAL, 60)])      # borc yok: Orta acik
    sb.borc.carry_over(PZT)
    assert sb.prg.kilit_ozeti(SAL, "orta")["kilitli"] is False


def test_borcsuz_servis_eski_davranis():
    s = _ortam(plan=PLAN, calisma=[(MAT, SAL.isoformat(), 3600)], bugun=SAL)
    assert s.prg.borc_saglayici is None and s.prg.ilerleme(SAL)["borc_sn"] == 0
    assert s.prg.kilit_ozeti(SAL, "orta")["kilitli"] is False


def test_saglayici_hata_verirse_borc_yok_sayilir():
    s = _ortam(plan=PLAN, bugun=SAL)
    s.prg.borc_saglayici = lambda d: 1 / 0
    assert s.prg.ilerleme(SAL)["borc_sn"] == 0


# ----------------------------------------------------------------------------- genel borc dagitimi, Yuksek, gun siniri
def test_genel_borc_planli_gunde_plan_orantisinda_dagitilir_artik_en_buyuk_derse():
    s = _kur(plan={(1, MAT): 60, (1, FIZ): 30}, bugun=SAL)
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (NULL, 1000, 'deficit:2026-11-09', 'x')")
    s.db.conn.commit()
    e = s.borc.etkin_borc_gunu(SAL)
    assert e == {MAT: 667, FIZ: 333} and sum(e.values()) == 1000          # 666 + 333, artik 1 sn en buyuk derse
    assert s.prg.ilerleme(SAL)["borc_sn"] == 1000                          # sayfada tek satirda toplam
    # dersli borc ile birlikte: dersli kisim aynen, genel kisim dagitilir
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (?, 300, 'deficit:2026-11-09', 'x')", (FIZ,))
    s.db.conn.commit()
    assert s.borc.etkin_borc_gunu(SAL) == {MAT: 667, FIZ: 633}


def test_dersli_borc_plansiz_gune_binerse_toplam_genel_hedefe_eklenir():
    s = _kur(plan={(0, MAT): 60}, bugun=PZT, **{"work.daily_goal_minutes": 60})
    s.gun["d"] = SAL                                                        # Sal planli degil
    s.borc.carry_over(PZT)                                                  # Pzt eksik 60 dk (MAT)
    assert s.borc.etkin_borc_gunu(SAL) == {None: 3600}
    assert s.prg.ilerleme(SAL)["genel_borc_sn"] == 3600
    s.gun["d"] = CAR
    assert s.borc.carry_over(SAL) == {None: 7200}                           # genel hedef 60 + borc 60, calisma yok


def test_yuksek_esik_plan_yuzde20_artı_borc():
    s = _kur(calisma=[_cal(MAT, PZT, 50)])                                  # Pzt 10 dk borc
    s.borc.carry_over(PZT)
    assert s.prg.kilit_ozeti(SAL, "siki")["kalan_sn"] == 4320 + 600         # 60*1.2=72 dk + 10 dk borc
    s2 = _kur(calisma=[_cal(MAT, PZT, 50), _cal(MAT, SAL, 82)])
    s2.borc.carry_over(PZT)
    assert s2.prg.kilit_ozeti(SAL, "siki")["kilitli"] is False
    assert s2.prg.kilit_ozeti(SAL, "orta")["kilitli"] is False


def test_mantiksal_bugun_ortak_yardimci():
    from datetime import datetime, timezone
    from services.program_servisi import mantiksal_bugun

    class _C:
        def __init__(self, an):
            self.an = an

        def now(self):
            return self.an
    tz = timezone(timedelta(hours=3))
    assert mantiksal_bugun(_C(datetime(2026, 12, 2, 1, 0, tzinfo=tz)), _Ayarlar()) == date(2026, 12, 1)
    assert mantiksal_bugun(_C(datetime(2026, 12, 2, 4, 0, tzinfo=tz)), _Ayarlar()) == date(2026, 12, 2)
    assert mantiksal_bugun(_C(datetime(2026, 12, 2, 1, 0, tzinfo=tz)), _Ayarlar(**{"general.day_start_hour": 0})) == date(2026, 12, 2)


def test_plan_modunda_gecmis_gun_yeniden_hesaplanirken_o_gunun_hedefi_kullanilir():
    """Plansiz gunde genel hedef gunun ilk devrinde sabitlenir: sonradan (telefon esitlemesi) gecmis gune oturum eklenip
    zincir yeniden hesaplaninca bugun yukseltilen hedef geriye donuk ek borc cikarmaz."""
    from database.ekler.hedef import SEMA
    s = _kur(plan=None, bugun=PZT, **{"work.daily_goal_minutes": 120})
    s.db.conn.executescript(SEMA)
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (MAT, f"{PZT.isoformat()}T10:00:00+03:00", 3000))
    s.db.conn.commit()
    s.gun["d"] = SAL
    assert s.borc.carry_over(PZT) == {None: 4200}                       # 120 dk hedef - 50 dk
    s.ayarlar.d["work.daily_goal_minutes"] = 300                       # bugun hedef yukseltildi
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (MAT, f"{PZT.isoformat()}T15:00:00+03:00", 1200))  # telefondan gecmis gune 20 dk
    s.db.conn.commit()
    assert s.borc.gun_yeniden_hesapla(PZT) == 1
    assert s.borc.borc_gunu(SAL) == {None: 3000}                       # 120 - 70 dk (eskiden 300 - 70 = 230 dk)
    s.gun["d"] = CAR
    assert s.borc.carry_over(SAL) is not None                           # yeni gun bugunku (300 dk) hedefle sabitlenir
    assert s.db.conn.execute("SELECT genel_dk FROM borc_gun_hedefi WHERE tarih=?", (SAL.isoformat(),)).fetchone()[0] == 300
