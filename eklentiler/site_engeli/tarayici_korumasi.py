"""Site engeli: tarayici korumasi denetimi (Asama 3 fikir 5, PC). Qt'siz, YALNIZ OKUR.

Bilgisayardaki site engeli hosts dosyasiyla (yardimci) calisir. Tarayicinin kendi guvenli DNS'i (DoH) ya da sistem
proxy'si adresleri baska yoldan cozebilir ve engeli sessizce asabilir. Bu modul su satirlari denetler:
  chrome / edge / brave / vivaldi / opera (Chromium tabanlilar) : ilke (HKLM, sonra HKCU Software\\Policies\\...\\DnsOverHttpsMode) ya da kullanici ayari
                  (%LOCALAPPDATA%\\...\\User Data\\Local State -> dns_over_https.mode). "off" TAMAM; "secure" ve
                  "automatic" EKSIK (otomatik mod DNS saglayicisi destekliyorsa DoH'a gecebilir: temkinli). Ayar hic
                  yoksa tarayicinin varsayilani "automatic" sayilir. Local State yoksa tarayici kurulu degil: TAMAM.
  firefox       : ilke (Software\\Policies\\Mozilla\\Firefox\\DNSOverHTTPS: Enabled) ya da profillerdeki prefs.js /
                  user.js "network.trr.mode" (0 ya da 5 TAMAM, 2/3 EKSIK; 0 iken "doh-rollout.mode" 2/3 ise EKSIK).
                  Profiller %APPDATA%\\Mozilla\\Firefox\\profiles.ini'den bulunur; dosya yoksa kurulu degil: TAMAM.
  proxy         : HKCU ...\\Internet Settings ProxyEnable = 1 ya da AutoConfigURL dolu -> EKSIK.
Windows disinda ya da okunamayan satir BILINMIYOR. Kayit defterine / ilkelere / tarayici dosyalarina HIC YAZILMAZ:
"duzelt" yalniz kullaniciya yol gosteren metindir (engeli kaldiran ya da degistiren bir yol acilmaz).

Okuyucu enjekte edilir (testte sahte): `windows` (bool), `kayit(kok, yol, ad)` -> deger | None (yok),
`metin(yol)` -> str | None (yok), `ortam(ad)` -> str | None. Okuma hatasi OSError/ValueError olarak yukselebilir;
denetim her satirda yutar ve o satiri BILINMIYOR yapar.
"""
import configparser
import json
import logging
import ntpath
import re
import sys
import threading

try:                                                 # Linux testlerinde yok; ice aktarma hata vermesin
    import winreg
except ImportError:                                  # pragma: no cover - platforma bagli
    winreg = None

_log = logging.getLogger("derstakip.eklenti.site_engeli")

TAMAM, EKSIK, BILINMIYOR = "tamam", "eksik", "bilinmiyor"
ISARET = {TAMAM: "✓", EKSIK: "!", BILINMIYOR: "?"}
BASLIK = "Tarayıcı koruması"
ACIKLAMA = "Tarayıcının kendi güvenli DNS'i ya da bir proxy, site engelini sessizce aşabilir. Burada yalnız denetlenir."
YENIDEN = "Yeniden denetle"
DENETLENIYOR = "Denetleniyor…"
EN_BUYUK_DOSYA = 16 * 1024 * 1024                    # Local State / prefs.js bundan buyukse okunmaz (BILINMIYOR)

HKLM, HKCU = "HKLM", "HKCU"
PROXY_YOLU = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
FIREFOX_ILKE_YOLU = r"Software\Policies\Mozilla\Firefox\DNSOverHTTPS"

# chromium tabanlilar: kimlik -> (ad, ilke yolu, kok klasor altindaki Local State, duzelt sayfasi, ad + iyelik,
# kok klasorun ortam degiskeni). Hepsi Chromium'un "dns_over_https.mode" ayarini Local State'te tutar; kendi guvenli
# DNS'leri acikken hosts tabanli engel o tarayicida calismaz. Kurulu olmayan tarayici (Local State yok) TAMAM sayilir.
CHROMIUM = (
    ("chrome", "Chrome", r"Software\Policies\Google\Chrome", r"Google\Chrome\User Data\Local State",
     "chrome://settings/security", "Chrome'un", "LOCALAPPDATA"),
    ("edge", "Edge", r"Software\Policies\Microsoft\Edge", r"Microsoft\Edge\User Data\Local State",
     "edge://settings/privacy", "Edge'in", "LOCALAPPDATA"),
    ("brave", "Brave", r"Software\Policies\BraveSoftware\Brave", r"BraveSoftware\Brave-Browser\User Data\Local State",
     "brave://settings/security", "Brave'in", "LOCALAPPDATA"),
    ("vivaldi", "Vivaldi", r"Software\Policies\Vivaldi", r"Vivaldi\User Data\Local State",
     "vivaldi://settings/privacy", "Vivaldi'nin", "LOCALAPPDATA"),
    ("opera", "Opera", r"Software\Policies\Opera Software\Opera", r"Opera Software\Opera Stable\Local State",
     "opera://settings/privacy", "Opera'nın", "APPDATA"),
)
SIRA = ("chrome", "edge", "brave", "vivaldi", "opera", "firefox", "proxy")
ADLAR = {"chrome": "Chrome", "edge": "Edge", "brave": "Brave", "vivaldi": "Vivaldi", "opera": "Opera",
         "firefox": "Firefox", "proxy": "Sistem proxy'si"}

