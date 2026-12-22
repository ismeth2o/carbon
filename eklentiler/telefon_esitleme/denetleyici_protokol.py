"""Telefon esitleme denetleyicisi: iki adimli eslestirme (taahhut / acma) isteklerinin hesabi."""
import hashlib
import hmac
import json
import logging

from . import kripto as kr
from . import kimlik as km
from .denetleyici_sabitler import (
    TAAHHUT_ALANLARI, ACMA_ALANLARI, ESKI_ALANLAR, _ESKI, UYARI_IKI_CIHAZ, UYARI_ESKI_TELEFON, UYARI_TAAHHUT,
    _TAAHHUT, _ACMA)

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


class EslestirmeProtokolu:
    """Denetleyici'ye karistirilir: /v2/eslestir istekleri."""

    def eslestirme_hesapla(self, govde, kod_anahtar):
        """Agir kisim (bicim + nokta/grup denetimi, gecici anahtar uretimi, DH): ISTEK is parcaciginda, durum
        degistirmez. Donus (ilk oge tur):
          (_ESKI,)                                           tek adimli eski telefon govdesi
          (_TAAHHUT, ad, C, ec, y, b_dh)                     1. adim; ec/y yeni gecici PC anahtarlari
          (_ACMA, ad, a_ec, a_dh, r, iz, taahhut, ss_dh)     2. adim; taahhut = o anki self._taahhut (anlik), ss_dh
                                                             yalniz C tuttuysa dolu (yoksa None)
          None                                               gecersiz govde/surum/takim/nokta/deger/cihaz adi"""
        try:
            veri = json.loads(govde.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return None
        if (not isinstance(veri, dict) or isinstance(veri.get("surum"), bool) or veri.get("surum") != km.SURUM
                or veri.get("takim") != km.TAKIM):
            return None
        alanlar = frozenset(veri)
        if alanlar == ESKI_ALANLAR:
            return (_ESKI,)
        ad = veri.get("cihaz_adi")
        if not km.cihaz_adi_gecerli(ad):
            return None
        if alanlar == TAAHHUT_ALANLARI and veri.get("adim") == km.ADIM_TAAHHUT:
            c = km.taahhut_coz(veri.get("C"))
            if c is None:
                return None
            ec = kr.EcAnahtar()
            y, b_dh = kr.dh_cift()
            return _TAAHHUT, ad, c, ec, y, b_dh
        if alanlar == ACMA_ALANLARI and veri.get("adim") == km.ADIM_AC:
            a_ec, a_dh, r = km.ec_coz(veri.get("A_ec")), km.dh_coz(veri.get("A_dh")), km.sir_coz(veri.get("r"))
            if a_ec is None or a_dh is None or r is None:
                return None
            iz = hashlib.sha384(km.lp(ad) + a_ec + a_dh.to_bytes(kr.DH_BAYT, "big") + r).digest()
            t = self._taahhut                        # anlik; ana is parcacigi ayni nesne mi diye yeniden bakar
            tuttu = (t is not None and t["ad"] == ad
                     and hmac.compare_digest(km.taahhut(ad, a_ec, a_dh, r), t["C"]))
            return _ACMA, ad, a_ec, a_dh, r, iz, t, (kr.dh_ortak(t["y"], a_dh) if tuttu else None)
        return None

    def _eslestirme_suruyor(self):
        return self._taahhut is not None or self.aday_bekliyor()

    def _iki_cihaz(self):
        """Ayni kodla ikinci bir cihaz (ya da ayni cihazdan tutarsiz istek): her sey iptal. Sunucu bir sonraki
        denetle()'de kapanir (cevap kesilmesin)."""
        self._eslestirmeyi_sifirla(UYARI_IKI_CIHAZ)
        return 409, {"hata": "iptal"}

    def _eslestir_istegi(self, hazir, ip, kod_anahtar):
        """POST /v2/eslestir (kod anahtariyla imzali; hazir = eslestirme_hesapla sonucu). Cevaplar da kod anahtariyla
        imzalanir. Ayni cihazin AYNI istegi (cevabi kaybolup yeni nonce ile yeniden gonderilen) ayni cevabi alir;
        surmekte olan eslestirmeye baska her istek her seyi iptal eder (409)."""
        tur = hazir[0] if hazir else None
        if tur == _TAAHHUT:
            return self._taahhut_istegi(hazir, ip)
        if tur == _ACMA:
            return self._acma_istegi(hazir, ip, kod_anahtar)
        if self._eslestirme_suruyor():
            return self._iki_cihaz()
        if tur == _ESKI:
            self.uyari = UYARI_ESKI_TELEFON
            _log.info("eski sürüm telefon eşleştirmeye çalıştı (tek adımlı); kod geçerli kalır")
            return 400, {"hata": "surum_eski"}
        return 400, {"hata": "gecersiz_eslestirme"}

    def _taahhut_istegi(self, hazir, ip):
        """1. adim: {.., adim: taahhut, cihaz_adi, C} -> {surum, takim, B_ec, B_dh}. Kod karar verilene dek acik kalir
        (gosterilir): kodu goren ikinci bir cihaz denerse yakalanir."""
        _tur, ad, c, ec, y, b_dh = hazir
        mevcut = self._taahhut if self._taahhut is not None else (self.aday if self.aday_bekliyor() else None)
        if mevcut is not None:
            if mevcut["ad"] == ad and hmac.compare_digest(mevcut["C"], c):
                _log.info("telefon eşleştirme isteğini yeniledi (aynı cihaz)")
                return 200, dict(mevcut["cevap_b"])
            return self._iki_cihaz()
        cevap = {"surum": km.SURUM, "takim": km.TAKIM, "B_ec": km.ec_hex(ec.acik), "B_dh": km.dh_hex(b_dh)}
        self._taahhut = {"ad": ad, "C": c, "ec": ec, "y": y, "b_ec": ec.acik, "b_dh": b_dh, "cevap_b": cevap, "ip": ip}
        self.uyari = self._kayip_uyarisi()
        return 200, dict(cevap)

    def _acma_istegi(self, hazir, ip, kod_anahtar):
        """2. adim: {.., adim: ac, cihaz_adi, A_ec, A_dh, r} -> {surum, takim, tamam: true}. C tutmazsa (A, B
        goruldukten sonra degistirildi) her sey iptal. Tutarsa K_kok + 6 hane turetilir, kullanici onayi beklenir."""
        _tur, ad, a_ec, a_dh, _r, iz, anlik, ss_dh = hazir
        if self.aday_bekliyor():
            if hmac.compare_digest(iz, self.aday.get("iz") or b""):
                return 200, dict(self.aday["cevap_ac"])
            return self._iki_cihaz()
        if self._taahhut is None:
            return 400, {"hata": "sira"}             # taahhutsuz acma: kod gecerli kalir
        if anlik is not self._taahhut or ss_dh is None:
            self._eslestirmeyi_sifirla(UYARI_TAAHHUT)
            _log.warning("telefon eşleştirmesi iptal: açılan anahtar taahhütle tutmadı (%s)", ip)
            return 409, {"hata": "iptal"}
        t, self._taahhut = self._taahhut, None
        try:
            ss_ec = t["ec"].ortak(a_ec)
        finally:
            self._dene(t["ec"].kapat)
        kok, sas = km.anahtar_turet(kod_anahtar, ss_ec, ss_dh,
                                    km.eslestirme_ozeti(ad, a_ec, a_dh, t["b_ec"], t["b_dh"]))
        bitis = self.saat() + km.KOD_SURESI_SN
        self.dogrulayici.aday_ayarla(kok, bitis)
        self.kod = None                              # artik gosterilmez; kod anahtari karar verilene dek acik kalir
        cevap = {"surum": km.SURUM, "takim": km.TAKIM, "tamam": True}
        self.aday = {"ad": ad, "ip": ip, "bitis": bitis, "dogrulama": sas, "iz": iz, "C": t["C"],
                     "cevap_b": t["cevap_b"], "cevap_ac": cevap}
        self._aday_anahtar, self.uyari = kok, self._kayip_uyarisi()
        _log.info("telefon eşleşme onayı bekliyor (%s)", ip)
        return 200, dict(cevap)
