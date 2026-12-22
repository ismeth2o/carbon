"""Koc eklentisi: Claude Code (claude -p) istemcisi. Qt'siz; arka plan is parcaciginda cagrilir.

Komut (PM karari 1 + guvenlik duzeltmesi A1/A2; `claude --help` ile dogrulandi, Claude Code 2.1.334):
    claude -p --output-format json --model <sonnet|opus> --max-turns <4|8> --permission-mode <default|manual>
           --tools Read,Grep,Glob[,WebFetch[,WebSearch]]   (kapsamsiz --allowedTools YOK)
           --disallowedTools Edit,Write,MultiEdit,NotebookEdit,Bash,PowerShell[,WebFetch][,WebSearch]
           --settings <calisma/koc_ayar.json> --strict-mcp-config [--permission-prompts none]
           [--add-dir <Beyin>\\notes\\ders-takip <Beyin>\\<ek klasor>] --append-system-prompt-file <koc_prompt.md>
           [--json-schema <sema>] [--resume <session_id>]
Web kapsami (kullanici karari 2026-12-02; bkz. WebKapsami):
  - Sonnet (varsayilan): WebSearch YASAK. WebFetch yalniz kullanicinin O MESAJDA yapistirdigi http/https linklerinin
    host'lari icin `permissions.allow` = `WebFetch(domain:<host>)` (en fazla MAX_LINK). Link yoksa WebFetch hic yok.
    Guvenlik 8: alan adi kurali tum siteyi acar (https://site/<veri> ile sizdirma). Bu yuzden WebFetch acikken kapi
    kancasi ZORUNLU ve Dusuk modda kapi (kapi.LinkKapisi) YALNIZ kullanicinin yapistirdigi adreslerin KENDISINE izin
    verir (link_anahtari ile birebir; baska yol/sorgu, yonlendirilen baska adres, WebSearch, MCP: deny).
  - Opus: WebFetch ve WebSearch tam acik (`allow`: WebFetch, WebSearch); Chrome olsun olmasin her web adimi kapidan
    (X2 + kullanici karti) gecer (guvenlik 8: eskiden Chrome desteklenmeyince kancasiz, kisitsiz WebFetch kaliyordu).
  -p + default (Manual) kipte izin kurali olmayan fetch reddedilir (code.claude.com/docs/en/tools-reference).
Okuma kapsami: cwd (bos calisma klasoru) + --add-dir ile verilen YALNIZ iki Beyin alt klasoru; baska yerdeki okuma
onay ister, baslik modunda (-p) kimse onaylayamadigi icin reddedilir. koc_ayar.json ayrica Read deny kurallari, hook'lari
kapatma ve blockReadsOutsideWorkingDirectories icerir (bkz. ayar_icerigi). Ayar dosyasi her istekte yeniden uretilir.
`*_kisisel.md` yalniz `kisisel_notlar` izni + `beyin_kisisel_notlar` ayari acikken okunabilir (yoksa deny).
Prompt stdin ile gider; shell=False; zaman asimi 90 sn (web acikken 180 sn); iptal edilebilir; ayni anda tek istek.
Alt surece yalniz IZINLI ortam degiskenleri gider (ANTHROPIC_API_KEY ve diger CLAUDE_*/ANTHROPIC_* gecmez).
ASLA: --dangerously-skip-permissions, bypassPermissions/acceptEdits/auto, Edit/Write/Bash izni, cwd=Beyin.

Modlar (kullanici karari 2026-12-02, ayar `eklenti.koc.mod`; eski `eklenti.koc.model` sonnet->dusuk, opus->yuksek):
  - Dusuk = Sonnet kurallari (yukarida) + mesajdaki YouTube linklerinin altyazisi UYGULAMA kodunca cekilir (altyazi.py).
  - Yuksek = Opus + WebFetch/WebSearch + Claude in Chrome (`--chrome`). Her mcp__ araci, yalniz bu moda ait bir
    PreToolUse kancasindan (kapi_kancasi.py, `onFailure: block`) gecer; karar uygulamanin kapisindadir (kapi.py,
    X2 denetcisi denetci.py + kullanici karti). Kanca ayari X1'in okuyamadigi `kapi_calisma/` klasorundedir; belirtec ayarda degil, claude surecinin ortamindadir.
    Bu modda `disableAllHooks` false olur; kanca yapisi ayari_dogrula/kanca_dogrula ile birebir denetlenir.
"""
import os
import threading
from pathlib import Path


