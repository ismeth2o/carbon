"""Telefon esitleme v2 kripto temelleri (yalniz stdlib + Windows CNG/bcrypt.dll, ctypes; ek paket yok).

- HKDF-SHA384 (RFC 5869; hmac ile elle).
- ECDH P-384: CNG BCRYPT_ECDH_P384. Acik anahtar SEC1 sikistirilmamis 0x04 || X || Y (97 bayt). Gelen nokta CNG'ye
  verilmeden ONCE burada denetlenir (0 <= x, y < p ve y^2 = x^3 - 3x + b mod p; kofaktor 1, sonsuz nokta bu bicimde
  kodlanamaz). Ortak sir BCryptDeriveKey(BCRYPT_KDF_RAW_SECRET) ile KUCUK-endian gelir: ters cevrilip 48 bayt
  big-endian (x koordinati) verilir.
- MODP-3072: RFC 3526 grup 15, g = 2 (p testte formulden dogrulanir). Gelen deger 2 <= A <= p-2 ve A^q = 1.
- AES-256-GCM: CNG AES + ChainingModeGCM; 96 bit nonce, 128 bit etiket. Etiket tutmazsa None.

Arka uc: ECDH ve AES-GCM iki uygulamayla calisabilir, ayni yuzle (EcAnahtar, gcm_sifrele,
gcm_coz): "cng" (Windows; uretim, ek paket yok) ve "cryptography" (paket kuruluysa; Windows disinda varsayilan, testlerde
CNG'nin bagimsiz karsilastirma ucu). arka_uc() secili olani (yoksa None), arka_uc_sec(ad) degistirir, mevcut_arka_uclar()
kullanilabilenleri verir. Ayni vektorler (tests/vektorler/kripto_v2.json) iki uctan da gecirilir; Windows'ta ikisi
birden varsa ayni girdiyle ayni cikti verdikleri de denetlenir. Uretimde (Windows) secim degismez: CNG.

Uyari: P-384 + MODP-3072 hibriti kuantum sonrasi (PQ) DEGILDIR; yalniz klasik bir zayifliga karsi cift sigortadir.
Tanitici (handle) kurali: algoritma saglayicilari bir kez acilir (paylasilabilir); anahtar/sir tanitycilari her
cagrida yeni acilir ve finally'de kapatilir (is parcaciklari arasinda paylasilmaz).
"""
import ctypes
import hashlib
import hmac
import secrets
import threading
from ctypes import POINTER, Structure, byref, c_ubyte, c_ulong, c_ulonglong, c_void_p, c_wchar_p

# ---------------------------------------------------------------- HKDF-SHA384
HASH = hashlib.sha384
HASH_BAYT = 48


def hkdf_extract(salt, ikm):
    return hmac.new(bytes(salt) if salt else b"\x00" * HASH_BAYT, bytes(ikm), HASH).digest()


def hkdf_expand(prk, info, uzunluk):
    if not 0 < uzunluk <= 255 * HASH_BAYT:
        raise ValueError("hkdf uzunluk")
    cikti, t, i = b"", b"", 0
    while len(cikti) < uzunluk:
        i += 1
        t = hmac.new(prk, t + bytes(info) + bytes([i]), HASH).digest()
        cikti += t
    return cikti[:uzunluk]


def hkdf(ikm, salt, info, uzunluk):
    return hkdf_expand(hkdf_extract(salt, ikm), info, uzunluk)


# ---------------------------------------------------------------- P-384 (dogrulama)
P384_P = int("fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000ffffffff", 16)
P384_B = int("b3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef", 16)
P384_N = int("ffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973", 16)
P384_GX = int("aa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7", 16)
P384_GY = int("3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f", 16)
EC_BAYT = 48
EC_ACIK_BAYT = 1 + 2 * EC_BAYT


def ec_nokta_dogru(acik):
    """SEC1 sikistirilmamis P-384 noktasi (97 bayt) egri uzerinde mi."""
    if not isinstance(acik, (bytes, bytearray)) or len(acik) != EC_ACIK_BAYT or acik[0] != 4:
        return False
    x = int.from_bytes(acik[1:1 + EC_BAYT], "big")
    y = int.from_bytes(acik[1 + EC_BAYT:], "big")
    if not (0 <= x < P384_P and 0 <= y < P384_P):
        return False
    return (y * y - (x * x * x - 3 * x + P384_B)) % P384_P == 0


