"""Site engeli arayuz MANTIGI (Qt'siz). Gorunum (gorunum.py) yalniz bu sinifi cagirir; tasarimci gorunumu bastan
yazabilir, mantik ve testler degismez."""
import logging

from . import alanlar as al
from . import istemci as ist
from . import motor as mt
from .sunucu_metinleri import (  # noqa: F401
    SINIR_UYARISI, BEKLEME_METNI, ELLE_BEKLEME_METNI, ZATEN_VAR, CIHAZLAR, _PC_DURUM, ROZET_METINLERI, ELLE_RED,
    _BIRLER_EKI, _ONLAR_EKI, saat_eki, _hedef, _harf)
from .sunucu_durum import EngelDurumu
from .sunucu_gruplar import GrupIslemleri

_log = logging.getLogger("derstakip.eklenti.site_engeli")


AZALTMA_NOTU = BEKLEME_METNI                 # sözlük: bekleyen azaltma metni her yerde aynı


class ListeSunucusu(EngelDurumu, GrupIslemleri):
    HEDEF_SECENEKLERI = [(h, al.HEDEF_ADLARI[h]) for h in al.HEDEFLER]

    def __init__(self, motor):
        self.motor = motor
        self.dinleyiciler = []
        self._son_iz = None
        self.telefon_dns = None                      # dns_sunucu.TelefonDns (eklenti.kur baglar; Ayarlar telefon karti)
        self.takvim = None                           # takvim.TakvimSunucusu (eklenti.kur baglar; saatli engel bolumu)
        if hasattr(motor, "yenilendi_f"):            # sureli izin yenilemesinde (60 sn) degisiklik varsa haber ver
            motor.yenilendi_f = self.tazele

    # ---- dinleyiciler: durum degisince (liste, oturum, yardimci durumu, kapatma) fn() cagrilir
    def dinle(self, fn):
        if fn not in self.dinleyiciler:
            self.dinleyiciler.append(fn)

    def birak_dinle(self, fn):
        if fn in self.dinleyiciler:
            self.dinleyiciler.remove(fn)

    def _bildir(self):
        self._son_iz = self._iz()
        for fn in list(self.dinleyiciler):
            try:
                fn()
            except RuntimeError:                     # silinmis widget
                self.birak_dinle(fn)
            except Exception as e:                   # noqa: BLE001 - bir dinleyici digerlerini bozmasin
                _log.warning("dinleyici hatası: %s", e)

    def _iz(self):
        try:
            return (repr(self.rozet_durumu()), repr(self.cihaz_ozeti()), repr(self.grup_satirlari()), self.acik(),
                    repr(self.elle_durum()), repr(self.gruplar()), self.takvim_metni())
        except Exception as e:                       # noqa: BLE001
            _log.warning("durum okunamadı: %s", e)
            return None

    def tazele(self):
        """Durum (ozellikle yardimcinin yaniti) son bildirimden beri degistiyse dinleyicileri cagirir. Donus: degisti mi.
        Motor her yenilemede cagirir; arayuzler yedek yoklamada da cagirabilir."""
        if self._iz() == self._son_iz:
            return False
        self._bildir()
        return True

    def _degisti(self):
        self.motor.liste_degisti()
        self._bildir()

    def satirlar(self):
        """[{kimlik, ad, alanlar_metni, hedef, hedef_adi, aktif, hazir}]"""
        return [{"kimlik": s["kimlik"], "ad": s["ad"], "alanlar_metni": ", ".join(s["alanlar"]),
                 "hedef": s["hedef"], "hedef_adi": al.HEDEF_ADLARI[s["hedef"]], "aktif": s["aktif"],
                 "hazir": bool(s["hazir"])} for s in self.motor.liste.siteler()]

    def ekle(self, ad, alanlar_metni, hedef):
        ok, mesaj = self.motor.liste.ekle(ad, alanlar_metni, hedef)
        if ok:
            self._degisti()
            if self.motor.sinir_asildi():
                mesaj = f"{mesaj} {SINIR_UYARISI}"
        return ok, mesaj

    def bilgi_notu(self):
        """Son degisiklikten sonra kullaniciya gosterilecek kisa not ("" = yok)."""
        if self.motor.bekleyen_azaltma_var_mi():
            return self.bekleme_metni()
        if self.motor.sinir_asildi():
            return SINIR_UYARISI
        return ""

    def sil(self, kimlik):
        ok = self.motor.liste.sil(kimlik)
        if ok:
            self._degisti()
        return ok

    def hedef_ayarla(self, kimlik, hedef):
        ok = self.motor.liste.hedef_ayarla(kimlik, hedef)
        if ok:
            self._degisti()
        return ok

    def aktif_ayarla(self, kimlik, aktif):
        ok = self.motor.liste.aktif_ayarla(kimlik, aktif)
        if ok:
            self._degisti()
        return ok

    def hazirlari_geri_yukle(self):
        n = self.motor.liste.hazir_gruplari_geri_yukle()
        if n:
            self._degisti()
        return n

    def liste_dolu(self):
        return self.motor.liste.dolu_mu()

    def acik(self):
        return self.motor.acik()

    def acik_ayarla(self, v):
        self.motor.acik_ayarla(v)
        self._degisti()

    def ekle_tek(self, metin):
        """Tek girdiden site ekler: ad = ilk alan adi, hedef Ikisi. (True, PC kapsam notu) | (False, Turkce hata)."""
        gecerli, hatalar = al.alanlari_ayristir(metin or "")
        if hatalar:
            return False, hatalar[0]
        if not gecerli:
            return False, "Bir site adresi yaz (ör. twitch.tv)."
        kokler = []                                  # "www.twitch.tv" -> "twitch.tv" (genislet www.'yi yine ekler)
        for a in gecerli:
            ok, kok = al.alan_adi_dogrula(a[4:]) if a.startswith("www.") else (False, a)
            kok = kok if ok else a
            if kok not in kokler:
                kokler.append(kok)
        gecerli = kokler
        for s in self.motor.liste.siteler():
            if all(a in s["alanlar"] for a in gecerli):
                return False, ZATEN_VAR
        ok, mesaj = self.motor.liste.ekle("", " ".join(gecerli), al.HEDEF_IKISI)
        if not ok:
            return False, mesaj
        self._degisti()
        return True, al.ekleme_notu(gecerli)        # PC'de alt alan siniri (telefon tum alt alanlari engeller)

    def ders_icin_kapatildi(self):
        """Bu ders oturumunda engel 30 sn + onayla kapatildi mi?"""
        return bool(self.motor.oturum_aktif and self.motor.elle_kapali)

    def rozet_durumu(self):
        """{"tur": kapali|engelli|sorun|kurulu_degil|elle|takvim, "sayi", "bitis": "HH:MM"|None, "metin"}.
        tur "takvim" = saatli engel penceresi suruyor, ders yok (bitis: pencere sonu; elle engelden once gelir).
        sayi = bilgisayarda engellenen (engel yokken: engellenecek) site sayisi. tur "elle" = yalniz dersten bagimsiz
        engel suruyor (bitis: sureliyse HH:MM, suresizse None). Ders + elle birlikte: "engelli" (nedenler() ikisini
        de listeler; kapatma_turu() "elle"). bitis ders icin bilinmiyor -> None."""
        sayi = self._sayilar()["pc"]
        elle = self.elle_durum()
        takvim = self.takvim_penceresi()
        bitis = None
        if self.ders_icin_kapatildi() and not elle["aktif"] and takvim is None:
            tur, metin = "kapali", ROZET_METINLERI["elle"]
        elif self._yardimci()["kod"] == ist.KURULU_DEGIL:
            tur, metin = "kurulu_degil", ROZET_METINLERI["kurulu_degil"]
        elif self.motor.engel_aktif():
            if self._pc_kodu() == "sorun":
                tur = "sorun"
            elif takvim is not None and not self.motor.ders_engeli_istenir():
                tur, bitis = "takvim", takvim["bit"]
            elif elle["aktif"] and not self.motor.ders_engeli_istenir():
                tur, bitis = "elle", elle["bitis"]
            else:
                tur = "engelli"
            if tur == "takvim":
                metin = ROZET_METINLERI["takvim"].format(bas=takvim["bas"], bit=takvim["bit"])
            elif tur == "elle" and bitis:
                metin = ROZET_METINLERI["elle_sureli"].format(sayi=sayi, bitis=bitis, ek=saat_eki(bitis))
            elif tur == "elle":
                metin = ROZET_METINLERI["elle_suresiz"].format(sayi=sayi)
            else:
                metin = ROZET_METINLERI[tur].format(sayi=sayi)
        else:
            tur, metin = "kapali", ROZET_METINLERI["kapali"]
        return {"tur": tur, "sayi": sayi, "bitis": bitis, "metin": metin}

    # ---- kapatma akisi (30 sn + onay)
    def kapatma_baslat(self):
        return self.motor.kapatma_baslat()

    def kapatma_kalan_sn(self):
        return self.motor.kapatma_kalan_sn()

    def kapatma_mumkun(self):
        return self.motor.kapatma_turu() is not None

    def kapatma_metni(self):
        if self.motor.kapatma_turu() is None:
            return "Şu an engel yok; bu pencereyi kapatabilirsin."
        k = self.motor.kapatma_kalan_sn()
        if k > 0:
            return f"Engeli kapatmak için {k} sn bekleyelim. Bu arada derse dönmek istersen vazgeçebilirsin."
        return "Hazırsan onayla; engel yalnız bu ders için kalkar."

    def kapatma_onayla(self):
        ok = self.motor.kapatma_onayla()
        if ok:
            self._degisti()
        return ok

    def kapatma_iptal(self):
        self.motor.kapatma_iptal()

    BEKLEME_SN = mt.KAPATMA_BEKLEME_SN
