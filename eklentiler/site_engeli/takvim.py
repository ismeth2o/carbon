"""Saatli engel arayuz MANTIGI (Qt'siz; gorunum_takvim.py yalniz bunu cagirir). Kurallar services/takvim_engel_servisi.py.

Kullanici saat ekler (gunler + baslangic/bitis) ya da bir satiri kaldirir; her islem istenen takvimin TAMAMINI
durum_api.takvim_engel_duzenle'ye gonderir. Ekleme/uzatma hemen gecerli; kaldirma/kisaltma yarindan itibaren
(bugunku saatler oldugu gibi kalir). Basarili yazimdan sonra motor.takvim_degisti() (engel hemen yeniden karar verir).

Asama 3 (fikir 2): bekleyen gevsetme amber "Yarın 00:00'da geçerli" + Vazgec (vazgec(): yururlukteki takvim geri
yazilir), sikilastiran yazim yesil "Hemen geçerli". Gunluk acil hak: acil_gosterim() dugme/ipucu/gri satir metinleri;
acil_bekleme_baslat() + acil_onayla() en az ACIL_BEKLEME_SN (30 sn, monotonik) bekletir; hak servis kuralinda
(services/takvim_engel_servisi.acil_kullan: gunde 1, saat hilelerine karsi).
"""
import logging
import time

from services import takvim_engel_servisi as tk
from core.sure_bicimi import sure_dk

_log = logging.getLogger("derstakip.eklenti.site_engeli")

GUN_KISA = tk.GUN_KISA
GUN_UZUN = tk.GUN_UZUN
BASLIK = "Saatli engel"
ACIKLAMA = ("Seçtiğin gün ve saatlerde site engeli kendiliğinden açılır; ders olmasa da. Saat eklemek hemen geçerli "
            "olur; kaldırmak ya da kısaltmak yarından itibaren geçerli olur, bugünkü saatler olduğu gibi kalır.")
BOS_METIN = "Henüz saat yok. Örneğin hafta içi 17:00–19:00 ekleyebilirsin."
HATA_METNI = "Saatler şu an okunamadı; birazdan yeniden dener misin?"
GUN_SEC = "En az bir gün seç."
SAAT_HATALI = "Saati SS:DD biçiminde yaz (ör. 17:00)."

# Asama 3 ortak metinleri (docs/ASAMA3_SOZLESME.md)
ROZET_YARIN = "Yarın 00:00'da geçerli"
ROZET_HEMEN = "Hemen geçerli"
VAZGEC = "Vazgeç"
BEKLEYEN_ACIKLAMA = "Engel bugün sürüyor; kaldırdığın ya da kısalttığın saatler {zaman} kapanır."
ACIL_DUGME = "Acil hak kullan (bugün {n} kaldı)"
ACIL_KULLANILDI = "Bugünkü acil hakkın kullanıldı"
ACIL_YENILENIR = "Acil hak her gün 00:00'da yenilenir."
ACIL_DURDURULDU = "Bugün acil hakla durduruldu. Yarın 00:00'da kendiliğinden döner."
ACIL_PENCERE_YOK = "Bugün kalan engel saati yok; acil hakkına gerek yok."
ACIL_BASLIK = "30 saniye bekleyelim"
ACIL_DALGA = "Dürtü dalga gibi, birkaç dakikada geçer."
ACIL_KALAN_HEDEF = "Bu arada kalan hedefin: {sure}"
ACIL_DONER = "Engel yarın 00:00'da kendiliğinden döner."
ACIL_KALDIR = "Engeli bugün kaldır"
ACIL_VAZGEC = "Vazgeç, engel kalsın"
ACIL_BEKLEME_SN = 30
ACIL_BEKLE_HATA = "30 saniye dolmadan acil hak kullanılamaz."
_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
          "Aralık")


def rozet_metni(gecerli, simdi):
    """Bekleyen gevsetmenin rozeti: "Yarın 00:00'da geçerli" | "14 Aralık 00:00'da geçerli"."""
    fark = tk.gun_indeksi(gecerli) - tk.gun_indeksi(simdi)
    if fark <= 1:
        return ROZET_YARIN
    g = tk.gun_iso(tk.gun_indeksi(gecerli))
    return f"{int(g[8:10])} {_AYLAR[int(g[5:7]) - 1]} 00:00'da geçerli"


def sure_metni(dk):
    """95 -> '1 sa 35 dk'; 40 -> '40 dk'; 0 -> '0 dk' (core/sure_bicimi)."""
    return sure_dk(dk)


def saat_coz(metin, bitis=False):
    """'17:00' -> 1020 dk. bitis iken '24:00' ve '00:00' gun sonu (1440). Gecersizse None."""
    try:
        sa, dk = (int(x) for x in str(metin).strip().split(":"))
    except ValueError:
        return None
    if not (0 <= dk < 60 and 0 <= sa <= 24) or (sa == 24 and dk):
        return None
    t = sa * 60 + dk
    if bitis and t == 0:
        return 1440
    if t == 1440 and not bitis:
        return None
    return t


