"""Yerel koc cumlesi motoru (gunluk kullanim sozlesmesi, is 5). Qt'siz, Claude cagrisi YOK.

Koc eklentisine (eklentiler/koc/**) dokunmaz; yalniz sabit tablodan tek cumle secer. Telefonda ikizi veri/KocCumlesi.kt;
iki taraf ayni test vektorlerini kullanir (tests/vektorler/koc_cumle.json).

Durumlar:
- erken_birakti: Durdur, oturum hedefinden (niyetteki sure) once. {dk} = eksik dakika.
- kisa_oturum:   10 dk'dan kisa oturum.
- geride:        gun hedefinin gerisinde (ders yok; widget ve gun ici). {dk} = gunun eksik dakikasi.
- hedef_tamam:   gun hedefi doldu.
- ders_bitti:    oturum planlandigi gibi bitti. {ders} = ders adi.

Secim: sira = (gun_sirasi + gunluk_sira) mod 4. gun_sirasi = yerel tarihin date.toordinal() degeri, gunluk_sira = o gun
AYNI DURUMDA daha once gosterilen koc cumlesi sayisi (0'dan; durum basina sayac, telefon KocSayaci gibi). {dk} ve {ders} metne aynen konur.
"""
from datetime import date

KISA_OTURUM_SN = 600            # 10 dk'dan kisa oturum
GUNLUK_AYAR = "koc_cumlesi.gunluk"

ERKEN_BIRAKTI = "erken_birakti"
KISA_OTURUM = "kisa_oturum"
GERIDE = "geride"
HEDEF_TAMAM = "hedef_tamam"
DERS_BITTI = "ders_bitti"

CUMLELER = {
    ERKEN_BIRAKTI: (
        "{dk} dakika eksik bıraktın. Bahane değil, süre konuşur. Geri dön.",
        "Yarıda kalan ders, yapılmamış derstir. Masaya dön.",
        "Bu kadar mı? Hedef ortada duruyor, sen kalktın.",
        "Kalkmak kolaydı. Sınav günü kolay olmayacak. Devam et.",
    ),
    KISA_OTURUM: (
        "Bu bir oturum değil, ısınmaydı. En az 25 dakika.",
        "Beş dakikayla TYT çalışılmaz. Tekrar başla.",
        "Oturup kalkmak çalışmak sayılmaz.",
        "Kısa kestin. Telefonu bırak, 25 dakika ver.",
    ),
    GERIDE: (
        "Bugün {dk} dakika eksiksin. Saat geçiyor, sen yerindesin.",
        "Hedef kendi kendine dolmaz. {dk} dakika daha.",
        "Rakiplerin şu an çalışıyor. {dk} dakika açığın var.",
        "{dk} dakika borç. Ertelemek borcu büyütür.",
    ),
    HEDEF_TAMAM: (
        "Hedef tamam. Bu tempoyu yarın da istiyorum.",
        "Bugünkü iş bitti. Yarın aynısı, eksiksiz.",
        "Tamam. Ama bir gün yetmez, seri lazım.",
        "Hedefi doldurdun. Şimdi bunu alışkanlık yap.",
    ),
    DERS_BITTI: (
        "{ders} bitti. Sıradakine geç, mola uzamasın.",
        "Bu oturum tamam. Bir sonrakinde daha fazlası.",
        "İyi iş. Kısa mola, sonra devam.",
        "Bitti. Molanı al ama süresini aşma.",
    ),
}
DURUMLAR = tuple(CUMLELER)


def sira(gun_sirasi, gunluk_sira):
    return (int(gun_sirasi) + int(gunluk_sira)) % 4


def cumle(durum, dk=0, ders="", gun_sirasi=0, gunluk_sira=0):
    """Tablodan tek cumle. Bilinmeyen durum -> ValueError. {dk}/{ders} disinda format islenmez (ders adindaki
    suslu parantez metni bozmaz)."""
    if durum not in CUMLELER:
        raise ValueError(f"bilinmeyen koç durumu: {durum!r}")
    sablon = CUMLELER[durum][sira(gun_sirasi, gunluk_sira)]
    return sablon.replace("{dk}", str(max(0, int(dk or 0)))).replace("{ders}", str(ders or ""))


# ---------------------------------------------------------------- durum secimi
def oturum_durumu(net_sn, hedef_dk=None, gun_tamam=False):
    """Oturum sonu durumu ve eksik dakika: (durum, dk).
    Oncelik: kisa_oturum (< 10 dk) > erken_birakti (niyet hedefine ulasilmadi) > hedef_tamam (gun hedefi doldu) >
    ders_bitti."""
    net = max(0, int(net_sn or 0))
    try:
        hedef = int(hedef_dk) if hedef_dk else 0
    except (TypeError, ValueError):
        hedef = 0
    if net < KISA_OTURUM_SN:
        return KISA_OTURUM, 0
    if hedef > 0 and net < hedef * 60:
        return ERKEN_BIRAKTI, max(1, hedef - net // 60)
    if gun_tamam:
        return HEDEF_TAMAM, 0
    return DERS_BITTI, 0


def gun_durumu(hedef_dk, yapilan_dk):
    """Gun ici durum (widget, /v2/durum `koc`): (durum, eksik_dk). Hedef yoksa ya da dolduysa hedef_tamam."""
    hedef = max(0, int(hedef_dk or 0))
    yapilan = max(0, int(yapilan_dk or 0))
    if hedef <= 0 or yapilan >= hedef:
        return HEDEF_TAMAM, 0
    return GERIDE, min(1440, hedef - yapilan)


# ---------------------------------------------------------------- gunluk sayac (kalici)
class KocCumlesi:
    """Gunluk sayacli sarmalayici. depo: get/set (SettingsManager). bugun() -> date (yerel takvim gunu).
    Sayac DURUM BASINA tutulur (telefon KocSayaci ile ayni): ayarda {"tarih": ISO, "n": {durum: int}}. Boylece ayni
    durumda ayni gun ardisik cumleler birbirini tekrar etmez (araya baska durum girse de). Eski bicim ({"n": int}) ya da
    bozuk deger 0 sayilir."""

    def __init__(self, depo, bugun=None):
        self.depo = depo
        self._bugun = bugun or date.today

    def _sayaclar(self, gun):
        try:
            ham = self.depo.get(GUNLUK_AYAR, None)
        except Exception:                                   # noqa: BLE001
            ham = None
        if not (isinstance(ham, dict) and ham.get("tarih") == gun.isoformat() and isinstance(ham.get("n"), dict)):
            return {}
        return {k: v for k, v in ham["n"].items()
                if k in CUMLELER and isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10000}

    def gunluk_sira(self, gun=None, durum=None):
        """O gun bu durumda daha once gosterilen cumle sayisi (durum None: tum durumlarin toplami, bilgi icin)."""
        gun = gun or self._bugun()
        sayac = self._sayaclar(gun)
        if durum is None:
            return min(9999, sum(sayac.values()))
        return sayac.get(durum, 0)

    def sec(self, durum, dk=0, ders=""):
        """Cumleyi secer ve o durumun gunluk sayacini bir artirir (gosterilecek cumle icin cagir)."""
        gun = self._bugun()
        sayac = self._sayaclar(gun)
        n = sayac.get(durum, 0)
        metin = cumle(durum, dk, ders, gun.toordinal(), n)
        sayac[durum] = min(9999, n + 1)
        try:
            self.depo.set(GUNLUK_AYAR, {"tarih": gun.isoformat(), "n": sayac})
        except Exception:                                   # noqa: BLE001 - sayac yazilamasa da cumle gosterilir
            pass
        return metin
