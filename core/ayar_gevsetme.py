"""Ayar gevsetme kurali (Qt'siz, saf Python): SIKILASTIRMA hemen, GEVSETME sonraki mantiksal gunden itibaren.

Ornek alinan kural: saatli engel (services/takvim_engel_servisi.gevsetme_ani) ve site engeli; "azaltma yarindan / engel
bitince itibaren gecerli, artirma hemen". Bu kural olmadan seviye, gunluk hedef, ihtiyac molasi
hakki, kapali asim siniri ve gun baslangic saati tek tikla aninda gevsetilebilirdi.

Model
- Depoda (SettingsManager ya da QSettings) anahtarin KENDI degeri her zaman YURURLUKTEKI degerdir; okuyan kod degismeden
  dogru degeri gorur. Ertelenen istekler tek bir ek anahtarda JSON olarak durur:
      {anahtar: {"deger": istenen, "gecerli": epoch sn}}
- `degistir()`: istenen deger yururluktekinden daha siki ya da esitse HEMEN yazilir (o anahtarin bekleyeni silinir).
  Gevsekse ERTELENIR: gecerlilik_ani(simdi) = en az BEKLEME_SN sonraki ilk mantiksal gun baslangici (sabit +03:00,
  core/gun.YEREL_OFFSET; saat dilimi oyunuyla one cekilemez). Yeni istek bekleyeni degistirir ama tarih hic ONE
  CEKILMEZ (max).
- IKI_YON anahtarlarinda (gun baslangic saati, hedef modu) her degisiklik ertelenir: yonu tek basina belirlenemez.
- `uygula_vadesi_gelenler()` / `etkin_deger()`: vadesi gelen bekleyenleri yururluge koyar. Okuma tarafi bunu cagirir;
  bekleyen deger vadesi gelmeden ASLA okunmaz. `bekleyen()` arayuzde ayri gostermek icindir.
- "Bugunu iptal et" yolu (sebep + kalici kayit) bu kuralin disindadir; acil durum yolu acik kalir.
"""
import json
import math
from collections import namedtuple
from datetime import datetime, timezone

from core import guvenli_saat

OFSET_SN = 3 * 3600                    # +03:00 (core/gun.YEREL_OFFSET ile ayni)
GUN_SN = 86400
BEKLEME_SN = 3600                      # gevsetme en erken bu kadar sonraki gun baslangicinda gecerli olur
VARSAYILAN_GUN_BAS_SAATI = 4

YUKARI = "yukari"                      # buyuk deger daha siki
ASAGI = "asagi"                        # kucuk deger daha siki
IKI_YON = "iki_yon"                    # her degisiklik ertelenir

SEVIYE_ANAHTARI = "program/zorlama_seviyesi"
SEVIYE_SIRASI = ("hafif", "orta", "siki")          # sonraki daha siki
GUN_BAS_ANAHTARI = "general.day_start_hour"

# anahtar -> sıkı yön (YUKARI | ASAGI | IKI_YON | siralama demeti: sonraki eleman daha siki)
SIKI_YON = {
    SEVIYE_ANAHTARI: SEVIYE_SIRASI,
    "work.daily_goal_minutes": YUKARI,
    "hedef.elle_dk": YUKARI,
    "hedef.cekirdek_dk": YUKARI,
    "hedef.carpan": YUKARI,
    "hedef.mod": IKI_YON,
    "break.need_break_daily_quota": ASAGI,
    "break.kapali_asim_ust_sinir_dk": YUKARI,
    "work.debt_max_minutes": YUKARI,
    "work.carry_over_enabled": YUKARI,             # acik (1) daha siki
    GUN_BAS_ANAHTARI: IKI_YON,
}
# Gun BITTIKTEN sonra okunan ayarlar: bugunun borcu yarin sabah hesaplanir. Yarin gecerli olsaydi bugunun borcu yeni
# (gevsek) degerle silinirdi; bu yuzden bir gun daha beklenir (gevsetme yarinin borcundan baslar).
EK_BEKLEME_GUN = {"work.debt_max_minutes": 1, "work.carry_over_enabled": 1}

BEKLEYEN_ANAHTARI = "ayar.bekleyen"                # SettingsManager deposunda
ONCEKI_ANAHTARI = "ayar.onceki"                    # degisen anahtarlarin eski degerleri: {anahtar: [{deger, gecerli}]}
ONCEKI_EN_COK = 40                                 # anahtar basina, gunde en cok bir kayit (borc en cok 35 gun geriye hesaplanir)
QSETTINGS_BEKLEYEN_ANAHTARI = "program/bekleyen_ayarlar"   # arayuz (QSettings) deposunda

