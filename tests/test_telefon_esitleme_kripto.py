"""Telefon esitleme v2 kripto: resmi vektorler (NIST CAVP P-384 ECDH ve AES-256-GCM, Wycheproof HKDF-SHA384 ve P-384
gecersiz noktalar), RFC 3526 grup 15 ve hibrit eslestirme vektoru. Vektor dosyasi tests/vektorler/kripto_v2.json
Android ile ORTAKTIR. EC acik anahtarlari ayrica CNG'den bagimsiz saf Python ile hesaplanir."""
import json
import os
import sys
import threading
from pathlib import Path

import pytest

from eklentiler.telefon_esitleme import kimlik as km
from eklentiler.telefon_esitleme import kripto as kr

KOK = Path(__file__).resolve().parent.parent
V = json.loads((Path(__file__).parent / "vektorler" / "kripto_v2.json").read_text(encoding="utf-8"))
h = bytes.fromhex

# Bulgu 10 (20 Aralik): eskiden yalniz CNG ile kosuyordu ve Linux/bulutta 47 testin hepsi atlaniyordu. Artik her test
# bu makinedeki HER arka uc ile kosar ("cng" Windows'ta, "cryptography" paket kuruluysa); ayni vektorler iki uctan da
# gecer. Hicbiri yoksa atlanir (atlanma nedeni raporda gorunur).
ARKA_UCLAR = kr.mevcut_arka_uclar()
pytestmark = pytest.mark.skipif(not ARKA_UCLAR, reason="kripto arka ucu yok (CNG ya da cryptography)")


@pytest.fixture(autouse=True, params=ARKA_UCLAR or ["yok"])
def arka_uc(request):
    onceki = kr.arka_uc()
    kr.arka_uc_sec(request.param)
    yield request.param
    kr.arka_uc_sec(onceki)


# ---------------------------------------------------------------- bagimsiz (saf Python) P-384, yalniz test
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


def _acik(d):
    x, y = _carp(int.from_bytes(d, "big"), (kr.P384_GX, kr.P384_GY))
    return b"\x04" + x.to_bytes(48, "big") + y.to_bytes(48, "big")


