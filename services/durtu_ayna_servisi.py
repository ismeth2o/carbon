"""Haftalik ayna (Asama 3, fikir 4): telefondan gelen gunluk durtu ozetlerinin PC deposu ve ozeti. Qt'siz, saf Python.

Telefon `POST /v2/durtuler` ile son 7 gunun `DurtuAyna.gunluk` ozetini gonderir (sozlesme docs/ASAMA3_SOZLESME.md):
    {"gunler": [{"tarih": "YYYY-MM-DD", "saatler": [24 tamsayi], "derse_donen": tamsayi}, ...]}
Yalniz gun basina saat basi SAYI gelir; uygulama adi, an, icerik gelmez ve saklanmaz.

Depo: SettingsManager benzeri get/set nesnesinde TEK anahtar. Telefon eklentisi kendi ad alanina (`baglam.ayarlar`,
anahtar AYAR) yazar; Haftam sayfasi ayni degeri genel ayarlardan tam adla (TAM_AYAR) okur. Bicim:
    {"gunler": {"YYYY-MM-DD": {"s": [24 tamsayi], "d": derse_donen}}, "son": "YYYY-MM-DD"}
Ayni tarih yeniden gelirse USTUNE YAZILIR (idempotent). GUN_SAKLA gunden eski kayit budanir.

Dogrulama katidir (agdan gelen her alan; kullanicinin kendi durtusu de "saldirgan" sayilir): govde nesne, yalniz
`gunler`, en cok EN_FAZLA_GUN gun, her gun tam olarak uc anahtar, tarih ISO ve PC bugunune gore son 8 gun icinde
(gelecek yok), `saatler` tam 24 tamsayi (bool degil) 0..SAAT_UST, `derse_donen` 0..toplam, ayni tarih iki kez yok.
Tek alan bozuksa istegin tamami reddedilir (hicbir sey yazilmaz).

PC bugunu iki saatten (core/guvenli_saat): ust sinir `gec` saatin gunu, alt sinir `erken` saatin gunu - 7. Ayna bir
engel degildir; yanlis veri yalniz kullanicinin kendi aynasini bozar, engeli kaldirmaz.
"""
import json
import re
from datetime import date, datetime, timedelta, timezone

AYAR = "durtu_ayna"                                    # telefon_esitleme eklentisinin ad alani icinde
TAM_AYAR = "eklenti.telefon_esitleme." + AYAR          # genel ayarlardan okuma (Haftam sayfasi)
EN_FAZLA_GUN = 8
PENCERE_GUN = 8                                         # bugun dahil kabul edilen gun sayisi
GUN_SAKLA = 35
EN_FAZLA_KAYIT = 40                                     # depoda en cok bu kadar gun (budamaya ek emniyet)
SAAT_UST = 500
GUN_KISA = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
_TZ = timezone(timedelta(hours=3))
_TARIH_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_GUN_ALANLARI = {"tarih", "saatler", "derse_donen"}

BOS_METIN = "Telefon eşleşince dürtü haritası burada görünür."
YOK_CUMLESI = "Son 7 günde yakalanan dürtü yok."
ESKI_GUN = 1                                           # son esitleme bundan eskiyse (gun) harita eksik olabilir
_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
          "Aralık")


class GecersizDurtu(ValueError):
    """Govde sozlesmeye uymuyor (cevap 400 {"hata": "gecersiz"})."""


def _tam(x, alt, ust):
    return type(x) is int and alt <= x <= ust


def _tekil_nesne(ciftler):
    """json object_pairs_hook: ayni anahtar iki kez gelirse reddet (son deger sessizce kazanmasin)."""
    sonuc = {}
    for k, v in ciftler:
        if k in sonuc:
            raise GecersizDurtu("yinelenen anahtar")
        sonuc[k] = v
    return sonuc


def govde_coz(govde):
    """Ham bayt -> nesne. Bozuk UTF-8/JSON, cok derin yapi, yinelenen anahtar -> GecersizDurtu."""
    try:
        return json.loads(govde.decode("utf-8"), object_pairs_hook=_tekil_nesne)
    except GecersizDurtu:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError, AttributeError) as e:
        raise GecersizDurtu("okunamadı") from e


