"""Koc: istenen yapay zeka modeline baglanma (Claude Code disindaki saglayicilar). Qt'siz; yalniz standart kutuphane.

Saglayicilar (kullanici karari 2026-12-16; varsayilan HALA Claude Code, harici saglayici KAPALI gelir):
  - claude_code   : mevcut claude_istemci (degismedi).
  - openai_uyumlu : OpenAI uyumlu sohbet API'si (POST <adres>/chat/completions, Bearer anahtar). Pek cok hizmet ve
                    LM Studio gibi yerel sunucular bu bicimi kullanir.
  - anthropic     : Anthropic Messages API (POST <adres>/v1/messages, x-api-key).
  - ollama        : bu bilgisayardaki Ollama (POST <adres>/api/chat); anahtar gerekmez, yalniz yerel adres.
Kurallar:
  - Yalniz SOHBET: modele arac, dosya, internet ya da oneri yazma yetkisi verilmez (yanit yalniz metin; oneri None).
  - Giden veri: sistem istemi (koc_api_prompt.md) + `<uygulama_verisi>` blogu (baglam.veri_blogu) + kullanicinin mesaji
    + bu sohbetin onceki mesajlari (yalniz kullanicinin yazdiklari ve kocun yanitlari; eski veri bloklari gitmez;
    kayitli sohbet yeniden acilinca yalniz ayni saglayici/adresle gecen turlar, bkz. ApiIstemci.gecmis_yukle).
    Ayarlar'daki "Gonderilecek veriyi goster" bunu birebir gosterir (gonderim_onizlemesi).
  - Adres: https zorunlu; http yalniz bu bilgisayar (localhost/127.0.0.1/::1). Kullanici adi/sifre, sorgu, parca yok.
  - Yonlendirme izlenmez; yanit boyutu ve sure sinirli; hata metinlerine anahtar ya da yanit govdesi girmez.
  - Anahtar yalniz anahtar_kasasi (Windows DPAPI) ile saklanir; kasa yoksa yalniz bu oturum icin bellekte tutulur.
"""
import hashlib
import http.client
import inspect
import json
import secrets
import socket
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .claude_istemci import Yanit
from .saglayici_sabitleri import (  # noqa: F401
    KLASOR, API_PROMPT_DOSYASI, CLAUDE_CODE, OPENAI, ANTHROPIC, OLLAMA, SAGLAYICILAR, VARSAYILAN, ADLAR,
    VARSAYILAN_ADRES, ANAHTAR_GEREKIR, HAZIR_AYARLAR, LISTE_ZAMAN_ASIMI_SN, LISTE_TOPLAM_SN, MAX_MODEL_SAYISI,
    ANTHROPIC_SURUM, EN_FAZLA_CEVAP_TOKEN, ZAMAN_ASIMI_SN, TOPLAM_SURE_SN, OKUMA_PARCASI, MAX_GOSTERIM_KARAKTER,
    MAX_GECMIS_TUR, MAX_GECMIS_KARAKTER, MAX_ANAHTAR, _MODEL_RE, _ANAHTAR_RE, YEREL_HOSTLAR, AYAR_YOK, ADRES_HATASI,
    ANAHTAR_YOK, ANAHTAR_RED, BULUNAMADI, YOGUN, ULASILAMADI, ZAMAN, IPTAL, BOZUK, MESGUL, OLLAMA_KAPALI,
    OLLAMA_MODEL_YOK, MODEL_SECILMEDI, HATA_METINLERI)
from .saglayici_ayar import (  # noqa: F401
    anahtar_gerekir, hata_kodu_ayarla, SaglayiciHatasi, SaglayiciAyari, _yerel_mi, adres_dogrula, model_dogrula,
    anahtar_dogrula, anahtar_bagi, eski_anahtar_bagi, ayar_oku, sohbet_bagi)
from .saglayici_bicim import (  # noqa: F401
    sistem_istemi, mesajlar_olustur, _basliklar, istek_olustur, yanit_coz, durum_kodu_hatasi, gonderim_onizlemesi,
    _model_listesi_coz)


MAX_YANIT_BAYT = 2_000_000


class _YonlendirmeYok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):          # anahtar baska bir adrese tasinmasin
        return None


def _acici(url):
    """Yonlendirme izlenmez. Bu bilgisayardaki adreste sistem proxy'si KULLANILMAZ (anahtar/veri duz metin http ile
    proxy'ye gitmesin)."""
    if _yerel_mi(urlsplit(url).hostname):
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _YonlendirmeYok())
    return urllib.request.build_opener(_YonlendirmeYok())


