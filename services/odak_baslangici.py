"""Odak baslangici: "Engel penceresi = ders baslangici". Qt'siz, saf mantik (arayuz ui/pages/ana/odak_baslangici_karti.py
ve ui/pages/program_engel_saati.py yalniz bunu cagirir).

1) Odak baslangici hatirlatmasi
- Saatli engel penceresi (services/takvim_engel_servisi.py) baslamadan ONCE_SN (10 dk) once bir kez:
  "17:00'de odak saati başlıyor. Kimya ile 5 dk?" + "Başla" / "17:15'te sor".
- Uygulama gec acildiysa pencere basindan sonra en cok GEC_KABUL_SN (5 dk) icinde yine bir kez gosterilir.
- "17:15'te sor": pencere basi + ERTELE_SN'de (15 dk) bir kez daha sorar; o ana dek ders basladiysa sormaz, pencere
  bittiyse sormaz. Ikinci soru ertelenemez ("Şimdi değil").
- Ders (oturum, mola dahil) suruyorsa hic gosterilmez. Ayni pencere (ayni bas_an) iki kez gosterilmez: gosterilen
  pencere baslari kalici tutulur (ayar AYAR), uygulama yeniden acilsa da tekrar etmez.
- Ders secimi: pencere basinda suren planli blok > pencere icinde baslayan ilk planli blok > son secilen ders > ilk ders.
- Zaman: takvim servisinin iki saatinin GEC olani (zamanlar()["gec"]). Engel de "iki saatten biri pencere icindeyse"
  basladigi icin hatirlatma engelin gercekten baslayacagi ana gore hesaplanir; surec icinde saati geri almak `gec`i
  geri goturmez (monotonik tahmin), ileri almak en kotu durumda hatirlatmayi erkene alir (zarari yok, engel de erken
  baslar). Yeniden acilista saat geri alinmissa: gosterilen kumesi pencere basina gore tutuldugu icin ayni pencere
  yine gosterilmez; ertelenen soru gecersiz kalirsa (an cok gerideyse) temizlenir.
- PC'de ayri bir "planli ders hatirlatmasi" yok; tek_bildirim_mi / cakisma_karari ileride eklenecek boyle bir
  hatirlatmanin odak bildirimiyle ayni dakikada tek bildirime inmesi icin hazir (ders adi zaten odak bildiriminde).

2) "Bu ders saatini engel saati de yap" anahtari (Program > Planli saatler > gun penceresi)
- Acmak: blogun (gun, bas, bit) araligi saatli engel takvimine eklenir (sikilastirma, hemen gecerli).
- Kapatmak: o aralik takvimden cikarilir (gevsetme; servis kurali geregi ertesi gece yarisi gecerli, amber metin).
- Takvim blogu zaten kapsiyorsa anahtar acik gorunur; azaltma bekliyorsa (bugun suruyor, yarin kalkacak) kapali +
  amber "Yarın 00:00'da geçerli".
"""
from datetime import datetime, timedelta, timezone

from services import takvim_engel_servisi as tk

ONCE_SN = 600                  # pencere basindan bu kadar once
ERTELE_SN = 900                # "17:15'te sor": pencere basi + 15 dk
GEC_KABUL_SN = 300             # pencere basladiktan sonra en cok bu kadar icinde ilk bildirim yine gosterilir
HIZLI_DK = 5                   # "{ders} ile 5 dk?" (niyet penceresindeki "5 dk ile başla" ile ayni)
AYAR = "asama3.odak_baslangici"
EN_FAZLA_KAYIT = 16
KAYIT_UFKU_SN = 8 * tk.GUN_SN  # bundan uzak kayit (saat oynamasi) atilir

ILK = "ilk"
ERTELEME = "erteleme"

_TZ = timezone(timedelta(seconds=tk.OFSET_SN))


# ------------------------------------------------------------------ zaman
def saat_metni(an):
    """Epoch sn -> 'SS:DD' (+03:00, takvim servisiyle ayni)."""
    d = datetime.fromtimestamp(int(an), _TZ)
    return f"{d.hour:02d}:{d.minute:02d}"


def gosterim_ani(bas_an):
    return int(bas_an) - ONCE_SN


def erteleme_ani(bas_an):
    return int(bas_an) + ERTELE_SN