def dogrula(veri, alt, ust):
    """veri: cozulmus govde; alt/ust: kabul edilen ilk/son tarih (date, dahil). -> [(tarih_iso, saatler, donen)].
    Uymayan her sey GecersizDurtu."""
    if not isinstance(veri, dict) or set(veri) != {"gunler"}:
        raise GecersizDurtu("govde")
    gunler = veri["gunler"]
    if not isinstance(gunler, list) or len(gunler) > EN_FAZLA_GUN:
        raise GecersizDurtu("gunler")
    sonuc, gorulen = [], set()
    for g in gunler:
        if not isinstance(g, dict) or set(g) != _GUN_ALANLARI:
            raise GecersizDurtu("gun")
        t = g["tarih"]
        if not isinstance(t, str) or not _TARIH_RE.fullmatch(t):
            raise GecersizDurtu("tarih")
        try:
            d = date.fromisoformat(t)
        except ValueError as e:
            raise GecersizDurtu("tarih") from e
        if not alt <= d <= ust or t in gorulen:
            raise GecersizDurtu("tarih")
        gorulen.add(t)
        saatler = g["saatler"]
        if not isinstance(saatler, list) or len(saatler) != 24 or not all(_tam(x, 0, SAAT_UST) for x in saatler):
            raise GecersizDurtu("saatler")
        if not _tam(g["derse_donen"], 0, sum(saatler)):
            raise GecersizDurtu("derse_donen")
        sonuc.append((t, list(saatler), g["derse_donen"]))
    return sonuc


def en_zor_saat(matris):
    """7x24 matristen en cok durtunun geldigi saat (esitlikte erken saat); hic yoksa None (telefon DurtuAyna ile ayni)."""
    toplam = [0] * 24
    for satir in matris:
        for h in range(24):
            toplam[h] += satir[h] if h < len(satir) else 0
    en = max(toplam)
    return None if en <= 0 else toplam.index(en)


def cumle(toplam, engelde, derse_donen, zor):
    """Telefondaki DurtuAyna.cumle ile birebir ayni metin (suclamayan tek cumle)."""
    if toplam == 0:
        return YOK_CUMLESI
    s = f"Son 7 günde {toplam} dürtü. {engelde} tanesi engelde kaldı, {derse_donen} tanesi derse döndü."
    if zor is not None:
        s += f" En zor saat: {zor:02d}–{(zor + 1) % 24:02d}."
    return s


def eskime_notu(son_esitleme, bugun):
    """Telefon bir suredir esitlenmediyse gri not (yoksa ''): harita o gunden sonrasini bilmez; 'dürtü yok' cumlesi
    tek basina yaniltici olur. son_esitleme: 'YYYY-MM-DD' | None, bugun: date."""
    if not isinstance(son_esitleme, str) or not _TARIH_RE.fullmatch(son_esitleme):
        return ""
    try:
        son = date.fromisoformat(son_esitleme)
    except ValueError:
        return ""
    if (bugun - son).days <= ESKI_GUN:
        return ""
    return f"Son eşitleme {son.day} {_AYLAR[son.month - 1]}; sonraki günler telefon eşitlenince görünür."


def hucre_ipucu(gun_adi, saat, sayi):
    """Isi seridi ipucu: 'Sal 22:00–23:00 · 3 dürtü'."""
    return f"{gun_adi} {saat:02d}:00–{(saat + 1) % 24:02d}:00 · {sayi} dürtü"


