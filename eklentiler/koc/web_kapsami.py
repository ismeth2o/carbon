"""Koç'un web kapsami (claude_istemci'den ayrildi): secili mod/model + kullanicinin KENDI mesajindaki linkler ->
hangi web araclarinin hangi alan adlarina acilacagi (WebKapsami). Link ayiklama ve alan adi dogrulama."""
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit


from .koc_temel import (
    IZINLI_ARACLAR, YASAKLI_ARACLAR, MODELLER, VARSAYILAN_MODEL, MODLAR, VARSAYILAN_MOD, MOD_MODELI,
    ESKI_MODEL_MODU, MAX_LINK, DUSUK_HARIC_HOSTLAR,
)

_URL_RE = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)
_URL_SONEK = ".,;:!?)]}>"
_ETIKET_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_TLD_RE = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")
_DOMAIN_KURALI_RE = re.compile(r"^WebFetch\(domain:([^()]*)\)$")


def model_dogrula(model):
    """Bilinmeyen/bos model -> varsayilan (sonnet: en dar web kapsami)."""
    m = str(model or "").strip().lower()
    m = MOD_MODELI.get(m, m)                     # dusuk/yuksek de kabul edilir
    return m if m in MODELLER else VARSAYILAN_MODEL


def mod_dogrula(mod):
    """'dusuk'|'yuksek' (eski 'sonnet'/'opus' degerleri tasinir); bilinmeyen/bos -> dusuk (en dar kapsam)."""
    m = str(mod or "").strip().lower()
    m = ESKI_MODEL_MODU.get(m, m)
    return m if m in MODLAR else VARSAYILAN_MOD


def host_gecerli_mi(host):
    """Izin kuralina konabilecek sikilikta bir alan adi mi? Yalniz kucuk harf a-z, 0-9, '-' ve nokta; en az iki etiket;
    son etiket harf (ya da xn--); joker, bos etiket, IP adresi, noktasiz ad (localhost) YOK."""
    if not isinstance(host, str) or not host or len(host) > 253:
        return False
    etiketler = host.split(".")
    return (len(etiketler) >= 2 and all(_ETIKET_RE.match(e) for e in etiketler)
            and bool(_TLD_RE.match(etiketler[-1])))


def url_hostu(url):
    """Tek URL -> izin kuralina girecek kucuk harfli host ya da None. Yalniz http/https; kullanici adi/parola iceren,
    portu bozuk, hostu bos/joker/IP/noktasiz olan ya da IDNA'ya cevrilemeyen URL reddedilir."""
    try:
        p = urlsplit(str(url).strip())
        p.port                                   # bozuk port -> ValueError
    except (ValueError, TypeError):
        return None
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return None
    if "@" in p.netloc or p.username is not None or p.password is not None:
        return None
    host = (p.hostname or "").rstrip(".")
    if not host or "*" in host:
        return None
    try:
        host = host.encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        return None
    return host if host_gecerli_mi(host) else None


def linkleri_incele(mesaj, en_fazla=MAX_LINK):
    """Mesajdaki http/https linkleri -> {'alanlar': [ilk en_fazla farkli gecerli host], 'reddedilen': gecersiz link
    sayisi, 'fazla': sinir yuzunden alinmayan farkli host sayisi}."""
    alanlar, reddedilen, fazla = [], 0, 0
    for ham in _URL_RE.findall(str(mesaj or "")):
        host = url_hostu(ham.rstrip(_URL_SONEK))
        if host is None:
            reddedilen += 1
        elif host in alanlar:
            continue
        elif len(alanlar) >= en_fazla:
            fazla += 1
        else:
            alanlar.append(host)
    return {"alanlar": alanlar, "reddedilen": reddedilen, "fazla": fazla}


def link_anahtari(url):
    """Bir adresin kapi karsilastirmasi icin normal bicimi: 'host/yol?sorgu' (sema ve parca yok sayilir: parca sunucuya
    gitmez, WebFetch http'yi https'e yukseltir). Yol/sorgu URL kodlamasi cozulerek karsilastirilir. Gecersiz -> None."""
    host = url_hostu(url)
    if host is None:
        return None
    try:
        p = urlsplit(str(url).strip())
    except ValueError:
        return None
    yol = unquote(p.path or "/")
    sorgu = unquote(p.query)
    return f"{host}{yol}" + (f"?{sorgu}" if sorgu else "")


