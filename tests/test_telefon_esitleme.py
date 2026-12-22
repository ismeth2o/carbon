"""Telefon esitleme (PC): kod/anahtar/imza, dogrulayici (zaman, nonce, hiz siniri/kilit), HTTP + UDP sunucusu
(yalniz 127.0.0.1 ve isletim sisteminin verdigi bos kapilar), denetleyici yasam dongusu (kapaliyken kapi yok, ag/profil),
eslestirme, ana is parcacigi koprusu, eklenti yukleme ve Ayarlar karti.
Gercek derslik.db'ye ve uygulama ayarlarina yazilmaz; ag bilgisi (IP, alt ag, profil) enjekte edilir."""
import hashlib
import hmac
import http.client
import ipaddress
import json
import os
import socket
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core import eklenti_yukleyici as ey
from eklentiler.site_engeli import dns_sunucu as dns
from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km
from araclar import esitleme_deneme_istemci as ei
from eklentiler.telefon_esitleme.denetleyici import (AnaKopru, Denetleyici, HATA_AG, HATA_GENEL, HATA_PROFIL,
                                                     UYARI_IKI_CIHAZ)

KOK = Path(__file__).resolve().parent.parent
LOOP = ipaddress.ip_network("127.0.0.0/8")
T0 = 1_800_000_000.0


@pytest.fixture(scope="module", autouse=True)
def _kripto_cng_yoksa_benzetim():
    """Windows CNG yoksa (Linux) muhur/eslestirme testleri saf Python karsiligiyla (araclar/saldiri/yerel_kripto)
    calisir. Eskiden yalniz baska bir test dosyasi bu yamayi birakirsa geciyordu (siraya bagli test)."""
    from araclar.saldiri import yerel_kripto as yk
    yamalandi = yk.kur()
    yield
    if yamalandi:
        yk.geri_al()


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


ANAHTAR = hashlib.sha384(b"test-anahtari").digest()                         # K_kok (48 bayt)


def _hazir(anahtar, metot, yol, nesne=None, zaman=None, nonce=None, ham=None):
    """Muhurlu istek: (basliklar, govde). ham: JSON yerine dogrudan duz bayt (POST)."""
    b, g = km.istek_hazirla(anahtar, metot, yol, nesne, zaman=T0 if zaman is None else zaman, nonce=nonce)
    if ham is not None:
        b2, g = km.istek_hazirla(anahtar, metot, yol, None, zaman=b[km.BASLIK_ZAMAN], nonce=b[km.BASLIK_NONCE])
        g = km.muhurle(km.yon_anahtarlari(anahtar)[0], ham,
                       km.istek_aad(metot, yol, b[km.BASLIK_ZAMAN], b[km.BASLIK_NONCE]))
    return b, g


def _basliklar(anahtar, metot, yol, zaman=None, nonce=None):
    """GET icin: yalniz basliklar (muhur baslikta)."""
    return _hazir(anahtar, metot, yol, zaman=zaman, nonce=nonce)[0]


# ---------------------------------------------------------------- kod ve anahtar
def test_kod_uzunluk_alfabe_bicim():
    assert len(set(km.ALFABE)) == 32 and not set("IO01") & set(km.ALFABE)
    kodlar = {km.kod_uret() for _ in range(200)}
    assert len(kodlar) == 200                                   # 100 bit: tekrar beklenmez
    for k in kodlar:
        assert len(k) == 20 and set(k) <= set(km.ALFABE)
        b = km.kod_bicimle(k)
        assert len(b) == 24 and b.count("-") == 4 and km.kod_normalle(b) == k
    assert km.kod_normalle(" abcd-efgh jklm-npqr-stuv ") == "ABCDEFGHJKLMNPQRSTUV"
    for kotu in ("ABCD-EFGH-JKLM-NPQR-STU", "ABCD-EFGH-JKLM-NPQR-STUO", "ABCD-EFGH-JKLM-NPQR-STU1", None, 5, ""):
        assert km.kod_normalle(kotu) is None
    with pytest.raises(ValueError):
        km.kod_anahtari("kisa")


def test_kod_anahtari_sozlesmedeki_gibi():
    k = "ABCD-EFGH-JKLM-NPQR-STUV"
    prk = hmac.new(b"opus-v2-kod", b"ABCDEFGHJKLMNPQRSTUV", hashlib.sha384).digest()
    beklenen = hmac.new(prk, b"\x01", hashlib.sha384).digest()               # info bos, L = 48 (tek blok)
    assert km.kod_anahtari(k) == beklenen and len(beklenen) == 48
    assert km.kod_anahtari(k.lower()) == km.kod_anahtari(k)


def test_aad_ve_eslestirme_imzasi_sozlesmedeki_gibi():
    lp = lambda s: len(s.encode()).to_bytes(4, "big") + s.encode()          # noqa: E731
    assert km.istek_aad("POST", "/v2/oturumlar", "123", "ab" * 16) == b"".join(
        lp(x) for x in ("opus-v2", "p384+modp3072", "istek", "POST", "/v2/oturumlar", "123", "ab" * 16))
    assert km.cevap_aad("GET", "/v2/durum", 200, "9", "cd" * 16) == b"".join(
        lp(x) for x in ("opus-v2", "p384+modp3072", "cevap", "GET", "/v2/durum", "200", "9", "cd" * 16))
    aad, govde = km.istek_aad("POST", "/v2/eslestir", "1", "ab" * 16), b'{"a":1}'
    oz = hashlib.sha384(govde).digest()
    assert km.eslestirme_imzasi(ANAHTAR, aad, govde) == hmac.new(
        ANAHTAR, aad + len(oz).to_bytes(4, "big") + oz, hashlib.sha384).hexdigest()


def test_muhur_bicimi_ve_rastgele_nonce():
    k_t2p, k_p2t = km.yon_anahtarlari(ANAHTAR)
    assert k_t2p != k_p2t and len(k_t2p) == len(k_p2t) == 32
    m1, m2 = km.muhurle(k_t2p, b"{}", b"aad"), km.muhurle(k_t2p, b"{}", b"aad")
    assert len(m1) == 12 + 2 + 16 and m1[:12] != m2[:12]                      # nonce rastgele, her seferde yeni
    assert km.muhur_ac(k_t2p, m1, b"aad") == b"{}"
    assert km.muhur_ac(k_t2p, m1, b"aaD") is None and km.muhur_ac(k_p2t, m1, b"aad") is None
    assert km.muhur_ac(k_t2p, m1[:27], b"aad") is None and km.muhur_ac(k_t2p, b"", b"aad") is None
    bozuk = bytearray(m1)
    bozuk[13] ^= 1
    assert km.muhur_ac(k_t2p, bytes(bozuk), b"aad") is None


# ---------------------------------------------------------------- dogrulayici
def _dog(saat=None, anahtar=ANAHTAR):
    d = km.Dogrulayici(saat=saat or Saat())
    d.anahtar_ayarla(anahtar)
    return d


