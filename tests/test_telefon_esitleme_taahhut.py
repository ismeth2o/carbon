"""Iki adimli (taahhut-acma) eslestirme: 6 haneli dogrulama kodunun ogutulemedigi, eski telefonun acik hata aldigi.

Gercek PC sunucusu + gercek denetleyici + gecici veritabani (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1). Telefon
tarafi kimlik.IstemciEslestirmesi (WifiEsitleme.kt ile ayni akis). Ortak vektor: tests/vektorler/kripto_v2.json
"taahhut_eslestirme" (Kotlin: A3EsitlemeTestleri.kt ayni dosyayi okur).
"""
import json
import secrets
from pathlib import Path

import pytest

from araclar.saldiri.ortam import Ortam, dn
from eklentiler.telefon_esitleme import kimlik as km
from eklentiler.telefon_esitleme import kripto as kr

KOK = Path(__file__).resolve().parent.parent
V = json.loads((KOK / "tests" / "vektorler" / "kripto_v2.json").read_text(encoding="utf-8"))


@pytest.fixture
def o():
    with Ortam() as ortam:
        yield ortam


def _gonderici(o, kaynak="127.0.0.1"):
    return lambda b, g: o.gonder("POST", "/v2/eslestir", b, g, kaynak=kaynak)


# ---------------------------------------------------------------- ortak vektor
def test_taahhut_vektoru():
    v = V["taahhut_eslestirme"]
    a_ec, a_dh, r = bytes.fromhex(v["A_ec"]), int(v["A_dh"], 16), bytes.fromhex(v["r"])
    assert km.taahhut(v["cihaz_adi"], a_ec, a_dh, r).hex() == v["C"]
    ist = km.IstemciEslestirmesi.__new__(km.IstemciEslestirmesi)   # govde bicimi: sabit degerlerle
    ist.ad, ist.c, ist.r, ist.a_dh = v["cihaz_adi"], bytes.fromhex(v["C"]), r, a_dh
    ist.ec = type("E", (), {"acik": a_ec})()
    assert km._json(ist.taahhut_govdesi()).decode() == v["taahhut_govdesi_utf8"]
    assert km._json(ist.acma_govdesi()).decode() == v["acma_govdesi_utf8"]
    # her girdi taahhudu degistirir (ad, A_ec, A_dh, r)
    assert km.taahhut(v["cihaz_adi"] + "x", a_ec, a_dh, r).hex() != v["C"]
    assert km.taahhut(v["cihaz_adi"], a_ec, a_dh + 1, r).hex() != v["C"]
    assert km.taahhut(v["cihaz_adi"], a_ec, a_dh, bytes(32)).hex() != v["C"]
    with pytest.raises(ValueError):
        km.taahhut(v["cihaz_adi"], a_ec, a_dh, bytes(31))


def test_adres_bagli_cevap_vektoru():
    v, h = V["adres_bagli_cevap"], V["hibrit_eslestirme"]
    kok = bytes.fromhex(h["K_kok"])
    aad = km.cevap_aad(v["metot"], v["yol"], v["durum"], v["zaman"], v["istek_nonce"], v["adres"])
    assert aad.hex() == v["aad"]
    bas = {km.BASLIK_ZAMAN: v["zaman"], km.BASLIK_NONCE: v["istek_nonce"]}
    ac = lambda adres: km.cevap_ac(kok, v["metot"], v["yol"], v["durum"], v["istek_nonce"], bas,   # noqa: E731
                                   bytes.fromhex(v["govde"]), simdi=int(v["zaman"]), adres=adres)
    assert ac(v["adres"]) == v["duz_utf8"].encode()
    assert ac(None) is None and ac("192.168.1.66:47815") is None          # bagsiz / baska adres: acilmaz


def test_telefon_vektor_kopyasi_ayni():
    """Telefon testleri ayni vektorleri kendi kaynak klasorunden okur; iki kopya ayni kalmali."""
    tel = KOK / "telefon" / "app" / "src" / "test" / "resources" / "vektorler" / "kripto_v2.json"
    assert tel.read_bytes() == (KOK / "tests" / "vektorler" / "kripto_v2.json").read_bytes()


# ---------------------------------------------------------------- akis
def test_iki_adim_eslesir_ve_iki_taraf_ayni_anahtari_turetir(o):
    durum, kok, sas = o.eslestir(onayla=False)
    assert durum == 200 and o.d.aday["dogrulama"] == sas and o.d._aday_anahtar == kok
    assert o.d.kod is None                                  # aday olusunca kod artik gosterilmez


