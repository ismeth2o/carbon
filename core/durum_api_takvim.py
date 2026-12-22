"""Durum API: saatli engel (takvim) okuma / yazma, vazgecme ve acil hak metotlari."""
from core.durum_api_sabitler import PROGRAM_YAZMA, SITE_ENGELLEME
from core.durum_api_metin import _guvenli
from core.durum_api_telefon import OTURUM_YAZMA


class _ApiSaati:
    """Saatli engel icin iki saat (core/guvenli_saat.py): uygulama saati gercekse (services.clock sahte degil)
    surec geneli IkiSaat; sahte saatte (testler) tek saat."""

    def __init__(self, api):
        self._api = api

    def oku(self):
        from core import guvenli_saat as gs
        clock = getattr(self._api._services, "clock", None)
        if clock is None or getattr(clock, "_fake", True) is None:
            return gs.varsayilan().oku()
        t = self._api._simdi().timestamp()
        return gs.Okuma(t, t)


class TakvimEngelApi:
    """DurumAPI'ye karistirilir: saatli engel metotlari."""

    # ---- saatli engel (2026-12-12; kurallar services/takvim_engel_servisi.py)
    def _takvim_servisi(self):
        """TakvimEngelServisi (tembel). Saat: uygulamanin saati (services.clock) - testlerde sahte saat."""
        if self._takvim is None:
            from services.takvim_engel_servisi import TakvimEngelServisi
            self._takvim = TakvimEngelServisi(self._services.db, saat=lambda: self._simdi().timestamp(),
                                              iki_saat=_ApiSaati(self),
                                              ayarlar=getattr(self._services, "settings", None))
        return self._takvim

    def takvim_gevsetme_izni(self):
        """Saat kaldirma/kisaltma (her zaman ertelenir) yazabilir mi: site_engelleme (PC eklentisi) ya da program_yazma
        (telefon; Ayarlar > Eklentiler > Telefon'da istege bagli izin)."""
        return self.izin_var(SITE_ENGELLEME) or self.izin_var(PROGRAM_YAZMA)

    def takvim_engel_ozeti(self):
        """{surumler, imza, simdi, ofset_dk, satirlar, bekleyen, aktif, metin, siradaki, bitis} (salt okunur)."""
        return self._takvim_servisi().ozet()

    def takvim_engel_simdi(self, an=None):
        """Simdi suren saatli engel penceresi {gun, bas, bit, bas_an, bit_an} | None (okuma hatasinda None)."""
        return _guvenli(lambda: self._takvim_servisi().aktif(an))

    def takvim_engel_zamanlari(self):
        """{duvar, erken, gec, ust} (iki saat + yuksek su; salt okunur; Asama 3 odak baslangici hatirlatmasi)."""
        return self._takvim_servisi().zamanlar()

    def takvim_engel_duzenle(self, pencereler, taban_imza=None):
        """Istenen takvimin tamami. Ekleme/uzatma hemen; kaldirma/kisaltma ertelenir (yarindan itibaren) ve yalniz
        takvim_gevsetme_izni() ile. Yazma icin site_engelleme, oturum_yazma ya da program_yazma gerekir (yoksa
        PermissionError). Bicim: ValueError (BicimHatasi). Donus: {tamam, kod, mesaj, gecerli}."""
        if not (self.izin_var(SITE_ENGELLEME) or self.izin_var(OTURUM_YAZMA) or self.izin_var(PROGRAM_YAZMA)):
            raise PermissionError("saatli engel yazma izni yok")
        return self._takvim_servisi().duzenle(pencereler, gevsetme_izni=self.takvim_gevsetme_izni(),
                                              taban_imza=taban_imza, kaynak=self._takvim_kaynagi())

    # ---- saatli engel: bekleyen gevsetmeden vazgecme + gunluk acil hak (Asama 3, fikir 2)
    def _takvim_kaynagi(self):
        """Gevsetme gunlugu kaynagi: site engeli eklentisi (PC) ya da telefon esitleme."""
        return "pc" if self.izin_var(SITE_ENGELLEME) else "telefon"

    def takvim_engel_vazgec(self):
        """Bekleyen (yarindan itibaren gecerli) azaltmadan vazgec; sikilastirmadir, ayni yazma izniyle."""
        if not (self.izin_var(SITE_ENGELLEME) or self.izin_var(OTURUM_YAZMA) or self.izin_var(PROGRAM_YAZMA)):
            raise PermissionError("saatli engel yazma izni yok")
        return self._takvim_servisi().vazgec(kaynak=self._takvim_kaynagi())

    def takvim_acil_durumu(self):
        """{kalan, gun, bugun, saat_tutarsiz} (salt okunur)."""
        return self._takvim_servisi().acil_durumu()

    def takvim_acil_kullan(self, gun=None):
        """Gunluk acil hak (gevsetmedir): yalniz takvim_gevsetme_izni() ile (yoksa PermissionError). gun bicimi /
        eslesmesi bozuksa ValueError. Donus {tamam, kod: acil | hak_yok, mesaj, acil}."""
        if not self.takvim_gevsetme_izni():
            raise PermissionError("acil hak izni yok")
        return self._takvim_servisi().acil_kullan(kaynak=self._takvim_kaynagi(), gun=gun)
