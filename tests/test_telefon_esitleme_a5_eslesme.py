"""Esitleme (asama 5): PC yeniden acilinca tekrar oynatma (nonce defteri / acilis penceresi), yeniden eslesmede eski
anahtarin erisimi ve telefonun tek anahtarinin korunmasi. Gercek PC sunucusu + gercek denetleyici + gecici veritabani
(araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1)."""
import json

import pytest

from araclar.saldiri.ortam import Ortam, dn
from eklentiler.telefon_esitleme import kimlik as km

Evre = dn.Evre


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


def _yeniden_ac(o, temiz=True):
    """PC uygulamasi kapanir (temiz: durdur(); degilse cokme: sunucu duser, defter yazilmaz) ve yeniden acilir."""
    if temiz:
        o.d.durdur()
    else:
        o.d._kapat()
        o.ayar.pop(dn.AYAR_DEFTER, None)
    d = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=o.d._ip_f, ag_f=o.d._ag_f, profil_f=o.d._profil_f,
                       adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru, pc_adi="EV-PC",
                       koru_f=o.d._koru, coz_f=o.d._coz)
    o.d = d
    assert d.baslat()
    return d


def _yakala(o, ileri=10, nesne=None):
    """Saati PC'den `ileri` sn ileride olan telefonun yazma istegi: gonderilir (kabul) ve saldirganca saklanir."""
    b, g = km.istek_hazirla(o.kok, "POST", "/v2/elle-engel", nesne or {"islem": "durdur"}, zaman=o.saat() + ileri)
    durum, cb, veri = o.gonder("POST", "/v2/elle-engel", b, g)
    assert durum not in (None, 401, 429)
    return b, g


def _cevap(o, b, sonuc):
    durum, cb, veri = sonuc
    duz = km.cevap_ac(o.kok, "POST", "/v2/elle-engel", durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat())
    return durum, (json.loads(duz) if duz else None)


# ---------------------------------------------------------------- yeniden acilista tekrar oynatma
def test_cokmeden_sonra_yakalanmis_istek_yeniden_oynatilamaz(o):
    """Telefon PC'den 10 sn ileride; PC 5 sn sonra COKUP yeniden acilir (defter yok). Eskiden yakalanan istek bos
    defterle ikinci kez kabul ediliyordu. Artik acilis penceresinde islenmez: muhurlu 503 mesgul."""
    b, g = _yakala(o, ileri=10)
    o.saat.kayma += 5
    _yeniden_ac(o, temiz=False)
    durum, nesne = _cevap(o, b, o.gonder("POST", "/v2/elle-engel", b, g))
    assert (durum, nesne) == (503, {"hata": "mesgul"})
    assert o.gonder("POST", "/v2/elle-engel", b, g)[0] == 401          # ayni nonce ikinci kez: bilgi yok
    # pencere boyunca telefonun YENI istekleri de islenmez (en cok ~1 dk), sonra her sey normal
    assert o.muhurlu("GET", "/v2/durum")[0] == 503
    o.saat.kayma += km.ZAMAN_PAYI_SN + 1
    assert o.muhurlu("GET", "/v2/durum")[0] == 200
    assert o.gonder("POST", "/v2/elle-engel", b, g)[0] == 401          # artik zaman penceresinin disinda


def test_temiz_kapanista_defter_saklanir_bekleme_yok_tekrar_reddedilir(o):
    b, g = _yakala(o, ileri=10)
    o.saat.kayma += 5
    d = _yeniden_ac(o, temiz=True)
    assert o.ayar.get(dn.AYAR_DEFTER) is None                          # tek kullanimlik: okundu, silindi
    assert o.gonder("POST", "/v2/elle-engel", b, g)[0] == 401          # onceki calismada gorulmus nonce
    assert o.muhurlu("GET", "/v2/durum")[0] == 200                     # yeni istek hemen gecer
    assert d.dogrulayici.kilitli_mi("127.0.0.1") is False


