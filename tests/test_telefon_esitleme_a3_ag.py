"""2. tur esitleme incelemesi, PC ag yuzeyi: B4 cevap AAD'sine PC adresi, B6 cevap boyu siniri, B7 kilitli IP'nin
kriptoya girmeden elenmesi. Gercek sunucu (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1) ve kimlik.Dogrulayici.
Telefon tarafinin ayni senaryolari: telefon/app/src/test/kotlin/com/opus/sayac/ag/A3EsitlemeTestleri.kt."""
import json

import pytest

from araclar.saldiri.ortam import Ortam
from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


# ---------------------------------------------------------------- B4: adres baglama
def test_adres_isteyen_istegin_cevabi_pc_adresine_bagli(o):
    adres = f"127.0.0.1:{o.port}"
    durum, nesne, _ = o.muhurlu("GET", "/v2/durum", adres=adres)
    assert durum == 200 and nesne["pc_adi"] == "EV-PC"
    # ayni cevap baska adresle (aktarici) ya da bagsiz acilmaz
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    b[km.BASLIK_ADRES] = "1"
    durum, cb, veri = o.gonder("GET", "/v2/durum", b, g)
    n = b[km.BASLIK_NONCE]
    assert km.cevap_ac(o.kok, "GET", "/v2/durum", durum, n, cb, veri, simdi=o.saat(), adres=adres) is not None
    assert km.cevap_ac(o.kok, "GET", "/v2/durum", durum, n, cb, veri, simdi=o.saat()) is None
    assert km.cevap_ac(o.kok, "GET", "/v2/durum", durum, n, cb, veri, simdi=o.saat(),
                       adres=f"127.0.0.66:{o.port}") is None


def test_adres_istemeyen_eski_telefon_bagsiz_cevap_alir(o):
    durum, nesne, _ = o.muhurlu("GET", "/v2/durum")
    assert durum == 200 and nesne is not None
    assert o.muhurlu("GET", "/v2/durum", adres=None)[1] is not None


def test_adres_basliginin_baska_degeri_baglamaz(o):
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    b[km.BASLIK_ADRES] = "evet"
    durum, cb, veri = o.gonder("GET", "/v2/durum", b, g)
    assert km.cevap_ac(o.kok, "GET", "/v2/durum", durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat()) is not None


# ---------------------------------------------------------------- B6: cevap boyu
def test_buyuk_cevap_telefona_muhurlu_cevap_buyuk_olarak_gider(o):
    o.s.servis.durum = lambda: (200, {"pc_adi": "EV-PC", "dersler": ["x" * 100] * 700})   # ~70 KiB
    adres = f"127.0.0.1:{o.port}"
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    b[km.BASLIK_ADRES] = "1"
    durum, cb, veri = o.gonder("GET", "/v2/durum", b, g)
    assert durum == 500 and len(veri) <= ag.EN_BUYUK_CEVAP + km.MUHUR_EN_KISA
    duz = km.cevap_ac(o.kok, "GET", "/v2/durum", durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat(), adres=adres)
    assert json.loads(duz) == ag.CEVAP_BUYUK
    assert len(duz) % ag.DURUM_DOLGU_KOVA == 0                 # hata cevabi da dolgulu


def test_sinirdaki_cevap_gider(o):
    dolu = ag.EN_BUYUK_CEVAP - 2000
    o.s.servis.durum = lambda: (200, {"pc_adi": "EV-PC", "x": "a" * dolu})
    durum, nesne, _ = o.muhurlu("GET", "/v2/durum")
    assert durum == 200 and len(nesne["x"]) == dolu


# ---------------------------------------------------------------- B7: kilitli IP kriptoya girmez
class _Saat:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def _kilitle(d, saat, ip):
    yabanci = bytes(48)
    for _ in range(km.HATA_SINIRI + 1):
        b, g = km.istek_hazirla(yabanci, "GET", "/v2/durum", zaman=saat.t)
        d.dogrula("GET", "/v2/durum", b, g, ip)
    assert d.kilitli_mi(ip)


def test_kilitli_ip_eslestirme_hmacina_girmez(monkeypatch):
    saat = _Saat()
    d = km.Dogrulayici(saat=saat)
    ka = km.kod_anahtari(km.kod_uret())
    d.bekleyen_ayarla(ka, saat.t + 300)
    _kilitle(d, saat, "192.168.1.9")
    b, g = km.eslestirme_istegi_hazirla(ka, {"x": 1}, zaman=saat.t)
    sayac = []
    gercek = km.eslestirme_imzasi
    monkeypatch.setattr(km, "eslestirme_imzasi", lambda *a: sayac.append(1) or gercek(*a))
    assert d.dogrula("POST", "/v2/eslestir", b, g, "192.168.1.9")[0] == km.KILITLI and sayac == []
    assert d.dogrula("POST", "/v2/eslestir", b, g, "192.168.1.10")[0] == km.TAMAM and sayac == [1]   # baska IP


def test_kilitli_ip_icin_yalniz_esli_anahtar_denenir(monkeypatch):
    saat = _Saat()
    d = km.Dogrulayici(saat=saat)
    esli, onceki, aday = bytes(range(48)), bytes(range(1, 49)), bytes(range(2, 50))
    d.anahtar_ayarla(esli)
    d.onceki_ayarla(onceki, saat.t + 300)
    d.aday_ayarla(aday, saat.t + 300)
    _kilitle(d, saat, "192.168.1.9")
    acilan = []
    gercek = km.muhur_ac
    monkeypatch.setattr(km, "muhur_ac", lambda k, m, a: acilan.append(k) or gercek(k, m, a))
    b, g = km.istek_hazirla(aday, "GET", "/v2/durum", zaman=saat.t)
    assert d.dogrula("GET", "/v2/durum", b, g, "192.168.1.9")[0] == km.KILITLI
    assert acilan == [km.yon_anahtarlari(esli)[0]]                         # tek GCM denemesi
    b, g = km.istek_hazirla(esli, "GET", "/v2/durum", zaman=saat.t)
    assert d.dogrula("GET", "/v2/durum", b, g, "192.168.1.9")[:2] == (km.TAMAM, km.ESLI)   # esli telefon calisir
    b, g = km.istek_hazirla(aday, "GET", "/v2/durum", zaman=saat.t)
    assert d.dogrula("GET", "/v2/durum", b, g, "192.168.1.10")[:2] == (km.TAMAM, km.ADAY)  # kilitsiz IP: hepsi denenir
    b, g = km.istek_hazirla(onceki, "GET", "/v2/durum", zaman=saat.t)
    assert d.dogrula("GET", "/v2/durum", b, g, "192.168.1.10")[0] == km.RED    # onceki taninir ama erisimi yok
    assert d.onceki_son_gorulme() == saat.t