def test_gecerli_istek_ve_bozuk_muhur():
    d = _dog()
    b = _basliklar(ANAHTAR, "GET", "/v2/durum")
    assert d.dogrula("GET", "/v2/durum", b, b"") == (km.TAMAM, km.ESLI, ANAHTAR, b"")
    b2 = _basliklar(ANAHTAR, "GET", "/v2/durum")
    assert d.dogrula("GET", "/v2/engel", b2, b"")[0] == km.RED                  # yol AAD'de
    b3, g3 = _hazir(ANAHTAR, "POST", "/v2/oturumlar", {"x": 1})
    assert d.dogrula("POST", "/v2/oturumlar", b3, g3)[:4] == (km.TAMAM, km.ESLI, ANAHTAR, b'{"x":1}')
    b3, g3 = _hazir(ANAHTAR, "POST", "/v2/oturumlar", {"x": 1})
    assert d.dogrula("POST", "/v2/oturumlar", b3, g3[:-1] + bytes([g3[-1] ^ 1]))[0] == km.RED   # etiket
    b4 = _basliklar(hashlib.sha384(b"baska").digest(), "GET", "/v2/durum")
    assert d.dogrula("GET", "/v2/durum", b4, b"")[0] == km.RED                 # baska anahtar
    b5, g5 = _hazir(ANAHTAR, "POST", "/v2/durum")
    assert d.dogrula("GET", "/v2/durum", dict(b5, **{km.BASLIK_MUHUR: g5.hex()}), b"")[0] == km.RED   # metot AAD'de
    b6 = _basliklar(ANAHTAR, "GET", "/v2/durum")
    b6[km.BASLIK_ZAMAN] = str(int(T0) + 1)
    assert d.dogrula("GET", "/v2/durum", b6, b"")[0] == km.RED                 # zaman AAD'de
    b7 = _basliklar(ANAHTAR, "GET", "/v2/durum")
    b7[km.BASLIK_NONCE] = "ee" * 16
    assert d.dogrula("GET", "/v2/durum", b7, b"")[0] == km.RED                 # nonce AAD'de
    b8 = _basliklar(ANAHTAR, "GET", "/v2/durum")
    assert d.dogrula("GET", "/v2/durum", b8, b"x")[0] == km.RED                # GET'te govde yok
    b9, g9 = _hazir(ANAHTAR, "POST", "/v2/oturumlar", {})
    assert d.dogrula("POST", "/v2/oturumlar", dict(b9, **{km.BASLIK_IMZA: "0" * 96}), g9)[0] == km.RED


def test_k_t2p_ile_muhurlu_cevap_istek_olarak_kabul_edilmez():
    """Yon ayrimi: PC'nin cevap anahtariyla (K_p2t) muhurlenen veri istek olarak gecmez."""
    d = _dog()
    b = _basliklar(ANAHTAR, "GET", "/v2/durum")
    sahte = km.muhurle(km.yon_anahtarlari(ANAHTAR)[1], b"", km.istek_aad("GET", "/v2/durum", b[km.BASLIK_ZAMAN],
                                                                          b[km.BASLIK_NONCE]))
    assert d.dogrula("GET", "/v2/durum", dict(b, **{km.BASLIK_MUHUR: sahte.hex()}), b"")[0] == km.RED


@pytest.mark.parametrize("bozuk", [
    {km.BASLIK_ZAMAN: None}, {km.BASLIK_ZAMAN: "12a"}, {km.BASLIK_ZAMAN: "-5"}, {km.BASLIK_NONCE: "ab" * 15},
    {km.BASLIK_NONCE: "zz" * 16}, {km.BASLIK_NONCE: "AB" * 16}, {km.BASLIK_MUHUR: "0" * 55},
    {km.BASLIK_MUHUR: None}])
def test_bozuk_basliklar_reddedilir(bozuk):
    d = _dog()
    b = _basliklar(ANAHTAR, "GET", "/v2/durum")
    b.update(bozuk)
    b = {k: v for k, v in b.items() if v is not None}
    assert d.dogrula("GET", "/v2/durum", b, b"")[0] == km.RED


def test_zaman_payi_60_sn():
    saat = Saat()
    d = _dog(saat)
    # Diskten yuklenen anahtar (onceki calismada da gecerli) icin acilis penceresi: zamani acilis + 60 sn'den once olan
    # istek islenmez (ACILIS). Pay, acilistan 2 dk sonra olculur; zamani uymayan dogrulanmis istek SAAT ile reddedilir.
    assert d.acilis_anahtarlari([ANAHTAR]) is True
    assert d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum", zaman=T0 - 1), b"")[0] == km.ACILIS
    saat.t = T0 + 120
    for fark, sonuc in ((60, km.TAMAM), (-60, km.TAMAM), (61, km.SAAT), (-61, km.SAAT), (3600, km.SAAT)):
        b = _basliklar(ANAHTAR, "GET", "/v2/durum", zaman=saat.t + fark)
        assert d.dogrula("GET", "/v2/durum", b, b"")[0] == sonuc, fark


def test_nonce_tekrari_reddedilir_ve_5_dk_hatirlanir():
    saat = Saat()
    d = _dog(saat)
    n = "a1" * 16
    b = _basliklar(ANAHTAR, "GET", "/v2/durum", nonce=n)
    assert d.dogrula("GET", "/v2/durum", b, b"")[0] == km.TAMAM
    assert d.dogrula("GET", "/v2/durum", b, b"")[0] == km.RED                  # aynen yeniden oynatma
    saat.t += 59                                                               # zaman payi icinde, nonce hatirlaniyor
    assert d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum", zaman=T0, nonce=n), b"")[0] == km.RED
    saat.t = T0 + 299
    b2 = _basliklar(ANAHTAR, "GET", "/v2/durum", zaman=saat.t, nonce=n)
    assert d.dogrula("GET", "/v2/durum", b2, b"")[0] == km.RED                 # 5 dk dolmadi
    saat.t = T0 + 301
    b3 = _basliklar(ANAHTAR, "GET", "/v2/durum", zaman=saat.t, nonce=n)
    assert d.dogrula("GET", "/v2/durum", b3, b"")[0] == km.TAMAM               # 5 dk sonra unutulur


def test_nonce_deposu_sinirli(monkeypatch):
    monkeypatch.setattr(km, "EN_FAZLA_NONCE", 10)
    d = _dog()
    for _ in range(10):
        assert d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum"), b"")[0] == km.TAMAM
    assert d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum"), b"")[0] == km.RED


def test_hiz_siniri_ip_basina_20_hata_sonra_5_dk_kilit():
    saat = Saat()
    d = _dog(saat)
    yabanci = hashlib.sha384(b"yabanci").digest()
    kotu = lambda ip="192.168.1.9": d.dogrula("GET", "/v2/durum", _basliklar(yabanci, "GET", "/v2/durum",
                                                                             zaman=saat.t), b"", ip)
    iyi = lambda ip="192.168.1.9": d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum",
                                                                            zaman=saat.t), b"", ip)
    for _ in range(20):
        assert kotu()[0] == km.RED
    assert not d.kilitli_mi("192.168.1.9")
    assert kotu()[0] == km.RED                                                 # 21. hata -> kilit
    assert d.kilitli_mi("192.168.1.9")
    assert kotu()[0] == km.KILITLI                                             # kilitli IP'nin hatali istegi 429
    assert iyi()[0] == km.TAMAM                                                # dogrulanan istek kilitten muaf
    assert kotu("192.168.1.10")[0] == km.RED and not d.kilitli_mi("192.168.1.10")   # misafir eslinin yerine gecmez
    assert iyi("192.168.1.10")[0] == km.TAMAM
    saat.t += 299
    assert kotu()[0] == km.KILITLI
    saat.t += 2
    assert kotu()[0] == km.RED and not d.kilitli_mi("192.168.1.9")


def test_hata_tablosu_sinirli(monkeypatch):
    monkeypatch.setattr(km, "EN_FAZLA_IP", 8)
    saat = Saat()
    d = _dog(saat)
    for i in range(50):
        d.dogrula("GET", "/v2/durum", {}, b"", f"10.0.0.{i}")
    assert len(d._ipler) <= 9                                                  # 8 + ortak kova


def test_hata_penceresi_1_dk():
    saat = Saat()
    d = _dog(saat)
    yabanci = hashlib.sha384(b"yabanci").digest()
    for i in range(40):
        saat.t = T0 + i * 4                                                    # 4 sn'de bir: dakikada 15 < 20
        d.dogrula("GET", "/v2/durum", _basliklar(yabanci, "GET", "/v2/durum", zaman=saat.t), b"")
    assert not d.kilitli_mi()


def _esl_istegi(kod_anahtar, nesne=None, zaman=None, nonce=None):
    return km.eslestirme_istegi_hazirla(kod_anahtar, nesne or {"x": 1}, zaman=T0 if zaman is None else zaman,
                                        nonce=nonce)