class TakvimSunucusu:
    def __init__(self, api, motor=None, monoton=None):
        """api: durum_api (takvim_engel_ozeti / takvim_engel_duzenle). motor: SiteEngelMotoru (takvim_degisti).
        monoton: () -> sn (acil hak beklemesi; testlerde sahte)."""
        self.api = api
        self.motor = motor
        self.son_mesaj = ""
        self.son_kod = None
        self._monoton = monoton or time.monotonic
        self._acil_bas = None

    def kullanilabilir(self):
        return self.api is not None and hasattr(self.api, "takvim_engel_ozeti")

    def ozet(self):
        """Servis ozeti | None (okunamadi)."""
        if not self.kullanilabilir():
            return None
        try:
            return self.api.takvim_engel_ozeti()
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel okunamadı: %s", e)
            return None

    def _istenen(self, ozet):
        s = ozet["surumler"]
        return list(s[-1][1]) if s else []

    def satirlar(self):
        """Kullanicinin istedigi saatler (bekleyen degisiklik dahil): [{gunler, bas, bit, metin, anahtar}]."""
        o = self.ozet()
        if o is None:
            return []
        sonuc = []
        for r in tk.gruplu_satirlar(tuple(self._istenen(o))):
            sonuc.append(dict(r, anahtar=(tuple(r["gunler"]), r["bas"], r["bit"])))
        return sonuc

    def durum_metni(self):
        """'Saatli engel: 17:00–19:00 arası açık' | 'Saatli engel 17:00'de açılacak' | '' ."""
        o = self.ozet()
        if o is None:
            return HATA_METNI if self.kullanilabilir() else ""
        return o.get("metin") or o.get("siradaki") or ""

    def bekleyen_metni(self):
        """Ertelenen (azaltan) degisiklik varsa: 'Kaldırdığın saatler yarından itibaren geçerli olacak; o zamana dek
        bugünkü saatler sürüyor.' | ''."""
        o = self.ozet()
        if not o or not o.get("bekleyen"):
            return ""
        zaman = o["bekleyen"][-1]["zaman_metni"]
        return f"Kaldırdığın ya da kısalttığın saatler {zaman} geçerli olacak; o zamana dek şimdiki saatler sürüyor."

    def _gonder(self, pencereler):
        try:
            sonuc = self.api.takvim_engel_duzenle([list(p) for p in pencereler])
        except PermissionError:
            return False, "Saatli engeli düzenleme izni yok."
        except ValueError as e:
            return False, str(e) or SAAT_HATALI
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel yazılamadı: %s", e)
            return False, HATA_METNI
        self.son_mesaj = sonuc.get("mesaj") or ""
        self.son_kod = sonuc.get("kod") if sonuc.get("tamam") else None
        if sonuc.get("tamam") and sonuc.get("kod") != tk.DEGISIKLIK_YOK:
            self._motoru_uyar()
        return bool(sonuc.get("tamam")), self.son_mesaj

    def _motoru_uyar(self):
        if self.motor is None:
            return
        try:
            self.motor.takvim_degisti()
        except Exception as e:                       # noqa: BLE001
            _log.warning("engel yeniden değerlendirilemedi: %s", e)

    # ---- Asama 3: bekleyen gevsetme rozeti + Vazgec
    def son_rozet(self):
        """Son basarili yazimin rozeti: (metin, "hemen" | "yarin") | None. Ertelenen yazimin rozeti kalici (bekleyen)."""
        if self.son_kod == tk.HEMEN:
            return ROZET_HEMEN, "hemen"
        return None

    def bekleyen_rozet(self):
        """Bekleyen gevsetme varsa {"rozet": "Yarın 00:00'da geçerli", "aciklama": ...} | None."""
        o = self.ozet()
        if not o or not o.get("bekleyen"):
            return None
        b = o["bekleyen"][-1]
        return {"rozet": rozet_metni(b["gecerli"], o["simdi"]),
                "aciklama": BEKLEYEN_ACIKLAMA.format(zaman=b["zaman_metni"])}

    def vazgec(self):
        """Bekleyen gevsetmeden vazgec (yururlukteki takvim geri yazilir, hemen gecerli). (ok, mesaj)."""
        f = getattr(self.api, "takvim_engel_vazgec", None)
        if f is None:
            return False, HATA_METNI
        try:
            sonuc = f()
        except PermissionError:
            return False, "Saatli engeli düzenleme izni yok."
        except Exception as e:                       # noqa: BLE001
            _log.warning("vazgeçilemedi: %s", e)
            return False, HATA_METNI
        self.son_kod = None
        self.son_mesaj = sonuc.get("mesaj") or ""
        if sonuc.get("tamam") and sonuc.get("kod") != tk.DEGISIKLIK_YOK:
            self._motoru_uyar()
        return bool(sonuc.get("tamam")), self.son_mesaj

    # ---- Asama 3: gunluk acil hak
    def acil_gosterim(self):
        """Arayuz icin: {"gorunur", "etkin", "dugme", "ipucu", "gri"}. gri: bugun acil hakla durduruldu satiri.
        etkin: hak var VE bugun suren ya da baslayacak pencere var (hak bosa harcanmasin)."""
        o = self.ozet()
        bos = {"gorunur": False, "etkin": False, "dugme": "", "ipucu": "", "gri": ""}
        if not o or not isinstance(o.get("acil"), dict):
            return bos
        a = o["acil"]
        gri = ACIL_DURDURULDU if o.get("acil_bugun") else ""
        if not o.get("surumler") and not gri:
            return bos
        if a.get("kalan", 0) <= 0:
            ipucu = tk.M_SAAT_TUTARSIZ if a.get("saat_tutarsiz") else ACIL_YENILENIR
            return {"gorunur": True, "etkin": False, "dugme": ACIL_KULLANILDI, "ipucu": ipucu, "gri": gri}
        bugun_var = bool(o.get("aktif"))
        if not bugun_var:
            s = tk.siradaki_baslangic(o["surumler"], o["simdi"], acil=frozenset(o.get("acil_gunleri") or ()))
            bugun_var = s is not None and tk.gun_indeksi(s["bas_an"]) == tk.gun_indeksi(o["simdi"])
        return {"gorunur": True, "etkin": bugun_var, "dugme": ACIL_DUGME.format(n=a["kalan"]),
                "ipucu": "" if bugun_var else ACIL_PENCERE_YOK, "gri": gri}

    def kalan_hedef_metni(self):
        """'Bu arada kalan hedefin: 1 sa 20 dk' | '' (okunamazsa ya da hedef bittiyse)."""
        f = getattr(self.api, "hedef", None)
        if f is None:
            return ""
        try:
            kalan = int((f() or {}).get("kalan_dk") or 0)
        except Exception as e:                       # noqa: BLE001
            _log.warning("hedef okunamadı: %s", e)
            return ""
        return ACIL_KALAN_HEDEF.format(sure=sure_metni(kalan)) if kalan > 0 else ""

    def acil_bekleme_baslat(self):
        """30 sn bekleme penceresi acildi (her acilis sifirdan)."""
        self._acil_bas = self._monoton()

    def acil_iptal(self):
        self._acil_bas = None

    def acil_kalan_sn(self):
        """Bekleme icin kalan sn (baslatilmadiysa tam sure)."""
        if self._acil_bas is None:
            return ACIL_BEKLEME_SN
        return max(0.0, ACIL_BEKLEME_SN - (self._monoton() - self._acil_bas))

    def acil_onayla(self):
        """Bekleme dolduysa acil hakki kullanir. (ok, mesaj). Bekleme her durumda sifirlanir."""
        if self._acil_bas is None or self.acil_kalan_sn() > 0:
            return False, ACIL_BEKLE_HATA
        self._acil_bas = None
        f = getattr(self.api, "takvim_acil_kullan", None)
        if f is None:
            return False, HATA_METNI
        try:
            sonuc = f()
        except PermissionError:
            return False, "Acil hak için izin yok."
        except Exception as e:                       # noqa: BLE001
            _log.warning("acil hak kullanılamadı: %s", e)
            return False, HATA_METNI
        if sonuc.get("tamam"):
            self._motoru_uyar()
        return bool(sonuc.get("tamam")), sonuc.get("mesaj") or ""

    def ekle(self, gunler, bas, bit):
        """gunler: 0..6 listesi; bas/bit 'SS:DD'. (True, mesaj) | (False, Turkce neden)."""
        gunler = sorted({int(g) for g in gunler if 0 <= int(g) <= 6})
        if not gunler:
            return False, GUN_SEC
        b, e = saat_coz(bas), saat_coz(bit, bitis=True)
        if b is None or e is None:
            return False, SAAT_HATALI
        o = self.ozet()
        if o is None:
            return False, HATA_METNI
        return self._gonder(self._istenen(o) + [(g, b, e) for g in gunler])

    def kaldir(self, anahtar):
        """anahtar: satirlar()'daki (gunler, bas, bit). Kaldirma yarindan itibaren gecerli olur."""
        gunler, b, e = anahtar
        o = self.ozet()
        if o is None:
            return False, HATA_METNI
        istenen = [p for p in self._istenen(o) if not (p[0] in gunler and p[1] == b and p[2] == e)]
        return self._gonder(istenen)
