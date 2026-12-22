"""Olay yolu (P10): Qt'siz, senkron, hata yalitimli yayin/abone.

Bir dinleyicinin hatasi digerlerini ve uygulamayi bozmaz: yakalanir, loglanir (print + logging) ve `hatalar` listesine
eklenir (Ayarlar > Eklentiler bu listeyi gosterir). Dinleyiciler kayit sirasiyla, yayinlayan ile ayni is parcaciginda
cagrilir. Yayin sirasinda yeni abone/abonelik iptali guvenlidir (liste kopyasi uzerinde donulur).

Standart olaylar (ad -> yuk sozlugu; tum yuklere ayrica "zaman" (ISO metin) eklenir):
  oturum_basladi      {oturum_id, ders_id}
  oturum_bitti        {oturum_id, ders_id, net_sn}
  oturum_duraklatildi {oturum_id, ders_id, neden}            neden: "kullanici" | "kamera" | "diger"
  mola_basladi        {tur, ders_id, sure_sn}                tur: "mola" | "ihtiyac"
  mola_bitti          {tur, ders_id}
  asim_basladi        {ders_id}
  asim_bitti          {ders_id, asim_sn}
  ceza_yazildi        {ders_id, sn, neden}                   neden: "asim" | "durum"
  hedef_guncellendi   {tarih, hedef_dk, etkin_dk, plan_dk, neden}   neden: "kucultuldu" | "yeni_gun" | "acilis"
  cekirdek_tutuldu    {tarih, yapilan_dk, cekirdek_dk}       gunde bir kez
  gun_tamamlandi      {tarih, yapilan_dk, etkin_dk}          gunun etkin hedefine ilk ulasildigi an, gunde bir kez
  gun_degisti         {onceki, yeni}                         mantiksal gun (ISO tarih)
  kilit_degisti       {kilitli, sebep, seviye, kalan_sn}
  seviye_degisti      {onceki, yeni}                         "hafif" | "orta" | "siki"
  kamera_olayi        {olay}                                 phone_seen / phone_gone / person_lost / person_seen
  uygulama_acildi     {}
  uygulama_kapaniyor  {}
  koc_onerisi        {dosya, baslik, oncelik}               Koc eklentisi yonetici icin oneri kutusuna oneri yazdi
  uygulama_engellendi {exe, pid, eylem}                      eylem: "kapatildi" | "izin" | "kapatilamadi" (Oyun engelleyici)
"""
import logging
import traceback

from core.gun import tr_simdi_metin

_log = logging.getLogger("derstakip.olay_yolu")

OTURUM_BASLADI = "oturum_basladi"
OTURUM_BITTI = "oturum_bitti"
OTURUM_DURAKLATILDI = "oturum_duraklatildi"
MOLA_BASLADI = "mola_basladi"
MOLA_BITTI = "mola_bitti"
ASIM_BASLADI = "asim_basladi"
ASIM_BITTI = "asim_bitti"
CEZA_YAZILDI = "ceza_yazildi"
HEDEF_GUNCELLENDI = "hedef_guncellendi"
CEKIRDEK_TUTULDU = "cekirdek_tutuldu"
GUN_TAMAMLANDI = "gun_tamamlandi"
GUN_DEGISTI = "gun_degisti"
KILIT_DEGISTI = "kilit_degisti"
SEVIYE_DEGISTI = "seviye_degisti"
KAMERA_OLAYI = "kamera_olayi"
UYGULAMA_ACILDI = "uygulama_acildi"
UYGULAMA_KAPANIYOR = "uygulama_kapaniyor"
KOC_ONERISI = "koc_onerisi"
UYGULAMA_ENGELLENDI = "uygulama_engellendi"

STANDART_OLAYLAR = {
    OTURUM_BASLADI: ("oturum_id", "ders_id"),
    OTURUM_BITTI: ("oturum_id", "ders_id", "net_sn"),
    OTURUM_DURAKLATILDI: ("oturum_id", "ders_id", "neden"),
    MOLA_BASLADI: ("tur", "ders_id", "sure_sn"),
    MOLA_BITTI: ("tur", "ders_id"),
    ASIM_BASLADI: ("ders_id",),
    ASIM_BITTI: ("ders_id", "asim_sn"),
    CEZA_YAZILDI: ("ders_id", "sn", "neden"),
    HEDEF_GUNCELLENDI: ("tarih", "hedef_dk", "etkin_dk", "plan_dk", "neden"),
    CEKIRDEK_TUTULDU: ("tarih", "yapilan_dk", "cekirdek_dk"),
    GUN_TAMAMLANDI: ("tarih", "yapilan_dk", "etkin_dk"),
    GUN_DEGISTI: ("onceki", "yeni"),
    KILIT_DEGISTI: ("kilitli", "sebep", "seviye", "kalan_sn"),
    SEVIYE_DEGISTI: ("onceki", "yeni"),
    KAMERA_OLAYI: ("olay",),
    UYGULAMA_ACILDI: (),
    UYGULAMA_KAPANIYOR: (),
    KOC_ONERISI: ("dosya", "baslik", "oncelik"),
    UYGULAMA_ENGELLENDI: ("exe", "pid", "eylem"),
}
HATA_LISTESI_UST_SINIR = 50