def test_bekleyen_kod_anahtari_yalniz_imzali_eslestirmede_ve_sureli():
    saat = Saat()
    d = km.Dogrulayici(saat=saat)
    yeni = km.kod_anahtari(km.kod_uret())
    b, g = _esl_istegi(yeni)
    assert d.dogrula("POST", "/v2/eslestir", b, g)[0] == km.RED                # bekleyen yok
    d.bekleyen_ayarla(yeni, T0 + 300)
    b, g = _esl_istegi(yeni)
    assert d.dogrula("POST", "/v2/eslestir", b, g) == (km.TAMAM, km.BEKLEYEN, yeni, g)
    b, g = _esl_istegi(yeni)
    assert d.dogrula("POST", "/v2/eslestir", b, g + b" ")[0] == km.RED         # govde imzada
    b, g = _esl_istegi(yeni)
    assert d.dogrula("POST", "/v2/oturumlar", b, g)[0] == km.RED               # yol imzada
    assert d.dogrula("GET", "/v2/durum", _basliklar(yeni, "GET", "/v2/durum"), b"")[0] == km.RED   # muhurle gecmez
    d.anahtar_ayarla(ANAHTAR)
    assert d.dogrula("GET", "/v2/durum", _basliklar(ANAHTAR, "GET", "/v2/durum"), b"")[1] == km.ESLI
    saat.t = T0 + 300
    assert not d.bekleyen_var()
    b, g = _esl_istegi(yeni, zaman=saat.t)
    assert d.dogrula("POST", "/v2/eslestir", b, g)[0] == km.RED


def test_cevap_ac_ve_eslestirme_cevabi():
    n, z = "0f" * 16, str(int(T0))
    veri = km.muhurle(km.yon_anahtarlari(ANAHTAR)[1], b"{}", km.cevap_aad("GET", "/v2/durum", 200, z, n))
    b = {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: n}
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 200, n, b, veri, simdi=T0) == b"{}"
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 401, n, b, veri, simdi=T0) is None          # durum AAD'de
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/engel", 200, n, b, veri, simdi=T0) is None          # yol
    assert km.cevap_ac(ANAHTAR, "POST", "/v2/durum", 200, n, b, veri, simdi=T0) is None         # metot
    b2 = {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: "1f" * 16}
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 200, "1f" * 16, b2, veri, simdi=T0) is None  # baska istege takma
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 200, n, b, veri, simdi=T0 + 61) is None
    ka = km.kod_anahtari(km.kod_uret())
    imza = km.eslestirme_imzasi(ka, km.cevap_aad("POST", "/v2/eslestir", 200, z, n), b"{}")
    b3 = {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: n, km.BASLIK_IMZA: imza}
    assert km.eslestirme_cevabi_dogru(ka, "/v2/eslestir", 200, n, b3, b"{}", simdi=T0)
    assert not km.eslestirme_cevabi_dogru(ka, "/v2/eslestir", 409, n, b3, b"{}", simdi=T0)
    assert not km.eslestirme_cevabi_dogru(ka, "/v2/eslestir", 200, n, b3, b"{ }", simdi=T0)


# ---------------------------------------------------------------- ag
def test_kaynak_uygun_yalniz_ozel_ve_alt_ag():
    ev = [ipaddress.ip_network("192.168.1.0/24")]
    assert ag.kaynak_uygun("192.168.1.20", ev)
    assert not ag.kaynak_uygun("192.168.2.20", ev)                             # baska alt ag
    assert not ag.kaynak_uygun("8.8.8.8", [ipaddress.ip_network("8.8.8.0/24")])   # genel IP asla
    assert not ag.kaynak_uygun("fe80::1", ev) and not ag.kaynak_uygun("bozuk", ev)
    assert ag.kaynak_uygun("::ffff:192.168.1.20", ev)


class _Sunucu:
    """127.0.0.1'de, isletim sisteminin verdigi bos kapida gercek EsitlemeSunucusu (isleyici dogrudan)."""

    def __init__(self, aglar=(LOOP,), saat=None, kesif=True):
        self.saat = saat or Saat(time.time())
        self.dog = km.Dogrulayici(saat=self.saat)
        self.dog.anahtar_ayarla(ANAHTAR)
        self.cagrilar = []
        self.s = ag.EsitlemeSunucusu("127.0.0.1", self.dog, self._isle, list(aglar), portlar=(0,),
                                     kesif_portu=0 if kesif else None, pc_adi="EV-PC", saat=self.saat)
        self.s.baslat()

    def _isle(self, metot, yol, govde, tur, anahtar, ip=None, saat_farki=0):
        self.cagrilar.append((metot, yol, govde, tur))
        return 200, {"yol": yol, "ad": "Kimya ğüşİ"}

    def istek(self, metot, yol, nesne=None, anahtar=ANAHTAR, basliklar=None, govde=None):
        c = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=5)
        if basliklar is None:
            b, g = km.istek_hazirla(anahtar, metot, yol, nesne, zaman=self.saat())
            g = g if govde is None else govde
        else:
            b, g = basliklar, govde or b""
        c.request(metot, yol, body=g or None, headers=b)
        r = c.getresponse()
        veri = r.read()
        c.close()
        return r, veri, b


@pytest.fixture
def sunucu():
    s = _Sunucu()
    yield s
    s.s.durdur()


def test_sunucu_muhurlu_cevap(sunucu):
    r, veri, b = sunucu.istek("GET", "/v2/durum")
    assert r.status == 200 and r.getheader("Content-Type") == "application/octet-stream"
    assert b"Kimya" not in veri and b"yol" not in veri                         # icerik sifreli
    duz = km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 200, b[km.BASLIK_NONCE], r.headers, veri, simdi=sunucu.saat())
    assert json.loads(duz) == {"yol": "/v2/durum", "ad": "Kimya ğüşİ"}
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/durum", 201, b[km.BASLIK_NONCE], r.headers, veri,
                       simdi=sunucu.saat()) is None                            # durum degistirilemez
    assert "Python" not in (r.getheader("Server") or "") and r.getheader(km.BASLIK_IMZA) is None
    assert sunucu.cagrilar == [("GET", "/v2/durum", b"", km.ESLI)]
    r, veri, b = sunucu.istek("POST", "/v2/oturumlar", {"a": "ğ"})
    assert r.status == 200 and sunucu.cagrilar[-1] == ("POST", "/v2/oturumlar", '{"a":"ğ"}'.encode(), km.ESLI)


def test_sunucu_hatali_imza_401_bos_govde(sunucu):
    r, veri, _ = sunucu.istek("GET", "/v2/durum", anahtar=hashlib.sha384(b"y").digest())
    assert r.status == 401 and veri == b"" and r.getheader(km.BASLIK_IMZA) is None
    r, veri, _ = sunucu.istek("GET", "/v2/durum", basliklar={})
    assert r.status == 401 and veri == b""
    assert sunucu.cagrilar == []


def test_sunucu_tekrar_oynatma_401(sunucu):
    r, _, b = sunucu.istek("GET", "/v2/durum")
    assert r.status == 200
    r2, veri, _ = sunucu.istek("GET", "/v2/durum", basliklar=b)
    assert r2.status == 401 and veri == b"" and len(sunucu.cagrilar) == 1


def test_sunucu_govde_siniri_64_kb(sunucu):
    r, veri, _ = sunucu.istek("POST", "/v2/oturumlar", govde=b"x" * (64 * 1024 + 1))
    assert r.status == 413 and veri == b"" and sunucu.cagrilar == []        # cozmeden once
    b, _ = km.istek_hazirla(ANAHTAR, "POST", "/v2/oturumlar", zaman=sunucu.saat())
    tam = km.muhurle(km.yon_anahtarlari(ANAHTAR)[0], b" " * (64 * 1024 - 28),
                     km.istek_aad("POST", "/v2/oturumlar", b[km.BASLIK_ZAMAN], b[km.BASLIK_NONCE]))
    r, _, _ = sunucu.istek("POST", "/v2/oturumlar", basliklar=b, govde=tam)
    assert r.status == 200 and len(tam) == 64 * 1024

    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=sunucu.saat())
    r, veri, _ = sunucu.istek("GET", "/v2/durum", basliklar=b, govde=b"x")
    assert r.status == 400 and veri == b""                                    # GET'te govde yok


def test_sunucu_kilitliyken_429(sunucu):
    z = hashlib.sha384(b"z").digest()
    for _ in range(21):
        sunucu.istek("GET", "/v2/durum", anahtar=z)
    r, veri, _ = sunucu.istek("GET", "/v2/durum", anahtar=z)
    assert r.status == 429 and veri == b"" and sunucu.cagrilar == []
    r, _, _ = sunucu.istek("GET", "/v2/durum")                                # gecerli imza: kilitten muaf
    assert r.status == 200


