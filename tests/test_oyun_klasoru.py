"""Oyun engelleyici: bilinen oyun kutuphanelerinden calisan surecler exe adindan bagimsiz yakalanir (adi degistirilmis
steam kopyasi, baslatici kapandiktan sonra calisan oyun); yol kapatma aninda yeniden dogrulanir; korumali adlar ve
uygulamanin kendisi asla hedef olmaz. Yol bilgisi olmayan saglayicida (tasklist yedegi) eski davranis."""
from types import SimpleNamespace

from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr
from tests.test_oyun_engelleyici import KENDI_PID, Ayar, Saat

ORTAM = {"ProgramFiles": r"C:\Program Files", "ProgramFiles(x86)": r"C:\Program Files (x86)", "SystemDrive": "C:"}
VDF = '"libraryfolders"\n{\n "0" { "path" "C:\\\\Program Files (x86)\\\\Steam" }\n "1" { "path" "E:\\\\Oyunlar\\\\Steam" }\n}'


def test_oyun_kokleri_varsayilanlar_ve_steam_ek_kutuphaneleri():
    k = sr.oyun_kokleri(ORTAM, lambda y: VDF if "libraryfolders" in y and "(x86)" in y else None)
    assert r"c:\program files (x86)\steam\steamapps\common" in k
    assert r"e:\oyunlar\steam\steamapps\common" in k                      # ek kutuphane
    assert r"c:\riot games" in k and r"c:\xboxgames" in k and r"c:\program files\epic games" in k
    assert len(k) == len(set(k))
    # kotu / eksik girdiler cokertmez
    assert sr.oyun_kokleri({}, lambda y: None, suruculer=None, steam_yolu=None) == ()
    assert sr.oyun_kokleri(ORTAM, lambda y: (_ for _ in ()).throw(OSError("x")))


def test_baska_surucudeki_steam_ve_kutuphaneler_bulunur():
    """B1: Steam D:'ye, oyunlar E:'ye kurulu olsa da (Program Files'ta Steam yokken) kutuphaneler bulunur."""
    vdf_d = '"libraryfolders" { "0" { "path" "D:\\\\Steam" } "1" { "path" "F:\\\\Kutuphane" } }'
    okunan = []

    def oku(y):
        okunan.append(y)
        return vdf_d if y == r"d:\steam\steamapps\libraryfolders.vdf" else None
    k = sr.oyun_kokleri(ORTAM, oku, suruculer=lambda: ["C:\\", "D:\\", "E:\\"], steam_yolu=lambda: "G:/Oyun/Steam")
    for beklenen in (r"d:\steam\steamapps\common", r"e:\steamlibrary\steamapps\common", r"e:\epic games",
                     r"f:\kutuphane\steamapps\common", r"g:\oyun\steam\steamapps\common"):
        assert beklenen in k, beklenen
    assert sr.oyun_klasorunde_mi(r"E:\SteamLibrary\steamapps\common\Oyun\oyun_kopya.exe", k)
    assert r"g:\oyun\steam\steamapps\libraryfolders.vdf" in okunan and len(okunan) == len(set(okunan))
    assert len(k) == len(set(k))
    # surucu listesi / kayit defteri okunamazsa varsayilanlar yine doner
    patla = lambda: (_ for _ in ()).throw(OSError("x"))                   # noqa: E731
    assert sr.oyun_kokleri(ORTAM, lambda y: None, suruculer=patla, steam_yolu=patla) == \
        sr.oyun_kokleri(ORTAM, lambda y: None, suruculer=None, steam_yolu=None)


def test_oyun_klasorunde_mi_yalniz_alt_agac():
    k = sr.oyun_kokleri(ORTAM, lambda y: None)
    assert sr.oyun_klasorunde_mi(r"C:\Program Files (x86)\Steam\steamapps\common\Oyun\bin\oyun.exe", k)
    assert sr.oyun_klasorunde_mi(r"\\?\C:\Riot Games\VALORANT\live\VALORANT.exe", k)
    assert not sr.oyun_klasorunde_mi(r"C:\Program Files (x86)\Steam\steamapps\commonX\a.exe", k)   # onek degil klasor
    assert not sr.oyun_klasorunde_mi(r"C:\Users\ali\Desktop\notepad.exe", k)
    assert not sr.oyun_klasorunde_mi("", k) and not sr.oyun_klasorunde_mi(r"C:\x.exe", ())


class KlasorluSurecler:
    def __init__(self, adlilar=(), klasordekiler=()):
        self.adlilar, self.klasordekiler = list(adlilar), list(klasordekiler)
        self.kapatilan = []

    def listele(self, adlar=None):
        return [(p, e) for p, e in self.adlilar if adlar is None or e in adlar]

    def oyun_klasoru_surecleri(self):
        return list(self.klasordekiler)

    def kapat(self, pid, exe):
        self.kapatilan.append(("ad", pid, exe))
        return sr.KAPATILDI

    def kapat_klasor(self, pid, exe):
        self.kapatilan.append(("klasor", pid, exe))
        self.klasordekiler = [(p, e) for p, e in self.klasordekiler if p != pid]
        return sr.KAPATILDI


def _motor(surecler, seviye="siki"):
    durum = {"seviye": seviye, "hedef": {"hedef_dk": 120, "yapilan_dk": 30}}
    m = mt.EngelMotoru(Ayar(), durum_f=lambda: durum, surecler=surecler, bugun_f=lambda: "2026-12-02", saat=Saat(),
                       kendi_pid=KENDI_PID, kayitci=lambda s: None, yayinci=lambda o, y: None)
    m.degerlendir()
    return SimpleNamespace(m=m, durum=durum)


def test_adi_degistirilmis_oyun_klasor_yoluyla_yakalanir_ve_kapatilir():
    s = KlasorluSurecler(adlilar=[(10, "steam.exe")], klasordekiler=[(10, "steam.exe"), (20, "oyunum_yeni_ad.exe"),
                                                                     (30, "cmd.exe"), (KENDI_PID, "carbon.exe")])
    c = _motor(s)
    yeni = c.m.tara()
    assert sorted(yeni) == [(10, "steam.exe"), (20, "oyunum_yeni_ad.exe")]   # korumali ad ve uygulamanin kendisi yok
    assert "oyunum_yeni_ad.exe (oyun klasöründen çalışan)" in c.m.bekleyen_adlar()
    sonuc = c.m.bekleyenleri_kapat()
    assert ("klasor", 20, "oyunum_yeni_ad.exe") in s.kapatilan                 # yolu yeniden dogrulayan kapatma
    assert ("ad", 10, "steam.exe") in s.kapatilan                              # adla bulunan eski yoldan
    assert {r for _, _, r in sonuc} == {sr.KAPATILDI}


def test_engel_gerekmezse_klasor_taranmaz():
    s = KlasorluSurecler(klasordekiler=[(20, "oyun.exe")])
    c = _motor(s, seviye="hafif")
    assert c.m.tara() == [] and s.kapatilan == []


def test_yol_bilmeyen_saglayici_eski_davranis():
    class YalnizAd:
        def listele(self, adlar=None):
            return [(10, "steam.exe")]

        def kapat(self, pid, exe):
            return sr.KAPATILDI
    c = _motor(YalnizAd())
    assert c.m.tara() == [(10, "steam.exe")]
