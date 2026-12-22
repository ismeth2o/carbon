"""Telefon esitleme v2 protokol sabitleri: surum, takim, sinirlar, baslik adlari ve sonuc kodlari."""
import re

from . import kripto as kr


SURUM = 2
TAKIM = "p384+modp3072"
ALFABE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # 32 sembol = 5 bit; karisan I, O, 0, 1 yok
KOD_UZUNLUK = 20                                   # 100 bit
KOD_TUZU = b"opus-v2-kod"
T_ONEKI = b"opus-v2-eslestir"
BILGI_KOK, BILGI_SAS = b"opus-v2 kok", b"opus-v2 sas"
BILGI_T2P, BILGI_P2T = b"opus-v2 tel->pc", b"opus-v2 pc->tel"
AAD_ONEKI = "opus-v2"
ANAHTAR_BAYT = 48
KOD_SURESI_SN = 300                                # eslestirme kodu (ve onay bekleyen aday) 5 dk gecerli
ZAMAN_PAYI_SN = 60
NONCE_SURESI_SN = 300
EN_FAZLA_NONCE = 5000                              # dolarsa yeni istek reddedilir (bellek siniri)
HATA_SINIRI = 20                                   # 1 dk'da bundan FAZLA hata -> IP kilidi
HATA_PENCERESI_SN = 60
KILIT_SURESI_SN = 300
EN_FAZLA_IP = 256                                  # hata tablosu siniri; dolarsa kalanlar ortak kovaya (kilidi de ortak)
DEFTER_SURUMU = 1                                  # temiz kapanista saklanan nonce defterinin bicimi (defter_disa)
# Anahtarla dogrulanmis ama kabul edilmeyen istek (SAAT ya da ACILIS cevabi): ayni nonce ikinci kez gelirse (yakalanmis
# istegin yeniden oynatilmasi) hata sayilir ve bilgi veren cevap verilmez; IP basina dakikada SAAT_SINIRI'ndan fazlasi da
# hata sayilir. Boylece bayat istekler IP kilidine sayilir ve anahtarin hala gecerli olup olmadigi bedavaya ogrenilemez.
SAAT_SINIRI = 10
SAAT_NONCE_SURESI_SN = 3600
EN_FAZLA_SAAT_NONCE = 5000
CIHAZ_ADI_EN_UZUN = 40
BASLIK_ZAMAN, BASLIK_NONCE = "X-Opus-Zaman", "X-Opus-Nonce"
BASLIK_IMZA = "X-Opus-Imza"                        # yalniz eslestirme (HMAC-SHA384, 96 hex)
BASLIK_MUHUR = "X-Opus-Muhur"                      # yalniz GET (bos metnin muhru, 56 hex)
# Istekte "1": cevap AAD'sinin sonuna PC'nin dinledigi "ip:port" eklenir (aktarici telefonun gozunde ayri adres olur).
# Baslik dogrulanmaz; telefon bir kez bagli cevap gorduyse bagsizi bir daha kabul etmez (sozlesme "Adres baglama").
BASLIK_ADRES = "X-Opus-Adres"
# Iki adimli eslestirme (taahhut-acma): govdedeki "adim" alani.
ADIM_TAAHHUT, ADIM_AC = "taahhut", "ac"
TAAHHUT_ONEKI = b"opus-v2-taahhut"
TAAHHUT_SIR_BAYT = 32
MUHUR_EN_KISA = kr.GCM_NONCE + kr.GCM_ETIKET
_ZAMAN_RE = re.compile(r"[0-9]{1,12}")
_NONCE_RE = re.compile(r"[0-9a-f]{32}")
_IMZA_RE = re.compile(r"[0-9a-f]{96}")
_MUHUR_RE = re.compile(r"[0-9a-f]{56}")
_EC_RE = re.compile(r"04[0-9a-f]{192}")
_DH_RE = re.compile(r"[0-9a-f]{768}")
_TAAHHUT_RE = re.compile(r"[0-9a-f]{96}")
_SIR_RE = re.compile(r"[0-9a-f]{64}")
TAMAM, RED, KILITLI = "tamam", "red", "kilitli"
# Istek anahtarla DOGRULANDI ama zaman damgasi pencerenin disinda (iki cihazin saati farkli). Yine reddedilir; yalniz
# cevap "saat" der ki telefon gercek nedeni gosterebilsin.
SAAT = "saat"
# Istek anahtarla DOGRULANDI ama acilis penceresinde (bkz. Dogrulayici.acilis_anahtarlari): PC yeni acildi, onceki
# calismanin nonce defteri yok ve istek acilistan once yakalanmis olabilir. Kabul edilmez, islem yapilmaz; cevap muhurlu
# 503 {"hata": "mesgul"} (telefon "islenmedi" bilir, biraz sonra yeni istekle dener). Donuste anahtar da verilir.
ACILIS = "acilis"
# Istek anahtarla DOGRULANDI, zamani pencerede, ama nonce'u bu calismada zaten kabul edilmis ve cagiranin verdigi
# `tekrar(nonce)` sinamasi True dedi: ayni istegin bayt bayt tekrari ve cevabi onbellekte (cevap_onbellegi). Islem
# YAPILMAZ; cagiran saklanan cevabi yeniden muhurler. Donuste tur ve anahtar da verilir.
TEKRAR = "tekrar"
ESLI, BEKLEYEN, ADAY = "esli", "bekleyen", "aday"
# Yeniden eslestirmede "Onayla"dan sonra ESKI esli anahtar (denetleyici "Kesinlesme"). Erisimi YOKTUR: onunla gelen her
# istek reddedilir; yalniz taninir ki PC "onceki telefon hala baglaniyor" diye kullaniciya sorabilsin ve kullanici
# "Onceki telefona don" derse anahtar yeniden esli olabilsin.
ONCEKI = "onceki"
