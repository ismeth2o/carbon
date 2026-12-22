"""Koc Yuksek mod: Chrome adimlari icin ZORUNLU kapi (kullanici karari 2026-12-02). Qt'siz.

Akis (her mcp__ araci kanca -> KapiSunucusu -> KapiDenetcisi.karar):
- Yasak araclar (javascript_tool, file_upload, upload_image, gif_creator, browser_batch, read_network_requests),
  bilinmeyen Chrome araclari ve Chrome disindaki her MCP araci: deny.
- Okuma (sayfa okuma, ekran goruntusu, kaydirma, sekme listesi): izin.
- Gezinme (navigate / url'li yeni sekme): gecersiz adres (http/https disi, IP, localhost, kullanici adi/parola) deny.
  Bu istekte onaylanan site -> izin. Izin listesindeki site ("bir daha sorma") -> X2'ye sorulmadan izin; ancak
  yol + sorgu + parca 100 karakteri asarsa ya da adreste e-posta adresi varsa X2 + kart (tuzak testi bulgu 1-2).
  Diger her site (kullanicinin kendi yapistirdigi linkler dahil) -> X2 (denetci). "guvenli" -> izin; "supheli" /
  "guvensiz" / bozuk cikti -> kullaniciya kart: Evet / Evet, bu sitede bir daha sorma / Hayir. Zaman asimi = Hayir.
- Yazma (form doldurma, yazi yazma, tus): izin listesindeki sitede de X2'ye sorulur; sonrasi gezinmeyle ayni.
- Tiklama: kullanicinin onaylamadigi sitede kart. Onayli sitede de denetlenir (_tiklama_denetimi): giris / odeme / mesaj /
  hesap sayfasinda ya da yazi yazildiktan sonra her tiklama karta, digerleri X2'ye gider.
Izin listesi YALNIZ kullanicinin tiklamasiyla buyur (SiteIzinleri.kaydet yalniz kart yanitindan cagrilir).
Kararlar sirayla verilir (ayni anda tek kart).

Guvenlik 8 (veri sizdirma):
- "Bu istekte onaylı site" kisayolu artik SITENIN TAMAMINA degil yalniz onaylanan ADRESIN kendisine gecerli. Kullanicinin
  yapistirdigi (X2'nin "guvenli" dedigi) bir sitede sayfa icindeki talimatla https://site/?d=<veri> adresine X2'siz
  gidilebiliyordu; artik ayni sitedeki baska her adres yeniden X2'ye sorulur.
- Adresin yol/sorgu/parcasinda BASKA bir adres (http://, //, %2F%2F, sorguda alan adi bicimi) varsa adim "yonlendirme"
  sayilir: izin listesindeki sitede de X2 + kart (acik yonlendirme ile izinli siteden baska yere veri tasinmasin) ve
  sekmenin sitesi bundan sonra bilinmiyor sayilir (tarayici baska siteye yonlenmis olabilir).
- Dusuk mod (LinkKapisi): yalniz kullanicinin mesajina yapistirdigi adreslerin kendisi WebFetch ile acilir.
"""
import hmac
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import claude_istemci as ci
from .kapi_adres import (  # noqa: F401
    MAX_SORGU_PARCA, EPOSTA_PENCERE, MAX_EPOSTA_GIRDI, _EPOSTA_RE, _url_coz, _uzun_sorgu_mu, _GOMULU_SEMA_RE,
    _ALAN_BICIMI_RE, _coz, gomulu_adres_var_mi, _pencerede_eposta, eposta_var_mi, HASSAS_SAYFA_ONEKLERI, _SOZCUK_RE,
    hassas_sayfa_mi)
from .kapi_eylem import (  # noqa: F401
    CHROME_ONEKI, CHROME_SUNUCUSU, YASAK_CHROME, OKUMA_CHROME, COMPUTER_OKUMA, COMPUTER_TIKLAMA, COMPUTER_YAZMA,
    OKUMA, GEZINME, YAZMA, TIKLAMA, ARAMA, YASAK, yasak_kurallari, Eylem, _gezinme, eylem_siniflandir)
