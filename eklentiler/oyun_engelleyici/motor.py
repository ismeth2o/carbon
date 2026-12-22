"""Oyun engelleyici karar motoru (Qt'siz, test edilebilir).

Kural (kullanici karari):
  engel GEREKLI  = eklenti ici anahtar acik
                   VE seviye Yuksek ("siki")  [ayar "yalniz_yuksek" kapaliysa Orta da]
                   VE bugun (mantiksal gun) gun_tamamlandi gelmemis VE hedef okunabildi, hedef > 0, yapilan < hedef
  engel AKTIF    = gerekli VE acil izin surmuyor
Hedef okunamazsa: ayni mantiksal gunde daha once okunmus ve bitmemis bir hedef varsa engel o son bilinen duruma gore
surer (gecici DB/servis hatasi engeli kaldirmaz); bugun hic okunamadiysa engel uygulanmaz (yanlislikla kapatma olmasin).

Gevsetme kurali (guvenlik taramasi 7, ajan07 B1; site engeli / saatli engeldeki kuralin karsiligi):
  engel GEREKLIYKEN engeli azaltan ayar (anahtari kapatma, yalniz_yuksek acma, uyari/izin suresi ya da hak artirma,
  listeden program cikarma) HEMEN uygulanmaz; `bekleyen_ayar` olarak tutulur ve engel gereksizlesince (hedef bitti,
  seviye degisti) ya da sonraki mantiksal gunde (gun degisti VE gercek zamanda gun baslangici gecti; saat dilimi
  oyunuyla one cekilemez) uygulanir. Sikilastiran degisiklik her zaman hemen gecerli; listeye ekleme de hemen.
Acil izin hakki: epoch zamanla son 24 saatte kullanilan izinler sayilir (B4; saat dilimi/tarih oyunu yenilemez).
"Kapatilamiyor" isareti program adina degil PID'e baglidir (B3): yonetici olarak acilan surec atlanir, ayni program
normal acilinca yine engellenir.

Sahte sistem adi (guvenlik 8): surecler nesnesi `sahte_sistem_surecleri()` ve `kapat_sahte(pid, exe)` sagliyorsa,
korumali bir sistem adi (explorer.exe ...) tasiyip Windows klasoru disindan calisan surecler de (listede olmasalar bile)
ayni uyari + kapatma akisina girer. Bunlar yalniz `kapat_sahte` ile kapatilir (yol, kapatma aninda yeniden dogrulanir).

Oyun klasoru (guvenlik incelemesi 2): surecler nesnesi `oyun_klasoru_surecleri()` ve `kapat_klasor(pid, exe)`
sagliyorsa, bilinen oyun kutuphanelerinin (Steam steamapps\\common + ek kutuphaneler, Epic Games, Riot Games, GOG,
EA, Ubisoft, XboxGames) altindan calisan her surec de ayni akisa girer: eslesme yalniz exe adina dayanmaz, adi
degistirilmis kopya ya da baslatici kapandiktan sonra calisan oyun da kapatilir (yol kapatma aninda yeniden dogrulanir).

Surec islemleri enjekte edilir: `surecler` nesnesi listele(adlar=None) -> [(pid, exe)] ve kapat(pid, exe) -> sonuc
saglar (gercek: surecler.WindowsSurecleri; testlerde sahte). Kayit (`kayitci`) ve olay yayini (`yayinci`) da enjekte.
"""
import logging
import os
import time
from datetime import date, datetime

from core.kilit_saglayicilari import KisitlamaSaglayici

from .motor_sabitleri import (  # noqa: F401
    VARSAYILAN_HEDEFLER, GORUNEN_ADLAR, YUKSEK, ORTA, TEKRAR_SN, RED_SINIRI, IZIN_PENCERE_SN, BEKLEYEN_METNI,
    GEVSEYEBILEN, OLAY_ADI, EYLEM_KAPATILDI, EYLEM_IZIN, EYLEM_KAPATILAMADI, SAYISAL, _hedef_listesi, gorunen_ad,
    _bool)
from .motor_ayar import AyarYonetimi
from .motor_izin import AcilIzin
from .motor_tarama import SurecTarama

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")


