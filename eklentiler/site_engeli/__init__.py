"""Site engeli eklentisi (Asama 1: bilgisayar).

Ders oturumu surerken listedeki sitelerin (hedefi Bilgisayar ya da Ikisi olanlar) bilgisayarda acilmasini engeller;
oturum bitince engel kalkar. Hosts dosyasini uygulama DEGIL, kurulumla eklenen kucuk bir yardimci (SYSTEM zamanlanmis
gorevi, yardimci/opus_site_yardimci.ps1) degistirir; uygulama yonetici olmadan calisir ve yardimciya yalniz imzali,
sureli "engelle / temizle" istegi birakir. Yardimci kurulu degilse liste yine yonetilir, engel uygulanmaz.

Bu dosya bilerek hafif: EKLENTI + kur(). Asil kod alt modullerde, yalniz eklenti etkin + izin onayliyken yuklenir.
"""
import importlib

EKLENTI = {
    "ad": "Site engeli",
    "surum": "0.1",
    "aciklama": "Ders oturumu sürerken seçtiğin siteleri (YouTube, Instagram, X, TikTok ya da kendi eklediklerin) "
                "bilgisayarda engeller; oturum bitince açar. Bilgisayarda çalışması için küçük bir yardımcının "
                "yönetici izniyle bir kez kurulması gerekir.",
    "izinler": ["site_engelleme"],
}


def kur(baglam):
    importlib.import_module(".eklenti", __name__).kur(baglam)
