"""Telefon esitleme: ayar + eslestirme + sunucu yasam dongusu (ANA is parcacigi) ve ana is parcacigi koprusu.

Sunucu YALNIZ su kosullarin hepsinde calisir: ayar acik, eslesmis telefon / gecerli eslestirme kodu / onay bekleyen
telefon var, yerel ozel IP var, Windows ag profili "Ozel". denetle() (~2 sn) degisiklikte durdurur / yeniden kurar.
Ag/profil denetimi site_engeli/dns_sunucu.py'deki fonksiyonlarla yapilir (tek yer).

Eslestirme (tam tanim: docs/sozlesme-esitleme.md §3): PC'de kod (5 dk) -> telefon kod anahtariyla imzali
iki istek gonderir: 1) taahhut C (telefonun gecici acik anahtarlarini gizler) -> PC yeni gecici B'yi doner; 2) A ve r
acilir -> PC C'yi dogrular, K_kok ve 6 haneli kodu turetir. Telefon 6 haneyi gosterir; kullanici onu PC kartina YAZAR ve
"Onayla"ya basar. PC 6 haneyi gostermez: onaylamak icin telefonun ekranini gormek gerekir. Kodu (20 karakter) goren biri
araya girmeye calisirsa, taahhut yuzunden iki taraftan birinin degerini gormeden kendi degerini sabitlemek zorundadir:
6 haneyi tutturma olasiligi 10^-6, PC'de tek deneme (yanlis kod her seyi iptal eder). Ayni kodla ikinci bir cihaz
gelirse (ayni istegin tekrari disinda) her sey iptal (409). Tek adimli eski telefon govdesi 400 surum_eski alir ve kartta
"telefonu guncelle" uyarisi cikar. Onaysiz aday anahtarla her istek 403 onay_bekliyor.

Kesinlesme (docs/sozlesme-esitleme.md §4): yeniden eslesmenin durumu TEK alanda, acik bir Evre ile tutulur ve yalniz
_gecis() ile (IZINLI_GECISLER tablosuna gore) degisir:
  YOK         yeniden eslesme yok (esli ya da degil).
  KESINLESME  "Onayla": yeni anahtar bellekte ESLI, eski ONCEKI; diske bir sey yazilmaz. ONCEKI anahtarin ERISIMI YOKTUR
              (onunla gelen her istek bos 401): kayip/calinti eski telefon onaydan itibaren hicbir sey okuyamaz ya da
              yazamaz. Telefon onay yoklamasini yeni anahtarla yapar; PC ilk 2xx'ten ONCE yeni anahtari diske yazar ->
              TEYIT. KESINLESME_SN icinde gelmezse (ya da yeni kod / Vazgec) eski eslesmeye donulur -> YOK.
  TEYIT       yeni anahtar kalici; telefonun anahtari kasasina yazdigini gosteren yoklama DISI istek bekleniyor. Eski
              anahtar diskte "onceki_eslesme" olarak, erisimsiz ve SURESIZ tutulur: yalniz taninir. Teyit gelince eski
              biter -> YOK. Ilk eslesmede de beklenir: KESINLESME_SN + TEYIT_PAYI_SN icinde gelmezse kartta
              UYARI_ILK_TEYITSIZ (eslesme silinmez).
  KARAR       teyit gelmeden KESINLESME_SN gecti ve eski anahtarla dogrulanan (ama reddedilen) istek geldi: telefon onay
              yoklamasinin cevabini alamamis ve elinde yalniz eski anahtar kalmis olabilir, ya da eski telefon hala
              aciktir. PC kendiliginden karar vermez ve eski anahtari zamanla KESMEZ (telefonun tek anahtari olabilir):
              kartta sorulur: "Onceki telefona don" (eski anahtar yeniden esli, yeni eslesme biter) ya da "Oncekini kes".
              Teyit gelirse yeni eslesme kalir, eski biter.
Telefon "teyit gerekli" bayragini kasasinda kalici tutar ve teyidi gidene dek her esitlemede once onu gonderir.
Eslesmis bir telefon varken yeni kod uretilince kartta UYARI_KAYIP: onaylayinca onceki telefonun erisimi hemen kapanir.

Tekrar oynatma ve yeniden acilis: kimlik.Dogrulayici'nin nonce defteri bellektedir. Temiz kapanista (durdur) son
2 * ZAMAN_PAYI_SN'nin nonce'lari ayara (AYAR_DEFTER) yazilir ve acilista TEK KEZ okunup silinir; defter yoksa (cokme,
elektrik kesintisi) diskten yuklenen anahtar icin acilis penceresi acilir (kimlik.Dogrulayici.acilis_anahtarlari): onceki
calismada kabul edilmis bir istek yeniden oynatilamaz, telefon en cok ~1 dk "mesgul" alir.

Ayarlar (eklenti.telefon_esitleme.*): acik (bool), anahtar_v2_dpapi (K_kok, DPAPI ile sarili, base64), cihaz_adi,
son_ip, eslesme (ISO), son_esitleme (ISO), onceki_eslesme ({anahtar, cihaz_adi, son_ip, eslesme, zaman, karar}; yalniz teyit
beklenirken), nonce_defteri (temiz kapanista; acilista okunup silinir). Surum 1 eslesmesi ("anahtar_dpapi", 0.1'in duz "anahtar"i) acilista
SILINIR: telefon yeniden eslestirilir (kartta kisa bilgi).
"""
import hmac
import logging
import threading
import time