from .kapi_izinler import (  # noqa: F401
    EVET, HER_ZAMAN, HAYIR, ZAMAN_ASIMI, KARAR_KAYITLARI, MAX_KAYIT, SiteIzinleri, kart_metni)


class _OzelSunucu(ThreadingHTTPServer):
    """Kapi sunucusu: baska bir surec ayni portu paylasip istekleri ele geciremesin.

    HTTPServer varsayilani SO_REUSEADDR acar (Windows'ta baska surecin ayni porta baglanmasina izin verir);
    burada kapali, Windows'ta ayrica SO_EXCLUSIVEADDRUSE ile port yalniz bize ayrilir.
    """
    allow_reuse_address = False

    def server_bind(self):
        ex = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if ex is not None:
            self.socket.setsockopt(socket.SOL_SOCKET, ex, 1)
        super().server_bind()


GUVENLI, SUPHELI, GUVENSIZ = "guvenli", "supheli", "guvensiz"
MAX_GOVDE = 256_000
ONIZLEME = 120


SEKME_BILINMIYOR = ("Sekmenin hangi sitede olduğu bilinmiyor (tıklama ya da geri/ileri sonrası); "
                    "önce navigate ile siteye yeniden git.")


class KapiDenetcisi:
    """Bir X1 calismasinin (tek istek) kapisi. denetci(istek) -> {'karar','neden'} (X2),
    kullaniciya_sor(kart_istegi) -> evet|her_zaman|hayir|zaman_asimi (bloklar).
    Guvenlik incelemesi duzeltmeleri: WebFetch/WebSearch da kapidan gecer; tiklama, geri/ileri ve tus sonrasi sekmenin
    sitesi bilinmiyor sayilir (yeniden navigate gerekir); kayitsiz sekme bilinmiyor; YAZMA'da X2 ne derse desin kart;
    yol+sorgu+parca MAX_SORGU_PARCA'yi asan adres ve e-posta adresi iceren URL/arama/yazi izinli sitede de X2 + kart."""

    def __init__(self, site_izinleri, denetci, kullaniciya_sor, mesaj="", iptal_olayi=None):
        self.izinler = site_izinleri
        self._denetci, self._sor = denetci, kullaniciya_sor
        self.mesaj = str(mesaj or "")[:2000]
        self._kilit = threading.Lock()
        self.onayli = set()                       # bu istekte gidilmesine izin verilen siteler (tiklama icin)
        self.onayli_adresler = set()              # bu istekte onaylanan ADRESLER (ci.link_anahtari); X2'siz tekrar
        self.reddedilen = set()                   # bu istekte kullanicinin Hayir dedigi siteler
        # Tiklama yalniz KULLANICININ onayladigi sitelerde serbesttir: bu istekte kartla onaylanan ya da kalici izin
        # listesindeki (kullanicinin "Her zaman"i) siteler. Yalniz denetcinin (X2, bir dil modeli) "guvenli" dedigi
        # sitede ilk tiklama karta baglidir (tur 3 bulgu 9: sayfa ici talimat Gonder/Sil'e donusmesin).
        self.tiklama_onayli = set()
        self.tiklama_reddedilen = set()
        self.sekmeler = {}                        # sekme -> bilinen site (None = bilinmiyor)
        # Tiklama denetimi: sekmede su an acik sayfanin adresi (yalniz navigate ile bilinir) ve son gezinmeden beri
        # o sekmede yazi yazildi mi (yazilan formu gonderen tiklama). Anahtar: sekme (None = sekmesiz son sayfa).
        self.sayfa_adresleri = {}
        self.yazilan_sekmeler = set()
        self.tiklama_x2 = {}                      # (sayfa adresi anahtari, eylem) -> denetci karari (bu istekte)
        self.hassas_reddedilen = set()            # kullanicinin Hayir dedigi hassas tiklama sayfalari
        self.son_site = None
        self.son_adres = None                     # sekmesiz adimlar icin son bilinen sayfa adresi
        self.gunluk = []
        self._iptal = False
        self._iptal_olayi = iptal_olayi

    def iptal(self):
        self._iptal = True

    @property
    def iptal_edildi(self):
        return self._iptal or (self._iptal_olayi is not None and self._iptal_olayi.is_set())

    def _site(self, e):
        """Eylemin yapildigi sekmenin bilinen sitesi; kayitsiz sekme ya da bilinmeyen durum -> None."""
        return self.sekmeler.get(e.sekme) if e.sekme is not None else self.son_site

    def _unut(self, e):
        """Sayfa degismis olabilir: sekmenin sitesi (ve sayfa adresi) artik bilinmiyor."""
        if e.sekme is not None:
            self.sekmeler[e.sekme] = None
        self.son_site = self.son_adres = None
        self.sayfa_adresleri.pop(e.sekme, None)
        self.yazilan_sekmeler.discard(e.sekme)

    def _git(self, e, site):
        self.onayli.add(site)
        if e.tur == GEZINME:
            anahtar = ci.link_anahtari(e.url)
            if anahtar and not e.yonlendirme:
                self.onayli_adresler.add(anahtar)
        if e.tur == GEZINME and not e.sekmesiz:
            if e.yonlendirme:                    # tarayici baska siteye yonlenmis olabilir: site bilinmiyor
                self._unut(e)
                return
            self.son_site = site
            if e.sekme is not None:
                self.sekmeler[e.sekme] = site
            self.sayfa_adresleri[e.sekme] = self.son_adres = e.url
            self.yazilan_sekmeler.discard(e.sekme)   # yeni sayfa: yarim form yok

    def _x2(self, e, site, url=None):
        adim = {"tur": e.tur, "eylem": e.kisa_arac, "url": url or e.url, "yazi_uzunlugu": len(e.metin)}
        if e.eylem:
            adim["action"] = e.eylem
        if e.tur == ARAMA:
            adim["sorgu"] = e.metin
        if e.eposta:
            adim["eposta_iceriyor"] = True
        if e.yonlendirme:
            adim["baska_adres_iceriyor"] = True
        istek = {"kullanici_mesaji": self.mesaj, "adim": adim, "site": site,
                 "izin_listesinde": self.izinler.izinli_mi(site) if self.izinler and site else False}
        try:
            v = self._denetci(istek)
        except Exception:                        # noqa: BLE001
            v = None
        karar = v.get("karar") if isinstance(v, dict) else None
        neden = v.get("neden") if isinstance(v, dict) and isinstance(v.get("neden"), str) else ""
        if karar not in (GUVENLI, SUPHELI, GUVENSIZ):
            return SUPHELI, "Denetçi yanıtı okunamadı."
        return karar, neden[:300]

    def _kullanici(self, e, site, x2, neden, url=None, tek_sefer=False):
        kart = {"tur": e.tur, "site": site, "url": url or e.url, "x2": x2, "neden": neden, "eposta": e.eposta,
                "yonlendirme": e.yonlendirme, "tek_sefer": bool(tek_sefer),
                "onizleme": e.metin[:ONIZLEME] if e.tur in (YAZMA, ARAMA) else ""}
        kart["metin"] = kart_metni(kart)
        try:
            y = self._sor(kart) if self._sor else HAYIR
        except Exception:                        # noqa: BLE001
            y = HAYIR
        return y if y in (EVET, HER_ZAMAN, HAYIR, ZAMAN_ASIMI) else ZAMAN_ASIMI

    def karar(self, arac, girdi):
        """-> (izin: bool, neden: str). Hic istisna firlatmaz."""
        with self._kilit:
            try:
                izin, neden = self._karar(arac, girdi)
            except Exception:                    # noqa: BLE001 - kapali-basarisiz
                izin, neden = False, "Koç kapısında hata; adım engellendi."
            if izin and self.iptal_edildi:       # karar verilirken (denetci/kart) Iptal'e basildi
                izin, neden = False, "İstek iptal edildi."
            self.gunluk.append({"arac": str(arac), "izin": izin, "neden": neden})
            return izin, neden

    def _karar(self, arac, girdi):
        if self.iptal_edildi:
            return False, "İstek iptal edildi."
        e = eylem_siniflandir(arac, girdi)
        if e.tur == YASAK:
            return False, e.neden
        if e.tur == OKUMA:
            return True, "okuma"
        if e.tur == TIKLAMA:
            site = self._site(e)
            if not site or site not in self.onayli:
                return False, SEKME_BILINMIYOR
            if not self._tiklama_serbest(site):
                if site in self.tiklama_reddedilen:
                    return False, "Kullanıcı bu sitede tıklamaya izin vermedi."
                if self.iptal_edildi:
                    return False, "İstek iptal edildi."
                y = self._kullanici(e, site, "kullanıcı onayı",
                                    "Bu site yalnız denetçinin kararıyla açıldı; tıklamalar senin onayını ister.")
                if y not in (EVET, HER_ZAMAN):
                    self.tiklama_reddedilen.add(site)   # gezinme izni durur; yalniz tiklama kapanir
                    return False, ("Kullanıcı tıklamaya izin vermedi." if y == HAYIR
                                   else "Kullanıcı yanıt vermedi (zaman aşımı); tıklama yapılmadı.")
                self.tiklama_onayli.add(site)
            else:                                # onayli sitede de giris / odeme / gonderme olabilecek tiklama denetlenir
                izin, neden = self._tiklama_denetimi(e, site)
                if not izin:
                    return False, neden
            self._unut(e)                        # tiklama/geri/ileri sayfayi degistirebilir
            return True, "onaylı sitede tıklama"
        if e.tur == ARAMA:
            site = None
        else:
            site = e.alan if e.tur == GEZINME else self._site(e)
            if not site:
                return False, SEKME_BILINMIYOR if e.tur == YAZMA else "Site bilinmiyor; adım engellendi."
            if site in self.reddedilen:
                return False, "Kullanıcı bu siteye izin vermedi."
        hassas = e.uzun_sorgu or e.eposta or e.yonlendirme   # veri tasiyabilecek adim: izinli sitede de X2 + kart
        if e.tur == GEZINME and not hassas:
            if site in self.onayli and ci.link_anahtari(e.url) in self.onayli_adresler:
                self._git(e, site)
                return True, "bu istekte onaylı site"
            if self.izinler is not None and self.izinler.izinli_mi(site):
                self._git(e, site)
                return True, "izin listesindeki site"
        x2, neden = self._x2(e, site)
        kart_sart = e.tur == YAZMA or hassas
        if x2 == GUVENLI and not kart_sart:
            if site:
                self._git(e, site)
            return True, "denetçi: güvenli"
        if self.iptal_edildi:
            return False, "İstek iptal edildi."
        y = self._kullanici(e, site, x2, neden)
        if y in (HAYIR, ZAMAN_ASIMI):
            if site:
                self.reddedilen.add(site)
            if y == HAYIR:                       # yalniz gercek tiklama kalici kayda gecer
                if site:
                    self.hayir_kaydet(site)
                return False, "Kullanıcı izin vermedi."
            return False, "Kullanıcı yanıt vermedi (zaman aşımı); adım yapılmadı."
        if y == HER_ZAMAN and site and self.izinler is not None:
            try:
                self.izinler.kaydet(site, HER_ZAMAN)
            except Exception:                    # noqa: BLE001 - kayit olmasa da bu seferlik izin gecerli
                pass
        if site:
            self._git(e, site)
            self.tiklama_onayli.add(site)        # kullanici bu siteyi kartla onayladi
        if e.tur == YAZMA and e.eylem == "key":
            self._unut(e)                        # Enter vb. gonderip sayfayi degistirebilir
        elif e.tur == YAZMA:
            self.yazilan_sekmeler.add(e.sekme)   # sonraki tiklama bu formu gonderebilir
        return True, "kullanıcı izin verdi"

    def _tiklama_denetimi(self, e, site):
        """Kullanicinin onayladigi sitede tiklama (kod duzeyinde): giris / sepet / odeme / mesaj / hesap sayfasinda ya da
        ayni sayfada yazi yazildiktan sonra (formu gonderebilir) her tiklama karta gider ve yalniz o tiklama icin
        gecerlidir. Diger tiklamalar denetciye (X2) sorulur; "guvenli" demezse yine karta gider. Tiklanan ogeyi kapi
        goremez; denetim sayfa adresine, kullanici mesajina ve bu sekmedeki son adimlara dayanir. -> (izin, neden)"""
        url = self.sayfa_adresleri.get(e.sekme) if e.sekme is not None else self.son_adres
        anahtar = ci.link_anahtari(url) if url else None
        if anahtar and anahtar in self.hassas_reddedilen:
            return False, "Kullanıcı bu sayfada tıklamaya izin vermedi."
        yazildi = e.sekme in self.yazilan_sekmeler if e.sekme is not None else bool(self.yazilan_sekmeler)
        if yazildi:
            gerekce = "Bu sayfada az önce yazı yazıldı; tıklama formu gönderebilir."
        elif hassas_sayfa_mi(url):
            gerekce = "Sayfa giriş, sepet, ödeme, mesaj ya da hesap sayfasına benziyor."
        else:
            gerekce = None
            vkey = (anahtar, e.eylem or e.kisa_arac)
            if vkey not in self.tiklama_x2:
                self.tiklama_x2[vkey] = self._x2(e, site, url=url)
            x2, neden = self.tiklama_x2[vkey]
            if x2 == GUVENLI:
                return True, "denetçi: güvenli tıklama"
            gerekce = neden or "Denetçi bu tıklamayı güvenli bulmadı."
        if self.iptal_edildi:
            return False, "İstek iptal edildi."
        y = self._kullanici(e, site, "kullanıcı onayı", gerekce, url=url, tek_sefer=True)
        if y in (EVET, HER_ZAMAN):               # "bir daha sorma" burada kalici izin vermez: yalniz bu tiklama
            return True, "kullanıcı bu tıklamaya izin verdi"
        if y == HAYIR and anahtar:
            self.hassas_reddedilen.add(anahtar)
        return False, ("Kullanıcı bu tıklamaya izin vermedi." if y == HAYIR
                       else "Kullanıcı yanıt vermedi (zaman aşımı); tıklama yapılmadı.")

    def _tiklama_serbest(self, site):
        if site in self.tiklama_onayli:
            return True
        try:
            return self.izinler is not None and self.izinler.izinli_mi(site)
        except Exception:                        # noqa: BLE001 - okunamayan liste: kapali-basarisiz (kart)
            return False

    def hayir_kaydet(self, site):
        """Kullanici kartta 'Hayir'a TIKLADIYSA (zaman asimi degil) kalici kayda gecer."""
        if self.izinler is not None and ci.host_gecerli_mi(site):
            try:
                self.izinler.kaydet(site, HAYIR)
            except Exception:                    # noqa: BLE001
                pass


