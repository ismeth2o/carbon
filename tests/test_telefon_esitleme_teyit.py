"""Kesinlesmeden sonra teyit: PC yeni anahtari ilk 2xx'ten once kalici yapar; telefon bu cevabi alamaz ya da anahtari
yazamazsa (cevap kayboldu + Vazgec, surec oldu, kasa yazilamadi) elinde yalniz eski anahtar kalir. Eski anahtarin
"Onayla"dan itibaren ERISIMI YOKTUR (kayip/calinti eski telefon hicbir sey yapamaz) ama PC onu taninir ve zamanla
KESMEZ: eski anahtar hala geliyorsa kartta kullaniciya sorulur ("Onceki telefona don" / "Oncekini kes"). Eski anahtar
yeni eslesmeyi kendiliginden geri almaz.

Gercek PC sunucusu + gercek denetleyici + gecici veritabani (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1).
Telefon tarafinin ayni senaryolari: telefon/app/src/test/kotlin/com/opus/sayac/ag/A3EsitlemeTestleri.kt."""
import pytest

from araclar.saldiri.ortam import Ortam, dn
from eklentiler.telefon_esitleme import kimlik as km


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


def _durum(o, kok, yol="/v2/durum"):
    return o.muhurlu("GET", yol, kok=kok)[0]


def _kayitli(o):
    v = o.ayar.get(dn.AYAR_ANAHTAR)
    return bytes.fromhex(v) if v else None


def _onaylanmis_yeni(o, ad="Yeni Telefon"):
    durum, yeni, sas = o.eslestir(cihaz_adi=ad, onayla=False)
    assert durum == 200 and o.d.onayla(sas)
    return yeni


def _yoklama(o, kok):
    """Telefonun onay yoklamasi: PC 2xx'ten once kesinlestirir (telefon bu cevabi alamamis olabilir)."""
    return _durum(o, kok, dn.ESLESME_YOKLAMA_YOLU)


def test_yoklama_kesinlestirir_ama_eski_anahtar_teyide_dek_gecer(o):
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200
    assert not o.d.kesinlesme_bekliyor() and o.d.teyit_bekliyor()
    assert _kayitli(o) == yeni and o.ayar.get(dn.AYAR_CIHAZ) == "Yeni Telefon"
    assert o.ayar.get(dn.AYAR_ONCEKI)["cihaz_adi"] == "Redmi Note 12 Pro"
    assert _yoklama(o, yeni) == 200 and o.d.teyit_bekliyor()      # yoklama tekrari teyit sayilmaz
    assert _durum(o, eski) == 401 and o.d.teyit_bekliyor()          # eski anahtarin erisimi yok, ama taninir
    assert o.d.dogrulayici.guncel_tur(eski) == km.ONCEKI


def test_telefon_anahtari_yazinca_ilk_normal_istek_teyittir(o):
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200
    assert _durum(o, yeni) == 200                                   # telefon kasaya yazdi, normal istek
    assert not o.d.teyit_bekliyor() and o.ayar.get(dn.AYAR_ONCEKI) is None
    assert _durum(o, eski) == 401                                   # tek cihaz
    o.saat.kayma += dn.KESINLESME_SN + 1
    assert _durum(o, yeni) == 200 and _durum(o, eski) == 401


def test_cevap_kayboldu_eski_telefon_gelirse_kullaniciya_sorulur_geri_donus_onayla(o):
    """Yoklamanin 2xx'i telefona ulasmadi, kullanici Vazgec'e basti (ya da uygulama kapandi / kasa yazilamadi):
    telefon kasadaki eski anahtarla gelir. PC onu reddeder ama tanir, yeni eslesmeyi kendisi silmez; kartta sorar
    (KARAR). Kullanici "Onceki telefona don" derse eski eslesme aynen geri gelir."""
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200                                 # cevap kayboldu
    assert _durum(o, eski) == 401 and o.d.teyit_bekliyor()          # hemen gelirse (yoldaki eski istek) soru yok
    assert not o.d.karar_bekliyor()
    o.saat.kayma += dn.KESINLESME_SN + 1
    assert _durum(o, eski) == 401                                   # sure doldu: hala erisim yok, kullaniciya soru
    assert o.d.karar_bekliyor() and o.d.uyari == dn.UYARI_KARAR
    assert o.d.dogrulayici.anahtar() == yeni and _kayitli(o) == yeni   # yeni eslesme SILINMEDI
    assert o.d.onceki_telefona_don()                                # kullanicinin karari
    assert not o.d.teyit_bekliyor() and o.d.uyari is None
    assert o.d.dogrulayici.anahtar() == eski and _kayitli(o) == eski
    assert o.ayar.get(dn.AYAR_CIHAZ) == "Redmi Note 12 Pro" and o.ayar.get(dn.AYAR_ONCEKI) is None
    assert o.d.cihaz_adi() == "Redmi Note 12 Pro"
    assert _durum(o, yeni) == 401 and _durum(o, eski) == 200


