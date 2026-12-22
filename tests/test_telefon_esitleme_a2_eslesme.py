"""Yeniden eslestirme yarida kalinca iki tarafin farkli anahtarla kalmamasi (denetleyici "Kesinlesme").

PC onayi yeni anahtari hemen ESLI yapar ama KALICI yazmaz; telefon yeni anahtarla muhurlu ilk 2xx'i alinca PC
kesinlestirir. Telefon KESINLESME_SN icinde gelmezse PC onceki eslesmeye doner. Kesinlesmeden sonraki teyit adimi
(yoklama disi istek / eski anahtarla geri alma): test_telefon_esitleme_teyit.py. Gercek sunucu + gercek denetleyici +
gecici veritabani (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1)."""
import pytest

from araclar.saldiri.ortam import Ortam, dn
from eklentiler.telefon_esitleme import kimlik as km


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()                                    # ilk eslesme (telefon yoklamasiyla kesinlesmis)
        yield ortam


def _durum(o, kok):
    return o.muhurlu("GET", "/v2/durum", kok=kok)[0]


def _kayitli(o):
    """Ayarlardaki (diske yazilan) anahtar; Ortam'in sahte DPAPI'si hex."""
    v = o.ayar.get(dn.AYAR_ANAHTAR)
    return bytes.fromhex(v) if v else None


def _yeniden_eslestir_yoklamasiz(o, ad="Yeni Telefon"):
    """Telefon eslesir, kullanici PC'de kodu yazip Onayla'ya basar, ama telefon yeni anahtarla HIC gelmez
    (Vazgec / uygulama kapandi / ag koptu)."""
    durum, yeni, sas = o.eslestir(cihaz_adi=ad, onayla=False)
    assert durum == 200
    assert o.d.onayla(sas)
    return yeni


