"""Oyun engelleyici motoru: varsayilan hedefler, sinirlar, metinler ve kucuk bicim yardimcilari."""
from . import surecler as sr


VARSAYILAN_HEDEFLER = (
    "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "riotclientservices.exe", "riotclientux.exe",
    "leagueclient.exe", "battle.net.exe", "eadesktop.exe", "origin.exe", "upc.exe", "ubisoftconnect.exe",
    "galaxyclient.exe", "xboxpcapp.exe",
)
GORUNEN_ADLAR = {
    "steam.exe": "Steam", "steamwebhelper.exe": "Steam", "epicgameslauncher.exe": "Epic Games",
    "riotclientservices.exe": "Riot Client", "riotclientux.exe": "Riot Client", "leagueclient.exe": "League of Legends",
    "battle.net.exe": "Battle.net", "eadesktop.exe": "EA app", "origin.exe": "Origin", "upc.exe": "Ubisoft Connect",
    "ubisoftconnect.exe": "Ubisoft Connect", "galaxyclient.exe": "GOG Galaxy", "xboxpcapp.exe": "Xbox",
}
YUKSEK, ORTA = "siki", "orta"
TEKRAR_SN = 30                    # ayni PID icin en fazla 1 kapatma denemesi / 30 sn
RED_SINIRI = 3                    # ayni surec (PID) 3 kez erisim reddi verirse "kapatilamiyor" sayilir
IZIN_PENCERE_SN = 86400           # acil izin hakki bu kadar saniyelik kayan pencerede sayilir
BEKLEYEN_METNI = "Bu değişiklik bugünkü hedef bitince geçerli olur."
GEVSEYEBILEN = ("acik", "yalniz_yuksek", "uyari_sn", "izin_dk", "izin_hakki", "hedefler")
OLAY_ADI = "uygulama_engellendi"
EYLEM_KAPATILDI, EYLEM_IZIN, EYLEM_KAPATILAMADI = "kapatildi", "izin", "kapatilamadi"
# (anahtar, varsayilan, alt, ust)
SAYISAL = {"uyari_sn": (10, 3, 120), "izin_dk": (15, 1, 120), "izin_hakki": (1, 0, 5)}


def _hedef_listesi(v):
    """Ayardaki liste -> dogrulanmis, tekrarsiz, kucuk harfli adlar (korumali/gecersiz ad hedef olmaz)."""
    if isinstance(v, str):
        v = [x for x in v.split(",")]
    if not isinstance(v, (list, tuple)):
        v = VARSAYILAN_HEDEFLER
    sonuc = []
    for ad in v:
        ok, normal = sr.hedef_ad_dogrula(ad)
        if ok and normal not in sonuc:              # ayar elle bozulsa bile korumali ad hedef olmaz
            sonuc.append(normal)
    return sonuc


def gorunen_ad(exe):
    return GORUNEN_ADLAR.get(sr.ad_normalize(exe), sr.ad_normalize(exe))


def _bool(v, varsayilan):
    if v is None:
        return varsayilan
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "evet", "on", "acik")
