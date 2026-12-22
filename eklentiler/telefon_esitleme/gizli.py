"""Kalici esitleme anahtarini Windows DPAPI (CryptProtectData, kullanici kapsami; ctypes, ek paket yok) ile sarar.

Sarili deger base64 metin olarak ayara yazilir: ayar dosyasi/veritabani (OneDrive klasoru, yedekler) baska bir
bilgisayarda ya da baska bir Windows kullanicisinda acilamaz. DPAPI yoksa/hata verirse koru() None doner: anahtar
diske yazilmaz (yalniz bellekte; uygulama kapaninca yeniden eslestirmek gerekir). Duz metin yedegi YOKTUR.
"""
import base64
import ctypes
import logging

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

_ENTROPI = b"opus-telefon-esitleme-v1"
_UI_YASAK = 0x1                                        # CRYPTPROTECT_UI_FORBIDDEN


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(veri):
    tampon = ctypes.create_string_buffer(veri, len(veri))
    return _Blob(len(veri), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), tampon


def _cagir(ad, veri):
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
    except (AttributeError, OSError):
        return None
    giris, t1 = _blob(veri)
    entropi, t2 = _blob(_ENTROPI)
    cikis = _Blob()
    fn = getattr(crypt32, ad)
    if ad == "CryptProtectData":
        ok = fn(ctypes.byref(giris), ctypes.c_wchar_p("opus"), ctypes.byref(entropi), None, None, _UI_YASAK,
                ctypes.byref(cikis))
    else:
        ok = fn(ctypes.byref(giris), None, ctypes.byref(entropi), None, None, _UI_YASAK, ctypes.byref(cikis))
    if not ok:
        return None
    try:
        return ctypes.string_at(cikis.pbData, cikis.cbData)
    finally:
        kernel32.LocalFree(cikis.pbData)
        del t1, t2


def koru(veri):
    """bytes -> base64 metin (DPAPI ile sarili) | None."""
    try:
        s = _cagir("CryptProtectData", bytes(veri))
    except Exception as e:                             # noqa: BLE001
        _log.warning("anahtar korunamadı: %s", e)
        return None
    return base64.b64encode(s).decode("ascii") if s else None


def coz(metin):
    """koru() ciktisi -> bytes | None (bozuk, baska kullanici/bilgisayar ya da DPAPI yok)."""
    if not isinstance(metin, str) or not metin or len(metin) > 4096:
        return None
    try:
        return _cagir("CryptUnprotectData", base64.b64decode(metin, validate=True))
    except Exception as e:                             # noqa: BLE001
        _log.info("anahtar çözülemedi: %s", e)
        return None