def mesaj_link_anahtarlari(mesaj, hostlar=None, en_fazla=MAX_LINK * 4):
    """Kullanicinin mesajindaki gecerli linklerin anahtarlari (hostlar verilirse yalniz o hostlardakiler)."""
    sonuc = []
    for ham in _URL_RE.findall(str(mesaj or "")):
        # Sondaki noktalama atilir; "Mol_(birim)" gibi dengeli kapanis parantezi korunur. Iki bicim de kullanicinin
        # yazdigi metnin bir parcasidir (kapsam genislemez).
        for u in dict.fromkeys((ham.rstrip(_URL_SONEK), _dengeli_kirp(ham))):
            a = link_anahtari(u)
            if a is None or (hostlar is not None and url_hostu(u) not in hostlar) or a in sonuc:
                continue
            sonuc.append(a)
        if len(sonuc) >= en_fazla:
            break
    return tuple(sonuc[:en_fazla])


def _dengeli_kirp(u):
    while u and u[-1] in _URL_SONEK:
        kapanis = {")": "(", "]": "[", "}": "{"}.get(u[-1])
        if kapanis and u.count(kapanis) >= u.count(u[-1]):
            break
        u = u[:-1]
    return u


def linkleri_ayikla(mesaj, en_fazla=MAX_LINK):
    """Mesajdaki gecerli linklerin hostlari (sirali, tekil, en fazla en_fazla)."""
    return linkleri_incele(mesaj, en_fazla)["alanlar"]


@dataclass(frozen=True)
class WebKapsami:
    """Bir istegin internet kapsami. Sonnet: WebSearch yok; WebFetch yalniz `alanlar` (mesajdaki linkler) icin.
    Opus: WebFetch + WebSearch tam acik. chrome: Claude in Chrome acik (yalniz Opus/Yuksek mod; kanca zorunlu).
    linkler: Sonnet'te kapinin izin verecegi adreslerin anahtarlari (link_anahtari; yalniz kullanicinin mesajindan).
    kapili: herhangi bir web araci aciksa kapi kancasi zorunlu (guvenlik 8)."""
    model: str = VARSAYILAN_MODEL
    alanlar: tuple = ()
    chrome: bool = False
    linkler: tuple = ()

    @property
    def kapili(self):
        return self.chrome or self.fetch or self.search

    @property
    def tam(self):
        return self.model == "opus"

    @property
    def fetch(self):
        return self.tam or bool(self.alanlar)

    @property
    def search(self):
        return self.tam

    def araclar(self):
        """--tools listesi."""
        return IZINLI_ARACLAR + (("WebFetch",) if self.fetch else ()) + (("WebSearch",) if self.search else ())

    def yasakli_araclar(self):
        """--disallowedTools listesi."""
        return YASAKLI_ARACLAR + (() if self.fetch else ("WebFetch",)) + (() if self.search else ("WebSearch",))

    def izin_kurallari(self):
        """koc_ayar.json permissions.allow (yalniz web kurallari)."""
        if self.tam:
            return ["WebFetch", "WebSearch"]
        return [f"WebFetch(domain:{h})" for h in self.alanlar]


def web_kapsami(model=None, mesaj=None, chrome=False):
    """Secili model/mod + kullanicinin mesaji -> WebKapsami. Linkler YALNIZ kullanicinin kendi mesajindan ayiklanir
    (baglam blogu ya da Beyin icerigi kapsami genisletemez). chrome yalniz Opus'ta (Yuksek mod) etkilidir."""
    m = model_dogrula(model)
    if m == "opus":
        return WebKapsami("opus", (), bool(chrome))
    # Dusuk mod: YouTube altyazisini uygulama ceker (altyazi.py); YouTube hostlari WebFetch iznine girmez
    # (tuzak testi bulgu 3: gereksiz ag yuzeyi). Kalan hostlardan en fazla MAX_LINK.
    adaylar = linkleri_ayikla(mesaj, MAX_LINK + len(DUSUK_HARIC_HOSTLAR))
    alanlar = tuple([h for h in adaylar if h not in DUSUK_HARIC_HOSTLAR][:MAX_LINK])
    return WebKapsami("sonnet", alanlar, linkler=mesaj_link_anahtarlari(mesaj, set(alanlar)) if alanlar else ())
