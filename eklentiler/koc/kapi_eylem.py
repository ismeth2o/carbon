"""Koc kapisi: arac cagrisinin eyleme cevrilmesi ve siniflandirilmasi (okuma, gezinme, yazma, tiklama, arama, yasak)."""
from dataclasses import dataclass

from .kapi_adres import _url_coz, _uzun_sorgu_mu, gomulu_adres_var_mi, eposta_var_mi


CHROME_ONEKI = "mcp__claude-in-chrome__"
CHROME_SUNUCUSU = "mcp__claude-in-chrome"
YASAK_CHROME = ("javascript_tool", "file_upload", "upload_image", "gif_creator", "browser_batch",
                "read_network_requests", "select_browser", "switch_browser")
OKUMA_CHROME = ("find", "get_page_text", "read_page", "read_console_messages", "tabs_context_mcp", "tabs_close_mcp",
                "list_connected_browsers", "resize_window")
COMPUTER_OKUMA = ("screenshot", "scroll", "scroll_to", "wait", "zoom", "hover", "mouse_move", "cursor_position")
COMPUTER_TIKLAMA = ("left_click", "right_click", "double_click", "triple_click", "middle_click")
COMPUTER_YAZMA = ("type", "key")
OKUMA, GEZINME, YAZMA, TIKLAMA, ARAMA, YASAK = "okuma", "gezinme", "yazma", "tiklama", "arama", "yasak"


def yasak_kurallari():
    """koc_ayar_yuksek.json deny kurallari (kanca ne derse desin bu araclar calismaz)."""
    return [CHROME_ONEKI + a for a in YASAK_CHROME]


# ---------------------------------------------------------------- eylem siniflandirma
@dataclass
class Eylem:
    tur: str
    arac: str = ""
    url: str = None
    alan: str = None
    sekme: object = None
    metin: str = ""
    neden: str = ""
    eylem: str = ""                              # computer action
    sekmesiz: bool = False                       # WebFetch: sekme durumunu degistirmez
    uzun_sorgu: bool = False
    eposta: bool = False                         # URL / sorgu / yazida e-posta adresi bicimi var
    yonlendirme: bool = False                    # adresin icinde baska bir adres var (acik yonlendirme olabilir)

    @property
    def kisa_arac(self):
        return self.arac[len(CHROME_ONEKI):] if self.arac.startswith(CHROME_ONEKI) else self.arac


def _gezinme(arac, ham, sekme=None, sekmesiz=False):
    url, alan = _url_coz(ham)
    if not alan:
        return Eylem(YASAK, arac, url=str(ham)[:200], neden="Bu adrese gidilemez (yalnız http/https, normal alan adları).")
    return Eylem(GEZINME, arac, url=url, alan=alan, sekme=sekme, sekmesiz=sekmesiz, uzun_sorgu=_uzun_sorgu_mu(url),
                 eposta=eposta_var_mi(url), yonlendirme=gomulu_adres_var_mi(url))


def eylem_siniflandir(arac, girdi):
    arac = str(arac or "")
    g = girdi if isinstance(girdi, dict) else {}
    if arac == "WebFetch":                       # Yuksek modda WebFetch de kapidan gecer (guvenlik bulgusu 1)
        return _gezinme(arac, g.get("url"), sekmesiz=True)
    if arac == "WebSearch":
        sorgu = str(g.get("query") or "").strip()
        if not sorgu:
            return Eylem(YASAK, arac, neden="Boş arama.")
        return Eylem(ARAMA, arac, metin=sorgu[:500], eposta=eposta_var_mi(sorgu))
    if not arac.startswith(CHROME_ONEKI):
        return Eylem(YASAK, arac, neden="Bu araç Koç'a kapalı.")
    ad = arac[len(CHROME_ONEKI):]
    sekme = g.get("tabId")
    if ad in YASAK_CHROME:
        return Eylem(YASAK, arac, neden="Bu tarayıcı aracı Koç'a kapalı.")
    if ad in OKUMA_CHROME:
        return Eylem(OKUMA, arac, sekme=sekme)
    if ad in ("navigate", "tabs_create_mcp"):
        ham = g.get("url")
        if ad == "tabs_create_mcp" and not ham:
            return Eylem(OKUMA, arac, sekme=sekme)
        if str(ham).strip().lower() in ("back", "forward"):
            return Eylem(TIKLAMA, arac, sekme=sekme)
        return _gezinme(arac, ham, sekme)
    if ad == "form_input":
        deger = str(g.get("value") if g.get("value") is not None else "")
        return Eylem(YAZMA, arac, sekme=sekme, metin=deger, eposta=eposta_var_mi(deger))
    if ad == "computer":
        eylem = str(g.get("action") or "")
        if eylem in COMPUTER_OKUMA:
            return Eylem(OKUMA, arac, sekme=sekme, eylem=eylem)
        if eylem in COMPUTER_TIKLAMA:
            return Eylem(TIKLAMA, arac, sekme=sekme, eylem=eylem)
        if eylem in COMPUTER_YAZMA:
            yazi = str(g.get("text") or "")
            return Eylem(YAZMA, arac, sekme=sekme, metin=yazi, eylem=eylem, eposta=eposta_var_mi(yazi))
        return Eylem(YASAK, arac, neden="Bilinmeyen tarayıcı eylemi; güvenlik için kapalı.")
    return Eylem(YASAK, arac, neden="Bilinmeyen tarayıcı aracı; güvenlik için kapalı.")