def test_teyit_beklenirken_pc_yeniden_acilirsa_eski_anahtar_taninir_ve_zamanla_kesilmez(o):
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200
    o.d.durdur()
    d2 = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=lambda: "127.0.0.1", ag_f=o.d._ag_f,
                        profil_f=o.d._profil_f, adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru,
                        pc_adi="EV-PC", koru_f=o.d._koru, coz_f=o.d._coz)
    try:
        assert d2.teyit_bekliyor()
        assert d2.dogrulayici.guncel_tur(yeni) == km.ESLI and d2.dogrulayici.guncel_tur(eski) == km.ONCEKI
        o.d = d2
        d2.baslat()
        o.saat.kayma += dn.KESINLESME_SN + 1
        assert _durum(o, eski) == 401 and d2.karar_bekliyor()        # geri alma yok: kullaniciya sorulur
        assert d2.dogrulayici.anahtar() == yeni and o.ayar.get(dn.AYAR_ONCEKI)["karar"] is True
    finally:
        d2.durdur()
    d3 = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=lambda: "127.0.0.1", ag_f=o.d._ag_f,
                        profil_f=o.d._profil_f, adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru,
                        pc_adi="EV-PC", koru_f=o.d._koru, coz_f=o.d._coz)
    try:
        assert d3.karar_bekliyor() and d3.uyari == dn.UYARI_KARAR       # soru yeniden acilista da kartta
        o.saat.kayma += 30 * 24 * 3600                                  # karar suresiz bekler: tek anahtar kesilmez
        assert d3.karar_bekliyor() and d3.dogrulayici.guncel_tur(eski) == km.ONCEKI
        assert d3.onceki_telefona_don() and d3.dogrulayici.anahtar() == eski
        assert o.ayar.get(dn.AYAR_ONCEKI) is None
    finally:
        d3.durdur()


def test_eslesme_kaldirilinca_onceki_de_silinir(o):
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200
    o.d.eslestirmeyi_kaldir()
    assert o.ayar.get(dn.AYAR_ONCEKI) is None and not o.d.teyit_bekliyor()
    assert o.d.dogrulayici.guncel_tur(eski) is None and o.d.dogrulayici.guncel_tur(yeni) is None


@pytest.mark.parametrize("bozuk", [{"anahtar": "zz", "cihaz_adi": "X"}, {"anahtar": None}, {}, "metin", 5])
def test_bozuk_onceki_kaydi_acilista_silinir(bozuk):
    """Bozuk / anahtarsiz (DPAPI yazamamis) onceki kaydi: yok sayilir ve silinir; ana anahtar onceki sanilmaz."""
    with Ortam() as o:
        o.eslestir()
        o.ayar.set(dn.AYAR_ONCEKI, bozuk)
        o.d.durdur()
        d2 = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=lambda: "127.0.0.1", ag_f=o.d._ag_f,
                            profil_f=o.d._profil_f, adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru,
                            pc_adi="EV-PC", koru_f=o.d._koru, coz_f=o.d._coz)
        assert not d2.teyit_bekliyor() and o.ayar.get(dn.AYAR_ONCEKI) is None and d2.esli_mi()
        assert d2.dogrulayici.guncel_tur(o.kok) == km.ESLI
        d2.durdur()


def test_ilk_eslesmede_de_teyit_beklenir_gelmezse_kartta_uyari():
    """Tur 3 B4: ilk eslesmede telefon kasasi yazilamazsa PC eskiden kalici olarak "esli" kaliyor, kullaniciya hicbir sey
    soylenmiyordu. Artik teyit KESINLESME_SN + TEYIT_PAYI_SN icinde gelmezse kartta uyari; eslesme silinmez."""
    with Ortam() as o:
        durum, kok, sas = o.eslestir(onayla=False)
        assert o.d.onayla(sas)
        assert _yoklama(o, kok) == 200 and o.d.teyit_bekliyor() and o.ayar.get(dn.AYAR_ONCEKI) is None
        o.saat.kayma += dn.KESINLESME_SN + dn.TEYIT_PAYI_SN - 1
        o.d.denetle()
        assert o.d.uyari is None
        o.saat.kayma += 2
        o.d.denetle()
        assert o.d.uyari == dn.UYARI_ILK_TEYITSIZ and o.d.esli_mi() and _kayitli(o) == kok
        assert _durum(o, kok) == 200                                # telefon sonradan geldi: teyit, uyari kalkar
        assert not o.d.teyit_bekliyor() and o.d.uyari is None


def test_ilk_eslesmede_teyit_zamaninda_gelirse_uyari_yok():
    with Ortam() as o:
        durum, kok, sas = o.eslestir(onayla=False)
        assert o.d.onayla(sas)
        assert _yoklama(o, kok) == 200 and _durum(o, kok) == 200
        o.saat.kayma += dn.KESINLESME_SN + dn.TEYIT_PAYI_SN + 1
        o.d.denetle()
        assert not o.d.teyit_bekliyor() and o.d.uyari is None


def test_yeni_onay_bekleyen_teyidi_birakir(o):
    """Teyit beklenirken kullanici yeniden eslestirirse: onceki eslesme (telefon zaten elinde) unutulur."""
    eski = o.kok
    yeni = _onaylanmis_yeni(o)
    assert _yoklama(o, yeni) == 200
    ucuncu = _onaylanmis_yeni(o, "Ucuncu")
    assert not o.d.teyit_bekliyor() and o.d.dogrulayici.guncel_tur(eski) is None
    assert o.d.dogrulayici.guncel_tur(yeni) == km.ONCEKI and o.d.dogrulayici.guncel_tur(ucuncu) == km.ESLI
