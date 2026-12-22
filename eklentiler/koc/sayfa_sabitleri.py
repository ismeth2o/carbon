"""Koc sayfasinin sabit metinleri / olculeri ile arayuzsuz kucuk yardimcilari (etiket, link notu, kart beklemesi)."""
import threading

from . import claude_istemci as ci


HAZIR_SORULAR = ("Bugün ne çalışayım?", "Haftamı değerlendir", "Moralim düşük", "Programımı gerçekçi yap")
GIRIS_MESAJI = "Merhaba, ben Koç. Çalışmanla ilgili ne konuşmak istersin?"
MOD_SECENEKLERI = (("dusuk", "Düşük"), ("yuksek", "Yüksek"))
MOD_ETIKETLERI = {"dusuk": "Düşük: yalnızca yapıştırdığın linkleri ve YouTube altyazılarını okur",
                  "yuksek": "Yüksek: arama yapar, Chrome'u kullanır; adımlar denetlenir"}
YUKSEK_UYARISI = ("Yüksek mod pahalıdır (iki Opus + tarayıcı). Chrome'da hesaplarının açık olmadığı ayrı bir profil "
                  "kullan.")
KART_ZAMAN_ASIMI_SN = 120
CIP_YUKSEKLIK = 30
BALON_EN_AZ = 320                  # uzun balonlar en az bu genislikte (dar kirilmasin); en fazla 560
GUNLUK_ETIKETLERI = {"ekle": "Günlüğe ekle", "eklendi": "Günlüğe eklendi", "zaten": "Zaten günlükte",
                     "hata": "Eklenemedi, tekrar dene"}
DEVAM_NOTLARI = {
    "kisisel": "Kişisel not iznin bu sohbetten sonra kapatıldı. Gizliliğin için Koç bu sohbete yeni bir oturumla devam "
               "ediyor; önceki mesajları hatırlamaz.",
    "mod": "Bu sohbet Düşük modda geçmişti. Yüksek modda güvenlik için yeni bir oturumla devam ediliyor; Koç önceki "
           "mesajları hatırlamaz.",
    "hafiza": "Bu eski sohbet şu an seçili yapay zekâyla geçmemiş; mesajların burada görünür ama Koç onları "
              "hatırlamaz."}
INTERNET_ETIKETLERI = {"yok": "İnternet yok", "dusuk": "Yalnız yapıştırdığın linkler",
                       "yuksek": "Arama + tarayıcı (kontrollü)"}


def _bos_izin():
    return {"dusuk": False, "kisisel": False}


def internet_etiketi(mod, claude_var=True):
    """Secili moda gore Koc'un internet erisimi (claude bulunamazsa ya da mod bilinmiyorsa 'İnternet yok')."""
    if not claude_var:
        return INTERNET_ETIKETLERI["yok"]
    return INTERNET_ETIKETLERI.get(str(mod or ""), INTERNET_ETIKETLERI["yok"])


KART_DUGMELERI = (("evet", "Evet"), ("her_zaman", "Evet, bu sitede bir daha sorma"), ("hayir", "Hayır"))
KART_SONUC_METINLERI = {"evet": "İzin verdin.", "her_zaman": "İzin verdin; bu site bir daha sorulmayacak.",
                        "hayir": "İzin vermedin.", "zaman_asimi": "Yanıt gelmedi; adım yapılmadı."}


def link_notu(mesaj, mod):
    """Dusuk modda acilamayacak link varsa kullaniciya kisa, notr bir not (yoksa None)."""
    if ci.mod_dogrula(mod) != "dusuk":
        return None
    d = ci.linkleri_incele(mesaj)
    parca = []
    if d["reddedilen"]:
        parca.append(f"{d['reddedilen']} link açılamaz (yalnızca http/https, kullanıcı adı ya da parola içermeyen "
                     f"normal alan adları)")
    if d["fazla"]:
        parca.append(f"bir mesajda en fazla {ci.MAX_LINK} farklı site açılabilir; {d['fazla']} site atlandı")
    return ("Not: " + "; ".join(parca) + ".") if parca else None


class _Bekleyen:
    """Sunucu is parcacigi ile arayuz arasinda bir kart yaniti."""

    def __init__(self, kart):
        self.kart = kart
        self.olay = threading.Event()
        self.sonuc = None
        self.widget = None

    def yanitla(self, sonuc):
        if self.sonuc is None:
            self.sonuc = sonuc
        self.olay.set()
