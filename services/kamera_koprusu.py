"""Kamera koprusu (Qt'siz): camera_events tablosunu okur ve olaylari oturum makinesine iletir.

Kamera sureci (takipkamera/) olaylari camera_events'e yazar; ana sayfa her tikte olaylari_isle() cagirir. Olay kurallari
core/oturum_makinesi.OturumMakinesi.kamera() icindedir (asim surerken calisma kendiliginden surdurulmez).
"""
import logging
from core import olay_yolu

_log = logging.getLogger("derstakip.kamera")


class KameraKoprusu:
    def __init__(self, servisler, makine, uygula):
        self._servisler = servisler if callable(servisler) else (lambda: servisler)
        self.makine = makine
        self._uygula = uygula

    @property
    def services(self):
        return self._servisler()

    def _asim_otomatik_donus(self):
        """camera.asim_otomatik_donus ayari (varsayilan kapali)."""
        try:
            deger = self.services.settings.get("camera.asim_otomatik_donus", False)
        except Exception:
            return False
        return str(deger).strip().lower() in ("1", "true", "yes", "evet")

    def _olay_say(self, olay_turu):
        """Oturum boyunca say; ozet bildirimi oturum bitince yazilir (NotificationService.kamera_ozeti_yaz)."""
        try:
            self.services.notifications.kamera_olayi_say(olay_turu)
        except Exception:
            pass

    def olay_isle(self, olay_turu):
        self._olay_say(olay_turu)
        olay_yolu.yayinla(olay_yolu.KAMERA_OLAYI, {"olay": olay_turu})
        self._uygula(self.makine.kamera(olay_turu, asim_otomatik_donus=self._asim_otomatik_donus()))

    def olaylari_isle(self, isleyici=None):
        """Tuketilmemis kamera olaylarini (en fazla 20) sirayla isler ve tuketildi isaretler."""
        isleyici = isleyici or self.olay_isle
        s = self.services
        if not s or not s.db:
            return
        try:
            cur = s.db.conn.cursor()
            cur.execute("SELECT id, event_type FROM camera_events WHERE consumed = 0 ORDER BY id ASC LIMIT 20")
            olaylar = cur.fetchall()
            for ev in olaylar:
                isleyici(ev[1])
                cur.execute("UPDATE camera_events SET consumed = 1 WHERE id = ?", (ev[0],))
            if olaylar:
                s.db.conn.commit()
        except Exception as e:
            _log.warning("[camera events] %s", e, exc_info=True)
