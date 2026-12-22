"""Site engeli: kurulum (olay abonelikleri, sureli izin zamanlayicisi, Ayarlar bolumu). Bkz. __init__.py."""
import logging
import time

from PySide6.QtCore import QTimer

from core import olay_yolu as oy

from . import dns_sunucu as dns
from . import istemci as ist
from . import motor as mt
from .sunucu import ListeSunucusu

_log = logging.getLogger("derstakip.eklenti.site_engeli")

SERVIS = "site_engeli"


def _guvenli(fn):
    """Olay dinleyicisi: hata yakalanir ve loglanir (uygulama etkilenmez)."""
    def sar(yuk):
        try:
            fn(yuk or {})
        except Exception as e:                       # noqa: BLE001
            _log.exception("olay işlenemedi: %s", e)
    return sar


def kur(baglam, istemci=None, saat=None, telefon_dns=None):
    """istemci/saat/telefon_dns: testler icin enjeksiyon (verilmezse gercek ProgramData klasoru + time.time +
    53 numarali kapida dns_sunucu.TelefonDns)."""
    saat = saat or time.time
    api = baglam.durum_api
    motor = mt.SiteEngelMotoru(
        baglam.ayarlar, istemci=istemci or ist.YardimciIstemcisi(saat=saat), saat=saat,
        mod_f=(lambda: api.mod()) if api is not None and hasattr(api, "mod") else None,
        oturum_var_f=(lambda: api.aktif_ders() is not None) if api is not None and hasattr(api, "aktif_ders") else None,
        takvim_f=(lambda an: api.takvim_engel_simdi(an)) if api is not None and hasattr(api, "takvim_engel_simdi")
        else None)
    sunucu = ListeSunucusu(motor)
    from .takvim import TakvimSunucusu
    sunucu.takvim = TakvimSunucusu(api, motor) if api is not None and hasattr(api, "takvim_engel_ozeti") else None
    # Kapatma penceresinin son onay metni icin ("Kimya bitince ...")
    sunucu.ders_adi_f = ((lambda: (api.aktif_ders() or {}).get("ad"))
                         if api is not None and hasattr(api, "aktif_ders") else (lambda: None))
    rozetler = []
    # Telefon: ev Wi-Fi'inda DNS sunucusu (varsayilan kapali; Ayarlar telefon kartindan acilir)
    telefon = telefon_dns or dns.TelefonDns(baglam.ayarlar, motor.paylasim_ozeti)
    sunucu.telefon_dns = telefon
    # Engel durumu degisiklikleri dinleyiciyle anlik; bu zamanlayici yedek + ag denetimi (IP/alt ag/"Ozel" profil
    # degisince sunucu durur ya da yeniden kurulur; kafe/okul Wi-Fi'inda calismaz).
    dns_zaman = QTimer()
    dns_zaman.setInterval(2000)
    dns_zaman.timeout.connect(lambda: _guvenli(lambda _y: telefon.denetle())({}))

    zaman = QTimer()
    zaman.setInterval(mt.YENILEME_SN * 1000)
    sinir = QTimer()                                 # saatli engel: pencere basi/sonu 60 sn'lik yenilemeyi beklemesin
    sinir.setSingleShot(True)

    def sinira_kur():
        try:
            o = sunucu.takvim.ozet() if sunucu.takvim is not None else None
            if not o:
                return
            from services.takvim_engel_servisi import sonraki_sinir
            t = sonraki_sinir(o["surumler"], o["simdi"], ufuk=mt.YENILEME_SN + 5, acil=o.get("acil_gunleri") or ())
            if t is not None:
                sinir.start(max(0, int(t) - int(o["simdi"])) * 1000 + 1000)
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel sınırı kurulamadı: %s", e)

    def yenile():
        motor.yenile()
        sinira_kur()
    zaman.timeout.connect(lambda: _guvenli(lambda _y: yenile())({}))
    sinir.timeout.connect(lambda: _guvenli(lambda _y: motor.takvim_degisti())({}))
    zaman.start()

    def temizlik():
        zaman.stop()
        sinir.stop()
        dns_zaman.stop()
        telefon.durdur()                             # uygulama/eklenti kapaninca DNS sunucusu kapanir
        try:
            motor.birak()                            # oturum suruyorsa engel sureli izin dolunca (<=3 dk) kalkar
        except Exception as e:                       # noqa: BLE001
            _log.warning("temizlik hatası: %s", e)
        from . import gorunum_ders
        gorunum_ders.pencereleri_kapat()
        for r in rozetler:
            r.kaldir()
        rozetler.clear()
        sunucu.dinleyiciler.clear()
    baglam.temizlik_kaydet(temizlik)

    def bildir(_y=None):
        sunucu._bildir()

    yol = baglam.olay_yolu
    for olay, fn in ((oy.OTURUM_BASLADI, motor.oturum_basladi), (oy.OTURUM_BITTI, motor.oturum_bitti),
                     (oy.UYGULAMA_ACILDI, motor.uygulama_acildi), (oy.UYGULAMA_KAPANIYOR, motor.birak),
                     (oy.GUN_DEGISTI, motor.gun_degisti)):
        yol.abone_ol(olay, _guvenli(lambda y, fn=fn: (fn(y), bildir())))
    yol.abone_ol(oy.UYGULAMA_KAPANIYOR, _guvenli(lambda _y: telefon.durdur()))
    sunucu.dinle(telefon.guncelle)                   # ders bitti / anahtar kapandi: engel hemen kalkar

    from .gorunum import SiteAyarBolumu
    baglam.ayar_bolumu_kaydet("ayarlar", "Site engeli", lambda _services: SiteAyarBolumu(sunucu), sira=860)
    from .gorunum_ders import rozet_kur
    # Ana sayfa: tarih satirindaki rozet (+ halka kalkani). Fabrika ust yuvaya oge eklemez (None doner).
    baglam.ust_yuva_kaydet(lambda sayfa: rozet_kur(sunucu, sayfa, rozetler), sira=5)
    baglam.servis_kaydet(SERVIS, motor)
    # Acilista (ya da eklenti oturum ortasinda acilinca): suren oturum varsa engel baslar, yoksa onceki blok temizlenir
    motor.uygulama_acildi()
    sinira_kur()
    _guvenli(lambda _y: telefon.baslat())({})       # ayar aciksa sunucu baslar
    dns_zaman.start()
    motor.zamanlayici = zaman
    motor.sunucu = sunucu
    motor.dns_zamanlayici = dns_zaman
    return motor
