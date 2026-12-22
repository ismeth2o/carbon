"""Koc saglayicilari: tur / adres / sinir sabitleri, hata kodlari ve kullaniciya gosterilen metinler."""
import re
from pathlib import Path


KLASOR = Path(__file__).resolve().parent
API_PROMPT_DOSYASI = KLASOR / "koc_api_prompt.md"
CLAUDE_CODE, OPENAI, ANTHROPIC, OLLAMA = "claude_code", "openai_uyumlu", "anthropic", "ollama"
SAGLAYICILAR = (CLAUDE_CODE, OPENAI, ANTHROPIC, OLLAMA)
VARSAYILAN = CLAUDE_CODE
# Duz metin adlar (baska sirketlerin logosu/markali gorseli kullanilmaz)
ADLAR = {CLAUDE_CODE: "Claude Code (varsayılan)", OPENAI: "OpenAI uyumlu API", ANTHROPIC: "Anthropic API",
         OLLAMA: "Ollama (bu bilgisayarda)"}
VARSAYILAN_ADRES = {OPENAI: "https://api.openai.com/v1", ANTHROPIC: "https://api.anthropic.com",
                    OLLAMA: "http://127.0.0.1:11434"}
ANAHTAR_GEREKIR = {OPENAI: True, ANTHROPIC: True, OLLAMA: False}      # uzak adres icin; bkz. anahtar_gerekir()
# Hizli kurulum: (gorunen ad, saglayici, adres). Model adlari uydurulmaz; "Modelleri getir" saglayicidan okur.
HAZIR_AYARLAR = (
    ("Ollama (bu bilgisayarda, ücretsiz)", OLLAMA, "http://127.0.0.1:11434"),
    ("LM Studio (bu bilgisayarda, ücretsiz)", OPENAI, "http://127.0.0.1:1234/v1"),
    ("OpenAI", OPENAI, "https://api.openai.com/v1"),
    ("Anthropic", ANTHROPIC, "https://api.anthropic.com"),
    ("OpenRouter", OPENAI, "https://openrouter.ai/api/v1"),
    ("Groq", OPENAI, "https://api.groq.com/openai/v1"),
    ("Google Gemini (OpenAI uyumlu)", OPENAI, "https://generativelanguage.googleapis.com/v1beta/openai"),
)
LISTE_ZAMAN_ASIMI_SN = 10                 # model listesi / baglanti testi
LISTE_TOPLAM_SN = 15
MAX_MODEL_SAYISI = 300
ANTHROPIC_SURUM = "2023-06-01"
EN_FAZLA_CEVAP_TOKEN = 1500
ZAMAN_ASIMI_SN = 120                      # soket islemi basina
TOPLAM_SURE_SN = 150                      # istegin tamami (yaniti damla damla gonderen sunucuya karsi)
OKUMA_PARCASI = 64 * 1024
MAX_GOSTERIM_KARAKTER = 20_000            # kullaniciya gosterilen yanit
MAX_GECMIS_TUR = 8                       # onceki en fazla 8 soru-cevap
MAX_GECMIS_KARAKTER = 4000               # gecmisteki her mesaj bu uzunlukta kirpilir
MAX_ANAHTAR = 400
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,119}$")
_ANAHTAR_RE = re.compile(r"^[\x21-\x7e]{8,400}$")         # gorunur ASCII, bosluk/satir sonu yok (baslik enjeksiyonu)
YEREL_HOSTLAR = frozenset({"localhost", "127.0.0.1", "::1"})
AYAR_YOK, ADRES_HATASI, ANAHTAR_YOK, ANAHTAR_RED, BULUNAMADI, YOGUN, ULASILAMADI, ZAMAN, IPTAL, BOZUK, MESGUL = (
    "ayar_yok", "adres_hatasi", "anahtar_yok", "anahtar_red", "bulunamadi", "yogun", "ulasilamadi", "zaman_asimi",
    "iptal", "cikti_bozuk", "mesgul")
OLLAMA_KAPALI, OLLAMA_MODEL_YOK, MODEL_SECILMEDI = "ollama_kapali", "ollama_model_yok", "model_secilmedi"
HATA_METINLERI = {
    AYAR_YOK: "Yapay zekâ sağlayıcısı ayarlanmamış. Koç ayarlarından bir model seç.",
    ADRES_HATASI: "Sağlayıcı adresi güvenli değil. https ile başlayan bir adres (ya da bu bilgisayardaki bir adres) gir.",
    ANAHTAR_YOK: "Bu sağlayıcı için API anahtarı gerekiyor. Koç ayarlarından anahtarını ekleyebilirsin.",
    ANAHTAR_RED: "Sağlayıcı anahtarı kabul etmedi. Anahtarı ve modelin adını kontrol eder misin?",
    BULUNAMADI: "Sağlayıcı bu modeli ya da adresi bulamadı. Model adını kontrol eder misin?",
    YOGUN: "Sağlayıcı şu an yoğun ya da kullanım sınırı dolmuş. Biraz sonra tekrar dene.",
    ULASILAMADI: "Sağlayıcıya ulaşılamadı. İnternet bağlantını (Ollama içinse Ollama'nın açık olduğunu) kontrol et.",
    ZAMAN: "Koç zamanında cevap veremedi. İstersen tekrar dene.",
    IPTAL: "İstek iptal edildi.",
    BOZUK: "Koç'un cevabı okunamadı. Tekrar dener misin?",
    MESGUL: "Koç şu an başka bir soruyu yanıtlıyor.",
    OLLAMA_KAPALI: "Ollama'ya ulaşılamadı. Ollama açık mı? Başlat menüsünden Ollama'yı açabilir ya da terminalde "
                   "'ollama serve' yazabilirsin.",
    OLLAMA_MODEL_YOK: "Bu model bilgisayarında yok. Terminalde 'ollama pull <model adı>' ile indirebilir ya da "
                      "Koç ayarlarında 'Modelleri getir' ile kurulu olanlardan seçebilirsin.",
    MODEL_SECILMEDI: "Model seçilmemiş. Koç ayarlarında 'Modelleri getir'e basıp listeden birini seçebilirsin.",
}
