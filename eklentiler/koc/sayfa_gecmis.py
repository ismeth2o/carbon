"""Koc sayfasinin sohbet gecmisi islemleri: yazma, son sohbeti yukleme, acma, silme, yeni sohbet."""
from .sayfa_sabitleri import DEVAM_NOTLARI, GIRIS_MESAJI, _bos_izin


class GecmisIslemleri:
    """KocSayfasi'na karistirilir: sohbet gecmisi."""

    def yeni_sohbet(self):
        if self.mesgul_mu():
            return
        self.istemci.yeni_sohbet()
        self._sohbet_id = None
        self._oturum_izni = _bos_izin()
        self._temizle()

    def _temizle(self):
        while self.sohbet.count() > 1:
            it = self.sohbet.takeAt(0)
            self._sil(it)
        self.balonlar.clear()
        self._balon_ekle(GIRIS_MESAJI, "koc")

    # ---- sohbet gecmisi (yalniz yerel DB; Koc dosyayi okuyamaz, gecmisi --resume ile gorur)
    def _gecmise_yaz(self, rol, metin, session_id=None, mod=None, kisisel=None):
        if self.gecmis is None:
            return
        try:
            if self._sohbet_id is None:
                if rol != "kullanici":
                    return
                self._sohbet_id = self.gecmis.yeni(metin)
            self.gecmis.mesaj_ekle(self._sohbet_id, rol, metin, session_id, mod=mod, kisisel=kisisel)
        except Exception as e:                  # noqa: BLE001 - gecmis yazilamasa da sohbet surer
            print(f"[Koc] geçmiş yazılamadı: {e}")

    def _son_sohbeti_yukle(self):
        if self.gecmis is None:
            return
        try:
            liste = self.gecmis.sohbetler()
        except Exception as e:                  # noqa: BLE001
            print(f"[Koc] geçmiş okunamadı: {e}")
            return
        if liste:
            self.sohbeti_ac(liste[0]["id"])

    def sohbeti_ac(self, sohbet_id):
        """Eski sohbetin mesajlarini gosterir; devam icin son session_id istemciye verilir (--resume). Kisisel izin
        daraldiysa ya da sohbet Dusuk modda gectiyse ve simdi Yuksek mod seciliyse --resume verilmez (yeni oturum)."""
        if self.gecmis is None or self.mesgul_mu():
            return False
        from .gecmis import session_gecerli_mi
        self._temizle()
        mesajlar, engel = self.gecmis.mesajlar(sohbet_id), None
        for m in mesajlar:
            kim = "kullanici" if m["rol"] == "kullanici" else "koc"
            self._balon_ekle(m["metin"], kim, gunluge=(kim == "koc"))
        sid = self.gecmis.son_session(sohbet_id)
        self.istemci.yeni_sohbet()
        self._oturum_izni = _bos_izin()
        if session_gecerli_mi(sid):
            self.istemci.session_id = sid
            self._oturum_izni = self.gecmis.oturum_izni(sohbet_id)
            engel = self._devam_denetle(*self._simdiki_izin())
        if not engel and any(m["rol"] == "koc" for m in mesajlar) and not self._hatirliyor(mesajlar):
            self.istemci.yeni_sohbet()
            self._oturum_izni = _bos_izin()
            self._oneri_karti(DEVAM_NOTLARI["hafiza"], "not")
        self._sohbet_id = sohbet_id
        return True

    def _hatirliyor(self, mesajlar):
        """Ekranda gorunen eski mesajlar modelin baglaminda da var mi (saglayici degistiyse yoktur)?"""
        if not getattr(self.istemci, "session_id", None):
            return False
        yukle = getattr(self.istemci, "gecmis_yukle", None)
        return bool(yukle(mesajlar)) if callable(yukle) else True

    def sohbeti_sil(self, sohbet_id):
        if self.gecmis is None or self.mesgul_mu():
            return False
        self.gecmis.sil(sohbet_id)
        if sohbet_id == self._sohbet_id:
            self.yeni_sohbet()
        return True

    def tumunu_sil(self):
        if self.gecmis is None or self.mesgul_mu():
            return False
        self.gecmis.tumunu_sil()
        self.yeni_sohbet()
        return True

    def _sil(self, it):
        if it.widget() is not None:
            it.widget().deleteLater()
        elif it.layout() is not None:
            while it.layout().count():
                self._sil(it.layout().takeAt(0))
