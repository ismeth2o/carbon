"""Koc: harici yapay zeka saglayicisinin API anahtarini guvenli saklama.

Windows: DPAPI (CryptProtectData, kullanici kapsaminda, arayuz istemeden). Sifreli blok yalniz bu Windows kullanicisinin
oturumunda cozulebilir; ayarlarda (eklenti.koc.saglayici_anahtar) base64 olarak durur. Duz metin anahtar ASLA diske,
ayara, loga ya da hata metnine yazilmaz.
Windows disi / DPAPI yoksa: kalici saklama REDDEDILIR; anahtar yalniz bu oturum icin bellekte tutulur (OturumKasasi).
"""
import base64
import sys

AYAR_ANAHTARI = "saglayici_anahtar"
AYAR_BAG = "saglayici_anahtar_bagi"          # anahtarin kaydedildigi saglayici|host (gizli degil)
EK_ENTROPI = b"opus-sayac-koc-saglayici-v1"
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class KasaYok(Exception):
    pass


def _dpapi():
    if sys.platform != "win32":
        raise KasaYok
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    return ctypes, BLOB


def _blob(ctypes, BLOB, veri):
    tampon = ctypes.create_string_buffer(veri, len(veri))
    return BLOB(len(veri), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), tampon


def _cagir(koru, veri):
    ctypes, BLOB = _dpapi()
    from ctypes import wintypes
    giris, t1 = _blob(ctypes, BLOB, veri)
    ent, t2 = _blob(ctypes, BLOB, EK_ENTROPI)
    cikis = BLOB()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    pb = ctypes.POINTER(BLOB)
    islev = crypt32.CryptProtectData if koru else crypt32.CryptUnprotectData
    islev.argtypes = [pb, ctypes.c_void_p, pb, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pb]
    islev.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not islev(ctypes.byref(giris), None, ctypes.byref(ent), None, None, CRYPTPROTECT_UI_FORBIDDEN,
                 ctypes.byref(cikis)):
        raise KasaYok
    try:
        return ctypes.string_at(cikis.pbData, cikis.cbData)
    finally:
        ctypes.memset(cikis.pbData, 0, cikis.cbData)      # cozulmus anahtar bellekte kalmasin
        kernel32.LocalFree(ctypes.cast(cikis.pbData, ctypes.c_void_p))
        ctypes.memset(t1, 0, len(veri))                   # sifrelenecek duz anahtarin kopyasi da
        del t1, t2


def kasa_var_mi():
    try:
        _dpapi()
        return True
    except KasaYok:
        return False


class AnahtarKasasi:
    """get/set: eklenti ayar erisimi. koru/coz enjekte edilebilir (testler)."""

    def __init__(self, get, set_, koru=None, coz=None, kasa_var=None):
        self._get, self._set = get, set_
        self._koru = koru or (lambda b: _cagir(True, b))
        self._coz = coz or (lambda b: _cagir(False, b))
        self._kasa_var = kasa_var if kasa_var is not None else kasa_var_mi
        self._oturum = None                       # kalici kasa yoksa yalniz bellekte

    def kalici_mi(self):
        return bool(self._kasa_var())

    def kaydet(self, anahtar, bag=""):
        """bag: anahtarin gidecegi saglayici|host; baska bag icin oku() None doner (anahtar yeni yere sorulmadan
        gitmez). True: kalici (sifreli) kaydedildi; False: yalniz bu oturum icin bellekte."""
        a = str(anahtar or "").strip()
        if not a:
            self.sil()
            return True
        if not self.kalici_mi():
            self._oturum = (a, bag)
            return False
        blok = self._koru(a.encode("utf-8"))
        self._set(AYAR_ANAHTARI, base64.b64encode(blok).decode("ascii"))
        self._set(AYAR_BAG, str(bag))
        self._oturum = None
        return True

    def bag_yukselt(self, eski, yeni):
        """Kayitli anahtarin bagi eski bicimdeyse (tur|host) ve su anki ayarla ayniysa yeni bicime (tur|sema://host:port)
        tasinir: guncellemeden once kaydedilen anahtar yeniden sorulmaz. Baska bir bag hic degismez."""
        if self._oturum or not eski or eski == yeni:
            return False
        if self._get(AYAR_ANAHTARI, "") and (self._get(AYAR_BAG, "") or "") == eski:
            self._set(AYAR_BAG, str(yeni))
            return True
        return False

    def baska_yere_ait_mi(self, bag):
        """Kayitli bir anahtar var ama baska saglayici/adres icin."""
        if self._oturum:
            return self._oturum[1] != bag
        return bool(self._get(AYAR_ANAHTARI, "")) and (self._get(AYAR_BAG, "") or "") != bag

    def oku(self, bag=""):
        if self._oturum:
            return self._oturum[0] if self._oturum[1] == bag else None
        ham = self._get(AYAR_ANAHTARI, "") or ""
        if not ham or not self.kalici_mi() or (self._get(AYAR_BAG, "") or "") != bag:
            return None
        try:
            return self._coz(base64.b64decode(ham, validate=True)).decode("utf-8")
        except Exception:                          # noqa: BLE001 - baska kullanici/bozuk blok: anahtar yok sayilir
            return None

    def var_mi(self, bag=""):
        return bool(self.oku(bag))

    def sil(self):
        self._oturum = None
        self._set(AYAR_ANAHTARI, "")
        self._set(AYAR_BAG, "")
