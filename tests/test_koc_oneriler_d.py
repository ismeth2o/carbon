"""Koc onerileri Paket D: kullanicinin engelleme listesi (KORUMALI listeden ayri; sistem surecleri eklenemez).

Mevcut arayuz (Ayarlar > Oyun engelleyici: Ekle / Çıkar / Sıfırla) ve motor kullanilir; KORUMALI liste DEGISMEDI.
"""
import pytest

from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


@pytest.fixture
def motor():
    return mt.EngelMotoru(Ayar())


def test_kullanici_valorant_ve_riot_ekler_cikarir(motor):
    assert "riotclientservices.exe" in motor.hedefler()               # varsayilanda var
    ok, mesaj = motor.hedef_ekle("VALORANT.exe")
    assert ok and "valorant.exe" in motor.hedefler()
    assert motor.hedef_ekle("RiotClientServices.exe")[0] is False      # zaten listede
    assert motor.hedef_cikar("RiotClientServices.exe") and "riotclientservices.exe" not in motor.hedefler()
    assert motor.hedef_ekle("RiotClientServices.exe")[0]
    assert motor.ayarlar["hedefler"] == motor.hedefler()                 # kullanici listesi ayarda, KORUMALI ayri


@pytest.mark.parametrize("ad", ["explorer.exe", "csrss.exe", "svchost.exe", "python.exe", "pythonw.exe",
                                "python3.11.exe", "claude.exe", "CLAUDE.EXE", "winlogon.exe", "lsass.exe", "cmd.exe",
                                "powershell.exe", "taskmgr.exe"])
def test_sistem_surecleri_eklenemez(motor, ad):
    ok, mesaj = motor.hedef_ekle(ad)
    assert not ok and "sistem programı" in mesaj
    assert sr.ad_normalize(ad) not in motor.hedefler()


@pytest.mark.parametrize("ad", ["C:\\Windows\\explorer.exe", "../oyun.exe", "oyun", "", "a" * 120 + ".exe"])
def test_gecersiz_adlar(motor, ad):
    assert motor.hedef_ekle(ad)[0] is False


def test_ayar_elle_bozulsa_da_korumali_hedef_olmaz():
    m = mt.EngelMotoru(Ayar(hedefler=["explorer.exe", "valorant.exe", "python.exe"]))
    assert m.hedefler() == ["valorant.exe"]


def test_riskli_program_onay_ister(motor):
    assert motor.hedef_ekle("chrome.exe")[0] is False                   # onay fonksiyonu yok
    assert motor.hedef_ekle("chrome.exe", onay_f=lambda m: True)[0]
