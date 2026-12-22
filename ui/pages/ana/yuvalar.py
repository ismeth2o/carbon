"""Ana Menu eklenti noktalari.

- UST_YUVA: gunluk hedef seridinin altina eklenecek kartlar (or. oneri karti, seri rozeti).
- YAN_YUVA: sag sutunda mola dugmelerinin altina eklenecek kartlar.
  Kayit: ust_yuva_kaydet(fabrika, sira=100) / yan_yuva_kaydet(...); fabrika(sayfa) -> QWidget (None donerse eklenmez).
  Liste bosken ana sayfa duzeni hic degismez (kap bile olusturulmaz).
- Oturum sinyalleri: her MainPage'in `sinyaller` nesnesi (OturumSinyalleri) oturum_basladi(oturum) ve
  oturum_bitti(oturum) yayar. Sayfaya erisimi olmayan paketler oturum_dinleyicisi_kaydet(ad, fonksiyon) ile abone olur;
  sayfa kurulurken baglanir.
"""
import logging
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QObject, Signal

_log = logging.getLogger("derstakip.ui.pages.ana.yuvalar")


@dataclass(frozen=True)
class YuvaKaydi:
    fabrika: Callable
    sira: int = 100
    yer: str = "ust"        # "ust": hedef seridinin altinda | "ders_alti": ders seciciNIN hemen altinda (cekirdek oneri)


UST_YUVA = []
YAN_YUVA = []
OTURUM_DINLEYICILERI = {"oturum_basladi": [], "oturum_bitti": []}


def _kaydet(liste, fabrika, sira):
    k = YuvaKaydi(fabrika, sira)
    liste.append(k)
    return k


def ust_yuva_kaydet(fabrika, sira=100):
    return _kaydet(UST_YUVA, fabrika, sira)


def yan_yuva_kaydet(fabrika, sira=100):
    return _kaydet(YAN_YUVA, fabrika, sira)


def yuva_kur(yerlesim, kayitlar, sayfa):
    """Kayitli fabrikalarin urettigi ogeleri yerlesime ekler; eklenen ogeleri dondurur. Hatali eklenti sayfayi bozmaz."""
    ogeler = []
    for k in sorted(kayitlar, key=lambda x: x.sira):
        try:
            oge = k.fabrika(sayfa)
        except Exception as e:
            _log.warning(f"[Yuva] eklenti kurulamadi: {e}")
            continue
        if oge is not None:
            if ogeler and hasattr(yerlesim, "addSpacing"):
                yerlesim.addSpacing(8)           # ust ust gelen ogeler arasinda sakin bir aralik
            yerlesim.addWidget(oge)
            ogeler.append(oge)
    return ogeler


class OturumSinyalleri(QObject):
    oturum_basladi = Signal(object)
    oturum_bitti = Signal(object)
    mod_degisti = Signal(str)       # BOS/CALISMA/DURAKLAMA/MOLA/IHTIYAC/ASIM (her gecis bir kez)


def oturum_dinleyicisi_kaydet(ad, fonksiyon):
    if ad not in OTURUM_DINLEYICILERI:
        raise ValueError(f"bilinmeyen sinyal: {ad}")
    OTURUM_DINLEYICILERI[ad].append(fonksiyon)
    return fonksiyon


def _net_sn(ebeveyn, oturum_id):
    try:
        r = ebeveyn.services.db.fetch_one("SELECT net_seconds FROM work_sessions WHERE id = ?", (oturum_id,))
        return int((r or {}).get("net_seconds") or 0)
    except Exception:
        return 0


def olay_yoluna_kopru(s, ebeveyn):
    """P10: oturum_basladi / oturum_bitti sinyallerini core/olay_yolu'na yayinlar (yuk: oturum_id, ders_id[, net_sn])."""
    from core import olay_yolu as oy

    def basladi(o):
        o = o or {}
        oy.yayinla(oy.OTURUM_BASLADI, {"oturum_id": o.get("id"), "ders_id": o.get("course_id")})

    def bitti(o):
        o = o or {}
        oy.yayinla(oy.OTURUM_BITTI, {"oturum_id": o.get("id"), "ders_id": o.get("course_id"),
                                     "net_sn": _net_sn(ebeveyn, o.get("id"))})
    s.oturum_basladi.connect(basladi)
    s.oturum_bitti.connect(bitti)


def sinyalleri_kur(ebeveyn):
    """Sayfa icin sinyal nesnesi; olay yolu koprusu ve kayitli dinleyiciler baglanir."""
    s = OturumSinyalleri(ebeveyn)
    olay_yoluna_kopru(s, ebeveyn)
    for ad, dinleyiciler in OTURUM_DINLEYICILERI.items():
        for fn in dinleyiciler:
            getattr(s, ad).connect(fn)
    return s


def yay(sinyaller, ad, veri=None):
    try:
        getattr(sinyaller, ad).emit(veri)
    except Exception as e:
        _log.warning(f"[Yuva] sinyal yayilamadi ({ad}): {e}")
