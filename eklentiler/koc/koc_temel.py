"""Koç istemcisinin sabitleri, hata turleri ve yanit nesnesi (claude_istemci'den ayrildi; dongusuz yaprak modul).
Guvenlik sabitleri (izinli/yasakli araclar, bayraklar, ortam izin listesi, sabit deny kurallari) TEK yerde burada."""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path



KLASOR = Path(__file__).resolve().parent
PROJE_KOKU = KLASOR.parents[1]
CALISMA_KLASORU = KLASOR / "calisma"
AYAR_DOSYASI = CALISMA_KLASORU / "koc_ayar.json"
PROMPT_DOSYASI = KLASOR / "koc_prompt.md"
# Claude Code'un Windows'taki olagan kurulum yeri (kullanici klasoru makineden makineye degisir)
YEREL_CLAUDE = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".local", "bin", "claude.exe")
CLAUDE_EXE_ADI = "claude.exe"
VARSAYILAN_BEYIN = r"C:\Beyin"
# Beyin kasasinda Core.md ve Kurallar.md'nin durdugu ek klasor; varsayilan ad, Koc ayarlarindan degisir (beyin_ek_klasor)
COMPANION_KLASORU = "Companion"
EK_KLASOR_EN_UZUN = 80


def ek_klasor_gecerli(ad):
    """Ek klasor adi: tek klasor adi (ayirici, surucu, '.'/'..' ya da '.' ile baslayan ad yok). Gecersizse None."""
    ad = str(ad or "").strip()
    if not ad or len(ad) > EK_KLASOR_EN_UZUN or ad.startswith(".") or ad.lower() == "notes":
        return None
    if any(c in ad for c in '\\/:*?"<>|') or any(ord(c) < 32 for c in ad):
        return None
    return ad
COMPANION_OKUNABILIR = ("Core.md", "Kurallar.md")
DERSLIK_DB = PROJE_KOKU / "derslik.db"

ZAMAN_ASIMI_SN = 90
WEB_ZAMAN_ASIMI_SN = 180                    # arama/sayfa okuma daha uzun surer
MAX_TUR = 4
WEB_MAX_TUR = 8
IZINLI_ARACLAR = ("Read", "Grep", "Glob")              # her modda acik yerlesik (salt okunur) araclar
WEB_ARACLARI = ("WebFetch", "WebSearch")               # moda gore acilir (bkz. WebKapsami)
YASAKLI_ARACLAR = ("Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "PowerShell")    # HER modda yasak
MODELLER = ("sonnet", "opus")
VARSAYILAN_MODEL = "sonnet"
MODLAR = ("dusuk", "yuksek")
VARSAYILAN_MOD = "dusuk"
MOD_MODELI = {"dusuk": "sonnet", "yuksek": "opus"}
ESKI_MODEL_MODU = {"sonnet": "dusuk", "opus": "yuksek"}                  # eski eklenti.koc.model degerleri
YUKSEK_MAX_TUR = 30
YUKSEK_ZAMAN_ASIMI_SN = 900                 # kullanici karti beklenebilir; sonsuz degil
CHROME_MCP_KURALI = "mcp__claude-in-chrome"  # Chrome araclarinin tumu (sunucu kurali)
KAPI_KLASORU = KLASOR / "kapi_calisma"      # X1'in cwd'si DISINDA: kanca ayari burada (belirtec ortamda)
KANCA_BETIGI = KLASOR / "kapi_kancasi.py"
KANCA_BELIRTEC_ORTAMI = "CARBON_KOC_KAPI_BELIRTECI"   # kapi_kancasi.ORTAM_ADI ile ayni
KANCA_ESLESTIRICI = "^(mcp__.*|WebFetch|WebSearch)$"   # web araclari da kapidan gecer (guvenlik bulgusu 1)
KANCA_ZAMAN_ASIMI_SN = 300
_BELIRTEC_RE = re.compile(r"^[0-9a-f]{32,128}$")
MAX_LINK = 3                               # Sonnet modunda bir mesajdan en fazla bu kadar farkli alan adi
# Dusuk modda WebFetch izni verilmeyen hostlar: YouTube (altyazi uygulama kodunca cekilir; altyazi.YOUTUBE_HOSTLARI
# + youtu.be ile ayni kume, testte karsilastirilir)
DUSUK_HARIC_HOSTLAR = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"})
YASAKLI_BAYRAKLAR = ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--mcp-config",
                     "--permission-prompt-tool", "--plugin-dir", "--plugin-url", "--agents", "--setting-sources")
