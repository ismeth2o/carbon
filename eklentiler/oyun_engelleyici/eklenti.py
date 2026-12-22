"""Oyun engelleyici: kurulum (kayitlar + olay abonelikleri). Bkz. __init__.py."""
import logging

from core import olay_yolu as oy

from . import motor as mt
from . import surecler as sr

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")

# Tablo adi `ek_<kimlik>_` onekli olmak zorunda (core/eklenti_yukleyici.sema_dogrula). Eski `oyun_engel_kaydi` tablosu
# yeniden adlandirilmaz/tasinmaz (veri yoktu); yeni ad kullanilir, eskisine dokunulmaz.
TABLO = "ek_oyun_engelleyici_oyun_engel_kaydi"
SEMA = (f"CREATE TABLE IF NOT EXISTS {TABLO}(id INTEGER PRIMARY KEY AUTOINCREMENT, zaman TEXT NOT NULL, "
        "gun TEXT NOT NULL, exe TEXT NOT NULL, pid INTEGER, eylem TEXT NOT NULL);\n"
        f"CREATE INDEX IF NOT EXISTS ek_oyun_engelleyici_ix_gun ON {TABLO}(gun);")
SERVIS = "oyun_engelleyici"


def _durum_f(api):
    """Durum API'den yalniz seviye + hedef (iç tablolara dokunmadan)."""
    def f():
        if api is None:
            return None
        sonuc = {}
        try:
            sonuc["seviye"] = api.seviye()
        except Exception as e:                       # noqa: BLE001
            _log.warning("seviye okunamadı: %s", e)
        try:
            sonuc["hedef"] = api.hedef()
        except Exception as e:                       # noqa: BLE001
            _log.warning("hedef okunamadı: %s", e)
        return sonuc
    return f


def _guvenli(fn):
    """Olay dinleyicisi: hata yakalanir ve loglanir (uygulama etkilenmez)."""
    def sar(yuk):
        try:
            fn(yuk or {})
        except Exception as e:                       # noqa: BLE001
            _log.exception("olay işlenemedi: %s", e)
    return sar


def kur(baglam, surecler=None, saat=None):
    """surecler/saat: testler icin enjeksiyon (verilmezse gercek Windows surecleri + time.time)."""
    from .arayuz import AyarBolumu, EngelDenetleyici

    api = baglam.durum_api
    baglam.ek_sema_kaydet(SEMA)

    def sayac(gun):
        return len(baglam.ek_satirlar(TABLO, {"gun": gun, "eylem": mt.EYLEM_KAPATILDI}, limit=1000))

    if saat is None:
        # Iki saatin ERKEN ani: Windows saati ileri alinip geri cekilerek acil izin uzatilamaz, bekleyen gevsetme
        # erken uygulanamaz (core/guvenli_saat).
        from core import guvenli_saat as gs
        saat = gs.varsayilan().erken
    ek = {"saat": saat}
    motor = mt.EngelMotoru(
        baglam.ayarlar, durum_f=_durum_f(api),
        surecler=surecler if surecler is not None else sr.WindowsSurecleri(),
        bugun_f=lambda: api.bugun().isoformat(),
        kayitci=lambda satir: baglam.ek_satir_ekle(TABLO, satir),
        yayinci=baglam.olay_yolu.yayinla, sayac_f=sayac, **ek)
    denetleyici = EngelDenetleyici(motor)
    baglam.temizlik_kaydet(denetleyici.durdur)
    denetleyici.motor_saglayici = baglam.kilit_saglayici_kaydet(
        mt.OyunEngelSaglayici(motor, denetleyici.durumu_uygula))

    yol = baglam.olay_yolu
    yol.abone_ol(oy.GUN_TAMAMLANDI, _guvenli(denetleyici.gun_tamamlandi))
    yol.abone_ol(oy.SEVIYE_DEGISTI, _guvenli(lambda y: denetleyici.yeniden_degerlendir(y.get("yeni"))))
    yol.abone_ol(oy.KILIT_DEGISTI, _guvenli(lambda y: denetleyici.yeniden_degerlendir(y.get("seviye"))))
    for olay in (oy.GUN_DEGISTI, oy.HEDEF_GUNCELLENDI, oy.OTURUM_BITTI, oy.UYGULAMA_ACILDI):
        yol.abone_ol(olay, _guvenli(lambda y: denetleyici.yeniden_degerlendir()))

    baglam.ayar_bolumu_kaydet("ayarlar", "Oyun engelleyici",
                              lambda _services: AyarBolumu(motor, denetleyici), sira=850)
    baglam.servis_kaydet(SERVIS, denetleyici)
    denetleyici.yeniden_degerlendir()
    return denetleyici