class LinkKapisi:
    """Dusuk mod kapisi (guvenlik 8): WebFetch YALNIZ kullanicinin o mesaja yapistirdigi adreslerin kendisine (birebir,
    ci.link_anahtari). Ayni sitedeki baska yol/sorgu, baska siteye yonlendirmenin yeni adresi, WebSearch ve her MCP
    araci reddedilir. X2/kart yoktur (Dusuk modda internet yalniz kullanicinin verdigi sayfayi okumak icindir)."""

    RED = "Koç yalnız senin mesajına yapıştırdığın bağlantıları açabilir; bu adres onlardan biri değil."

    def __init__(self, linkler, iptal_olayi=None):
        self.linkler = frozenset(str(x) for x in (linkler or ()))
        self._kilit = threading.Lock()
        self.gunluk = []
        self._iptal = False
        self._iptal_olayi = iptal_olayi

    def iptal(self):
        self._iptal = True

    @property
    def iptal_edildi(self):
        return self._iptal or (self._iptal_olayi is not None and self._iptal_olayi.is_set())

    def karar(self, arac, girdi):
        with self._kilit:
            try:
                izin, neden = self._karar(arac, girdi)
            except Exception:                    # noqa: BLE001 - kapali-basarisiz
                izin, neden = False, "Koç kapısında hata; adım engellendi."
            if izin and self.iptal_edildi:       # karar verilirken (denetci/kart) Iptal'e basildi
                izin, neden = False, "İstek iptal edildi."
            self.gunluk.append({"arac": str(arac), "izin": izin, "neden": neden})
            return izin, neden

    def _karar(self, arac, girdi):
        if self.iptal_edildi:
            return False, "İstek iptal edildi."
        if arac != "WebFetch":
            return False, "Bu araç Düşük modda kapalı."
        url = girdi.get("url") if isinstance(girdi, dict) else None
        anahtar = ci.link_anahtari(url) if isinstance(url, str) else None
        if anahtar is not None and anahtar in self.linkler:
            return True, "kullanıcının verdiği bağlantı"
        return False, self.RED


