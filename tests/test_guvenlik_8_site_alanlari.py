"""Guvenlik 8: bilgisayardaki site engeli www.ornek.com.tr gibi adresleri engellemiyordu.

hosts joker desteklemez; genislet() yalniz IKI etiketli alanlar (ornek.com) icin www./m./mobile. uretiyordu. Cok parcali
uzantilarda (ornek.com.tr, ornek.co.uk) kok alan uc etiketli oldugu icin www. hic yazilmiyordu. "www.ornek.com.tr"
yazilinca da tek-girdi yolu www.'yi atip ornek.com.tr sakliyordu -> yine www. engellenmiyordu.
"""
import pytest

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import model as md

TAM = ["ornek.com.tr", "www.ornek.com.tr", "m.ornek.com.tr", "mobile.ornek.com.tr"]


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


@pytest.mark.parametrize("girdi", ["ornek.com.tr", "www.ornek.com.tr", "WWW.Ornek.COM.TR", "ornek.com.tr.",
                                   "https://www.ornek.com.tr/giris?x=1", ".ornek.com.tr", "Ornek.Com.Tr:443"])
def test_cok_parcali_uzanti_tum_varyantlar_engellenir(girdi):
    assert set(al.genislet([girdi])) == set(TAM)


@pytest.mark.parametrize("kok", ["ornek.co.uk", "ornek.gen.tr", "ornek.k12.tr", "ornek.co.jp", "ornek.com.au",
                                 "ornek.org.tr", "ornek.edu.tr", "ornek.bel.tr"])
def test_diger_cok_parcali_uzantilar(kok):
    g = al.genislet([kok])
    assert {kok, "www." + kok, "m." + kok, "mobile." + kok} <= set(g)


def test_alt_alanlar_ve_eski_davranis_korunur():
    assert al.genislet(["music.youtube.com"]) == ["music.youtube.com"]          # alt alan: genisletilmez
    assert al.genislet(["a.ornek.com.tr"]) == ["a.ornek.com.tr"]
    assert al.genislet(["youtube.com"])[:4] == ["youtube.com", "www.youtube.com", "m.youtube.com", "mobile.youtube.com"]
    assert set(al.genislet(["web.de"])) >= {"web.de", "www.web.de"}             # web.de bir site, uzanti degil
    assert al.genislet(["t.co"])[:2] == ["t.co", "www.t.co"]


@pytest.mark.parametrize("uzanti", ["com.tr", "co.uk", "www.com.tr"])
def test_yalniz_uzanti_site_sayilmaz(uzanti):
    if uzanti.startswith("www."):
        assert al.genislet([uzanti]) == [uzanti]                                # m.com.tr gibi uydurma uretmez
    else:
        ok, mesaj = al.alan_adi_dogrula(uzanti)
        assert ok is False and "uzant" in mesaj
        assert al.genislet([uzanti]) == []


def test_kok_alan():
    assert al.kok_alan("www.ornek.com.tr") == "ornek.com.tr"
    assert al.kok_alan("a.b.youtube.com") == "youtube.com"
    assert al.kok_alan("ornek.co.uk") == "ornek.co.uk"
    assert al.kok_alan("com.tr") is None


def test_listeye_eklenen_site_bilgisayarda_www_ile_engellenir():
    liste = md.SiteListesi(Ayar())
    ok, _ = liste.ekle("", "ornek.com.tr", al.HEDEF_PC)
    assert ok
    assert set(TAM) <= set(liste.pc_alanlari())
