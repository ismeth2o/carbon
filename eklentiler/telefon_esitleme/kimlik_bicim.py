"""Telefon esitleme v2: kod, tel bicimi, anahtar turetme, AAD, muhur ve imza (saf fonksiyonlar)."""
import hashlib
import hmac
import secrets

from . import kripto as kr
from .kimlik_sabitleri import (
    TAKIM, ALFABE, KOD_UZUNLUK, KOD_TUZU, T_ONEKI, BILGI_KOK, BILGI_SAS, BILGI_T2P, BILGI_P2T, AAD_ONEKI,
    ANAHTAR_BAYT, CIHAZ_ADI_EN_UZUN, TAAHHUT_ONEKI, TAAHHUT_SIR_BAYT, MUHUR_EN_KISA, _EC_RE, _DH_RE, _TAAHHUT_RE,
    _SIR_RE)


# ---------------------------------------------------------------- kod
def kod_uret():
    """Yeni normal kod (20 karakter)."""
    return "".join(secrets.choice(ALFABE) for _ in range(KOD_UZUNLUK))


def kod_bicimle(kod):
    """'ABCDEFGH...' -> 'ABCD-EFGH-JKLM-NPQR-STUV'."""
    return "-".join(kod[i:i + 4] for i in range(0, len(kod), 4))


def kod_normalle(metin):
    """Kullanici girdisi -> normal kod ya da None (tire/bosluk atilir, buyuk harfe cevrilir; uzunluk + alfabe denetlenir)."""
    if not isinstance(metin, str):
        return None
    k = "".join(ch for ch in metin if ch not in "- \t").upper()
    return k if len(k) == KOD_UZUNLUK and all(ch in ALFABE for ch in k) else None


def kod_anahtari(kod):
    """HKDF-SHA384(ikm=normal kod, salt=KOD_TUZU, info=b"", L=48). Gecersiz kod ValueError."""
    k = kod_normalle(kod)
    if k is None:
        raise ValueError("geçersiz kod")
    return kr.hkdf(k.encode("ascii"), KOD_TUZU, b"", ANAHTAR_BAYT)


# ---------------------------------------------------------------- eslestirme (hibrit)
def lp(veri):
    """Uzunluk onekli alan: 4 bayt big-endian uzunluk + veri (str ise UTF-8)."""
    b = veri.encode("utf-8") if isinstance(veri, str) else bytes(veri)
    return len(b).to_bytes(4, "big") + b


def cihaz_adi_gecerli(ad):
    """1-40 karakter, yazdirilabilir, basta/sonda bosluk yok (T'ye aynen girer: iki tarafta ayni olmali)."""
    return (isinstance(ad, str) and 0 < len(ad) <= CIHAZ_ADI_EN_UZUN and ad == ad.strip()
            and all(ch.isprintable() for ch in ad))


def ec_hex(acik):
    return bytes(acik).hex()


def ec_coz(metin):
    """194 karakter kucuk harf hex (04 || X || Y) -> 97 bayt (egri denetimli) | None."""
    if not isinstance(metin, str) or not _EC_RE.fullmatch(metin):
        return None
    b = bytes.fromhex(metin)
    return b if kr.ec_nokta_dogru(b) else None


def dh_hex(sayi):
    return format(sayi, "0768x")


def dh_coz(metin):
    """768 karakter kucuk harf hex -> grup elemani (2 <= A <= p-2, A^q = 1) | None."""
    if not isinstance(metin, str) or not _DH_RE.fullmatch(metin):
        return None
    a = int(metin, 16)
    return a if kr.dh_dogru(a) else None


def eslestirme_ozeti(cihaz_adi, a_ec, a_dh, b_ec, b_dh):
    """T (48 bayt). a_ec/b_ec 97 bayt; a_dh/b_dh tamsayi (384 bayt big-endian yazilir)."""
    d = lambda n: n.to_bytes(kr.DH_BAYT, "big")                    # noqa: E731
    return hashlib.sha384(T_ONEKI + TAKIM.encode("ascii") + lp(cihaz_adi) + bytes(a_ec) + d(a_dh) + bytes(b_ec)
                          + d(b_dh)).digest()