# ---------------------------------------------------------------- MODP-3072 (RFC 3526 grup 15)
DH_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7"
    "ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864D87602733EC86A64521F2B18177B200C"
    "BBE117577A615D6C770988C0BAD946E208E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF", 16)
DH_G = 2
DH_Q = (DH_P - 1) // 2
DH_BAYT = 384


def dh_dogru(a):
    return isinstance(a, int) and 2 <= a <= DH_P - 2 and pow(a, DH_Q, DH_P) == 1


def dh_cift():
    """(gizli us, acik deger); gizli [2, p-2] araliginda, her eslesmede yeni."""
    x = secrets.randbelow(DH_P - 3) + 2
    return x, pow(DH_G, x, DH_P)


def dh_ortak(gizli, karsi):
    """Ortak sir, 384 bayt big-endian. karsi once dh_dogru ile denetlenmeli."""
    if not dh_dogru(karsi):
        raise ValueError("gecersiz DH degeri")
    return pow(karsi, gizli, DH_P).to_bytes(DH_BAYT, "big")


# ---------------------------------------------------------------- CNG (bcrypt.dll)
class KriptoHatasi(Exception):
    pass


NTSTATUS = ctypes.c_long
STATUS_AUTH_TAG_MISMATCH = 0xC000A002
_ECDH_P384 = "ECDH_P384"
_ECC_ACIK_BLOB, _ECC_OZEL_BLOB = "ECCPUBLICBLOB", "ECCPRIVATEBLOB"
_ECDH_ACIK_P384 = 0x334B4345                       # ECK3
_ECDH_OZEL_P384 = 0x344B4345                       # ECK4
_KDF_HAM = "TRUNCATE"                              # BCRYPT_KDF_RAW_SECRET
GCM_NONCE, GCM_ETIKET = 12, 16


class _AuthInfo(Structure):                        # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO (x64 hizasi ctypes'tan)
    _fields_ = [("cbSize", c_ulong), ("dwInfoVersion", c_ulong), ("pbNonce", c_void_p), ("cbNonce", c_ulong),
                ("pbAuthData", c_void_p), ("cbAuthData", c_ulong), ("pbTag", c_void_p), ("cbTag", c_ulong),
                ("pbMacContext", c_void_p), ("cbMacContext", c_ulong), ("cbAAD", c_ulong), ("cbData", c_ulonglong),
                ("dwFlags", c_ulong)]


_bc = None
_saglayici = {}
_kilit = threading.Lock()


def _dll():
    global _bc
    if _bc is not None:
        return _bc
    try:
        bc = ctypes.WinDLL("bcrypt")
    except (AttributeError, OSError) as e:
        raise KriptoHatasi("CNG yok") from e
    H, HP, U, UP, PB = c_void_p, POINTER(c_void_p), c_ulong, POINTER(c_ulong), POINTER(c_ubyte)
    imzalar = {
        "BCryptOpenAlgorithmProvider": (HP, c_wchar_p, c_wchar_p, U),
        "BCryptCloseAlgorithmProvider": (H, U),
        "BCryptGenerateKeyPair": (H, HP, U, U),
        "BCryptFinalizeKeyPair": (H, U),
        "BCryptExportKey": (H, H, c_wchar_p, PB, U, UP, U),
        "BCryptImportKeyPair": (H, H, c_wchar_p, HP, PB, U, U),
        "BCryptSecretAgreement": (H, H, HP, U),
        "BCryptDeriveKey": (H, c_wchar_p, c_void_p, PB, U, UP, U),
        "BCryptDestroySecret": (H,),
        "BCryptDestroyKey": (H,),
        "BCryptSetProperty": (H, c_wchar_p, PB, U, U),
        "BCryptGenerateSymmetricKey": (H, HP, PB, U, PB, U, U),
        "BCryptEncrypt": (H, PB, U, c_void_p, PB, U, PB, U, UP, U),
        "BCryptDecrypt": (H, PB, U, c_void_p, PB, U, PB, U, UP, U),
    }
    for ad, argtypes in imzalar.items():
        fn = getattr(bc, ad)
        fn.argtypes = list(argtypes)
        fn.restype = NTSTATUS
    _bc = bc
    return bc


def _kontrol(durum, ne):
    if durum != 0:
        raise KriptoHatasi(f"{ne}: 0x{durum & 0xFFFFFFFF:08X}")


