"""Telefon esitleme denetleyicisi: ayar okuma/yazma, son gorulme damgalari ve nonce defteri."""
import logging

from . import kimlik as km
from .denetleyici_sabitler import AYAR_DEFTER, DAMGA_YAZMA_SN, _DAMGALAR, _iso, AYAR_ANAHTAR

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


class AyarKaydi:
    """Denetleyici'ye karistirilir: kalicilik."""

    # ---- ayar
    def _get(self, k, v=None):
        try:
            return self.ayarlar.get(k, v)
        except Exception:                            # noqa: BLE001
            return v

    def _set(self, k, v):
        if k in _DAMGALAR:                           # dogrudan yazim (silme dahil) bellekteki damgayi da gecersiz kilar
            self._damga_bellek.pop(k, None)
            self._damga_yazildi.pop(k, None)
        try:
            self.ayarlar.set(k, v)
        except Exception as e:                       # noqa: BLE001
            _log.warning("ayar yazılamadı: %s", e)

    def _damga(self, k, t):
        """Son esitleme damgasi: bellege hemen, ayara en cok DAMGA_YAZMA_SN'de bir."""
        iso = _iso(t)
        son = self._damga_yazildi.get(k)
        if son is None or not 0 <= t - son < DAMGA_YAZMA_SN:
            self._set(k, iso)
            self._damga_yazildi[k] = t
        else:
            self._damga_bellek[k] = iso

    def _damga_oku(self, k, v=None):
        return self._damga_bellek[k] if k in self._damga_bellek else self._get(k, v)

    def _damgalari_yaz(self):
        for k, iso in list(self._damga_bellek.items()):
            self._set(k, iso)

    def _kayitli_anahtar(self, deger=None, ayar=AYAR_ANAHTAR):
        v = self._dene(self._coz, self._get(ayar) if deger is None else deger)   # bozuk kayit: eslesme yok
        return v if isinstance(v, bytes) and len(v) == km.ANAHTAR_BAYT else None

    def _acilis_penceresi(self):
        """Diskten yuklenen anahtarlar (esli + onceki) onceki calismada da gecerliydi: temiz kapanis defteri varsa onun
        nonce'lari yuklenir, yoksa acilis penceresi acilir (modul notu). Defter tek kullanimliktir: okunur okunmaz silinir
        (sonraki bir cokmede eski defter yeniden acilisi "temiz" gostermesin)."""
        defter = self._get(AYAR_DEFTER)
        if defter is not None:
            self._set(AYAR_DEFTER, None)
        kokler = [self.dogrulayici.anahtar()] + ([self._yeniden["onceki"]] if self._yeniden else [])
        if self.dogrulayici.acilis_anahtarlari([k for k in kokler if k], defter):
            _log.info("önceki çalışmanın tekrar defteri yok; telefon isteklerine ilk dakika 'meşgul' denir")

    def _defteri_yaz(self):
        """Temiz kapanis: sunucu durduktan SONRA son nonce'lar ayara yazilir (sonraki acilista bekleme olmasin)."""
        if self.esli_mi():
            self._set(AYAR_DEFTER, self.dogrulayici.defter_disa())
            self._defter_yazildi = True