def test_sunucu_desteklenmeyen_metot_bilgisiz():
    s = _Sunucu(kesif=False)
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.s.port, timeout=5)
        c.request("DELETE", "/v2/durum")
        r = c.getresponse()
        assert r.status == 501 and r.read() == b""
    finally:
        s.s.durdur()


def test_izinli_alt_ag_disindan_baglanti_islenmez():
    s = _Sunucu(aglar=[ipaddress.ip_network("192.168.1.0/24")], kesif=False)   # 127.0.0.1 izinli degil
    try:
        c = http.client.HTTPConnection("127.0.0.1", s.s.port, timeout=5)
        c.request("GET", "/v2/durum", headers=km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.saat())[0])
        with pytest.raises((http.client.RemoteDisconnected, ConnectionError, OSError)):
            c.getresponse()
        assert s.cagrilar == []
    finally:
        s.s.durdur()


def test_udp_kesif(sunucu):
    """Tur 3 B8: eslesmis PC etiketsiz istege cevap vermez (parmak izi yok); esli anahtarla HMAC'li istege nonce'a ve
    kendi adresine bagli etiketle cevap verir. Bilgisayar adi hicbir cevapta yok."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.settimeout(0.6)
    try:
        u.sendto(b"OPUS?v2", ("127.0.0.1", sunucu.s.kesif_port))                 # etiketsiz: cevap yok
        with pytest.raises(socket.timeout):
            u.recvfrom(256)
        u.settimeout(3)
        istek = km.esli_kesif_istegi(ANAHTAR, zaman=sunucu.saat())
        u.sendto(istek, ("127.0.0.1", sunucu.s.kesif_port))
        veri, _ = u.recvfrom(256)
        nonce = istek.decode().split(" ")[2]
        assert veri.decode() == f"OPUS!v2 {sunucu.s.port} " + km.kesif_cevap_etiketi(ANAHTAR, nonce, "127.0.0.1",
                                                                                     sunucu.s.port)
        assert b"EV-PC" not in veri
        u.settimeout(0.6)
        u.sendto(istek, ("127.0.0.1", sunucu.s.kesif_port))                      # ayni istegin tekrari: cevap yok
        with pytest.raises(socket.timeout):
            u.recvfrom(256)
        yabanci = km.esli_kesif_istegi(b"y" * 48, zaman=sunucu.saat())           # anahtari bilmeyen
        u.sendto(yabanci, ("127.0.0.1", sunucu.s.kesif_port))
        with pytest.raises(socket.timeout):
            u.recvfrom(256)
        u.sendto(km.esli_kesif_istegi(ANAHTAR, zaman=sunucu.saat() - 120), ("127.0.0.1", sunucu.s.kesif_port))
        with pytest.raises(socket.timeout):                                      # bayat istek
            u.recvfrom(256)
        u.sendto(b"OPUS?v1", ("127.0.0.1", sunucu.s.kesif_port))                 # eski surume cevap yok
        with pytest.raises(socket.timeout):
            u.recvfrom(256)
    finally:
        u.close()


def test_durdurunca_kapilar_kapanir():
    s = _Sunucu()
    port, kport = s.s.port, s.s.kesif_port
    s.s.durdur()
    assert not s.s.calisiyor()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        u.bind(("127.0.0.1", kport))                                           # UDP kapisi da bosaldi
    finally:
        u.close()


def test_kapi_doluysa_siradaki_denenir():
    dolu = socket.socket()
    dolu.bind(("127.0.0.1", 0))
    dolu.listen(1)
    p = dolu.getsockname()[1]
    try:
        s = ag.EsitlemeSunucusu("127.0.0.1", km.Dogrulayici(), lambda *a: (200, {}), [LOOP], portlar=(p, 0),
                                kesif_portu=None)
        s.baslat()
        assert s.port not in (None, p)
        s.durdur()
        s2 = ag.EsitlemeSunucusu("127.0.0.1", km.Dogrulayici(), lambda *a: (200, {}), [LOOP], portlar=(p,),
                                 kesif_portu=None)
        with pytest.raises(OSError):
            s2.baslat()
        assert s2.port is None
    finally:
        dolu.close()


def test_yavas_istemci_toplam_sure_ile_kesilir(monkeypatch):
    monkeypatch.setattr(ag, "BAGLANTI_SURESI", 1.0)
    s = _Sunucu(kesif=False)
    try:
        yavas = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
        bas = time.monotonic()
        kapandi = False
        for ch in b"GET /v2/durum HTTP/1.0\r\nX-Opus-Zaman: 1\r\n":        # her 0.3 sn'de bir bayt
            try:
                yavas.sendall(bytes([ch]))
            except OSError:
                kapandi = True
                break
            time.sleep(0.3)
            if time.monotonic() - bas > 4:
                break
        if not kapandi:
            yavas.settimeout(3)
            try:
                kapandi = yavas.recv(10) == b""
            except OSError:
                kapandi = True
        assert kapandi and time.monotonic() - bas < 4
        yavas.close()
        r, _, _ = s.istek("GET", "/v2/durum")
        assert r.status == 200
    finally:
        s.s.durdur()


def test_yavas_istemci_digerlerini_bekletmez_ve_havuz_sinirli(monkeypatch):
    monkeypatch.setattr(ag, "BAGLANTI_SURESI", 5.0)
    monkeypatch.setattr(ag, "EN_FAZLA_IP_BAGLANTI", 10)                      # havuz siniri tek IP'den denenir
    s = _Sunucu(kesif=False)
    yavaslar = []
    try:
        yavaslar.append(socket.create_connection(("127.0.0.1", s.s.port), timeout=5))
        yavaslar[0].sendall(b"GET /v2/du")
        time.sleep(0.2)
        bas = time.monotonic()
        r, _, _ = s.istek("GET", "/v2/durum")                                 # yavas olan beklerken hemen
        assert r.status == 200 and time.monotonic() - bas < 1.5
        for _ in range(ag.EN_FAZLA_IS - 1):                                    # tum is yerlerini doldur
            k = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
            k.sendall(b"GET /v2/du")
            yavaslar.append(k)
        time.sleep(0.3)
        assert s.s.aktif_baglanti() == ag.EN_FAZLA_IS
        fazla = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
        fazla.settimeout(2)
        try:
            assert fazla.recv(10) == b""                                       # bekletilmeden kapatildi
        except ConnectionError:
            pass
        fazla.close()
    finally:
        bas = time.monotonic()
        s.s.durdur()                                                           # acik yavas baglantilar varken
        assert time.monotonic() - bas < 2.5
        for k in yavaslar:
            k.close()


def test_ip_basina_en_fazla_iki_baglanti(monkeypatch):
    monkeypatch.setattr(ag, "BAGLANTI_SURESI", 5.0)
    s = _Sunucu(kesif=False)
    yavaslar = []
    try:
        for _ in range(ag.EN_FAZLA_IP_BAGLANTI):
            k = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
            k.sendall(b"GET /v2/du")
            yavaslar.append(k)
        time.sleep(0.3)
        fazla = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
        fazla.settimeout(2)
        try:
            assert fazla.recv(10) == b""                                       # ayni IP'nin payi dolu
        except ConnectionError:
            pass
        fazla.close()
        baska = socket.create_connection(("127.0.0.1", s.s.port), timeout=5, source_address=("127.0.0.2", 0))
        baska.close()                                                          # baska IP'nin yeri var
        time.sleep(0.3)
        assert s.s._http._ip_sayac.get("127.0.0.2", 0) == 0                    # birakildi
        for k in yavaslar:
            k.close()
        yavaslar.clear()
        son = time.monotonic() + 3
        while s.s._http._ip_sayac and time.monotonic() < son:
            time.sleep(0.05)
        assert s.s._http._ip_sayac == {}                                       # sayac sizmaz
        r, _, _ = s.istek("GET", "/v2/durum")
        assert r.status == 200
    finally:
        s.s.durdur()
        for k in yavaslar:
            k.close()


def test_durdur_yavas_baglantida_donmaz():
    s = _Sunucu(kesif=False)
    yavas = socket.create_connection(("127.0.0.1", s.s.port), timeout=5)
    yavas.sendall(b"POST /v2/oturumlar HTTP/1.0\r\nContent-Length: 1000\r\n\r\n{")
    time.sleep(0.3)
    bas = time.monotonic()
    s.s.durdur()
    assert time.monotonic() - bas < 2.5 and not s.s.calisiyor()
    yavas.settimeout(2)
    try:
        assert yavas.recv(10) == b""
    except ConnectionError:
        pass
    yavas.close()


def test_pc_adi_temizlenir():
    assert ag._pc_adi("Ev PC\n" + "x" * 80) == "EvPC" + "x" * 36
    assert ag._pc_adi("") == "PC"


# ---------------------------------------------------------------- ana is parcacigi koprusu
def _pompala(fn):
    """fn'i yan is parcaciginda calistirir, biterken ana is parcaciginda Qt olaylarini isler."""
    kutu = {}

    def calis():
        try:
            kutu["sonuc"] = fn()
        except BaseException as e:                 # noqa: BLE001
            kutu["hata"] = e
    t = threading.Thread(target=calis)
    t.start()
    son = time.monotonic() + 15
    while t.is_alive() and time.monotonic() < son:
        QApplication.processEvents()
        time.sleep(0.005)
    t.join(1)
    if "hata" in kutu:
        raise kutu["hata"]
    return kutu.get("sonuc")


