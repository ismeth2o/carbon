""""Masaya oturdum" kosesi karti (gunluk kullanim sozlesmesi, is 8). Qt'siz karar mantigi.

PC acilisinda ve Windows oturum kilidi acilinca, ders (oturum / mola / asim) yoksa ekranin kosesinde kucuk bir baslama
karti gosterilir: onerilen ders + "Başla". Gunde en cok GUNLUK_TAVAN kez; kart GORUNME_SN sonra kendiliginden kaybolur.
Ayar AYAR_ACIK ("Masaya oturdum kartı", varsayilan acik) kapatilabilir. Kart hicbir seyi baslatmaz ya da gevsetmez:
"Başla" yalniz normal baslatma akisini (niyet penceresi dahil) acar.

Sayac ayarda {"tarih": ISO, "n": int} olarak tutulur; tarih MANTIKSAL gundur (core.gun.mantiksal_bugun,
general.day_start_hour; varsayilan 04:00): gece yarisi yeni hak acilmaz, gun basinda sifirlanir.

Kart su anlarda hic gosterilmez ve hak HARCANMAZ (sayac degismez): yatis hatirlatmasi acikken yatis penceresinde
(general.yatis_saati .. gun baslangici; kullanicinin kendi yatis kuraliyla celismesin), baska bir kipli pencere
(niyet / oturum sonu) acikken, denetci durdurulduktan sonra.
"""
from datetime import date

AYAR_ACIK = "gunluk.masaya_oturdum_karti"
AYAR_SAYAC = "gunluk.masaya_oturdum_sayac"
VARSAYILAN_ACIK = True
GUNLUK_TAVAN = 3
GORUNME_SN = 60

ACILIS = "acilis"
KILIT_ACILDI = "kilit_acildi"

_ACIK = ("1", "true", "evet", "on", "acik")

# Windows oturum bildirimi (WTSRegisterSessionNotification): WM_WTSSESSION_CHANGE iletisi, wParam = olay kodu
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_UNLOCK = 0x8


YATIS_AYARI = "general.yatis_hatirlatma"
YATIS_SAATI_AYARI = "general.yatis_saati"


def kilit_acildi_mi(ileti, wparam):
    """Windows iletisi oturum kilidinin acildigini mi soyluyor? (saf; yerel olay suzgeci cagirir)"""
    return int(ileti) == WM_WTSSESSION_CHANGE and int(wparam) == WTS_SESSION_UNLOCK


def kilit_acildi_mi_pencere(ileti, wparam, hwnd, kayitli):
    """kilit_acildi_mi + ileti bildirime kaydedilen pencereye mi gelmis (baska pencereye gonderilen sahte 0x2B1/8
    yok sayilir). Sahteciligi tam onlemez: ayni Windows kullanicisi ayar dosyasini zaten yazabilir."""
    try:
        ayni = int(hwnd or 0) == int(kayitli or 0) and int(kayitli or 0) != 0
    except (TypeError, ValueError):
        return False
    return ayni and kilit_acildi_mi(ileti, wparam)


def ayar_acik(deger):
    if deger is None:
        return VARSAYILAN_ACIK
    return deger is True or str(deger).strip().lower() in _ACIK


def metin(ders_adi):
    if ders_adi:
        return f"Masaya oturdun. {ders_adi} ile başlayalım mı?"
    return "Masaya oturdun. Bir derse başlayalım mı?"


def gosterilmeli(acik, ders_suruyor, bugun_gosterilen, kart_acik=False):
    """Saf karar: ayar acik, ders yok, kart zaten acik degil ve gunluk tavan dolmadi."""
    return bool(acik) and not ders_suruyor and not kart_acik and int(bugun_gosterilen) < GUNLUK_TAVAN


def yatista_mi(simdi, depo):
    """Yatis hatirlatmasi acik (general.yatis_hatirlatma, varsayilan acik) ve simdi yatis penceresinde mi?
    main_window.yatis_kontrol ile ayni okuma. Okunamazsa False (kart bugunku gibi calisir)."""
    if simdi is None:
        return False
    try:
        from core import ayar_dogrulama as ad
        from core.gun import gun_baslangic_saati
        if not ayar_acik(depo.get(YATIS_AYARI, True)):
            return False
        return bool(ad.yatis_penceresinde_mi(simdi, depo.get(YATIS_SAATI_AYARI, ad.YATIS_VARSAYILAN),
                                             gun_baslangic_saati(depo)))
    except Exception:                                       # noqa: BLE001
        return False


def tetik_engeli(simdi, depo, kipli_acik=False, durdu=False):
    """Hak harcanmadan once: karti bu an hic gostermemek icin bir neden var mi? Saf karar (Qt'siz)."""
    return bool(durdu) or bool(kipli_acik) or yatista_mi(simdi, depo)


class MasayaOturdum:
    """Durumlu sarmalayici. depo: get/set (SettingsManager); bugun() -> date (mantiksal gun; arayuz
    core.gun.mantiksal_bugun verir)."""

    def __init__(self, depo, bugun=None):
        self.depo = depo
        self._bugun = bugun or date.today

    def acik(self):
        try:
            return ayar_acik(self.depo.get(AYAR_ACIK, VARSAYILAN_ACIK))
        except Exception:                                   # noqa: BLE001
            return VARSAYILAN_ACIK

    def bugun_gosterilen(self, gun=None):
        gun = gun or self._bugun()
        try:
            ham = self.depo.get(AYAR_SAYAC, None)
        except Exception:                                   # noqa: BLE001
            return 0
        if isinstance(ham, dict) and ham.get("tarih") == gun.isoformat():
            n = ham.get("n")
            if isinstance(n, int) and not isinstance(n, bool) and n >= 0:
                return n
        return 0

    def dene(self, ders_suruyor, kart_acik=False, simdi=None, kipli_acik=False, durdu=False):
        """Gosterilecekse sayaci artirip True doner; degilse False (sayac degismez). simdi verilirse yatis penceresi
        denetlenir; kipli_acik / durdu True ise hak harcanmaz (tetik_engeli)."""
        if tetik_engeli(simdi, self.depo, kipli_acik, durdu):
            return False
        gun = self._bugun()
        n = self.bugun_gosterilen(gun)
        if not gosterilmeli(self.acik(), ders_suruyor, n, kart_acik):
            return False
        try:
            self.depo.set(AYAR_SAYAC, {"tarih": gun.isoformat(), "n": n + 1})
        except Exception:                                   # noqa: BLE001 - sayac yazilamazsa kart gosterilmez (tavan korunur)
            return False
        return True


def onerilen_ders(bloklar, simdi_dk, son_secilen=None, dersler=()):
    """Onerilen ders (ders_id, ad) | None: su an suren planli blok > bugun sonra baslayan ilk blok > son secilen ders >
    ilk ders (odak baslangiciyla ayni kural: services/odak_baslangici.ders_sec)."""
    from services.odak_baslangici import ders_sec
    return ders_sec(bloklar, int(simdi_dk), 24 * 60, son_secilen, dersler)
