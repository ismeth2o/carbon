"""Saatli engelin SAF hesaplari (Qt'siz, DB'siz): pencere/takvim dogrulama ve normallestirme, surumlerden etkin takvim,
aktif pencere ve sinirlar, kesinlik kurali (duzenle_hesapla), gunluk acil hak kurali ve kullaniciya giden metinler.

Model ve kurallar services/takvim_engel_servisi.py belge dizesindedir; bu modulun tum adlari oradan da (tk.X) erisilir.
"""
import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone

SURUM = 1
EN_KISA_DK = 15
GUNLUK_EN_FAZLA = 6
EN_FAZLA_GIRDI = 60                    # istekte en cok pencere (birlestirmeden once)
EN_FAZLA_SURUM = 8                     # saklanan / gonderilen surum siniri
# Saklanan surumde en cok pencere (YAPI siniri; telefon TakvimKurali.EN_FAZLA_KAYIT_PENCERE ile ayni). "hemen" surumu
# simdiki U istenen birlesimidir: gunde 6'yi / toplam 60'i asabilir (pencere >= 15 dk, aralar >= 1 dk: gunde en cok 90).
EN_FAZLA_KAYIT_PENCERE = 7 * 96
BEKLEME_SN = 3600                      # azaltma en erken bu kadar sonraki gece yarisinda gecerli olur
OFSET_SN = 3 * 3600                    # +03:00
GUN_SN = 86400
GUN_KISA = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
GUN_UZUN = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
KAPSAM_SITE = "site"                   # tablo `kapsam` kolonu (ileride baska engeller icin)
_TZ = timezone(timedelta(seconds=OFSET_SN))

# duzenle sonucu kodlari
HEMEN = "hemen"                        # hepsi hemen gecerli (yalniz artiran)
ERTELENDI = "ertelendi"                # azaltan kisim gevsetme aninda gecerli olacak
DEGISIKLIK_YOK = "degisiklik_yok"
IZIN_YOK = "izin_yok"
DEGISTI = "degisti"                    # telefonun gordugu imza eski
KURAL = "kural"                        # kurala uymayan icerik (Turkce mesaj)

M_HEMEN = "Kaydedildi; saatli engel hemen geçerli."
M_ERTELENDI = ("Eklediklerin hemen geçerli. Kaldırdığın ya da kısalttığın saatler {zaman} geçerli olacak; "
               "bugünkü saatler olduğu gibi kalır.")
M_DEGISIKLIK_YOK = "Saatler zaten böyle."
M_IZIN_YOK = ("Telefondan saat eklemek her zaman serbest. Kaldırmak ya da kısaltmak için bilgisayarda "
              "Ayarlar › Eklentiler › Telefon'da program düzenleme iznini açman gerekir (yine yarından itibaren geçerli olur).")
M_DEGISTI = "Saatler bilgisayarda değişmiş; güncel hâli yüklendi. Bir daha dener misin?"
M_VAZGECILDI = "Vazgeçildi; saatli engel olduğu gibi sürüyor."


class BicimHatasi(ValueError):
    """Istek bicimi gecersiz (400)."""


class KuralHatasi(ValueError):
    """Icerik kurala uymuyor; str(e) Turkce, kullaniciya gosterilebilir."""


# ------------------------------------------------------------------ zaman yardimcilari (ofset sabit)
def gun_indeksi(t, ofset_sn=OFSET_SN):
    """Epoch sn -> yerel gun sayaci (1970-01-01 = 0)."""
    return (int(t) + ofset_sn) // GUN_SN


def gece_yarisi(gun, ofset_sn=OFSET_SN):
    """Yerel gun sayacinin basladigi epoch sn."""
    return gun * GUN_SN - ofset_sn


def hafta_gunu(gun):
    """Gun sayaci -> 0..6 (0 = Pazartesi; 1970-01-01 Persembe)."""
    return (gun + 3) % 7