def test_kopru_isi_ana_is_parcaciginda_calistirir(app):
    k = AnaKopru(zaman_asimi=5)
    assert _pompala(lambda: k.cagir(lambda: threading.current_thread() is threading.main_thread()))
    with pytest.raises(ZeroDivisionError):
        _pompala(lambda: k.cagir(lambda: 1 / 0))


def test_kopru_zaman_asimi_isi_iptal_eder(app):
    k = AnaKopru(zaman_asimi=0.2)
    calisti = []
    t = threading.Thread(target=lambda: pytest.raises(TimeoutError, k.cagir, lambda: calisti.append(1)))
    t.start()
    t.join(3)                                      # ana is parcacigi olay islemiyor -> zaman asimi
    QApplication.processEvents()                   # gec kalan is calistirilmaz
    assert calisti == []
    iptal = threading.Event()
    iptal.set()
    bas = time.monotonic()
    t = threading.Thread(target=lambda: pytest.raises(TimeoutError, k.cagir, lambda: calisti.append(2), iptal))
    t.start()
    t.join(3)
    QApplication.processEvents()
    assert calisti == [] and time.monotonic() - bas < 0.2 + 0.5


# ---------------------------------------------------------------- denetleyici
class SahteServis:
    def __init__(self):
        self.cagrilar = []

    def isle(self, metot, yol, govde, saat_farki=0):
        self.cagrilar.append((metot, yol))
        return 200, {"ok": True}


_SAHTE_DPAPI_ON_EK = b"sahte-dpapi:"


def _sahte_koru(veri):
    """Windows disinda DPAPI yok: kalicilik akisi tersinir sahte sarmayla sinanir (duz anahtar diske gitmez)."""
    import base64
    return base64.b64encode(_SAHTE_DPAPI_ON_EK + bytes(b ^ 0x5A for b in veri)).decode("ascii")


def _sahte_coz(metin):
    import base64
    try:
        ham = base64.b64decode(metin, validate=True)
    except Exception:
        return None
    if not ham.startswith(_SAHTE_DPAPI_ON_EK):
        return None
    return bytes(b ^ 0x5A for b in ham[len(_SAHTE_DPAPI_ON_EK):])


def _den(app, ayar=None, profil=dns.PROFIL_OZEL, ip="192.168.1.50", saat=None, **kw):
    if os.name != "nt":
        kw.setdefault("koru_f", _sahte_koru)
        kw.setdefault("coz_f", _sahte_coz)
    ag_bilgi = {"ip": ip, "profil": profil, "ag": ipaddress.ip_network("192.168.1.0/24")}
    d = Denetleyici(Ayar() if ayar is None else ayar, SahteServis(), saat=saat or Saat(time.time()),
                    ip_f=lambda: ag_bilgi["ip"], ag_f=lambda _ip: ag_bilgi["ag"] if ag_bilgi["ip"] else None,
                    profil_f=lambda _ip: ag_bilgi["profil"], adres="127.0.0.1", portlar=(0,), kesif_portu=0,
                    kopru=AnaKopru(5), pc_adi="EV-PC", **kw)
    d.ag_bilgi = ag_bilgi
    return d


def _istek(d, metot, yol, anahtar, nesne=None, ham=None):
    """Muhurlu istek (anahtar = K_kok ya da yanlis anahtar). ham: kod anahtariyla HMAC imzali eslestirme govdesi."""
    def yap():
        c = http.client.HTTPConnection("127.0.0.1", d.port(), timeout=10)
        if ham is not None:
            z, n = str(int(d.saat())), os.urandom(16).hex()
            b = {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: n,
                 km.BASLIK_IMZA: km.eslestirme_imzasi(anahtar, km.istek_aad(metot, yol, z, n), ham)}
            g = ham
        else:
            b, g = km.istek_hazirla(anahtar, metot, yol, nesne, zaman=d.saat())
        c.request(metot, yol, body=g or None, headers=b)
        r = c.getresponse()
        return r.status, r.read()
    return _pompala(yap)


def test_kapaliyken_hic_kapi_yok(app):
    d = _den(app)
    assert not d.acik() and d.baslat() is False and d.sunucu is None and d.port() is None
    d.eslestirme_baslat()                                                      # kod olsa da ayar kapali
    assert d.sunucu is None
    d.acik_ayarla(True)
    assert d.sunucu is not None and d.calisiyor()
    port = d.port()
    d.acik_ayarla(False)
    assert d.sunucu is None and d.kod is None
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()


def test_acik_ama_eslesme_ve_kod_yokken_kapi_yok(app):
    d = _den(app, Ayar({"acik": True}))
    assert d.baslat() is False and d.sunucu is None
    d.eslestirme_baslat()
    assert d.calisiyor()
    d.eslestirme_iptal()
    assert d.sunucu is None
    d.durdur()


def test_kod_suresi_dolunca_sunucu_kapanir(app):
    saat = Saat(time.time())
    d = _den(app, Ayar({"acik": True}), saat=saat)
    d.eslestirme_baslat()
    assert d.calisiyor() and 299 <= d.kod_kalan_sn() <= 300
    saat.t += 301
    d.denetle()
    assert d.kod is None and d.sunucu is None
    d.durdur()


@pytest.mark.parametrize("profil, hata", [(dns.PROFIL_GENEL, HATA_GENEL), (None, HATA_PROFIL),
                                          (dns.PROFIL_ETKI_ALANI, HATA_GENEL)])
def test_ozel_olmayan_agda_acilmaz(app, profil, hata):
    d = _den(app, Ayar({"acik": True}), profil=profil)
    d.eslestirme_baslat()
    assert d.sunucu is None and d.hata == hata


def test_ag_degisince_durur_ve_yeniden_kurulur(app):
    d = _den(app, Ayar({"acik": True}))
    d.eslestirme_baslat()
    assert d.calisiyor()
    d.ag_bilgi["ip"] = None
    d.denetle()
    assert d.sunucu is None and d.hata == HATA_AG
    d.ag_bilgi["ip"] = "192.168.1.51"
    d.denetle()
    assert d.calisiyor() and d.hata is None
    d.ag_bilgi["profil"] = dns.PROFIL_GENEL
    d.denetle()
    assert d.sunucu is None and d.hata == HATA_GENEL
    d.durdur()


def _adres(d):
    return f"127.0.0.1:{d.port()}"


