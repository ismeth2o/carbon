"""Yeniden eslesmenin durum makinesi (denetleyici.Evre + _gecis):
- Teyidi agda dusurulen yeni telefon: ESKI anahtar yeni eslesmeyi geri alamaz. Eski anahtarin "Onayla"dan itibaren
  erisimi yoktur (kayip/calinti eski telefon hicbir sey okuyamaz/yazamaz); yalniz taninir ve hala geliyorsa kartta
  kullaniciya sorulur ("Onceki telefona don" / "Oncekini kes"). Eski anahtar zamanla KESILMEZ: yoklama cevabini
  kaybetmis telefonun elindeki tek anahtar olabilir.
- DPAPI yeni anahtari saramazsa diskteki ESKI anahtar korunur.
- Teyit beklenirken eski anahtarli istekler son_ip'yi ezmez.

Gercek PC sunucusu + gercek denetleyici + gecici veritabani (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from araclar.saldiri.ortam import Ortam, dn                                          # noqa: E402
from eklentiler.telefon_esitleme import kimlik as km                                 # noqa: E402

Evre = dn.Evre


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


def _durum(o, kok, kaynak="127.0.0.1", yol="/v2/durum"):
    return o.muhurlu("GET", yol, kok=kok, kaynak=kaynak)[0]


def _kayitli(o):
    v = o.ayar.get(dn.AYAR_ANAHTAR)
    return bytes.fromhex(v) if v else None


def _yeni_kesinlesmis(o, ad="Yeni Telefon", kaynak="127.0.0.1"):
    """Yeni telefon eslesir, kullanici onaylar, telefonun onay yoklamasi 2xx alir (PC kesinlestirir). Teyit YOK."""
    durum, yeni, sas = o.eslestir(cihaz_adi=ad, onayla=False, kaynak=kaynak)
    assert durum == 200 and o.d.onayla(sas)
    assert _durum(o, yeni, kaynak, dn.ESLESME_YOKLAMA_YOLU) == 200
    assert o.d.evre() is Evre.TEYIT
    return yeni


# ---------------------------------------------------------------- teyidi dusurulen yeni telefon
def test_teyit_dusurulse_de_eski_anahtar_yeni_eslesmeyi_silemez(o):
    eski = o.kok
    yeni = _yeni_kesinlesmis(o)                       # yeni telefonun GET /v2/durum teyidi saldirganca dusuruldu
    o.saat.kayma += 91
    assert _durum(o, eski) == 401                     # eski anahtarin erisimi yok (yalniz taninir)
    assert o.d.dogrulayici.anahtar() == yeni and _kayitli(o) == yeni   # ESKIDEN eski geri yazilirdi
    assert o.d.karar_bekliyor() and o.d.uyari == dn.UYARI_KARAR
    assert _durum(o, yeni) == 200                     # ESKIDEN 401; bu istek ayni zamanda gec gelen teyit
    assert o.d.evre() is Evre.YOK and o.d.uyari is None
    assert _durum(o, eski) == 401


def test_saldirgan_israr_etse_de_eski_anahtar_hicbir_sey_yapamaz_karar_suresiz_bekler(o):
    eski = o.kok
    yeni = _yeni_kesinlesmis(o)
    for _ in range(8):
        o.saat.kayma += 600
        assert _durum(o, eski) == 401                 # kullanici karar vermedi; eski anahtarin erisimi yine yok
        assert o.muhurlu("POST", "/v2/elle-engel", {"islem": "durdur"}, kok=eski)[0] == 401
    o.d.denetle()                                     # uygulamada ~2 sn'de bir
    assert o.d.evre() is Evre.KARAR and o.d.dogrulayici.anahtar() == yeni
    assert o.ayar.get(dn.AYAR_ONCEKI)["karar"] is True and _kayitli(o) == yeni
    assert _durum(o, yeni) == 200                     # yeni telefon gelince (gec teyit) eski biter
    assert o.d.evre() is Evre.YOK and o.ayar.get(dn.AYAR_ONCEKI) is None


def test_oncekini_kes_eski_anahtari_hemen_bitirir(o):
    eski = o.kok
    yeni = _yeni_kesinlesmis(o)
    assert not o.d.onceki_telefonu_kes()              # karar yokken dugme bir sey yapmaz
    o.saat.kayma += dn.KESINLESME_SN + 1
    assert _durum(o, eski) == 401 and o.d.karar_bekliyor()
    assert o.d.onceki_telefonu_kes()
    assert _durum(o, eski) == 401 and _durum(o, yeni) == 200
    assert o.d.evre() is Evre.YOK and o.d.uyari is None and o.ayar.get(dn.AYAR_ONCEKI) is None


def test_geri_donus_yalniz_kararda(o):
    eski = o.kok
    yeni = _yeni_kesinlesmis(o)
    assert not o.d.onceki_telefona_don()              # teyit beklenirken (karar yok) geri donulmez
    assert o.d.dogrulayici.anahtar() == yeni
    assert _durum(o, eski) == 401 and not o.d.karar_bekliyor()   # KESINLESME_SN dolmadan gelen eski: soru yok


def test_esli_telefon_varken_eslestir_onceki_kesilir_uyarisi(o):
    o.d.eslestirme_baslat()
    assert o.d.uyari == dn.UYARI_KAYIP
    o.d.eslestirme_iptal()
    o.d.eslestirmeyi_kaldir()
    o.d.eslestirme_baslat()
    assert o.d.uyari is None                          # eslesmis telefon yok: uyari gereksiz


# ---------------------------------------------------------------- durum makinesi
def _veri(hedef, kok=b"k" * 48):
    if hedef is Evre.KESINLESME:
        return {"anahtar": kok, "onceki": None, "ad": "A", "ip": "127.0.0.1", "bitis": 1e12}
    if hedef in (Evre.TEYIT, Evre.KARAR):
        return {"onceki": None, "sarili": None, "ad": "A", "ip": None, "eslesme": None, "zaman": 0.0,
                "kalici": False, "uyarildi": False}
    return None


@pytest.mark.parametrize("kaynak", list(Evre))
@pytest.mark.parametrize("hedef", list(Evre))
def test_gecis_tablosu_disindaki_her_gecis_reddedilir(o, kaynak, hedef):
    o.d._evre, o.d._yeniden = kaynak, _veri(kaynak)
    if hedef in dn.IZINLI_GECISLER[kaynak]:
        o.d._gecis(hedef, _veri(hedef))
        assert o.d.evre() is hedef
    else:
        with pytest.raises(ValueError):
            o.d._gecis(hedef, _veri(hedef))
        assert o.d.evre() is kaynak                   # reddedilen gecis hicbir seyi degistirmez


def test_gecis_tablosu_beklenen_yollari_kapsar():
    t = dn.IZINLI_GECISLER
    assert set(t) == set(Evre)
    assert Evre.YOK not in t[Evre.YOK] and Evre.KARAR not in t[Evre.KESINLESME]   # karar yalniz teyitten
    assert t[Evre.KARAR] == {Evre.YOK}                                               # karardan yalniz cikis
    assert t[Evre.KESINLESME] == {Evre.YOK, Evre.TEYIT}


def test_evre_dogrulayici_ve_disk_tutarli_kalir(o):
    """Her evrede onceki anahtarin Dogrulayici'deki varligi ve diskteki onceki_eslesme kaydi evreyle uyumlu."""
    eski = o.kok
    durum, yeni, sas = o.eslestir(cihaz_adi="Yeni", onayla=False)
    assert o.d.onayla(sas)
    assert o.d.evre() is Evre.KESINLESME and o.d.dogrulayici.guncel_tur(eski) == km.ONCEKI
    assert o.ayar.get(dn.AYAR_ONCEKI) is None and _kayitli(o) == eski
    assert _durum(o, yeni, yol=dn.ESLESME_YOKLAMA_YOLU) == 200
    assert o.d.evre() is Evre.TEYIT and o.ayar.get(dn.AYAR_ONCEKI)["karar"] is False
    o.saat.kayma += dn.KESINLESME_SN
    assert _durum(o, eski) == 401
    assert o.d.karar_bekliyor()
    assert o.d.evre() is Evre.KARAR and o.ayar.get(dn.AYAR_ONCEKI)["karar"] is True
    assert o.d.dogrulayici.guncel_tur(eski) == km.ONCEKI
    assert o.d.onceki_telefona_don()
    assert o.d.evre() is Evre.YOK and o.d.dogrulayici.guncel_tur(yeni) is None
    assert o.ayar.get(dn.AYAR_ONCEKI) is None and _kayitli(o) == eski