def gevsetme_ani(simdi, ofset_sn=OFSET_SN):
    """Azaltmanin en erken gecerli olacagi an: simdi + BEKLEME_SN'den sonraki (ya da ona esit) ilk yerel gece yarisi."""
    esik = int(simdi) + BEKLEME_SN
    g = gun_indeksi(esik, ofset_sn)
    m = gece_yarisi(g, ofset_sn)
    return m if m >= esik else gece_yarisi(g + 1, ofset_sn)


def saat_yaz(dk):
    dk = int(dk)
    return f"{dk // 60:02d}:{dk % 60:02d}"


def _yonelme(hhmm):
    """'17:00' -> "17:00'de" icin ek degil; 'de/da' eki: son okunan sayinin son sesi."""
    sa, dk = (int(x) for x in hhmm.split(":"))
    n = dk or sa
    son = n % 10 if n % 10 else (n // 10 * 10 if n else 0)
    # sifir(da) bir(de) iki(de) uc(te) dort(te) bes(te) alti(da) yedi(de) sekiz(de) dokuz(da) on(da) yirmi(de)
    # otuz(da) kirk(ta) elli(de)
    ekler = {0: "'da", 1: "'de", 2: "'de", 3: "'te", 4: "'te", 5: "'te", 6: "'da", 7: "'de", 8: "'de", 9: "'da",
             10: "'da", 20: "'de", 30: "'da", 40: "'ta", 50: "'de"}
    return hhmm + ekler.get(son, "'de")


def saatte(hhmm):
    """'17:00' -> "17:00'de"; '16:30' -> "16:30'da"."""
    return _yonelme(hhmm)


# ------------------------------------------------------------------ takvim (normallestirilmis pencere demeti)
def normallestir(pencereler):
    """[(gun, bas, bit), ...] -> sirali, gun icinde birlesik demet. Turleri dogrulanmis varsayar."""
    gunler = {}
    for g, b, e in pencereler:
        if e > b:
            gunler.setdefault(int(g), []).append((int(b), int(e)))
    sonuc = []
    for g in sorted(gunler):
        birlesik = []
        for b, e in sorted(gunler[g]):
            if birlesik and b <= birlesik[-1][1]:
                birlesik[-1] = (birlesik[-1][0], max(birlesik[-1][1], e))
            else:
                birlesik.append((b, e))
        sonuc += [(g, b, e) for b, e in birlesik]
    return tuple(sonuc)


def _tamsayi(v):
    return isinstance(v, int) and not isinstance(v, bool)


def pencereleri_dogrula(ham):
    """Istek/ayar girdisi [[gun, bas_dk, bit_dk], ...] -> normallestirilmis takvim.
    Bicim bozuksa BicimHatasi; kurala uymuyorsa KuralHatasi (Turkce)."""
    if not isinstance(ham, (list, tuple)) or len(ham) > EN_FAZLA_GIRDI:
        raise BicimHatasi("pencereler: liste (en çok %d)" % EN_FAZLA_GIRDI)
    temiz = []
    for p in ham:
        if not isinstance(p, (list, tuple)) or len(p) != 3 or not all(_tamsayi(x) for x in p):
            raise BicimHatasi("pencere: [gün, başlangıç, bitiş] tamsayı")
        g, b, e = p
        if not 0 <= g <= 6 or not 0 <= b < 1440 or not 0 < e <= 1440:
            raise BicimHatasi("pencere: aralık dışı")
        if e <= b:
            raise KuralHatasi(f"{saat_yaz(b)}–{saat_yaz(e)}: bitiş saati başlangıçtan sonra olmalı.")
        if e - b < EN_KISA_DK:
            raise KuralHatasi(f"{saat_yaz(b)}–{saat_yaz(e)}: bir saat aralığı en az {EN_KISA_DK} dakika olmalı.")
        temiz.append((g, b, e))
    sonuc = normallestir(temiz)
    for g in range(7):
        if sum(1 for x in sonuc if x[0] == g) > GUNLUK_EN_FAZLA:
            raise KuralHatasi(f"{GUN_UZUN[g]} için en çok {GUNLUK_EN_FAZLA} ayrı saat aralığı olabilir.")
    return sonuc


def kayit_pencereleri(ham):
    """Saklanan surum (DB satiri) [[gun, bas, bit], ...] -> normallestirilmis takvim. Yalniz YAPI denetimi (tur, aralik,
    en az EN_KISA_DK, en cok EN_FAZLA_KAYIT_PENCERE); gunluk 6 / toplam 60 siniri kullanici girdisi icindir
    (pencereleri_dogrula). Bozuksa BicimHatasi."""
    if not isinstance(ham, list) or len(ham) > EN_FAZLA_KAYIT_PENCERE:
        raise BicimHatasi("pencereler: liste")
    temiz = []
    for p in ham:
        if not isinstance(p, list) or len(p) != 3 or not all(_tamsayi(x) for x in p):
            raise BicimHatasi("pencere: [gün, başlangıç, bitiş] tamsayı")
        g, b, e = p
        if not 0 <= g <= 6 or not 0 <= b < 1440 or not 0 < e <= 1440 or e - b < EN_KISA_DK:
            raise BicimHatasi("pencere: aralık dışı")
        temiz.append((g, b, e))
    return normallestir(temiz)


def birlesim(a, b):
    return normallestir(list(a) + list(b))


def kapsar(a, b):
    """a takvimi b'nin her anini kapsiyor mu (a ⊇ b)? a normallestirilmis olmali."""
    for g, bb, be in b:
        if not any(g == ag and ab <= bb and be <= ae for ag, ab, ae in a):
            return False
    return True


# ------------------------------------------------------------------ surumler
def surumleri_normallestir(surumler):
    """[(gecerli, takvim)] -> gecerliye gore sirali; ayni gecerlide sonuncusu; ardisik esitler tekilestirilir."""
    sozluk = {}
    for gecerli, takvim in surumler:
        sozluk[int(gecerli)] = normallestir(takvim)
    sonuc = []
    for t in sorted(sozluk):
        if sonuc and sonuc[-1][1] == sozluk[t]:
            continue
        sonuc.append((t, sozluk[t]))
    return sonuc


def etkin_takvim(surumler, an):
    """`an`daki takvim (bkz. modul belgesi). Surum yoksa bos."""
    if not surumler:
        return ()
    secilen = surumler[0][1]
    for gecerli, takvim in surumler:
        if gecerli <= an:
            secilen = takvim
        else:
            break
    return secilen


def _sinirlar(surumler, bas, ufuk, ofset_sn=OFSET_SN, acil=()):
    """(an, tur) listesi: tur 'bas' | 'bit' | 'surum' | 'acil'. Yalniz o anda ETKIN surumun pencereleri sayilir; acil
    gunundeki pencereler sayilmaz, acil gununun sonu (ertesi 00:00) 'acil' siniridir."""
    adaylar = [(g, "surum") for g, _ in surumler if bas < g <= bas + ufuk]
    ilk = gun_indeksi(bas, ofset_sn)
    son = gun_indeksi(bas + ufuk, ofset_sn)
    for gun in acil:
        t = gece_yarisi(gun + 1, ofset_sn)
        if bas < t <= bas + ufuk:
            adaylar.append((t, "acil"))
    for gecerli, takvim in surumler:
        for gun in range(ilk, son + 1):
            if gun in acil:
                continue
            hg = hafta_gunu(gun)
            yarisi = gece_yarisi(gun, ofset_sn)
            for g, b, e in takvim:
                if g != hg:
                    continue
                for an, tur in ((yarisi + b * 60, "bas"), (yarisi + e * 60, "bit")):
                    if bas < an <= bas + ufuk and etkin_takvim(surumler, an - (1 if tur == "bit" else 0)) == takvim:
                        adaylar.append((an, tur))
    return sorted(set(adaylar))


def aktif_pencere(surumler, an, ofset_sn=OFSET_SN, acil=()):
    """`an`da suren pencere: {"gun", "bas", "bit", "bas_an", "bit_an"} | None. bit_an bu surumle bilinen bitis
    (artiran bir degisiklik pencereyi uzatabilir; azaltan degisiklik gece yarisindan once gecerli olmaz).
    acil: acil hak kullanilan gun sayaclari; `an` boyle bir gundeyse pencere yok (None)."""
    an = int(an)
    gun = gun_indeksi(an, ofset_sn)
    if gun in acil:
        return None
    takvim = etkin_takvim(surumler, an)
    yarisi = gece_yarisi(gun, ofset_sn)
    dk = (an - yarisi) // 60
    hg = hafta_gunu(gun)
    for g, b, e in takvim:
        if g == hg and b <= dk < e:
            return {"gun": g, "bas": b, "bit": e, "bas_an": yarisi + b * 60, "bit_an": yarisi + e * 60}
    return None


def siradaki_baslangic(surumler, an, ufuk=8 * GUN_SN, ofset_sn=OFSET_SN, acil=()):
    """`an`dan sonra baslayacak ilk pencere {"bas_an", "bit_an", "gun", "bas", "bit"} | None. Acil gunleri atlanir
    (pencereler gece yarisini asmadigindan acil gununden sonraki ilk pencerenin de bir 'bas' siniri vardir)."""
    acil = frozenset(acil)
    for t, tur in _sinirlar(surumler, int(an), ufuk, ofset_sn, acil):
        if tur == "bas":
            p = aktif_pencere(surumler, t, ofset_sn, acil)
            if p is not None:
                return p
    return None


def sonraki_sinir(surumler, an, ufuk=8 * GUN_SN, ofset_sn=OFSET_SN, acil=()):
    """Kararin kendiliginden degisebilecegi ilk an (pencere basi/sonu, surum degisimi ya da acil gununun sonu) | None."""
    s = _sinirlar(surumler, int(an), ufuk, ofset_sn, frozenset(acil))
    return s[0][0] if s else None


def aralik_birlesimi(surumler, bas, bit):
    """[bas, bit] araliginda herhangi bir anda etkin olan takvimlerin birlesimi (bas == bit: etkin_takvim)."""
    takvim = etkin_takvim(surumler, bas)
    for gecerli, t in surumler:
        if bas < gecerli <= bit:
            takvim = birlesim(takvim, t)
    return takvim


def duzenle_hesapla(surumler, istenen, simdi, ofset_sn=OFSET_SN, ust=None):
    """Kesinlik kurali (bkz. modul belgesi). surumler: mevcut (normallestirilmis); istenen: normallestirilmis takvim.
    simdi: saatlerin ERKENI (hemen surumu buraya yazilir); ust: saatlerin en GECI (yuksek su dahil; verilmezse simdi).
    Suren takvim [simdi, ust] araligindaki birlesimdir; gevsetme ani gevsetme_ani(ust).
    Donus: (yeni_surumler, kod, gecerli) - kod HEMEN | ERTELENDI | DEGISIKLIK_YOK; gecerli: ertelenen azaltmanin ani."""
    simdi = int(simdi)
    ust = simdi if ust is None else max(simdi, int(ust))
    surumler = surumleri_normallestir(surumler)
    simdiki = aralik_birlesimi(surumler, simdi, ust)
    sonraki = [s for s in surumler if s[0] > ust]
    istenen_eski = surumler[-1][1] if surumler else ()
    gecmis = [s for s in surumler if s[0] <= simdi]
    taban = [gecmis[-1]] if gecmis else ([(simdi, simdiki)] if surumler else [])
    if istenen == istenen_eski:
        return surumler, DEGISIKLIK_YOK, (sonraki[-1][0] if sonraki else None)
    if kapsar(istenen, simdiki):
        return surumleri_normallestir(taban + [(simdi, istenen)]), HEMEN, None
    hemen = birlesim(simdiki, istenen)
    eski_gecerli = sonraki[-1][0] if sonraki else None
    if eski_gecerli is not None and kapsar(istenen, istenen_eski):
        gecerli = eski_gecerli                       # bekleyen azaltma zaten planli; yeni istek daha gevsek degil
    else:
        gecerli = max(gevsetme_ani(ust, ofset_sn), eski_gecerli or 0)
    yeni = taban + [(simdi, hemen), (gecerli, istenen)]
    return surumleri_normallestir(yeni), ERTELENDI, gecerli


def budanmis(surumler, simdi):
    """Simdi etkin olandan onceki surumler atilir (etkin olan + gelecek kalir)."""
    surumler = surumleri_normallestir(surumler)
    gecmis = [i for i, s in enumerate(surumler) if s[0] <= simdi]
    if not gecmis:
        return surumler
    return surumler[gecmis[-1]:]


# ------------------------------------------------------------------ gunluk acil hak (saf; bkz. modul belgesi)
ACIL_GUNLUK = 1                        # gunde en cok (PC + telefon toplami)
ACIL_GELECEK_TOLERANS_SN = 120       # gece yarisi civarindaki kucuk (NTP) geri duzeltmeler kaydi yakmaz
EN_FAZLA_ACIL_KAYIT = 400              # saklanan kullanilmis gun (eskiler silinir; hak yalniz bugune bakar)
ACIL_TAMAM = "acil"                    # acil_kullan sonucu kodlari
HAK_YOK = "hak_yok"
KAYNAKLAR = ("pc", "telefon")
M_ACIL_TAMAM = "Saatli engel bugün kalktı. Yarın 00:00'da kendiliğinden döner."
M_HAK_YOK = "Bugünkü acil hakkın kullanıldı. Acil hak her gün 00:00'da yenilenir."
M_SAAT_TUTARSIZ = "Bilgisayarın saati şu an tutarsız görünüyor; acil hak saat düzelince kullanılabilir."
M_ACIL_IZIN_YOK = ("Telefondan acil hak kullanmak için bilgisayarda Ayarlar › Eklentiler › Telefon'da program "
                   "düzenleme iznini açman gerekir.")
_GUN_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_GUN0 = date(1970, 1, 1)


def gun_iso(gun):
    """Gun sayaci -> 'YYYY-MM-DD'."""
    return (_GUN0 + timedelta(days=int(gun))).isoformat()


def iso_gun(metin):
    """'YYYY-MM-DD' -> gun sayaci | None (bicim/tarih gecersizse)."""
    if not isinstance(metin, str) or not _GUN_RE.fullmatch(metin):
        return None
    try:
        return (date.fromisoformat(metin) - _GUN0).days
    except ValueError:
        return None


def acil_hakki(kullanilan, erken, ust, ofset_sn=OFSET_SN):
    """kullanilan: acil hak kullanilmis gun sayaclari; erken/ust: saatlerin en erkeni / en gec guvenilir ani (yuksek su
    ve son acil kullaniminin ani dahil). Donus {"kalan", "gun" (son kullanilan gun <= bugun | None), "bugun",
    "tutarsiz"}. Hak yalniz iki saat AYNI takvim gunundeyse ve o gun (ya da aradaki bir gun) kullanilmamissa vardir:
    saati geri almak ust gunu, ileri almak erken gunu degistirmez; gercek yeni gunde ikisi de ilerler."""
    ilk = gun_indeksi(erken, ofset_sn)
    son = gun_indeksi(max(int(erken), int(ust)), ofset_sn)
    kullanildi = any(ilk <= g <= son for g in kullanilan)
    gecmis = [g for g in kullanilan if g <= son]
    return {"kalan": 0 if kullanildi or ilk != son else ACIL_GUNLUK, "gun": max(gecmis) if gecmis else None,
            "bugun": son, "tutarsiz": ilk != son and not kullanildi}


def imza(surumler):
    duz = json.dumps([[g, [list(p) for p in t]] for g, t in surumler], separators=(",", ":"))
    return hashlib.sha256(duz.encode("ascii")).hexdigest()[:16]


# ------------------------------------------------------------------ gosterim (Turkce, saf)
def gun_metni(gunler):
    """[0,1,2,3,4] -> 'Pzt–Cum'; [5,6] -> 'Cmt, Paz'; 7 gun -> 'Her gün'; [0,2] -> 'Pzt, Çar'."""
    gunler = sorted(set(gunler))
    if len(gunler) == 7:
        return "Her gün"
    if gunler == [0, 1, 2, 3, 4]:
        return "Hafta içi"
    if gunler == [5, 6]:
        return "Hafta sonu"
    parcalar, i = [], 0
    while i < len(gunler):
        j = i
        while j + 1 < len(gunler) and gunler[j + 1] == gunler[j] + 1:
            j += 1
        if j - i >= 2:
            parcalar.append(f"{GUN_KISA[gunler[i]]}–{GUN_KISA[gunler[j]]}")
        else:
            parcalar += [GUN_KISA[g] for g in gunler[i:j + 1]]
        i = j + 1
    return ", ".join(parcalar)


def gruplu_satirlar(takvim):
    """Ayni saatli pencereler tek satirda: [{"gunler", "bas", "bit", "metin"}] (baslangica gore)."""
    gruplar = {}
    for g, b, e in takvim:
        gruplar.setdefault((b, e), []).append(g)
    sonuc = []
    for (b, e), gunler in sorted(gruplar.items()):
        sonuc.append({"gunler": sorted(gunler), "bas": b, "bit": e,
                      "metin": f"{gun_metni(gunler)} · {saat_yaz(b)}–{saat_yaz(e)}"})
    return sonuc


def zaman_metni(an, simdi, ofset_sn=OFSET_SN):
    """Ertelenen degisikligin ani: 'yarından itibaren' | '14 Aralık'tan itibaren' (gece yarisi)."""
    fark = gun_indeksi(an, ofset_sn) - gun_indeksi(simdi, ofset_sn)
    if fark <= 1:
        return "yarından itibaren"
    if fark == 2:
        return "öbür günden itibaren"
    d = datetime.fromtimestamp(an, timezone(timedelta(seconds=ofset_sn)))
    # Ayrilma eki ayin son sesine gore (Aralık'tan, Eylül'den, Kasım'dan).
    aylar = ("Ocak'tan", "Şubat'tan", "Mart'tan", "Nisan'dan", "Mayıs'tan", "Haziran'dan", "Temmuz'dan", "Ağustos'tan",
             "Eylül'den", "Ekim'den", "Kasım'dan", "Aralık'tan")
    return f"{d.day} {aylar[d.month - 1]} itibaren"


def durum_metinleri(surumler, simdi, ofset_sn=OFSET_SN, acil=()):
    """{"aktif": bool, "metin": str, "siradaki": str|None, "bitis": "SS:DD"|None}. Ornek:
    'Saatli engel: 17:00–19:00 arası açık' / 'Saatli engel 17:00'de açılacak' / 'Saatli engel yarın 17:00'de açılacak'.
    acil: acil hak gunleri (o gunun pencereleri sayilmaz)."""
    p = aktif_pencere(surumler, simdi, ofset_sn, acil)
    if p is not None:
        return {"aktif": True, "metin": f"Saatli engel: {saat_yaz(p['bas'])}–{saat_yaz(p['bit'])} arası açık",
                "siradaki": None, "bitis": saat_yaz(p["bit"])}
    s = siradaki_baslangic(surumler, simdi, ofset_sn=ofset_sn, acil=acil)
    if s is None:
        return {"aktif": False, "metin": "", "siradaki": None, "bitis": None}
    fark = gun_indeksi(s["bas_an"], ofset_sn) - gun_indeksi(simdi, ofset_sn)
    gun = "" if fark == 0 else "yarın " if fark == 1 else f"{GUN_UZUN[s['gun']]} "
    return {"aktif": False, "metin": "", "siradaki": f"Saatli engel {gun}{saatte(saat_yaz(s['bas']))} açılacak",
            "bitis": None}