from eklentiler.site_engeli import dns_sunucu as dns

from . import ag
from . import gizli
from . import kimlik as km
from . import olaylar as ol
from .denetleyici_sabitler import (  # noqa: F401
    AYAR_ACIK, AYAR_ANAHTAR, AYAR_ESLESME, AYAR_SON, AYAR_CIHAZ, AYAR_SON_IP, AYAR_ONCEKI, AYAR_DEFTER,
    AYAR_SON_ENGEL, ESKI_ANAHTARLAR, ESLESTIR_YOLU, TAAHHUT_ALANLARI, ACMA_ALANLARI, ESKI_ALANLAR,
    ESLESME_YOKLAMA_YOLU, _ESKI, _TAAHHUT, _ACMA, CIHAZ_ADI_EN_UZUN, UYARI_YENI_SURUM, UYARI_IKI_CIHAZ,
    UYARI_KOD_TUTMADI, UYARI_KALICI_DEGIL, UYARI_TAMAMLANMADI, UYARI_ESKI_TELEFON, UYARI_TAAHHUT, UYARI_KAYIP,
    UYARI_KARAR, UYARI_ILK_TEYITSIZ, KESINLESME_SN, TEYIT_PAYI_SN, DAMGA_YAZMA_SN, _DAMGALAR, DOGRULAMA_HANE,
    KOPRU_ZAMAN_ASIMI, _TZ, _LOOPBACK, HATA_AG, HATA_GENEL, HATA_PROFIL, HATA_KAPI, Evre, IZINLI_GECISLER, _iso)
from .kopru import AnaKopru, DarArayuz  # noqa: F401
from .denetleyici_kayit import AyarKaydi
from .denetleyici_teyit import TeyitEvreleri
from .denetleyici_protokol import EslestirmeProtokolu
from .denetleyici_sunucu import SunucuYasami

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