def _eslestir(d, kod=None, ad="Pixel 8", karar="onayla", yazdir=None):
    """Basvuru istemcisiyle (araclar/esitleme_deneme_istemci.py) gercek DH eslestirmesi; aday gelince karar verilir
    (karar: "onayla" | "reddet" | callable(d) | None). Donus: kalici anahtar."""
    kod, adres, kutu = kod or d.kod, _adres(d), {}

    def calis():
        try:
            kutu["k"] = ei.eslestir(adres, kod, ad, bekle_sn=10, aralik=0.05, yazdir=yazdir or (lambda *_: None))
        except BaseException as e:                 # noqa: BLE001
            kutu["h"] = e
    t = threading.Thread(target=calis)
    t.start()
    son = time.monotonic() + 20
    while t.is_alive() and time.monotonic() < son:
        QApplication.processEvents()
        if d.aday is not None and karar is not None:
            if callable(karar):
                karar(d)
            elif karar == "onayla":                       # kullanici telefondaki kodu PC'ye yazar
                d.onayla(d.aday["dogrulama"])
            else:
                getattr(d, karar)()
            karar = None
        time.sleep(0.005)
    t.join(1)
    if "h" in kutu:
        raise kutu["h"]
    return kutu["k"]


def _esl_adimi(d, kod, ad="Yabancı"):
    """Elle iki adimli eslestirme (onaysiz): (durum, 1. adim cevabi | hata cevabi, K_kok|None). Cevap imzalari kod
    anahtariyla dogrulanir (kimlik.IstemciEslestirmesi)."""
    ka = km.kod_anahtari(kod)
    ist = km.IstemciEslestirmesi(ka, ad)

    def gonder(b, g):
        c = http.client.HTTPConnection("127.0.0.1", d.port(), timeout=10)
        c.request("POST", "/v2/eslestir", body=g, headers=b)
        r = c.getresponse()
        return r.status, r.headers, r.read()
    try:
        durum, c1 = _pompala(lambda: ist.taahhut_gonder(gonder))
        assert c1 is not None                                                  # imza dogrulandi
        if durum != 200:
            return durum, c1, None
        durum, c2 = _pompala(lambda: ist.ac_gonder(gonder))
        assert c2 is not None
        if durum != 200:
            return durum, c2, None
        kok, sas = ist.turet()
    finally:
        ist.kapat()
    assert sas == d.aday["dogrulama"]                                          # telefondaki kod = PC adayinin kodu
    return durum, c1, kok


def _dpapi(sys_platform=None):
    """Windows'ta gercek DPAPI (gizli.py); baska yerde ters cevrilebilir sahte sarma (yalniz kaliciligi sinamak icin)."""
    import base64
    import sys
    if (sys_platform or sys.platform) == "win32":
        return {}
    return {"koru_f": lambda k: "SAHTE" + base64.b64encode(bytes(k)[::-1]).decode("ascii"),
            "coz_f": lambda m: (base64.b64decode(m[5:])[::-1] if isinstance(m, str) and m.startswith("SAHTE") else None)}


def test_eslestirme_dh_onay_ve_kod_sonra_ise_yaramaz(app):
    ayar = Ayar({"acik": True})
    d = _den(app, ayar, **_dpapi())
    kod = d.eslestirme_baslat()
    ka = km.kod_anahtari(kod)
    assert _istek(d, "GET", "/v2/durum", ka) == (401, b"")                     # kod anahtari yalniz eslestirmede
    k = _eslestir(d, kod)
    assert d.esli_mi() and d.cihaz_adi() == "Pixel 8" and d.son_ip() == "127.0.0.1"
    assert len(k) == 48 and k != ka and d.dogrulayici.anahtar() == k
    duz = json.dumps(ayar)
    assert ayar["anahtar_v2_dpapi"] and k.hex() not in duz and km.kod_normalle(kod) not in duz and kod not in duz
    # kodu (sonradan) bilen biri baglanamaz
    assert _istek(d, "GET", "/v2/durum", ka) == (401, b"")
    assert _istek(d, "POST", "/v2/eslestir", ka, ham=b"{}") == (401, b"")
    assert _istek(d, "GET", "/v2/durum", k)[0] == 200
    assert _istek(d, "POST", "/v2/eslestir", k, {})[0] == 409                 # esli cihaz: zaten_esli
    d.durdur()
    d2 = _den(app, ayar, **_dpapi())                                           # yeniden acilis: DPAPI'den okunur
    assert d2.esli_mi() and d2.baslat() and _istek(d2, "GET", "/v2/engel", k)[0] == 200
    assert d2.cihaz_adi() == "Pixel 8"
    d2.eslestirmeyi_kaldir()
    assert not d2.esli_mi() and ayar.get("anahtar_v2_dpapi") is None and ayar.get("cihaz_adi") is None
    assert d2.sunucu is None
    d2.eslestirme_baslat()
    assert _istek(d2, "GET", "/v2/durum", k) == (401, b"")
    d2.durdur()


def test_onay_beklerken_403_reddedince_401(app):
    d = _den(app, Ayar({"acik": True}))
    kod = d.eslestirme_baslat()
    durum, c, k = _esl_adimi(d, kod)
    assert durum == 200 and c["takim"] == km.TAKIM and c["surum"] == 2 and set(c) == {"surum", "takim", "B_ec", "B_dh"}
    assert d.aday["ad"] == "Yabancı" and d.aday["ip"] == "127.0.0.1" and d.kod is None and not d.esli_mi()
    assert _pompala(lambda: ei.istek(_adres(d), k, "GET", "/v2/durum")) == (403, {"hata": "onay_bekliyor"})
    assert _istek(d, "POST", "/v2/oturumlar", k, {"oturumlar": []})[0] == 403
    assert d.servis.cagrilar == []
    port = d.port()
    d.reddet()
    assert d.aday is None and d.sunucu is None and not d.esli_mi()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    d.eslestirme_baslat()
    assert _istek(d, "GET", "/v2/durum", k) == (401, b"")
    d.durdur()


def test_ikinci_cihaz_denerse_her_sey_iptal(app):
    d = _den(app, Ayar({"acik": True}))
    kod = d.eslestirme_baslat()
    _, _, k1 = _esl_adimi(d, kod, "Pixel")
    port = d.port()
    durum, c, _ = _esl_adimi(d, kod, "Saldırgan")
    assert (durum, c) == (409, {"hata": "iptal"})                              # imzali cevap (kod anahtari)
    assert d.aday is None and d.uyari == UYARI_IKI_CIHAZ and not d.onayla()
    d.denetle()
    assert d.sunucu is None
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    d.eslestirme_baslat()
    assert d.uyari is None
    assert _istek(d, "GET", "/v2/durum", k1) == (401, b"")
    d.durdur()


def test_aday_5_dk_onaylanmazsa_duser(app):
    saat = Saat(time.time())
    d = _den(app, Ayar({"acik": True}), saat=saat)
    _, _, k = _esl_adimi(d, d.eslestirme_baslat())
    assert d.aday_bekliyor()
    saat.t += 301
    d.denetle()
    assert d.aday is None and not d.onayla() and d.sunucu is None and not d.esli_mi()


def _taahhut_govdesi(**degis):
    n = {"surum": 2, "takim": km.TAKIM, "adim": "taahhut", "cihaz_adi": "Pixel", "C": "ab" * 48}
    n.update(degis)
    return json.dumps({k: v for k, v in n.items() if v is not ...}).encode()


def _acma_govdesi(ist, **degis):
    n = dict(ist.acma_govdesi())
    n.update(degis)
    return json.dumps({k: v for k, v in n.items() if v is not ...}).encode()


_EGRI_DISI = "04" + "00" * 47 + "01" + "00" * 47 + "01"                    # (1, 1) egri uzerinde degil


@pytest.mark.parametrize("degis", [
    "bozuk", "liste", {"surum": 1}, {"surum": "2"}, {"surum": True}, {"surum": ...}, {"takim": "p256+modp2048"},
    {"takim": ...}, {"adim": "ac"}, {"adim": "baska"}, {"adim": ...}, {"fazla": 1}, {"cihaz_adi": ...},
    {"cihaz_adi": ""}, {"cihaz_adi": " Pixel"}, {"cihaz_adi": "P\u202e"}, {"cihaz_adi": "x" * 41}, {"C": ...},
    {"C": "ab" * 47}, {"C": "AB" * 48}, {"C": 5}])
