"""Saldiri benzetimi: Windows CNG olmayan makinede (Linux CI / bulut) kripto.py'nin CNG kisimlarinin SAF PYTHON
karsiligi (AES-256-GCM + P-384 ECDH). YALNIZ benzetim ve testler icindir: yavastir, sabit zamanli degildir, uygulamada
KULLANILMAZ. Windows'ta (CNG varken) hicbir sey degistirmez.

kur() -> True: yamalandi | False: CNG zaten var (gercek kripto kullanilir).
Dogruluk tests/vektorler/kripto_v2.json (NIST CAVP AES-GCM, P-384 ECDH) ile denetlenir
(tests/test_saldiri_benzetimi.py).
"""
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from eklentiler.telefon_esitleme import kripto as kr      # noqa: E402

# ---------------------------------------------------------------- AES-256 (FIPS-197)
_SBOX = []


def _sbox_kur():
    p = q = 1
    s = [0] * 256
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1 | q >> 7) & 0xFF) ^ ((q << 2 | q >> 6) & 0xFF) ^ ((q << 3 | q >> 5) & 0xFF) \
            ^ ((q << 4 | q >> 4) & 0xFF)
        s[p] = x ^ 0x63
        if p == 1:
            break
    s[0] = 0x63
    return s


_SBOX = _sbox_kur()


def _xt(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _genislet(anahtar):
    nk, nr = 8, 14
    w = [list(anahtar[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xt(rcon)
        elif i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - nk], t)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)]


def _blok(ak, b):
    s = [x ^ k for x, k in zip(b, ak[0])]
    for r in range(1, 15):
        s = [_SBOX[x] for x in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]           # ShiftRows (sutun-oncelikli)
        if r != 14:
            m = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                m += [a[i] ^ t ^ _xt(a[i] ^ a[(i + 1) % 4]) for i in range(4)]
            s = m
        s = [x ^ k for x, k in zip(s, ak[r])]
    return bytes(s)


# ---------------------------------------------------------------- GCM (NIST SP 800-38D)
_R = 0xE1 << 120


def _gcarp(x, y):
    z, v = 0, y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        v = (v >> 1) ^ _R if v & 1 else v >> 1
    return z


def _ghash(h, aad, c):
    y = 0
    for veri in (aad, c):
        for i in range(0, len(veri), 16):
            y = _gcarp(y ^ int.from_bytes(veri[i:i + 16].ljust(16, b"\0"), "big"), h)
    y = _gcarp(y ^ ((len(aad) * 8) << 64 | len(c) * 8), h)
    return y


def _gcm(anahtar, nonce, veri, aad):
    ak = _genislet(anahtar)
    h = int.from_bytes(_blok(ak, b"\0" * 16), "big")
    j0 = nonce + b"\0\0\0\1"
    cikti = bytearray()
    for i in range(0, len(veri), 16):
        sayac = nonce + (2 + i // 16).to_bytes(4, "big")
        ks = _blok(ak, sayac)
        cikti += bytes(a ^ b for a, b in zip(veri[i:i + 16], ks))
    return ak, h, j0, bytes(cikti)


def gcm_sifrele(anahtar, nonce, duz, aad):
    if len(anahtar) != 32 or len(nonce) != kr.GCM_NONCE:
        raise ValueError("gcm parametre")
    ak, h, j0, c = _gcm(bytes(anahtar), bytes(nonce), bytes(duz), bytes(aad))
    etiket = (int.from_bytes(_blok(ak, j0), "big") ^ _ghash(h, bytes(aad), c)).to_bytes(16, "big")
    return c + etiket


def gcm_coz(anahtar, nonce, sifreli_etiket, aad):
    if len(sifreli_etiket) < kr.GCM_ETIKET:
        return None
    if len(anahtar) != 32 or len(nonce) != kr.GCM_NONCE:
        raise ValueError("gcm parametre")
    c, etiket = bytes(sifreli_etiket[:-16]), bytes(sifreli_etiket[-16:])
    ak, h, j0, duz = _gcm(bytes(anahtar), bytes(nonce), c, bytes(aad))
    beklenen = (int.from_bytes(_blok(ak, j0), "big") ^ _ghash(h, bytes(aad), c)).to_bytes(16, "big")
    import hmac
    return duz if hmac.compare_digest(beklenen, etiket) else None


# ---------------------------------------------------------------- P-384 (afin, saf Python)
def _topla(a, b):
    p = kr.P384_P
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % p == 0:
        return None
    lam = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, p) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, p)
    x = (lam * lam - a[0] - b[0]) % p
    return x, (lam * (a[0] - x) - a[1]) % p


def _carp(k, q):
    r = None
    while k:
        if k & 1:
            r = _topla(r, q)
        q = _topla(q, q)
        k >>= 1
    return r


def _kodla(n):
    return b"\x04" + n[0].to_bytes(48, "big") + n[1].to_bytes(48, "big")


class EcAnahtar:
    """kr.EcAnahtar ile ayni yuz (acik, ortak, kapat, with, ozelden)."""

    def __init__(self, d=None):
        self._d = d if d is not None else secrets.randbelow(kr.P384_N - 1) + 1
        self.acik = _kodla(_carp(self._d, (kr.P384_GX, kr.P384_GY)))

    @classmethod
    def ozelden(cls, d, acik):
        a = cls(int.from_bytes(d, "big"))
        if a.acik != bytes(acik):
            raise ValueError("gecersiz ozel anahtar")
        return a

    def ortak(self, karsi_acik):
        if not kr.ec_nokta_dogru(karsi_acik):
            raise ValueError("gecersiz EC noktasi")
        if self._d is None:
            raise kr.KriptoHatasi("anahtar kapali")
        n = _carp(self._d, (int.from_bytes(karsi_acik[1:49], "big"), int.from_bytes(karsi_acik[49:], "big")))
        if n is None:
            raise kr.KriptoHatasi("anlasma")
        return n[0].to_bytes(48, "big")

    def kapat(self):
        self._d = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.kapat()


_ESKI = {}


def kur():
    """Gercek bir kripto arka ucu (CNG ya da cryptography paketi; kripto.arka_uc()) yoksa kripto.py'nin gcm_sifrele,
    gcm_coz ve EcAnahtar'ini saf Python ile degistirir. kr.cng_var() degismez (gercegi soyler). Donus: yamalandi mi.
    geri_al() ile eski haline doner."""
    if _ESKI or kr.arka_uc() is not None:
        return False                               # zaten yamali (ic ice Ortam) ya da gercek arka uc var
    _ESKI.update(gcm_sifrele=kr.gcm_sifrele, gcm_coz=kr.gcm_coz, EcAnahtar=kr.EcAnahtar)
    kr.gcm_sifrele, kr.gcm_coz, kr.EcAnahtar = gcm_sifrele, gcm_coz, EcAnahtar
    return True


def geri_al():
    for ad, v in _ESKI.items():
        setattr(kr, ad, v)
    _ESKI.clear()