class Denetleyici(AyarKaydi, TeyitEvreleri, EslestirmeProtokolu, SunucuYasami):
    """ayarlar: baglam.ayarlar; servis: EsitlemeServisi. Diger parametreler testler icin enjeksiyon
    (koru_f/coz_f: anahtar sarma, varsayilan Windows DPAPI)."""

    def __init__(self, ayarlar, servis, saat=time.time, ip_f=dns.yerel_ip, ag_f=dns.yerel_ag, profil_f=dns.ag_profili,
                 adres=None, portlar=ag.PORTLAR, kesif_portu=ag.KESIF_PORTU, kopru=None, pc_adi=None,
                 koru_f=gizli.koru, coz_f=gizli.coz, olay_kaydi=None):
        self.ayarlar = ayarlar
        self.servis = servis
        self.saat = saat
        self._ip_f, self._ag_f, self._profil_f = ip_f, ag_f, profil_f
        self._adres, self._portlar, self._kesif_portu = adres, portlar, kesif_portu
        self._koru, self._coz = koru_f, coz_f
        self.kopru = kopru if kopru is not None else AnaKopru()
        self.pc_adi = ag._pc_adi(pc_adi)
        self.dogrulayici = km.Dogrulayici(saat=saat)
        self.sunucu = None
        self.hata = None
        self.uyari = None                            # eslestirme sirasinda kisa bilgi (iki cihaz denedi vb.)
        self.ip = self.ag = None
        self.kod = None                              # gosterilen (bicimli) kod; bitince/kullanilinca None
        self.kod_bitis = None
        self.aday = None                             # {"ad", "ip", "bitis"}: onay bekleyen telefon
        self._aday_anahtar = None
        self._taahhut = None                         # 1. adimi gelmis, acilmamis eslestirme (ad, C, gecici B)
        # Yeniden eslesme: evre + o evrenin verisi (modul notu "Kesinlesme"); yalniz _gecis degistirir.
        self._evre = Evre.YOK
        self._yeniden = None                         # KESINLESME: {anahtar, onceki, ad, ip, bitis}
                                                     # TEYIT/KARAR: {onceki, sarili, ad, ip, eslesme, zaman, kalici, uyarildi}
        self._gecici_kimlik = None                   # diske yazilamayan (DPAPI) yeni eslesmenin {ad, ip, eslesme}'i
        self._profil_okunamadi = 0                   # calisirken art arda okunamayan ag profili
        # Her basarili istekte ayara (SQLite commit, ana is parcacigi) yazmak yerine damga bellekte tutulur, ayara en cok
        # DAMGA_YAZMA_SN'de bir (ve kapanista) yazilir. Okuyanlar bellektekini gorur.
        self._damga_bellek = {}                      # anahtar -> ISO (ayara henuz yazilmamis olabilir)
        self._damga_yazildi = {}                     # anahtar -> son yazma (saat())
        self.dinleyiciler = []
        self._kapaniyor = threading.Event()
        if any(self._get(k) is not None for k in ESKI_ANAHTARLAR):   # surum 1 eslesmesi: tamamen silinir
            for k in ESKI_ANAHTARLAR + (AYAR_ESLESME, AYAR_SON, AYAR_CIHAZ, AYAR_SON_IP, AYAR_SON_ENGEL, AYAR_ONCEKI):
                self._set(k, None)
            self.uyari = UYARI_YENI_SURUM
            _log.info("eski sürüm eşleşmesi silindi; yeniden eşleştirme gerekiyor")
        self.dogrulayici.anahtar_ayarla(self._kayitli_anahtar())
        self._onceki_yukle()
        self._defter_yazildi = False
        self._acilis_penceresi()
        # Yeniden eslesme ve engel surerken sessizlik izi (mantik olaylar.py'de)
        self.olaylar = olay_kaydi if olay_kaydi is not None else ol.OlayKaydi(ayarlar, saat)
        if self.esli_mi():
            self.olaylar.esli_goruldu()
        # Telefonun bildirdigi engel kirilmalari ayni olay seridinde (servis yeni olanlari verir)
        if hasattr(servis, "engel_olay_dinleyici"):
            servis.engel_olay_dinleyici = getattr(self.olaylar, "engel_kirildi", None)

    def evre(self):
        return self._evre

    def acik(self):
        v = self._get(AYAR_ACIK, False)
        return v is True or v in (1, "1", "true", "True")

    def acik_ayarla(self, v):
        self._set(AYAR_ACIK, bool(v))
        if not v:
            self._eslestirmeyi_sifirla()
        self.baslat()
        self._bildir()

    def _bildir(self):
        for fn in list(self.dinleyiciler):
            try:
                fn()
            except Exception as e:                   # noqa: BLE001
                _log.warning("telefon kartı yenilenemedi: %s", e)

    # ---- eslesme bilgisi
    def esli_mi(self):
        return self.dogrulayici.esli_mi()

    def _kimlik(self, alan, ayar):
        if self._evre is Evre.KESINLESME:
            return self._yeniden[alan]
        if not self.esli_mi():
            return None
        if self._gecici_kimlik is not None:          # yeni eslesme diske yazilamadi: bellektekini goster
            return self._gecici_kimlik[alan]
        return self._get(ayar)

    def cihaz_adi(self):
        return self._kimlik("ad", AYAR_CIHAZ)

    def son_ip(self):
        return self._kimlik("ip", AYAR_SON_IP)

    def kesinlesme_bekliyor(self):
        """Onaylandi, telefonun yeni anahtarla ilk istegi bekleniyor mu (sure dolduysa once geri alinir)."""
        self._sureleri_denetle()
        return self._evre is Evre.KESINLESME

    def teyit_bekliyor(self):
        """Kesinlesti ama telefonun yeni anahtari yazdigi henuz teyit edilmedi (TEYIT ya da KARAR)."""
        self._sureleri_denetle()
        return self._evre in (Evre.TEYIT, Evre.KARAR)

    def karar_bekliyor(self):
        """Eski anahtarla hala istek geliyor ve yeni telefon teyit etmedi: kartta kullaniciya sorulur."""
        self._sureleri_denetle()
        return self._evre is Evre.KARAR

    def eslesme_zamani(self):
        if self.esli_mi() and self._gecici_kimlik is not None and self._evre is not Evre.KESINLESME:
            return self._gecici_kimlik["eslesme"]
        return self._get(AYAR_ESLESME)

    def son_esitleme(self):
        return self._damga_oku(AYAR_SON)

    def son_engel_esitlemesi(self):
        """Sessizlik izi icin: son /v2/engel cevabi (2xx/503). Anahtar hic yazilmamissa (eski kurulum) son_esitleme."""
        return ol.sessizlik_esitlemesi(self._damga_oku, self.son_esitleme())

    # ---- eslestirme akisi: kod -> POST /v2/eslestir (hibrit) -> PC'de onay
    def eslestirme_baslat(self):
        """Yeni 5 dk'lik kod uretir (onceki kod/aday iptal). Donus: bicimli kod. Kod ag uzerinden gonderilmez ve
        kalici anahtar olmaz; yalniz DH eslestirme istegini dogrular."""
        self._eslestirmeyi_sifirla()
        kod = km.kod_uret()
        self.kod_bitis = self.saat() + km.KOD_SURESI_SN
        self.dogrulayici.bekleyen_ayarla(km.kod_anahtari(kod), self.kod_bitis)
        self.kod = km.kod_bicimle(kod)
        self.uyari = self._kayip_uyarisi()
        self.baslat()
        self._bildir()
        return self.kod

    def _kayip_uyarisi(self):
        """Eslesmis telefon varken yeni eslestirme: onaylayinca onceki telefonun erisimi hemen kapanir."""
        return UYARI_KAYIP if self.esli_mi() else None

    def _eslestirmeyi_sifirla(self, uyari=None):
        self._geri_al()                              # kesinlesmemis onay varsa onceki eslesmeye donulur
        self._taahhut_birak()
        self.dogrulayici.bekleyen_ayarla(None)
        self.dogrulayici.aday_ayarla(None)
        self.kod = self.kod_bitis = self.aday = None
        self._aday_anahtar = None
        self.uyari = uyari

    def kod_kalan_sn(self):
        if self.kod is None:
            return 0
        kalan = int(self.kod_bitis - self.saat())
        if kalan <= 0 or not self.dogrulayici.bekleyen_var():
            self.kod, self.kod_bitis = None, None
            self._taahhut_birak()                    # kod bitti: acilmamis taahhut da biter
            return 0
        return kalan

    def _taahhut_birak(self):
        t, self._taahhut = self._taahhut, None
        if t is not None:
            self._dene(t["ec"].kapat)

    def aday_bekliyor(self):
        if self.aday is not None and not self.dogrulayici.aday_var():
            self.aday, self._aday_anahtar = None, None   # 5 dk icinde onaylanmadi
        return self.aday is not None

    def eslestirme_iptal(self, bildir=True):
        self._eslestirmeyi_sifirla()
        self.baslat()
        if bildir:
            self._bildir()

    def reddet(self):
        """Onay bekleyen telefonu reddeder; kod da iptal (yeniden denemek icin yeni kod gerekir)."""
        self.eslestirme_iptal()

    @staticmethod
    def dogrulama_normalle(metin):
        """Kullanicinin yazdigi 6 haneli kod -> '012345' | None (bosluk/tire atilir; tam 6 ASCII rakam)."""
        if not isinstance(metin, str):
            return None
        k = "".join(ch for ch in metin if ch not in " -\t")
        return k if len(k) == DOGRULAMA_HANE and all("0" <= ch <= "9" for ch in k) else None

    def onayla(self, girilen=None):
        """Onay bekleyen telefonu eslesmis cihaz yapar; onceki anahtarin erisimi HEMEN kapanir (yalniz taninir). Telefon
        yeni anahtarla gelince kesinlesir, KESINLESME_SN icinde gelmezse onceki eslesmeye donulur (modul notu). girilen: kullanicinin
        TELEFONDAN okuyup yazdigi 6 haneli kod. Eksik/bicimsiz -> False (hicbir sey degismez; kart dugmeyi zaten
        acmaz). Bicimi dogru ama tutmuyor -> TEK denemede her sey iptal (UYARI_KOD_TUTMADI), False.
        Donus: basarili mi."""
        if not self.aday_bekliyor() or self._aday_anahtar is None:
            return False
        kod = self.dogrulama_normalle(girilen)
        if kod is None:
            return False
        if not hmac.compare_digest(kod.encode("ascii"), str(self.aday.get("dogrulama") or "").encode("ascii")):
            self._eslestirmeyi_sifirla(UYARI_KOD_TUTMADI)
            _log.info("telefon eşleşmesi reddedildi: doğrulama kodu tutmadı")
            self.baslat()
            self._bildir()
            return False
        anahtar, aday = self._aday_anahtar, self.aday
        if self._evre in (Evre.TEYIT, Evre.KARAR):
            self._gecis(Evre.YOK)                    # onceki bir yeniden eslesmenin eski anahtari biter
        self._eslestirmeyi_sifirla()                 # (KESINLESME'deyse once geri alinir: onceki = son kalici anahtar)
        onceki = self.dogrulayici.anahtar()
        # Yeni anahtar hemen esli (telefonun onay yoklamasi gecsin); eski anahtar erisimsiz ONCEKI. Ayarlara henuz HICBIR
        # SEY yazilmaz: PC bu arada kapanirsa eski eslesme aynen acilir (telefon da yeniyi yazmamistir).
        self.dogrulayici.anahtar_ayarla(anahtar)
        self._gecis(Evre.KESINLESME, {"anahtar": anahtar, "onceki": onceki, "ad": aday["ad"], "ip": aday["ip"],
                                      "bitis": self.saat() + KESINLESME_SN})
        _log.info("telefon eşleşmesi onaylandı; telefonun yeni anahtarla gelmesi bekleniyor")
        self.baslat()
        self._bildir()
        return True

    def _kesinlestir(self):
        """Telefon yeni anahtarla dogrulanmis istek yapti (ve 2xx alacak): yeni anahtar kalici olur -> TEYIT. Eski
        eslesme silinmez, "onceki_eslesme" olarak diske yazilir ve telefon teyit edene dek erisimsiz olarak taninir
        (kullanici "Onceki telefona don" diyebilsin). DPAPI yeni anahtari saramazsa diskteki ESKI kayda hic dokunulmaz:
        yeni eslesme yalniz bu oturumda gecerlidir, uygulama yeniden acilinca eski eslesme aynen gelir."""
        k = self._yeniden
        sarili = self._koru(k["anahtar"])
        onceki = k["onceki"]
        eski_sarili = self._koru(onceki) if onceki is not None and sarili is not None else None
        simdi = self.saat()
        teyit = {"onceki": onceki, "sarili": eski_sarili, "ad": self._kalici_cihaz_adi(), "ip": self._get(AYAR_SON_IP),
                 "eslesme": self._get(AYAR_ESLESME), "zaman": simdi,
                 "kalici": sarili is not None and eski_sarili is not None, "uyarildi": False}
        if sarili is None:
            _log.warning("anahtar diske yazılamadı (DPAPI yok); eşleşme yalnız bu oturumda geçerli")
            self._gecici_kimlik = {"ad": k["ad"], "ip": k["ip"], "eslesme": _iso(simdi)}
            if onceki is None:                       # ilk eslesme: korunacak eski kayit yok
                self._set(AYAR_ANAHTAR, None)
        else:
            self._gecici_kimlik = None
            self._set(AYAR_ANAHTAR, sarili)
            self._set(AYAR_CIHAZ, k["ad"])
            self._set(AYAR_SON_IP, k["ip"])
            self._set(AYAR_ESLESME, _iso(simdi))
            self._set(AYAR_SON, None)
            self._set(AYAR_SON_ENGEL, None)
        self._gecis(Evre.TEYIT, teyit)
        self.uyari = UYARI_KALICI_DEGIL if sarili is None else None
        if self._dene(self.olaylar.eslesti) is not None:
            _log.info("telefon yeniden eşleşti")
        _log.info("telefon eşleşti")

    def _kalici_cihaz_adi(self):
        """Diskteki (son kalici) eslesmenin cihaz adi (yeniden eslesmede onceki telefonun adi)."""
        return self._gecici_kimlik["ad"] if self._gecici_kimlik is not None else self._get(AYAR_CIHAZ)

    def eslestirmeyi_kaldir(self):
        """Anahtari siler: eski telefon artik baglanamaz (kesinlesmemis onay da, onceki anahtar da)."""
        if self._evre is not Evre.YOK:
            self._gecis(Evre.YOK)
        self._gecici_kimlik = None
        self.dogrulayici.anahtar_ayarla(None)
        for k in (AYAR_ANAHTAR, AYAR_ESLESME, AYAR_SON, AYAR_CIHAZ, AYAR_SON_IP, AYAR_SON_ENGEL, AYAR_ONCEKI):
            self._set(k, None)
        self.eslestirme_iptal(bildir=False)
        self._bildir()

    # ---- istek (sunucu is parcacigi -> ana is parcacigi)
    def _isle(self, metot, yol, govde, tur, anahtar, ip=None, saat_farki=0):
        """saat_farki: PC saati - istegin dogrulanmis zaman damgasi (ag_isleyici; oturum zamanlari PC saatine cevrilir)."""
        hazir = None
        if tur == km.BEKLEYEN and (metot, yol) == ("POST", ESLESTIR_YOLU):
            hazir = self.eslestirme_hesapla(govde, anahtar)      # bu (istek) is parcaciginda
        try:
            return self.kopru.cagir(lambda: self._ana_isle(metot, yol, govde, tur, anahtar, ip, hazir, saat_farki),
                                    iptal=self._kapaniyor)
        except TimeoutError:
            return 503, {"hata": "mesgul"}
        finally:
            if hazir is not None and hazir[0] == _TAAHHUT:
                t = self._taahhut
                if t is None or t["ec"] is not hazir[3]:
                    self._dene(hazir[3].kapat)   # uretilen gecici anahtar kullanilmadi (tekrar / iptal / 401)

    def _ana_isle(self, metot, yol, govde, tur, anahtar, ip=None, hazir=None, saat_farki=0):
        if self._sureleri_denetle():
            self._bildir()
        tur = self.dogrulayici.guncel_tur(anahtar)   # kuyruktayken onaylanmis / iptal edilmis olabilir
        if tur is None:
            return 401, None
        if tur == km.BEKLEYEN:                       # kod anahtari YALNIZ eslestirme istegi icin
            if (metot, yol) != ("POST", ESLESTIR_YOLU):
                return 401, None
            sonuc = self._eslestir_istegi(hazir, ip, anahtar)
            self._bildir()
            return sonuc
        if tur == km.ADAY:
            return 403, {"hata": "onay_bekliyor"}
        if yol == ESLESTIR_YOLU:
            return 409, {"hata": "zaten_esli"}
        yoklama = yol == ESLESME_YOKLAMA_YOLU
        durum, nesne = self.servis.isle(metot, ag.DURUM_YOLU if yoklama else yol, govde, saat_farki)
        if 200 <= durum < 300 and tur == km.ESLI:
            if self._evre is Evre.KESINLESME and hmac.compare_digest(self._yeniden["anahtar"], anahtar):
                self._kesinlestir()                  # telefon bu 2xx'i alinca yeni anahtari yazar
            if not yoklama:
                self._teyit_et()                     # yoklama disi istek: telefon anahtari yazmis
            # Son IP yalniz ESLI anahtarla gelen basarili istekten alinir.
            if ip and ip != self.son_ip():
                if self._gecici_kimlik is not None:
                    self._gecici_kimlik["ip"] = ip
                elif self._evre is not Evre.KESINLESME:
                    self._set(AYAR_SON_IP, ip)
        if 200 <= durum < 300:
            self._damga(AYAR_SON, self.saat())
        if ol.engel_cevabi_mi(yol, durum):
            self._damga(AYAR_SON_ENGEL, self.saat())
        self._bildir()
        return durum, nesne

    def denetle(self, *_a):
        onceki = (self.calisiyor(), self.hata, self.kod, self.aday is not None, self._evre, self.uyari)
        self._sureleri_denetle()
        self.kod_kalan_sn()
        self.aday_bekliyor()
        self.baslat()
        olay = self._dene(self.olaylar.denetle, self.esli_mi(), self.son_engel_esitlemesi(),
                          ol.engel_nedenleri(getattr(self.servis, "api", None)))
        if olay or (self.calisiyor(), self.hata, self.kod, self.aday is not None, self._evre,
                    self.uyari) != onceki:
            self._bildir()