def test_eski_defter_sonraki_cokmeyi_temiz_gostermez(o):
    """Temiz kapanis -> acilis (defter okunup silinir) -> calisirken istek -> cokme -> acilis: pencere acilir."""
    _yeniden_ac(o, temiz=True)
    b, g = _yakala(o, ileri=10)
    o.saat.kayma += 3
    _yeniden_ac(o, temiz=False)
    assert o.gonder("POST", "/v2/elle-engel", b, g)[0] == 503


def test_durdurulduktan_sonra_istek_kabul_edilmez_yeniden_acilinca_edilir(o):
    o.d.durdur()
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    assert o.d.dogrulayici.dogrula("GET", "/v2/durum", b, g, "127.0.0.1")[0] == km.RED   # defterden sonra
    assert o.d.baslat()
    assert o.ayar.get(dn.AYAR_DEFTER) is None and o.muhurlu("GET", "/v2/durum")[0] == 200


@pytest.mark.parametrize("bozuk", [{"surum": 99}, {"surum": 1, "kapanis": "x", "nonceler": {}}, "metin",
                                   {"surum": 1, "kapanis": 10 ** 12, "nonceler": {}},
                                   {"surum": 1, "kapanis": 1, "nonceler": {"zz": 0}}])
def test_bozuk_ya_da_gelecekteki_defter_pencereyi_acar(bozuk):
    d = km.Dogrulayici(saat=lambda: 10 ** 9)
    if isinstance(bozuk, dict) and bozuk.get("kapanis") == 1:
        bozuk = {"surum": 1, "kapanis": 10 ** 9 - 5, "nonceler": {"zz": 0}}
    assert d.acilis_anahtarlari([bytes(48)], bozuk) is True


def test_gecerli_defter_nonceleri_yukler_uzun_aradan_sonra_pencere_gerekmez():
    t = [10 ** 9]
    d1 = km.Dogrulayici(saat=lambda: t[0])
    kok = bytes(range(48))
    d1.anahtar_ayarla(kok)
    b, g = km.istek_hazirla(kok, "GET", "/v2/durum", zaman=t[0] + 30)
    assert d1.dogrula("GET", "/v2/durum", b, g)[0] == km.TAMAM
    defter = json.loads(json.dumps(d1.defter_disa()))                 # ayara JSON olarak yazilir
    t[0] += 5
    d2 = km.Dogrulayici(saat=lambda: t[0])
    d2.anahtar_ayarla(kok)
    assert d2.acilis_anahtarlari([kok], defter) is False
    assert d2.dogrula("GET", "/v2/durum", b, g)[0] == km.RED           # tekrar
    t[0] += 2 * km.ZAMAN_PAYI_SN                                        # kapanistan 2 dk sonra: hicbir eski istek gecemez
    d3 = km.Dogrulayici(saat=lambda: t[0])
    d3.anahtar_ayarla(kok)
    assert d3.acilis_anahtarlari([kok], {"surum": 1, "kapanis": defter["kapanis"], "nonceler": {}}) is False


def test_acilis_penceresi_surerken_kapanista_eksik_defter_yazilmaz():
    """Cokme -> acilis -> hemen temiz kapanis -> acilis: cokmeden onceki istek yeniden oynatilamaz."""
    t = [10 ** 9]
    kok = bytes(range(48))

    def ac(defter):
        d = km.Dogrulayici(saat=lambda: t[0])
        d.anahtar_ayarla(kok)
        return d, d.acilis_anahtarlari([kok], defter)
    d1, _ = ac({"surum": 1, "kapanis": t[0] - 1000, "nonceler": {}})
    b, g = km.istek_hazirla(kok, "GET", "/v2/durum", zaman=t[0])
    assert d1.dogrula("GET", "/v2/durum", b, g)[0] == km.TAMAM
    t[0] += 5
    d2, pencere = ac(None)                                             # cokme: defter yok
    assert pencere
    t[0] += 15
    defter = d2.defter_disa()
    assert defter is None
    assert d2.dogrula("GET", "/v2/durum", b, g)[0] != km.TAMAM         # dondurma yine uygulanir
    t[0] += 5
    d3, pencere = ac(defter)
    assert pencere and d3.dogrula("GET", "/v2/durum", b, g)[0] != km.TAMAM
    t[0] += 2 * km.ZAMAN_PAYI_SN                                        # eski istekler zaman disi: defter yine yazilir
    assert d3.defter_disa() is not None