def test_onay_sonrasi_telefon_gelmezse_eski_eslesme_geri_gelir(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    assert o.d.kesinlesme_bekliyor() and o.d.esli_mi() and o.d.cihaz_adi() == "Yeni Telefon"
    assert _kayitli(o) == eski                              # henuz diske yazilmadi
    assert _durum(o, eski) == 401                           # onaydan itibaren eski anahtarin erisimi kapali
    o.saat.kayma += dn.KESINLESME_SN + 1
    o.d.denetle()
    assert not o.d.kesinlesme_bekliyor() and o.d.uyari == dn.UYARI_TAMAMLANMADI
    assert o.d.dogrulayici.anahtar() == eski and _kayitli(o) == eski and o.d.cihaz_adi() == "Redmi Note 12 Pro"
    assert _durum(o, eski) == 200
    assert _durum(o, yeni) == 401                           # yarim kalan yeni anahtar hic gecmez


def test_telefon_yeni_anahtarla_gelince_kesinlesir_eski_biter(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    assert _durum(o, yeni) == 200                           # telefonun onay yoklamasi: PC bu cevaptan once kesinlestirir
    assert not o.d.kesinlesme_bekliyor() and o.d.uyari is None
    assert _kayitli(o) == yeni and o.ayar.get(dn.AYAR_CIHAZ) == "Yeni Telefon"
    assert _durum(o, eski) == 401                           # tek cihaz: eski anahtar artik gecmez
    o.saat.kayma += dn.KESINLESME_SN + 1                    # sure dolsa da geri alinmaz
    o.d.denetle()
    assert _durum(o, yeni) == 200 and _durum(o, eski) == 401


def test_kesinlesmeden_pc_kapanirsa_eski_eslesme_acilir(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    o.d.durdur()
    d2 = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=lambda: "127.0.0.1", ag_f=o.d._ag_f, profil_f=o.d._profil_f,
                        adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru, pc_adi="EV-PC",
                        koru_f=o.d._koru, coz_f=o.d._coz)
    try:
        assert d2.dogrulayici.anahtar() == eski and d2.dogrulayici.guncel_tur(yeni) is None
    finally:
        d2.durdur()


def test_ilk_eslesme_kanitlanmazsa_eslesmesiz_kalinir():
    with Ortam() as o:
        durum, kok, sas = o.eslestir(onayla=False)
        assert durum == 200 and o.d.onayla(sas) and o.d.esli_mi()
        o.saat.kayma += dn.KESINLESME_SN + 1
        o.d.denetle()
        assert not o.d.esli_mi() and o.ayar.get(dn.AYAR_ANAHTAR) is None
        assert o.d.uyari == dn.UYARI_TAMAMLANMADI and not o.d.calisiyor()


def test_basarisiz_cevap_kesinlestirmez(o):
    """Telefon yalniz 2xx'te anahtari yazar; PC de yalniz 2xx'te kesinlestirir (404 ile kesinlesmez)."""
    yeni = _yeniden_eslestir_yoklamasiz(o)
    assert o.muhurlu("GET", "/v2/yok-boyle", kok=yeni)[0] == 404
    assert o.d.kesinlesme_bekliyor()
    assert _durum(o, yeni) == 200 and not o.d.kesinlesme_bekliyor()


def test_eski_anahtarla_istek_kesinlestirmez_geri_almaz(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    assert _durum(o, eski) == 401 and o.d.kesinlesme_bekliyor()   # eski cihazin istegi reddedilir, bir sey degistirmez
    assert o.d.dogrulayici.guncel_tur(yeni) == km.ESLI


def test_bekleme_sirasinda_eslesme_kaldirilirsa_hicbiri_gecmez(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    o.d.eslestirmeyi_kaldir()
    assert not o.d.esli_mi() and not o.d.kesinlesme_bekliyor()
    o.saat.kayma += dn.KESINLESME_SN + 1
    o.d.denetle()                                           # sure dolunca eski anahtar DIRILMEZ
    assert not o.d.esli_mi() and o.d.dogrulayici.guncel_tur(eski) is None and o.d.dogrulayici.guncel_tur(yeni) is None


def test_bekleme_sirasinda_yeni_kod_onceki_eslesmeye_doner(o):
    eski = o.kok
    yeni = _yeniden_eslestir_yoklamasiz(o)
    o.d.eslestirme_baslat()
    assert not o.d.kesinlesme_bekliyor() and o.d.dogrulayici.anahtar() == eski
    assert o.d.dogrulayici.guncel_tur(yeni) is None
    o.d.eslestirme_iptal()
    assert _durum(o, eski) == 200


def test_dogrulayici_onceki_anahtar_erisimsiz_taninir_ve_sureli():
    t = [1000.0]
    d = km.Dogrulayici(saat=lambda: t[0])
    eski, yeni = bytes(range(48)), bytes(range(1, 49))
    d.anahtar_ayarla(yeni)
    d.onceki_ayarla(eski, 1090)
    b, g = km.istek_hazirla(eski, "GET", "/v2/durum", zaman=1000)
    assert d.dogrula("GET", "/v2/durum", b, g)[0] == km.RED               # erisim yok
    assert d.guncel_tur(eski) == km.ONCEKI and d.onceki_son_gorulme() == 1000   # ama taninir (kart sorabilsin)
    assert d.dogrula("GET", "/v2/durum", b, g)[0] == km.RED and d.onceki_son_gorulme() == 1000
    t[0] = 1090
    b, g = km.istek_hazirla(eski, "GET", "/v2/durum", zaman=1090)
    assert d.dogrula("GET", "/v2/durum", b, g)[0] == km.RED and d.guncel_tur(eski) is None
    assert d.onceki_son_gorulme() == 1000                                 # suresi dolan anahtar artik taninmaz
    d.onceki_ayarla(eski)                                                 # bitis yok: suresiz taninir
    t[0] = 10 ** 7
    b, g = km.istek_hazirla(eski, "GET", "/v2/durum", zaman=t[0])
    assert d.dogrula("GET", "/v2/durum", b, g)[0] == km.RED and d.onceki_son_gorulme() == t[0]


# ---------------------------------------------------------------- cevabi kaybolan eslestirme istegi tekrari
def _gonderici(o, kaynak="127.0.0.1"):
    return lambda b, g: o.gonder("POST", "/v2/eslestir", b, g, kaynak=kaynak)


def test_ayni_cihazin_ayni_istegi_tekrari_iptal_etmez(o):
    ka = km.kod_anahtari(o.kod_al())
    ist = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    assert ist.taahhut_gonder(_gonderici(o))[0] == 200
    b1 = ist.b
    assert ist.taahhut_gonder(_gonderici(o, "127.0.0.9"))[0] == 200 and ist.b == b1   # 1. cevap kayboldu: ayni B
    assert ist.ac_gonder(_gonderici(o))[0] == 200
    sas = o.d.aday["dogrulama"]
    d2, c2 = ist.ac_gonder(_gonderici(o, "127.0.0.9"))                              # 2. cevap kayboldu
    assert d2 == 200 and c2 == {"surum": km.SURUM, "takim": km.TAKIM, "tamam": True}
    assert o.d.aday_bekliyor() and o.d.aday["dogrulama"] == sas == ist.turet()[1] and o.d.uyari == dn.UYARI_KAYIP   # esli telefon varken: onaylayinca oncekinin erisimi kapanir
    # baska bir govde (kodu goren ikinci cihaz) yine her seyi iptal eder
    ikinci = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    d3, c3 = ikinci.taahhut_gonder(_gonderici(o))
    assert d3 == 409 and c3 == {"hata": "iptal"} and not o.d.aday_bekliyor() and o.d.uyari == dn.UYARI_IKI_CIHAZ
    ist.kapat()
    ikinci.kapat()


def test_ayni_taahhut_baska_cihaz_adiyla_tekrar_sayilmaz(o):
    ka = km.kod_anahtari(o.kod_al())
    ist = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    assert ist.taahhut_gonder(_gonderici(o))[0] == 200
    ist.ad = "Baska"
    assert ist.taahhut_gonder(_gonderici(o))[0] == 409
    ist.kapat()


# ---------------------------------------------------------------- son esitleme damgasi her istekte yazilmaz
def test_son_esitleme_damgasi_bellekte_ayara_seyrek_kapanista_yazilir(o):
    yazim = []
    gercek = o.ayar.set
    o.ayar.set = lambda k, v: (yazim.append(k), gercek(k, v))
    for _ in range(5):
        assert _durum(o, o.kok) == 200
        assert o.muhurlu("GET", "/v2/engel")[0] in (200, 503)
    # eslesmenin kendi istegi damgayi yazdi; sonraki 10 istek ayara yazmaz (engel damgasi ilk kez yazilir)
    assert yazim.count(dn.AYAR_SON) == 0 and yazim.count(dn.AYAR_SON_ENGEL) == 1
    assert o.d.son_esitleme() is not None
    ilk = o.ayar.get(dn.AYAR_SON)
    o.saat.kayma += dn.DAMGA_YAZMA_SN - 5
    assert _durum(o, o.kok) == 200
    assert o.ayar.get(dn.AYAR_SON) == ilk and o.d.son_esitleme() != ilk      # okuyan bellektekini gorur
    o.saat.kayma += 10
    assert _durum(o, o.kok) == 200
    assert yazim.count(dn.AYAR_SON) == 1 and o.ayar.get(dn.AYAR_SON) == o.d.son_esitleme()
    assert _durum(o, o.kok) == 200                                            # bellekte bekleyen
    bekleyen = o.d.son_esitleme()
    o.d.durdur()                                                              # kapanista yazilir
    assert o.ayar.get(dn.AYAR_SON) == bekleyen


def test_eslesme_kaldirilinca_bellekteki_damga_da_silinir(o):
    assert _durum(o, o.kok) == 200 and _durum(o, o.kok) == 200
    o.d.eslestirmeyi_kaldir()
    assert o.d.son_esitleme() is None and o.ayar.get(dn.AYAR_SON) is None
    o.d.durdur()
    assert o.ayar.get(dn.AYAR_SON) is None