def taahhut(cihaz_adi, a_ec, a_dh, r):
    """C = SHA-384("opus-v2-taahhut" || takim || lp(cihaz_adi) || A_ec || A_dh(384 bayt) || r(32 bayt)).
    Telefon eslestirmenin ILK adiminda yalniz C'yi gonderir; A_ec/A_dh/r'yi PC'nin B'sini aldiktan SONRA acar."""
    if len(bytes(r)) != TAAHHUT_SIR_BAYT:
        raise ValueError("taahhut sirri 32 bayt olmali")
    return hashlib.sha384(TAAHHUT_ONEKI + TAKIM.encode("ascii") + lp(cihaz_adi) + bytes(a_ec)
                          + int(a_dh).to_bytes(kr.DH_BAYT, "big") + bytes(r)).digest()


def taahhut_coz(metin):
    """96 karakter kucuk harf hex -> 48 bayt | None."""
    return bytes.fromhex(metin) if isinstance(metin, str) and _TAAHHUT_RE.fullmatch(metin) else None


def sir_coz(metin):
    """64 karakter kucuk harf hex -> 32 bayt | None (taahhut sirri r)."""
    return bytes.fromhex(metin) if isinstance(metin, str) and _SIR_RE.fullmatch(metin) else None


def anahtar_turet(kod_anahtar, ss_ec, ss_dh, ozet):
    """-> (K_kok 48 bayt, 6 haneli dogrulama kodu "012345")."""
    if len(ss_ec) != kr.EC_BAYT or len(ss_dh) != kr.DH_BAYT:
        raise ValueError("ortak sir uzunlugu")
    prk = kr.hkdf_extract(kod_anahtar, bytes(ss_ec) + bytes(ss_dh))
    kok = kr.hkdf_expand(prk, BILGI_KOK + ozet, ANAHTAR_BAYT)
    sas = int.from_bytes(kr.hkdf_expand(prk, BILGI_SAS + ozet, 4), "big") % 1000000
    return kok, f"{sas:06d}"


def sunucu_eslestir(kod_anahtar, cihaz_adi, a_ec, a_dh):
    """PC tarafi: yeni gecici P-384 + MODP-3072 cifti, ortak sirlar, T, K_kok, 6 hane. Gelenler ONCEDEN denetlenmis
    olmali (ec_coz/dh_coz). -> (b_ec 97 bayt, b_dh int, K_kok, dogrulama)."""
    with kr.EcAnahtar() as e:
        b_ec, ss_ec = e.acik, e.ortak(a_ec)
    y, b_dh = kr.dh_cift()
    ss_dh = kr.dh_ortak(y, a_dh)
    kok, sas = anahtar_turet(kod_anahtar, ss_ec, ss_dh, eslestirme_ozeti(cihaz_adi, a_ec, a_dh, b_ec, b_dh))
    return b_ec, b_dh, kok, sas


# ---------------------------------------------------------------- icerik (AES-256-GCM)
def yon_anahtarlari(kok):
    """-> (K_t2p, K_p2t), 32'ser bayt."""
    return kr.hkdf_expand(kok, BILGI_T2P, 32), kr.hkdf_expand(kok, BILGI_P2T, 32)


def istek_aad(metot, yol, zaman, nonce):
    return b"".join(lp(x) for x in (AAD_ONEKI, TAKIM, "istek", metot, yol, str(zaman), nonce))


def cevap_aad(metot, yol, durum, zaman, istek_nonce, adres=None):
    """adres ("ip:port", PC'nin dinledigi): istek BASLIK_ADRES ile istediyse son alan olarak eklenir."""
    alanlar = (AAD_ONEKI, TAKIM, "cevap", metot, yol, str(int(durum)), str(zaman), istek_nonce)
    if adres is not None:
        alanlar += (str(adres),)
    return b"".join(lp(x) for x in alanlar)


def muhurle(anahtar, duz, aad):
    """nonce(12, rastgele) || sifreli || etiket(16)."""
    nonce = secrets.token_bytes(kr.GCM_NONCE)
    return nonce + kr.gcm_sifrele(anahtar, nonce, duz, aad)


def muhur_ac(anahtar, muhur, aad):
    """-> duz metin | None (kisa / etiket tutmadi)."""
    if not isinstance(muhur, (bytes, bytearray)) or len(muhur) < MUHUR_EN_KISA:
        return None
    return kr.gcm_coz(anahtar, bytes(muhur[:kr.GCM_NONCE]), bytes(muhur[kr.GCM_NONCE:]), aad)


def eslestirme_imzasi(kod_anahtar, aad, govde):
    """hex(HMAC-SHA384(kod_anahtari, aad || lp(SHA-384(govde)))) - yalniz /v2/eslestir istegi ve cevabi."""
    return hmac.new(kod_anahtar, aad + lp(hashlib.sha384(govde or b"").digest()), hashlib.sha384).hexdigest()