def pencere_gun_dk(an):
    """Epoch sn -> (takvim tarihi date, gun icindeki dakika) (+03:00)."""
    d = datetime.fromtimestamp(int(an), _TZ)
    return d.date(), d.hour * 60 + d.minute


def gosterilecek_pencere(surumler, an):
    """`an` gosterim araligindaysa (bas - 10 dk <= an < bas + 5 dk) o pencere {bas_an, bit_an, gun, bas, bit} | None.
    Birden cok aday varsa en erken baslayani (art arda pencerelerde once yakindaki)."""
    an = int(an)
    p = tk.siradaki_baslangic(surumler, an - GEC_KABUL_SN, ufuk=GEC_KABUL_SN + ONCE_SN)
    if p is None:
        return None
    if gosterim_ani(p["bas_an"]) <= an < p["bas_an"] + GEC_KABUL_SN:
        return p
    return None


def tek_bildirim_mi(an_a, an_b):
    """Iki hatirlatma ayni dakikadaysa tek bildirim gosterilir."""
    return int(an_a) // 60 == int(an_b) // 60


def cakisma_karari(odak_an, diger_anlar):
    """Odak bildirimi `odak_an`da gosterilecekken ayni dakikadaki diger (or. planli ders) hatirlatmalar bastirilir.
    Donus: bastirilacak anlar listesi (odak bildirimi ders adini zaten tasir)."""
    return [a for a in diger_anlar if tek_bildirim_mi(odak_an, a)]


# ------------------------------------------------------------------ ders secimi
def _dk(metin):
    s, d = str(metin).split(":")
    return int(s) * 60 + int(d)


def ders_sec(bloklar, bas_dk, bit_dk, son_secilen=None, dersler=()):
    """bloklar: o gunun planli bloklari [{ders_id, baslangic, bitis}]; dersler: etkin dersler [{id, name}].
    Donus (ders_id, ad) | None. Oncelik: pencere basinda suren blok > pencere icinde baslayan ilk blok > son secilen
    ders (etkinse) > ilk ders."""
    adlar = {}
    for d in dersler or ():
        try:
            adlar[int(d["id"])] = d.get("name") or "Ders"
        except (KeyError, TypeError, ValueError):
            continue
    suren, icinde = None, None
    for b in bloklar or ():
        try:
            cid, bb, be = int(b["ders_id"]), _dk(b["baslangic"]), _dk(b["bitis"])
        except (KeyError, TypeError, ValueError):
            continue
        if adlar and cid not in adlar:
            continue
        if bb <= bas_dk < be and suren is None:
            suren = cid
        elif bas_dk <= bb < bit_dk and (icinde is None or bb < icinde[0]):
            icinde = (bb, cid)
    secilen = suren if suren is not None else (icinde[1] if icinde else None)
    if secilen is None and son_secilen is not None:
        try:
            if int(son_secilen) in adlar:
                secilen = int(son_secilen)
        except (TypeError, ValueError):
            pass
    if secilen is None and adlar:
        secilen = next(iter(adlar))
    if secilen is None:
        return None
    return secilen, adlar.get(secilen, "Ders")


def ders_secimini_uygula(ana, ders_id):
    """Kart / bildirim "Başla": ders_id ana sayfanin ders kutusunda varsa secer ve current_course_id'yi ayarlar.
    Kutuda yoksa (kart acikken silinen / pasif ders) HICBIR SEY degismez: oturum o derse acilmaz. Donus: secildi mi.
    (Qt'siz: ana.course_combo yalniz findData / setCurrentIndex ile kullanilir.)"""
    if ders_id is None:
        return False
    idx = ana.course_combo.findData(ders_id)
    if idx is None or idx < 0:
        return False
    ana.course_combo.setCurrentIndex(idx)
    ana.current_course_id = ders_id
    return True


# ------------------------------------------------------------------ metinler
def bildirim_metni(tur, bas_an, an, ders_adi):
    """Kullaniciya gorunen metin ve dugmeler: {metin, basla, ertele (None: ertelenemez)}."""
    bas = saat_metni(bas_an)
    ders = f"{ders_adi} ile {HIZLI_DK} dk?" if ders_adi else f"{HIZLI_DK} dk ile başlayalım mı?"
    if tur == ERTELEME:
        return {"metin": f"Odak saati sürüyor. {ders}", "basla": "Başla", "ertele": None, "kapat": "Şimdi değil"}
    fiil = "başladı" if int(an) >= int(bas_an) else "başlıyor"
    return {"metin": f"{tk.saatte(bas)} odak saati {fiil}. {ders}", "basla": "Başla",
            "ertele": f"{tk.saatte(saat_metni(erteleme_ani(bas_an)))} sor", "kapat": "Kapat"}


