"""Kisitlama saglayicilari (P10): mola kilidine/hedefe bagli dis kisitlamalar icin arayuz (Qt'siz).

Bir saglayici (or. ileride "Yuksek seviyede bazi uygulamalari engelle") su uc metodu uygular:
    etkinlestir(neden: str)   kisitlamayi baslat (tekrar cagrilabilir; saglayici idempotent olmali)
    devre_disi_birak()         kisitlamayi kaldir
    durum() -> {"etkin": bool, "neden": str | None}
Istege bagli `seviyeler`: None (her seviye) ya da ("siki",) gibi demet - yalniz bu seviyelerde etkinlestirilir.

Cekirdek (KilitKoordinatoru) saglayicilari olay yoluna gore cagirir:
    kilit_degisti{kilitli: True}  -> seviyesi uyan saglayicilar etkinlestir(sebep), uymayanlar devre_disi_birak()
    kilit_degisti{kilitli: False} -> hepsi devre_disi_birak()
    gun_tamamlandi                -> Orta/Dusuk seviyede hepsi devre_disi_birak(); YUKSEK ("siki") seviyede birakmaz:
                                     birakma karari kilit durumuna baglidir (kilit_degisti kilitli=False gelince)
Saglayici hatasi yalitilir (diger saglayicilar ve uygulama etkilenmez), print + logging ile yazilir ve `hatalar`'a girer
(en son HATA_UST_SINIR kayit tutulur).
Bu modulde gercek engelleme kodu YOKTUR; KayitTutanSaglayici yalniz cagrilari kaydeder.
"""
import logging
import traceback

from core import olay_yolu as oy

_log = logging.getLogger("derstakip.kilit")
HATA_UST_SINIR = 50
YUKSEK = "siki"


class KisitlamaSaglayici:
    """Arayuz + varsayilan (hicbir sey yapmayan) davranis."""
    ad = "isimsiz"
    seviyeler = None

    def __init__(self):
        self._etkin = False
        self._neden = None

    def etkinlestir(self, neden):
        self._etkin, self._neden = True, neden

    def devre_disi_birak(self):
        self._etkin, self._neden = False, None

    def durum(self):
        return {"etkin": self._etkin, "neden": self._neden}


class KayitTutanSaglayici(KisitlamaSaglayici):
    """Ornek/test saglayicisi: hicbir seyi engellemez, yalniz cagrilari `kayitlar`'a yazar."""
    ad = "kayit_tutan"

    def __init__(self, seviyeler=None):
        super().__init__()
        self.seviyeler = seviyeler
        self.kayitlar = []

    def etkinlestir(self, neden):
        super().etkinlestir(neden)
        self.kayitlar.append(("etkinlestir", neden))

    def devre_disi_birak(self):
        super().devre_disi_birak()
        self.kayitlar.append(("devre_disi_birak", None))


SAGLAYICILAR = []


def saglayici_kaydet(saglayici, sahip=None):
    """Ayni nesne iki kez eklenmez. sahip: eklenti adi (hata raporu icin)."""
    if not all(hasattr(saglayici, m) for m in ("etkinlestir", "devre_disi_birak", "durum")):
        raise TypeError("kısıtlama sağlayıcısı etkinlestir/devre_disi_birak/durum metotlarını uygulamalı")
    if not any(s is saglayici for s in SAGLAYICILAR):
        if sahip is not None and getattr(saglayici, "_sahip", None) is None:
            try:
                saglayici._sahip = sahip
            except Exception:
                pass
        SAGLAYICILAR.append(saglayici)
    return saglayici


def saglayici_kaldir(saglayici):
    SAGLAYICILAR[:] = [s for s in SAGLAYICILAR if s is not saglayici]


def saglayicilar():
    return list(SAGLAYICILAR)


class KilitKoordinatoru:
    def __init__(self, yol=None, liste=saglayicilar):
        self.yol = yol or oy.varsayilan()
        self._liste = liste
        self._etkin = {}                 # id(saglayici) -> True (son cagri etkinlestir idiyse)
        self.hatalar = []
        self._bagli = False
        self._seviye = None              # son kilit_degisti seviyesi (gun_tamamlandi karari icin)

    def bagla(self):
        if not self._bagli:
            self.yol.abone_ol(oy.KILIT_DEGISTI, self._kilit_degisti, sahip="kilit_koordinatoru")
            self.yol.abone_ol(oy.GUN_TAMAMLANDI, self._gun_tamamlandi, sahip="kilit_koordinatoru")
            self._bagli = True
        return self

    def kes(self):
        self.yol.abonelikten_cik(oy.KILIT_DEGISTI, self._kilit_degisti)
        self.yol.abonelikten_cik(oy.GUN_TAMAMLANDI, self._gun_tamamlandi)
        self._bagli = False

    def _cagir(self, s, metot, *arg):
        try:
            getattr(s, metot)(*arg)
            return True
        except Exception as e:                   # noqa: BLE001
            kayit = {"saglayici": getattr(s, "ad", type(s).__name__), "sahip": getattr(s, "_sahip", None),
                     "metot": metot, "hata": f"{type(e).__name__}: {e}", "iz": traceback.format_exc()}
            self.hatalar.append(kayit)
            del self.hatalar[:-HATA_UST_SINIR]
            _log.error("[Kilit] sağlayıcı hatası (%s.%s): %s", kayit["saglayici"], metot, kayit["hata"])
            _log.error("kisitlama saglayicisi hatasi: %s.%s\n%s", kayit["saglayici"], metot, kayit["iz"])
            return False

    def _etkinlestir(self, s, neden):
        if self._etkin.get(id(s)):
            return
        if self._cagir(s, "etkinlestir", neden):
            self._etkin[id(s)] = True

    def _birak(self, s):
        if self._etkin.get(id(s)) is False:
            return
        if self._cagir(s, "devre_disi_birak"):
            self._etkin[id(s)] = False

    def _kilit_degisti(self, yuk):
        self._seviye = yuk.get("seviye")
        for s in self._liste():
            sev = getattr(s, "seviyeler", None)
            if yuk.get("kilitli") and (sev is None or yuk.get("seviye") in sev):
                self._etkinlestir(s, yuk.get("sebep") or "Bugünkü hedef henüz bitmedi.")
            else:
                self._birak(s)

    def _gun_tamamlandi(self, yuk):
        if self._seviye == YUKSEK:                # Yuksek: bugunku toplam hedef kilidi her zaman bitirmez (ders bazli)
            return
        for s in self._liste():
            self._birak(s)
