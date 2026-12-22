"""POST /v2/engel-olaylari: telefondaki engel kirilmalari (telefon veri/EngelOlayi.kt). Qt'siz.

Engel cihaz yoneticisi olmayan bir uygulamada tam kapatilamaz (Zorla durdur, VPN'i kesmek, Ozel DNS...). Telefon engel
etkinken olan kirilmalari kalici bir deftere yazar ve esitlemede buraya gonderir; PC kimlikle idempotent saklar ve
yeni olanlari telefon kartinin olay seridinde notr bir dille gosterir ("Telefonda engel 14:05'te kapandi (VPN kesildi)").

Govde (baska anahtar yok): {olaylar: [{kimlik: kucuk harfli UUID, tur: zorla_durdurma|vpn_kesildi|ozel_dns|vpn_izni_yok,
an: "YYYY-MM-DDTHH:MM:SS+HH:MM" (ya da Z), neden: ders|takvim|elle|null}]} en cok EN_FAZLA olay; her olayda tam bu dort
anahtar. Bicim hatasi 400 {hata: gecersiz_govde} (hicbir olay yazilmaz). Basari 200 {tamam: true, alinan: [kimlik]}:
yeni yazilan ve daha once alinmis olanlar (telefon ikisini de defterinden duser). Yazilamayan (beklenmeyen veritabani
hatasi) olay alinan'da yer almaz; telefon sonraki esitlemede yeniden gonderir. Ayni kimlik ikinci kez yazilmaz.
Yalniz esli telefon ulasir (Denetleyici muhur dogrulamasi); muhur, dolgu ve cevap muhuru diger /v2 uclariyla ayni yoldan.
"""
import json
import logging
import re
import sqlite3
from datetime import datetime

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

YOL = "/v2/engel-olaylari"
TABLO = "ek_telefon_esitleme_engel_olay"
SEMA = (f"CREATE TABLE IF NOT EXISTS {TABLO} (kimlik TEXT PRIMARY KEY, tur TEXT NOT NULL, an TEXT NOT NULL, "
        f"neden TEXT, alindi TEXT NOT NULL)")
EN_FAZLA = 50                                      # tek istekte (telefon Protokol.ENGEL_OLAY_EN_COK)
# Tablo yalniz tekrar gonderimi tanimak icin: telefon alinan olayi defterinden duser, alinmamis olani (en cok 100, 60 gun)
# yeniden gonderir. En yeni SAKLANAN kayit yeter; fazlasi budanir (tablo sinirsiz buyumez).
SAKLANAN = 1000
BUDAMA_PARTISI = 500
TURLER = ("zorla_durdurma", "vpn_kesildi", "ozel_dns", "vpn_izni_yok")
NEDENLER = ("ders", "takvim", "elle")
ANAHTARLAR = frozenset(("kimlik", "tur", "an", "neden"))
_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_AN_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})")
GECERSIZ = (400, {"hata": "gecersiz_govde"})


def _an(deger):
    """Saat dilimli ISO-8601 metni -> epoch sn | None (bicim disi, dilimsiz ya da tarih gecersiz)."""
    if not isinstance(deger, str) or not _AN_RE.fullmatch(deger):
        return None
    try:
        dt = datetime.fromisoformat(deger.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None or not 2020 <= dt.year <= 2100:
        return None
    return int(dt.timestamp())


def dogrula(govde):
    """Ham govde -> [{kimlik, tur, an (metin), an_sn, neden}] | None (gecersiz). Ayni kimlik birden cok kez gelirse ilki
    kalir (idempotent)."""
    try:
        veri = json.loads(govde.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError, AttributeError):
        return None
    if not isinstance(veri, dict) or set(veri) != {"olaylar"} or not isinstance(veri["olaylar"], list):
        return None
    if len(veri["olaylar"]) > EN_FAZLA:
        return None
    sonuc, gorulen = [], set()
    for o in veri["olaylar"]:
        if not isinstance(o, dict) or set(o) != ANAHTARLAR:
            return None
        kimlik, tur, neden = o["kimlik"], o["tur"], o["neden"]
        if not isinstance(kimlik, str) or not _UUID_RE.fullmatch(kimlik):
            return None
        if not isinstance(tur, str) or tur not in TURLER:
            return None
        if neden is not None and (not isinstance(neden, str) or neden not in NEDENLER):
            return None
        an_sn = _an(o["an"])
        if an_sn is None:
            return None
        if kimlik in gorulen:
            continue
        gorulen.add(kimlik)
        sonuc.append({"kimlik": kimlik, "tur": tur, "an": o["an"], "an_sn": an_sn, "neden": neden})
    return sonuc


def budama(servis):
    """En yeni SAKLANAN olay kalir, eskileri silinir (bir cagrida en cok BUDAMA_PARTISI). Silme yoksa / hata: dokunulmaz.
    Donus: silinen sayi."""
    sil = getattr(servis, "_ek_sil", None)
    if sil is None:
        return 0
    try:
        fazla = servis._ek_bul(TABLO, None, SAKLANAN + BUDAMA_PARTISI)[SAKLANAN:]   # en yeniden eskiye
        for r in fazla:
            sil(TABLO, {"kimlik": r["kimlik"]})
        return len(fazla)
    except Exception as e:                                 # noqa: BLE001  (budama alimi bozmaz)
        _log.warning("engel olayı tablosu budanamadı: %s", e)
        return 0


def engel_olaylari_yolu(servis, metot, sorgu, govde):
    """EsitlemeServisi.isle'den (ANA is parcacigi). servis: _ek_ekle, _ek_bul, saat, engel_olay_dinleyici."""
    if metot != "POST":
        return 405, {"hata": "metot"}
    if sorgu:
        return 400, {"hata": "gecersiz_sorgu"}
    olaylar = dogrula(govde)
    if olaylar is None:
        return GECERSIZ
    from .servis import _iso
    alinan, yeniler = [], []
    for o in olaylar:
        try:
            if servis._ek_bul(TABLO, {"kimlik": o["kimlik"]}, 1):
                alinan.append(o["kimlik"])                 # daha once alinmis: yeniden yazilmaz/gosterilmez
                continue
            servis._ek_ekle(TABLO, {"kimlik": o["kimlik"], "tur": o["tur"], "an": o["an"], "neden": o["neden"],
                                    "alindi": _iso(servis.saat())})
        except sqlite3.IntegrityError:                     # ayni anda yazilmis: alinmis say
            alinan.append(o["kimlik"])
            continue
        except Exception as e:                             # noqa: BLE001  (gecici: telefon yeniden gonderir)
            _log.warning("engel olayı yazılamadı: %s", e)
            continue
        alinan.append(o["kimlik"])
        yeniler.append(o)
    if yeniler:
        budama(servis)
    dinleyici = getattr(servis, "engel_olay_dinleyici", None)
    if yeniler and callable(dinleyici):
        try:
            dinleyici([{"tur": o["tur"], "an": o["an_sn"], "neden": o["neden"]} for o in yeniler])
        except Exception as e:                             # noqa: BLE001  (gosterim hatasi alimi bozmaz)
            _log.warning("engel olayı gösterilemedi: %s", e)
    return 200, {"tamam": True, "alinan": alinan}