def test_birinci_adimdan_sonra_kod_gosterilmeye_devam_eder(o):
    ist = km.IstemciEslestirmesi(km.kod_anahtari(o.kod_al()), "Telefonum", saat=o.saat)
    assert ist.taahhut_gonder(_gonderici(o))[0] == 200
    assert o.d.kod is not None and o.d.kod_kalan_sn() > 0 and not o.d.aday_bekliyor()
    ist.kapat()


def test_eski_telefonun_tek_adimli_istegi_acik_hata_alir_kod_gecerli_kalir(o):
    kod = o.kod_al()
    ka = km.kod_anahtari(kod)
    with kr.EcAnahtar() as ec:
        _x, a_dh = kr.dh_cift()
        eski = {"surum": km.SURUM, "takim": km.TAKIM, "cihaz_adi": "Eski", "A_ec": km.ec_hex(ec.acik),
                "A_dh": km.dh_hex(a_dh)}
    b, g = km.eslestirme_istegi_hazirla(ka, eski, zaman=o.saat())
    durum, cb, veri = o.gonder("POST", "/v2/eslestir", b, g)
    assert durum == 400 and json.loads(veri) == {"hata": "surum_eski"}
    assert km.eslestirme_cevabi_dogru(ka, "/v2/eslestir", durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat())
    assert o.d.uyari == dn.UYARI_ESKI_TELEFON and o.d.kod_kalan_sn() > 0 and not o.d.aday_bekliyor()
    # telefon guncellenip ayni kodla yeniden denerse eslesir
    durum, kok, sas = o.eslestir(kod, onayla=False)
    assert durum == 200 and kok is not None and o.d.uyari is None


def test_acmada_baska_anahtar_her_seyi_iptal_eder(o):
    """PC'nin B'sini goren biri kendi A'sini sonradan degistiremez (PC tarafinda ogutme yok)."""
    ka = km.kod_anahtari(o.kod_al())
    ist = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    assert ist.taahhut_gonder(_gonderici(o))[0] == 200
    ist.r = secrets.token_bytes(32)                         # taahhut edilmemis r (ayni sonucu A degisimi de verir)
    d, c = ist.ac_gonder(_gonderici(o))
    assert d == 409 and c == {"hata": "iptal"} and o.d.uyari == dn.UYARI_TAAHHUT
    assert not o.d.aday_bekliyor() and not o.d.dogrulayici.bekleyen_var() and o.d._taahhut is None
    ist.kapat()


def test_taahhutsuz_acma_reddedilir_kod_gecerli_kalir(o):
    ka = km.kod_anahtari(o.kod_al())
    ist = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    ist.b = (b"", 0)                                       # 1. adim hic gonderilmedi
    d, c = ist.ac_gonder(_gonderici(o))
    assert d == 400 and c == {"hata": "sira"} and o.d.kod_kalan_sn() > 0
    ist.kapat()


def test_kod_bitince_acilmamis_taahhut_da_biter(o):
    ka = km.kod_anahtari(o.kod_al())
    ist = km.IstemciEslestirmesi(ka, "Telefonum", saat=o.saat)
    assert ist.taahhut_gonder(_gonderici(o))[0] == 200 and o.d._taahhut is not None
    o.saat.kayma += km.KOD_SURESI_SN + 1
    o.d.denetle()
    assert o.d._taahhut is None and o.d.kod is None
    ist.kapat()


def test_gecersiz_taahhut_govdesi_400(o):
    ka = km.kod_anahtari(o.kod_al())
    govde = {"surum": km.SURUM, "takim": km.TAKIM, "adim": km.ADIM_TAAHHUT, "cihaz_adi": "T", "C": "ab" * 47}
    for nesne in (govde, dict(govde, C="AB" * 48), dict(govde, adim="baska"), dict(govde, fazla=1),
                  {k: v for k, v in govde.items() if k != "adim"}):
        b, g = km.eslestirme_istegi_hazirla(ka, nesne, zaman=o.saat())
        assert o.gonder("POST", "/v2/eslestir", b, g)[0] == 400
    assert o.d.kod_kalan_sn() > 0 and o.d._taahhut is None


# ---------------------------------------------------------------- ogutme saldirisi (2. tur incelemesi, B1)
def _sahte_pc_cevabi(ka, b, g, b_ec, b_dh, simdi):
    """Saldirgan telefona PC gibi cevap verir (kodu bildigi icin imzalayabilir)."""
    nonce = b[km.BASLIK_NONCE]
    veri = km._json({"surum": km.SURUM, "takim": km.TAKIM, "B_ec": km.ec_hex(b_ec), "B_dh": km.dh_hex(b_dh)})
    z = str(int(simdi))
    imza = km.eslestirme_imzasi(ka, km.cevap_aad("POST", "/v2/eslestir", 200, z, nonce), veri)
    return 200, {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: nonce, km.BASLIK_IMZA: imza}, veri


