"""Bagimsiz inceleme Y3: zorlama seviyesi ve Ayarlar'daki gevsetilebilir alanlar tek tikla aninda gevsemez.
Sikilastirma hemen, gevsetme sonraki mantiksal gunden itibaren (core/ayar_gevsetme, DEGISIKLIKLER.md)."""
import os

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QSettings

from core import ayar_gevsetme as ag
from core import guvenli_saat as gs
from database.db import Database
from database.migrations import migrate
from settings.manager import SettingsManager

SIMDI = 1_766_217_600          # 2025-12-20 11:00 +03 civari; yalniz goreli kullaniliyor


class _SahteSayfa:
    def __init__(self, ayarlar, services=None):
        self._ayarlar = ayarlar
        self.services = services
        self.yenilendi = 0

    def zorlama_seviyesi(self):
        return str(ag.etkin_deger(self._ayarlar, ag.SEVIYE_ANAHTARI, "orta"))

    def yenile(self):
        self.yenilendi += 1


@pytest.fixture
def qayar(tmp_path):
    return QSettings(os.path.join(str(tmp_path), "a.ini"), QSettings.IniFormat)


@pytest.fixture
def saat(monkeypatch):
    an = {"t": SIMDI}
    monkeypatch.setattr(gs, "_varsayilan", gs.TekSaat(lambda: an["t"]))
    return an


def test_seviye_dusurme_ertelenir_yukseltme_hemen(qayar, saat, monkeypatch):
    from ui.pages import program_dialoglari as pd
    mesajlar = []
    monkeypatch.setattr(pd, "bilgi_goster", lambda ust, metin, baslik="Program": mesajlar.append(metin))
    sayfa = _SahteSayfa(qayar)
    pd.seviye_kaydet(sayfa, "siki")                    # yukseltme: hemen
    assert sayfa.zorlama_seviyesi() == "siki" and mesajlar == []
    pd.seviye_kaydet(sayfa, "orta")                    # dusurme: ertelenir, engel surmeye devam eder
    assert sayfa.zorlama_seviyesi() == "siki"
    assert len(mesajlar) == 1 and "itibarıyla geçerli olur" in mesajlar[0]
    gecerli = ag.bekleyen(qayar, ag.SEVIYE_ANAHTARI)["gecerli"]
    assert gecerli - SIMDI >= ag.BEKLEME_SN
    saat["t"] = gecerli - 1
    assert sayfa.zorlama_seviyesi() == "siki"
    saat["t"] = gecerli
    assert sayfa.zorlama_seviyesi() == "orta"            # vadesi gelince kendiliginden


def test_program_servisi_ve_kilit_ertelenen_seviyeyi_okumaz(qayar, saat, monkeypatch):
    from ui.pages import program_dialoglari as pd, program_mola_kilidi as pmk
    monkeypatch.setattr(pd, "bilgi_goster", lambda *a, **k: None)
    sayfa = _SahteSayfa(qayar)
    pd.seviye_kaydet(sayfa, "siki")
    pd.seviye_kaydet(sayfa, "hafif")
    assert pmk._seviye(qayar) == "siki"


def test_ayarlar_formu_gevsetmeyi_erteler_sikilastirmayi_hemen_yazar(tmp_path, saat):
    db = Database(os.path.join(str(tmp_path), "t.db")); migrate(db)
    sm = SettingsManager(db)
    once = ag.anlik_degerler(sm)
    sm.set("work.daily_goal_minutes", 120)             # 240 -> 120: gevsetme
    sm.set("break.need_break_daily_quota", 1)          # 2 -> 1: sikilastirma
    sonuc = dict(ag.sonradan_uygula(sm, once))
    assert sonuc["work.daily_goal_minutes"].durum == ag.ERTELENDI
    assert sonuc["break.need_break_daily_quota"].durum == ag.HEMEN
    assert sm.get("work.daily_goal_minutes") == 240 and sm.get("break.need_break_daily_quota") == 1
    saat["t"] = sonuc["work.daily_goal_minutes"].gecerli
    assert ag.uygula_vadesi_gelenler(sm) == ["work.daily_goal_minutes"]
    assert sm.get("work.daily_goal_minutes") == 120


def test_degismeyen_alan_bekleyen_istegi_iptal_etmez(tmp_path, saat):
    db = Database(os.path.join(str(tmp_path), "t.db")); migrate(db)
    sm = SettingsManager(db)
    once = ag.anlik_degerler(sm)
    sm.set("work.daily_goal_minutes", 100)
    ag.sonradan_uygula(sm, once)
    once = ag.anlik_degerler(sm)                       # form yeniden kaydedildi, hedef alanina dokunulmadi
    ag.sonradan_uygula(sm, once)
    assert ag.bekleyen(sm, "work.daily_goal_minutes")["deger"] == 100


def test_gun_baslangicini_degistirmek_kendi_gecerliligini_one_cekemez(tmp_path, saat):
    db = Database(os.path.join(str(tmp_path), "t.db")); migrate(db)
    sm = SettingsManager(db)
    once = ag.anlik_degerler(sm)
    gun_bas_once = sm.get("general.day_start_hour")
    sm.set("general.day_start_hour", 12)
    sm.set("work.daily_goal_minutes", 60)
    sonuc = dict(ag.sonradan_uygula(sm, once, gun_bas_saati=gun_bas_once))
    beklenen = ag.gecerlilik_ani(SIMDI, 4)               # eski (yururlukteki) 04:00 kuralina gore
    assert sonuc["work.daily_goal_minutes"].gecerli == beklenen
    assert "general.day_start_hour" not in sonuc and sm.get("general.day_start_hour") == 12   # KARAR: hemen
