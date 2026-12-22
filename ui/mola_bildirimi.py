"""Mola hatirlatmasi (gunluk kullanim sozlesmesi, is M): arayuz baglantisi. Zamanlama mantigi services/mola_hatirlatma.py.

Saniyede bir ana sayfanin oturum makinesini OKUR (hicbir sey yazmaz): mola bitince ve 10 dk ya da daha uzun molada
bitmeden 1 dk once tepsi balonu (pencere gizliyken de gorunur; tepsi yoksa durum cubugu). Windows bilgi balonu sistemin
bildirim sesini calar; uygulamada ayrica ses calan kod yok (QApplication.beep / QSoundEffect kullanilmiyor).
Ceza, hak, seviye ve mola suresi degismez.
"""
import logging
import time

from PySide6.QtCore import QObject, QTimer

from services import mola_hatirlatma as mh

_log = logging.getLogger("derstakip.ui.mola_bildirimi")

ARALIK_MS = 1000


class MolaBildirimi(QObject):
    def __init__(self, pencere, ana_sayfa_adi, saat=time.time):
        super().__init__(pencere)
        self.pencere = pencere
        self._ana_adi = ana_sayfa_adi
        self._saat = saat
        self.mantik = mh.MolaHatirlatici()
        self.zaman = QTimer(self)
        self.zaman.setInterval(ARALIK_MS)
        self.zaman.timeout.connect(self.denetle)
        self.zaman.start()

    def _makine(self):
        ana = getattr(self.pencere, "pages", {}).get(self._ana_adi)
        return getattr(ana, "_makine", None)

    def denetle(self):
        try:
            makine = self._makine()
            if makine is None:
                return []
            tur, kimlik, sure = mh.makine_durumu(makine.durum)
            kalan = makine.kalan_sn() if tur is not None else 0
            asim = bool(makine.durum.asim_suruyor()) if hasattr(makine.durum, "asim_suruyor") else None
            olaylar = self.mantik.adim(tur, kimlik, kalan, sure, self._saat(), asim=asim)
        except Exception as e:                       # noqa: BLE001 - hatirlatma uygulamayi bozmaz
            _log.warning(f"[MolaBildirimi] {e}")
            return []
        for t, olay in olaylar:
            try:
                self.pencere._bilgi_balonu(mh.metin(t, olay))
            except Exception as e:                   # noqa: BLE001
                _log.warning(f"[MolaBildirimi] balon: {e}")
        return olaylar

    def durdur(self):
        self.zaman.stop()


def bagla(pencere, ana_sayfa_adi):
    """MainWindow'dan bir kez cagrilir. Hata pencereyi bozmaz."""
    try:
        b = MolaBildirimi(pencere, ana_sayfa_adi)
    except Exception as e:                           # noqa: BLE001
        _log.warning(f"[MolaBildirimi] baglanamadi: {e}")
        return None
    pencere.mola_bildirimi = b
    return b