def test_gecersiz_taahhut_istegi_400_kod_gecerli_kalir(app, degis):
    govde = b"{bozuk" if degis == "bozuk" else b"[]" if degis == "liste" else _taahhut_govdesi(**degis)
    d = _den(app, Ayar({"acik": True}))
    kod = d.eslestirme_baslat()
    assert _istek(d, "POST", "/v2/eslestir", km.kod_anahtari(kod), ham=govde)[0] == 400
    assert d.aday is None and d._taahhut is None and d.dogrulayici.bekleyen_var()   # kod gecerli kalir
    assert _istek(d, "POST", "/v2/eslestir", km.kod_anahtari(kod), ham=_taahhut_govdesi())[0] == 200
    d.durdur()


@pytest.mark.parametrize("degis", [
    {"A_ec": _EGRI_DISI}, {"A_ec": "02" + "11" * 48}, {"A_ec": ...}, {"A_dh": format(1, "0768x")}, {"A_dh": "pm1"},
    {"A_dh": ...}, {"A_dh": "AB" * 384}, {"r": ...}, {"r": "ab" * 31}, {"r": "AB" * 32}, {"fazla": 1}])
def test_gecersiz_acma_istegi_suren_eslestirmeyi_iptal_eder(app, degis):
    """Taahhutten sonra gecersiz acma (bicim, egri disi nokta, alt grup disi DH, eksik r): ayni kodla gelen baska istek
    sayilir; her sey iptal (409), aday olusmaz."""
    from eklentiler.telefon_esitleme import kripto as kr
    if degis.get("A_dh") == "pm1":
        degis = {"A_dh": km.dh_hex(kr.DH_P - 1)}
    d = _den(app, Ayar({"acik": True}))
    ka = km.kod_anahtari(d.eslestirme_baslat())
    ist = km.IstemciEslestirmesi(ka, "Pixel")
    assert _istek(d, "POST", "/v2/eslestir", ka, ham=json.dumps(ist.taahhut_govdesi()).encode())[0] == 200
    assert _istek(d, "POST", "/v2/eslestir", ka, ham=_acma_govdesi(ist, **degis))[0] == 409
    assert d.aday is None and d._taahhut is None and not d.dogrulayici.bekleyen_var() and d.uyari == UYARI_IKI_CIHAZ
    ist.kapat()
    d.durdur()


def test_alt_grup_disi_dh_reddedilir():
    from eklentiler.telefon_esitleme import kripto as kr
    disari = next(v for v in range(3, 100) if pow(v, kr.DH_Q, kr.DH_P) != 1)
    assert km.dh_coz(km.dh_hex(disari)) is None and km.dh_coz(km.dh_hex(4)) == 4


def test_cihaz_adi_aynen_kullanilir(app):
    d = _den(app, Ayar({"acik": True}))
    _esl_adimi(d, d.eslestirme_baslat(), "Ayşe'nin Pixel 8 Pro ğüşİ")
    assert d.aday["ad"] == "Ayşe'nin Pixel 8 Pro ğüşİ"
    d.durdur()


def test_yeni_eslesme_eski_anahtari_gecersiz_kilar(app):
    d = _den(app, Ayar({"acik": True}))
    eski = _eslestir(d, d.eslestirme_baslat())
    kod = d.eslestirme_baslat()
    assert _istek(d, "GET", "/v2/durum", eski)[0] == 200                       # yeni telefon onaylanana dek
    yeni = _eslestir(d, kod, "Yeni")
    assert _istek(d, "GET", "/v2/durum", yeni)[0] == 200
    assert _istek(d, "GET", "/v2/durum", eski) == (401, b"")                   # tek esli cihaz
    assert d.cihaz_adi() == "Yeni"
    d.durdur()


def test_kuyruktaki_istek_kaldirmadan_sonra_islenmez(app):
    d = _den(app, Ayar({"acik": True}))
    k = _eslestir(d, d.eslestirme_baslat())
    d.eslestirmeyi_kaldir()
    assert d._ana_isle("GET", "/v2/durum", b"", km.ESLI, k) == (401, None)
    assert d._ana_isle("GET", "/v2/durum", b"", km.ESLI, None) == (401, None)


def test_dpapi_yoksa_anahtar_diske_yazilmaz(app):
    ayar = Ayar({"acik": True})
    d = _den(app, ayar, koru_f=lambda _k: None)
    k = _eslestir(d, d.eslestirme_baslat())
    assert d.esli_mi() and ayar.get("anahtar_v2_dpapi") is None and k.hex() not in json.dumps(ayar)
    d.durdur()
    assert not _den(app, ayar).esli_mi()                                       # yeniden acilista yeniden eslesilir


def test_surum_1_eslesmesi_silinir_ve_bozuk_anahtar(app):
    from eklentiler.telefon_esitleme.denetleyici import UYARI_YENI_SURUM
    for eski in ({"anahtar": "ab" * 32}, {"anahtar_dpapi": "QUJD", "cihaz_adi": "Pixel", "son_ip": "192.168.1.9",
                                         "eslesme": "2026-12-01T10:00:00+03:00"}):
        ayar = Ayar(dict(eski, acik=True))
        d = _den(app, ayar)
        assert not d.esli_mi() and d.uyari == UYARI_YENI_SURUM
        assert all(ayar.get(k) is None for k in ("anahtar", "anahtar_dpapi", "cihaz_adi", "son_ip", "eslesme"))
        d.durdur()
        assert _den(app, ayar).uyari is None                                   # bir kez
    for v in ("bozuk", "QUJD", 5, None, "A" * 5000):
        assert not _den(app, Ayar({"anahtar_v2_dpapi": v})).esli_mi()
    from eklentiler.telefon_esitleme import gizli
    kisa = gizli.koru(b"x" * 32)                                               # v1 uzunlugu (32) kabul edilmez
    assert kisa is None or not _den(app, Ayar({"anahtar_v2_dpapi": kisa})).esli_mi()


def test_kapanirken_bekleyen_istek_arayuzu_dondurmaz(app):
    """Ana is parcacigi sunucuyu kapatirken (olay islemiyor) gelen istek kopruyu beklemeden 503 alir."""
    ayar = Ayar({"acik": True})
    d = _den(app, ayar)
    d.kopru.zaman_asimi = 30
    anahtar = km.kod_anahtari(d.eslestirme_baslat())
    port = d.port()
    sonuc = {}

    def istemci():
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        b, g = km.eslestirme_istegi_hazirla(anahtar, {}, zaman=d.saat())     # dogrulanir, kopruye ulasir
        c.request("POST", "/v2/eslestir", body=g, headers=b)
        try:
            sonuc["durum"] = c.getresponse().status
        except (http.client.RemoteDisconnected, ConnectionError):
            sonuc["durum"] = "kesildi"                                         # kapatma baglantiyi keser
    t = threading.Thread(target=istemci)
    t.start()
    time.sleep(0.5)                                                            # istek kopruye ulassin
    bas = time.monotonic()
    d.durdur()                                                                 # ana is parcacigi burada bekler
    assert time.monotonic() - bas < 3
    t.join(5)
    assert sonuc.get("durum") in (503, "kesildi")


# ---------------------------------------------------------------- eklenti
def test_eklenti_bilgisi_ve_izinler():
    kaynak = (KOK / "eklentiler" / "telefon_esitleme" / "__init__.py").read_text(encoding="utf-8")
    import ast
    agac = ast.parse(kaynak)
    veri = next(ast.literal_eval(n.value) for n in agac.body if isinstance(n, ast.Assign)
                and any(getattr(h, "id", "") == "EKLENTI" for h in n.targets))
    assert set(veri["izinler"]) == {"yerel_ag_sunucusu", "oturum_yazma"}
    assert all(i in ey.IZIN_ACIKLAMALARI for i in veri["izinler"])
    assert all(len(ey.IZIN_ACIKLAMALARI[i]) < 80 for i in veri["izinler"])    # kisa ve sade


