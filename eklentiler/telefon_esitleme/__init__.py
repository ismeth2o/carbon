"""Telefon esitleme eklentisi (PC tarafi). Protokol: docs/sozlesme-esitleme.md, tasarim: docs/kripto-v2-tasarim.md.

Ev Wi-Fi'inda (Windows ag profili "Ozel", yalniz yerel alt ag) eslenmis telefonla eslestirme kodu + 6 haneli dogrulama
ile kurulan anahtarin AES-256-GCM muhurlu HTTP istekleriyle esitler: durum, site engeli, telefonda biten oturumlar, elle
engel, haftalik program (duzenleme yalniz istege bagli `program_yazma` izniyle), saatli engel, gecmis, durtu ozeti, engel
kirilmalari. Varsayilan KAPALI; ayar kapaliyken ya da eslesme/kod yokken hicbir kapi dinlenmez. Kripto Windows'ta CNG
(ctypes), baska yerde `cryptography`; ek uygulama paketi yok.

Bu dosya bilerek hafif: EKLENTI + kur(). Asil kod alt modullerde, yalniz eklenti etkin + izin onayliyken yuklenir.
"""
import importlib

EKLENTI = {
    "ad": "Telefon",
    "surum": "0.1",
    "aciklama": "Telefondaki Carbon uygulamasıyla ev Wi-Fi'ında eşitler.",
    "izinler": ["yerel_ag_sunucusu", "oturum_yazma"],
    "istege_bagli_izinler": ["program_yazma"],
}


def kur(baglam):
    importlib.import_module(".eklenti", __name__).kur(baglam)
