"""Telefon esitleme denetleyicisi: yeniden eslesme evreleri (kesinlesme, teyit, karar) ve geri alma."""
import logging

from .denetleyici_sabitler import (
    AYAR_CIHAZ, AYAR_ONCEKI, UYARI_KALICI_DEGIL, UYARI_TAMAMLANMADI, UYARI_KARAR, UYARI_ILK_TEYITSIZ, KESINLESME_SN,
    TEYIT_PAYI_SN, Evre, IZINLI_GECISLER, AYAR_ANAHTAR, AYAR_ESLESME, AYAR_SON_IP)

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


class TeyitEvreleri:
    """Denetleyici'ye karistirilir: Evre gecisleri."""

    def _onceki_yukle(self):
        """Teyit beklenirken PC kapandiysa: diskteki onceki eslesme (erisimsiz, suresiz) yine taninir (Kesinlesme)."""
        oc = self._get(AYAR_ONCEKI)
        if oc is None:
            return
        sarili = oc.get("anahtar") if isinstance(oc, dict) else None
        eski = self._kayitli_anahtar(sarili) if sarili else None
        z = oc.get("zaman") if isinstance(oc, dict) else None
        zaman = float(z) if isinstance(z, (int, float)) and not isinstance(z, bool) else None
        if eski is None or not self.esli_mi() or zaman is None:
            self._set(AYAR_ONCEKI, None)             # bozuk / zamansiz kayit: eski taninmaz
            return
        self._gecis(Evre.KARAR if oc.get("karar") is True else Evre.TEYIT,
                    {"onceki": eski, "sarili": sarili, "ad": oc.get("cihaz_adi"), "ip": oc.get("son_ip"),
                     "eslesme": oc.get("eslesme"), "zaman": zaman, "kalici": True, "uyarildi": False})
        if self._evre is Evre.KARAR:
            self.uyari = UYARI_KARAR

    # ---- yeniden eslesme durum makinesi
    def _gecis(self, hedef, veri=None):
        """Evrenin TEK degistigi yer: izinli mi denetler, veriyi kurar, Dogrulayici'nin onceki anahtarini ve diskteki
        onceki_eslesme kaydini evreyle tutarli yapar. Izinsiz gecis programlama hatasidir (ValueError)."""
        if hedef not in IZINLI_GECISLER[self._evre]:
            raise ValueError(f"izinsiz eşleşme geçişi: {self._evre.value} -> {hedef.value}")
        kaynak = self._evre
        self._evre, self._yeniden = hedef, (veri if hedef is not Evre.YOK else None)
        v = self._yeniden
        if hedef is Evre.KESINLESME:
            self.dogrulayici.onceki_ayarla(v["onceki"], v["bitis"])
        elif hedef is Evre.TEYIT:
            self.dogrulayici.onceki_ayarla(v["onceki"])   # erisimsiz, suresiz: kullanici ya da teyit bitirir
        elif hedef is Evre.KARAR:
            if kaynak is not Evre.TEYIT:             # acilista diskten: onceki anahtar yeniden taninir
                self.dogrulayici.onceki_ayarla(v["onceki"])
        else:
            self.dogrulayici.onceki_ayarla(None)
        if hedef in (Evre.TEYIT, Evre.KARAR) and v["onceki"] is not None and v["kalici"]:
            self._set(AYAR_ONCEKI, {"anahtar": v["sarili"], "cihaz_adi": v["ad"], "son_ip": v["ip"],
                                    "eslesme": v["eslesme"], "zaman": v["zaman"], "karar": hedef is Evre.KARAR})
        elif self._get(AYAR_ONCEKI) is not None:
            self._set(AYAR_ONCEKI, None)

    def _teyit_et(self):
        """Telefon yeni anahtari yazdi (yoklama disi istek): onceki eslesme biter (tek cihaz)."""
        if self._evre not in (Evre.TEYIT, Evre.KARAR):
            return
        karardaydi = self._evre is Evre.KARAR
        self._gecis(Evre.YOK)
        if karardaydi or self.uyari in (UYARI_ILK_TEYITSIZ, UYARI_KARAR):
            self.uyari = None

    def _karara_gec(self):
        """Teyitsiz KESINLESME_SN gecti, eski anahtarla istek geldi: kendiliginden geri ALINMAZ, kullaniciya sorulur."""
        self._gecis(Evre.KARAR, self._yeniden)
        self.uyari = UYARI_KARAR
        _log.info("önceki telefon hâlâ bağlanıyor; yeni telefon teyit etmedi: kullanıcıya soruluyor")

    def onceki_telefona_don(self):
        """Kullanici karari (KARAR): yeni eslesme biter, onceki telefon aynen geri gelir. Donus: yapildi mi."""
        if not self.karar_bekliyor():
            return False
        t = self._yeniden
        sarili = t["sarili"] if t["sarili"] is not None else self._koru(t["onceki"])
        self.dogrulayici.anahtar_ayarla(t["onceki"])
        self._gecis(Evre.YOK)
        if self._gecici_kimlik is not None:          # yeni eslesme diske hic yazilmadi: diskte zaten eski var
            self._gecici_kimlik = None
        else:
            # Eski anahtar sarilamadiysa diskteki YENI anahtar birakilmaz (yeniden acilista yanlis telefon esli olurdu).
            self._set(AYAR_ANAHTAR, sarili)
            self._set(AYAR_CIHAZ, t["ad"])
            self._set(AYAR_SON_IP, t["ip"])
            self._set(AYAR_ESLESME, t["eslesme"])
        self.uyari = UYARI_KALICI_DEGIL if sarili is None else None
        _log.info("kullanıcı önceki telefona döndü; yeni eşleşme bitti")
        self._bildir()
        return True

    def onceki_telefonu_kes(self):
        """Kullanici karari (KARAR): onceki telefonun anahtari hemen biter, yeni eslesme kalir. Donus: yapildi mi."""
        if not self.karar_bekliyor():
            return False
        self._gecis(Evre.YOK)
        self.uyari = None
        _log.info("kullanıcı önceki telefonu kesti")
        self._bildir()
        return True

    def _geri_al(self, uyari=None):
        """Kesinlesmemis onayi geri alir: onceki anahtar (ya da eslesmesizlik) aynen geri gelir. Donus: geri alindi mi."""
        if self._evre is not Evre.KESINLESME:
            return False
        k = self._yeniden
        self.dogrulayici.anahtar_ayarla(k["onceki"])
        self._gecis(Evre.YOK)
        if uyari is not None:
            self.uyari = uyari
        _log.info("telefon eşleşmeyi tamamlamadı; önceki eşleşmeye dönüldü")
        return True

    def _sureleri_denetle(self):
        """Evre surelerini uygular. Donus: bir sey degisti mi.
        KESINLESME: sure doldu, telefon yeni anahtarla gelmedi -> geri al.
        TEYIT: kesinlesmeden en az KESINLESME_SN sonra eski anahtarla dogrulanan istek goruldu -> KARAR (kullaniciya sor).
        TEYIT (ilk eslesme): teyit KESINLESME_SN + TEYIT_PAYI_SN icinde gelmedi -> kartta uyari (eslesme silinmez).
        Eski anahtar zamanla KESILMEZ: yoklama cevabini kaybetmis telefonun elindeki tek anahtar olabilir."""
        v, simdi = self._yeniden, self.saat()
        if self._evre is Evre.KESINLESME:
            return simdi >= v["bitis"] and self._geri_al(UYARI_TAMAMLANMADI)
        if self._evre not in (Evre.TEYIT, Evre.KARAR):
            return False
        goruldu = self.dogrulayici.onceki_son_gorulme() if v["onceki"] is not None else None
        if self._evre is Evre.TEYIT and goruldu is not None and goruldu - v["zaman"] >= KESINLESME_SN:
            self._karara_gec()                       # eski anahtarla hala istek geliyor: karar kullanicinin
            return True
        if v["onceki"] is None and not v["uyarildi"] and simdi - v["zaman"] >= KESINLESME_SN + TEYIT_PAYI_SN:
            v["uyarildi"] = True
            if self.uyari is None:
                self.uyari = UYARI_ILK_TEYITSIZ
            _log.info("telefon ilk eşleşmeyi teyit etmedi")
            return True
        return False
