"""Telefon esitleme v2: istemci (telefon) tarafinin Python karsiligi (deneme istemcisi, saldiri ortami, testler)."""
import hmac
import secrets
import time

from . import kripto as kr
from .kimlik_sabitleri import (
    SURUM, TAKIM, ZAMAN_PAYI_SN, BASLIK_ZAMAN, BASLIK_NONCE, BASLIK_IMZA, BASLIK_MUHUR, ADIM_TAAHHUT, ADIM_AC,
    TAAHHUT_SIR_BAYT, _ZAMAN_RE, _IMZA_RE)
from .kimlik_bicim import (
    ec_hex, ec_coz, dh_hex, dh_coz, eslestirme_ozeti, taahhut, anahtar_turet, yon_anahtarlari, istek_aad, cevap_aad,
    muhurle, muhur_ac, eslestirme_imzasi)


# ---------------------------------------------------------------- istemci tarafi (deneme istemcisi / testler)
def istek_hazirla(kok, metot, yol, nesne=None, zaman=None, nonce=None):
    """Eslesmis istemci: -> (basliklar, govde). GET: govde bos, muhur baslikta; POST: govde = muhur(JSON)."""
    zaman = str(int(time.time() if zaman is None else zaman))
    nonce = nonce or secrets.token_hex(16)
    duz = b"" if nesne is None else _json(nesne)
    muhur = muhurle(yon_anahtarlari(kok)[0], duz, istek_aad(metot, yol, zaman, nonce))
    b = {BASLIK_ZAMAN: zaman, BASLIK_NONCE: nonce}
    if metot == "GET":
        b[BASLIK_MUHUR] = muhur.hex()
        return b, b""
    b["Content-Type"] = "application/octet-stream"
    return b, muhur


def eslestirme_istegi_hazirla(kod_anahtar, nesne, zaman=None, nonce=None, yol="/v2/eslestir"):
    """Ham imzali eslestirme istegi (nesne aynen gider). Iki adimli akis icin bkz. IstemciEslestirmesi."""
    zaman = str(int(time.time() if zaman is None else zaman))
    nonce = nonce or secrets.token_hex(16)
    govde = _json(nesne)
    return {BASLIK_ZAMAN: zaman, BASLIK_NONCE: nonce, "Content-Type": "application/json; charset=utf-8",
            BASLIK_IMZA: eslestirme_imzasi(kod_anahtar, istek_aad("POST", yol, zaman, nonce), govde)}, govde


def _cevap_zamani(basliklar, istek_nonce, simdi):
    z, n = basliklar.get(BASLIK_ZAMAN), basliklar.get(BASLIK_NONCE)
    if not (isinstance(z, str) and _ZAMAN_RE.fullmatch(z)) or n != istek_nonce:
        return None
    if abs(int(time.time() if simdi is None else simdi) - int(z)) > ZAMAN_PAYI_SN:
        return None
    return z


def cevap_ac(kok, metot, yol, durum, istek_nonce, basliklar, govde, simdi=None, adres=None):
    """Eslesmis istemci: cevap muhrunu acar (zaman ±60, nonce eslesmesi, AAD). adres ("ip:port"): istek BASLIK_ADRES
    ile gittiyse baglandigi adres; cevap yalniz o adrese bagliysa acilir. -> duz bayt | None (KULLANMA)."""
    z = _cevap_zamani(basliklar, istek_nonce, simdi)
    if z is None:
        return None
    return muhur_ac(yon_anahtarlari(kok)[1], govde, cevap_aad(metot, yol, durum, z, istek_nonce, adres))


def eslestirme_cevabi_dogru(kod_anahtar, yol, durum, istek_nonce, basliklar, govde, simdi=None):
    z = _cevap_zamani(basliklar, istek_nonce, simdi)
    i = basliklar.get(BASLIK_IMZA)
    if z is None or not (isinstance(i, str) and _IMZA_RE.fullmatch(i)):
        return False
    return hmac.compare_digest(eslestirme_imzasi(kod_anahtar, cevap_aad("POST", yol, durum, z, istek_nonce), govde), i)