def test_eklenti_varsayilan_kapali_ve_kurulum(app, tmp_path):
    from core import olay_yolu as oy
    from core.durum_api import DurumAPI
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    from ui import ayar_bolumleri as ab
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    servis = ServiceContainer(db)
    ayar = Ayar()
    y = ey.EklentiYukleyici(ayarlar=ayar, yol=oy.OlayYolu())
    y.tara()
    assert not y.etkin_mi("telefon_esitleme")
    assert y.yukle("telefon_esitleme", DurumAPI(servis), db=db).durum == ey.KAPALI
    ayar["eklentiler.telefon_esitleme.etkin"] = True
    assert y.yukle("telefon_esitleme", DurumAPI(servis), db=db).durum == ey.IZIN_BEKLIYOR
    y.zorunlu_izinleri_onayla("telefon_esitleme")
    b = y.yukle("telefon_esitleme", DurumAPI(servis), db=db)
    try:
        assert b.durum == ey.YUKLENDI, b.hata
        d = y.servisler.al("telefon_esitleme")                                 # dar arayuz: anahtar/yazma yok
        assert d is not None and d.calisiyor() is False and d.esli_mi() is False
        assert not hasattr(d, "dogrulayici") and not hasattr(d, "servis") and not hasattr(d, "__dict__")
        assert db.conn.execute("SELECT name FROM sqlite_master WHERE name='ek_telefon_esitleme_oturum'").fetchone()
        bolum = next(x for x in ab.AYAR_BOLUMLERI if x.anahtar == "telefon_esitleme.ayarlar")
        kart = bolum.fabrika(None)
        assert kart.chk.text() == "Telefonla eşitle" and not kart.chk.isChecked()
        kart.deleteLater()
    finally:
        y.kaldir_hepsi()
    assert not any(x.anahtar == "telefon_esitleme.ayarlar" for x in ab.AYAR_BOLUMLERI)
    db.close()


# ---------------------------------------------------------------- Ayarlar karti
def test_telefon_karti(app, monkeypatch):
    from eklentiler.telefon_esitleme.gorunum import TelefonKarti
    d = _den(app, Ayar())
    k = TelefonKarti(d)
    k.show()
    try:
        assert not k.btn_eslestir.isVisibleTo(k) and not k.esli.isVisibleTo(k)
        assert k.lbl_durum.text() == "Kapalı"
        k.chk.setChecked(True)
        assert d.acik() and k.btn_eslestir.isVisibleTo(k) and not k.kod_alani.isVisibleTo(k)
        assert k.lbl_durum.text() == "Eşleştirince açılır"
        k.btn_eslestir.click()
        assert k.kod_alani.isVisibleTo(k) and k.lbl_kod.text() == d.kod and k.btn_vazgec.isVisibleTo(k)
        assert k.lbl_kalan.text().startswith("Telefona yaz · 5:00") or k.lbl_kalan.text().startswith(
            "Telefona yaz · 4:5")
        assert k.lbl_durum.text().startswith("Açık · 127.0.0.1:")
        from PySide6.QtCore import Qt
        assert k.lbl_kod.textInteractionFlags() == Qt.NoTextInteraction      # kod kopyalanamaz
        for ic in (k.esli, k.kod_alani, k.onay):                              # ic kapsayicilar seffaf (koyu serit yok)
            assert ic.objectName() == "telIc"
        assert "QWidget#telIc { background: transparent; }" in k.styleSheet()
        gorulen = {}

        def onayla(_d):
            k.yenile()
            gorulen["aday"] = k.onay.isVisibleTo(k) and k.lbl_aday.text()
            gorulen["kod"] = k.kod_alani.isVisibleTo(k)
            gorulen["eslestir"] = k.btn_eslestir.isVisibleTo(k)
            gorulen["dk"] = d.aday["dogrulama"]
            gorulen["dugme_bos"] = k.btn_onayla.isEnabled()                   # kod yazilmadan Onayla kapali
            k.txt_dogrulama.setText(f"{d.aday['dogrulama'][:3]} {d.aday['dogrulama'][3:]}")
            gorulen["dugme_dolu"] = k.btn_onayla.isEnabled()
            k.btn_onayla.click()
        telefon = []
        _eslestir(d, karar=onayla, yazdir=telefon.append)
        dk = gorulen.pop("dk")
        assert gorulen == {"aday": "Bir telefon bağlanmak istiyor: Pixel 8 (127.0.0.1)" + chr(10)
                           + "Telefonunda görünen 6 haneli kodu yaz. Kod tutmazsa güvenlik için iptal edilir.",
                           "kod": False, "eslestir": False, "dugme_bos": False, "dugme_dolu": True}
        assert dk not in gorulen["aday"] and f"{dk[:3]} {dk[3:]}" not in gorulen["aday"]   # PC kodu gostermez
        assert f"{dk[:3]} {dk[3:]}" in telefon[0]                              # telefon ayni kodu gosterir
        assert not k.kod_alani.isVisibleTo(k) and not k.onay.isVisibleTo(k) and k.esli.isVisibleTo(k)
        assert k.txt_dogrulama.text() == ""
        assert k.lbl_esli.text().startswith("Pixel 8 · son eşitleme bugün") and k.lbl_esli.text().endswith(
            "· 127.0.0.1")
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **kw: QMessageBox.No))
        k.btn_kaldir.click()
        assert d.esli_mi()
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **kw: QMessageBox.Yes))
        k.btn_kaldir.click()
        assert not d.esli_mi() and not k.esli.isVisibleTo(k)
        k.chk.setChecked(False)
        assert d.sunucu is None
        for metin in (k.chk.text(), k.btn_eslestir.text(), k.btn_kaldir.text(), k.btn_vazgec.text(),
                      k.btn_onayla.text(), k.btn_reddet.text()):
            assert metin[:1].isupper() and not any(w.isupper() and len(w) > 1 for w in metin.split())
    finally:
        d.durdur()
        k.close()


def test_kapanista_kesilen_baglanti_uyari_yazmaz(caplog):
    import logging
    s = ag.EsitlemeSunucusu("127.0.0.1", km.Dogrulayici(), lambda *a: (200, {}), [LOOP], portlar=(0,), kesif_portu=None)
    s.baslat()
    try:
        hs = s._http
        with caplog.at_level(logging.DEBUG, logger="derstakip.eklenti.telefon_esitleme"):
            for hata, dur in ((ConnectionResetError("kesildi"), False), (OSError("kapandi"), True)):
                if dur:
                    s._dur.set()
                try:
                    raise hata
                except OSError:
                    hs.handle_error(None, ("127.0.0.1", 1))
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
        s._dur.clear()
        try:
            raise ValueError("beklenmeyen")
        except ValueError:
            hs.handle_error(None, ("127.0.0.1", 1))
        assert [r for r in caplog.records if r.levelno == logging.WARNING]     # gercek hata yine yazilir
    finally:
        s.durdur()


def test_deneme_istemcisi_kesif(sunucu):
    assert ei.kesfet(0.5, hedef="127.0.0.1", port=sunucu.s.kesif_port) == []          # etiketsiz: cevap yok (B8)
    bulunan = ei.kesfet(2.0, hedef="127.0.0.1", port=sunucu.s.kesif_port, kok=ANAHTAR)
    assert [(ip, port) for ip, port, _e in bulunan] == [("127.0.0.1", sunucu.s.port)]


def test_yeniden_eslesme_olay_kaydina_ve_karta_yazilir(app):
    """Denetleyici eslesmeyi onaylayinca olay kaydi guncellenir (DAVRANIS; eskiden denetleyici kaynagi aranirdi):
    ilk eslesme olay degildir, ikinci eslesme "yeniden eslesti" olayi olarak telefon kartinda gorunur."""
    from eklentiler.telefon_esitleme import olaylar as ol
    ayar = Ayar({"acik": True})
    d = _den(app, ayar)
    _eslestir(d, d.eslestirme_baslat())
    assert d.esli_mi() and d.olaylar.olaylar() == [] and ol.kart_satirlari(d.olaylar) == []
    d.eslestirmeyi_kaldir()
    _eslestir(d, d.eslestirme_baslat())                                    # eslestirme kodu sunucuyu yeniden acar
    olaylar = d.olaylar.olaylar()
    assert d.esli_mi() and [o["tur"] for o in olaylar] == [ol.YENIDEN_ESLESTI]
    assert len(ol.kart_satirlari(d.olaylar)) == 1
    d.durdur()