# satir basi yalniz bosluk/sekme: "\s*" satir sonlarini da yutup bos satirlarla dolu dosyada karesel geri izleme yapardi
_PREF = re.compile(r'^[ \t]*user_pref\(\s*"((?:network\.trr\.mode)|(?:doh-rollout\.mode))"\s*,\s*(-?\d+)\s*\)\s*;',
                   re.MULTILINE)


class Satir:
    """Bir denetim satiri. duzelt: EKSIK satirda kullaniciya ne yapacagi ("" ise yok)."""

    __slots__ = ("kimlik", "ad", "durum", "aciklama", "duzelt")

    def __init__(self, kimlik, durum, aciklama, duzelt=""):
        self.kimlik = kimlik
        self.ad = ADLAR.get(kimlik, kimlik)
        self.durum = durum if durum in ISARET else BILINMIYOR
        self.aciklama = aciklama
        self.duzelt = duzelt if self.durum == EKSIK else ""

    @property
    def isaret(self):
        return ISARET[self.durum]

    def metin(self):
        return f"{self.ad}: {self.aciklama}"

    def __eq__(self, o):
        return isinstance(o, Satir) and all(getattr(self, k) == getattr(o, k) for k in self.__slots__)

    def __repr__(self):
        return f"Satir({self.kimlik!r}, {self.durum!r}, {self.aciklama!r})"


# ---------------------------------------------------------------- gercek okuyucu (Windows)
class SistemOkuyucu:
    """Gercek kayit defteri / dosya okuyucusu. Windows degilse ya da winreg yoksa windows=False."""

    def __init__(self):
        self.windows = sys.platform == "win32" and winreg is not None

    def kayit(self, kok, yol, ad):
        if winreg is None:
            raise OSError("winreg yok")
        k = winreg.HKEY_LOCAL_MACHINE if kok == HKLM else winreg.HKEY_CURRENT_USER
        try:
            with winreg.OpenKey(k, yol, 0, winreg.KEY_READ) as anahtar:
                deger, _tur = winreg.QueryValueEx(anahtar, ad)
                return deger
        except FileNotFoundError:
            return None

    def metin(self, yol):
        try:
            with open(yol, "rb") as f:
                veri = f.read(EN_BUYUK_DOSYA + 1)
        except FileNotFoundError:
            return None
        if len(veri) > EN_BUYUK_DOSYA:
            raise OSError("dosya çok büyük")
        return veri.decode("utf-8", errors="replace")

    def ortam(self, ad):
        import os
        return os.environ.get(ad) or None


# ---------------------------------------------------------------- yardimcilar
def _ilke(ok, yol, ad):
    """HKLM once (makine ilkesi kazanir), sonra HKCU. Donus: (deger, kok) | (None, None)."""
    for kok in (HKLM, HKCU):
        d = ok.kayit(kok, yol, ad)
        if d is not None:
            return d, kok
    return None, None


def _mod_metni(d):
    return str(d).strip().lower() if isinstance(d, str) else None


