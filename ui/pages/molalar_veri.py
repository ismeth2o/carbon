"""Molalar sayfasi - gosterim verisi (saf fonksiyonlar, Qt yok).

Hesaplar DEGISMEZ: burada yalniz servislerden gelen kayitlar ekranda gosterilecek bicime cevrilir.
Yeni gosterimler (2. dalga, kullanici onayli): kazanim kurali metni, ihtiyac hakki, son 7 gun bakiye cizgisi.
"""
from datetime import date, timedelta

from core.gun import ts_mantiksal_gun
from services.mola_siniflama import KAZANC_DUZELTMELERI

GUN_KISA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
GUN_UZUN = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AY_UZUN = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
           "Eylül", "Ekim", "Kasım", "Aralık"]

# Veritabanindaki mola nedenleri -> okunur Turkce. Bilinmeyen deger oldugu gibi gosterilir.
REASON_TR = {
    "work": "Çalışma",
    "planned_break": "Planlı mola",
    "penalty": "Ceza",
    "unauthorized": "İzinsiz mola",
    "break_refund": "Mola iadesi",
    "penalty_clear": "Borç kapatma",
    "activity": "Etkinlik",
    "odul_iptal": "Silinen oturumun molası",
    "odul_geri": "Geri alınan oturumun molası",
}


def fmt_dur(seconds, signed=False):
    """Saniyeyi '12 dk 30 sn' bicimine cevirir."""
    seconds = int(seconds or 0)
    sign = ""
    if signed:
        sign = "+" if seconds > 0 else ("−" if seconds < 0 else "")
    m, s = divmod(abs(seconds), 60)
    if m and s:
        txt = f"{m} dk {s} sn"
    elif m:
        txt = f"{m} dk"
    elif s:
        txt = f"{s} sn"
    else:
        txt = "0 dk"
    return sign + txt


def fmt_ts(ts):
    return str(ts or "")[:19].replace("T", " ")


def reason_tr(reason):
    r = str(reason or "")
    return REASON_TR.get(r, r or "—")


def sayi_tr(v):
    """1.5 -> '1,5'; 2.0 -> '2'."""
    return f"{float(v):g}".replace(".", ",")


def _dakika_metni(dk):
    return f"{sayi_tr(round(float(dk), 1))} dk"


def kazanim_kurali(ayar):
    """Ders ayarindan '25 dk calisma = 5 dk' (odul katsayisi dahil). Hesaplanamazsa None."""
    try:
        wm = float(ayar.get("work_minutes") or 0)
        bm = float(ayar.get("break_minutes") or 0)
        rm = float(ayar.get("reward_multiplier", 1.0) or 0)
    except (TypeError, ValueError, AttributeError):
        return None
    if wm <= 0 or bm <= 0 or rm <= 0:
        return None
    return f"{_dakika_metni(wm)} çalışma = {_dakika_metni(bm * rm)}"


def ihtiyac_hakki(kota, kullanilan):
    """(kalan, kota, metin). Kota yoksa (<=0) metin None."""
    try:
        kota = int(kota)
    except (TypeError, ValueError):
        kota = 0
    if kota <= 0:
        return 0, 0, None
    kalan = max(0, kota - int(kullanilan or 0))
    return kalan, kota, (f"{kalan} hak kaldı" if kalan else "Hak bitti")


def saat(ts):
    s = str(ts or "")
    return s[11:16] if len(s) >= 16 else ""


def gun_basligi(gun_iso, bugun_iso):
    """'Bugun', 'Dun · 5 Aralik Cumartesi', '4 Aralik Persembe'."""
    try:
        g = date.fromisoformat(gun_iso)
        b = date.fromisoformat(bugun_iso)
    except (TypeError, ValueError):
        return gun_iso or "—"
    if g == b:
        return "Bugün"
    uzun = f"{g.day} {AY_UZUN[g.month - 1]} {GUN_UZUN[g.weekday()]}"
    return f"Dün · {uzun}" if g == b - timedelta(days=1) else uzun


def _oturum_ref(ref):
    """Yalniz sayisal referans 'Oturum #131' olarak gosterilir (bazi kayitlarda ref bir zaman damgasidir)."""
    r = str(ref or "").strip()
    if r.startswith("telefon:"):
        return "Telefonda"                       # 20 Aralik: telefonda mola hakkindan kullanilan mola
    return f"Oturum #{r}" if r.isdigit() else ""


# ------------------------------------------------------------------ hareket ogeleri
# Oge: {"ts", "gun", "saat", "tur", "ad", "alt", "alt_asim", "miktar", "renk"}
# tur: kazanc | mola | iade | ihtiyac | ceza ; renk: mola | asim | ikincil | birincil (sayfa tokenlara cevirir)