def _tampon(veri):
    """bytes -> (ctypes dizi, uzunluk); bos veri icin 1 baytlik sahte tampon (NULL yerine)."""
    veri = bytes(veri)
    t = (c_ubyte * max(1, len(veri))).from_buffer_copy(veri or b"\x00")
    return t, len(veri)


def _alg(ad, gcm=False):
    with _kilit:
        h = _saglayici.get(ad)
        if h is not None:
            return h
        bc = _dll()
        h = c_void_p()
        _kontrol(bc.BCryptOpenAlgorithmProvider(byref(h), ad, None, 0), "saglayici")
        if gcm:
            mod, n = _tampon("ChainingModeGCM\x00".encode("utf-16-le"))
            durum = bc.BCryptSetProperty(h, "ChainingMode", mod, n, 0)
            if durum != 0:
                bc.BCryptCloseAlgorithmProvider(h, 0)
                _kontrol(durum, "GCM kipi")
        _saglayici[ad] = h
        return h


def cng_var():
    try:
        _alg(_ECDH_P384)
        _alg("AES", gcm=True)
        return True
    except KriptoHatasi:
        return False


class _CngEcAnahtar:
    """Gecici P-384 ECDH anahtar cifti (CNG). with ile kullanin ya da kapat() cagirin; her eslesmede yeni."""

    def __init__(self, _tanitici=None):
        bc = _dll()
        alg = _alg(_ECDH_P384)
        self._h = c_void_p()
        if _tanitici is None:
            _kontrol(bc.BCryptGenerateKeyPair(alg, byref(self._h), 384, 0), "anahtar uret")
            try:
                _kontrol(bc.BCryptFinalizeKeyPair(self._h, 0), "anahtar tamamla")
            except KriptoHatasi:
                bc.BCryptDestroyKey(self._h)
                raise
        else:
            self._h = _tanitici
        try:
            self.acik = self._disa_aktar()
        except KriptoHatasi:
            self.kapat()
            raise

    @classmethod
    def ozelden(cls, d, acik):
        """YALNIZ test vektorleri icin: sabit gizli d (48 bayt) + acik nokta (97 bayt)."""
        if len(d) != EC_BAYT or not ec_nokta_dogru(acik):
            raise ValueError("gecersiz ozel anahtar")
        bc = _dll()
        blob, n = _tampon(_ECDH_OZEL_P384.to_bytes(4, "little") + EC_BAYT.to_bytes(4, "little") + bytes(acik[1:])
                          + bytes(d))
        h = c_void_p()
        _kontrol(bc.BCryptImportKeyPair(_alg(_ECDH_P384), None, _ECC_OZEL_BLOB, byref(h), blob, n, 0), "ozel ice al")
        return cls(_tanitici=h)

    def _disa_aktar(self):
        bc = _dll()
        tampon = (c_ubyte * (8 + 2 * EC_BAYT))()
        n = c_ulong()
        _kontrol(bc.BCryptExportKey(self._h, None, _ECC_ACIK_BLOB, tampon, len(tampon), byref(n), 0), "disa aktar")
        ham = bytes(tampon)[:n.value]
        if (len(ham) != 8 + 2 * EC_BAYT or int.from_bytes(ham[:4], "little") != _ECDH_ACIK_P384
                or int.from_bytes(ham[4:8], "little") != EC_BAYT):
            raise KriptoHatasi("beklenmeyen acik anahtar")
        return b"\x04" + ham[8:]

    def ortak(self, karsi_acik):
        """Ortak sir (x koordinati), 48 bayt big-endian. Gecersiz nokta ValueError (CNG'ye verilmeden)."""
        if not ec_nokta_dogru(karsi_acik):
            raise ValueError("gecersiz EC noktasi")
        if self._h is None:
            raise KriptoHatasi("anahtar kapali")
        bc = _dll()
        blob, n = _tampon(_ECDH_ACIK_P384.to_bytes(4, "little") + EC_BAYT.to_bytes(4, "little") + bytes(karsi_acik[1:]))
        karsi, sir = c_void_p(), c_void_p()
        try:
            _kontrol(bc.BCryptImportKeyPair(_alg(_ECDH_P384), None, _ECC_ACIK_BLOB, byref(karsi), blob, n, 0),
                     "acik ice al")
            _kontrol(bc.BCryptSecretAgreement(self._h, karsi, byref(sir), 0), "anlasma")
            cikti = (c_ubyte * EC_BAYT)()
            m = c_ulong()
            _kontrol(bc.BCryptDeriveKey(sir, _KDF_HAM, None, cikti, EC_BAYT, byref(m), 0), "ham sir")
            if m.value != EC_BAYT:
                raise KriptoHatasi("ham sir uzunlugu")
            return bytes(cikti)[::-1]                # CNG kucuk-endian verir
        finally:
            if sir.value:
                bc.BCryptDestroySecret(sir)
            if karsi.value:
                bc.BCryptDestroyKey(karsi)

    def kapat(self):
        if self._h is not None and self._h.value:
            _dll().BCryptDestroyKey(self._h)
        self._h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.kapat()

    def __del__(self):
        try:
            self.kapat()
        except Exception:                            # noqa: BLE001
            pass


