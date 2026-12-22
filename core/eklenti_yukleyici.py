"""Eklenti yukleyici (P10).

Her eklenti `eklentiler/<klasor>/__init__.py` paketidir ve iki sey tanimlar:
    EKLENTI = {"ad": "...", "surum": "0.1", "aciklama": "...", "izinler": ["ag_erisimi", ...],
               "istege_bagli_izinler": ["kisisel_notlar"]}   (duz sozluk sabiti; istege_bagli_izinler isteğe bagli alan)
    def kur(baglam): ...
Kurallar:
- Kimlik klasor adidir. Etkinlik ayari `eklentiler.<klasor>.etkin` (varsayilan KAPALI), onayli izinler
  `eklentiler.<klasor>.onayli_izinler` (liste). Eklentinin kendi ayarlari `eklenti.<klasor>.*` ad alanindadir; eklentinin
  `baglam.ayarlar`'i YALNIZ bu ad alanina erisir (onay kaydi `eklentiler.*` ad alanindadir: eklenti goremez/yazamaz).
- `izinler` ZORUNLU izinlerdir (hepsi onaylanmadan kur() cagrilmaz); `istege_bagli_izinler` tek tek onaylanir/geri
  alinir, onaylanmazsa eklenti yine yuklenir ama `baglam.izin_var(ad)` False doner ve durum API o veriyi vermez.
- Kapali ya da izinleri onaylanmamis eklentinin KODU CALISTIRILMAZ: bilgi (EKLENTI) dosyadan ast ile sabit olarak okunur.
- Import ya da kur() hatasi uygulamayi durdurmaz: eklenti "hata" durumuna gecer (Ayarlar'da gorunur), print + logging ile
  yazilir; o ana kadar yaptigi kayitlar (olay aboneligi, sayfa, yuva, ayar bolumu, kilit saglayici) geri alinir.
- Dinleyici hatalari olay yolunda yalitilir ve eklentinin adiyla kaydedilir (Ayarlar'da gorunur).
- Guvenlik 8: hatali bir eklenti (SystemExit/KeyboardInterrupt firlatan kur(), geri alma sirasinda patlayan temizlik
  fonksiyonu, okunamayan klasor ...) yalnizca KENDISI "hata" durumuna gecer; sonraki eklentiler yine yuklenir
  (yukleme_uyarisi() kullaniciya tek, sakin bir satir verir).
- Guvenlik 8: tablo oneki `ek_<kimlik>_` tek basina belirsizdi: "site" eklentisi "ek_site_engeli_*" tablolarini
  (site_engeli'nin) kendi tablosu gibi olusturup okuyabiliyordu. Artik bir ad, ONEKI DAHA UZUN baska bir bilinen
  eklentinin ad alanina dusuyorsa reddedilir (en uzun onek kazanir; bkz. sema_dogrula, diger_kimlikler).
Not: eklentiler ayni Python surecinde calisir (kum havuzu degildir); izinler kullaniciya ne yapacagini bildirir ve
onaysiz kurulumu engeller. Gercek eklentiler eklenmeden once guvenlik incelemesi gerekir.
"""
import importlib.util
import logging
import sys
import traceback
import types
from pathlib import Path

from core import olay_yolu as oy
from core.eklenti_sema import (  # noqa: F401
    _AD_RE, _TABLO_IFADE, _INDEKS_IFADE, _YASAK_SOZCUK, _REFERANS, tablo_oneki, sema_ifadeleri, ad_baskasinin_mi,
    sema_dogrula, _ad_dogrula)
from core.eklenti_bilgisi import (  # noqa: F401
    IZIN_ACIKLAMALARI, KAPALI, IZIN_BEKLIYOR, YUKLENDI, HATA, GECERSIZ, DURUM_METINLERI, _acik_mi, EklentiBilgisi,
    bilgi_oku)
from core.eklenti_baglami import (  # noqa: F401
    _AYAR_ANAHTAR_RE, EklentiAyarlari, EklentiOlayYolu, ServisKaydi, _guvenli_yaz, EklentiBaglami)

