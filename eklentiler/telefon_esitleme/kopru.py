"""Telefon esitleme: sunucu is parcaciklarindan ana is parcacigina kopru ve diger eklentilere acilan dar arayuz."""
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal

from .denetleyici_sabitler import KOPRU_ZAMAN_ASIMI


class AnaKopru(QObject):
    """Sunucu is parcacigindan ana is parcacigina is aktarir ve sonucu bekler (veritabani/ayar yalniz ana is
    parcaciginda). Zaman asiminda TimeoutError; gec kalan is hic calistirilmaz."""
    _istek = Signal(object)

    def __init__(self, zaman_asimi=KOPRU_ZAMAN_ASIMI):
        super().__init__()
        self.zaman_asimi = zaman_asimi
        self._istek.connect(self._calistir, Qt.QueuedConnection)

    def _calistir(self, is_):
        fn, olay, kutu = is_
        with kutu["kilit"]:
            if kutu.get("iptal"):
                return
            kutu["basladi"] = True
        try:
            kutu["sonuc"] = fn()
        except BaseException as e:                 # noqa: BLE001
            kutu["hata"] = e
        finally:
            olay.set()

    def cagir(self, fn, iptal=None):
        """iptal: threading.Event; kurulursa (sunucu kapaniyor) beklemeden TimeoutError (ana is parcacigi kilitlenmez)."""
        if threading.current_thread() is threading.main_thread():
            return fn()
        olay, kutu = threading.Event(), {"kilit": threading.Lock()}
        self._istek.emit((fn, olay, kutu))
        son = time.monotonic() + self.zaman_asimi
        while not olay.wait(0.05):
            if (iptal is None or not iptal.is_set()) and time.monotonic() < son:
                continue
            with kutu["kilit"]:
                if not kutu.get("basladi"):
                    kutu["iptal"] = True
                    raise TimeoutError("ana iş parçacığı yanıt vermedi")
            olay.wait()                              # basladiysa bitmesini bekle (yarim cevap olmasin)
        if "hata" in kutu:
            raise kutu["hata"]
        return kutu["sonuc"]


class DarArayuz:
    """Diger eklentilere acilan tek yuz (servis kaydi): yalniz durum okuma. Anahtar/oturum yazma erisimi yok."""
    __slots__ = ("_calisiyor", "_esli_mi")

    def __init__(self, denetleyici):
        self._calisiyor = denetleyici.calisiyor
        self._esli_mi = denetleyici.esli_mi

    def calisiyor(self):
        return bool(self._calisiyor())

    def esli_mi(self):
        return bool(self._esli_mi())