def _gcm(sifrele, anahtar, nonce, veri, aad, etiket=None):
    if len(anahtar) != 32 or len(nonce) != GCM_NONCE:
        raise ValueError("gcm parametre")
    bc = _dll()
    alg = _alg("AES", gcm=True)
    k = c_void_p()
    ak, akn = _tampon(anahtar)
    _kontrol(bc.BCryptGenerateSymmetricKey(alg, byref(k), None, 0, ak, akn, 0), "aes anahtar")
    try:
        nt, _ = _tampon(nonce)
        at, an = _tampon(aad)
        et = (c_ubyte * GCM_ETIKET).from_buffer_copy(etiket) if etiket is not None else (c_ubyte * GCM_ETIKET)()
        bilgi = _AuthInfo()
        bilgi.cbSize = ctypes.sizeof(_AuthInfo)
        bilgi.dwInfoVersion = 1
        bilgi.pbNonce, bilgi.cbNonce = ctypes.cast(nt, c_void_p), GCM_NONCE
        bilgi.pbAuthData, bilgi.cbAuthData = (ctypes.cast(at, c_void_p), an) if an else (None, 0)
        bilgi.pbTag, bilgi.cbTag = ctypes.cast(et, c_void_p), GCM_ETIKET
        giris, gn = _tampon(veri)
        cikis = (c_ubyte * max(1, gn))()
        m = c_ulong()
        fn = bc.BCryptEncrypt if sifrele else bc.BCryptDecrypt
        durum = fn(k, giris if gn else None, gn, byref(bilgi), None, 0, cikis if gn else None, gn, byref(m), 0)
        if not sifrele and (durum & 0xFFFFFFFF) == STATUS_AUTH_TAG_MISMATCH:
            return None
        _kontrol(durum, "gcm")
        sonuc = bytes(cikis)[:m.value] if gn else b""
        return sonuc + bytes(et) if sifrele else sonuc
    finally:
        bc.BCryptDestroyKey(k)


def _cng_gcm_sifrele(anahtar, nonce, duz, aad):
    return _gcm(True, anahtar, nonce, duz, aad)


def _cng_gcm_coz(anahtar, nonce, sifreli, aad, etiket):
    return _gcm(False, anahtar, nonce, sifreli, aad, etiket)


# ---------------------------------------------------------------- "cryptography" arka ucu (Windows disi / test)
def _cryptography_var():
    try:
        from cryptography.hazmat.primitives.asymmetric import ec  # noqa: F401
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: F401
        return True
    except Exception:                                # noqa: BLE001
        return False


class _PyEcAnahtar:
    """CNG ile ayni yuz; cryptography paketi (OpenSSL). Gelen nokta yine once ec_nokta_dogru ile denetlenir."""

    def __init__(self, _ozel=None):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        self._ozel = _ozel if _ozel is not None else ec.generate_private_key(ec.SECP384R1())
        self.acik = self._ozel.public_key().public_bytes(serialization.Encoding.X962,
                                                         serialization.PublicFormat.UncompressedPoint)

    @classmethod
    def ozelden(cls, d, acik):
        from cryptography.hazmat.primitives.asymmetric import ec
        if len(d) != EC_BAYT or not ec_nokta_dogru(acik):
            raise ValueError("gecersiz ozel anahtar")
        a = cls(_ozel=ec.derive_private_key(int.from_bytes(bytes(d), "big"), ec.SECP384R1()))
        if a.acik != bytes(acik):
            raise ValueError("gecersiz ozel anahtar")
        return a

    def ortak(self, karsi_acik):
        from cryptography.hazmat.primitives.asymmetric import ec
        if not ec_nokta_dogru(karsi_acik):
            raise ValueError("gecersiz EC noktasi")
        if self._ozel is None:
            raise KriptoHatasi("anahtar kapali")
        karsi = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP384R1(), bytes(karsi_acik))
        sir = self._ozel.exchange(ec.ECDH(), karsi)
        if len(sir) != EC_BAYT:
            raise KriptoHatasi("ham sir uzunlugu")
        return sir

    def kapat(self):
        self._ozel = None


