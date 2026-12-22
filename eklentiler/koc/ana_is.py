"""Isi arayuz (ana) is parcaciginda calistirir: ana is parcacigindan cagrilirsa hemen, baska is parcacigindan ise olay
dongusunde. Kapi sunucusu kendi is parcaciginda calisir; veritabanina oradan yazilmaz (ana is parcacigindaki yarim bir
islemin icine karisabilirdi). Cagiran BEKLEMEZ: ana is parcacigi mesgulken kilitlenme olmaz."""
import logging

from PySide6.QtCore import QObject, Signal, Slot

_log = logging.getLogger("derstakip.eklenti.koc")


class AnaIs(QObject):
    _iste = Signal(object)

    def __init__(self):
        super().__init__()
        self._iste.connect(self._calistir)

    def __call__(self, fn):
        self._iste.emit(fn)

    @Slot(object)
    def _calistir(self, fn):
        try:
            fn()
        except Exception:                        # noqa: BLE001 - olay dongusune istisna tasinmaz
            _log.exception("ana iş parçacığına bırakılan iş yapılamadı")
