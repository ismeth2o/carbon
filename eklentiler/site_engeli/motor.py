"""Site engeli karar motoru (Qt'siz, test edilebilir).

Kural:
  engel GEREKLI = ders oturumu suruyor (oturum_basladi .. oturum_bitti; duraklatma ve mola oturumu bitirmez) VE bu
                  oturumda engel elle (30 sn + onay) kapatilmadi VE (eklenti anahtari acik ve PC hedefli aktif site var
                  YA DA bu oturumda engel zaten basladi).
  Anlik durtuyle kapatilamasin: oturum surerken engeli AZALTAN degisiklik (anahtari kapama, siteyi pasif yapma/silme,
  hedefi Telefon yapma) OTURUM BITINCE gecerli olur: oturumda bir kez engellenen alanlar oturum sonuna dek kalir
  (etkin liste = oturum goruntusu U guncel PC listesi). Engeli ARTIRAN degisiklik hemen uygulanir.
  Gerekliyken yardimciya `engelle(alanlar, SURELI_IZIN_SN)` gider ve her YENILEME_SN'de yenilenir (sureli izin): uygulama
  kapanir/cokerse yardimci en gec SURELI_IZIN_SN sonra blogu kendisi kaldirir. Gerekli degilse `temizle`. Basarisiz
  gonderim (dosya o an kullanimda) bir sonraki yenilemede tekrarlanir.
  Oturum olayi gelmeden biten durumlar (gun sifirlama, oturumsuz mola): yenilemede mod "bos" ise oturum bitmis sayilir
  (bu oturumda mod bir kez "bos" disi goruldu ise; mod kaynagi hic bilgi vermiyorsa olaylara guvenilir).
  Oturumda engeli kapatmak: kapatma_baslat() -> KAPATMA_BEKLEME_SN geri sayim (monotonik saat) -> kapatma_onayla().
  Kapatma yalniz o oturum icindir; sonraki oturumda engel yeniden gelir.

Engel nedenleri (bir LISTE, bkz. nedenler()): "ders" (yukaridaki oturum kurali) + ayarda saklanan dersten bagimsiz
  nedenler (model.KALICI_KAYNAKLAR; simdilik "elle": kaydirarak baslatilan engel, sureli ya da suresiz). Herhangi bir
  neden varken "engel donemi" surer: azaltma kurali, oturum goruntusu ve sureli izin yenilemesi donem boyunca gecerlidir
  (ders bitse de elle engel suruyorsa azaltmalar engel bitince gecerli olur). 30 sn + onay YALNIZ ders nedenini kapatir;
  elle engel tek tikla hemen durur (elle_durdur; kullanici karari), ders engeli suruyorsa o aynen kalir.
  Elle engel uygulama yeniden acilinca (suresi dolmadiysa) devam eder; uygulama kapaninca ders gibi <=3 dk icinde kalkar.

Saatli engel (2026-12-12, "takvim" nedeni; takvim_f ile, kurallar services/takvim_engel_servisi.py): haftanin gunlerine
  saat pencereleri. Pencere icinde engel KENDILIGINDEN acilir ve donem surer (azaltma kurali gecerli). Pencere icinde
  "Site engelini kullan" anahtari kapali olsa da PC listesi engellenir (_liste_acik): saatli engeli durdurmanin yolu
  pencereyi kaldirmak/kisaltmaktir ve o da ertelenir (yarindan itibaren). 30 sn + onay yok (kapatilamaz); ders engeli
  kapatilsa da saatli engel kalir. Uygulama kapanirken / eklenti kapatilirken son engel pencere sonuna dek (en fazla
  istemci.EN_UZUN_IZIN_SN = 15 dk) gider.
  Iki saat (tur 7, core/guvenli_saat.py): pencere duvar saatiyle YA DA surec basindan monotonik tahminle icindeyse
  surer; saati pencere disina almak engeli bitirmez. Tahminle bulunan pencerenin bas/bit anlari duvar saatine
  cevrilir (kalan sure gercek sureyle ayni kalir; yardimci duvar saatiyle calisir).
"""
import logging
import time

