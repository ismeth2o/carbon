"""Site engeli liste sunucusunun sabit metinleri ve kucuk bicim yardimcilari."""
from . import alanlar as al
from . import istemci as ist


SINIR_UYARISI = (f"Liste bilgisayar için {al.EN_FAZLA_ALAN} alan adı sınırını aşıyor; sondaki siteler engellenmeyecek. "
                 "Kullanmadığın sitelerin engelini kaldırabilir ya da onları silebilirsin.")
BEKLEME_METNI = "Ders bitince geçerli olacak"
ELLE_BEKLEME_METNI = "Engel bitince geçerli olacak"      # dersten bagimsiz (elle) engel surerken azaltma
ZATEN_VAR = "Bu site zaten listede."
CIHAZLAR = ("pc", "telefon")
# yardimci kodu -> cihaz_ozeti pc.durum
_PC_DURUM = {ist.KURULU_DEGIL: "kurulu_degil", ist.BEKLENIYOR: "bekleniyor", ist.YANIT_YOK: "sorun",
             ist.REDDETTI: "sorun", ist.HATA: "sorun", ist.TAMAM: "hazir"}
ROZET_METINLERI = {
    "engelli": "Site engeli açık · {sayi} site",
    "sorun": "Site engeli şu an çalışmıyor",
    "kurulu_degil": "Site engeli kapalı · yardımcı kurulu değil",
    "elle": "Site engeli bu ders için kapalı · ders bitince açılır",
    "kapali": "Site engeli · ders başlayınca açılır",
    # dersten bagimsiz (elle) engel; "elle" anahtari eskiden beri "bu ders icin kapatildi" demek, degismez
    "elle_sureli": "{sayi} site engelli · {bitis}{ek} kadar",
    "elle_suresiz": "{sayi} site engelli · sen kapatana kadar",
    # saatli engel (takvim nedeni; ders yokken)
    "takvim": "Saatli engel: {bas}–{bit} arası açık",
}
# elle_baslatilabilir / elle_baslat red metinleri (tek satir; ilk dort spec-IV §6 blok neden satirlari)
ELLE_RED = {
    "kurulu_degil": "Başlatmak için önce yardımcıyı kur.",
    "kullanilmiyor": "Site engeli Ayarlar'da kapalı.",
    "liste_bos": "Listede bilgisayarda engellenecek site yok.",
    "sorun": "Yardımcı yanıt verince başlatabilirsin.",
    "ders": "Ders sürüyor; engel ders boyunca zaten devrede.",
    "zaten": "Engel zaten açık.",
    "gecersiz_sure": "Süre seçilemedi; süresiz ya da 25/50 dk seç.",
    "kisaltma": "Engel zaten daha uzun süre için açık; kısaltmak için önce engeli durdur.",
}
# HH:MM'den sonra yonelme eki (son okunan sayinin son sesine gore): 21:40'a, 21:00'e, 21:30'a, 21:06'ya
_BIRLER_EKI = {0: "'a", 1: "'e", 2: "'ye", 3: "'e", 4: "'e", 5: "'e", 6: "'ya", 7: "'ye", 8: "'e", 9: "'a"}
_ONLAR_EKI = {1: "'a", 2: "'ye", 3: "'a", 4: "'a", 5: "'ye"}


def saat_eki(hhmm):
    """'21:40' -> "'a" ("21:40'a kadar"). Dakika 00 ise saat okunur; 00:00 -> sıfır'a."""
    sa, dk = (int(x) for x in hhmm.split(":"))
    n = dk or sa
    if n % 10:
        return _BIRLER_EKI[n % 10]
    if n == 0:
        return "'a"
    return _ONLAR_EKI.get(n // 10, "'e")


def _hedef(pc, telefon):
    if pc and telefon:
        return al.HEDEF_IKISI
    return al.HEDEF_PC if pc else al.HEDEF_TELEFON


def _harf(ad):
    for c in ad:
        if c.isalnum():
            return "İ" if c == "i" else c.upper()
    return "?"
