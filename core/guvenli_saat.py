"""PC "iki saat" katmani: duvar saati + surec basindan monotonik tahmin. Qt'siz.

Sorun: saatli engel ve gevsetme kurali yalniz duvar saatine (time.time) bakiyordu; Windows saatini geri ya da ileri
almak pencereyi bitirebiliyor, bekleyen azaltmayi one cekebiliyordu.

Model
- Surec basinda (duvar0, mono0) alinir. tahmin = duvar0 + (monotonik - mono0): saat elle degistirilse de kaymaz.
- erken = min(duvar, tahmin), gec = max(duvar, tahmin). Karar sikidan yana verilir: saatli engel iki saatten BIRI
  pencere icindeyse surer; gevsetme ani `gec`ten (ve kalici yuksek sudan) hesaplanir; budama `erken` ile yapilir.
- Duvar tahminden geride (geri alma): taban korunur. Uyku bunu yapamaz (monotonik gercek gecen sureden fazla saymaz),
  bu yuzden yalniz bu yonde `geri_alindi` isareti konur (yanlis alarm yok).
- Duvar tahminden ileride: Windows'ta time.monotonic uykuyu da sayar, ileri fark elle ileri almadir. Monotonigin uykuyu
  saymadigi platformlarda uyku da ileri fark uretir; bu yuzden ileri fark ALARM URETMEZ ve ILERI_KABUL_SN boyunca
  surerse taban duvara cekilir (en kotu durumda sikidan yana hata: pencere en cok bu kadar uzar).
- Kucuk farklar (UYUSMA_SN icinde) tabana islenir ki NTP duzeltmeleri / saat kaymasi birikip yanlis alarm uretmesin;
  ama ILERI yondeki duzeltmelerin TOPLAMI kok tabana (surec basi ya da son ILERI_KABUL) gore sinirlidir:
  en fazla KAYMA_SABIT_SN + KAYMA_ORANI * gecen monotonik sure (dogal saat kaymasi payi). Boylece okumalar arasinda
  saati azar azar (ornegin her okumada 100 sn) ileri almak `erken`/`tahmin`i tasiyamaz: esigi asan
  ileri fark ILERI_KABUL_SN kuralina kalir.
- Yeniden baslatma + saat degisikligi bu katmanin disinda kalir; geri almaya karsi takvim servisinin kalici "yuksek
  su" degeri (database/ekler/guvenli_saat.py) korur.
"""
import threading
import time
from dataclasses import dataclass

UYUSMA_SN = 120                  # bu kadarlik fark "ayni saat" sayilir (yardimci sira toleransiyla ayni)
ILERI_KABUL_SN = 6 * 3600        # ileri fark bu kadar (monotonik) surerse duvar saati kabul edilir
KAYMA_SABIT_SN = 2.0             # ileri yondeki kucuk duzeltmelerin toplam payi: sabit kisim
KAYMA_ORANI = 1e-4               # ... arti gecen monotonik surenin bu orani (100 ppm; gercek saat kaymasi bunun altinda)


@dataclass(frozen=True)
class Okuma:
    duvar: float
    tahmin: float

    @property
    def erken(self):
        return min(self.duvar, self.tahmin)

    @property
    def gec(self):
        return max(self.duvar, self.tahmin)

    @property
    def sapma(self):
        """duvar - tahmin (sn). Eksi: saat geri alinmis; arti: ileri alinmis (ya da uyku)."""
        return self.duvar - self.tahmin

    def tutarli(self):
        return abs(self.sapma) <= UYUSMA_SN


class IkiSaat:
    """duvar: () -> epoch sn; monoton: () -> sn (yalniz farki anlamli). Testlerde ikisi de sahte verilir."""

    def __init__(self, duvar=time.time, monoton=time.monotonic):
        self._duvar = duvar
        self._monoton = monoton
        self._kilit = threading.Lock()
        self._duvar0 = float(duvar())
        self._mono0 = float(monoton())
        self._kok = (self._duvar0, self._mono0)   # ileri duzeltme payinin olculdugu taban (surec basi / ILERI_KABUL)
        self._ileri_ilk = None          # ileri farkin ilk goruldugu monotonik an
        self.geri_alindi = False        # bu surecte saat en az bir kez geri alindi (UYUSMA_SN'den fazla)
        self.en_buyuk_geri_sn = 0.0

    def _tabanla(self, d, m):
        self._duvar0, self._mono0 = d, m
        self._ileri_ilk = None

    def _ileri_pay_kaldi(self, d, m):
        """Taban (d, m)'ye cekilirse kok tabana gore toplam ileri duzeltme izinli payin icinde kalir mi?"""
        kd, km = self._kok
        toplam = d - (kd + (m - km))
        return toplam <= KAYMA_SABIT_SN + KAYMA_ORANI * max(0.0, m - km)

    def oku(self):
        with self._kilit:
            d = float(self._duvar())
            m = float(self._monoton())
            t = self._duvar0 + (m - self._mono0)
            sapma = d - t
            if 0 <= sapma <= UYUSMA_SN and self._ileri_pay_kaldi(d, m):
                self._tabanla(d, m)                      # kucuk ileri kayma: toplam pay icinde
                t = d
            elif sapma > 0:
                if self._ileri_ilk is None:
                    self._ileri_ilk = m
                elif m - self._ileri_ilk >= ILERI_KABUL_SN:
                    self._tabanla(d, m)
                    self._kok = (d, m)                   # kabul edilen duvar yeni kok
                    t = d
            else:
                self._ileri_ilk = None
                if sapma < -UYUSMA_SN:
                    self.geri_alindi = True
                    self.en_buyuk_geri_sn = max(self.en_buyuk_geri_sn, -sapma)
            return Okuma(d, t)

    def erken(self):
        return self.oku().erken

    def gec(self):
        return self.oku().gec


class TekSaat:
    """Ayni arayuz, tek saat (sahte saatli testler ve monotonigi olmayan kaynaklar): tahmin = duvar."""

    geri_alindi = False
    en_buyuk_geri_sn = 0.0

    def __init__(self, duvar):
        self._duvar = duvar

    def oku(self):
        d = float(self._duvar())
        return Okuma(d, d)

    def erken(self):
        return self.oku().erken

    def gec(self):
        return self.oku().gec


_varsayilan = None
_varsayilan_kilit = threading.Lock()


def varsayilan():
    """Surec geneli gercek saat (time.time + time.monotonic). Ilk cagrida taban alinir."""
    global _varsayilan
    with _varsayilan_kilit:
        if _varsayilan is None:
            _varsayilan = IkiSaat()
        return _varsayilan