from core import guvenli_saat as gs

from . import alanlar as al
from . import istemci as ist
from . import model as md
from . import uygulama_izi as uiz

_log = logging.getLogger("derstakip.eklenti.site_engeli")

SURELI_IZIN_SN = 180
YENILEME_SN = 60
KAPATMA_BEKLEME_SN = 30
BOS_MOD = "bos"
OTURUMSUZ_OLABILEN_MODLAR = ("mola", "ihtiyac", "asim")   # oturum_makinesi bu modlara ders oturumu olmadan da girer
# Mod kaynagi hic bilgi vermiyorsa (durum_api ana sayfayi bulamiyor: mod hep "bos") olay gelmeden biten oturum
# (gun sifirlama) engeli kapanisa dek birakmasin diye ust sinir.
MODSUZ_EN_UZUN_OTURUM_SN = 6 * 3600
ELLE_EN_UZUN_DK = 24 * 60                            # sureli elle engel ust siniri (suresiz ayri secenek)


def _bool(v, varsayilan):
    return md._bool(v, varsayilan)


class SiteEngelMotoru:
    def __init__(self, ayarlar, istemci=None, saat=time.time, mod_f=None, oturum_var_f=None, monoton=None,
                 takvim_f=None, iki_saat=None):
        """saat: duvar saati (bitis zamani). monoton: kapatma geri sayimi icin; verilmezse gercek saatte
        time.monotonic, enjekte saatte (testler) ayni saat kullanilir. mod_f: () -> durum_api mod metni (yoksa None).
        oturum_var_f: () -> aktif ders oturumu var mi (acilista mola/asim/ihtiyac ayrimi icin).
        takvim_f: (epoch sn) -> suren saatli engel penceresi {bas_an, bit_an, bas, bit, gun} | None.
        iki_saat: saatli engel icin iki saat (oku() -> Okuma); verilmezse duvar = saat, monotonik = self._monoton
        (gercek saatte time.monotonic; enjekte saatte ayni saat: iki saat tek saate iner)."""
        self.ayarlar = ayarlar
        self.liste = md.SiteListesi(ayarlar)
        self.liste.yukselt()                         # eski kayit (gruplardan once) -> veri_surumu 2; siteler aynen
        self.istemci = istemci if istemci is not None else ist.YardimciIstemcisi(saat=saat)
        self._saat = saat
        self._monoton = monoton or (time.monotonic if saat is time.time else saat)
        self._mod_f = mod_f
        self._oturum_var_f = oturum_var_f
        self._takvim_f = takvim_f
        self._iki_saat = iki_saat if iki_saat is not None else gs.IkiSaat(duvar=saat, monoton=self._monoton)
        self._takvim_onbellek = (None, None)         # (epoch sn, pencere): ayni saniyede tek okuma
        self.oturum_aktif = False
        self.elle_kapali = False                     # bu oturumda kullanici onayla kapatti
        self._mod_goruldu = False                    # bu oturumda mod "bos" disi okundu mu
        self._oturum_alanlari = []                   # bu oturumda engellenen alanlar (azaltma oturum sonunda)
        self._oturum_siteler = {}                    # site x cihaz goruntusu: kimlik -> {ad, pc, telefon}
        self._kapatma_baslangic = None
        self._oturum_baslangic = None                # monotonik
        self._birakildi = False                      # uygulama kapandi / eklenti kaldirildi
        self.engel_gonderildi = False                # yardimcida engel var sayilir (son basarili komut engelle)
        self._temizle_bekliyor = False               # basarisiz temizle: yenilemede tekrar
        self.bitis_zamani = None
        self._son_alanlar = None
        self.neden = "Henüz değerlendirilmedi."
        self.yenilendi_f = None                      # () -> None; her yenile() sonunda
        self.iz = uiz.UygulamaIzi(ayarlar, saat=saat)   # G15 K05: "uygulanamadi" araliklari

    # ------------------------------------------------------------------ ayar
    def acik(self):
        try:
            return _bool(self.ayarlar.get("acik") if self.ayarlar is not None else None, True)
        except Exception as e:                       # noqa: BLE001
            _log.warning("ayar okunamadı: %s", e)
            return True

    def _liste_acik(self):
        """PC listesi engellenebilir mi: anahtar acik YA DA saatli engel penceresi suruyor."""
        return self.acik() or self.takvim_penceresi() is not None

    def acik_ayarla(self, v):
        try:
            self.ayarlar.set("acik", bool(v))
        except Exception as e:                       # noqa: BLE001
            _log.warning("ayar yazılamadı: %s", e)
        self.uygula()

    # ------------------------------------------------------------------ oturum olaylari
    def _oturumu_sifirla(self, aktif):
        self.oturum_aktif = aktif
        self.elle_kapali = False
        self._mod_goruldu = False
        if not self._kalici_nedenler() and self.takvim_penceresi() is None:   # elle/saatli suruyorsa goruntu korunur
            self._goruntuyu_sifirla()
        self._oturum_baslangic = self._monoton() if aktif else None

    def _goruntuyu_sifirla(self):
        self._oturum_alanlari = []
        self._oturum_siteler = {}
        self._kapatma_baslangic = None

    # ------------------------------------------------------------------ engel nedenleri
    def _kalici_nedenler(self):
        """Ayardaki, suresi dolmamis dersten bagimsiz nedenler ([{kaynak, bitis, baslangic}])."""
        return self.liste.nedenler(int(self._saat()))

    def takvim_penceresi(self):
        """Suren saatli engel penceresi | None (takvim_f yoksa ya da okunamazsa None)."""
        if self._takvim_f is None:
            return None
        simdi = int(self._saat())
        if self._takvim_onbellek[0] == simdi:
            return self._takvim_onbellek[1]
        p = self._takvim_sor(simdi)
        if p is None:
            try:
                tahmin = int(self._iki_saat.oku().tahmin)
            except Exception as e:                   # noqa: BLE001
                _log.warning("iki saat okunamadı: %s", e)
                tahmin = simdi
            if abs(tahmin - simdi) > gs.UYUSMA_SN:  # saat degistirilmis: gercek sureye gore suren pencere
                q = self._takvim_sor(tahmin)
                if q is not None:
                    fark = simdi - tahmin               # duvar saatine cevir: kalan sure ayni kalir
                    p = dict(q, bit_an=int(q["bit_an"]) + fark, saat_tutarsiz=True)
                    if q.get("bas_an") is not None:
                        p["bas_an"] = int(q["bas_an"]) + fark
        self._takvim_onbellek = (simdi, p)
        return p

    def _takvim_sor(self, an):
        try:
            p = self._takvim_f(an)
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel okunamadı: %s", e)
            return None
        if p is not None and not (isinstance(p, dict) and int(p.get("bit_an") or 0) > an):
            return None
        return p

    def takvim_degisti(self):
        """Saatler degisti (PC ya da telefon): karar hemen yeniden verilir."""
        self._takvim_onbellek = (None, None)
        sonuc = self.uygula(zorla=True)
        if self.yenilendi_f is not None:             # arayuzler (ListeSunucusu.tazele) ve telefon DNS haberdar olsun
            try:
                self.yenilendi_f()
            except Exception as e:                   # noqa: BLE001
                _log.warning("saatli engel bildirimi başarısız: %s", e)
        return sonuc

    def ders_engeli_istenir(self):
        """Ders nedeni: oturum suruyor ve bu ders icin kapatilmadi."""
        return bool(self.oturum_aktif and not self.elle_kapali)

    def nedenler(self):
        """Suren engel nedenleri: [{"kaynak": "ders"|"takvim"|"elle"|..., "bitis": epoch sn|None}] (ders bitisi
        bilinmez: None; takvim bitisi = pencere sonu)."""
        sonuc = [{"kaynak": md.KAYNAK_DERS, "bitis": None}] if self.ders_engeli_istenir() else []
        p = self.takvim_penceresi()
        if p is not None:
            sonuc.append({"kaynak": md.KAYNAK_TAKVIM, "bitis": int(p["bit_an"])})
        return sonuc + [{"kaynak": n["kaynak"], "bitis": n["bitis"]} for n in self._kalici_nedenler()]

    def _donem(self):
        """Engel donemi suruyor mu (en az bir neden var)?"""
        return self.ders_engeli_istenir() or self.takvim_penceresi() is not None or bool(self._kalici_nedenler())

    def _donem_guncelle(self):
        """Suresi dolan kalici nedenleri siler; donem bittiyse goruntuyu sifirlar."""
        self.liste.suresi_dolanlari_temizle(int(self._saat()))
        if not self._donem():
            self._goruntuyu_sifirla()

    def elle_neden(self):
        return self.liste.neden_bul(md.KAYNAK_ELLE, int(self._saat()))

    def elle_baslat(self, sure_dk=None):
        """Dersten bagimsiz engeli baslatir. sure_dk None = suresiz; int 1..ELLE_EN_UZUN_DK. Suren elle engel yalniz
        UZATILABILIR (kisaltmak engeli azaltir: 30 sn + onay yolu). Donus: (True, "") | (False, neden_kodu)
        neden_kodu: "gecersiz_sure" | "kisaltma". Kurulum/liste kontrolleri sunucuda (kullanici metni orada)."""
        if sure_dk is not None and (isinstance(sure_dk, bool) or not isinstance(sure_dk, int)
                                    or not 1 <= sure_dk <= ELLE_EN_UZUN_DK):
            return False, "gecersiz_sure"
        simdi = int(self._saat())
        bitis = None if sure_dk is None else simdi + sure_dk * 60
        self._donem_guncelle()
        eski = self.elle_neden()
        if eski is not None and (eski["bitis"] is None or (bitis is not None and bitis <= eski["bitis"])):
            return False, "kisaltma"
        self.liste.neden_ekle(md.KAYNAK_ELLE, bitis, eski["baslangic"] if eski and eski["baslangic"] else simdi)
        self.uygula()
        return True, ""

    def elle_durdur(self):
        """Elle nedenini HEMEN kaldirir (30 sn yok). Ders engeli suruyorsa o (ve ders azaltma kurali) aynen kalir;
        ders yoksa engel donemi biter, elle surerken yapilan azaltmalar hemen gecerli olur. Donus: kaldirildi mi."""
        ok = self.liste.neden_kaldir(md.KAYNAK_ELLE)
        if ok:
            self.uygula()
        return ok

    def kapatma_turu(self):
        """30 sn + onay akisi yalniz ders engeli icindir: "ders" | None (elle engel elle_durdur ile durur)."""
        return md.KAYNAK_DERS if self.ders_engeli_istenir() and self.gerekli()[0] else None

    def _mod(self):
        if self._mod_f is None:
            return None
        try:
            return self._mod_f() or BOS_MOD
        except Exception as e:                       # noqa: BLE001
            _log.warning("mod okunamadı: %s", e)
            return None

    def oturum_basladi(self, _yuk=None):
        self._oturumu_sifirla(True)
        self._mod_gozlemle()
        return self.uygula()

    def oturum_bitti(self, _yuk=None):
        self._oturumu_sifirla(False)
        return self.uygula()

    def _mod_gozlemle(self):
        """Oturumdayken mod'a bakar; bu oturumda 'bos' disi gorulduyse ve simdi 'bos' ise oturum bitmis sayilir."""
        if not self.oturum_aktif:
            return
        mod = self._mod()
        if (not self._mod_goruldu and mod in (None, BOS_MOD) and self._oturum_baslangic is not None
                and self._monoton() - self._oturum_baslangic > MODSUZ_EN_UZUN_OTURUM_SN):
            _log.info("oturum durumu bilinemiyor ve %s sn geçti: engel kaldırılıyor", MODSUZ_EN_UZUN_OTURUM_SN)
            self._oturumu_sifirla(False)
            return
        if mod is None:
            return
        if mod != BOS_MOD:
            self._mod_goruldu = True
        elif self._mod_goruldu:
            _log.info("oturum olayı gelmeden mod boş: engel kaldırılıyor")
            self._oturumu_sifirla(False)

    def _acilista_oturum_var_mi(self):
        mod = self._mod()
        if mod is None or mod == BOS_MOD:
            return False
        if mod in OTURUMSUZ_OLABILEN_MODLAR:
            if self._oturum_var_f is None:
                return False
            try:
                return bool(self._oturum_var_f())
            except Exception as e:                   # noqa: BLE001
                _log.warning("aktif oturum okunamadı: %s", e)
                return False
        return True

    def uygulama_acildi(self, _yuk=None):
        """Kaliciyla geri yuklenen oturum (P1) olay yayinlamadan surebilir; eklenti oturum ortasinda da acilabilir."""
        if not self.oturum_aktif and self._acilista_oturum_var_mi():
            self._oturumu_sifirla(True)
            self._mod_goruldu = True
            return self.uygula(zorla=True)
        return self.uygula(zorla=True)

    def gun_degisti(self, _yuk=None):
        """Mantiksal gun degisti: mod bilinmiyor ya da 'bos' ise oturum bitmis sayilir (olay gelmeden biten oturum)."""
        if self.oturum_aktif and self._mod() in (None, BOS_MOD):
            self._oturumu_sifirla(False)
        return self.uygula()

    def birak(self, _yuk=None):
        """Uygulama kapanirken / eklenti kapatilirken (bir kez). Oturum suruyorsa engel HEMEN kalkmaz: son bir yenileme
        (bitis = simdi + SURELI_IZIN_SN) gider, yardimci sure dolunca blogu kendisi kaldirir. Oturum yoksa temizle."""
        if self._birakildi:
            return False
        try:
            gerek, self.neden = self.gerekli()
            if gerek:
                self._engel_gonder(self.etkin_alanlar(), kapanis=True)
            else:
                self._temizle_gonder()
        except Exception as e:                       # noqa: BLE001
            _log.exception("kapanışta yardımcıya iletilemedi: %s", e)
            gerek = False
        self.iz.kapanis()
        self._birakildi = True
        return gerek

    uygulama_kapaniyor = birak

    # ------------------------------------------------------------------ karar
    def etkin_alanlar(self):
        """Yardimciya gidecek liste: oturumda engellenmis alanlar (oturum boyunca kalir) + guncel PC listesi."""
        guncel = self.liste.pc_alanlari() if self._liste_acik() else []
        if not (self._donem() and self._oturum_alanlari):
            return guncel
        return al.genislet(list(self._oturum_alanlari) + [a for a in guncel if a not in self._oturum_alanlari])

    def bekleyen_azaltma_var_mi(self):
        """Oturumda engeli azaltan bir degisiklik oturum sonunu bekliyor mu?"""
        if not (self._oturum_alanlari and self._donem()):
            return False
        guncel = set(self.liste.pc_alanlari() if self._liste_acik() else [])
        return any(a not in guncel for a in self._oturum_alanlari)

    def gerekli(self):
        ders = self.ders_engeli_istenir()
        takvim = self.takvim_penceresi() is not None
        if not ders and not takvim and not self._kalici_nedenler():
            if not self.oturum_aktif:
                return False, "Ders yok."
            return False, "Bu ders için engeli kapattın."
        suruyor = "Ders sürüyor." if ders else "Saatli engel sürüyor." if takvim else "Engel sürüyor."
        if self._oturum_alanlari:
            if self.bekleyen_azaltma_var_mi():
                bitince = "Ders bitince" if ders and not takvim and not self._kalici_nedenler() else "Engel bitince"
                return True, f"{suruyor[:-1]}; azalttığın siteler için: {bitince} geçerli olacak."
            return True, suruyor
        if not self._liste_acik():
            return False, "Site engeli kullanılmıyor."
        if not self.liste.pc_alanlari():
            return False, "Bilgisayar için etkin site yok."
        return True, suruyor

    def uygula(self, zorla=False):
        """Karari yardimciya iletir. zorla: ayni durumda da yeniden gonder. Donus: engel gerekli mi."""
        self._donem_guncelle()
        self._telefon_goruntusu()
        gerek, self.neden = self.gerekli()
        if self._birakildi:                          # kapanistan sonra yardimciya bir sey gonderilmez
            return gerek
        try:
            if gerek:
                alanlar = self.etkin_alanlar()
                if zorla or not self.engel_gonderildi or alanlar != self._son_alanlar:
                    self._engel_gonder(alanlar)
            elif zorla or self.engel_gonderildi or self._temizle_bekliyor:
                self._temizle_gonder()
        except Exception as e:                       # noqa: BLE001
            _log.exception("yardımcıya iletilemedi: %s", e)
        return gerek

    def _izin_suresi(self, kapanis=False):
        """Sureli izin: SURELI_IZIN_SN; yalniz sureli neden(ler) (elle sureli, saatli) varsa en gec bitisi asmaz
        (yardimci bitiste blogu kendisi kaldirir; istemci en az 30 sn gonderir).
        kapanis: uygulama kapaniyor / eklenti kapatiliyor - saatli engel suruyorsa son izin pencere sonuna dek gider
        (istemci en fazla EN_UZUN_IZIN_SN'ye kirpar): kapatmak saatli engeli hemen kaldirmaz."""
        simdi = int(self._saat())
        p = self.takvim_penceresi()
        if kapanis and p is not None:
            return max(SURELI_IZIN_SN if self.ders_engeli_istenir() else 1,
                       min(ist.EN_UZUN_IZIN_SN, int(p["bit_an"]) - simdi))
        if self.ders_engeli_istenir():
            return SURELI_IZIN_SN
        bitisler = [n["bitis"] for n in self._kalici_nedenler()] + ([int(p["bit_an"])] if p is not None else [])
        if not bitisler or None in bitisler:
            return SURELI_IZIN_SN
        return max(1, min(SURELI_IZIN_SN, max(bitisler) - simdi))

    def _engel_gonder(self, alanlar, kapanis=False):
        if self._donem():
            for a in alanlar:                        # oturum goruntusu: yalniz buyur
                if a not in self._oturum_alanlari:
                    self._oturum_alanlari.append(a)
            if self._liste_acik():
                for s in self.liste.siteler():
                    if s["aktif"] and al.hedef_pc_mi(s["hedef"]):
                        self._goruntuye_yaz(s, "pc")
        sure = self._izin_suresi(kapanis)
        ok = self.istemci.engelle(alanlar, sure)
        if ok:
            self.engel_gonderildi = True
            self._temizle_bekliyor = False
            self._son_alanlar = alanlar
            self.bitis_zamani = int(self._saat()) + sure
        else:
            self._son_alanlar = None                 # sonraki uygula/yenilemede yeniden gonderilir
        return ok

    def _temizle_gonder(self):
        if self.istemci.temizle():
            self.engel_gonderildi = False
            self._temizle_bekliyor = False
            self.bitis_zamani = None
            self._son_alanlar = None
        else:
            self._temizle_bekliyor = True            # engel_gonderildi degismez: yenilemede tekrar denenir

    def yenile(self):
        """Zamanlayicidan (her YENILEME_SN): engel suruyorsa sureli izni uzatir; bekleyen temizlemeyi tekrarlar.
        Sonra yenilendi_f (varsa; ListeSunucusu.tazele) cagrilir: durum degistiyse arayuzler haberdar olur."""
        sonuc = self._yenile()
        if self.yenilendi_f is not None:
            try:
                self.yenilendi_f()
            except Exception as e:                   # noqa: BLE001
                _log.warning("yenileme bildirimi başarısız: %s", e)
        return sonuc

    def _yenile(self):
        if self._birakildi:
            return False
        self._mod_gozlemle()
        self._donem_guncelle()
        self._telefon_goruntusu()
        gerek, self.neden = self.gerekli()
        if not gerek:
            self._iz_gozlemle(False, None, None)
            return self.uygula()
        kod = self._yardimci_kodu()                  # bir onceki istegin sonucu (yeni istekten ONCE okunur)
        ok = None
        try:
            ok = bool(self._engel_gonder(self.etkin_alanlar()))
        except Exception as e:                       # noqa: BLE001
            _log.exception("süreli izin yenilenemedi: %s", e)
        self._iz_gozlemle(True, kod, ok)
        return True

    def _yardimci_kodu(self):
        f = getattr(self.istemci, "yardimci_durumu", None)
        if f is None:
            return None
        try:
            return (f() or {}).get("kod")
        except Exception:                            # noqa: BLE001
            return None

    def _iz_gozlemle(self, gerekli, kod, ok):
        """G15 K05: yardimci kurulu degilse ya da durumu bilinmiyorsa iz uretilmez."""
        if gerekli and kod is None:
            return
        try:
            self.iz.gozlemle(gerekli, kod, ok)
        except Exception as e:                       # noqa: BLE001
            _log.warning("uygulanamadı izi yazılamadı: %s", e)

    def uygulanamadi_metni(self):
        try:
            return uiz.kart_metni(self.iz.kayitlar(), self._saat())
        except Exception:                            # noqa: BLE001
            return ""

    def liste_degisti(self):
        return self.uygula()

    def sinir_asildi(self):
        """PC listesi genisletilince yardimcinin alan sinirini (600) asiyor mu? (sondaki siteler engellenmez)"""
        ham = [a for s in self.liste.siteler() if s["aktif"] and al.hedef_pc_mi(s["hedef"]) for a in s["alanlar"]]
        return len(al.genislet(ham, sinir=None)) > al.EN_FAZLA_ALAN

    # ------------------------------------------------------------------ oturumda kapatma (30 sn + onay)
    def kapatma_baslat(self):
        if self.kapatma_turu() is None:
            return False
        if self._kapatma_baslangic is None:
            self._kapatma_baslangic = self._monoton()
        return True

    def kapatma_kalan_sn(self):
        if self._kapatma_baslangic is None:
            return KAPATMA_BEKLEME_SN
        gecen = self._monoton() - self._kapatma_baslangic
        if gecen < 0:                                # saat geri gitti (enjekte saat): sayac bastan, 30'u asmaz
            self._kapatma_baslangic = self._monoton()
            gecen = 0
        return max(0, min(KAPATMA_BEKLEME_SN, int(round(KAPATMA_BEKLEME_SN - gecen))))

    def kapatma_bekliyor(self):
        return self._kapatma_baslangic is not None

    def kapatma_iptal(self):
        self._kapatma_baslangic = None

    def kapatma_onayla(self):
        """Geri sayim dolduysa ders engelini bu ders icin kaldirir (elle engel suruyorsa o kalir). Donus: True/False."""
        if self._kapatma_baslangic is None or self.kapatma_kalan_sn() > 0 or self.kapatma_turu() is None:
            return False
        self.elle_kapali = True
        self._kapatma_baslangic = None
        if not self._kalici_nedenler() and self.takvim_penceresi() is None:
            self._goruntuyu_sifirla()
        self.uygula()
        return True

    # ------------------------------------------------------------------ durum
    def kurulu_mu(self):
        try:
            return bool(self.istemci.kurulu_mu())
        except Exception:                            # noqa: BLE001
            return False

    def engel_aktif(self):
        return self.gerekli()[0]

    def paylasim_ozeti(self):
        """Asama 2 icin: {aktif, bitis_zamani, liste, surum, nedenler, gruplar} (telefon hedefli siteler). Ag ucu yok.
        liste girdisi {ad, alanlar, grup: grup kimligi|None}; gruplar [{kimlik, ad}] (kullanici gruplari, sirali).
        Oturumda telefon icin azaltilan siteler (bekleyen) oturum sonuna dek listede kalir (grubu korunur; silinen
        sitenin grubu None)."""
        bekleyen = {k: v for k, v in self.bekleyen_cihazlar().items() if v["telefon"]}
        aktif = (self._liste_acik() or bool(bekleyen)) and self._donem()
        bitis = int(self._saat()) + self._izin_suresi() if aktif else None
        ozet = self.liste.paylasim_ozeti(aktif, bitis)
        ozet["nedenler"] = self.nedenler()
        ozet["gruplar"] = [{"kimlik": g["kimlik"], "ad": g["ad"]} for g in self.liste.gruplar()]
        if bekleyen:
            if not self._liste_acik():
                ozet["liste"] = []
            uye = self.liste.grup_eslemesi()
            ozet["liste"] += [{"ad": v["ad"], "alanlar": list(v["alanlar"]), "grup": uye.get(k)}
                              for k, v in bekleyen.items()]
        return ozet

    # ------------------------------------------------------------------ site x cihaz goruntusu (arayuz icin)
    def _goruntuye_yaz(self, s, cihaz):
        g = self._oturum_siteler.setdefault(s["kimlik"], {"ad": s["ad"], "alanlar": list(s["alanlar"]),
                                                          "hazir": s.get("hazir"), "pc": False, "telefon": False})
        g[cihaz] = True

    def _telefon_goruntusu(self):
        """Oturumda (elle kapatilmadiysa, anahtar acikken) telefona giden siteleri goruntuye yazar (Asama 1'de
        telefon ucu yok; azaltma kurali ayni olsun diye tutulur)."""
        if not self._donem() or self._birakildi or not self._liste_acik():
            return
        for s in self.liste.siteler():
            if s["aktif"] and al.hedef_telefon_mu(s["hedef"]):
                self._goruntuye_yaz(s, "telefon")

    def bekleyen_cihazlar(self):
        """Oturumda azaltilan ama oturum sonuna dek engelli kalan site x cihaz: {kimlik: {ad, alanlar, pc, telefon}}
        (yalniz en az bir cihazi bekleyenler; silinmis siteler de dahil)."""
        if not self._oturum_siteler or not self._donem():
            return {}
        acik = self._liste_acik()
        simdi = {s["kimlik"]: s for s in self.liste.siteler()}
        sonuc = {}
        for k, g in self._oturum_siteler.items():
            s = simdi.get(k)
            pc_simdi = bool(acik and s and s["aktif"] and al.hedef_pc_mi(s["hedef"]))
            tel_simdi = bool(acik and s and s["aktif"] and al.hedef_telefon_mu(s["hedef"]))
            b = {"pc": g["pc"] and not pc_simdi, "telefon": g["telefon"] and not tel_simdi}
            if b["pc"] or b["telefon"]:
                sonuc[k] = {"ad": g["ad"], "alanlar": list(g["alanlar"]), "hazir": g.get("hazir"), "silindi": s is None, **b}
        return sonuc