def _soketi_kes(r):
    """Okuma surerken baska is parcacigindan: alttaki soketi kapatir (bekleyen read hemen doner)."""
    try:
        sock = getattr(getattr(getattr(r, "fp", None), "raw", None), "_sock", None)
        if sock is not None:
            sock.shutdown(socket.SHUT_RDWR)
    except (OSError, AttributeError):
        pass                                       # yanit nesnesini kapatmak 'with' cikisina birakilir (yaris olmasin)


def varsayilan_gonderici(url, basliklar, govde, zaman_asimi, iptal=None, toplam_sure=TOPLAM_SURE_SN):
    """(durum_kodu, json) dondurur; ag hatasinda SaglayiciHatasi. Istek ayri bir is parcaciginda yurur: baglanti,
    TLS el sikismasi ya da yanit basliklari damla damla gelse de toplam sure ve Iptal her zaman isler (cagiran en gec
    toplam_sure + 1 sn'de doner; geride kalan is parcacigi kendi zaman asimiyla biter)."""
    if iptal is not None and iptal.is_set():
        raise SaglayiciHatasi(IPTAL)
    sonuc, bitti, dur = {}, threading.Event(), threading.Event()

    def is_():
        try:
            sonuc["v"] = _gonder_ic(url, basliklar, govde, zaman_asimi, dur, toplam_sure)
        except SaglayiciHatasi as e:
            sonuc["h"] = e.kod
        except Exception:                          # noqa: BLE001 - ayrinti (anahtar) tasinmaz
            sonuc["h"] = ULASILAMADI
        finally:
            bitti.set()
    threading.Thread(target=is_, daemon=True, name="koc-saglayici-istek").start()
    son = time.monotonic() + toplam_sure + 1
    while not bitti.wait(0.1):
        if iptal is not None and iptal.is_set():
            dur.set()
            raise SaglayiciHatasi(IPTAL)
        if time.monotonic() > son:
            dur.set()
            raise SaglayiciHatasi(ZAMAN)
    if iptal is not None and iptal.is_set():
        raise SaglayiciHatasi(IPTAL)
    if "h" in sonuc:
        raise SaglayiciHatasi(sonuc["h"])
    return sonuc["v"]


