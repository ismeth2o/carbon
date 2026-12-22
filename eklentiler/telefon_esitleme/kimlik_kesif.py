"""Telefon esitleme v2: PC kesfi (UDP) etiketleri ve esli kesif istegi."""
import hashlib
import hmac
import re
import secrets
import time

from . import kripto as kr
from .kimlik_sabitleri import _NONCE_RE
from .kimlik_bicim import lp


KESIF_BILGI = b"opus-v2 kesif"
KESIF_ETIKET_HEX = 32


def kesif_etiketi(kod_anahtar, ip, port):
    """Eslestirme kodu acikken UDP kesif cevabina eklenen etiket = ilk 32 hex(HMAC-SHA384(
    kod_anahtari, "opus-v2 kesif" || lp(ip) || lp(port))). Kodu giren telefon gercek PC'yi (bu IP + kapi) agdaki sahte
    "OPUS!v2" cevaplarindan ayirir; kodu bilmeyen uretemez, baska IP/kapiya tasinamaz. Telefon: KriptoV2.kesifEtiketi."""
    return hmac.new(kod_anahtar, KESIF_BILGI + lp(str(ip)) + lp(str(int(port))), hashlib.sha384).hexdigest()[:KESIF_ETIKET_HEX]


# Eslesmis telefonun yeniden kesfi: PC etiketsiz "OPUS?v2"ye artik yalniz eslestirme kodu acikken cevap verir;
# eslesmis telefon K_kok'tan tureyen anahtarla HMAC'li istek gonderir, PC yalniz dogrulayabildigi istege, istegin nonce'una
# ve kendi IP + kapisina bagli HMAC'li cevap verir. Agdaki digerleri uygulamanin varligini UDP'den ogrenemez.
KESIF_ESLI_BILGI = b"opus-v2 kesif-esli"
KESIF_ISTEK_ONEKI = b"opus-v2 kesif-istek"
KESIF_CEVAP_ONEKI = b"opus-v2 kesif-cevap"
_KESIF_ZAMAN_RE = re.compile(r"[0-9]{1,12}")


def kesif_anahtari(kok):
    """HKDF-Expand-SHA384(K_kok, "opus-v2 kesif-esli", 32)."""
    return kr.hkdf_expand(kok, KESIF_ESLI_BILGI, 32)


def kesif_istek_etiketi(kok, zaman, nonce):
    """ilk 32 hex(HMAC-SHA384(kesif_anahtari, "opus-v2 kesif-istek" || lp(zaman ondalik) || lp(nonce hex)))."""
    return hmac.new(kesif_anahtari(kok), KESIF_ISTEK_ONEKI + lp(str(int(zaman))) + lp(nonce),
                    hashlib.sha384).hexdigest()[:KESIF_ETIKET_HEX]


def kesif_cevap_etiketi(kok, nonce, ip, port):
    """ilk 32 hex(HMAC-SHA384(kesif_anahtari, "opus-v2 kesif-cevap" || lp(nonce) || lp(ip) || lp(port ondalik)))."""
    return hmac.new(kesif_anahtari(kok), KESIF_CEVAP_ONEKI + lp(nonce) + lp(str(ip)) + lp(str(int(port))),
                    hashlib.sha384).hexdigest()[:KESIF_ETIKET_HEX]


def esli_kesif_istegi(kok, zaman=None, nonce=None):
    """Eslesmis istemcinin kesif istegi: b"OPUS?v2 <zaman> <nonce 32 hex> <etiket 32 hex>" (deneme istemcisi/testler)."""
    zaman = int(time.time() if zaman is None else zaman)
    nonce = nonce or secrets.token_hex(16)
    return f"OPUS?v2 {zaman} {nonce} {kesif_istek_etiketi(kok, zaman, nonce)}".encode("ascii")


def esli_kesif_istegini_coz(veri):
    """b"OPUS?v2 <zaman> <nonce> <etiket>" -> (zaman int, nonce, etiket) | None (bicim)."""
    try:
        p = veri.decode("ascii").strip().split(" ")
    except UnicodeDecodeError:
        return None
    if (len(p) != 4 or p[0] != "OPUS?v2" or not _KESIF_ZAMAN_RE.fullmatch(p[1]) or not _NONCE_RE.fullmatch(p[2])
            or not re.fullmatch(r"[0-9a-f]{32}", p[3])):
        return None
    return int(p[1]), p[2], p[3]
