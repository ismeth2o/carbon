"""PC site engeli "uygulanamadi" izi (guvenlik G15 K05; Qt'siz).

Engel gerekliyken yardimci istegi reddediyor, yanit vermiyor, hata bildiriyor ya da istek dosyasi yazilamiyorsa
(or. istek.json salt okunur yapildi ya da acik tutuluyor) engel o sure PC'de uygulanmaz ve eskiden iz kalmazdi.
Iki ardisik yenilemede (motor.YENILEME_SN, ~1 dk) boyleyse bir aralik acilir; yardimci yeniden TAMAM dediginde ya da
engel bitince ya da uygulama kapaninca kapanir. Yardimci hic kurulu degilse iz yok (kart zaten "kurulu degil" der).
Kayitlar eklenti ayarinda (AYAR_ANAHTARI), en cok EN_FAZLA aralik. Metin notr; suclama yok.
"""
import time
from datetime import datetime, timedelta, timezone

from . import istemci as ist

AYAR_ANAHTARI = "uygulanamadi"
EN_FAZLA = 20
ARDISIK_ESIK = 2
GOSTERIM_SN = 24 * 3600                       # kapanmis aralik kartta bu kadar sure gosterilir
_SORUNLU = (ist.REDDETTI, ist.YANIT_YOK, ist.HATA)
_TZ = timezone(timedelta(hours=3))


class UygulamaIzi:
    """ayarlar: get/set (eklenti ayarlari) | None. saat: () -> epoch sn."""

    def __init__(self, ayarlar, saat=time.time):
        self.ayarlar = ayarlar
        self.saat = saat
        self._ardisik = 0
        self._ilk_sorun = None

    # ---- ayar
    def kayitlar(self):
        try:
            v = self.ayarlar.get(AYAR_ANAHTARI, []) if self.ayarlar is not None else []
        except Exception:                            # noqa: BLE001
            return []
        if not isinstance(v, list):
            return []
        return [k for k in v if isinstance(k, dict) and isinstance(k.get("bas"), int)
                and (k.get("bit") is None or isinstance(k.get("bit"), int))]

    def _yaz(self, liste):
        try:
            if self.ayarlar is not None:
                self.ayarlar.set(AYAR_ANAHTARI, liste[-EN_FAZLA:])
        except Exception:                            # noqa: BLE001
            pass

    def acik_kayit(self):
        liste = self.kayitlar()
        return liste[-1] if liste and liste[-1].get("bit") is None else None

    def _kapat(self, simdi):
        liste = self.kayitlar()
        if liste and liste[-1].get("bit") is None:
            liste[-1]["bit"] = int(simdi)
            self._yaz(liste)
            return True
        return False

    def kapanis(self):
        """Uygulama kapanirken: acik aralik burada biter (sonraki acilista gece boyu surmus gibi gorunmesin)."""
        self._ardisik, self._ilk_sorun = 0, None
        return self._kapat(int(self.saat()))

    # ---- gozlem
    def gozlemle(self, gerekli, kod, gonderildi):
        """Her yenilemede. gerekli: engel gerekli mi; kod: yeni istek gonderilmeden ONCEKI yardimci_durumu kodu (bir
        onceki istegin sonucu) | None; gonderildi: yeni istek yazildi mi (bool | None). Donus: kayit degisti mi."""
        simdi = int(self.saat())
        if not gerekli or kod == ist.KURULU_DEGIL:
            self._ardisik, self._ilk_sorun = 0, None
            return self._kapat(simdi)
        sorun = kod in _SORUNLU or gonderildi is False
        if sorun:
            self._ardisik += 1
            if self._ilk_sorun is None:
                self._ilk_sorun = simdi
            if self._ardisik >= ARDISIK_ESIK and self.acik_kayit() is None:
                self._yaz(self.kayitlar() + [{"bas": int(self._ilk_sorun), "bit": None}])
                return True
            return False
        if kod == ist.TAMAM and gonderildi:
            self._ardisik, self._ilk_sorun = 0, None
            return self._kapat(simdi)
        return False                                 # bekleniyor / bilinmiyor: durum degismez


def _saat(an):
    return datetime.fromtimestamp(int(an), _TZ)


def kart_metni(kayit_listesi, simdi=None):
    """Son aralik icin tek notr satir ('' = gosterme). Acik: "PC site engeli 14:05 itibarıyla uygulanamıyor."
    Kapali (son 24 sa): "PC site engeli 14:05–14:40 arası uygulanamadı." (baska gunse "dün · " / "12 Ara · " oneki)."""
    if not kayit_listesi:
        return ""
    simdi = int(time.time()) if simdi is None else int(simdi)
    k = kayit_listesi[-1]
    try:
        bas = _saat(k["bas"])
        bugun = _saat(simdi).date()
        if k.get("bit") is None:
            return f"PC site engeli {bas:%H:%M} itibarıyla uygulanamıyor."
        if simdi - int(k["bit"]) > GOSTERIM_SN:
            return ""
        bit = _saat(k["bit"])
        on = "" if bas.date() == bugun else ("dün · " if bas.date() == bugun - timedelta(days=1)
                                             else f"{bas.day}.{bas.month:02d} · ")
        aralik = f"{bas:%H:%M}–{bit:%H:%M}" if bit.date() == bas.date() else f"{bas:%H:%M}–{bit.day}.{bit.month:02d} {bit:%H:%M}"
        return f"{on}PC site engeli {aralik} arası uygulanamadı."
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return ""
