"""Koc kapisi: kalici site izinleri / redleri ve kullaniciya gosterilen kart metni."""
import threading
from datetime import datetime

from . import claude_istemci as ci
from .kapi_eylem import GEZINME, TIKLAMA, ARAMA


EVET, HER_ZAMAN, HAYIR, ZAMAN_ASIMI = "evet", "her_zaman", "hayir", "zaman_asimi"     # zaman asimi = Hayir (kaydedilmez)
KARAR_KAYITLARI = (HER_ZAMAN, HAYIR)
MAX_KAYIT = 200


# ---------------------------------------------------------------- kalici site izinleri
class SiteIzinleri:
    """Site kararlari: uygulama ayarinda (oku/yaz) + istege bagli Beyin dosyasinda (beyin_yazici(kayitlar)).
    Kayit: {'site','karar': her_zaman|hayir,'tarih'}. Izin listesi = 'her_zaman' kaydi olan siteler.
    Yalniz uygulama kodu (kullanicinin kart tiklamasi / Ayarlar'da silme) degistirir; X1/X2'nin yolu yoktur."""

    def __init__(self, oku, yaz, beyin_yazici=None, saat=datetime.now, ana_is=None):
        """ana_is(fn): kaydi veritabanini kullanan is parcaciginda calistirir (ana_is.AnaIs); None = hemen, burada."""
        self._oku, self._yaz, self._beyin, self._saat = oku, yaz, beyin_yazici, saat
        self._ana_is = ana_is or (lambda fn: fn())
        self._kilit = threading.Lock()
        self.son_beyin_sonucu = None

    def kayitlar(self):
        try:
            ham = self._oku() or []
        except Exception:                        # noqa: BLE001
            ham = []
        sonuc = []
        for k in ham if isinstance(ham, list) else []:
            if (isinstance(k, dict) and ci.host_gecerli_mi(k.get("site")) and k.get("karar") in KARAR_KAYITLARI
                    and isinstance(k.get("tarih"), str)):
                sonuc.append({"site": k["site"], "karar": k["karar"], "tarih": k["tarih"][:25]})
        return sonuc[-MAX_KAYIT:]

    def izinli_siteler(self):
        return sorted({k["site"] for k in self.kayitlar() if k["karar"] == HER_ZAMAN})

    def izinli_mi(self, site):
        return site in self.izinli_siteler()

    def _sakla(self, kayitlar):
        self._yaz(kayitlar[-MAX_KAYIT:])
        if self._beyin is not None:
            try:
                self.son_beyin_sonucu = self._beyin(kayitlar[-MAX_KAYIT:])
            except Exception as e:               # noqa: BLE001 - Beyin yazilamasa da uygulama kaydi gecerli
                self.son_beyin_sonucu = {"durum": "hata", "mesaj": str(e)}

    def kaydet(self, site, karar):
        if karar not in KARAR_KAYITLARI or not ci.host_gecerli_mi(site):
            raise ValueError("geçersiz site kararı")
        kayit = {"site": site, "karar": karar, "tarih": self._saat().isoformat(timespec="seconds")}
        self._ana_is(lambda: self._ekle(kayit))

    def _ekle(self, kayit):
        with self._kilit:
            self._sakla(self.kayitlar() + [kayit])

    def sil(self, site):
        """Siteyi izin listesinden cikarir ('hayir' gecmisi kalir)."""
        with self._kilit:
            k = [x for x in self.kayitlar() if not (x["site"] == site and x["karar"] == HER_ZAMAN)]
            self._sakla(k)


# ---------------------------------------------------------------- kapi
def kart_metni(istek):
    """Kullaniciya gosterilecek kart metni."""
    site, tur = istek.get("site") or "bilinmeyen site", istek.get("tur")
    if tur == GEZINME:
        ust = f"Koç şu siteye gitmek istiyor: {site}"
        if istek.get("url"):
            ust += f"\n{str(istek['url'])[:200]}"
    elif tur == ARAMA:
        ust = f"Koç internette şunu aramak istiyor: “{istek.get('onizleme') or ''}”"
    elif tur == TIKLAMA and istek.get("tek_sefer"):
        ust = (f"Koç {site} sitesinde tıklamak istiyor. Bu tıklama giriş yapma, satın alma, ödeme ya da mesaj "
               "gönderme olabilir; onay verirsen yalnız bu tıklama yapılır.")
        if istek.get("url"):
            ust += f"\nSayfa: {str(istek['url'])[:200]}"
    elif tur == TIKLAMA:
        ust = (f"Koç {site} sitesinde tıklamak istiyor (bu istekte bu sitedeki ilk tıklama). Bir tıklama "
               "gönderme, silme ya da satın alma gibi bir işlem yapabilir; onay verirsen bu istek boyunca bu "
               "sitedeki sıradan tıklamalar yeniden sorulmaz (giriş, ödeme, gönderme olabilecekler yine sorulur).")
    else:
        ust = f"Koç {site} sitesinde yazı yazmak / form doldurmak istiyor."
        if istek.get("onizleme"):
            ust += f"\nYazılacak: “{istek['onizleme']}”"
    if istek.get("eposta"):
        ust += "\nDikkat: bu adımda bir e-posta adresi var; kişisel bilgin dışarı gidebilir."
    if istek.get("yonlendirme"):
        ust += "\nDikkat: bu adresin içinde başka bir adres var; tarayıcı başka bir siteye geçebilir."
    return f"{ust}\nDenetçi: {istek.get('neden') or 'değerlendirme alınamadı'}"
