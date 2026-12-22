"""YOLO modelini YALNIZ yerel dosyadan yukler; eksik model internetten indirilmez (tur 8).

Ultralytics, `YOLO("yolo11x.pt")` gibi bir adla dosya bulamazsa modeli kendiliginden indirir; ayrica eksik paketleri
pip ile kurmaya calisabilir. Bu modul ikisini de engeller:
- Dosya yalniz yerelde aranir (mutlak yol ya da bu klasor; calisma klasoru ARANMAZ: oraya birakilmis bir .pt
  pickle oldugu icin acilirken kod calistirabilir). Bulunamazsa YOLO hic cagrilmaz, anlasilir hata yazilir, None doner.
- Bilinen modeller (model_karmalari.json) acilmadan once SHA-256 ile denetlenir; ozet uymazsa dosya ACILMAZ.
- Ultralytics ice aktarilmadan once cevrimdisi ortam degiskenleri kurulur (YOLO_OFFLINE, YOLO_AUTOINSTALL).
cv2 / ultralytics / torch ice aktarmaz (testler bu paketler olmadan calisir); yukleyici disaridan verilebilir.
"""
import hashlib
import json
import os

KLASOR = os.path.dirname(os.path.abspath(__file__))
KARMA_DOSYASI = os.path.join(KLASOR, "model_karmalari.json")
_karma_onbellegi = {}                     # (yol, boyut, mtime) -> sha256 (ayni dosya tekrar tekrar okunmasin)

# Ultralytics: True -> is_online() False (indirme yok); False -> eksik paket otomatik kurulmaz.
CEVRIMDISI_ORTAM = {"YOLO_OFFLINE": "True", "YOLO_AUTOINSTALL": "False"}


def cevrimdisi_ortam_kur(ortam=None):
    """Ultralytics ice aktarilmadan ONCE cagrilir. ortam: varsayilan os.environ."""
    ortam = os.environ if ortam is None else ortam
    for ad, deger in CEVRIMDISI_ORTAM.items():
        ortam[ad] = deger
    return ortam


def model_yolu_bul(model_adi, klasorler=None):
    """Yerel model dosyasinin mutlak yolu | None. Ad bir URL ise (indirme demektir) None."""
    ad = str(model_adi or "").strip()
    if not ad or "://" in ad:
        return None
    if os.path.isabs(ad):
        return ad if os.path.isfile(ad) else None
    for k in (klasorler if klasorler is not None else (KLASOR,)):
        yol = os.path.join(k, ad)
        if os.path.isfile(yol):
            return os.path.abspath(yol)
    return None


def bilinen_karmalar(dosya=None):
    """{model adi: sha256} (model_karmalari.json). Okunamazsa bos sozluk."""
    try:
        with open(dosya or KARMA_DOSYASI, encoding="utf-8") as f:
            veri = json.load(f)
        return {ad: str(b["sha256"]).lower() for ad, b in veri.get("modeller", {}).items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def dosya_karmasi(yol):
    st = os.stat(yol)
    anahtar = (os.path.abspath(yol), st.st_size, st.st_mtime_ns)
    if anahtar not in _karma_onbellegi:
        h = hashlib.sha256()
        with open(yol, "rb") as f:
            for parca in iter(lambda: f.read(1 << 20), b""):
                h.update(parca)
        _karma_onbellegi[anahtar] = h.hexdigest()
    return _karma_onbellegi[anahtar]


def karma_dogrula(yol, karmalar=None):
    """(gecerli, mesaj). Adi model_karmalari.json'da olan dosyanin ozeti uymalidir; listede olmayan (kullanicinin
    kendi sectigi) model icin (True, uyari) doner. Okunamayan dosya gecersizdir."""
    karmalar = bilinen_karmalar() if karmalar is None else karmalar
    ad = os.path.basename(str(yol))
    beklenen = karmalar.get(ad)
    if beklenen is None:
        return True, f"UYARI: '{ad}' bilinen modellerden degil; ozeti denetlenmedi."
    try:
        gercek = dosya_karmasi(yol)
    except OSError as e:
        return False, f"HATA: Model okunamadi ('{yol}'): {e}"
    if gercek != beklenen:
        return False, (f"HATA: '{ad}' beklenen dosya degil (SHA-256 uymuyor); acilmadi. Dosyayi silip kurulumu "
                       f"yeniden calistir.")
    return True, ""


def eksik_model_metni(model_adi):
    return (f"HATA: Model dosyasi bulunamadi: '{model_adi}'. Model internetten indirilmez; dosyayi "
            f"takipkamera klasorune kendin koy ya da bu algilamayi kapat.")


def yolo_yukle(model_adi, yukleyici=None, klasorler=None):
    """Yerel YOLO modeli | None. yukleyici(yol) -> model (varsayilan: ultralytics.YOLO, cevrimdisi)."""
    yol = model_yolu_bul(model_adi, klasorler)
    if yol is None:
        print(eksik_model_metni(model_adi))
        return None
    gecerli, mesaj = karma_dogrula(yol)
    if mesaj:
        print(mesaj)
    if not gecerli:
        return None
    if yukleyici is None:
        cevrimdisi_ortam_kur()
        try:
            from ultralytics import YOLO, settings
        except ImportError:
            print("HATA: 'ultralytics' kurulu değil. Şunu çalıştır:  pip install ultralytics")
            return None
        try:
            settings.update({"sync": False})  # anonim kullanim/hata raporlamasini kapat
        except Exception:                     # noqa: BLE001
            pass
        yukleyici = YOLO
    try:
        return yukleyici(yol)
    except Exception as e:  # noqa: BLE001 - kullaniciya anlasilir mesaj
        print(f"HATA: Model yüklenemedi ('{yol}'): {e}")
        return None
