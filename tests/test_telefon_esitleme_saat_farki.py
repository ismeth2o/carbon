"""Saat farki teshisi (20 Aralik): telefon ile PC saati 60 sn'den fazla farkliysa istek yine reddedilir, ama anahtari
bilen (eslesmis) telefona cevap bos 401 degil, sifresiz {"hata": "saat", "pc_zaman": sn} olur. Telefon bunu
"telefonun saati X dk farkli" diye gosterir (eskiden "yeniden eslestir" diyordu). Anahtari bilmeyen yabanci eskisi gibi
bos 401 alir ve hata sayilir; zaman penceresi (60 sn) genisletilmez; bayat istek hicbir islem yaptirmaz.

Linux'ta (CNG yok) saf Python AES-GCM kurulur (araclar/saldiri/yerel_kripto; Windows'ta etkisiz)."""
import hashlib
import http.client
import ipaddress
import json
import time

import pytest

from araclar.saldiri import yerel_kripto as yk
from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km

yk.kur()

ANAHTAR = hashlib.sha384(b"saat-farki-anahtari").digest()
YABANCI = hashlib.sha384(b"yabanci").digest()
T0 = 1_800_000_000
IP = "192.168.1.9"


class Saat:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _dog(t=T0):
    s = Saat(t)
    d = km.Dogrulayici(saat=s)
    d.anahtar_ayarla(ANAHTAR)
    s.t = t + 600                                   # acilis sinirindan uzak
    return d, s


def _get(anahtar, zaman, yol="/v2/durum"):
    return km.istek_hazirla(anahtar, "GET", yol, zaman=zaman)


@pytest.mark.parametrize("fark", [61, -61, 3 * 3600, -3 * 3600, 400 * 86400])
def test_dogrulanmis_ama_saati_farkli_istek_saat_ile_reddedilir(fark):
    d, s = _dog()
    b, g = _get(ANAHTAR, s.t + fark)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP) == (km.SAAT, None, None, None)


def test_pencere_genislemedi_60_sn_kabul():
    d, s = _dog()
    for fark in (60, -60):
        b, g = _get(ANAHTAR, s.t + fark)
        assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.TAMAM


def test_yabanci_saati_farkli_istek_eskisi_gibi_red_ve_hata_sayilir():
    d, s = _dog()
    for _ in range(km.HATA_SINIRI + 1):
        b, g = _get(YABANCI, s.t + 3600)
        assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.RED     # "saat" demez: yabanciya bilgi yok
    b, g = _get(YABANCI, s.t + 3600)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.KILITLI


def test_bozuk_muhurlu_saati_farkli_istek_red():
    d, s = _dog()
    b, _ = _get(ANAHTAR, s.t + 3600)
    b = dict(b, **{km.BASLIK_MUHUR: "00" * 28})
    assert d.dogrula("GET", "/v2/durum", b, b"", ip=IP)[0] == km.RED


def test_saat_reddi_nonce_kaydetmez_ve_durust_telefon_kilitlenmez():
    """Saati kayik esli telefon her istekte YENI nonce uretir: dakikada SAAT_SINIRI istege kadar hep "saat" alir ve
    dakikalarca yoklasa da IP kilitlenmez. Bayat istek nonce'u kabul defterine yazmaz."""
    d, s = _dog()
    ilk = None
    for dakika in range(4):
        for i in range(km.SAAT_SINIRI):
            b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t - 3600)
            ilk = ilk or b[km.BASLIK_NONCE]
            assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.SAAT
        s.t += 61
    assert not d.kilitli_mi(IP)
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t, nonce=ilk)   # bayat istek kabul defterine yazmadi
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.TAMAM


def test_acilis_penceresindeki_istek_islenmez_sonra_kabul_edilir():
    s = Saat(T0)
    d = km.Dogrulayici(saat=s)
    d.anahtar_ayarla(ANAHTAR)
    d.acilis_anahtarlari([ANAHTAR])
    for z in (T0 - 30, T0, T0 + 59):                       # acilistan once yakalanmis olabilecek her zaman
        b, g = _get(ANAHTAR, z)
        s.t = max(T0, z)
        assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[:2] == (km.ACILIS, km.ESLI)
    s.t = T0 + 61
    b, g = _get(ANAHTAR, T0 + 61)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.TAMAM