HEMEN, ERTELENDI, AYNI = "hemen", "ertelendi", "ayni"
Sonuc = namedtuple("Sonuc", "durum gecerli")

BEKLEYEN_METNI = "Gevşeten değişiklik {zaman} geçerli olur; sıkılaştıran değişiklikler hemen geçerli."
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
         "Aralık")


# ------------------------------------------------------------------ zaman
def _gun_bas_saati(h):
    try:
        return min(23, max(0, int(VARSAYILAN_GUN_BAS_SAATI if h is None else h)))
    except (TypeError, ValueError):
        return VARSAYILAN_GUN_BAS_SAATI


def gecerlilik_ani(simdi, gun_bas_saati=VARSAYILAN_GUN_BAS_SAATI, ofset_sn=OFSET_SN):
    """Gevsetmenin en erken gecerli olacagi an: simdi + BEKLEME_SN'den sonraki (ya da ona esit) ilk mantiksal gun
    baslangici (yerel gece yarisi + gun_bas_saati; yerel = sabit ofset)."""
    kayma = ofset_sn - _gun_bas_saati(gun_bas_saati) * 3600
    esik = int(math.ceil(float(simdi))) + BEKLEME_SN
    g = (esik + kayma) // GUN_SN
    bas = g * GUN_SN - kayma
    return bas if bas >= esik else bas + GUN_SN


def zaman_metni(gecerli, ofset_sn=OFSET_SN):
    """epoch -> '13 Aralık 04:00' (sabit ofset)."""
    d = datetime.fromtimestamp(int(gecerli) + ofset_sn, tz=timezone.utc)
    return f"{d.day} {AYLAR[d.month - 1]} {d.hour:02d}:{d.minute:02d}"


def bekleyen_metni(gecerli):
    return BEKLEYEN_METNI.format(zaman=zaman_metni(gecerli))


# ------------------------------------------------------------------ yon
def _sayi(v):
    if isinstance(v, bool):
        return float(v)
    m = str(v).strip().lower()
    if m in ("true", "false"):
        return float(m == "true")
    return float(m.replace(",", "."))


def ayni_mi(anahtar, a, b):
    yon = SIKI_YON.get(anahtar)
    if yon in (YUKARI, ASAGI):
        try:
            return _sayi(a) == _sayi(b)
        except (TypeError, ValueError):
            return str(a) == str(b)
    return str(a) == str(b)


def gevsetir_mi(anahtar, etkin, yeni):
    """yururlukteki `etkin` yerine `yeni` yazmak kurali GEVSETIR mi? Tanimsiz anahtar: hayir (dogrudan yazilir).
    Sayiya cevrilemeyen / siralamada olmayan bir deger guvenli tarafta gevsetme sayilir (ertelenir)."""
    yon = SIKI_YON.get(anahtar)
    if yon is None or ayni_mi(anahtar, etkin, yeni):
        return False
    if yon == IKI_YON:
        return True
    if isinstance(yon, tuple):
        try:
            return yon.index(str(yeni)) < yon.index(str(etkin))
        except ValueError:
            return str(yeni) not in yon
    try:
        a, b = _sayi(etkin), _sayi(yeni)
    except (TypeError, ValueError):
        return True
    return b < a if yon == YUKARI else b > a


# ------------------------------------------------------------------ depo
class Depo:
    """SettingsManager (get/set) ya da QSettings (value/setValue) icin ortak yuz. Bekleyenler tek anahtarda JSON."""

    def __init__(self, ham, bekleyen_anahtari=None):
        self.ham = ham
        self.qt = hasattr(ham, "value") and hasattr(ham, "setValue")
        self.bekleyen_anahtari = bekleyen_anahtari or (QSETTINGS_BEKLEYEN_ANAHTARI if self.qt else BEKLEYEN_ANAHTARI)

    def get(self, k, d=None):
        return self.ham.value(k, d) if self.qt else self.ham.get(k, d)

    def set(self, k, v):
        if self.qt:
            self.ham.setValue(k, v)
        else:
            self.ham.set(k, v)

    def bekleyenler(self):
        ham = self.get(self.bekleyen_anahtari, None)
        if not ham:
            return {}
        try:
            v = json.loads(ham) if isinstance(ham, str) else ham
        except (TypeError, ValueError):
            return {}
        if not isinstance(v, dict):
            return {}
        sonuc = {}
        for k, g in v.items():
            if k in SIKI_YON and isinstance(g, dict) and "deger" in g:
                try:
                    sonuc[k] = {"deger": g["deger"], "gecerli": int(g["gecerli"])}
                except (TypeError, ValueError, KeyError):
                    continue
        return sonuc

    def bekleyenleri_yaz(self, b):
        self.set(self.bekleyen_anahtari, json.dumps(b, ensure_ascii=False, sort_keys=True) if b else "")