# ---------------------------------------------------------------- DPAPI yazamazsa
def test_dpapi_yeniden_eslesmede_yazamazsa_eski_anahtar_diskte_kalir(o):
    eski = o.kok
    durum, yeni, sas = o.eslestir(cihaz_adi="Yeni Telefon", onayla=False)
    assert o.d.onayla(sas)
    o.d._koru = lambda b: None                        # DPAPI tam bu anda basarisiz
    assert _durum(o, yeni, yol=dn.ESLESME_YOKLAMA_YOLU) == 200
    assert o.d.uyari == dn.UYARI_KALICI_DEGIL
    assert _kayitli(o) == eski and o.ayar.get(dn.AYAR_CIHAZ) == "Redmi Note 12 Pro"   # ESKIDEN None (silinirdi)
    assert o.ayar.get(dn.AYAR_ONCEKI) is None
    assert o.d.cihaz_adi() == "Yeni Telefon"          # bu oturumda yeni telefon esli (bellekte)
    assert _durum(o, yeni) == 200 and _durum(o, eski) == 401
    assert o.d.cihaz_adi() == "Yeni Telefon"
    # uygulama yeniden acilir: diskteki eski eslesme aynen gelir (eskiden ne eski ne yeni)
    o.d.durdur()
    d2 = dn.Denetleyici(o.ayar, o.s.servis, saat=o.saat, ip_f=lambda: "127.0.0.1", ag_f=o.d._ag_f,
                        profil_f=o.d._profil_f, adres="127.0.0.1", portlar=(0,), kesif_portu=0, kopru=o.d.kopru,
                        pc_adi="EV-PC", koru_f=lambda b: b.hex() if b else None, coz_f=o.d._coz)
    try:
        assert d2.esli_mi() and d2.dogrulayici.anahtar() == eski and d2.cihaz_adi() == "Redmi Note 12 Pro"
    finally:
        d2.durdur()