from .koc_temel import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    CLAUDE_YOK, ZAMAN_ASIMI, GIRIS_YOK, IPTAL, MESGUL, CIKTI_BOZUK, CWD_HATASI, DIGER,
    KLASOR, PROJE_KOKU, CALISMA_KLASORU, AYAR_DOSYASI, PROMPT_DOSYASI, YEREL_CLAUDE, CLAUDE_EXE_ADI,
    VARSAYILAN_BEYIN, COMPANION_KLASORU, EK_KLASOR_EN_UZUN, ek_klasor_gecerli, COMPANION_OKUNABILIR, DERSLIK_DB,
    ZAMAN_ASIMI_SN, WEB_ZAMAN_ASIMI_SN, MAX_TUR, WEB_MAX_TUR, IZINLI_ARACLAR, WEB_ARACLARI, YASAKLI_ARACLAR,
    MODELLER, VARSAYILAN_MODEL, MODLAR, VARSAYILAN_MOD, MOD_MODELI, ESKI_MODEL_MODU, YUKSEK_MAX_TUR,
    YUKSEK_ZAMAN_ASIMI_SN, CHROME_MCP_KURALI, KAPI_KLASORU, KANCA_BETIGI, KANCA_BELIRTEC_ORTAMI,
    KANCA_ESLESTIRICI, KANCA_ZAMAN_ASIMI_SN, _BELIRTEC_RE, MAX_LINK, DUSUK_HARIC_HOSTLAR, YASAKLI_BAYRAKLAR,
    IZINLI_MODLAR, DENETLENEN_BAYRAKLAR, ORTAM_EKLERI, ORTAM_IZINLI, SABIT_DENY, YANIT_SEMASI, JSON_ISTEM_METNI,
    HATA_METINLERI, ZamanAsimiHatasi, IptalHatasi, CwdHatasi, Yanit)
from .claude_calistirici import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    _agaci_oldur, _akisi_oku, _girdiyi_yaz, YOKLAMA_SN, varsayilan_calistirici, _json_bul, yaniti_ayristir,
    _hata_turu, cikti_coz, YANIT_EN_COK, _kisalt)
from .web_kapsami import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    _URL_RE, _URL_SONEK, _ETIKET_RE, _TLD_RE, _DOMAIN_KURALI_RE, model_dogrula, mod_dogrula, host_gecerli_mi,
    url_hostu, linkleri_incele, link_anahtari, mesaj_link_anahtarlari, _dengeli_kirp, linkleri_ayikla,
    WebKapsami, web_kapsami)
from .claude_bul import (  # noqa: F401
    _claude_exe_mi, bilinen_claude_yollari, guvenli_which, claude_yolu_bul, yardim_oku, bayrak_destegi,
    beyin_alt_klasorleri)
from .claude_ayar import posix_yol, kanca_ayari, kanca_dogrula, ayar_icerigi, ayari_dogrula, ayar_yaz  # noqa: F401
from .claude_komut import komut_olustur, _deger, komutu_dogrula, ortam_olustur, cwd_denetle  # noqa: F401


# ---------------------------------------------------------------- web kapsami (model secimi + linkler)


