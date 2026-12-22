"""Mantiksal gun yardimcilari (Qt'siz, saf Python).

Uygulamanin 'bugun'u general.day_start_hour (varsayilan 04:00) ile baslar: 00:00-04:00 arasi onceki gune sayilir.
services/program_servisi.py bu iki fonksiyonu eski import yollari kirilmasin diye yeniden disa aktarir.
"""
from datetime import date, datetime, timedelta, timezone


def gun_baslangic_saati(settings):
    try:
        v = settings.get("general.day_start_hour", 4) if settings is not None else 4
        return min(23, max(0, int(4 if v is None else v)))
    except Exception:
        return 4


# Veritabanindaki zaman damgalarinin metin olarak kullandigi sabit saat dilimi (TEK yer).
YEREL_OFFSET = "+03:00"
# Ayni dilimin nesnesi: 'bugun' Windows saat dilimi degistirilse de +03'e gore hesaplanir.
TR = timezone(timedelta(hours=3))


def ilerleme_yuzdesi(yapilan, hedef, tavan=100):
    """Hedefe ilerleme yuzdesi (tam sayi): en yakin tam sayiya yuvarlanir, ama hedef bitmeden en cok %99 (99,6 -> 99;
    eskiden round ile 100 yaziyor, ayni gun yan panel %99, istatistik %100 diyordu). Tum ekranlar bunu kullanir.
    hedef <= 0 -> 0. tavan None: sinirsiz."""
    try:
        y, h = float(yapilan or 0), float(hedef or 0)
    except (TypeError, ValueError):
        return 0
    if h <= 0 or y <= 0:
        return 0
    p = int(y * 100 / h + 0.5)
    if y < h:
        p = min(p, 99)                                   # bitmeden %100 yok
    return p if tavan is None else min(int(tavan), p)


def tr_simdi():
    """Sistem saatinin +03 karsiligi (aware). OS saat dilimine bagli degildir."""
    return datetime.now(timezone.utc).astimezone(TR)


def tr_simdi_metin(dilimli=True):
    """Kayit zamani metni (saniye hassasiyetinde), +03'e gore: dilimli=True '2026-12-10T12:00:00+03:00' (Clock.now_iso
    ile ayni bicim), False ise dilimsiz '2026-12-10T12:00:00' (eski dilimsiz kolonlar icin; OS dilimine bagli degil)."""
    an = tr_simdi().replace(microsecond=0)
    return an.isoformat() if dilimli else an.replace(tzinfo=None).isoformat()


def _tarih(d):
    return d if isinstance(d, date) and not isinstance(d, datetime) else (
        d.date() if isinstance(d, datetime) else date.fromisoformat(str(d)[:10]))


def mantiksal_gun_araligi(d, settings=None):
    """Mantiksal gun D icin (bas_iso, bit_iso): [D hh:00, D+1 hh:00), hh = gun_baslangic_saati. d: date veya 'YYYY-MM-DD'.
    Metin karsilastirmasiyla kullanilir (started_at >= bas AND started_at < bit)."""
    return mantiksal_aralik(d, d, settings)


def mantiksal_aralik(bas_gun, bit_gun, settings=None):
    """bas_gun..bit_gun (dahil) mantiksal gunlerinin (bas_iso, bit_iso) araligi."""
    h = gun_baslangic_saati(settings)
    b, s = _tarih(bas_gun), _tarih(bit_gun) + timedelta(days=1)
    return (f"{b.isoformat()}T{h:02d}:00:00{YEREL_OFFSET}", f"{s.isoformat()}T{h:02d}:00:00{YEREL_OFFSET}")


def ts_mantiksal_gun(ts, settings=None):
    """Zaman damgasi metni/datetime -> mantiksal gun 'YYYY-MM-DD' (metindeki yerel saat esas alinir). Gecersizse ''."""
    if not ts:
        return ""
    try:
        dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts))
        return (dt.replace(tzinfo=None) - timedelta(hours=gun_baslangic_saati(settings))).date().isoformat()
    except Exception:
        return ""


def servis_bugunu(services):
    """UI sayfalari icin: services.clock/settings ile mantiksal bugun (services None/eksikse sistem saati + varsayilan 04:00)."""
    clock = getattr(services, "clock", None)
    settings = getattr(services, "settings", None)
    if clock is None:
        return (tr_simdi().replace(tzinfo=None) - timedelta(hours=gun_baslangic_saati(settings))).date()
    return mantiksal_bugun(clock, settings)


def mantiksal_bugun(clock, settings=None):
    """TEK ortak 'bugun': general.day_start_hour'dan (varsayilan 04:00) once ise bir onceki gun. Program, kilit, ilerleme
    ve borc devri bunu kullanir."""
    if clock is None:                            # saat verilmedi: sistem saatinin +03 karsiligi, gun basi kurali ayni
        return (tr_simdi().replace(tzinfo=None) - timedelta(hours=gun_baslangic_saati(settings))).date()
    simdi = clock.now() if hasattr(clock, "now") else datetime.fromisoformat(str(clock.now_iso()))
    if simdi.tzinfo is not None:                 # dilimli saat: OS dilimi ne olursa olsun +03 gunu
        simdi = simdi.astimezone(TR)
    return (simdi - timedelta(hours=gun_baslangic_saati(settings))).date()
