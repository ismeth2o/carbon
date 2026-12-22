"""Telefon esitleme: kurulum (ek tablo, servis, denetleyici, ag denetim zamanlayicisi, Ayarlar karti). Bkz. __init__.py."""
import logging

from PySide6.QtCore import QTimer

from core import olay_yolu as oy

from . import ag
from .denetleyici import DarArayuz, Denetleyici
from .engel_olaylari import SEMA as ENGEL_OLAY_SEMA
from .servis import SEMA, EsitlemeServisi

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

SERVIS = "telefon_esitleme"
DENETIM_MS = 2000


def kur(baglam, denetleyici_f=None):
    """denetleyici_f(ayarlar, servis) -> Denetleyici: testler icin enjeksiyon (sahte ag/port)."""
    baglam.ek_sema_kaydet(SEMA)
    baglam.ek_sema_kaydet(ENGEL_OLAY_SEMA)           # /v2/engel-olaylari: kimlikle idempotent
    pc_adi = ag._pc_adi()
    durtu_ayna = None
    if baglam.izin_var("oturum_yazma"):              # /v2/durtuler: telefonun yazdigi veri, oturumlarla ayni izin
        from services.durtu_ayna_servisi import DurtuAynaServisi
        durtu_ayna = DurtuAynaServisi.eklentiden(baglam.ayarlar)
    servis = EsitlemeServisi(
        baglam.durum_api, lambda: baglam.servisler.al("site_engeli"),
        baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi=pc_adi, yayinla=baglam.olay_yolu.yayinla,
        durtu_ayna=durtu_ayna, ek_sil=baglam.ek_satir_sil)
    d = (denetleyici_f or (lambda a, s: Denetleyici(a, s, pc_adi=pc_adi)))(baglam.ayarlar, servis)

    zaman = QTimer()
    zaman.setInterval(DENETIM_MS)

    def denetle():
        try:
            d.denetle()
        except Exception as e:                       # noqa: BLE001
            _log.exception("telefon eşitleme denetimi: %s", e)
    zaman.timeout.connect(denetle)

    def temizlik():
        zaman.stop()
        d.dinleyiciler.clear()
        d.durdur()                                   # kapaninca hicbir kapi acik kalmaz
    baglam.temizlik_kaydet(temizlik)
    baglam.olay_yolu.abone_ol(oy.UYGULAMA_KAPANIYOR, lambda _y: d.durdur())

    from .gorunum import TelefonKarti
    baglam.ayar_bolumu_kaydet("ayarlar", "Telefon", lambda _services: TelefonKarti(d), sira=870)
    baglam.servis_kaydet(SERVIS, DarArayuz(d))         # diger eklentilere yalniz durum (anahtar/yazma yok)
    denetle()                                        # ayar aciksa ve eslesme varsa sunucu baslar
    zaman.start()
    d.zamanlayici = zaman
    return d
