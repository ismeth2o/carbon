"""7. guvenlik taramasi (2026-12-12), ajan09 B2: kurallar aninda gevsetilebiliyordu (seviye, gunluk hedef, ihtiyac
molasi hakki, kapali asim siniri, gun baslangic saati).

core/ayar_gevsetme (Qt'siz): sikilastirma hemen, gevsetme sonraki mantiksal gun baslangicinda (en az 1 saat sonra,
sabit +03:00); gun baslangic saati ve hedef modu her iki yonde ertelenir; okuma tarafi yururlukteki degeri dondurur,
bekleyen ayri okunur. Gercek derslik.db yok; SettingsManager testi tmp_path kullanir.
"""
import json
import os
import time

import pytest

from core import ayar_gevsetme as ag

# 2026-12-12 11:00 +03:00
T_1100 = 1797062400
SAAT = 3600


class QAyar:
    """QSettings benzeri (value/setValue); degerleri metin olarak saklar (QSettings ini gibi)."""

    def __init__(self, **d):
        self.d = {k.replace("__", "/"): v for k, v in d.items()}

    def value(self, k, v=None):
        return self.d.get(k, v)

    def setValue(self, k, v):
        self.d[k] = v


class Ayar(dict):
    def get(self, k, v=None):
        return dict.get(self, k, v)

    def set(self, k, v):
        self[k] = v