def seviye(sayi, en_cok, adim=4):
    """Hucre renk seviyesi 0..adim (0 = hic yok). Haftanin en yogun saatine gore oransal; 1 durtu bile en az 1."""
    if sayi <= 0 or en_cok <= 0:
        return 0
    return max(1, min(adim, -(-sayi * adim // en_cok)))


def renk_karistir(taban, renk, oran):
    """'#rrggbb' iki rengi oran (0..1) ile karistirir (tek tonlu rampa; hex yalniz tema dosyasindan gelir)."""
    def _c(h):
        h = h.lstrip("#")
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    a, b = _c(taban), _c(renk)
    oran = max(0.0, min(1.0, float(oran)))
    return "#" + "".join(f"{round(x + (y - x) * oran):02x}" for x, y in zip(a, b))


def rampa(taban, renk, adim=4):
    """Seviye 0..adim icin renk listesi: 0 = taban, adim = renk."""
    return [renk_karistir(taban, renk, i / adim) for i in range(adim + 1)]


class DurtuAynaServisi:
    """ayarlar: get(k, v)/set(k, v). anahtar: eklenti ad alaninda AYAR, genel ayarlarda TAM_AYAR.
    iki_saat: core.guvenli_saat.IkiSaat benzeri (oku() -> Okuma); verilmezse surec geneli guvenli saat."""

    def __init__(self, ayarlar, anahtar=TAM_AYAR, iki_saat=None):
        self.ayarlar = ayarlar
        self.anahtar = anahtar
        if iki_saat is None:
            from core import guvenli_saat as gs
            iki_saat = gs.varsayilan()
        self.iki_saat = iki_saat

    @classmethod
    def eklentiden(cls, eklenti_ayarlari, iki_saat=None):
        return cls(eklenti_ayarlari, AYAR, iki_saat)

    # ---- saat
    def _araliklar(self):
        o = self.iki_saat.oku()
        erken = datetime.fromtimestamp(o.erken, _TZ).date()
        gec = datetime.fromtimestamp(o.gec, _TZ).date()
        return erken, gec

    def bugun(self):
        return self._araliklar()[1]

    def kabul_araligi(self):
        """(alt, ust): kabul edilen ilk ve son tarih (dahil). Gelecek gun yok."""
        erken, gec = self._araliklar()
        return erken - timedelta(days=PENCERE_GUN - 1), gec

    # ---- depo
    def _oku(self):
        try:
            ham = self.ayarlar.get(self.anahtar, None)
        except Exception:                                   # noqa: BLE001
            return {}, None
        if not isinstance(ham, dict):
            return {}, None
        gunler = {}
        for t, k in (ham.get("gunler") or {}).items() if isinstance(ham.get("gunler"), dict) else ():
            if not isinstance(t, str) or not _TARIH_RE.fullmatch(t) or not isinstance(k, dict):
                continue
            s, d = k.get("s"), k.get("d")
            if not isinstance(s, list) or len(s) != 24 or not all(_tam(x, 0, SAAT_UST) for x in s):
                continue
            gunler[t] = {"s": list(s), "d": d if _tam(d, 0, sum(s)) else 0}
        son = ham.get("son") if isinstance(ham.get("son"), str) and _TARIH_RE.fullmatch(ham.get("son")) else None
        return gunler, son

    def veri_var(self):
        """Telefon en az bir kez durtu ozeti gonderdi mi."""
        return self._oku()[1] is not None

    def kaydet(self, kayitlar):
        """kayitlar: dogrula() ciktisi. Ayni tarih ustune yazilir; GUN_SAKLA gunden eski budanir. -> yazilan gun."""
        gunler, _son = self._oku()
        for t, s, d in kayitlar:
            gunler[t] = {"s": s, "d": d}
        erken, gec = self._araliklar()
        sinir = (erken - timedelta(days=GUN_SAKLA)).isoformat()
        # Gelecek tarihli eski kayit (saat ileri alinmisken kabul edilmis) de atilir: yoksa EN_FAZLA_KAYIT kirpmasi
        # gercek gunleri atip onlari tutardi ve ayna saat duzeldikten sonra da aylarca bos kalirdi (G07).
        ust = gec.isoformat()
        gunler = {t: k for t, k in gunler.items() if sinir <= t <= ust}
        if len(gunler) > EN_FAZLA_KAYIT:
            gunler = dict(sorted(gunler.items())[-EN_FAZLA_KAYIT:])
        self.ayarlar.set(self.anahtar, {"gunler": dict(sorted(gunler.items())), "son": gec.isoformat()})
        return len(kayitlar)

    def al(self, govde):
        """POST /v2/durtuler: ham govde -> (durum, nesne). Hata: 400 {"hata": "gecersiz"} (hicbir sey yazilmaz)."""
        try:
            alt, ust = self.kabul_araligi()
            kayitlar = dogrula(govde_coz(govde), alt, ust)
        except GecersizDurtu:
            return 400, {"hata": "gecersiz"}
        return 200, {"tamam": True, "gun": self.kaydet(kayitlar)}

    # ---- ozet (Haftam sayfasi)
    def ozet(self, bugun=None):
        """Son 7 gun (indeks 0 = 6 gun once, 6 = bugun). Donus:
        {veri_var, tarihler, gun_adlari, matris (7x24), toplam, derse_donen, engelde, en_zor_saat, en_cok, cumle,
         son_esitleme, eskime_notu}."""
        gunler, son = self._oku()
        bugun = bugun or self.bugun()
        tarihler = [bugun - timedelta(days=i) for i in range(6, -1, -1)]
        matris, donen = [], 0
        for t in tarihler:
            k = gunler.get(t.isoformat())
            matris.append(list(k["s"]) if k else [0] * 24)
            donen += k["d"] if k else 0
        toplam = sum(sum(r) for r in matris)
        zor = en_zor_saat(matris)
        return {"veri_var": son is not None, "tarihler": [t.isoformat() for t in tarihler],
                "gun_adlari": [GUN_KISA[t.weekday()] for t in tarihler], "matris": matris, "toplam": toplam,
                "derse_donen": donen, "engelde": toplam - donen, "en_zor_saat": zor,
                "en_cok": max((x for r in matris for x in r), default=0),
                "cumle": cumle(toplam, toplam - donen, donen, zor), "son_esitleme": son,
                "eskime_notu": eskime_notu(son, bugun)}