_log = logging.getLogger("derstakip.eklenti")

VARSAYILAN_KLASOR = Path(__file__).resolve().parent.parent / "eklentiler"
VARSAYILAN_PAKET = "eklentiler"


class EklentiYukleyici:
    def __init__(self, ayarlar=None, klasor=None, paket=None, yol=None):
        self.ayarlar = ayarlar
        self.klasor = Path(klasor) if klasor is not None else VARSAYILAN_KLASOR
        self.paket = paket or (VARSAYILAN_PAKET if klasor is None else f"_eklenti_{abs(hash(str(self.klasor)))}")
        self.yol = yol or oy.varsayilan()
        self.servisler = ServisKaydi()
        self.bilgiler = {}
        self._baglamlar = {}

    # ---- ayarlar
    def _ayar(self, k, v=None):
        try:
            return self.ayarlar.get(k, v) if self.ayarlar is not None else v
        except Exception:
            return v

    def etkin_mi(self, kimlik):
        return _acik_mi(self._ayar(f"eklentiler.{kimlik}.etkin", False))

    def etkinlestir(self, kimlik, acik=True):
        if self.ayarlar is not None:
            self.ayarlar.set(f"eklentiler.{kimlik}.etkin", bool(acik))

    def onayli_izinler(self, kimlik):
        v = self._ayar(f"eklentiler.{kimlik}.onayli_izinler", []) or []
        if isinstance(v, str):
            v = [x.strip() for x in v.split(",") if x.strip()]
        return set(v)

    def izinleri_onayla(self, kimlik, izinler):
        """Onayli izin kumesini TAM olarak verilen kume yapar (zorunlu + istenen isteğe bagli)."""
        if self.ayarlar is not None:
            self.ayarlar.set(f"eklentiler.{kimlik}.onayli_izinler", sorted(set(izinler)))

    def zorunlu_izinleri_onayla(self, kimlik):
        """Zorunlu izinleri onaylar; daha once verilmis isteğe bagli onaylar korunur."""
        b = self.bilgiler.get(kimlik)
        if b is not None:
            self.izinleri_onayla(kimlik, self.onayli_izinler(kimlik) | set(b.izinler))

    def istege_bagli_izin_ayarla(self, kimlik, izin, acik=True):
        """Tek bir isteğe bagli izni onaylar (acik=True) ya da geri alir. Zorunlu/bilinmeyen izin icin ValueError."""
        b = self.bilgiler.get(kimlik)
        if b is None or izin not in b.istege_bagli:
            raise ValueError(f"'{izin}' bu eklentinin isteğe bağlı izni değil")
        onayli = self.onayli_izinler(kimlik)
        self.izinleri_onayla(kimlik, (onayli | {izin}) if acik else (onayli - {izin}))

    def izin_onayi_gerekli(self, kimlik):
        """Zorunlu izinlerin hepsi onayli degilse True (isteğe bagli izinler kurulumu engellemez)."""
        b = self.bilgiler.get(kimlik)
        return bool(b) and not set(b.izinler) <= self.onayli_izinler(kimlik)

    def verilen_izinler(self, kimlik):
        """Eklentiye fiilen verilen izinler: (zorunlu + isteğe bagli) ve onayli olanlar."""
        b = self.bilgiler.get(kimlik)
        return (set(b.izinler) | set(b.istege_bagli)) & self.onayli_izinler(kimlik) if b else set()

    # ---- tarama (kod calistirmaz)
    def tara(self):
        bulunan = {}
        try:
            girdiler = sorted(self.klasor.iterdir(), key=lambda p: p.name) if self.klasor.is_dir() else []
        except OSError as e:
            _guvenli_yaz(f"[Eklenti] eklenti klasörü okunamadı: {e}")
            girdiler = []
        if girdiler:
            for d in girdiler:
                init = d / "__init__.py"
                try:
                    if not d.is_dir() or not init.is_file() or d.name.startswith("__"):
                        continue
                except OSError:                      # okunamayan klasor: yalniz o atlanir
                    continue
                b = self.bilgiler.get(d.name) or EklentiBilgisi(kimlik=d.name, yol=d)
                if b.durum not in (YUKLENDI, HATA):
                    try:
                        m = bilgi_oku(init)
                        b.ad, b.surum, b.aciklama = str(m["ad"]), str(m["surum"]), str(m["aciklama"])
                        b.izinler = list(m["izinler"])
                        b.istege_bagli = list(m.get("istege_bagli_izinler", []))
                        b.durum, b.hata = KAPALI, None
                    except Exception as e:           # noqa: BLE001
                        b.ad = b.ad or d.name
                        b.durum, b.hata = GECERSIZ, f"{type(e).__name__}: {e}"
                        self._hata_yaz(b, "bilgi okunamadı")
                bulunan[d.name] = b
        self.bilgiler = bulunan
        return list(bulunan.values())

    # ---- yukleme
    def _paketi_hazirla(self):
        if self.paket not in sys.modules:
            if self.paket == VARSAYILAN_PAKET and self.klasor == VARSAYILAN_KLASOR:
                importlib.import_module(self.paket)
            else:
                m = types.ModuleType(self.paket)
                m.__path__ = [str(self.klasor)]
                sys.modules[self.paket] = m

    def _ice_aktar(self, b):
        ad = f"{self.paket}.{b.kimlik}"
        if ad in sys.modules:
            return sys.modules[ad]
        spec = importlib.util.spec_from_file_location(ad, b.yol / "__init__.py",
                                                      submodule_search_locations=[str(b.yol)])
        modul = importlib.util.module_from_spec(spec)
        sys.modules[ad] = modul
        try:
            spec.loader.exec_module(modul)
        except BaseException:
            sys.modules.pop(ad, None)
            raise
        return modul

    def _hata_yaz(self, b, baglam):
        try:
            print(f"[Eklenti] {b.kimlik}: {baglam}: {b.hata}")
        except BaseException:                        # noqa: BLE001
            pass
        try:
            _log.error("eklenti %s: %s: %s\n%s", b.kimlik, baglam, b.hata, b.iz or "")
        except BaseException:                        # noqa: BLE001
            pass

    def yukle(self, kimlik, durum_api=None, db=None):
        b = self.bilgiler.get(kimlik)
        if b is None or b.durum in (GECERSIZ, YUKLENDI):
            return b
        if not self.etkin_mi(kimlik):
            b.durum = KAPALI
            return b
        if self.izin_onayi_gerekli(kimlik):
            b.durum = IZIN_BEKLIYOR
            return b
        baglam = None
        try:
            verilen = self.verilen_izinler(kimlik)
            api = durum_api.izinli(verilen) if durum_api is not None else None
            baglam = EklentiBaglami(b, self.yol, api, self.servisler, self.ayarlar, db, verilen,
                                    diger_kimlikler=[k for k in self.bilgiler if k != kimlik])
            self._paketi_hazirla()
            modul = self._ice_aktar(b)
            kur = getattr(modul, "kur", None)
            if not callable(kur):
                raise AttributeError("kur(baglam) fonksiyonu yok")
            kur(baglam)
        except BaseException as e:                   # noqa: BLE001 - SystemExit/KeyboardInterrupt dahil: yalniz bu eklenti
            if baglam is not None:
                baglam.geri_al()
            try:
                b.durum, b.hata, b.iz = HATA, f"{type(e).__name__}: {e}", traceback.format_exc()
            except BaseException:                    # noqa: BLE001 - str(e) bile patlayabilir
                b.durum, b.hata, b.iz = HATA, type(e).__name__, None
            self._hata_yaz(b, "yüklenemedi")
            return b
        b.durum, b.hata, b.iz, b.modul = YUKLENDI, None, None, modul
        self._baglamlar[kimlik] = baglam
        print(f"[Eklenti] {kimlik} yüklendi")
        return b

    def yukle_hepsi(self, durum_api=None, db=None):
        """Her eklenti ayri yuklenir: biri ne yaparsa yapsin (hata, SystemExit ...) sonrakiler yine yuklenir."""
        self.tara()
        for kimlik in list(self.bilgiler):
            try:
                self.yukle(kimlik, durum_api, db)
            except BaseException as e:               # noqa: BLE001 - son guvenlik agi
                b = self.bilgiler.get(kimlik)
                if b is not None:
                    b.durum, b.hata = HATA, type(e).__name__
                    self._hata_yaz(b, "yüklenemedi")
        return list(self.bilgiler.values())

    def hatali_eklentiler(self):
        """Etkinlestirilmis ama yuklenemeyen eklentilerin gorunen adlari."""
        return [b.ad or b.kimlik for b in self.bilgiler.values() if b.durum == HATA]

    def yukleme_uyarisi(self):
        """Kullaniciya tek, sakin satir (yoksa None): hangi eklenti acilamadi, digerleri calisiyor, ayrinti nerede."""
        adlar = self.hatali_eklentiler()
        if not adlar:
            return None
        ne = adlar[0] if len(adlar) == 1 else ", ".join(adlar[:3]) + (" ..." if len(adlar) > 3 else "")
        ek = "eklentisi" if len(adlar) == 1 else "eklentileri"
        return (f"{ne} {ek} bu açılışta başlatılamadı; diğer her şey normal çalışıyor. "
                "Ayrıntıyı Ayarlar > Eklentiler'de görebilirsin.")

    def kapat(self, kimlik):
        """Calisan eklentiyi yeniden baslatma gerektirmeden kapatir: kayitlar geri alinir, kisitlama saglayicilari
        birakilir (devre_disi_birak), temizlik_kaydet fonksiyonlari cagrilir. Donus: True (kapatildi) / False (yuklu degildi)."""
        baglam = self._baglamlar.pop(kimlik, None)
        b = self.bilgiler.get(kimlik)
        if baglam is not None:
            baglam.geri_al()
        if b is not None and b.durum == YUKLENDI:
            b.durum = KAPALI
        return baglam is not None

    def kaldir_hepsi(self):
        """Yuklu eklentilerin tum kayitlarini geri alir (testler / kapanis)."""
        for kimlik, baglam in list(self._baglamlar.items()):
            baglam.geri_al()
            b = self.bilgiler.get(kimlik)
            if b is not None and b.durum == YUKLENDI:
                b.durum = KAPALI
        self._baglamlar.clear()

    # ---- hata gorunumu
    def hatalar(self, kimlik):
        """Ayarlar icin: yukleme hatasi + olay dinleyicisi hatalari + kisitlama saglayici hatalari (metin listesi)."""
        b = self.bilgiler.get(kimlik)
        sonuc = []
        if b is not None and b.hata:
            sonuc.append(b.hata)
        sonuc += [f"'{h['olay']}' olayında: {h['hata']}" for h in self.yol.sahip_hatalari(kimlik)]
        for h in _kilit_hatalari(kimlik):
            sonuc.append(f"kısıtlama sağlayıcısı ({h['metot']}): {h['hata']}")
        return sonuc


_KOORDINATORLER = []


def _kilit_hatalari(kimlik):
    return [h for k in _KOORDINATORLER for h in k.hatalar if h.get("sahip") == kimlik]


def koordinator_kaydet(k):
    """main_window: kilit koordinatorunun hatalari Ayarlar'daki eklenti hatalarina eklensin."""
    if k not in _KOORDINATORLER:
        _KOORDINATORLER.append(k)


def koordinator_kaldir(k):
    if k in _KOORDINATORLER:
        _KOORDINATORLER.remove(k)


_ETKIN = [None]


def etkin_yukleyici():
    """Uygulamanin (MainWindow) kurdugu yukleyici; yoksa None."""
    return _ETKIN[0]


def etkin_yukleyici_ayarla(y):
    _ETKIN[0] = y
