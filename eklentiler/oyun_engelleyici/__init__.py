"""Oyun engelleyici eklentisi.

Yuksek seviyede (ayara gore Orta'da da) gunun hedefine ulasilmadan oyun baslaticilari acilirsa 10 sn geri sayimli
uyari gosterir, sure bitince sureci kapatir. Gunde 1 kez 15 dk acil izin. gun_tamamlandi ile engel kalkar.
Ek paket YOK: surec listeleme/kapatma Windows'un kendi API'si (ctypes) ya da tasklist/taskkill ile (surecler.py).

Bu dosya bilerek hafif tutuldu: EKLENTI bilgisi + kur(). Asil kod alt modullerde (eklenti.py, motor.py, surecler.py,
arayuz.py) ve yalniz eklenti etkin + izinleri onayliyken, kur() cagrilinca yuklenir.
"""
import importlib

EKLENTI = {
    "ad": "Oyun engelleyici",
    "surum": "1.0",
    "aciklama": "Yüksek seviyede, bugünkü hedefin bitmeden açılan oyun başlatıcılarını (Steam, Epic, Riot, "
                "Battle.net, EA, Ubisoft ...) 10 sn'lik bir uyarıdan sonra kapatır. Günde bir kez 15 dk acil izin. "
                "Hedefe ulaşınca engel kalkar.",
    "izinler": ["surec_izleme", "surec_kapatma"],
}


def kur(baglam):
    importlib.import_module(".eklenti", __name__).kur(baglam)
