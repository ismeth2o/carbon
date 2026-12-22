"""Yazilamayan duraklatma kaybolmaz (MolaAsimServisi'ne karistirilir; Qt'siz).

Makine bazi olaylarda (uyku, kamera, azami parca, ihtiyac molasi) durumu once "duraklatildi" yapar, sonra kayda yazar.
Yazma bir kez basarisiz olursa (veritabani kilitli) kayittaki 'work' olayi acik kalir; Devam da "zaten calisiyor"
gorur ve arada gecen yokluk calisma + mola odulu olurdu. Tersi de olur: surdurme yazilamazsa sayac isler ama kayit
duraklatilmis kalir, gercek calisma kaybolur; o da zamanlayicida yeniden denenir. Burada (oturum, an) bekletilir ve sonraki her olaydan, en gec
Devam / Durdur'dan ONCE ayni anla yeniden yazilir.
"""
import logging

_log = logging.getLogger("derstakip.oturum")


class BekleyenDuraklatma:
    _bekleyen_duraklatma = None                # (oturum_id, an epoch sn) | None
    _surdurme_yazilamadi = False

    def _duraklatma_beklet(self, oturum_id, an):
        """Ilk yazilamayan an korunur (sonraki denemeler daha gec bir ani getirmesin)."""
        if self._bekleyen_duraklatma is None or self._bekleyen_duraklatma[0] != oturum_id:
            self._bekleyen_duraklatma = (oturum_id, an)

    def _bekleyen_duraklatmayi_yaz(self):
        """Yazilamazsa istisna atar (bekleyen kayit durur)."""
        if self._bekleyen_duraklatma is None:
            return
        oturum_id, an = self._bekleyen_duraklatma
        self._duraklat_ve_gun_siniri(oturum_id, an)
        self._bekleyen_duraklatma = None
        _log.info("[Duraklatma] bekleyen duraklatma yazildi (oturum %s)", oturum_id)

    def _bekleyen_duraklatmayi_dene(self):
        """Zamanlayicidan: hata yutulur. Makine bu arada surmeye basladiysa (Devam da yazilamamisti) kayit da surer."""
        if self._bekleyen_duraklatma is None and not self._surdurme_yazilamadi:
            return
        try:
            if self._bekleyen_duraklatma is not None:
                self._bekleyen_duraklatmayi_yaz()
                self._surdurme_yazilamadi = True           # makine calisiyorsa kayit da surmeli
            if self.makine._calisiyor():
                self._oturumu_surdur(self.makine.durum.aktif_oturum["id"])
            self._surdurme_yazilamadi = False
        except Exception as hata:              # noqa: BLE001 - sonraki olayda yeniden denenir
            _log.warning("[Duraklatma] duraklatma/surdurme hala yazilamadi: %s", hata)

    def _duraklat_ve_gun_siniri(self, oturum_id, an):
        work = self.services.work
        work.duraklat_at(oturum_id, an)
        o = work.sessions.get(oturum_id)
        if o and o.get("ended_at") is None and work.gecmis_gune_ait_mi(o):
            work.son_calisma_aninda_kapat(oturum_id)

    def _simdiki_calisma_ani(self, oturum_id):
        """Acik calisma parcasinin guvenilir simdisi (epoch sn); okunamazsa makinenin saati."""
        try:
            f = getattr(self.services.work, "canli_calisma_ani", None)
            an = f(oturum_id) if callable(f) else None
        except Exception:                      # noqa: BLE001
            an = None
        return an if an is not None else self.makine.simdi()