def hareket_ogesi(m, ayarlar=None, ceza_detay=None):
    amt = int(m.get("amount_seconds", 0) or 0)
    reason = m.get("reason")
    ts = m.get("ts")
    ref = _oturum_ref(m.get("ref_id"))
    alt, alt_asim = ref, False
    if reason == "penalty":
        tur, renk = "ceza", "asim"
        if ceza_detay:
            alt, alt_asim = ceza_detay, False
    elif reason == "break_refund":
        tur, renk = "iade", "birincil"
        alt = alt or "Erken bitirildi"
    elif reason in KAZANC_DUZELTMELERI:            # kullanilan mola degil: kazancin duzeltmesi
        tur, renk = "kazanc", "mola" if amt > 0 else "birincil"
    elif amt > 0:
        tur, renk = "kazanc", "mola"
    else:
        tur, renk = "mola", "birincil"
    return {"ts": str(ts or ""), "gun": ts_mantiksal_gun(ts, ayarlar), "saat": saat(ts), "tur": tur,
            "ad": reason_tr(reason), "alt": alt, "alt_asim": alt_asim,
            "miktar": fmt_dur(amt, True), "renk": renk}


def ihtiyac_ogesi(r, ayarlar=None):
    ts, used, over = r[0], r[1], int(r[2] or 0)
    return {"ts": str(ts or ""), "gun": ts_mantiksal_gun(ts, ayarlar), "saat": saat(ts), "tur": "ihtiyac",
            "ad": "İhtiyaç molası",
            "alt": f"Aşım: {fmt_dur(over)}" if over > 0 else "Cezasız", "alt_asim": over > 0,
            "miktar": fmt_dur(used), "renk": "ikincil"}


def ceza_detay_metni(un, mult, ded, debt):
    parcalar = []
    if un is not None:
        parcalar.append(f"{fmt_dur(un)} izinsiz")
    if mult is not None:
        parcalar.append(f"×{sayi_tr(mult)}")
    if ded is not None:
        parcalar.append(f"{fmt_dur(ded)} kesildi")
    if debt:
        parcalar.append(f"{fmt_dur(debt)} borç")
    return " · ".join(parcalar)


def ceza_ogesi(ts, un, mult, ded, debt, toplam, ayarlar=None):
    if toplam is None:
        toplam = int(ded or 0) + int(debt or 0)
    return {"ts": str(ts or ""), "gun": ts_mantiksal_gun(ts, ayarlar), "saat": saat(ts), "tur": "ceza",
            "ad": "Ceza", "alt": ceza_detay_metni(un, mult, ded, debt), "alt_asim": False,
            "miktar": fmt_dur(-int(toplam or 0), True), "renk": "asim"}


def gunlere_grupla(ogeler, bugun_iso):
    """[(baslik, [oge, ...]), ...] - sira korunur (yeniden eskiye)."""
    gruplar = []
    for o in ogeler:
        gun = o.get("gun") or ""
        if not gruplar or gruplar[-1][0] != gun:
            gruplar.append((gun, []))
        gruplar[-1][1].append(o)
    return [(gun_basligi(g, bugun_iso) if g else "Tarih yok", liste) for g, liste in gruplar]


# ------------------------------------------------------------------ son 7 gun bakiye
def son_7_gun_bakiye(hareketler, bakiye, bugun_iso, ayarlar=None, sinir_doldu=False):
    """Her mantiksal gunun gun sonu bakiyesi (eskiden yeniye 7 deger) ya da veri < 2 gunse None.

    Bugunku bakiyeden geriye dogru gun gun hareketler cikarilir (kayit yazilmaz).
    sinir_doldu: hareket listesi sorgu sinirina takildiysa en eski yuklu gunden oncesi bilinmez.
    """
    try:
        bugun = date.fromisoformat(bugun_iso)
    except (TypeError, ValueError):
        return None
    gunler = [(bugun - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    gunluk = {}
    en_eski = None
    for m in hareketler:
        g = ts_mantiksal_gun(m.get("ts"), ayarlar)
        if not g:
            continue
        gunluk[g] = gunluk.get(g, 0) + int(m.get("amount_seconds", 0) or 0)
        en_eski = g if en_eski is None or g < en_eski else en_eski
    if len([g for g in gunler if g in gunluk]) < 2:
        return None
    degerler = []
    son = int(bakiye or 0)
    for g in reversed(gunler):
        if sinir_doldu and en_eski is not None and g < en_eski:
            break
        degerler.append(son)
        son -= gunluk.get(g, 0)
    degerler.reverse()
    if len(degerler) < 2:
        return None
    etiketler = [GUN_KISA[date.fromisoformat(g).weekday()] for g in gunler[-len(degerler):]]
    return {"degerler": degerler, "etiketler": etiketler}