def test_acilistan_sonra_eslesen_anahtar_beklemez():
    """Acilis penceresi yalniz diskten yuklenen anahtarlara uygulanir: acilistan sonra eslesen yeni telefon beklemez."""
    with Ortam() as o:
        assert o.d.dogrulayici.acilis_anahtarlari([]) is False
        o.eslestir()
        assert o.muhurlu("GET", "/v2/durum")[0] == 200


# ---------------------------------------------------------------- yeniden eslesme: eski anahtar
def _onaylanmis_yeni(o, ad="Yeni Telefon"):
    durum, yeni, sas = o.eslestir(cihaz_adi=ad, onayla=False)
    assert durum == 200 and o.d.onayla(sas)
    return yeni


def test_onayla_aninda_eski_telefonun_erisimi_kapanir(o):
    """Kayip/calinti eski telefon: yeni telefonu onaylamak eski anahtarin okuma ve yazma erisimini HEMEN kapatir
    (eskiden teyide dek, en cok 1 saat, eski anahtarla elle engel durdurulabiliyordu)."""
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    for metot, yol, nesne in (("GET", "/v2/durum", None), ("POST", "/v2/elle-engel", {"islem": "durdur"}),
                              ("POST", "/v2/takvim/acil", {})):
        assert o.muhurlu(metot, yol, nesne, kok=eski)[0] == 401
    assert o.muhurlu("GET", dn.ESLESME_YOKLAMA_YOLU, kok=yeni)[0] == 200
    assert o.muhurlu("POST", "/v2/elle-engel", {"islem": "durdur"}, kok=eski)[0] == 401


def test_yoklama_cevabini_kaybeden_telefonun_tek_anahtari_kesilmez(o):
    """Ayni telefon yeniden eslesti; onay yoklamasinin 2xx'i yolda kayboldu, telefonda yalniz eski anahtar var. Kullanici
    karti gunlerce gormese de eski anahtar kendiliginden KESILMEZ (eskiden 1 saatte kesiliyor, telefon kopuyordu):
    "Onceki telefona don" ile telefon yeniden yeniden eslestirmeden calisir."""
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert o.muhurlu("GET", dn.ESLESME_YOKLAMA_YOLU, kok=yeni)[0] == 200    # cevap kayboldu
    for _ in range(3):
        o.saat.kayma += 24 * 3600
        assert o.muhurlu("GET", "/v2/durum", kok=eski)[0] == 401
        o.d.denetle()
        assert o.d.karar_bekliyor() and o.d.dogrulayici.guncel_tur(eski) == km.ONCEKI
    d = _yeniden_ac(o, temiz=True)                                           # PC de yeniden acildi
    assert d.karar_bekliyor()
    assert d.onceki_telefona_don()
    o.kok = eski
    assert o.muhurlu("GET", "/v2/durum", kok=eski)[0] == 200


def test_karar_kendiliginden_olusur_kart_bekler(o):
    """Eski anahtarli istek reddedilir ama gorulur; KESINLESME_SN'den sonra gorulunce denetle() karti acar."""
    eski = o.kok
    _onaylanmis_yeni(o)
    assert o.muhurlu("GET", dn.ESLESME_YOKLAMA_YOLU, kok=o.d._yeniden["anahtar"])[0] == 200
    o.saat.kayma += dn.KESINLESME_SN + 1
    assert o.muhurlu("GET", "/v2/durum", kok=eski)[0] == 401
    o.d.denetle()
    assert o.d.evre() is Evre.KARAR and o.d.uyari == dn.UYARI_KARAR