class IstemciEslestirmesi:
    """Telefon tarafinin iki adimli eslestirmesinin Python karsiligi (deneme istemcisi, saldiri ortami, testler; telefon:
    EslestirmeAkisi.kt). gonder(basliklar, govde) -> (durum, cevap_basliklari, cevap_govdesi). Gecici anahtarlar ve r
    nesnede kalir: ayni nesneyle yeniden deneme AYNI C/A ile gider (PC ayni cihazi tanir). PC'nin ilk cevabindaki B
    sabitlenir; sonraki bir cevapta farkli B gelirse eslestirme birakilir (A acildiktan sonra B degistirilemez)."""

    def __init__(self, kod_anahtar, cihaz_adi, saat=time.time):
        self.ka, self.ad, self.saat = kod_anahtar, cihaz_adi, saat
        self.ec = kr.EcAnahtar()
        self.x, self.a_dh = kr.dh_cift()
        self.r = secrets.token_bytes(TAAHHUT_SIR_BAYT)
        self.c = taahhut(cihaz_adi, self.ec.acik, self.a_dh, self.r)
        self.b = None                                 # (b_ec, b_dh): ilk dogrulanan cevaptan sabitlenir
        self.son = None                               # (durum, nesne) son cevap

    def taahhut_govdesi(self):
        return {"surum": SURUM, "takim": TAKIM, "adim": ADIM_TAAHHUT, "cihaz_adi": self.ad, "C": self.c.hex()}

    def acma_govdesi(self):
        return {"surum": SURUM, "takim": TAKIM, "adim": ADIM_AC, "cihaz_adi": self.ad, "A_ec": ec_hex(self.ec.acik),
                "A_dh": dh_hex(self.a_dh), "r": self.r.hex()}

    def _istek(self, gonder, nesne, yol="/v2/eslestir"):
        import json
        b, g = eslestirme_istegi_hazirla(self.ka, nesne, zaman=self.saat(), yol=yol)
        durum, cb, veri = gonder(b, g)
        if durum is None or not eslestirme_cevabi_dogru(self.ka, yol, durum, b[BASLIK_NONCE], cb or {}, veri,
                                                         simdi=self.saat()):
            self.son = (durum, None)
            return durum, None
        try:
            c = json.loads(veri)
        except ValueError:
            c = None
        self.son = (durum, c)
        return durum, c

    def taahhut_gonder(self, gonder):
        """1. adim. -> (durum, nesne). 200'de B sabitlenir (farkli B ikinci kez gelirse ValueError)."""
        durum, c = self._istek(gonder, self.taahhut_govdesi())
        if durum == 200 and isinstance(c, dict):
            b = (ec_coz(c.get("B_ec")), dh_coz(c.get("B_dh")))
            if b[0] is None or b[1] is None:
                raise ValueError("PC'nin anahtari gecersiz")
            if self.b is not None and self.b != b:
                raise ValueError("PC'nin anahtari degisti")
            self.b = b
        return durum, c

    def ac_gonder(self, gonder):
        """2. adim (yalniz B sabitlendikten sonra). -> (durum, nesne)."""
        if self.b is None:
            raise ValueError("once taahhut")
        return self._istek(gonder, self.acma_govdesi())

    def turet(self):
        """-> (K_kok, 6 hane): telefonun kendi ozel anahtarlari + sabitlenmis B."""
        b_ec, b_dh = self.b
        ozet = eslestirme_ozeti(self.ad, self.ec.acik, self.a_dh, b_ec, b_dh)
        return anahtar_turet(self.ka, self.ec.ortak(b_ec), kr.dh_ortak(self.x, b_dh), ozet)

    def kapat(self):
        self.ec.kapat()


def _json(nesne):
    import json
    return json.dumps(nesne, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
