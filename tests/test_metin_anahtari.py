"""Türkçe büyük/küçük harf: ders adı eşleşmesi ve arama (İ/i, I/ı)."""
import pytest

from core.metin_anahtari import ad_anahtari, arama_anahtari


@pytest.mark.parametrize("a, b", [("İngilizce", "ingilizce"), ("İNGİLİZCE", "ingilizce"), ("FİZİK", "Fizik"),
                                  ("FIZIK", "Fizik"), ("  Türk  Dili ", "türk dili"), ("I\u0307ngilizce", "ingilizce"),
                                  ("İngilizce".lower(), "İngilizce")])
def test_ayni_ders_adi(a, b):
    assert ad_anahtari(a) == ad_anahtari(b)


def test_farkli_harfler_ayri_ders_kalir():
    assert ad_anahtari("Şiir") != ad_anahtari("Siir") and ad_anahtari("Fizik 1") != ad_anahtari("Fizik 2")
    assert ad_anahtari("Fizik²") != ad_anahtari("Fizik2")


@pytest.mark.parametrize("metin, aranan", [("İhtiyaç molası", "ihtiyaç"), ("Hatırlatmalar", "HATIRLAT"),
                                           ("Isı haritası", "ısı"), ("Günlük hedef", "gunluk")])
def test_arama_buyuk_kucuk_harf_ayirmaz_ve_uzunluk_korunur(metin, aranan):
    assert arama_anahtari(aranan) in arama_anahtari(metin)
    assert len(arama_anahtari(metin)) == len(metin)