def test_saat_sabiti_dogru():
    from datetime import datetime, timedelta, timezone
    assert datetime.fromtimestamp(T_1100, tz=timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M") == \
        "2026-12-12 11:00"


# ------------------------------------------------------------------ gecerlilik ani
@pytest.mark.parametrize("simdi,h,beklenen", [
    (T_1100, 4, T_1100 + 17 * SAAT),                 # 11:00 -> yarin 04:00
    (T_1100 - 8 * SAAT, 4, T_1100 - 7 * SAAT),       # 03:00 -> bugun 04:00 (tam 1 saat sonra)
    (T_1100 - 7.5 * SAAT, 4, T_1100 + 17 * SAAT),    # 03:30 -> 1 saatten az kaldi: yarin 04:00
    (T_1100, 0, T_1100 + 13 * SAAT),                 # gun 00:00'da basliyorsa gece yarisi
    (T_1100, 12, T_1100 + SAAT),                     # gun 12:00'de basliyorsa bugun 12:00
    (T_1100 + 30 * 60, 12, T_1100 + 25 * SAAT),      # 11:30, gun 12:00: 1 saatten az -> yarin 12:00
])
def test_gecerlilik_ani(simdi, h, beklenen):
    assert ag.gecerlilik_ani(simdi, h) == beklenen


def test_gecerlilik_ani_saat_diliminden_bagimsiz(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("tzset yok")
    sonuclar = []
    for tz in ("Europe/Istanbul", "Pacific/Kiritimati", "Pacific/Pago_Pago"):
        monkeypatch.setenv("TZ", tz)
        time.tzset()
        sonuclar.append(ag.gecerlilik_ani(T_1100))
    monkeypatch.delenv("TZ", raising=False)
    time.tzset()
    assert len(set(sonuclar)) == 1 and ag.zaman_metni(sonuclar[0]) == "13 Aralık 04:00"


# ------------------------------------------------------------------ seviye (QSettings)
def test_seviye_dusurme_ertelenir_okuma_yururlukteki_degeri_verir():
    q = QAyar(program__zorlama_seviyesi="siki")
    r = ag.degistir(q, ag.SEVIYE_ANAHTARI, "hafif", simdi=T_1100)
    assert r == (ag.ERTELENDI, T_1100 + 17 * SAAT)
    assert q.value(ag.SEVIYE_ANAHTARI) == "siki"                         # eski okuyucular da Yuksek gorur
    assert ag.etkin_deger(q, ag.SEVIYE_ANAHTARI, "orta", simdi=T_1100 + 16 * SAAT) == "siki"
    assert ag.bekleyen(q, ag.SEVIYE_ANAHTARI) == {"deger": "hafif", "gecerli": T_1100 + 17 * SAAT}
    assert ag.istenen_deger(q, ag.SEVIYE_ANAHTARI) == "hafif"
    assert ag.etkin_deger(q, ag.SEVIYE_ANAHTARI, "orta", simdi=T_1100 + 17 * SAAT) == "hafif"
    assert ag.bekleyen(q) == {} and q.value(ag.SEVIYE_ANAHTARI) == "hafif"


def test_seviye_yukseltme_hemen_ve_bekleyeni_iptal_eder():
    q = QAyar(program__zorlama_seviyesi="orta")
    assert ag.degistir(q, ag.SEVIYE_ANAHTARI, "siki", simdi=T_1100).durum == ag.HEMEN
    assert q.value(ag.SEVIYE_ANAHTARI) == "siki"
    ag.degistir(q, ag.SEVIYE_ANAHTARI, "orta", simdi=T_1100)
    assert ag.bekleyen(q, ag.SEVIYE_ANAHTARI)["deger"] == "orta"
    assert ag.degistir(q, ag.SEVIYE_ANAHTARI, "siki", simdi=T_1100 + 60).durum == ag.AYNI   # vazgecti
    assert ag.bekleyen(q) == {} and q.value(ag.SEVIYE_ANAHTARI) == "siki"


def test_bilinmeyen_seviye_gevsetme_sayilir():
    q = QAyar(program__zorlama_seviyesi="siki")
    assert ag.degistir(q, ag.SEVIYE_ANAHTARI, "kapali", simdi=T_1100).durum == ag.ERTELENDI


def test_bekleme_one_cekilmez_saat_geri_alinsa_da():
    q = QAyar(program__zorlama_seviyesi="siki")
    ilk = ag.degistir(q, ag.SEVIYE_ANAHTARI, "orta", simdi=T_1100).gecerli
    assert ilk == T_1100 + 17 * SAAT
    sonra = ag.degistir(q, ag.SEVIYE_ANAHTARI, "hafif", simdi=T_1100 - 2 * 86400).gecerli    # saat geri alindi
    assert sonra == ilk and ag.bekleyen(q, ag.SEVIYE_ANAHTARI)["deger"] == "hafif"
    assert ag.etkin_deger(q, ag.SEVIYE_ANAHTARI, simdi=T_1100 - 86400) == "siki"


# ------------------------------------------------------------------ SettingsManager anahtarlari
@pytest.mark.parametrize("anahtar,etkin,gevsek,siki", [
    ("work.daily_goal_minutes", 240, 60, 300),
    ("hedef.elle_dk", 240, 10, 300),
    ("hedef.cekirdek_dk", 30, 5, 45),
    ("hedef.carpan", 1.1, 0.5, 1.25),
    ("break.need_break_daily_quota", 3, 10, 1),
    ("break.kapali_asim_ust_sinir_dk", 15, 0, 60),
])
def test_tek_yonlu_anahtarlar(anahtar, etkin, gevsek, siki):
    a = Ayar({anahtar: etkin})
    assert ag.degistir(a, anahtar, gevsek, simdi=T_1100).durum == ag.ERTELENDI
    assert a[anahtar] == etkin and ag.istenen_deger(a, anahtar) == gevsek
    assert ag.degistir(a, anahtar, siki, simdi=T_1100).durum == ag.HEMEN
    assert a[anahtar] == siki and ag.bekleyen(a) == {}


@pytest.mark.parametrize("anahtar,etkin,yeniler", [
    ("general.day_start_hour", 4, (0, 12, 5)),
    ("hedef.mod", "uyarlanir", ("elle", "plan")),
])
def test_iki_yonlu_anahtarlar_her_degisiklikte_ertelenir(anahtar, etkin, yeniler):
    for yeni in yeniler:
        a = Ayar({anahtar: etkin})
        assert ag.degistir(a, anahtar, yeni, simdi=T_1100).durum == ag.ERTELENDI
        assert a[anahtar] == etkin
    assert ag.degistir(Ayar({anahtar: etkin}), anahtar, etkin, simdi=T_1100).durum == ag.AYNI


def test_gun_baslangici_kendi_degisikligi_eski_saatle_hesaplanir():
    a = Ayar({"general.day_start_hour": 4})
    r = ag.degistir(a, "general.day_start_hour", 12, simdi=T_1100)
    assert r.gecerli == T_1100 + 17 * SAAT                               # yarin 04:00 (eski sinir)
    a2 = Ayar({"general.day_start_hour": 12})
    assert ag.degistir(a2, "break.need_break_daily_quota", 9, simdi=T_1100).gecerli == T_1100 + SAAT  # bugun 12:00


def test_birden_cok_bekleyen_ayni_anda_uygulanir():
    a = Ayar({"work.daily_goal_minutes": 240, "break.need_break_daily_quota": 3})
    ag.degistir(a, "work.daily_goal_minutes", 10, simdi=T_1100)
    ag.degistir(a, "break.need_break_daily_quota", 10, simdi=T_1100)
    assert set(ag.bekleyen(a)) == {"work.daily_goal_minutes", "break.need_break_daily_quota"}
    assert ag.uygula_vadesi_gelenler(a, T_1100 + 17 * SAAT - 1) == []
    assert sorted(ag.uygula_vadesi_gelenler(a, T_1100 + 17 * SAAT)) == ["break.need_break_daily_quota",
                                                                          "work.daily_goal_minutes"]
    assert a["work.daily_goal_minutes"] == 10 and a["break.need_break_daily_quota"] == 10 and ag.bekleyen(a) == {}


def test_kapsam_disi_anahtar_dogrudan_yazilir():
    a = Ayar({"general.theme": "dark"})
    assert ag.degistir(a, "general.theme", "light", simdi=T_1100) == (ag.HEMEN, None)
    assert a["general.theme"] == "light"


def test_sayi_olmayan_deger_gevsetme_sayilir():
    a = Ayar({"work.daily_goal_minutes": 240})
    assert ag.degistir(a, "work.daily_goal_minutes", "abc", simdi=T_1100).durum == ag.ERTELENDI
    assert a["work.daily_goal_minutes"] == 240


@pytest.mark.parametrize("bozuk", ["{", "[]", json.dumps({"work.daily_goal_minutes": {"deger": 5}}),
                                   json.dumps({"bilinmeyen": {"deger": 1, "gecerli": 0}}), 12])
def test_bozuk_bekleyen_kaydi_yok_sayilir(bozuk):
    a = Ayar({"work.daily_goal_minutes": 240, ag.BEKLEYEN_ANAHTARI: bozuk})
    assert ag.bekleyen(a) == {}
    assert ag.etkin_deger(a, "work.daily_goal_minutes", simdi=T_1100 + 10 ** 7) == 240


def test_bekleyeni_iptal():
    a = Ayar({"break.need_break_daily_quota": 3})
    ag.degistir(a, "break.need_break_daily_quota", 10, simdi=T_1100)
    assert ag.bekleyeni_iptal(a, "break.need_break_daily_quota") and ag.bekleyen(a) == {}
    assert not ag.bekleyeni_iptal(a, "break.need_break_daily_quota")
    assert ag.etkin_deger(a, "break.need_break_daily_quota", simdi=T_1100 + 10 ** 7) == 3


def test_metin_suclamasiz_ve_zamanli():
    m = ag.bekleyen_metni(T_1100 + 17 * SAAT)
    assert m == "Gevşeten değişiklik 13 Aralık 04:00 geçerli olur; sıkılaştıran değişiklikler hemen geçerli."


def test_gercek_settings_manager_ile_kalici(tmp_path):
    from database.db import Database
    from database.migrations import migrate
    from settings.manager import SettingsManager
    db = Database(str(tmp_path / "ayar.db"))
    migrate(db)
    try:
        s = SettingsManager(db)
        assert s.get("break.kapali_asim_ust_sinir_dk") == 15
        assert ag.degistir(s, "break.kapali_asim_ust_sinir_dk", 0, simdi=T_1100).durum == ag.ERTELENDI
        assert ag.degistir(s, "work.daily_goal_minutes", 300, simdi=T_1100).durum == ag.HEMEN
        s2 = SettingsManager(db)                                         # yeniden acilinca bekleyen korunur
        assert s2.get("break.kapali_asim_ust_sinir_dk") == 15 and s2.get("work.daily_goal_minutes") == 300
        assert ag.bekleyen(s2, "break.kapali_asim_ust_sinir_dk")["deger"] == 0
        assert ag.etkin_deger(s2, "break.kapali_asim_ust_sinir_dk", simdi=T_1100 + 17 * SAAT) == 0
        assert SettingsManager(db).get("break.kapali_asim_ust_sinir_dk") == 0
    finally:
        db.close()