def depo(ham):
    return ham if isinstance(ham, Depo) else Depo(ham)


# ------------------------------------------------------------------ islemler
def uygula_vadesi_gelenler(ham, simdi=None):
    """Vadesi gelen bekleyenleri yururluge koyar. Donus: uygulanan anahtarlar."""
    d = depo(ham)
    _ikizleri_coz(d)
    simdi = guvenli_saat.varsayilan().erken() if simdi is None else simdi    # saat ileri alinarak vade cekilemez
    b = d.bekleyenler()
    gelen = [k for k, g in b.items() if simdi >= g["gecerli"]]
    if not gelen:
        return []
    _onceki_yaz(d, {k: (d.get(k), b[k]["gecerli"]) for k in gelen})
    for k in gelen:
        d.set(k, b.pop(k)["deger"])
    d.bekleyenleri_yaz(b)
    return gelen


def _onceki_yaz(d, degisen):
    """degisen: {anahtar: (eski deger, yeni degerin gecerli oldugu an[, ayni an ikinci saate gore])}. Ikinci an yalniz
    iki saat uyusmuyorsa verilir: hangisinin dogru oldugu o anda bilinemez, okurken anlasilir (_gecerli_an)."""
    eski = _oncekiler(d)
    for k, (deger, gecerli, *tahmin) in degisen.items():
        liste = _onceki_liste(eski, k)
        if any(_takvim_gunu(_gecerli_an(k, g)) >= _takvim_gunu(gecerli) for g in liste):
            continue                             # ayni gunun onceki degisikligi zaten kayitli: o gunden oncesi ilk degerdir
        kayit = {"deger": deger, "gecerli": int(gecerli), **({"tahmin": int(tahmin[0])} if tahmin else {})}
        eski[k] = (liste + [kayit])[-ONCEKI_EN_COK:]
    d.set(ONCEKI_ANAHTARI, json.dumps(eski, ensure_ascii=False, sort_keys=True))


_ikizler = []                                    # bu surecte iki saat uyusmazken yazilan kayitlar: (anahtar, gecerli, duvar, saat)


def _ikizleri_coz(d):
    """Ileri giden duvar saati ayni surecte tahmine geri dondu: tahmin dogruymus, kaydin ani kalici olarak duzeltilir.
    (Duvar ileride kalir ve kabul edilirse tahmin onu gecer: o zaman yazilan an dogrudur.)"""
    if not _ikizler:
        return
    saat = guvenli_saat.varsayilan()
    okuma, eski, degisti = saat.oku(), _oncekiler(d), False
    for ikiz in list(_ikizler):
        k, gecerli, duvar, yazan = ikiz
        if yazan is not saat or okuma.tahmin >= duvar:
            _ikizler.remove(ikiz)
        elif okuma.tutarli():
            for g in _onceki_liste(eski, k):
                if g["gecerli"] == gecerli and "tahmin" in g:
                    g["gecerli"], degisti = g.pop("tahmin"), True
                    _ikizler.remove(ikiz)
                    break
    if degisti:
        d.set(ONCEKI_ANAHTARI, json.dumps(eski, ensure_ascii=False, sort_keys=True))


def _gecerli_an(anahtar, g):
    """Kaydin gecerli oldugu an. PC saati ileriyken yazilmis kayit, saat duzelince gelecekte kalir: o zaman ikinci
    saatin (tahmin) ani gecerlidir. Kayit degistirilmez; saat gecici olarak geride acilirsa duzelince yine dogru okunur."""
    tahmin = g.get("tahmin")
    if (isinstance(tahmin, int)
            and g["gecerli"] - EK_BEKLEME_GUN.get(anahtar, 0) * GUN_SN > guvenli_saat.varsayilan().gec()):
        return tahmin
    return g["gecerli"]