IZINLI_MODLAR = ("default", "manual")       # manual = default'un --help'teki adi
# Tek kez verilebilen, degeri denetlenen bayraklar (`--x=deger` bicimi de yasak: denetimi atlatmasin)
DENETLENEN_BAYRAKLAR = ("--model", "--tools", "--disallowedTools", "--disallowed-tools", "--permission-mode",
                        "--settings", "--allowedTools", "--allowed-tools", "--add-dir", "--chrome", "--no-chrome")
ORTAM_EKLERI = {"BEYIN_V3_SKIP": "1", "BEYIN_UPDATES_OFF": "1",
                # Ust klasorlerdeki CLAUDE.md (gelistirme sureci talimatlari) kocun baglamina girmesin
                "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}
# Alt surece gecen ortam degiskenleri (izinli liste). ANTHROPIC_API_KEY ve digerleri GECMEZ: claude abonelik girisini
# (~/.claude altindaki kimlik dosyasi) kullanir. CLAUDE_CONFIG_DIR yalniz kullanici ozel yapilandirma klasoru
# verdiyse (giris dosyasi orada) gecer.
ORTAM_IZINLI = frozenset({
    "SYSTEMROOT", "PATH", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "HOMEDRIVE", "HOMEPATH",
    "USERNAME", "COMPUTERNAME",
    # claude/Windows'un calismasi icin gereken zararsiz degiskenler
    "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "ALLUSERSPROFILE", "COMMONPROGRAMFILES", "USERDOMAIN", "OS", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
    "LANG", "LC_ALL", "TERM", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "CLAUDE_CONFIG_DIR"})
# Sabit Read/arac deny kurallari, her modda (Windows yollari belgeye gore POSIX bicimine cevrilir: C:\x -> //c/x).
# WebFetch/WebSearch deny kurallari moda gore eklenir (ayar_icerigi).
SABIT_DENY = ("Read(~/.claude/**)", "Read(~/.ssh/**)", "Edit", "Write", "Bash", "PowerShell")

YANIT_SEMASI = {
    "type": "object",
    "properties": {
        "yanit": {"type": "string"},
        "oneri": {"anyOf": [
            {"type": "null"},
            {"type": "object",
             "properties": {"baslik": {"type": "string"}, "neden": {"type": "string"},
                            "degisiklik_ozeti": {"type": "string"},
                            "oncelik": {"type": "string", "enum": ["dusuk", "orta", "yuksek"]}},
             "required": ["baslik", "neden", "degisiklik_ozeti", "oncelik"]}]},
    },
    "required": ["yanit", "oneri"],
}
JSON_ISTEM_METNI = ('Yanıtını YALNIZ tek bir JSON nesnesi olarak ver (başka metin, kod bloğu yok): '
                    '{"yanit": "<kullanıcıya metin>", "oneri": null veya {"baslik","neden","degisiklik_ozeti",'
                    '"oncelik": "dusuk|orta|yuksek"}}')

# hata kodlari
CLAUDE_YOK, ZAMAN_ASIMI, GIRIS_YOK, IPTAL, MESGUL, CIKTI_BOZUK, CWD_HATASI, DIGER = (
    "claude_yok", "zaman_asimi", "giris_yok", "iptal", "mesgul", "cikti_bozuk", "cwd_hatasi", "diger")
HATA_METINLERI = {
    CLAUDE_YOK: "Claude Code bulunamadı. Claude Code'u kur ya da Koç ayarlarından claude.exe yolunu göster.",
    ZAMAN_ASIMI: "Koç zamanında cevap veremedi. İstersen tekrar dene.",
    GIRIS_YOK: "Claude Code'da giriş yapılmamış görünüyor. Bir terminalde `claude` yazıp giriş yap, sonra tekrar dene.",
    IPTAL: "İstek iptal edildi.",
    MESGUL: "Koç şu an başka bir soruyu yanıtlıyor.",
    CIKTI_BOZUK: "Koç'un cevabı okunamadı. Tekrar dener misin?",
    CWD_HATASI: "Koç çalışma klasörü güvenli değil (içinde .claude veya CLAUDE.md var); çalıştırılmadı.",
    DIGER: "Koç şu an yanıt veremedi.",
}


class ZamanAsimiHatasi(Exception):
    pass


class IptalHatasi(Exception):
    pass


class CwdHatasi(Exception):
    pass


@dataclass
class Yanit:
    durum: str = "tamam"                 # tamam | hata
    yanit: str = ""
    oneri: dict = None
    session_id: str = None
    hata_kodu: str = None
    hata_mesaji: str = ""
    ham_json_mu: bool = False
    ek: dict = field(default_factory=dict)

    @property
    def basarili(self):
        return self.durum == "tamam"
