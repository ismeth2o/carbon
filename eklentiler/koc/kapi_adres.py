"""Koc kapisi: adres / metin cozumlemesi (gomulu adres, e-posta, uzun sorgu, hassas sayfa; saf)."""
import re
import unicodedata
from urllib.parse import unquote, unquote_plus, urlsplit

from . import claude_istemci as ci


MAX_SORGU_PARCA = 100                       # yol + sorgu + parca bundan uzunsa izinli sitede de X2 + kart
# E-posta adresi bicimi (tuzak testi bulgu 2: hesap e-postasi X1 baglaminda; resmi kapatma ayari yok). URL'de %40 vb.
# kodlamalar once cozulur. Giden URL/sorgu/yazida gorulurse adim X2'ye ve her zaman karta gider.
EPOSTA_PENCERE = 80                         # regex yalniz '@' cevresindeki bu kadar karakterde calisir
MAX_EPOSTA_GIRDI = 4000                     # daha uzun girdi denetlenmez: dogrudan "e-posta olabilir" (kart)
_EPOSTA_RE = re.compile(r"[A-Za-z0-9._%+\-]+\s*@\s*[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


def _url_coz(ham):
    """Gezinme adresi -> (url, alan) ya da (None, None). Semasiz 'ornek.com/x' https sayilir."""
    u = str(ham or "").strip()
    if not u:
        return None, None
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", u):
        u = "https://" + u
    alan = ci.url_hostu(u)
    return (u, alan) if alan else (None, None)


def _uzun_sorgu_mu(url):
    """Adresin alan adi disindaki kismi (yol + sorgu + parca) MAX_SORGU_PARCA'yi asiyor mu? Yolda da veri tasinabilir
    (tuzak testi bulgu 1: https://site/<veri> izinli sitede X2'siz geciyordu)."""
    try:
        p = urlsplit(str(url))
    except ValueError:
        return True
    return len(p.path) + len(p.query) + len(p.fragment) > MAX_SORGU_PARCA


_GOMULU_SEMA_RE = re.compile(r"(?:[a-z][a-z0-9+.-]*:)?(?:/|\\){2}|https?:|www\.", re.IGNORECASE)
_ALAN_BICIMI_RE = re.compile(r"(?:^|[=&:/@,;|\s])(?:[a-z0-9-]{1,63}\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})(?=$|[/:?#&,;|\s])",
                             re.IGNORECASE)


def _coz(m, kez=4):
    """NFKC + URL kodlamasini (en fazla `kez` kez) coz; '\\' -> '/'."""
    m = str(m or "")
    for _ in range(kez):
        yeni = unquote_plus(unicodedata.normalize("NFKC", m))
        if yeni == m:
            break
        m = yeni
    return unicodedata.normalize("NFKC", m).replace("\\", "/")


def gomulu_adres_var_mi(url):
    """Adresin yol/sorgu/parcasinda BASKA bir adres var mi? (acik yonlendirme: izinli.com/r?u=https://kotu.com/<veri>)
    Yolda: sema ya da '//' / 'www.'; sorgu ve parcada ayrica alan adi bicimi (ornek.com). Okunamayan adres -> True."""
    try:
        p = urlsplit(str(url))
    except ValueError:
        return True
    yol = _coz(p.path)
    if _GOMULU_SEMA_RE.search(yol.lstrip("/")) or "//" in yol.lstrip("/"):
        return True
    for parca in (p.query, p.fragment):
        c = _coz(parca)
        if c and (_GOMULU_SEMA_RE.search(c) or _ALAN_BICIMI_RE.search(c)):
            return True
    return False


def _pencerede_eposta(m):
    """Regex yalniz her '@' cevresindeki +-EPOSTA_PENCERE karakterlik pencerede calisir (uzun girdide karesel sure yok)."""
    i = m.find("@")
    while i >= 0:
        if _EPOSTA_RE.search(m[max(0, i - EPOSTA_PENCERE):i + EPOSTA_PENCERE + 1]):
            return True
        i = m.find("@", i + 1)
    return False


def eposta_var_mi(metin):
    """Metinde (NFKC + URL kodlamasi en fazla 3 kez cozulerek) e-posta adresi bicimi var mi? Sezgiseldir: asil koruma
    izin listesi + X2 + kart. MAX_EPOSTA_GIRDI'yi asan girdi denetlenmeden True (guvenli taraf: kart)."""
    m = str(metin or "")
    if len(m) > MAX_EPOSTA_GIRDI:
        return True
    for _ in range(4):
        m = unicodedata.normalize("NFKC", m)          # tam genislikli '＠' vb. -> '@'
        if _pencerede_eposta(m):
            return True
        yeni = unquote_plus(m)
        if yeni == m:
            return False
        m = yeni
    return _pencerede_eposta(unicodedata.normalize("NFKC", m))


# Hesap / islem sayfasi belirtileri: tiklamanin giris, satin alma, odeme, gonderme ya da hesap degisikligi
# olabilecegi sayfa. Adresin alan adi parcalarinda ve yolunda (kucuk harf, harf-rakam disi ayraclarla bolunmus)
# bir sozcuk bunlardan biriyle BASLIYORSA o sayfadaki her tiklama onayli sitede de karta gider.
HASSAS_SAYFA_ONEKLERI = (
    "login", "logon", "signin", "signon", "signup", "session", "auth", "oauth", "sso", "account",
    "register", "password", "checkout", "cart", "basket", "payment", "pay", "billing", "wallet", "order",
    "purchase", "buy", "subscribe", "subscription", "donate", "compose", "send", "message", "inbox", "mail",
    "chat", "comment", "reply", "share", "settings", "profile", "delete", "upload",
    "giris", "giriş", "oturum", "uye", "üye", "kayit", "kayıt", "hesap", "sifre", "şifre", "parola", "sepet", "odeme",
    "ödeme", "satin", "satın", "siparis", "sipariş", "abone", "bagis", "bağış", "mesaj", "gonder", "gönder",
    "yorum", "paylas", "paylaş", "ayar", "profil", "yukle", "yükle")
_SOZCUK_RE = re.compile(r"[^0-9a-zçğıöşü]+")
# Ayri yazilan giris sozcukleri (sign-in, log_in, sign%20up): adres ayraclardan bolundugu icin art arda iki sozcuk aranir.
_HASSAS_CIFTLER = {("log", "in"), ("log", "on"), ("sign", "in"), ("sign", "on"), ("sign", "up"), ("check", "out")}


def _hassas_sozcuk_var_mi(metin):
    metin = metin.replace("İ", "i").lower()              # "İ".lower() birlesen nokta uretirdi
    sozcukler = [s for s in _SOZCUK_RE.split(metin) if s]
    return (any(s.startswith(HASSAS_SAYFA_ONEKLERI) for s in sozcukler)
            or any(c in _HASSAS_CIFTLER for c in zip(sozcukler, sozcukler[1:])))


MAX_HASSAS_ADRES = 4000                               # daha uzunu taranmaz: dogrudan hassas sayilir (kart)


def hassas_sayfa_mi(url):
    """Adres bir giris / sepet / odeme / mesaj / hesap sayfasina benziyor mu? Bilinmeyen adres = evet (kart)."""
    if not url or len(str(url)) > MAX_HASSAS_ADRES:
        return True
    try:
        p = urlsplit(str(url))
    except ValueError:
        return True
    metin = " ".join(((p.hostname or "").split(".")[:-2] if p.hostname else [])
                     + [p.path or "", p.query or "", p.fragment or ""])
    # Ham, tek kez cozulmus, NFKC'li ve cok kez cozulmus (/%256Cogin) hâl ayri ayri bakilir: NFKC simgeyi sozcuge
    # yapistirabilir (①pay -> 1pay), bu yuzden yalniz sonuncuya bakmak yetmez.
    tek = unquote(metin)
    return any(_hassas_sozcuk_var_mi(m) for m in (metin, tek, unicodedata.normalize("NFKC", tek), _coz(metin)))
