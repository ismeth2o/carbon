"""P9: ayar dogrulama + yatis hatirlatmasi + sinav geri sayimi (Qt'siz, saf Python).

Dogrulayicilar (deger) -> normallestirilmis deger dondurur; gecersizse ValueError (Turkce, suclamayan mesajla) firlatir.
"""
import re
from datetime import date, datetime

YATIS_METNI = "Geç oldu; uyku da çalışmanın parçası. 10 dakika içinde toparlamaya ne dersin?"
YATIS_VARSAYILAN = "00:30"
YATIS_ALT_DK = 20 * 60                   # yatış saati yalnız 20:00 - 03:59 arası kabul edilir
YATIS_UST_DK = 4 * 60
YATIS_PENCERE_UST_DK = 8 * 60            # pencere bundan uzunsa hatırlatma devre dışı
_SAAT_RE = re.compile(r"^([01][0-9]|2[0-3]):([0-5][0-9])$")
_TARIH_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def tam_sayi(deger, alt, ust, ad="Değer"):
    try:
        if isinstance(deger, bool):
            raise ValueError
        s = float(str(deger).strip().replace(",", "."))
        if s != int(s):
            raise ValueError
        n = int(s)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{ad}: tam sayı olmalı.")
    if not alt <= n <= ust:
        raise ValueError(f"{ad}: {alt} ile {ust} arasında olmalı.")
    return n


def ondalik(deger, alt, ust, ad="Değer"):
    try:
        if isinstance(deger, bool):
            raise ValueError
        s = float(str(deger).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"{ad}: sayı olmalı.")
    if not alt <= s <= ust:
        raise ValueError(f"{ad}: {alt} ile {ust} arasında olmalı.")
    return round(s, 2)


def saat_dogrula(deger, ad="Saat"):
    """'SS:DD' -> aynı metin (normalleştirilmiş)."""
    m = _SAAT_RE.match(str(deger if deger is not None else "").strip())
    if not m:
        raise ValueError(f"{ad}: SS:DD biçiminde olmalı (ör. 23:30).")
    return f"{m.group(1)}:{m.group(2)}"


def yatis_saati_dogrula(deger, ad="Yatış saati"):
    """SS:DD ve yalnız 20:00-03:59 arası; aksi halde ValueError."""
    s = saat_dogrula(deger, ad)
    h, m = s.split(":")
    dk = int(h) * 60 + int(m)
    if not (dk >= YATIS_ALT_DK or dk < YATIS_UST_DK):
        raise ValueError(f"{ad}: 20:00 ile 03:59 arasında olmalı.")
    return s

def tarih_dogrula(deger, ad="Tarih", bos_olabilir=True):
    """'YYYY-AA-GG' -> aynı metin; boş izinliyse '' döner."""
    s = str(deger if deger is not None else "").strip()
    if not s:
        if bos_olabilir:
            return ""
        raise ValueError(f"{ad}: boş olamaz.")
    if not _TARIH_RE.match(s):
        raise ValueError(f"{ad}: YYYY-AA-GG biçiminde olmalı (ör. 2027-06-19).")
    try:
        date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"{ad}: geçerli bir tarih olmalı.")
    return s


ELLE_HEDEF_ALT_DK = 10                   # elle günlük hedef (hedef.elle_dk) sınırları
ELLE_HEDEF_UST_DK = 900
ELLE_HEDEF_VARSAYILAN_DK = 180


def elle_hedef_dogrula(deger, ad="Günlük hedef (dk)"):
    """Elle belirlenen günlük hedef: 10-900 dk tam sayı."""
    return tam_sayi(deger, ELLE_HEDEF_ALT_DK, ELLE_HEDEF_UST_DK, ad)


def secenek_dogrula(deger, secenekler, ad="Değer"):
    if deger not in secenekler:
        raise ValueError(f"{ad}: geçersiz seçim.")
    return deger


# ---------------------------------------------------------------- sinav geri sayimi
def sinav_geri_sayim(tarih_metni, bugun, ad="TYT"):
    """Doluysa ve tarih bugunden sonraysa (ya da bugunse) 'TYT'ye X gün' metni; bos/gecersiz/gecmisse None.
    bugun: date. Ad Türkçe iyelik eki istemesin diye 'TYT'ye' sabit kalıp: 'TYT'ye 45 gün'."""
    try:
        s = tarih_dogrula(tarih_metni)
    except ValueError:
        return None
    if not s:
        return None
    kalan = (date.fromisoformat(s) - (bugun.date() if isinstance(bugun, datetime) else bugun)).days
    if kalan < 0:
        return None
    if kalan == 0:
        return f"{ad} bugün"
    return f"{ad}'ye {kalan} gün"


# ---------------------------------------------------------------- yatis hatirlatmasi
def _dk(saat_metni, varsayilan):
    try:
        h, m = saat_dogrula(saat_metni).split(":")
        return int(h) * 60 + int(m)
    except ValueError:
        h, m = varsayilan.split(":")
        return int(h) * 60 + int(m)


def yatis_penceresinde_mi(simdi, yatis_saati=YATIS_VARSAYILAN, gun_baslangic_saati=4):
    """simdi (datetime) [yatis saati, gun baslangici) araligindaysa True. Aralik gece yarisini asabilir (23:30 - 04:00).
    Gun baslangici 0 ise pencere 00:00'da biter (24:00). Pencere bos ya da 8 saatten uzunsa hatirlatma devre disidir
    (ornegin gun baslangici 0 iken yatis 00:30 -> bos)."""
    m = simdi.hour * 60 + simdi.minute
    y = _dk(yatis_saati, YATIS_VARSAYILAN)
    bitis = (int(gun_baslangic_saati) * 60) or 1440
    uzunluk = (bitis - y) % 1440
    if uzunluk == 0 or uzunluk > YATIS_PENCERE_UST_DK:
        return False
    return (m - y) % 1440 < uzunluk