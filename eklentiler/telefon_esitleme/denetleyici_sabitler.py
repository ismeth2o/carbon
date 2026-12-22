"""Telefon esitleme denetleyicisinin sabitleri: ayar anahtarlari, sinirlar, uyari metinleri ve eslesme evreleri."""
import ipaddress
import enum
from datetime import datetime

from core.gun import TR
from . import kimlik as km
from . import olaylar as ol


AYAR_ACIK, AYAR_ANAHTAR, AYAR_ESLESME, AYAR_SON = "acik", "anahtar_v2_dpapi", "eslesme", "son_esitleme"
AYAR_CIHAZ, AYAR_SON_IP = "cihaz_adi", "son_ip"
AYAR_ONCEKI = "onceki_eslesme"                     # teyit beklenirken eski eslesme (Kesinlesme)
AYAR_DEFTER = "nonce_defteri"                      # temiz kapanista son nonce'lar (acilista bir kez okunur, silinir)
AYAR_SON_ENGEL = ol.AYAR_SON_ENGEL                 # sessizlik izi yalniz /v2/engel cevabina bakar
ESKI_ANAHTARLAR = ("anahtar", "anahtar_dpapi")   # 0.1 duz metin / surum 1 (DPAPI): kullanilmaz, silinir
ESLESTIR_YOLU = "/v2/eslestir"
# Govde alanlari tam olarak bunlar (fazlasi/eksigi 400).
TAAHHUT_ALANLARI = frozenset({"surum", "takim", "adim", "cihaz_adi", "C"})
ACMA_ALANLARI = frozenset({"surum", "takim", "adim", "cihaz_adi", "A_ec", "A_dh", "r"})
ESKI_ALANLAR = frozenset({"surum", "takim", "cihaz_adi", "A_ec", "A_dh"})    # tek adimli eski telefon
# Telefonun onay yoklamasi: GET /v2/durum ile ayni cevap; PC bu yolu kesinlesme icin "yoklama" sayar (teyit sayilmaz).
ESLESME_YOKLAMA_YOLU = "/v2/durum?eslesme=1"
_ESKI, _TAAHHUT, _ACMA = "eski", km.ADIM_TAAHHUT, km.ADIM_AC
CIHAZ_ADI_EN_UZUN = km.CIHAZ_ADI_EN_UZUN
UYARI_YENI_SURUM = "Güvenlik güncellendi; telefonu yeniden eşleştir."
UYARI_IKI_CIHAZ = "İki cihaz aynı anda bağlanmak istedi; güvenlik için iptal edildi. Yeniden eşleştir."
UYARI_KOD_TUTMADI = "Kod telefondakiyle tutmadı; güvenlik için iptal edildi. Yeniden eşleştir."
UYARI_KALICI_DEGIL = "Eşleşti, ama anahtar bu bilgisayara kaydedilemedi; uygulama kapanınca yeniden eşleştirmen gerekecek."
UYARI_TAMAMLANMADI = "Telefon eşleşmeyi tamamlamadı; önceki durum korundu. İstersen yeniden eşleştir."
UYARI_ESKI_TELEFON = "Telefondaki Carbon eski; eşleştirmek için önce telefondaki uygulamayı güncelle."
UYARI_TAAHHUT = "Telefonun ikinci adımda gönderdiği anahtar ilk adımdakiyle tutmadı; güvenlik için iptal edildi. Yeniden eşleştir."
UYARI_KAYIP = "Yeni telefonu onaylayınca önceki telefonun erişimi hemen kapanır."
UYARI_KARAR = ("Önceki telefon hâlâ bağlanmaya çalışıyor (erişimi kapalı); yeni telefon eşleşmeyi tamamladığını bildirmedi. "
               "Önceki telefon kayıp ya da çalıntıysa “Öncekini kes”e bas; yeni telefonda eşleşme başarısız olduysa "
               "“Önceki telefona dön”.")
UYARI_ILK_TEYITSIZ = "Telefon eşleşmeyi tamamladığını bildirmedi. Telefonda bağlantı yoksa yeniden eşleştir."
KESINLESME_SN = 90                                 # onaydan sonra telefonun yeni anahtarla gelmesi icin sure; teyitsiz
                                                   # kesinlesmeden bu kadar sonra eski anahtar gelirse kullaniciya sorulur
TEYIT_PAYI_SN = 30                                 # ilk eslesmede teyit icin KESINLESME_SN'e eklenen pay
DAMGA_YAZMA_SN = 60                                # son esitleme damgalari ayara en cok bu aralikla yazilir
_DAMGALAR = (AYAR_SON, AYAR_SON_ENGEL)
DOGRULAMA_HANE = 6
KOPRU_ZAMAN_ASIMI = 5.0
_TZ = TR                                         # PC yerel saat dilimi (tek kaynak: core/gun.py)
_LOOPBACK = ipaddress.ip_network("127.0.0.0/8")
HATA_AG = "Bilgisayar bir ev ağına bağlı değil."
HATA_GENEL = "Bu ağ “Genel”; eşitleme yalnız “Özel” ağda çalışır."
HATA_PROFIL = "Ağ türü okunamadı; eşitleme yalnız “Özel” ağda çalışır."
HATA_KAPI = "Eşitleme başlatılamadı; kapı kullanımda olabilir."


class Evre(enum.Enum):
    """Yeniden eslesmenin evresi (modul notu "Kesinlesme")."""
    YOK = "yok"
    KESINLESME = "kesinlesme"
    TEYIT = "teyit"
    KARAR = "karar"


# Izinli gecisler (tek yer; _gecis disinda evre degismez). YOK -> TEYIT/KARAR yalniz acilista, diskteki onceki_eslesme
# kaydindan (_onceki_yukle). Testi: tests/test_telefon_esitleme_tur3_eslesme.py.
IZINLI_GECISLER = {
    Evre.YOK: frozenset({Evre.KESINLESME, Evre.TEYIT, Evre.KARAR}),
    Evre.KESINLESME: frozenset({Evre.YOK, Evre.TEYIT}),
    Evre.TEYIT: frozenset({Evre.YOK, Evre.KARAR}),
    Evre.KARAR: frozenset({Evre.YOK}),
}


def _iso(t):
    return datetime.fromtimestamp(t, _TZ).replace(microsecond=0).isoformat()