def ertele_onay_metni(bas_an):
    return f"Tamam, {tk.saatte(saat_metni(erteleme_ani(bas_an)))} yeniden soracağım."


# ------------------------------------------------------------------ kalici durum
class Durum:
    """gosterilen: ilk bildirimi gosterilmis pencere baslari; ertelenen: "sonra sor" denmis pencere basi | None."""

    def __init__(self, gosterilen=(), ertelenen=None):
        self.gosterilen = sorted({int(x) for x in gosterilen})
        self.ertelenen = None if ertelenen is None else int(ertelenen)

    @classmethod
    def coz(cls, ham):
        """Ayardaki ham deger -> Durum (bozuk alanlar atlanir)."""
        if not isinstance(ham, dict):
            return cls()
        liste = ham.get("gosterilen")
        gos = [x for x in liste if isinstance(x, int) and not isinstance(x, bool)] if isinstance(liste, list) else []
        ert = ham.get("ertelenen")
        if not isinstance(ert, int) or isinstance(ert, bool):
            ert = None
        return cls(gos[-EN_FAZLA_KAYIT * 2:], ert)

    def ham(self):
        return {"gosterilen": list(self.gosterilen), "ertelenen": self.ertelenen}

    def budanmis(self, an):
        """Saat oynamasiyla anlamsizlasan ya da eski kayitlar atilir; en cok EN_FAZLA_KAYIT."""
        an = int(an)
        gos = [x for x in self.gosterilen if abs(x - an) <= KAYIT_UFKU_SN][-EN_FAZLA_KAYIT:]
        ert = self.ertelenen
        if ert is not None and not (gosterim_ani(ert) - 60 <= an <= ert + KAYIT_UFKU_SN):
            ert = None
        return Durum(gos, ert)


def karar(surumler, an, durum, ders_suruyor, acil=()):
    """Saf karar: (tur, pencere) | None. Durumu DEGISTIRMEZ.
    tur ERTELEME: ertelenen pencere hala suruyorsa ve erteleme ani geldiyse. tur ILK: gosterim araligindaki pencere
    daha once gosterilmediyse. Ders suruyorsa None. acil: acil hakla durdurulmus gun sayaclari (tk.gun_indeksi; B2
    ozetindeki "acil_gunleri"): o gunun penceresi icin "odak saati başlıyor" denmez (engel o gun kalkmistir)."""
    if ders_suruyor:
        return None
    an = int(an)
    acil = frozenset(acil or ())
    e = durum.ertelenen
    if e is not None and an >= erteleme_ani(e):
        p = tk.aktif_pencere(surumler, an)
        if p is not None and p["bas_an"] <= e < p["bit_an"] and tk.gun_indeksi(p["bas_an"]) not in acil:
            return ERTELEME, p
    p = gosterilecek_pencere(surumler, an)
    if (p is not None and p["bas_an"] not in durum.gosterilen and p["bas_an"] != e
            and tk.gun_indeksi(p["bas_an"]) not in acil):
        return ILK, p
    return None