# ---------------------------------------------------------------- istemci
class ClaudeIstemci:
    """Tek seferde tek istek. calistirici/yardim_okuyucu/which enjekte edilebilir (testlerde gercek claude yok)."""

    def __init__(self, calisma_klasoru=None, prompt_dosyasi=None, ayar_dosyasi=None, claude_yolu_ayari=None,
                 beyin_yolu=None, calistirici=None, yardim_okuyucu=None, which=guvenli_which, var_mi=os.path.isfile,
                 zaman_asimi=ZAMAN_ASIMI_SN, ortam=None, db_yolu=DERSLIK_DB, mod_ayari=None, mod_kaydet=None,
                 kisisel_okuma=None, web_zaman_asimi=WEB_ZAMAN_ASIMI_SN, site_izinleri=None, denetci=None,
                 sunucu_fabrikasi=None, altyazi_getirici=None, kapi_klasoru=None,
                 yuksek_zaman_asimi=YUKSEK_ZAMAN_ASIMI_SN, ek_klasor=None):
        """mod_ayari() -> 'dusuk'|'yuksek' (eski 'sonnet'/'opus' de okunur), mod_kaydet(m): secimi saklar; verilmezse
        bellekte tutulur. kisisel_okuma() -> bool: `*_kisisel.md` okunabilir mi (izin VE ayar).
        Yuksek mod: site_izinleri (kapi.SiteIzinleri), denetci(istek) -> {'karar','neden'} (None = gercek X2),
        sunucu_fabrikasi(karar_fn) -> .port/.belirtec/.kapat() (None = kapi.KapiSunucusu); `kullaniciya_sor`
        niteligini sayfa baglar (yoksa her kart Hayir sayilir). altyazi_getirici(mesaj) -> blok|None (Dusuk mod)."""
        self.cwd = Path(calisma_klasoru) if calisma_klasoru is not None else CALISMA_KLASORU
        self.prompt = Path(prompt_dosyasi) if prompt_dosyasi is not None else PROMPT_DOSYASI
        self.ayar_dosyasi = Path(ayar_dosyasi) if ayar_dosyasi is not None else self.cwd / "koc_ayar.json"
        self.kapi_klasoru = Path(kapi_klasoru) if kapi_klasoru is not None else self.cwd.parent / KAPI_KLASORU.name
        self._yol_ayari = claude_yolu_ayari or (lambda: None)
        self._beyin_yolu = beyin_yolu or (lambda: None)
        self._ek_klasor = ek_klasor or (lambda: COMPANION_KLASORU)
        self._calistirici = calistirici or varsayilan_calistirici
        self._yardim_okuyucu = yardim_okuyucu or yardim_oku
        self._which, self._var_mi = which, var_mi
        self.zaman_asimi = zaman_asimi
        self._ortam = ortam
        self.db_yolu = db_yolu
        self.session_id = None
        self.oturumda_web = False             # bu sohbette web araci (WebFetch/WebSearch/Chrome) acildi mi (oneri kaynagi)
        self._izlenen_sid = None              # web bilgisini izledigimiz oturum; baska (gecmisten acilan) oturum bilinmez
        self._kilit = threading.Lock()
        self._destek = None
        self.son_komut = None
        self.son_kapsam = None
        self.son_kapi = None
        self.web_zaman_asimi = web_zaman_asimi
        self.yuksek_zaman_asimi = yuksek_zaman_asimi
        self._mod = VARSAYILAN_MOD
        self._mod_oku, self._mod_yaz = mod_ayari, mod_kaydet
        self._kisisel_okuma = kisisel_okuma or (lambda: False)
        self.site_izinleri = site_izinleri
        self._denetci = denetci
        self._sunucu_fabrikasi = sunucu_fabrikasi
        self._altyazi = altyazi_getirici
        self.kullaniciya_sor = None

    # ---- mod secimi
    def mod(self):
        """Secili mod (bilinmeyen deger -> dusuk)."""
        try:
            return mod_dogrula(self._mod_oku() if self._mod_oku else self._mod)
        except Exception:                        # noqa: BLE001 - ayar okunamazsa en dar kapsam
            return VARSAYILAN_MOD

    def mod_ayarla(self, mod):
        m = str(mod or "").strip().lower()
        if m not in MODLAR:
            raise ValueError(f"bilinmeyen mod: {mod}")
        if self._mod_yaz:
            self._mod_yaz(m)                     # once kalici kayit; hata olursa secim degismez
        self._mod = m
        return m

    def model(self):
        """Secili modun modeli: dusuk -> sonnet, yuksek -> opus."""
        return MOD_MODELI[self.mod()]

    def kisisel_acik_mi(self):
        try:
            return bool(self._kisisel_okuma())
        except Exception:                        # noqa: BLE001 - okunamazsa kapali (deny surer)
            return False

    def claude_yolu(self):
        return claude_yolu_bul(self._yol_ayari(), self._which, self._var_mi)

    def vault_gecerli_mi(self):
        """Ayarli Beyin yolu gecerli bir kasa mi? (add-dir yalniz o zaman verilir)"""
        return bool(beyin_alt_klasorleri(self._beyin_klasoru(), self._ek_klasor()))

    def yeni_sohbet(self):
        self.session_id = None
        self.oturumda_web = False
        self._izlenen_sid = None

    def mesgul_mu(self):
        return self._kilit.locked()

    def _beyin_klasoru(self):
        """Ayarlanan Beyin kasasi (var olan klasor) ya da None. --add-dir icin beyin_alt_klasorleri kullanilir."""
        b = self._beyin_yolu()
        return str(b) if b and os.path.isdir(str(b)) else None

    def _altyazi_blogu(self, mesaj):
        """Dusuk mod: kullanicinin mesajindaki YouTube linklerinin metni (uygulama kodu ceker). Hic istisna yok."""
        try:
            if self._altyazi is not None:
                return self._altyazi(mesaj)
            from . import altyazi
            return altyazi.altyazi_blogu(mesaj)
        except Exception:                        # noqa: BLE001
            return None

    def sor(self, istem, iptal=None, mesaj=None):
        """istem: stdin'e gidecek tam metin (baglam blogu + soru). mesaj: kullanicinin YALNIZ kendi yazdigi metin;
        Dusuk modda WebFetch izni ve YouTube altyazisi yalniz buradaki linklerden (None = link yok).
        Donus: Yanit (hic istisna firlatmaz)."""
        if not self._kilit.acquire(blocking=False):
            return Yanit(durum="hata", hata_kodu=MESGUL, hata_mesaji=HATA_METINLERI[MESGUL])
        try:
            mod = self.mod()
            if mod == "dusuk" and mesaj:
                blok = self._altyazi_blogu(mesaj)
                if blok:
                    istem = f"{istem}\n{blok}\n"
            return self._sor(istem, iptal, mod, mesaj)
        finally:
            self._kilit.release()

    def _sor(self, istem, iptal, mod, mesaj, yeniden=True):
        exe = self.claude_yolu()
        if exe is None:
            return Yanit(durum="hata", hata_kodu=CLAUDE_YOK, hata_mesaji=HATA_METINLERI[CLAUDE_YOK])
        beyin = self._beyin_klasoru()
        try:
            cwd = cwd_denetle(self.cwd, beyin)
        except (CwdHatasi, OSError) as e:
            return Yanit(durum="hata", hata_kodu=CWD_HATASI, hata_mesaji=HATA_METINLERI[CWD_HATASI], ek={"ayrinti": str(e)})
        if self._destek is None:
            self._destek = bayrak_destegi(self._yardim_okuyucu(exe))
        kapsam = web_kapsami(MOD_MODELI[mod], mesaj, chrome=self._destek.get("chrome", False))
        if self.session_id and self.session_id != self._izlenen_sid:
            self.oturumda_web = True                 # gecmisten acilan oturum: onceki turlarda web acik miydi bilinmez
        if kapsam.kapili:
            self.oturumda_web = True                 # bu sohbetin sonraki onerileri de web etkisinde sayilir
        sunucu = None
        try:
            if kapsam.kapili:                        # her web adimi kapidan (guvenlik 8)
                sunucu, ayar_dosyasi = self._kapiyi_ac(exe, mesaj, iptal, kapsam)
            else:
                ayar_dosyasi = self.ayar_dosyasi
            ek = ek_klasor_gecerli(self._ek_klasor())
            ayar = ayar_yaz(ayar_dosyasi, beyin or VARSAYILAN_BEYIN, self.db_yolu, kapsam, self.kisisel_acik_mi(),
                            sunucu.port if sunucu else None, ek)
            args = komut_olustur(exe, self._destek, beyin_alt_klasorleri(beyin, ek), self.session_id, ayar_dosyasi,
                                 self.prompt, kapsam, ek)
            komutu_dogrula(args, ayar, ek)               # komut + ayar capraz denetimi (moda uygun mu)
        except (ValueError, OSError) as e:
            if sunucu is not None:
                sunucu.kapat()
                self._kanca_ayarini_sil(ayar_dosyasi)
            return Yanit(durum="hata", hata_kodu=DIGER, hata_mesaji=HATA_METINLERI[DIGER], ek={"ayrinti": str(e)})
        self.son_komut, self.son_kapsam = args, kapsam
        girdi = istem if self._destek.get("json_schema", True) else f"{istem}\n\n{JSON_ISTEM_METNI}"
        if kapsam.chrome:
            sure = max(self.zaman_asimi, self.yuksek_zaman_asimi)
        elif kapsam.fetch or kapsam.search:
            sure = max(self.zaman_asimi, self.web_zaman_asimi)
        else:
            sure = self.zaman_asimi
        try:
            ortam = ortam_olustur(self._ortam, not kapsam.fetch)
            if sunucu is not None:               # kanca belirteci yalniz bu claude surecinin ortaminda
                ortam[KANCA_BELIRTEC_ORTAMI] = str(sunucu.belirtec)
            kod, out, err = self._calistirici(args, girdi, cwd, ortam, sure, iptal)
        except ZamanAsimiHatasi:
            return Yanit(durum="hata", hata_kodu=ZAMAN_ASIMI, hata_mesaji=HATA_METINLERI[ZAMAN_ASIMI])
        except IptalHatasi:
            return Yanit(durum="hata", hata_kodu=IPTAL, hata_mesaji=HATA_METINLERI[IPTAL])
        except OSError as e:
            return Yanit(durum="hata", hata_kodu=CLAUDE_YOK, hata_mesaji=HATA_METINLERI[CLAUDE_YOK], ek={"ayrinti": str(e)})
        finally:
            if sunucu is not None:
                if self.son_kapi is not None:
                    self.son_kapi.iptal()        # surec bitti: gec gelen kanca istegi reddedilir
                sunucu.kapat()
                self._kanca_ayarini_sil(ayar_dosyasi)
        if self.session_id and yeniden and "no conversation found" in f"{out}\n{err}".lower():
            self.session_id = None                # eski oturum kayip: yeni sohbetle bir kez daha dene
            return self._sor(istem, iptal, mod, mesaj, yeniden=False)
        yanit = cikti_coz(out, err, kod)
        if yanit.session_id:
            self.session_id = yanit.session_id
            self._izlenen_sid = yanit.session_id
        return yanit

    def _kapiyi_ac(self, exe, mesaj, iptal, kapsam=None):
        """Kapi + localhost sunucusu; kanca ayari X1'in okuyamadigi klasore yazilir. Yuksek mod: KapiDenetcisi (X2 +
        kart). Dusuk mod: LinkKapisi (yalniz kullanicinin yapistirdigi adresler; X2/kart yok). Donus: (sunucu, dosya)."""
        from . import denetci as dn
        from . import kapi
        klasor = Path(self.kapi_klasoru)
        try:
            g, c = klasor.resolve(), Path(self.cwd).resolve()
            if g == c or c in g.parents:
                raise ValueError("kapı klasörü çalışma klasörünün içinde olamaz")
        except OSError as e:
            raise ValueError(str(e)) from e
        klasor.mkdir(parents=True, exist_ok=True)
        if kapsam is not None and not kapsam.tam:
            kapi_ = kapi.LinkKapisi(kapsam.linkler, iptal_olayi=iptal)
        else:
            if self._denetci is not None:
                sor = self._denetci
            else:                                # Iptal suren X2 cagrisini da durdurur (alt surec oldurulur)
                x2 = dn.Denetci(exe, self._calistirici, self._destek, self._ortam)

                def sor(istek):
                    return x2(istek, iptal)
            kapi_ = kapi.KapiDenetcisi(self.site_izinleri, sor, self._kullaniciya_sor, mesaj,
                                       iptal_olayi=iptal)
        sunucu = (self._sunucu_fabrikasi or kapi.KapiSunucusu)(kapi_.karar)
        if not _BELIRTEC_RE.match(str(sunucu.belirtec)):
            sunucu.kapat()
            raise ValueError("kapı belirteci geçersiz")
        self.son_kapi = kapi_
        return sunucu, klasor / "koc_ayar_yuksek.json"

    @staticmethod
    def _kanca_ayarini_sil(dosya):
        """Kanca ayari (port) istek bitince diskte kalmaz (guvenlik bulgusu 9). Yalniz kendi dosyamiz."""
        try:
            if Path(dosya).name == "koc_ayar_yuksek.json":
                Path(dosya).unlink(missing_ok=True)
        except OSError:
            pass

    def _kullaniciya_sor(self, kart):
        f = self.kullaniciya_sor
        return f(kart) if f is not None else "zaman_asimi"
