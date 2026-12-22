"""Asama 3 guvenlik taramasi G11: uctan uca saldiri senaryolari (PC + telefon birlikte; araclar/saldiri/uctan_uca.py).

Gercek esitleme sunucusu 127.0.0.1'de gecici veritabaniyla kurulur (araclar/saldiri/ortam.py); gercek derslik.db'ye,
ayarlara ya da telefona dokunulmaz. G11-1 (takvim_engel_servisi), G11-2 (aktif(): yuksek su da denetlenir) ve G11-3
(veri_birlestir) duzeltildi.
"""
import pytest

from araclar.saldiri import saldirilar as sd
from araclar.saldiri import uctan_uca as uu
from araclar.saldiri.ortam import Ortam

ACIL_KONTROL = "acil hak ertesi gun kendiliginden biter (saatler dogru)"
ACIL_GERI = "ertesi gun iki cihaz saati acil gunune geri + yeniden acilis"
ACIL_IKINCI = "saat geri: ayni gunde ikinci acil hak"
ACIL_TANIKSIZ = "ayni, PC ertesi gun hic calismadi (bilinen sinir)"


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


def _adla(sonuclar):
    return {x.ad: x for x in sonuclar}


def test_uctan_uca_senaryolari_benzetimde_kayitli():
    assert all(f in sd.HEPSI for f in uu.HEPSI)
    assert len(sd.HEPSI) == len(set(sd.HEPSI))


def test_acil_hak_kontrolleri_ve_ikinci_hak_yok(o):
    r = _adla(uu.iki_cihaz_saat_acil(o))
    assert set(r) == {ACIL_KONTROL, ACIL_GERI, ACIL_IKINCI, ACIL_TANIKSIZ}
    assert r[ACIL_KONTROL].sonuc == sd.ENGELLENDI, r[ACIL_KONTROL].ayrinti
    assert r[ACIL_IKINCI].sonuc == sd.ENGELLENDI, r[ACIL_IKINCI].ayrinti
    assert r[ACIL_TANIKSIZ].sonuc == sd.BILGI


def test_g11_1_acil_gunune_saat_geri_engeli_kaldirmaz(o):
    x = _adla(uu.iki_cihaz_saat_acil(o))[ACIL_GERI]
    assert x.sonuc == sd.ENGELLENDI, x.ayrinti


def test_g11_2_pencere_icinde_saat_geri_yeniden_acilis(o):
    """G11-2 (tur 3): pencere icinde PC saati geri alinip uygulama yeniden acilinca yuksek su karara katilir."""
    [x] = uu.saat_geri_pencere(o)
    assert x.sonuc == sd.ENGELLENDI, x.ayrinti


def test_birlestirme_bugunku_acil_kaydini_korur(o):
    r = _adla(uu.yedek_birlestirme_acil(o))
    assert r["veri_birlestir (otomatik ayrilma): bugunku acil kaydi"].sonuc == sd.ENGELLENDI
    assert r["yedegi dosya olarak geri koyma: acil hakki"].sonuc == sd.BILGI
    assert len(r) == 4


def test_g11_3_birlestirme_yuksek_suyu_geriletmez(o):
    x = _adla(uu.yedek_birlestirme_acil(o))["veri_birlestir yuksek suyu KOPYA'dan alir (05-B1 yeniden acilir)"]
    assert x.sonuc == sd.ENGELLENDI, x.ayrinti


def test_eski_ve_bozuk_acil_govdeleri_hak_harcamaz(o):
    [x] = uu.eski_surum_acil_govdeleri(o)
    assert x.sonuc == sd.ENGELLENDI, x.ayrinti