class OdakBaslangici:
    """Durumlu sarmalayici (Qt'siz). depo: get/set (SettingsManager). Kaynaklar (hepsi cagrilabilir, hata = sessiz):
    zaman() -> {"gec": epoch} ya da epoch; surumler() -> takvim surumleri; ders_suruyor() -> bool;
    gun_bloklari(date) -> planli bloklar; dersler() -> [{id, name}]; son_secilen() -> ders_id | None;
    acil_gunleri() -> acil hakla durdurulmus gun sayaclari (B2 ozeti; eski surumde bos)."""

    def __init__(self, depo, zaman, surumler, ders_suruyor, gun_bloklari=None, dersler=None, son_secilen=None,
                 acil_gunleri=None):
        self.depo = depo
        self._zaman = zaman
        self._surumler = surumler
        self._ders_suruyor = ders_suruyor
        self._gun_bloklari = gun_bloklari or (lambda _t: [])
        self._dersler = dersler or (lambda: [])
        self._son_secilen = son_secilen or (lambda: None)
        self._acil_gunleri = acil_gunleri or (lambda: ())

    # ---- durum
    def durum(self):
        try:
            return Durum.coz(self.depo.get(AYAR, None))
        except Exception:                                   # noqa: BLE001
            return Durum()

    def _yaz(self, d):
        try:
            self.depo.set(AYAR, d.ham())
        except Exception:                                   # noqa: BLE001 - hatirlatma yazilamasa da uygulama calisir
            pass

    def an(self):
        z = self._zaman()
        return int(z["gec"] if isinstance(z, dict) else z)

    # ---- ana adim
    def denetle(self):
        """Gosterilecek bildirim varsa isaretleyip dondurur; yoksa None. Donus:
        {tur, bas_an, bit_an, ders_id, ders_adi, metin, basla, ertele, kapat}."""
        try:
            an = self.an()
            if self._ders_suruyor():
                return None
            surumler = self._surumler()
        except Exception:                                   # noqa: BLE001
            return None
        eski = self.durum()
        d = eski.budanmis(an)
        try:
            acil = frozenset(int(g) for g in (self._acil_gunleri() or ()))
        except Exception:                                   # noqa: BLE001
            acil = frozenset()
        k = karar(surumler, an, d, False, acil)
        if d.ertelenen is not None and an >= erteleme_ani(d.ertelenen) and (k is None or k[0] != ERTELEME):
            d.ertelenen = None                              # pencere bitti ya da kalkti: soru dusurulur
        if k is None:
            if d.ham() != eski.ham():
                self._yaz(d)
            return None
        tur, p = k
        if tur == ERTELEME:
            d.ertelenen = None
        else:
            d.gosterilen = sorted(set(d.gosterilen) | {int(p["bas_an"])})[-EN_FAZLA_KAYIT:]
        self._yaz(d)
        ders = self._ders(p)
        b = {"tur": tur, "bas_an": int(p["bas_an"]), "bit_an": int(p["bit_an"]),
             "ders_id": ders[0] if ders else None, "ders_adi": ders[1] if ders else None}
        b.update(bildirim_metni(tur, p["bas_an"], an, b["ders_adi"]))
        return b

    def _ders(self, p):
        tarih, bas_dk = pencere_gun_dk(p["bas_an"])
        bit_dk = bas_dk + max(0, (int(p["bit_an"]) - int(p["bas_an"])) // 60)
        try:
            bloklar = self._gun_bloklari(tarih) or []
        except Exception:                                   # noqa: BLE001
            bloklar = []
        try:
            dersler = self._dersler() or []
        except Exception:                                   # noqa: BLE001
            dersler = []
        try:
            son = self._son_secilen()
        except Exception:                                   # noqa: BLE001
            son = None
        return ders_sec(bloklar, bas_dk, bit_dk, son, dersler)

    # ---- kullanici eylemleri
    def ertele(self, bildirim):
        """"{17:15'te} sor": yalniz ilk bildirim ertelenir (bir kez). Donus: onay metni | ''."""
        if not bildirim or bildirim.get("tur") != ILK:
            return ""
        d = self.durum()
        d.ertelenen = int(bildirim["bas_an"])
        self._yaz(d)
        return ertele_onay_metni(bildirim["bas_an"])

    def ders_basladi(self):
        """Oturum basladi: bekleyen "sonra sor" dusurulur (ders basladiysa sormaz)."""
        d = self.durum()
        if d.ertelenen is not None:
            d.ertelenen = None
            self._yaz(d)


# ------------------------------------------------------------------ "engel saati de yap" anahtari
ANAHTAR_METNI = "Bu ders saatini engel saati de yap"
M_ACILDI = "Hemen geçerli: {bas} bloğu engel saati de oldu. 10 dk önce “Başla” hatırlatması gelir."
M_KISA = f"Engel saati en az {tk.EN_KISA_DK} dakika olmalı."
M_OKUNAMADI = "Engel saatleri şu an okunamadı; birazdan yeniden dener misin?"


def amber_metni(simdi):
    """Kapatilan anahtarin yanindaki amber metin: 'Yarın 00:00'da geçerli' (23:00 sonrasi 'Öbür gün 00:00'da geçerli')."""
    fark = tk.gun_indeksi(tk.gevsetme_ani(simdi)) - tk.gun_indeksi(simdi)
    return "Yarın 00:00'da geçerli" if fark <= 1 else "Öbür gün 00:00'da geçerli"


def blok_penceresi(tarih_veya_gun, bas, bit):
    """Planli blok -> takvim penceresi (gun 0..6 Pazartesi=0, bas_dk, bit_dk). tarih_veya_gun: date ya da 0..6."""
    gun = tarih_veya_gun if isinstance(tarih_veya_gun, int) else tarih_veya_gun.weekday()
    return int(gun), _dk(bas), _dk(bit)


def uygun_mu(pencere):
    return pencere[2] - pencere[1] >= tk.EN_KISA_DK


def istenen_takvim(ozet):
    s = (ozet or {}).get("surumler") or []
    return tuple(s[-1][1]) if s else ()


def anahtar_durumu(ozet, pencere):
    """{acik, bekleyen, uygun}. acik: istenen (en son) takvim blogu kapsiyor. bekleyen: istenen kapsamiyor ama simdiki
    etkin takvim kapsiyor (kapatma ertesi gece yarisi gecerli olacak)."""
    pencere = tuple(int(x) for x in pencere)
    uygun = uygun_mu(pencere)
    if not ozet:
        return {"acik": False, "bekleyen": False, "uygun": uygun}
    istenen = tk.normallestir(istenen_takvim(ozet))
    simdiki = tk.etkin_takvim(ozet.get("surumler") or [], int(ozet.get("simdi") or 0))
    acik = tk.kapsar(istenen, (pencere,))
    return {"acik": acik, "bekleyen": (not acik) and tk.kapsar(simdiki, (pencere,)), "uygun": uygun}


def pencere_cikar(takvim, pencere):
    """takvim - pencere (ayni gunde aralik farki). EN_KISA_DK'dan kisa kalan parca da cikar (servis kabul etmez)."""
    g, b, e = (int(x) for x in pencere)
    sonuc = []
    for pg, pb, pe in tk.normallestir(takvim):
        if pg != g or pe <= b or pb >= e:
            sonuc.append((pg, pb, pe))
            continue
        for xb, xe in ((pb, min(pe, b)), (max(pb, e), pe)):
            if xe - xb >= tk.EN_KISA_DK:
                sonuc.append((pg, xb, xe))
    return tk.normallestir(sonuc)


def yeni_takvim(istenen, ekle=(), cikar=()):
    """Istenen takvime anahtar degisiklikleri: once cikarma, sonra ekleme. Donus [[gun, bas, bit], ...] | None
    (degisiklik yok)."""
    eski = tk.normallestir(istenen)
    t = eski
    for p in cikar:
        t = pencere_cikar(t, p)
    eklenen = [tuple(int(x) for x in p) for p in ekle if uygun_mu(p)]
    t = tk.normallestir(list(t) + eklenen)
    if t == eski:
        return None
    return [list(p) for p in t]


def takvim_sunucusu_bul(yukleyici=None):
    """Site engeli eklentisinin TakvimSunucusu'u (eklenti yuklu degilse ya da takvim yoksa None)."""
    try:
        if yukleyici is None:
            from core.eklenti_yukleyici import etkin_yukleyici
            yukleyici = etkin_yukleyici()
        if yukleyici is None:
            return None
        motor = yukleyici.servisler.al("site_engeli")
        sunucu = getattr(getattr(motor, "sunucu", None), "takvim", None)
        if sunucu is None or not sunucu.kullanilabilir():
            return None
        return sunucu
    except Exception:                                       # noqa: BLE001
        return None


def anahtarlari_uygula(sunucu, ekle=(), cikar=()):
    """Anahtar degisikliklerini takvime yazar (TakvimSunucusu._gonder: yazma izni + motor.takvim_degisti; ekleme hemen,
    cikarma servis kurali geregi ertelenir). Donus (tamam, servis mesaji). Degisiklik yoksa (True, '')."""
    ozet = sunucu.ozet()
    if ozet is None:
        return False, M_OKUNAMADI
    pencereler = yeni_takvim(istenen_takvim(ozet), ekle, cikar)
    if pencereler is None:
        return True, ""
    return sunucu._gonder(pencereler)
