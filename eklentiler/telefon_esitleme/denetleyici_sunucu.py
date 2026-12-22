"""Telefon esitleme denetleyicisi: sunucunun baslatilip durdurulmasi ve ag kosullari."""
import ipaddress
import logging

from eklentiler.site_engeli import dns_sunucu as dns
from . import ag
from .denetleyici_sabitler import AYAR_DEFTER, _LOOPBACK, HATA_AG, HATA_GENEL, HATA_PROFIL, HATA_KAPI

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


class SunucuYasami:
    """Denetleyici'ye karistirilir: sunucu yasam dongusu."""

    # ---- sunucu
    def gerekli(self):
        return self.acik() and (self.esli_mi() or self.dogrulayici.bekleyen_var() or self.aday_bekliyor())

    def calisiyor(self):
        return self.sunucu is not None and self.sunucu.calisiyor()

    def port(self):
        return self.sunucu.port if self.sunucu is not None else None

    @staticmethod
    def _dene(f, *a):
        try:
            return f(*a)
        except Exception:                            # noqa: BLE001
            return None

    def baslat(self):
        """Kosullar uygunsa sunucuyu acar (ag degistiyse yeniden kurar), degilse kapatir. Donus: calisiyor mu."""
        if not self.gerekli():
            self._kapat()
            self.hata = None
            return False
        ip = self._dene(self._ip_f)
        agi = self._dene(self._ag_f, ip) if ip else None
        profil = self._dene(self._profil_f, ip) if ip else None
        if self.calisiyor() and (ip, agi) == (self.ip, self.ag) and dns.profil_suruyor(self, profil):
            return True                              # tek seferlik okunamama sunucuyu kapatmaz
        self._kapat()
        self.ip, self.ag = ip, agi
        if ip is None or agi is None:
            return self._hata(HATA_AG)
        if profil != dns.PROFIL_OZEL:
            return self._hata(HATA_GENEL if profil is not None else HATA_PROFIL)
        adres = self._adres or ip
        aglar = [agi] + ([_LOOPBACK] if ipaddress.ip_address(adres).is_loopback else [])
        if self._defter_yazildi:
            self.dogrulayici.coz()
        s = ag.EsitlemeSunucusu(adres, self.dogrulayici, self._isle, aglar, portlar=self._portlar,
                                kesif_portu=self._kesif_portu, pc_adi=self.pc_adi, saat=self.saat,
                                oncelikli_ip=self.son_ip, eslestirme_acik=self._eslestirme_acik_mi)
        try:
            s.baslat()
        except OSError as e:
            s.durdur()
            _log.warning("telefon eşitleme başlatılamadı: %s", e)
            return self._hata(HATA_KAPI)
        self.sunucu, self.hata = s, None
        if self._defter_yazildi:                     # durdur()'dan sonra yeniden acildi: eski defter artik gecersiz
            self._set(AYAR_DEFTER, None)
            self._defter_yazildi = False
        _log.info("telefon eşitleme açık (%s:%s, ağ %s)", adres, s.port, agi)
        isit = getattr(self.servis, "onbellek_isit", None)
        if callable(isit):
            self._dene(isit)                         # ek tablo toplu okuma/budama: istek yolunun disinda
        return True

    def _eslestirme_acik_mi(self):
        """Sunucu is parcacigindan: eslestirme kodu acik ya da onay bekleyen telefon var mi (yuva ayrilir)."""
        return self.dogrulayici.bekleyen_var() or self.dogrulayici.aday_var()

    def _hata(self, metin):
        if metin != self.hata:
            _log.info("telefon eşitleme bekliyor: %s", metin)
        self.hata = metin
        return False

    def _kapat(self):
        if self.sunucu is not None:
            self._kapaniyor.set()                    # bekleyen istek ana is parcacigini beklemesin
            try:
                self.sunucu.durdur()
            finally:
                self._kapaniyor.clear()
            self.sunucu = None
            _log.info("telefon eşitleme kapandı")

    def durdur(self):
        self._kapat()
        self._damgalari_yaz()                        # bellekte bekleyen son esitleme damgalari kaybolmasin
        self._defteri_yaz()                          # sunucu kapandiktan SONRA: sonraki acilista bekleme olmasin
        self.hata = None