def test_kodu_bilen_aradaki_dogrulama_kodunu_ogutemez(o):
    """Eski saldiri: saldirgan PC'ye kendi A'sini gonderir (PC'nin 6 hanesi sabitlenir), sonra telefona verecegi B'yi
    telefonun 6 hanesi PC'ninkine esit olana dek degistirir (~10^6 deneme, PoC 12 sn). Yeni akista:
    1) tek adimli istek artik kabul edilmez;
    2) telefon A'sini, B kendisine sabitlenmeden gostermez: saldirganin telefona verdigi B telefonun 6 hanesini belirlemez;
    3) A acildiktan sonra farkli B ile ikinci cevap telefonca reddedilir (ogutulen B teslim edilemez);
    4) saldirgan PC'ye karsi da A'sini sonradan degistiremez (C tutmaz -> iptal)."""
    kod = o.kod_al()
    ka = km.kod_anahtari(kod)
    ad = "Redmi Note 12 Pro"
    # 1) PoC'nin ilk adimi (tek adimli govde) -> 400 surum_eski
    with kr.EcAnahtar() as s_ec:
        _x, s_dh = kr.dh_cift()
        b, g = km.eslestirme_istegi_hazirla(ka, {"surum": km.SURUM, "takim": km.TAKIM, "cihaz_adi": ad,
                                                 "A_ec": km.ec_hex(s_ec.acik), "A_dh": km.dh_hex(s_dh)},
                                            zaman=o.saat())
    assert o.gonder("POST", "/v2/eslestir", b, g)[0] == 400
    # Saldirgan PC'ye yeni akisla, durust kendi anahtariyla eslesir: PC'nin 6 hanesini bilir.
    saldirgan = km.IstemciEslestirmesi(ka, ad, saat=o.saat)
    assert saldirgan.taahhut_gonder(_gonderici(o, "127.0.0.77"))[0] == 200
    assert saldirgan.ac_gonder(_gonderici(o, "127.0.0.77"))[0] == 200
    _k, sas_pc = saldirgan.turet()
    assert o.d.aday["dogrulama"] == sas_pc
    # 2) Gercek telefon saldirgana baglanir. Ilk istekte yalniz C gelir: telefonun 6 hanesini hesaplayacak bilgi yok.
    telefon = km.IstemciEslestirmesi(ka, ad, saat=o.saat)
    gelen = []
    sahte_ec = kr.EcAnahtar()
    sahte_y, sahte_bdh = kr.dh_cift()

    def saldirgan_pc(b, g):
        gelen.append(json.loads(g))
        return _sahte_pc_cevabi(ka, b, g, sahte_ec.acik, sahte_bdh, o.saat())
    assert telefon.taahhut_gonder(saldirgan_pc)[0] == 200
    assert set(gelen[0]) == dn.TAAHHUT_ALANLARI and "A_ec" not in gelen[0] and "A_dh" not in gelen[0]
    assert telefon.ac_gonder(saldirgan_pc)[0] == 200
    _kt, sas_tel = telefon.turet()
    # B saldirgan A'yi gormeden secildi: iki 6 hane yalniz 10^-6 olasilikla tutar (bu test icin rastgele anahtarlar).
    assert sas_tel != sas_pc
    # 3) A artik acik; saldirgan ogutup baska B ile "tekrar" cevabi verse telefon kabul etmez.
    a_tel = km.ec_coz(gelen[1]["A_ec"])
    assert a_tel is not None
    with kr.EcAnahtar() as baska:
        _y2, bdh2 = kr.dh_cift()
        with pytest.raises(ValueError):
            telefon.taahhut_gonder(lambda b, g: _sahte_pc_cevabi(ka, b, g, baska.acik, bdh2, o.saat()))
    assert telefon.turet()[1] == sas_tel                     # sabitlenmis B degismedi
    # Kullanici telefondaki 6 haneyi PC'ye yazar: tutmaz, PC her seyi iptal eder.
    assert not o.d.onayla(sas_tel) and o.d.uyari == dn.UYARI_KOD_TUTMADI and not o.d.esli_mi()
    # 4) PC tarafinda da ogutme yok: taahhut sonrasi A degisirse iptal.
    ka2 = km.kod_anahtari(o.kod_al())
    s2 = km.IstemciEslestirmesi(ka2, ad, saat=o.saat)
    assert s2.taahhut_gonder(_gonderici(o, "127.0.0.77"))[0] == 200
    s2.ec.kapat()
    s2.ec = kr.EcAnahtar()                                   # B'yi gordukten sonra baska A
    assert s2.ac_gonder(_gonderici(o, "127.0.0.77"))[0] == 409 and o.d.uyari == dn.UYARI_TAAHHUT
    for n in (saldirgan, telefon, s2, sahte_ec):
        n.kapat()