def _gonder_ic(url, basliklar, govde, zaman_asimi, iptal=None, toplam_sure=TOPLAM_SURE_SN):
    """Asil istek. Yanit read1 ile parca parca okunur; bir bekci toplam sure dolunca ya da iptalde soketi keser."""
    istek = urllib.request.Request(url, data=govde, headers=basliklar, method="GET" if govde is None else "POST")
    son = time.monotonic() + toplam_sure
    neden = []
    try:
        with _acici(url).open(istek, timeout=zaman_asimi) as r:
            kod = r.status
            bitti = threading.Event()

            def bekci():
                while not bitti.wait(0.2):
                    if iptal is not None and iptal.is_set():
                        neden.append(IPTAL)
                    elif time.monotonic() > son:
                        neden.append(ZAMAN)
                    else:
                        continue
                    _soketi_kes(r)
                    return
            threading.Thread(target=bekci, daemon=True, name="koc-saglayici-bekci").start()
            try:
                parcalar, n = [], 0
                while not neden:
                    if iptal is not None and iptal.is_set():
                        neden.append(IPTAL)
                        break
                    if time.monotonic() > son:
                        neden.append(ZAMAN)
                        break
                    oku = getattr(r, "read1", None) or r.read
                    p = oku(OKUMA_PARCASI)
                    if not p:
                        break
                    n += len(p)
                    if n > MAX_YANIT_BAYT:
                        raise SaglayiciHatasi(BOZUK)
                    parcalar.append(p)
            except (OSError, ValueError, AttributeError, http.client.HTTPException):
                if not neden:
                    raise SaglayiciHatasi(ULASILAMADI) from None
            finally:
                bitti.set()
            if neden:
                raise SaglayiciHatasi(neden[0])
            ham = b"".join(parcalar)
    except urllib.error.HTTPError as e:
        kod = e.code
        e.close()
        return kod, None
    except SaglayiciHatasi:
        raise
    except TimeoutError:
        raise SaglayiciHatasi(ZAMAN) from None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
        raise SaglayiciHatasi(ULASILAMADI) from None
    try:
        return kod, json.loads(ham.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise SaglayiciHatasi(BOZUK) from None


def dis_veri_api(durum_api, kisisel_izinli):
    """Harici saglayiciya giden verinin kaynagi: kisisel_notlar izni (serbest metinler) kullanici ayrica izin
    vermedikce dusurulur (DurumAPI.izinli yalniz daraltir)."""
    if durum_api is None or kisisel_izinli:
        return durum_api
    if not hasattr(durum_api, "izinli"):
        return None                                # daraltilamayan kaynak: veri gonderilmez (guvenli taraf)
    return durum_api.izinli(set(getattr(durum_api, "izinler", ())) - {"kisisel_notlar"})


def modelleri_listele(ayar, anahtar, gonderici=None):
    """Saglayicidaki modellerin adlari (token harcamaz: yalniz liste). Hata: SaglayiciHatasi (anlasilir kodla)."""
    if not ayar.harici_mi:
        raise SaglayiciHatasi(AYAR_YOK)
    taban = adres_dogrula(ayar.tur, ayar.adres)
    basliklar = _basliklar(ayar, anahtar)
    basliklar.pop("Content-Type", None)
    url = taban + {OLLAMA: "/api/tags", OPENAI: "/models", ANTHROPIC: "/v1/models"}[ayar.tur]
    gonder = gonderici or (lambda u, b, g, z, iptal=None: varsayilan_gonderici(u, b, g, z, iptal,
                                                                            toplam_sure=LISTE_TOPLAM_SN))
    try:
        kod, veri = gonder(url, basliklar, None, LISTE_ZAMAN_ASIMI_SN)
    except SaglayiciHatasi as e:
        raise SaglayiciHatasi(hata_kodu_ayarla(ayar, e.kod)) from None
    if kod != 200:
        k = durum_kodu_hatasi(kod)
        raise SaglayiciHatasi(ULASILAMADI if (ayar.tur == OLLAMA and k == BULUNAMADI) else hata_kodu_ayarla(ayar, k))
    return _model_listesi_coz(ayar.tur, veri)


def baglanti_testi(ayar, anahtar, gonderici=None):
    """(basarili, kullaniciya_metin). Yalniz model listesi istenir; sohbet gonderilmez, veri gitmez."""
    try:
        modeller = modelleri_listele(ayar, anahtar, gonderici)
    except SaglayiciHatasi as e:
        return False, HATA_METINLERI.get(e.kod, HATA_METINLERI[BOZUK])
    model = str(ayar.model or "").strip()
    if not modeller:
        if ayar.tur == OLLAMA:
            return False, ("Ollama açık ama hiç model kurulu değil. Terminalde 'ollama pull <model adı>' ile bir model "
                           "indirebilirsin.")
        return True, "Bağlantı tamam, ama sağlayıcı model listesi vermedi. Model adını belgesinden yazabilirsin."
    if not model:
        return True, f"Bağlantı tamam: {len(modeller)} model bulundu. Listeden birini seç."
    if model in modeller or (ayar.tur == OLLAMA and model + ":latest" in modeller):
        return True, f"Bağlantı tamam. {model} hazır."
    return False, (f"Bağlantı tamam, ama {model} bu sağlayıcıda görünmüyor. 'Modelleri getir' ile listeden seçebilirsin."
                   + (" Ollama'da 'ollama pull <model adı>' ile de indirebilirsin." if ayar.tur == OLLAMA else ""))


class ApiIstemci:
    """ClaudeIstemci'nin sayfa.py'nin kullandigi arayuzu (sor, yeni_sohbet, session_id ...); yalniz sohbet."""

    def __init__(self, ayar_fn, anahtar_fn, gonderici=None, sistem_fn=None, zaman_asimi=ZAMAN_ASIMI_SN):
        self._ayar_fn, self._anahtar_fn = ayar_fn, anahtar_fn
        self._gonder = gonderici or varsayilan_gonderici
        self._sistem_fn = sistem_fn or sistem_istemi
        self.zaman_asimi = zaman_asimi
        self._kilit = threading.Lock()
        self._gecmis = []
        self._sid = None
        self.son_url = None
        self._son_bag = None
        self._son_kisisel = None
        try:                                       # anahtar_fn(ayar): anahtar ayni okunan ayara gore bulunur
            self._anahtar_ayarli = len(inspect.signature(anahtar_fn).parameters) >= 1
        except (TypeError, ValueError):
            self._anahtar_ayarli = False

    def kisisel_ayarla(self, acik):
        """'Kişisel notlarım da gitsin' kutusu degisince onceki konusma (kisisel alinti icerebilir) tasinmaz."""
        acik = bool(acik)
        if self._son_kisisel is not None and acik != self._son_kisisel:
            self._gecmis, self._sid = [], None     # yeni kimlik: kayitli eski turlar da sonradan yuklenmez
        self._son_kisisel = acik

    @property
    def session_id(self):
        return self._sid

    @session_id.setter
    def session_id(self, deger):
        if not (isinstance(deger, str) and deger.startswith("api-")):
            deger = None                           # Claude Code oturumu: bu istemcide devam ettirilemez
        if deger != self._sid:                     # baska bir sohbete gecis: bu istemcinin gecmisi o sohbete ait degil
            self._gecmis = []
        self._sid = deger

    def yeni_sohbet(self):
        self._gecmis, self._sid = [], None

    @staticmethod
    def _sid_oneki(bag, kisisel):
        """Sohbet kimligi hangi saglayici/adresle ve kisisel secimiyle gectigini tasir (ozet; adres okunamaz)."""
        ozet = hashlib.sha256(str(bag).encode("utf-8")).hexdigest()[:12]
        return f"api-{ozet}-{'k' if kisisel else 'n'}-"

    def gecmis_yukle(self, mesajlar):
        """Kayitli sohbet acildi (session_id once ayarlanir): AYNI saglayici ve adresle gecmisse bu kimlikle yanitlanan
        turlar yeniden baglama girer. Baska saglayicinin (Claude Code dahil) ya da kimligi degismis turlarin metni
        tasinmaz. Donus: sohbet hatirlaniyor mu."""
        try:
            bag = sohbet_bagi(self._ayar_fn())
        except Exception:                          # noqa: BLE001 - ayar okunamazsa hicbir sey tasinmaz
            return False
        kisisel = next((k for k in (False, True) if self._sid and self._sid.startswith(self._sid_oneki(bag, k))), None)
        if kisisel is None:
            return False
        turlar, soru = [], None
        for m in mesajlar:
            if m.get("rol") == "kullanici":
                soru = m.get("metin")
            elif soru is not None:
                if m.get("session_id") == self._sid:
                    turlar += [("user", str(soru)), ("assistant", str(m.get("metin") or ""))]
                soru = None
        self._gecmis = turlar[-2 * MAX_GECMIS_TUR:]
        self._son_bag, self._son_kisisel = bag, kisisel      # secim ya da adres degisirse gonderimden once silinir
        return bool(turlar)

    def mesgul_mu(self):
        return self._kilit.locked()

    def sor(self, istem, iptal=None, mesaj=None):
        if not self._kilit.acquire(blocking=False):
            return Yanit(durum="hata", hata_kodu=MESGUL, hata_mesaji=HATA_METINLERI[MESGUL])
        try:
            return self._sor(istem, iptal, mesaj)
        finally:
            self._kilit.release()

    def _sor(self, istem, iptal, mesaj):
        def hata(kod):
            return Yanit(durum="hata", hata_kodu=kod, hata_mesaji=HATA_METINLERI[kod])
        if iptal is not None and iptal.is_set():
            return hata(IPTAL)
        try:
            ayar = self._ayar_fn()
            bag = sohbet_bagi(ayar)
            if bag != self._son_bag:               # saglayici/adres degisti: onceki konusma yeni yere tasinmaz
                self._gecmis, self._son_bag, self._sid = [], bag, None
            if not ANAHTAR_GEREKIR.get(ayar.tur):
                anahtar = None
            else:                                  # yerelde istege bagli
                anahtar = self._anahtar_fn(ayar) if self._anahtar_ayarli else self._anahtar_fn()
            url, basliklar, govde = istek_olustur(ayar, anahtar, self._sistem_fn(), mesajlar_olustur(self._gecmis, istem))
            self.son_url = url
            kod, veri = self._gonder(url, basliklar, govde, self.zaman_asimi, iptal)
            if iptal is not None and iptal.is_set():
                return hata(IPTAL)
            if kod != 200:
                return hata(hata_kodu_ayarla(ayar, durum_kodu_hatasi(kod)))
            metin = yanit_coz(ayar.tur, veri)
        except SaglayiciHatasi as e:
            return hata(hata_kodu_ayarla(ayar, e.kod) if e.kod in HATA_METINLERI else BOZUK)
        except Exception:                          # noqa: BLE001 - istisna sayfaya tasinmaz; ayrinti (anahtar) yazilmaz
            return hata(BOZUK)
        if len(metin) > MAX_GOSTERIM_KARAKTER:
            metin = metin[:MAX_GOSTERIM_KARAKTER] + "\n\n(Yanıtın devamı çok uzun olduğu için kısaltıldı.)"
        if self._sid is None:
            self._sid = self._sid_oneki(bag, self._son_kisisel is not False) + secrets.token_hex(8)
        self._gecmis += [("user", str(mesaj if mesaj is not None else "").strip()), ("assistant", metin)]
        del self._gecmis[:-2 * MAX_GECMIS_TUR]
        return Yanit(yanit=metin, oneri=None, session_id=self._sid)


class _DisIstem(str):
    """Harici saglayici icin (dis_veri_api ile daraltilmis) kurulmus istem. Claude Code icin kurulmus istem (kisisel
    notlar dahil olabilir) arada ayar degisirse harici saglayiciya GITMEZ."""


class SaglayiciIstemcisi:
    """sayfa.py'ye verilen tek istemci: ayardaki saglayiciya gore ClaudeIstemci ya da ApiIstemci'ye yonlendirir.
    Claude Code secili iken davranis birebir eskisi gibidir."""

    def __init__(self, claude, api, ayar_fn):
        object.__setattr__(self, "_claude", claude)
        object.__setattr__(self, "_api", api)
        object.__setattr__(self, "_ayar_fn", ayar_fn)

    def _ayar(self):
        try:
            return self._ayar_fn()
        except Exception:                          # noqa: BLE001 - okunamazsa mevcut davranis
            return SaglayiciAyari()

    def harici_mi(self):
        return self._ayar().harici_mi

    def _etkin(self):
        return self._api if self.harici_mi() else self._claude

    # sayfa.py arayuzu
    def istem_olustur(self, mesaj, durum_api, kisisel_dis_fn=None):
        """Gonderilecek tam metin. Harici saglayicida: `*_kisisel.md` bilgisi yok; serbest kisisel metinler (kapanis
        notlari, niyet konusu, seri adlari) yalniz kullanici ayri kutuyu (saglayici_kisisel) isaretlediyse gider."""
        from . import baglam as bag
        if not self.harici_mi():
            return bag.istem_olustur(mesaj, durum_api, self._claude.kisisel_acik_mi())
        kisisel = bool(kisisel_dis_fn and kisisel_dis_fn())
        ayarla = getattr(self._api, "kisisel_ayarla", None)
        if callable(ayarla):
            ayarla(kisisel)
        return _DisIstem(bag.istem_olustur(mesaj, dis_veri_api(durum_api, kisisel), None))

    def sor(self, istem, iptal=None, mesaj=None):
        if self.harici_mi() and not isinstance(istem, _DisIstem):
            return Yanit(durum="hata", hata_kodu=IPTAL,      # istem Claude Code icin kurulmustu; ayar arada degisti
                         hata_mesaji="Sağlayıcı ayarı değişti, mesajını bir kez daha gönderir misin?")
        return self._etkin().sor(istem, iptal, mesaj=mesaj)

    def mod(self):
        return "dusuk" if self.harici_mi() else self._claude.mod()

    def mod_ayarla(self, mod):
        if self.harici_mi() and str(mod or "").strip().lower() != "dusuk":
            raise ValueError("Yüksek mod yalnız Claude Code ile çalışır")
        return self._claude.mod_ayarla(mod)

    def model(self):
        return self._ayar().model if self.harici_mi() else self._claude.model()

    def kisisel_acik_mi(self):
        return False if self.harici_mi() else self._claude.kisisel_acik_mi()

    def claude_yolu(self):
        """Harici saglayicida 'Claude Code bulunamadi' uyarisi cikmasin: saglayicinin adi doner."""
        return ADLAR[self._ayar().tur] if self.harici_mi() else self._claude.claude_yolu()

    def yeni_sohbet(self):
        self._claude.yeni_sohbet()
        self._api.yeni_sohbet()

    def gecmis_yukle(self, mesajlar):
        """Acilan eski sohbet modele de tasinabiliyor mu? Claude Code kendi oturum kaydindan (--resume) hatirlar."""
        return self._api.gecmis_yukle(mesajlar) if self.harici_mi() else bool(self._claude.session_id)

    def mesgul_mu(self):
        return self._claude.mesgul_mu() or self._api.mesgul_mu()

    @property
    def session_id(self):
        return self._etkin().session_id

    def __setattr__(self, ad, deger):
        if ad == "session_id":                     # kimligin onekine gore: api-... harici, digeri Claude Code
            harici = isinstance(deger, str) and deger.startswith("api-")
            self._api.session_id = deger if harici else None
            self._claude.session_id = None if harici else deger
        else:                                      # kullaniciya_sor vb. Claude istemcisine (Yuksek mod karti)
            setattr(self._claude, ad, deger)

    def __getattr__(self, ad):                     # geri kalan her sey (vault_gecerli_mi, son_komut ...) Claude'a
        return getattr(self._claude, ad)