def test_eslestirme_istegi_saati_farkliysa_saat():
    s = Saat(T0)
    d = km.Dogrulayici(saat=s)
    kod_anahtari = hashlib.sha384(b"kod").digest()
    d.bekleyen_ayarla(kod_anahtari, T0 + 300)
    b, g = km.eslestirme_istegi_hazirla(kod_anahtari, {"x": 1}, zaman=T0 + 7200)
    assert d.dogrula("POST", "/v2/eslestir", b, g, ip=IP)[0] == km.SAAT
    b, g = km.eslestirme_istegi_hazirla(hashlib.sha384(b"yanlis").digest(), {"x": 1}, zaman=T0 + 7200)
    assert d.dogrula("POST", "/v2/eslestir", b, g, ip=IP)[0] == km.RED      # kodu bilmeyen: eskisi gibi
    b, g = km.eslestirme_istegi_hazirla(kod_anahtari, {"x": 1}, zaman=T0 + 5)
    assert d.dogrula("POST", "/v2/eslestir", b, g, ip=IP)[0] == km.TAMAM


# ---------------------------------------------------------------- gercek soket: cevap bicimi
LOOP = ipaddress.ip_network("127.0.0.0/8")


class _Sunucu:
    def __init__(self):
        self.saat = Saat(time.time())
        self.dog = km.Dogrulayici(saat=self.saat)
        self.dog.anahtar_ayarla(ANAHTAR)
        self.saat.t += 600
        self.cagrilar = []
        self.s = ag.EsitlemeSunucusu("127.0.0.1", self.dog, self._isle, [LOOP], portlar=(0,), kesif_portu=None,
                                     pc_adi="EV-PC", saat=self.saat)
        self.s.baslat()

    def _isle(self, metot, yol, govde, tur, anahtar, ip=None, saat_farki=0):
        self.cagrilar.append((metot, yol))
        return 200, {"tamam": True}

    def istek(self, anahtar, zaman, metot="GET", yol="/v2/durum", nesne=None):
        b, g = km.istek_hazirla(anahtar, metot, yol, nesne, zaman=zaman)
        c = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=5)
        c.request(metot, yol, body=g or None, headers=b)
        r = c.getresponse()
        veri = r.read()
        c.close()
        return r, veri


@pytest.fixture
def sunucu():
    s = _Sunucu()
    yield s
    s.s.durdur()


def test_sunucu_saat_farki_401_json_ve_pc_zamani(sunucu):
    r, veri = sunucu.istek(ANAHTAR, sunucu.saat.t - 3 * 3600)
    assert r.status == 401 and r.getheader("Content-Type", "").startswith("application/json")
    assert json.loads(veri) == {"hata": "saat", "pc_zaman": int(sunucu.saat.t)}
    assert r.getheader(km.BASLIK_ZAMAN) is None and r.getheader(km.BASLIK_IMZA) is None
    r, veri = sunucu.istek(ANAHTAR, sunucu.saat.t + 90, metot="POST", yol="/v2/oturumlar", nesne={"oturumlar": []})
    assert r.status == 401 and json.loads(veri)["hata"] == "saat"
    assert sunucu.cagrilar == []                                    # bayat istek hicbir sey yaptirmadi


def test_sunucu_yabanciya_bos_401_degismedi(sunucu):
    r, veri = sunucu.istek(YABANCI, sunucu.saat.t - 3 * 3600)
    assert r.status == 401 and veri == b""
    r, veri = sunucu.istek(YABANCI, sunucu.saat.t)
    assert r.status == 401 and veri == b""
    r, veri = sunucu.istek(ANAHTAR, sunucu.saat.t)
    assert r.status == 200 and sunucu.cagrilar == [("GET", "/v2/durum")]
