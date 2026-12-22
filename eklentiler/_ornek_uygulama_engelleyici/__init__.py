"""ORNEK ISKELET - islevsiz. Yuksek (siki) seviyede, gun_tamamlandi olana kadar bir kisitlama saglayicisi olarak kaydolur.

GERCEK ENGELLEME KODU YOKTUR: hicbir sureci izlemez, listelemez, kapatmaz; ag erisimi yoktur; dis paket import etmez.
Gercek bir engelleyici icin isletim sistemi erisimi / ek paket gerekir -> kullanici onayi + guvenlik incelemesi sart.
"""
from core.kilit_saglayicilari import KisitlamaSaglayici

EKLENTI = {
    "ad": "Örnek uygulama engelleyici",
    "surum": "0.1",
    "aciklama": "İskelet: Yüksek seviyede hedef tamamlanana kadar kısıtlama sağlayıcısı olarak kaydolur. "
                "Hiçbir uygulamayı engellemez.",
    "izinler": ["surec_izleme"],
}


class OrnekEngelleyici(KisitlamaSaglayici):
    """Yalniz durum tutar. Gercek uygulamada etkinlestir() engellenecek uygulama listesini devreye alirdi."""
    ad = "ornek_uygulama_engelleyici"
    seviyeler = ("siki",)                     # yalniz Yuksek seviyede

    def __init__(self, ayarlar=None):
        super().__init__()
        self.ayarlar = ayarlar
        self.gecmis = []                      # (islem, neden) - yalniz bellekte

    def engellenecekler(self):
        """Ileride ayarlardan okunacak uygulama listesi (su an yalniz okunur, kullanilmaz)."""
        v = self.ayarlar.get("liste", []) if self.ayarlar is not None else []
        return list(v or [])

    def etkinlestir(self, neden):
        super().etkinlestir(neden)
        self.gecmis.append(("etkinlestir", neden))

    def devre_disi_birak(self):
        super().devre_disi_birak()
        self.gecmis.append(("devre_disi_birak", None))


def kur(baglam):
    saglayici = OrnekEngelleyici(baglam.ayarlar)
    baglam.kilit_saglayici_kaydet(saglayici)
    baglam.servis_kaydet("ornek_uygulama_engelleyici", saglayici)