class EngelMotoru(AyarYonetimi, AcilIzin, SurecTarama):
    def __init__(self, ayarlar, durum_f=None, surecler=None, bugun_f=None, saat=time.time, kendi_pid=None,
                 kayitci=None, yayinci=None, sayac_f=None):
        self.ayarlar = ayarlar
        self._durum_f = durum_f or (lambda: None)
        self.surecler = surecler
        self._bugun_f = bugun_f or (lambda: date.today().isoformat())
        self._saat = saat
        self.kendi_pid = int(kendi_pid if kendi_pid is not None else os.getpid())
        self._kayitci = kayitci
        self._yayinci = yayinci
        self._sayac_f = sayac_f
        self.gerekli = False
        self.neden = "Henüz değerlendirilmedi."
        self.kalan_dk = None
        self._tarih = None
        self._seviye = None
        self._son_deneme = {}             # pid -> saat (kapatilamadi)
        self.bekleyen = {}                # pid -> exe (uyari penceresindekiler)
        self._sahte = set()               # bekleyenlerden sahte sistem adi tasiyanlarin PID'leri
        self._klasor = set()              # bekleyenlerden bilinen oyun klasorunden calisanlarin PID'leri
        self._son_bilinen_hedef = None    # (gun, hedef_dk, yapilan_dk): ayni gun okuma hatasinda engel kalkmaz
        self._red_sayac = {}              # pid -> (exe, erisim reddi sayisi)
        self._kapatilamiyor = {}          # pid -> exe: "kapatilamiyor" isaretli surecler (program adi DEGIL)
        self._red_gun = None              # isaretlerin ait oldugu mantiksal gun (gun degisince sifirlanir)
        self._bildirilen = set()          # {(gun, exe)}: kullaniciya bildirilmis programlar
        self._belirsiz = False            # son degerlendirmede seviye/hedef okunamadi mi
        self._bilgi_bekleyen = []         # kullaniciya bir kez bildirilecek gorunen adlar
        self._bellek_sayac = {}           # gun -> kapatilan sayisi (DB yoksa)
        self.kayitlar = []                # son olaylar (bellek, ust sinirli)

    @staticmethod
    def _normal(k, v):
        if k == "acik":
            return _bool(v, True)
        if k == "yalniz_yuksek":
            return _bool(v, True)
        if k == "hedefler":
            return _hedef_listesi(v)
        return EngelMotoru._sayi_normal(k, v)

    # ------------------------------------------------------------------ gun / karar
    def bugun(self):
        try:
            return str(self._bugun_f())
        except Exception as e:                       # noqa: BLE001
            _log.warning("mantıksal gün okunamadı: %s", e)
            return date.today().isoformat()

    def _durum(self):
        try:
            return self._durum_f() or {}
        except Exception as e:                       # noqa: BLE001
            _log.warning("durum okunamadı: %s", e)
            return {}

    def _sonuc(self, gerekli, neden, kalan_dk=None):
        self.gerekli, self.neden, self.kalan_dk = gerekli, neden, kalan_dk
        if not gerekli:
            self.bekleyen.clear()
        return gerekli

    def degerlendir(self, seviye=None):
        """Engel gerekli mi? Olaylarda (seviye/kilit/gun/hedef) ve gun degisince cagrilir. Donus: gerekli.
        Engel gereksizse (seviye/hedef okunamadigi icin degil) ya da sonraki mantiksal gun geldiyse bekleyen gevsetmeler
        uygulanir."""
        gerekli = self._karar(seviye)
        kayit = self._bekleyen_kayit()
        if kayit and kayit["degerler"] and ((not gerekli and not self._belirsiz) or self._vadesi_geldi(kayit)):
            self._bekleyenleri_uygula(kayit)
            gerekli = self._karar(seviye)
        elif kayit is not None and not kayit["degerler"] and self._get("bekleyen_ayar"):
            self._set("bekleyen_ayar", {})
        return gerekli

    def _karar(self, seviye=None):
        bugun = self.bugun()
        self._tarih = bugun
        self._belirsiz = False
        if not self.acik():
            return self._sonuc(False, "Oyun engelleyici kapalı.")
        d = self._durum()
        sev = seviye or d.get("seviye") or self._seviye
        self._seviye = sev
        if sev is None:
            self._belirsiz = True
        if sev not in self.izinli_seviyeler():
            return self._sonuc(False, "Seviye Yüksek değil." if self.yalniz_yuksek() else
                               "Seviye Orta ya da Yüksek değil.")
        if self._get("tamam_tarih") == bugun:
            return self._sonuc(False, "Bugünkü hedefe ulaşıldı.")
        h = d.get("hedef")
        hedef_dk = yapilan = None
        if h:
            try:
                hedef_dk, yapilan = int(h.get("hedef_dk") or 0), int(h.get("yapilan_dk") or 0)
            except (TypeError, ValueError, AttributeError):
                hedef_dk = yapilan = None
        if hedef_dk is None:
            self._belirsiz = True
            # Ayni mantiksal gunde hedef okunabilmis ve bitmemisse son bilinen durum korunur (gecici okuma hatasi /
            # servis hatasi engeli kaldirmasin). Bugun hic okunamadiysa eski davranis: engel uygulanmaz.
            son = self._son_bilinen_hedef
            if son and son[0] == bugun and son[1] > 0 and son[2] < son[1]:
                return self._sonuc(True, "Bugünkü hedef henüz bitmedi (son bilinen).", son[1] - son[2])
            return self._sonuc(False, "Bugünkü hedef okunamadı.")
        self._son_bilinen_hedef = (bugun, hedef_dk, yapilan)
        if hedef_dk <= 0:
            return self._sonuc(False, "Bugün için hedef yok.")
        if yapilan >= hedef_dk:
            return self._sonuc(False, "Bugünkü hedefe ulaşıldı.")
        return self._sonuc(True, "Bugünkü hedef henüz bitmedi.", hedef_dk - yapilan)

    def gun_tamamlandi(self, yuk=None):
        tarih = (yuk or {}).get("tarih") or self.bugun()
        self._set("tamam_tarih", str(tarih))
        return self.degerlendir()

    def engel_aktif(self):
        if self.bugun() != self._tarih:              # mantiksal gun degisti
            self.degerlendir()
        else:
            kayit = self._bekleyen_kayit()
            if kayit and kayit["degerler"] and self._vadesi_geldi(kayit):
                self.degerlendir()
        return self.gerekli and not self.izin_aktif()

    # ------------------------------------------------------------------ kayit
    def _kaydet(self, exe, pid, eylem):
        gun = self.bugun()
        satir = {"zaman": datetime.fromtimestamp(self._saat()).isoformat(timespec="seconds"), "gun": gun,
                 "exe": exe, "pid": pid, "eylem": eylem}
        self.kayitlar.append(satir)
        del self.kayitlar[:-200]
        if eylem == EYLEM_KAPATILDI:
            self._bellek_sayac[gun] = self._bellek_sayac.get(gun, 0) + 1
        if eylem == EYLEM_KAPATILAMADI:
            _log.warning("kapatılamadı (erişim reddi olabilir): %s pid=%s", exe, pid)
        try:
            if self._kayitci is not None:
                self._kayitci(dict(satir))
        except Exception as e:                       # noqa: BLE001
            _log.error("engel kaydı yazılamadı: %s", e)
        try:
            if self._yayinci is not None:
                self._yayinci(OLAY_ADI, {"exe": exe, "pid": pid, "eylem": eylem})
        except Exception as e:                       # noqa: BLE001
            _log.error("olay yayınlanamadı: %s", e)

    def bugunku_sayi(self):
        gun = self.bugun()
        bellek = self._bellek_sayac.get(gun, 0)
        if self._sayac_f is None:
            return bellek
        try:
            return max(bellek, int(self._sayac_f(gun) or 0))
        except Exception as e:                       # noqa: BLE001
            _log.warning("bugünkü sayı okunamadı: %s", e)
            return bellek


class OyunEngelSaglayici(KisitlamaSaglayici):
    """Kisitlama saglayicisi: cekirdek kilit_degisti / gun_tamamlandi'da cagirir. Karar motordadir (seviye + gunun
    hedefi); bu cagrilar yalniz yeniden degerlendirme tetikler. durum() gercek engel durumunu verir."""
    ad = "oyun_engelleyici"
    seviyeler = None                  # seviye suzgeci motorda (ayara gore Yuksek ya da Orta+Yuksek)

    def __init__(self, motor, degisti=None):
        super().__init__()
        self.motor = motor
        self._degisti = degisti

    def _yenile(self):
        self.motor.degerlendir()
        if self._degisti is not None:
            self._degisti()

    def etkinlestir(self, neden):
        self._neden = neden
        self._yenile()

    def devre_disi_birak(self):
        self._yenile()

    def durum(self):
        return {"etkin": bool(self.motor.engel_aktif()), "neden": self.motor.neden}