# ---------------------------------------------------------------- MODP-3072
def _pi_tabani(bit):
    olcek = 1 << (bit + 64)

    def atan_ters(x):
        top, terim, n, isaret = 0, olcek // x, 1, 1
        while terim:
            top += isaret * (terim // n)
            terim //= x * x
            n += 2
            isaret = -isaret
        return top
    return (16 * atan_ters(5) - 4 * atan_ters(239)) >> 64


def _olasi_asal(n, tur=8):
    import random
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    rnd = random.Random(7)
    for _ in range(tur):
        x = pow(rnd.randrange(2, n - 2), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def test_modp3072_rfc3526_grup15():
    assert kr.DH_P == 2 ** 3072 - 2 ** 3008 - 1 + 2 ** 64 * (_pi_tabani(2942) + 1690314)
    assert kr.DH_P == int(V["modp3072"]["p"], 16) and kr.DH_G == V["modp3072"]["g"] == 2
    assert kr.DH_P.bit_length() == 3072 and _olasi_asal(kr.DH_P) and _olasi_asal(kr.DH_Q)   # guvenli asal


def test_dh_deger_denetimi():
    x, a = kr.dh_cift()
    y, b = kr.dh_cift()
    assert kr.dh_ortak(x, b) == kr.dh_ortak(y, a) and len(kr.dh_ortak(x, b)) == 384
    disari = next(v for v in range(3, 100) if pow(v, kr.DH_Q, kr.DH_P) != 1)
    for kotu in (0, 1, kr.DH_P - 1, kr.DH_P, disari, -4, True):
        assert not kr.dh_dogru(kotu)
        assert km.dh_coz(km.dh_hex(kotu) if isinstance(kotu, int) and kotu >= 0 else "x") is None
        with pytest.raises(ValueError):
            kr.dh_ortak(x, kotu)
    assert km.dh_coz(km.dh_hex(a).upper()) is None and km.dh_coz(km.dh_hex(a)[:-1]) is None


# ---------------------------------------------------------------- resmi vektorler
@pytest.mark.parametrize("v", V["ecdh_p384_cavp"], ids=lambda v: v["kaynak"][-10:])
def test_ecdh_p384_nist_cavp(v):
    assert _acik(h(v["ozel"])) == h(v["kendi_acik"])                          # saf Python
    with kr.EcAnahtar.ozelden(h(v["ozel"]), h(v["kendi_acik"])) as a:
        assert a.acik == h(v["kendi_acik"])
        assert a.ortak(h(v["karsi_acik"])) == h(v["ortak"])                  # CNG (kucuk-endian ters cevrildi)


@pytest.mark.parametrize("v", V["ecdh_p384_wycheproof"], ids=lambda v: v["kaynak"].split()[-1])
def test_ecdh_p384_wycheproof(v):
    karsi = h(v["karsi_acik"])
    if v["beklenen"] == "gecerli":
        with kr.EcAnahtar.ozelden(h(v["ozel"]), _acik(h(v["ozel"]))) as a:
            assert a.ortak(karsi) == h(v["ortak"])
    else:
        assert not kr.ec_nokta_dogru(karsi) and km.ec_coz(v["karsi_acik"]) is None
        with kr.EcAnahtar() as a, pytest.raises(ValueError):
            a.ortak(karsi)                                                     # CNG'ye verilmeden


def test_ec_sinir_noktalari():
    p = kr.P384_P.to_bytes(48, "big")
    with kr.EcAnahtar() as a:
        gecerli = a.acik
    for kotu in (b"\x04" + p + gecerli[49:], b"\x04" + gecerli[1:49] + p, b"\x00" * 97, b"\x05" + gecerli[1:],
                 gecerli[:-1], gecerli + b"\x00", b"", None):
        assert not kr.ec_nokta_dogru(kotu)
    assert kr.ec_nokta_dogru(gecerli) and km.ec_coz(gecerli.hex()) == gecerli
    assert km.ec_coz(gecerli.hex().upper()) is None


@pytest.mark.parametrize("v", V["hkdf_sha384"], ids=lambda v: v["kaynak"].split()[-1])
def test_hkdf_sha384_wycheproof(v):
    assert kr.hkdf(h(v["ikm"]), h(v["salt"]), h(v["info"]), v["uzunluk"]) == h(v["okm"])


@pytest.mark.parametrize("v", V["aes256_gcm"], ids=lambda v: v["kaynak"][-25:])
def test_aes256_gcm_nist_cavp(v):
    k, n, aad = h(v["anahtar"]), h(v["nonce"]), h(v["aad"])
    if v["beklenen"] == "gecerli":
        assert kr.gcm_sifrele(k, n, h(v["duz"]), aad) == h(v["sifreli"]) + h(v["etiket"])
        assert kr.gcm_coz(k, n, h(v["sifreli"]) + h(v["etiket"]), aad) == h(v["duz"])
    else:
        assert kr.gcm_coz(k, n, h(v["sifreli"]) + h(v["etiket"]), aad) is None


# ---------------------------------------------------------------- hibrit eslestirme vektoru
def test_hibrit_eslestirme_vektoru():
    v = V["hibrit_eslestirme"]
    ka = km.kod_anahtari(v["kod"])
    assert km.kod_normalle(v["kod"]) == v["kod_normal"] and ka.hex() == v["kod_anahtari"]
    a_ec, b_ec = h(v["A_ec"]), h(v["B_ec"])
    assert _acik(h(v["telefon_ec_ozel"])) == a_ec and _acik(h(v["pc_ec_ozel"])) == b_ec
    with kr.EcAnahtar.ozelden(h(v["telefon_ec_ozel"]), a_ec) as t, kr.EcAnahtar.ozelden(h(v["pc_ec_ozel"]), b_ec) as p:
        assert t.ortak(b_ec) == p.ortak(a_ec) == h(v["ss_ec"])
    x, y = int(v["telefon_dh_ozel"], 16), int(v["pc_dh_ozel"], 16)
    a_dh, b_dh = km.dh_coz(v["A_dh"]), km.dh_coz(v["B_dh"])
    assert a_dh == pow(2, x, kr.DH_P) and b_dh == pow(2, y, kr.DH_P)
    assert kr.dh_ortak(x, b_dh) == kr.dh_ortak(y, a_dh) == h(v["ss_dh"])
    ozet = km.eslestirme_ozeti(v["cihaz_adi"], a_ec, a_dh, b_ec, b_dh)
    import hashlib
    ad = v["cihaz_adi"].encode()
    assert ozet == hashlib.sha384(b"opus-v2-eslestir" + b"p384+modp3072" + len(ad).to_bytes(4, "big") + ad + a_ec
                                  + a_dh.to_bytes(384, "big") + b_ec + b_dh.to_bytes(384, "big")).digest()
    assert ozet.hex() == v["T"]
    assert kr.hkdf_extract(ka, h(v["ss_ec"]) + h(v["ss_dh"])).hex() == v["PRK"]
    kok, sas = km.anahtar_turet(ka, h(v["ss_ec"]), h(v["ss_dh"]), ozet)
    assert (kok.hex(), sas) == (v["K_kok"], v["dogrulama_kodu"])
    assert int.from_bytes(kr.hkdf_expand(h(v["PRK"]), b"opus-v2 sas" + ozet, 4), "big") % 10 ** 6 == int(sas)
    assert [k.hex() for k in km.yon_anahtarlari(kok)] == [v["K_t2p"], v["K_p2t"]]
    e = v["eslestirme_istegi"]
    assert km.istek_aad("POST", e["yol"], e["zaman"], e["nonce"]).hex() == e["aad"]
    assert km.eslestirme_imzasi(ka, h(e["aad"]), e["govde_utf8"].encode()) == e["imza"]
    i = v["istek_muhru"]
    aad = km.istek_aad(i["metot"], i["yol"], i["zaman"], i["nonce"])
    assert aad.hex() == i["aad"]
    assert (h(i["gcm_nonce"]) + kr.gcm_sifrele(h(v["K_t2p"]), h(i["gcm_nonce"]), i["duz_utf8"].encode(), aad)).hex() \
        == i["govde"]
    d = km.Dogrulayici(saat=lambda: int(i["zaman"]))
    d.anahtar_ayarla(kok)
    assert d.dogrula("POST", i["yol"], {km.BASLIK_ZAMAN: i["zaman"], km.BASLIK_NONCE: i["nonce"]}, h(i["govde"])) \
        == (km.TAMAM, km.ESLI, kok, i["duz_utf8"].encode())
    c = v["cevap_muhru"]
    assert km.cevap_aad(c["metot"], c["yol"], c["durum"], c["zaman"], c["istek_nonce"]).hex() == c["aad"]
    assert km.cevap_ac(kok, c["metot"], c["yol"], c["durum"], c["istek_nonce"],
                       {km.BASLIK_ZAMAN: c["zaman"], km.BASLIK_NONCE: c["istek_nonce"]}, h(c["govde"]),
                       simdi=int(c["zaman"])) == c["duz_utf8"].encode()


def test_sunucu_eslestir_iki_tarafta_ayni_anahtar():
    ka = km.kod_anahtari(km.kod_uret())
    with kr.EcAnahtar() as ec:
        x, a_dh = kr.dh_cift()
        b_ec, b_dh, kok, sas = km.sunucu_eslestir(ka, "Pixel", ec.acik, a_dh)
        ss_ec = ec.ortak(b_ec)
        ozet = km.eslestirme_ozeti("Pixel", ec.acik, a_dh, b_ec, b_dh)
    assert km.anahtar_turet(ka, ss_ec, kr.dh_ortak(x, b_dh), ozet) == (kok, sas) and len(kok) == 48
    assert km.anahtar_turet(km.kod_anahtari(km.kod_uret()), ss_ec, kr.dh_ortak(x, b_dh), ozet)[0] != kok   # kod
    assert km.anahtar_turet(ka, ss_ec, kr.dh_ortak(x, b_dh),
                            km.eslestirme_ozeti("Pixe1", ec.acik, a_dh, b_ec, b_dh))[0] != kok    # cihaz adi T'de


def test_cng_is_parcaciklari_arasinda_guvenli():
    hatalar = []

    def calis():
        try:
            for _ in range(20):
                with kr.EcAnahtar() as a, kr.EcAnahtar() as b:
                    assert a.ortak(b.acik) == b.ortak(a.acik)
                k = kr.hkdf(b"x", b"y", b"z", 32)
                m = km.muhurle(k, b"veri", b"aad")
                assert km.muhur_ac(k, m, b"aad") == b"veri"
        except BaseException as e:                     # noqa: BLE001
            hatalar.append(e)
    t = [threading.Thread(target=calis) for _ in range(4)]
    for x in t:
        x.start()
    for x in t:
        x.join(60)
    assert hatalar == []


def test_kuantum_iddiasi_yok():
    """Hibrit PQ DEGILDIR: kodda/arayuzde 'kuantuma dayanikli' yazilmaz (tasarim maddesi 1)."""
    for f in (KOK / "eklentiler" / "telefon_esitleme").glob("*.py"):
        metin = f.read_text(encoding="utf-8").lower()
        assert "kuantuma dayan" not in metin and "post-quantum" not in metin, f.name


# ---------------------------------------------------------------- arka uc secimi (bulgu 10)
def test_arka_uc_secimi(arka_uc):
    assert kr.arka_uc() == arka_uc and arka_uc in kr.mevcut_arka_uclar()
    with pytest.raises(kr.KriptoHatasi):
        kr.arka_uc_sec("yok-boyle-bir-uc")
    if not kr.cng_var():
        with pytest.raises(kr.KriptoHatasi):
            kr.arka_uc_sec(kr.CNG)                                            # CNG olmayan makinede secilemez
    assert kr.arka_uc() == arka_uc                                            # basarisiz secim degistirmez


@pytest.mark.skipif(sys.platform != "win32", reason="Windows'a ozgu: uretimde varsayilan CNG")
def test_windows_varsayilani_cng():
    assert kr.cng_var() and kr.mevcut_arka_uclar()[0] == kr.CNG


def test_ci_windows_iki_arka_uc_birlikte_sinanir():
    """Windows CI (pc-test.yml CARBON_CI_KRIPTO_KARSILASTIR=1) uretim CNG yolunu cryptography ile karsilastirmali: iki
    arka uc yoksa karsilastirma testi sessizce atlanmasin, bu test kalsin."""
    if os.environ.get("CARBON_CI_KRIPTO_KARSILASTIR") != "1":
        pytest.skip("yalniz Windows CI'da zorunlu")
    assert set(ARKA_UCLAR) >= {kr.CNG, kr.CRYPTOGRAPHY}, ARKA_UCLAR


@pytest.mark.skipif(len(ARKA_UCLAR) < 2, reason="karsilastirma icin iki arka uc gerekir (Windows + cryptography)")
def test_arka_uclar_ayni_girdiye_ayni_cikti():
    import secrets
    for _ in range(10):
        d = secrets.token_bytes(48)
        n = (int.from_bytes(d, "big") % (kr.P384_N - 1)) + 1
        d = n.to_bytes(48, "big")
        acik = _acik(d)
        k, non, duz, aad = secrets.token_bytes(32), secrets.token_bytes(12), secrets.token_bytes(37), secrets.token_bytes(9)
        cikti = {}
        for uc in ARKA_UCLAR:
            kr.arka_uc_sec(uc)
            with kr.EcAnahtar() as karsi, kr.EcAnahtar.ozelden(d, acik) as a:
                cikti[uc] = (a.acik, kr.gcm_sifrele(k, non, duz, aad))
                ortak = (karsi.acik, a.ortak(karsi.acik), karsi.ortak(acik))
            assert ortak[1] == ortak[2]
            for diger in ARKA_UCLAR:                                         # bir ucun noktasi digerinde de ayni sir
                kr.arka_uc_sec(diger)
                with kr.EcAnahtar.ozelden(d, acik) as b:
                    assert b.ortak(ortak[0]) == ortak[1]
                assert kr.gcm_coz(k, non, cikti[uc][1], aad) == duz
            kr.arka_uc_sec(uc)
        assert len(set(cikti.values())) == 1
