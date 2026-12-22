"""Arayuz tercihleri deposu (QSettings) - bu surume ozel.

Eski surum QSettings("DersTakip", "Arayuz") kullaniyordu ve orijinal klasorle paylasiliyordu. Bu surum kendi deposunu
kullanir: QSettings("DersTakipOpus", "Arayuz"). Ilk cagrida yeni depo bossa eski depodaki anahtarlar YALNIZ OKUNARAK
kopyalanir (program/zorlama_seviyesi, istatistik/grafik_turu ve varsa digerleri). Eski depoya asla yazilmaz.
"""
import logging
from PySide6.QtCore import QSettings

_log = logging.getLogger("derstakip.ui.arayuz_ayarlari")

YENI_DEPO = ("DersTakipOpus", "Arayuz")
ESKI_DEPO = ("DersTakip", "Arayuz")
GOC_ANAHTARI = "goc/eski_depo_okundu"      # tasima bir kez yapilir (eski depo sonradan degisse de yeniden kopyalanmaz)

_goc_denendi = [False]


def eski_depodan_kopyala(yeni, eski):
    """yeni bossa eski'deki tum anahtarlari yeni'ye kopyalar (eski yalniz okunur). Kopyalanan anahtar sayisini dondurur."""
    if yeni.allKeys():
        return 0
    sayi = 0
    for anahtar in eski.allKeys():
        yeni.setValue(anahtar, eski.value(anahtar))
        sayi += 1
    yeni.setValue(GOC_ANAHTARI, 1)
    yeni.sync()
    return sayi


def arayuz_ayarlari():
    """Bu surumun arayuz ayar deposu. Ilk cagrida (surec basina bir kez) eski depodan goc denenir; hata olursa
    sessizce gecilir (ayarlar varsayilanlarla calisir)."""
    ayarlar = QSettings(*YENI_DEPO)
    if not _goc_denendi[0]:
        _goc_denendi[0] = True
        try:
            eski_depodan_kopyala(ayarlar, QSettings(*ESKI_DEPO))
        except Exception as e:
            _log.warning(f"[ArayuzAyarlari] eski ayarlar okunamadi: {e}")
    return ayarlar
