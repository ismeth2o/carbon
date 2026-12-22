"""Turkce metin karsilastirma anahtarlari. Python'un lower()/casefold() islevleri "İ" ile "i"yi, "I" ile "ı"yi esit
saymaz; "FİZİK" ile "Fizik" ayri ders, "İhtiyaç" ile "ihtiyaç" ayri arama olurdu."""
import unicodedata

_ARAMA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def arama_anahtari(metin):
    """Arama icin: buyuk/kucuk harf + aksan duyarsiz. Uzunluk korunur (bulunan yer ozgun metinde vurgulanabilir)."""
    return str(metin or "").replace("İ", "i").replace("I", "ı").lower().translate(_ARAMA)


def ad_anahtari(ad):
    """Ayni ad mi: bosluk, buyuk/kucuk harf ve i/ı farki gozetilmez; diger harfler (ş/s, ö/o) ayri kalir."""
    m = " ".join(unicodedata.normalize("NFC", str(ad or "")).split())
    return m.replace("İ", "i").replace("ı", "i").casefold().replace("i\u0307", "i")      # "İ".lower() = i + nokta
