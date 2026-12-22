"""Ayarlar sayfasi kategorileri ve bolum -> kategori esleme tablosu.

Kategori bilgisi eklenti sistemine degil, bu tabloya konur (core/eklenti_yukleyici.py degismez). Eklenti bolumlerinin
anahtari "<eklenti_kimligi>.<anahtar>" bicimindedir; once tam anahtar, sonra eklenti kimligi aranir. Tabloda olmayan her
bolum "Eklentiler" kategorisine duser: hicbir ayar kaybolmaz.

cekirdek=True: degisiklikler alt cubuktaki tek "Kaydet" ile yazilir. cekirdek=False: bolumler aninda uygulanir, Kaydet
cubugu gosterilmez. ayrac_once=True: kategori sutununda bu kategoriden once ince bir ayrac cizilir.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class AyarKategorisi:
    kimlik: str
    ad: str
    cekirdek: bool = True
    ayrac_once: bool = False


KATEGORILER = (
    AyarKategorisi("genel", "Genel"),
    AyarKategorisi("hedef", "Hedef"),
    AyarKategorisi("oturum", "Oturum ve mola"),
    AyarKategorisi("gun", "Gün ve hatırlatma"),
    AyarKategorisi("sinav", "Sınav ve seriler"),
    AyarKategorisi("odak", "Odak koruması", cekirdek=False, ayrac_once=True),
    AyarKategorisi("koc", "Koç", cekirdek=False),
    AyarKategorisi("eklentiler", "Eklentiler", cekirdek=False),
)
VARSAYILAN = "genel"
BILINMEYEN = "eklentiler"

# Tam bolum anahtari -> kategori kimligi (ui/p9_ayarlari, baslangic, seri, eklenti_ayarlari kayitlari)
BOLUM_KATEGORI = {
    "baslangic": "genel",
    "uygulama": "genel",
    "hedef": "hedef",
    "oturum": "oturum",
    "mola_asim": "oturum",
    "kamera": "oturum",
    "gun": "gun",
    "yatis": "gun",
    "gunluk": "gun",
    "sinav": "sinav",
    "seriler": "sinav",
    "eklentiler": "eklentiler",
}

# Eklenti kimligi ("<kimlik>.<anahtar>" onekinden) -> kategori kimligi
EKLENTI_KATEGORI = {
    "site_engeli": "odak",
    "telefon_esitleme": "odak",
    "oyun_engelleyici": "odak",
    "koc": "koc",
}

# Kategori icinde gosterim onceligi (kucuk once); tabloda olmayan bolum kayit sirasini (sira) korur, bunlardan sonra gelir
KATEGORI_ICI_ONCELIK = {"site_engeli.ayarlar": 0, "oyun_engelleyici.ayarlar": 1, "oturum": 0}

# Ayarlar sayfasinin kendi (bolum kaydi olmayan) satirlari
CEKIRDEK_SATIR_KATEGORI = {"tema": "genel", "gunluk_hedef": "hedef"}

_KIMLIKLER = {k.kimlik: k for k in KATEGORILER}
_ADLAR = {k.ad.casefold(): k for k in KATEGORILER}


def kategori_bul(bolum_anahtari):
    """Bolum anahtarinin kategori kimligi; tanimsizsa "eklentiler"."""
    anahtar = str(bolum_anahtari or "")
    if anahtar in BOLUM_KATEGORI:
        return BOLUM_KATEGORI[anahtar]
    onek = anahtar.split(".", 1)[0] if "." in anahtar else ""
    return EKLENTI_KATEGORI.get(onek, BILINMEYEN)


def kategori(ad_ya_da_kimlik):
    """Kimlik ("odak") ya da gorunen ad ("Odak koruması", buyuk/kucuk harf duyarsiz) -> AyarKategorisi | None."""
    metin = str(ad_ya_da_kimlik or "").strip()
    return _KIMLIKLER.get(metin) or _ADLAR.get(metin.casefold())