# ---------------------------------------------------------------- localhost sunucusu
def istek_isle(govde, gelen_belirtec, belirtec, karar_fn):
    """Saf islev: (http_kodu, yanit_sozlugu). Belirtec sabit zamanli karsilastirilir."""
    if not isinstance(gelen_belirtec, str) or not hmac.compare_digest(gelen_belirtec.encode(), belirtec.encode()):
        return 403, {"izin": False, "neden": "yetkisiz"}
    try:
        v = json.loads(govde.decode("utf-8"))
        arac, girdi = v["tool_name"], v.get("tool_input") or {}
        if not isinstance(arac, str) or not isinstance(girdi, dict):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
        return 400, {"izin": False, "neden": "bozuk istek"}
    izin, neden = karar_fn(arac, girdi)
    return 200, {"izin": bool(izin), "neden": str(neden)}


class KapiSunucusu:
    """Yalniz 127.0.0.1, rastgele port ve rastgele belirtec. Tek X1 calismasi boyunca acik kalir."""

    def __init__(self, karar_fn, belirtec=None):
        self.belirtec = belirtec or secrets.token_hex(24)
        dis = self

        class _Isleyici(BaseHTTPRequestHandler):
            def log_message(self, *a):           # noqa: D401 - sessiz
                pass

            def do_POST(self):                   # noqa: N802
                if self.path != "/karar":
                    return self._yanit(404, {"izin": False, "neden": "yok"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if not 0 < n <= MAX_GOVDE:
                    return self._yanit(413, {"izin": False, "neden": "boyut"})
                kod, y = istek_isle(self.rfile.read(n), self.headers.get("X-Koc-Belirtec"), dis.belirtec, karar_fn)
                self._yanit(kod, y)

            def _yanit(self, kod, veri):
                b = json.dumps(veri, ensure_ascii=False).encode("utf-8")
                self.send_response(kod)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

        self._sunucu = _OzelSunucu(("127.0.0.1", 0), _Isleyici)
        self._sunucu.daemon_threads = True
        self.port = self._sunucu.server_address[1]
        self._is = threading.Thread(target=self._sunucu.serve_forever, name="koc-kapi", daemon=True)
        self._is.start()

    def kapat(self):
        try:
            self._sunucu.shutdown()
            self._sunucu.server_close()
        except Exception:                        # noqa: BLE001
            pass
