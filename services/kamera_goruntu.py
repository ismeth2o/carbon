"""Kamera goruntu bekcisi (Qt'siz): kamera sureci calisiyor ama kare gelmiyorsa kullaniciya soylenir.

ui/pages/camera_page.py her yoklamada paylasilan bellekteki son kare sirasini (KareOkuyucu.son_sira) ve alt surecin
evresini (kare_paylasim: BASLIYOR / CALISIYOR / BITTI) verir; bekci yalniz DURUM DEGISINCE bir kod dondurur:
- "goruntu_yok": modeller yuklendi (CALISIYOR) ama CALISIYOR_ILK_KARE_SN icinde hic kare yok, ya da baslatmadan bu
  yana ILK_KARE_SN gecti ve hala kare yok (kamera baska uygulamada acik, kapagi kapali, surucu takildi...).
- "kesildi": kareler geliyordu, KESINTI_SN boyunca yeni kare yok.
- "duzeldi": uyaridan sonra yeniden kare geldi.
Sure monotonik saatle olculur (duvar saati degisse de yanlis uyari yok).
"""
import time

BASLIYOR, CALISIYOR, BITTI = 0, 1, 2      # takipkamera/kare_paylasim.py ile ayni

ILK_KARE_SN = 90.0              # baslatmadan bu yana (buyuk YOLO modeli CPU'da yavas yuklenebilir)
CALISIYOR_ILK_KARE_SN = 15.0    # alt surec "calisiyor" dedikten sonra ilk kare icin
KESINTI_SN = 10.0               # kareler geliyorken yeni kare gelmeyen sure

METINLER = {
    "goruntu_yok": ("Kameradan görüntü gelmiyor. Kamera başka bir uygulamada açık ya da kapağı kapalı olabilir; "
                    "kamerayı seçip Durdur ve Başlat ile yeniden deneyebilirsin."),
    "kesildi": ("Kamera görüntüsü kesildi. Bağlantıyı kontrol edip Durdur ve Başlat ile yeniden "
                "deneyebilirsin."),
    "duzeldi": "Kamera görüntüsü yeniden geliyor.",
    "kod_goruntu_yok": "Kameradan görüntü alınamadı, kamera süreci durdu.",
    "kendiliginden": "Kamera süreci kendiliğinden kapandı. Yeniden başlatabilirsin.",
}


class GoruntuBekcisi:
    def __init__(self, saat=time.monotonic):
        self._saat = saat
        self.baslat()

    def baslat(self):
        self._t0 = self._saat()
        self._calisiyor_an = None
        self._son_sira = 0
        self._son_degisim = None
        self.uyari = None             # suren uyari kodu ("goruntu_yok" | "kesildi") | None

    def denetle(self, sira, evre):
        """-> yeni durum kodu ("goruntu_yok" | "kesildi" | "duzeldi") | None (degisiklik yok)."""
        t = self._saat()
        if evre == CALISIYOR and self._calisiyor_an is None:
            self._calisiyor_an = t
        sira = int(sira or 0)
        if sira and sira != self._son_sira:
            self._son_sira = sira
            self._son_degisim = t
            if self.uyari is not None:
                self.uyari = None
                return "duzeldi"
            return None
        if self.uyari is not None or evre == BITTI:
            return None
        if self._son_degisim is None:
            gec_calisiyor = self._calisiyor_an is not None and t - self._calisiyor_an >= CALISIYOR_ILK_KARE_SN
            if gec_calisiyor or t - self._t0 >= ILK_KARE_SN:
                self.uyari = "goruntu_yok"
                return self.uyari
            return None
        if t - self._son_degisim >= KESINTI_SN:
            self.uyari = "kesildi"
            return self.uyari
        return None


def bitis_metni(kod, goruntu_yok_kodu=4):
    """Alt surec beklenmedik bitince durum satirinin basina eklenecek aciklama | None."""
    if kod == goruntu_yok_kodu:
        return METINLER["kod_goruntu_yok"]
    if not kod:
        return METINLER["kendiliginden"]
    return None
