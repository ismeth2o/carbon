"""Telefon ucunun saf parcalari: adres sorgulari, saat kaydirma ve sikistirilmis gecmis govdesi (HTTP ve servis yok)."""
import json
import re
import zlib
from datetime import date, datetime, timedelta
from urllib.parse import parse_qsl

GECMIS_SURUM = 1
GECMIS_EN_FAZLA_GUN = 120
GECMIS_EN_BUYUK = 60 * 1024                # sikistirilmis govde (sifrelemeden once) ust siniri
_TARIH_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ADET_RE = re.compile(r"[0-9]{1,3}")


def _kaydir(metin, sn):
    """ISO-8601 (saat dilimli) zamani sn saniye kaydirir; cozulemeyen deger aynen kalir (dis_oturum_ekle reddeder)."""
    if not isinstance(metin, str) or len(metin) > 40:
        return metin
    try:
        dt = datetime.fromisoformat(metin)
        return (dt + timedelta(seconds=sn)).isoformat() if dt.tzinfo is not None else metin
    except (ValueError, OverflowError):
        return metin


def oturum_kaydir(o, sn):
    """Telefon oturumunun (basladi, bitti, araliklar) kopyasi, zamanlari sn saniye kaydirilmis (B3)."""
    k = dict(o)
    k["basladi"], k["bitti"] = _kaydir(o.get("basladi"), sn), _kaydir(o.get("bitti"), sn)
    if isinstance(o.get("araliklar"), list):
        k["araliklar"] = [[_kaydir(x, sn) for x in a] if isinstance(a, list) else a for a in o["araliklar"]]
    return k


def program_sorgusu(sorgu):
    """'' | 'hafta=YYYY-MM-DD' -> (True, hafta | None). Yalniz bu anahtar, en cok bir kez; gecersizse (False, None)."""
    if not sorgu:
        return True, None
    try:
        cift = parse_qsl(sorgu, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
    except ValueError:
        return False, None
    if len(cift) != 1 or cift[0][0] != "hafta" or not _TARIH_RE.fullmatch(cift[0][1]):
        return False, None
    try:
        date.fromisoformat(cift[0][1])
    except ValueError:
        return False, None
    return True, cift[0][1]


def gecmis_sorgusu(sorgu):
    """'bas=YYYY-MM-DD&adet=N' -> (bas | None, adet). Yalniz bu iki anahtar, her biri en cok bir kez; gecersizse None."""
    try:
        cift = parse_qsl(sorgu or "", keep_blank_values=True, strict_parsing=bool(sorgu), max_num_fields=4)
    except ValueError:
        return None
    anahtarlar = [k for k, _ in cift]
    if len(set(anahtarlar)) != len(anahtarlar) or not set(anahtarlar) <= {"bas", "adet"}:
        return None
    s = dict(cift)
    bas, adet = s.get("bas"), GECMIS_EN_FAZLA_GUN
    if bas is not None:
        if not _TARIH_RE.fullmatch(bas):
            return None
        try:
            date.fromisoformat(bas)
        except ValueError:
            return None
    if "adet" in s:
        if not _ADET_RE.fullmatch(s["adet"]):
            return None
        adet = int(s["adet"])
        if not 1 <= adet <= GECMIS_EN_FAZLA_GUN:
            return None
    return bas, adet


class GecmisGovdesi:
    """GET /v2/gecmis cevabi: veri ANA is parcaciginda toplanmistir (durum_api.gecmis_gunleri); JSON + zlib ve boyut
    kirpma govde_uret() ile ISTEK is parcaciginda yapilir (ana is parcacigi sikistirma beklemez)."""
    __slots__ = ("veri", "uretim", "sinir")

    def __init__(self, veri, uretim, sinir=None):
        self.veri, self.uretim, self.sinir = veri, int(uretim), sinir

    @staticmethod
    def _gun(g):
        o = {"g": g["g"], "d": dict(g["d"]), "s": [int(round(x / 60)) for x in g["saatlik_sn"]],
             "k": list(g["k"]), "t": int(g["t"])}
        # Istege bagli: ders bazli saat dagilimi, dakika; eski telefon bilinmeyen anahtari yok sayar
        sd = {k: [int(round(x / 60)) for x in v] for k, v in (g.get("saatlik_ders_sn") or {}).items()}
        sd = {k: v for k, v in sd.items() if any(v)}
        if sd:
            o["sd"] = sd
        return o

    def nesne(self, n=None):
        """Ilk n gunun duz nesnesi; kirpilan gun varsa `sonraki` = ilk kirpilan gun."""
        v = self.veri
        gunler = [self._gun(g) for g in v["gunler"]]
        n = len(gunler) if n is None else n
        return {"surum": GECMIS_SURUM, "uretim": self.uretim, "gun_baslangic_saati": v["gun_baslangic_saati"],
                "gunluk_hedef_sn": v["gunluk_hedef_sn"], "dersler": v["dersler"], "gunler": gunler[:n],
                "sonraki": gunler[n]["g"] if n < len(gunler) else v["sonraki"]}

    def govde_uret(self):
        """zlib(UTF-8 JSON) <= sinir bayt. Sigmazsa gun sayisi orantili azaltilir (en az 1 gun); tek gun bile
        sigmiyorsa ValueError (bos sayfa + sonraki = sonsuz dongu olurdu)."""
        sinir = self.sinir or GECMIS_EN_BUYUK
        n = len(self.veri["gunler"])
        while True:
            duz = json.dumps(self.nesne(n), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            z = zlib.compress(duz, 9)
            if len(z) <= sinir:
                return z
            if n <= 1:
                raise ValueError("geçmiş cevabı sınırı aşıyor")
            n = max(1, min(n - 1, int(n * sinir / len(z) * 0.9)))