class OlayYolu:
    def __init__(self):
        self._dinleyiciler = {}          # olay adi -> [(fonksiyon, sahip)]
        self.hatalar = []                # [{olay, sahip, hata, iz}] (en yeni sonda; ust sinirli)

    # ---- abonelik
    def abone_ol(self, olay, fonksiyon, sahip=None):
        """fonksiyon(yuk: dict). sahip: eklenti adi (hata raporu ve toplu iptal icin). Ayni fonksiyon iki kez eklenmez.
        Bilinmeyen (standart disi) olay adlarina da abone olunabilir: eklentiler kendi olaylarini yayabilir."""
        liste = self._dinleyiciler.setdefault(str(olay), [])
        if not any(f == fonksiyon for f, _ in liste):      # == : bagli metotlar her erisimde yeni nesne
            liste.append((fonksiyon, sahip))
        return fonksiyon

    def abonelikten_cik(self, olay, fonksiyon):
        liste = self._dinleyiciler.get(str(olay), [])
        liste[:] = [(f, s) for f, s in liste if f != fonksiyon]

    def sahibin_aboneliklerini_kaldir(self, sahip):
        for liste in self._dinleyiciler.values():
            liste[:] = [(f, s) for f, s in liste if s != sahip]

    def dinleyici_sayisi(self, olay):
        return len(self._dinleyiciler.get(str(olay), []))

    # ---- yayin
    def yayinla(self, olay, yuk=None):
        """Senkron yayin. Donus: hatasiz calisan dinleyici sayisi. Hicbir hata disari sizmaz."""
        veri = dict(yuk or {})
        veri.setdefault("zaman", tr_simdi_metin(dilimli=False))
        basarili = 0
        for fonksiyon, sahip in list(self._dinleyiciler.get(str(olay), [])):
            try:
                fonksiyon(dict(veri))                 # her dinleyici kendi kopyasini alir (biri degistirirse digeri etkilenmez)
                basarili += 1
            except Exception as e:                    # noqa: BLE001 - yalitim amacli
                self._hata_kaydet(olay, sahip, e)
        return basarili

    def _hata_kaydet(self, olay, sahip, e):
        iz = traceback.format_exc()
        kayit = {"olay": str(olay), "sahip": sahip, "hata": f"{type(e).__name__}: {e}", "iz": iz,
                 "zaman": tr_simdi_metin(dilimli=False)}
        self.hatalar.append(kayit)
        del self.hatalar[:-HATA_LISTESI_UST_SINIR]
        _log.error("[OlayYolu] '%s' dinleyicisi hata verdi (%s): %s", olay, sahip or "cekirdek", kayit["hata"])
        _log.error("olay dinleyicisi hatasi: %s (%s)\n%s", olay, sahip, iz)

    def sahip_hatalari(self, sahip):
        return [h for h in self.hatalar if h["sahip"] == sahip]

    def temizle(self):
        """Testler icin: tum abonelikleri ve hata kayitlarini siler."""
        self._dinleyiciler.clear()
        self.hatalar.clear()


_VARSAYILAN = OlayYolu()


def varsayilan():
    """Uygulama genelinde tek olay yolu."""
    return _VARSAYILAN


def yayinla(olay, yuk=None):
    return _VARSAYILAN.yayinla(olay, yuk)


def abone_ol(olay, fonksiyon, sahip=None):
    return _VARSAYILAN.abone_ol(olay, fonksiyon, sahip)


# ----------------------------------------------------------------------------- oturum modu gecisleri
def mod_gecisi_olaylari(eski, yeni, ders_id=None, oturum_id=None, sure_sn=None, asim_sn=None, neden="kullanici"):
    """Oturum makinesi modu degisince yayinlanacak (olay, yuk) listesi (saf fonksiyon; test edilebilir).
    Modlar: BOS / CALISMA / DURAKLAMA / MOLA / IHTIYAC / ASIM. oturum_basladi/bitti burada uretilmez (Sinyal yan
    etkisinden gelir)."""
    olaylar = []
    if eski == yeni:
        return olaylar
    tur = {"MOLA": "mola", "IHTIYAC": "ihtiyac"}
    if eski in tur:
        olaylar.append((MOLA_BITTI, {"tur": tur[eski], "ders_id": ders_id}))
    if eski == "ASIM":
        olaylar.append((ASIM_BITTI, {"ders_id": ders_id, "asim_sn": int(asim_sn or 0)}))
    if yeni in tur:
        olaylar.append((MOLA_BASLADI, {"tur": tur[yeni], "ders_id": ders_id, "sure_sn": int(sure_sn or 0)}))
    elif yeni == "ASIM":
        olaylar.append((ASIM_BASLADI, {"ders_id": ders_id}))
    elif yeni == "DURAKLAMA":
        olaylar.append((OTURUM_DURAKLATILDI, {"oturum_id": oturum_id, "ders_id": ders_id, "neden": neden}))
    return olaylar
