"""Oturum makinesinin ZAMAN TABANI (Qt'siz): simdi(), saat geri alma duzeltmesi, monotonikle sinirli calisma senkronu,
mola kalan / asim saniyeleri.

Tek zaman tabani: makinenin tum zamanlari simdi() = duvar saati + kaydirma (testlerin sanal zamani + saat geri alma
duzeltmesi) epoch saniyesidir. Bu deger servislere (WorkService) giderken duvar saatinden ileride olabilir; servis tarafi
her damgayi kendi siniriyla dogrular (WorkService.duraklat_at: olay baslangici ile olayin guvenilir simdisi arasi).

ZamanTabani bir karisimdir: alanlari (_saat, _monoton, _tik_toplam, _geri_duzeltme, _son_senkron ...) OturumMakinesi
__init__'i kurar; _calisiyor() ve durum orada tanimlidir.
"""
import math
import time
from datetime import datetime, timezone

from core.oturum_durumu import SAAT_GERI_TOLERANS_SN, _TOLERANS


def _yerel_saat():
    """Varsayilan makine saati: +03 (core.gun.TR; OS dilimine bagli degil)."""
    from core.gun import TR
    return datetime.now(timezone.utc).astimezone(TR)


def uygulama_monotonu(clock):
    """Uygulama saati (services.clock) gercekse time.monotonic(), sahteyse (testler) None: geri alma denetimi kapali."""
    if clock is not None and getattr(clock, "_fake", True) is not None:
        return None
    return time.monotonic()


class ZamanTabani:
    def simdi(self):
        return self._saat().timestamp() + self.kaydirma

    @property
    def kaydirma(self):
        """simdi()'ye eklenen toplam: testlerin sanal zamani (tik) + saat geri alma duzeltmesi (+ testlerin dogrudan
        ekledigi duvar sicramasi). Uygulama kodu yazmaz; saat geri alma yalniz _geri_duzeltme'yi degistirir."""
        return self._tik_toplam + self._geri_duzeltme + self._test_sicramasi

    @kaydirma.setter
    def kaydirma(self, deger):
        """Testler icin: dogrudan 'duvar saati sicradi' (monotonik ilerlemez) benzetimi."""
        self._test_sicramasi = float(deger) - self._tik_toplam - self._geri_duzeltme

    def _saat_denetle(self):
        """Duvar saati son gozlemden bu yana monotonikten belirgin az ilerlediyse (geri alindi) farki duzeltmeye ekler.
        Belirgin fazla ilerlediyse once onceki geri duzeltme geri alinir; kalan ileri fark (uyku ya da ileri alma)
        eskisi gibi askiya alma kuralina birakilir."""
        try:
            m = self._monoton() if self._monoton is not None else None
        except Exception:                            # noqa: BLE001
            m = None
        w = self._saat().timestamp()
        if m is None:
            self._son_gozlem = None
            return
        if self._son_gozlem is not None:
            dw = w - self._son_gozlem[0]
            dm = m - self._son_gozlem[1]
            if dw < dm - SAAT_GERI_TOLERANS_SN:
                fark = dm - dw
                self._geri_duzeltme += fark
                self.saat_geri_alindi += 1
                if self._son_yenileme is not None:     # askiya alma boslugu duzeltilmis saatle olculsun
                    self._son_yenileme -= fark
            elif dw > dm + SAAT_GERI_TOLERANS_SN and self._geri_duzeltme > 0:
                geri_ver = min(dw - dm, self._geri_duzeltme)
                self._geri_duzeltme -= geri_ver
                if self._son_yenileme is not None:     # geri verilen kisim uyku sayilmasin
                    self._son_yenileme += geri_ver
        self._son_gozlem = (w, m)

    def kalan_sn(self):
        """Mola/ihtiyac molasi kalan saniye (yukari yuvarlanir; mod disinda 0)."""
        d = self.durum
        if not (d.mola_modu or d.ihtiyac_modu) or d.bitis_ts is None:
            return 0
        kalan = max(0, math.ceil(d.bitis_ts - self.simdi() - _TOLERANS))
        if d.planlanan_sn and d.planlanan_sn > 0:
            kalan = min(kalan, int(d.planlanan_sn))     # saat geri alinsa da planlanandan (dusulenden) fazla olmaz
        return kalan

    def kalan_ayarla(self, sn):
        self.durum.bitis_ts = self.simdi() + sn

    def asim_sn(self):
        """Mola bittikten sonra gecen saniye (asagi yuvarlanir; asim yoksa 0)."""
        d = self.durum
        if not d.asim_aktif or d.bitis_ts is None:
            return 0
        return max(0, math.floor(self.simdi() - d.bitis_ts + _TOLERANS))

    def asim_ayarla(self, sn):
        self.durum.bitis_ts = self.simdi() - sn
        self.durum.asim_anahtar_ts = None
        if sn > 0:
            self.durum.asim_aktif = True

    def _ham_monoton(self):
        try:
            return self._monoton() if self._monoton is not None else None
        except Exception:                            # noqa: BLE001
            return None

    def _senkron_monotonu(self):
        """Senkron icin monotonik an (+tik kaydirmasi) | None (monoton yok/okunamadi)."""
        m = self._ham_monoton()
        return None if m is None else m + self._tik_toplam

    def gecen_ayarla(self, sn):
        self.durum.gecen_sn = sn
        self._son_senkron = self.simdi()
        self._son_senkron_m = self._senkron_monotonu()

    def _calisma_senkron(self, t=None):
        """Son senkrondan bu yana calisilan gercek zamani biriktirir (her olay/yenileme basinda)."""
        t = self.simdi() if t is None else t
        m = self._senkron_monotonu()
        if self._son_senkron is not None and self._calisiyor():
            artis = max(0.0, t - self._son_senkron)
            if m is not None and self._son_senkron_m is not None:
                # Duvar saati her saniye ileri alinsa da (esik altinda) artis gercek gecen sureyi asmaz.
                # Pay yok: tik basina pay birikerek sayaci yine sisirir.
                artis = min(artis, max(0.0, m - self._son_senkron_m))
            self.durum.gecen_sn += artis
            self._parca_sn += artis
        elif not self._calisiyor():
            self._parca_sn = 0.0
        self._son_senkron = t
        self._son_senkron_m = m