def _takvim_gunu(an):
    return (int(an) + OFSET_SN) // GUN_SN


def _oncekiler(d):
    try:
        v = json.loads(d.get(ONCEKI_ANAHTARI, None) or "{}")
    except (TypeError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _onceki_liste(eski, k):
    v = eski.get(k)
    return [g for g in (v if isinstance(v, list) else []) if isinstance(g, dict) and "deger" in g
            and isinstance(g.get("gecerli"), int)]


def andaki_deger(ham, anahtar, an, varsayilan=None):
    """GECMISTEKI `an`da (epoch sn) yururlukte olan deger: o andan sonra gecerli olan ilk degisikligin onceki degeri,
    yoksa simdiki deger (hic yazilmamis ayar: varsayilan). Bir GUNUN degeri icin `an` = gunun_ani(anahtar, gun).
    Uygulama gunlerce acilmayip gevsetmenin vadesi gecse de eski gunlerin borcu eski kuralla hesaplanir; bugun
    sikilastirilan kural da gecmis gunlere borc yazmaz. Kayitlar YAPILIS sirasiyla okunur: gevsetme gercek aniyla (04:00),
    sikilastirma gun basi kadar geri kaydirilarak yazilir; ana gore siralansaydi 04:00-08:00 arasindaki bir sikilastirma
    ayni sabahin gevsetmesinin onune gecerdi."""
    d = depo(ham)
    simdiki = etkin_deger(d, anahtar, varsayilan)
    for g in _onceki_liste(_oncekiler(d), anahtar):
        if an < _gecerli_an(anahtar, g):
            return varsayilan if g["deger"] is None else g["deger"]
    return simdiki


def gunun_ani(anahtar, gun):
    """Mantiksal `gun`un kurali icin andaki_deger()e verilecek an: o gunun TAKVIM gece yarisindan bir sn oncesi
    (EK_BEKLEME_GUN anahtarlarinda bir gun sonrasi). Gunun basi ya da sonu kullanilsaydi, gun baslangic saati sonradan
    degistirilince komsu gunun degerine kayardi (gevsetmeler gun baslangicinda, 00:00 ya da sonrasinda baslar)."""
    gece = datetime(gun.year, gun.month, gun.day, tzinfo=timezone.utc).timestamp() - OFSET_SN + GUN_SN
    return gece - 1 + EK_BEKLEME_GUN.get(anahtar, 0) * GUN_SN


def etkin_deger(ham, anahtar, varsayilan=None, simdi=None):
    """Okuma tarafi: vadesi gelenler uygulanir, YURURLUKTEKI deger dondurulur (bekleyen asla)."""
    d = depo(ham)
    uygula_vadesi_gelenler(d, simdi)
    return d.get(anahtar, varsayilan)


def bekleyen(ham, anahtar=None):
    """Arayuz icin: {anahtar: {"deger", "gecerli"}} ya da tek anahtarin kaydi (yoksa None)."""
    b = depo(ham).bekleyenler()
    return b if anahtar is None else b.get(anahtar)


def istenen_deger(ham, anahtar, varsayilan=None):
    """Arayuz alanini doldurmak icin: bekleyen varsa istenen, yoksa yururlukteki deger. (Alan yururlukteki degerle
    doldurulup yeniden kaydedilirse bekleyen istek sessizce iptal olurdu.)"""
    d = depo(ham)
    g = d.bekleyenler().get(anahtar)
    return g["deger"] if g else d.get(anahtar, varsayilan)


def degistir(ham, anahtar, yeni, simdi=None, gun_bas_saati=None, varsayilan=None):
    """Kullanicinin ayar degisikligi. Donus: Sonuc(durum, gecerli). durum HEMEN | ERTELENDI | AYNI.
    gun_bas_saati verilmezse depodaki (yururlukteki) general.day_start_hour kullanilir."""
    d = depo(ham)
    uygula_vadesi_gelenler(d, simdi)
    ikinci = ()
    if simdi is None:
        okuma = guvenli_saat.varsayilan().oku()
        simdi = okuma.gec                                # geri alinan saat vadeyi one cekemez
        if okuma.sapma > guvenli_saat.UYUSMA_SN:         # duvar saati ileride: ya simdi yanlis ya da acilista geriydi
            ikinci = (okuma.tahmin,)
    b = d.bekleyenler()
    etkin = d.get(anahtar, varsayilan)
    if anahtar not in SIKI_YON:
        d.set(anahtar, yeni)
        return Sonuc(HEMEN, None)
    if not gevsetir_mi(anahtar, etkin, yeni):
        ayni = ayni_mi(anahtar, etkin, yeni)
        if not ayni:                             # bugunden gecerli: onceki gunler eski degerle kalir (gunun_ani ile ayni eksen)
            bas_sn = _gun_bas_saati(d.get(GUN_BAS_ANAHTARI) if gun_bas_saati is None else gun_bas_saati) * 3600
            anlar = [t - bas_sn + EK_BEKLEME_GUN.get(anahtar, 0) * GUN_SN for t in (simdi, *ikinci)]
            _onceki_yaz(d, {anahtar: (etkin, *anlar)})
            if ikinci:
                _ikizler.append((anahtar, int(anlar[0]), simdi, guvenli_saat.varsayilan()))
            d.set(anahtar, yeni)
        if b.pop(anahtar, None) is not None:
            d.bekleyenleri_yaz(b)
        return Sonuc(AYNI if ayni else HEMEN, None)
    if gun_bas_saati is None:
        gun_bas_saati = d.get(GUN_BAS_ANAHTARI, VARSAYILAN_GUN_BAS_SAATI)
    eski = b.get(anahtar)
    ani = gecerlilik_ani(simdi, gun_bas_saati) + EK_BEKLEME_GUN.get(anahtar, 0) * GUN_SN
    gecerli = max(ani, eski["gecerli"] if eski else 0)
    b[anahtar] = {"deger": yeni, "gecerli": int(gecerli)}
    d.bekleyenleri_yaz(b)
    return Sonuc(ERTELENDI, int(gecerli))


VARSAYILANLAR = {"break.need_break_daily_quota": 2, "hedef.elle_dk": 180}   # SettingsManager.DEFAULTS'ta olmayanlar


AYARLAR_FORMUNDA_HEMEN = {SEVIYE_ANAHTARI, GUN_BAS_ANAHTARI}   # seviye ayri yoldan; gun baslangici: KARAR (asagida)


def anlik_degerler(ham, anahtarlar=None):
    """Kayittan ONCE yururlukteki degerler {anahtar: deger}: sonradan_uygula icin. Vadesi gelenler once uygulanir.
    general.day_start_hour bilerek disarida: urun karari 'her yerde canli okunur, degisiklik hemen gecerli; metin bunu
    soyler' (tests/test_kalite_son.py, ui/p9_ayarlari.GUN_UYARI_METNI)."""
    d = depo(ham)
    uygula_vadesi_gelenler(d)
    return {k: d.get(k, VARSAYILANLAR.get(k)) for k in (anahtarlar or SIKI_YON) if k not in AYARLAR_FORMUNDA_HEMEN}


def sonradan_uygula(ham, once, simdi=None, gun_bas_saati=None):
    """Ayarlar formu degerleri dogrudan yazdiktan SONRA cagrilir: degisen her kurallı anahtar once eski (yururlukteki)
    degerine geri alinir, sonra degistir() ile yeniden istenir. Sikilastirma hemen kalir, gevsetme ertelenir.
    gun_bas_saati verilmezse kayittan onceki (yururlukteki) gun baslangic saati kullanilir: gun baslangicini degistirmek
    kendi gecerlilik anini one cekemez. -> [(anahtar, Sonuc)] (yalniz degisenler)."""
    d = depo(ham)
    if gun_bas_saati is None:
        gun_bas_saati = once.get(GUN_BAS_ANAHTARI, d.get(GUN_BAS_ANAHTARI, VARSAYILAN_GUN_BAS_SAATI))
    sonuc = []
    for k, eski in once.items():
        yeni = d.get(k, VARSAYILANLAR.get(k))
        if ayni_mi(k, eski, yeni):
            continue
        if eski is not None:
            d.set(k, eski)
        sonuc.append((k, degistir(d, k, yeni, simdi=simdi, gun_bas_saati=gun_bas_saati, varsayilan=eski)))
    return sonuc


def bekleyeni_iptal(ham, anahtar):
    """Kullanici bekleyen gevsetmeden vazgecti (yururlukteki deger degismez; bu yon her zaman sikidir)."""
    d = depo(ham)
    b = d.bekleyenler()
    if b.pop(anahtar, None) is None:
        return False
    d.bekleyenleri_yaz(b)
    return True