def chromium_denetle(ok, kimlik, ad, ilke_yolu, ls_yolu, sayfa, iyelik, kok_ortam="LOCALAPPDATA"):
    try:
        yerel = ok.ortam(kok_ortam)
        if not yerel:
            return Satir(kimlik, BILINMIYOR, "kullanıcı klasörü bulunamadı.")
        icerik = ok.metin(ntpath.join(yerel, ls_yolu))
        if icerik is None:
            return Satir(kimlik, TAMAM, "kurulu değil.")
        ilke, _kok = _ilke(ok, ilke_yolu, "DnsOverHttpsMode")
        ilke = _mod_metni(ilke)
        ilke_duzelt = (f"Güvenli DNS bir ilkeyle açık tutuluyor. {sayfa.split('/')[0]}//policy sayfasında görebilirsin; "
                       "ilkeyi bilgisayarın yöneticisi kaldırabilir.")
        if ilke == "off":
            return Satir(kimlik, TAMAM, "güvenli DNS (DoH) ilkeyle kapalı.")
        if ilke == "secure":
            return Satir(kimlik, EKSIK, "güvenli DNS (DoH) ilkeyle açık; engeli aşabilir.", ilke_duzelt)
        if ilke == "automatic":
            return Satir(kimlik, EKSIK, "güvenli DNS (DoH) ilkeyle otomatik; DNS sağlayıcın destekliyorsa engeli "
                                        "aşabilir.", ilke_duzelt)
        veri = json.loads(icerik)
        if not isinstance(veri, dict):
            raise ValueError("Local State sözlük değil")
        doh = veri.get("dns_over_https")
        mod = _mod_metni(doh.get("mode")) if isinstance(doh, dict) else None
        duzelt = f"{iyelik} adres çubuğuna {sayfa} yaz → \"Güvenli DNS kullan\" seçeneğini kapat."
        if mod == "off":
            return Satir(kimlik, TAMAM, "güvenli DNS (DoH) kapalı.")
        if mod == "secure":
            return Satir(kimlik, EKSIK, "güvenli DNS (DoH) açık; engeli aşabilir.", duzelt)
        if mod in (None, "", "automatic"):
            ne = "otomatik" if mod == "automatic" else "otomatik (varsayılan)"
            return Satir(kimlik, EKSIK, f"güvenli DNS (DoH) {ne}; DNS sağlayıcın destekliyorsa engeli aşabilir.",
                         duzelt)
        return Satir(kimlik, BILINMIYOR, "güvenli DNS ayarı tanınmadı.")
    except Exception as e:                           # noqa: BLE001 - okunamayan satir BILINMIYOR
        _log.info("tarayici korumasi: %s okunamadi: %s", kimlik, e)
        return Satir(kimlik, BILINMIYOR, "ayarları okunamadı.")


def _profil_klasorleri(ok, kok, ini):
    """profiles.ini -> profil klasorleri (tekrarsiz, sirali)."""
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    cp.read_string(ini)
    sonuc = []
    for bolum in cp.sections():
        if not bolum.lower().startswith("profile"):
            continue
        yol = cp.get(bolum, "Path", fallback="").strip()
        if not yol:
            continue
        goreli = cp.get(bolum, "IsRelative", fallback="1").strip() != "0"
        tam = ntpath.normpath(ntpath.join(kok, yol) if goreli else yol)
        if tam not in sonuc:
            sonuc.append(tam)
    return sonuc


def _prefler(metin):
    return {ad: int(deger) for ad, deger in _PREF.findall(metin or "")}


def firefox_denetle(ok):
    try:
        veri = ok.ortam("APPDATA")
        if not veri:
            return Satir("firefox", BILINMIYOR, "kullanıcı klasörü bulunamadı.")
        kok = ntpath.join(veri, r"Mozilla\Firefox")
        ini = ok.metin(ntpath.join(kok, "profiles.ini"))
        if ini is None:
            return Satir("firefox", TAMAM, "kurulu değil.")
        ilke_duzelt = ("Güvenli DNS bir ilkeyle açık tutuluyor. about:policies sayfasında görebilirsin; ilkeyi "
                       "bilgisayarın yöneticisi kaldırabilir.")
        ilke, _kok = _ilke(ok, FIREFOX_ILKE_YOLU, "Enabled")
        if isinstance(ilke, int) and not isinstance(ilke, bool):
            if ilke != 0:
                return Satir("firefox", EKSIK, "güvenli DNS (DoH) ilkeyle açık; engeli aşabilir.", ilke_duzelt)
            kilitli, _k = _ilke(ok, FIREFOX_ILKE_YOLU, "Locked")
            if isinstance(kilitli, int) and not isinstance(kilitli, bool) and kilitli != 0:
                return Satir("firefox", TAMAM, "güvenli DNS (DoH) ilkeyle kapalı.")
            # kilitsiz "kapali" ilkesi yalniz varsayilani degistirir; kullanici ayari yine okunur
        acik, okunamadi = 0, 0
        profiller = _profil_klasorleri(ok, kok, ini)
        for p in profiller:
            try:
                pr = _prefler(ok.metin(ntpath.join(p, "prefs.js")))
                pr.update(_prefler(ok.metin(ntpath.join(p, "user.js"))))     # user.js acilista prefs.js'i ezer
            except (OSError, ValueError):
                okunamadi += 1
                continue
            mod = pr.get("network.trr.mode", 0)
            if mod in (2, 3) or (mod == 0 and pr.get("doh-rollout.mode") in (2, 3)):
                acik += 1
        duzelt = ("Firefox'ta Ayarlar → Gizlilik ve Güvenlik → \"HTTPS üzerinden DNS\" bölümünde \"Kapalı\"yı seç "
                  "(her profilde).")
        if acik:
            ek = "" if len(profiller) < 2 else f" ({acik} profilde)"
            return Satir("firefox", EKSIK, f"güvenli DNS (DoH) açık{ek}; engeli aşabilir.", duzelt)
        if okunamadi:
            return Satir("firefox", BILINMIYOR, "bazı profillerin ayarları okunamadı.")
        return Satir("firefox", TAMAM, "güvenli DNS (DoH) kapalı.")
    except Exception as e:                           # noqa: BLE001
        _log.info("tarayici korumasi: firefox okunamadi: %s", e)
        return Satir("firefox", BILINMIYOR, "ayarları okunamadı.")


