"""Koc saglayicilari: ayar nesnesi, adres / model / anahtar dogrulamasi ve anahtar-adres bagi."""
import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

from .saglayici_sabitleri import (
    OPENAI, ANTHROPIC, OLLAMA, SAGLAYICILAR, VARSAYILAN, VARSAYILAN_ADRES, ANAHTAR_GEREKIR, _MODEL_RE, _ANAHTAR_RE,
    YEREL_HOSTLAR, AYAR_YOK, ADRES_HATASI, ANAHTAR_YOK, BULUNAMADI, ULASILAMADI, OLLAMA_KAPALI, OLLAMA_MODEL_YOK)


def anahtar_gerekir(ayar):
    """Uzak OpenAI uyumlu ve Anthropic anahtar ister; Ollama ve bu bilgisayardaki OpenAI uyumlu sunucu (LM Studio vb.)
    istemez (yine de girilmisse gonderilir)."""
    if not ANAHTAR_GEREKIR.get(ayar.tur, False):
        return False
    if ayar.tur == OPENAI:
        try:
            return not _yerel_mi(urlsplit(adres_dogrula(ayar.tur, ayar.adres)).hostname)
        except SaglayiciHatasi:
            return True
    return True


def hata_kodu_ayarla(ayar, kod):
    """Saglayiciya ozel, daha anlasilir hata: Ollama kapali / Ollama'da model yok."""
    if getattr(ayar, "tur", None) == OLLAMA:
        if kod == ULASILAMADI:
            return OLLAMA_KAPALI
        if kod == BULUNAMADI:
            return OLLAMA_MODEL_YOK
    return kod


class SaglayiciHatasi(Exception):
    def __init__(self, kod):
        super().__init__(kod)
        self.kod = kod


@dataclass(frozen=True)
class SaglayiciAyari:
    tur: str = VARSAYILAN
    adres: str = ""
    model: str = ""

    @property
    def harici_mi(self):
        return self.tur in (OPENAI, ANTHROPIC, OLLAMA)


def _yerel_mi(host):
    h = (host or "").strip("[]").lower()
    if h in YEREL_HOSTLAR:
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def adres_dogrula(tur, adres):
    """Temiz taban adres (sondaki / olmadan) ya da SaglayiciHatasi(ADRES_HATASI)."""
    a = str(adres or "").strip() or VARSAYILAN_ADRES.get(tur, "")
    try:
        p = urlsplit(a)
        host = p.hostname or ""
        p.port                                   # noqa: B018 - gecersiz port ValueError verir
    except ValueError:
        raise SaglayiciHatasi(ADRES_HATASI) from None
    if (not host or p.username or p.password or p.query or p.fragment or "@" in p.netloc
            or any(c.isspace() or ord(c) < 0x21 for c in a) or len(a) > 300
            or not a.isascii()):                 # benzer gorunen harfler (Kiril a, ideografik nokta) baska adrese gider
        raise SaglayiciHatasi(ADRES_HATASI)
    if p.scheme == "https":
        if tur == OLLAMA and not _yerel_mi(host):
            raise SaglayiciHatasi(ADRES_HATASI)   # Ollama yalniz bu bilgisayar
    elif not (p.scheme == "http" and _yerel_mi(host)):
        raise SaglayiciHatasi(ADRES_HATASI)
    return a.rstrip("/")


def model_dogrula(model):
    m = str(model or "").strip()
    if not _MODEL_RE.match(m):
        raise SaglayiciHatasi(AYAR_YOK)
    return m


def anahtar_dogrula(anahtar):
    k = str(anahtar or "").strip()
    if not _ANAHTAR_RE.match(k):
        raise SaglayiciHatasi(ANAHTAR_YOK)
    return k


def anahtar_bagi(ayar):
    """Anahtarin bagli oldugu (saglayici, sema, host, port): adres, port ya da saglayici degisince kayitli anahtar
    GONDERILMEZ (or. 127.0.0.1:4000 icin kaydedilen anahtar 127.0.0.1:1234'teki baska bir programa gitmez)."""
    try:
        p = urlsplit(adres_dogrula(ayar.tur, ayar.adres))
        host = (p.hostname or "").lower()
        port = p.port or (443 if p.scheme == "https" else 80)
        return f"{ayar.tur}|{p.scheme}://{host}:{port}"
    except (SaglayiciHatasi, ValueError):
        return f"{ayar.tur}|"


def sohbet_bagi(ayar):
    """Sohbet gecmisinin bagli oldugu yer: anahtar_bagi + adresin yolu (ayni sunucuda /a/v1 ile /b/v1 baska hizmettir)."""
    try:
        return anahtar_bagi(ayar) + urlsplit(adres_dogrula(ayar.tur, ayar.adres)).path
    except (SaglayiciHatasi, ValueError):
        return anahtar_bagi(ayar)


def eski_anahtar_bagi(ayar):
    """Guncellemeden onceki bag bicimi (tur|host); yalniz kayitli anahtari yeni bicime tasimak icin (bag_yukselt)."""
    try:
        host = urlsplit(adres_dogrula(ayar.tur, ayar.adres)).hostname or ""
    except (SaglayiciHatasi, ValueError):
        return ""
    return f"{ayar.tur}|{host.lower()}" if host else ""


def ayar_oku(get):
    """get(anahtar, varsayilan) -> SaglayiciAyari. Bilinmeyen tur -> Claude Code (en guvenli: mevcut davranis)."""
    tur = str(get("saglayici", VARSAYILAN) or VARSAYILAN)
    if tur not in SAGLAYICILAR:
        tur = VARSAYILAN
    return SaglayiciAyari(tur, str(get("saglayici_adres", "") or ""), str(get("saglayici_model", "") or ""))