def _py_gcm_sifrele(anahtar, nonce, duz, aad):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(bytes(anahtar)).encrypt(bytes(nonce), bytes(duz), bytes(aad) or None)


def _py_gcm_coz(anahtar, nonce, sifreli, aad, etiket):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        return AESGCM(bytes(anahtar)).decrypt(bytes(nonce), bytes(sifreli) + bytes(etiket), bytes(aad) or None)
    except InvalidTag:
        return None


# ---------------------------------------------------------------- arka uc secimi + ortak yuz
CNG, CRYPTOGRAPHY = "cng", "cryptography"
_UCLAR = {CNG: (cng_var, _CngEcAnahtar, _cng_gcm_sifrele, _cng_gcm_coz),
          CRYPTOGRAPHY: (_cryptography_var, _PyEcAnahtar, _py_gcm_sifrele, _py_gcm_coz)}
_secili = None                                     # None: ilk kullanimda varsayilan (CNG, yoksa cryptography)


def mevcut_arka_uclar():
    """Bu makinede calisan arka uclar (CNG once)."""
    return [ad for ad, (var, *_k) in _UCLAR.items() if var()]


def arka_uc():
    """Secili arka uc adi; hicbiri yoksa None."""
    global _secili
    if _secili is None:
        mevcut = mevcut_arka_uclar()
        _secili = mevcut[0] if mevcut else None
    return _secili


def arka_uc_sec(ad):
    """Arka ucu degistirir (testler; uretimde varsayilan kullanilir). Yoksa / bilinmiyorsa KriptoHatasi."""
    global _secili
    if ad not in _UCLAR or not _UCLAR[ad][0]():
        raise KriptoHatasi(f"arka uç yok: {ad}")
    _secili = ad


def _uc():
    ad = arka_uc()
    if ad is None:
        raise KriptoHatasi("kripto arka ucu yok (CNG ya da cryptography)")
    return _UCLAR[ad]


class EcAnahtar:
    """Gecici P-384 ECDH anahtar cifti (secili arka uc). with ile kullanin ya da kapat() cagirin; her eslesmede yeni.
    acik: SEC1 sikistirilmamis (97 bayt); ortak(karsi_acik): 48 bayt big-endian x (gecersiz nokta ValueError)."""

    def __init__(self, _ic=None):
        self._ic = _ic if _ic is not None else _uc()[1]()
        self.acik = self._ic.acik

    @classmethod
    def ozelden(cls, d, acik):
        """YALNIZ test vektorleri icin: sabit gizli d (48 bayt) + acik nokta (97 bayt)."""
        return cls(_ic=_uc()[1].ozelden(d, acik))

    def ortak(self, karsi_acik):
        if self._ic is None:
            raise KriptoHatasi("anahtar kapali")
        return self._ic.ortak(karsi_acik)

    def kapat(self):
        ic, self._ic = self._ic, None
        if ic is not None:
            ic.kapat()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.kapat()


def gcm_sifrele(anahtar, nonce, duz, aad):
    """-> sifreli || etiket(16)."""
    if len(anahtar) != 32 or len(nonce) != GCM_NONCE:
        raise ValueError("gcm parametre")
    return _uc()[2](anahtar, nonce, duz, aad)


def gcm_coz(anahtar, nonce, sifreli_etiket, aad):
    """-> duz metin | None (etiket tutmadi / kisa)."""
    if len(sifreli_etiket) < GCM_ETIKET:
        return None
    if len(anahtar) != 32 or len(nonce) != GCM_NONCE:
        raise ValueError("gcm parametre")
    return _uc()[3](anahtar, nonce, sifreli_etiket[:-GCM_ETIKET], aad, sifreli_etiket[-GCM_ETIKET:])