def proxy_denetle(ok):
    try:
        acik = ok.kayit(HKCU, PROXY_YOLU, "ProxyEnable")
        pac = ok.kayit(HKCU, PROXY_YOLU, "AutoConfigURL")
        duzelt = ("Windows Ayarlar → Ağ ve İnternet → Ara sunucu (Proxy): \"Ara sunucu kullan\" ve \"Kurulum betiği "
                  "kullan\" kapalı olsun. Bir VPN ya da program açtıysa onu kapat.")
        if isinstance(acik, int) and not isinstance(acik, bool) and acik != 0:
            return Satir("proxy", EKSIK, "açık; tarayıcı adresleri proxy üzerinden açıp engeli aşabilir.", duzelt)
        if isinstance(pac, str) and pac.strip():
            return Satir("proxy", EKSIK, "kurulum betiği (PAC) açık; engeli aşabilir.", duzelt)
        return Satir("proxy", TAMAM, "yok.")
    except Exception as e:                           # noqa: BLE001
        _log.info("tarayici korumasi: proxy okunamadi: %s", e)
        return Satir("proxy", BILINMIYOR, "ayarı okunamadı.")


def denetle(okuyucu=None):
    """SIRA'daki satirlar (Chromium tabanlilar, Firefox, proxy). Hicbir hata disari cikmaz."""
    try:
        ok = okuyucu if okuyucu is not None else SistemOkuyucu()
        windows = bool(getattr(ok, "windows", False))
    except Exception as e:                           # noqa: BLE001
        _log.info("tarayici korumasi: okuyucu kurulamadi: %s", e)
        windows = False
    if not windows:
        return [Satir(k, BILINMIYOR, "yalnız Windows'ta denetlenebilir.") for k in SIRA]
    satirlar = [chromium_denetle(ok, *c) for c in CHROMIUM]
    satirlar.append(firefox_denetle(ok))
    satirlar.append(proxy_denetle(ok))
    return satirlar


def ozet(satirlar):
    """(tamam sayisi, toplam)."""
    return sum(1 for s in satirlar if s.durum == TAMAM), len(satirlar)


def baslik_metni(satirlar):
    n, m = ozet(satirlar)
    return f"{BASLIK} {n}/{m}"


class ArkaPlanDenetim:
    """Denetimi ana is parcacigini kilitlemeden yapar. baslat() -> True ise yeni denetim basladi;
    sonuc() -> satirlar | None (suruyor ya da hic baslamadi). Arayuz QTimer ile yoklar."""

    def __init__(self, okuyucu_f=None, denetle_f=None):
        self._okuyucu_f = okuyucu_f
        self._denetle_f = denetle_f or denetle
        self._kilit = threading.Lock()
        self._is = None
        self._sonuc = None

    def suruyor(self):
        with self._kilit:
            return self._is is not None and self._is.is_alive()

    def baslat(self):
        with self._kilit:
            if self._is is not None and self._is.is_alive():
                return False
            self._sonuc = None
            self._is = threading.Thread(target=self._calis, name="opus-tarayici-korumasi", daemon=True)
            self._is.start()
            return True

    def _calis(self):
        try:
            ok = self._okuyucu_f() if self._okuyucu_f is not None else None
            sonuc = self._denetle_f(ok)
        except Exception as e:                       # noqa: BLE001
            _log.info("tarayici korumasi: denetim hatasi: %s", e)
            sonuc = [Satir(k, BILINMIYOR, "denetlenemedi.") for k in SIRA]
        with self._kilit:
            self._sonuc = sonuc

    def sonuc(self):
        with self._kilit:
            return self._sonuc

    def bekle(self, sn=None):
        """Testler icin: is parcacigi bitene dek bekle."""
        t = self._is
        if t is not None:
            t.join(sn)
        return self.sonuc()