def test_ilk_eslesmede_dpapi_yoksa_yalniz_bu_oturum():
    with Ortam() as o:
        durum, kok, sas = o.eslestir(onayla=False)
        assert o.d.onayla(sas)
        o.d._koru = lambda b: None
        assert _durum(o, kok, yol=dn.ESLESME_YOKLAMA_YOLU) == 200 and _durum(o, kok) == 200
        assert o.d.uyari == dn.UYARI_KALICI_DEGIL and o.d.esli_mi() and o.ayar.get(dn.AYAR_ANAHTAR) is None
        assert o.d.cihaz_adi() == "Redmi Note 12 Pro"


# ---------------------------------------------------------------- son IP
def test_teyit_beklenirken_eski_telefon_son_ipyi_ezmez(o):
    eski = o.kok
    assert _durum(o, eski, kaynak="127.0.0.50") == 200 and o.d.son_ip() == "127.0.0.50"
    yeni = _yeni_kesinlesmis(o, kaynak="127.0.0.60")
    assert o.d.son_ip() == "127.0.0.60"
    assert _durum(o, eski, kaynak="127.0.0.50") == 401            # eski telefon (ONCEKI) baglanmaya calisiyor
    assert o.d.son_ip() == "127.0.0.60" and o.ayar.get(dn.AYAR_SON_IP) == "127.0.0.60"   # ESKIDEN 127.0.0.50
    assert _durum(o, yeni, kaynak="127.0.0.61") == 200            # yeni telefonun yeni IP'si
    assert o.d.son_ip() == "127.0.0.61"


# ---------------------------------------------------------------- kart
def test_kart_karar_satiri_ve_dugmeleri(o):
    from PySide6.QtWidgets import QApplication
    from eklentiler.telefon_esitleme.gorunum import TelefonKarti
    QApplication.instance() or QApplication([])
    o.d.acik_ayarla(True)
    eski = o.kok
    yeni = _yeni_kesinlesmis(o)
    k = TelefonKarti(o.d)
    k.show()
    try:
        assert not k.karar.isVisibleTo(k)
        o.saat.kayma += dn.KESINLESME_SN + 1
        assert _durum(o, eski) == 401
        o.d.denetle()
        k.yenile()
        assert k.karar.isVisibleTo(k) and k.lbl_uyari.text() == dn.UYARI_KARAR
        k.btn_oncekini_kes.click()
        assert not k.karar.isVisibleTo(k) and _durum(o, eski) == 401 and _durum(o, yeni) == 200
    finally:
        k.deleteLater()
