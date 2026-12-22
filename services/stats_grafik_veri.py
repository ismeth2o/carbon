"""Istatistik grafikleri icin SALT-OKUNUR veri yardimcilari.
 
Yalnizca SELECT calistirir; DB mantigi, sema ve mevcut StatsService hesaplari DEGISMEZ.
Sorgu StatsService ile ayni tek sorgudur (services/calisma_sorgusu: biten, yoksay=1 haric, started_at araligi),
boylece grafik toplamlari kartlardaki sayilarla birebir tutar.
"""
from collections import defaultdict
from datetime import datetime, timedelta, date as tarih_sinifi

from core.gun import TR, ts_mantiksal_gun
from services.calisma_sorgusu import bitmis_oturumlar_aralik
 
 
def _yerel_zaman(metin):
    """'2026-11-08T14:05:00+03:00' -> saat dilimsiz yerel (+03) zaman. Baska dilimle yazilmis damga (or. '...Z')
    once +03'e cevrilir: baslangic +03, bitis UTC ise saatler kaymasin. Dilimsiz damga oldugu gibi kalir."""
    if not metin:
        return None
    try:
        z = datetime.fromisoformat(str(metin))
    except ValueError:
        return None
    return z.astimezone(TR).replace(tzinfo=None) if z.tzinfo is not None else z


def _gun_sonu(bas, sinir_saati):
    """bas'in mantiksal gununun (yerel) bitis ani: bas'tan sonraki ilk sinir_saati (time) ani."""
    aday = datetime.combine(bas.date(), sinir_saati)
    return aday if aday > bas else aday + timedelta(days=1)


def saat_sirasi(gun_baslangic=0):
    """Mantiksal gunun saat kovalari gun sirasiyla: gun 04:00'te basliyorsa [4, 5, ..., 23, 0, 1, 2, 3]."""
    g = int(gun_baslangic or 0) % 24
    return [(g + i) % 24 for i in range(24)]


def saat_penceresi(toplam, gun_baslangic=0, en_az=8):
    """Grafikte gosterilecek saatler (gun sirasiyla): ilk aktif saatin 1 oncesi .. son aktif saatin 1 sonrasi, en az
    `en_az` etiket. Gece yarisini asan calisma (23:00 ve 01:00) gun sirasinda yan yana kalir. Aktif saat yoksa []."""
    sira = saat_sirasi(gun_baslangic)
    aktif = [i for i, h in enumerate(sira) if toplam[h] > 0]
    if not aktif:
        return []
    lo, hi = max(0, aktif[0] - 1), min(23, aktif[-1] + 1)
    while hi - lo + 1 < en_az:
        if hi < 23:
            hi += 1
        if hi - lo + 1 < en_az and lo > 0:
            lo -= 1
    return sira[lo:hi + 1]


def saat_araligi_etiketi(h):
    """23 -> '23:00 – 00:00' (eskiden '24:00' yaziyordu)."""
    return f"{h:02d}:00 \u2013 {(h + 1) % 24:02d}:00"
 
 
def _saatlere_bol(agirlik, bas, bit, gun_sonu):
    """[bas, bit) duvar saati araligini saat kovalarina ekler; gun_sonu'nu asan kisim gunun son saatine."""
    imlec, sinir = bas, min(bit, gun_sonu)
    while imlec < sinir:
        saat_sonu = datetime(imlec.year, imlec.month, imlec.day, imlec.hour) + timedelta(hours=1)
        parca_sonu = min(saat_sonu, sinir)
        agirlik[imlec.hour] += (parca_sonu - imlec).total_seconds()
        imlec = parca_sonu
    if bit > gun_sonu:
        agirlik[(gun_sonu - timedelta(hours=1)).hour] += (bit - max(bas, gun_sonu)).total_seconds()


def saatleri_dagit(baslangic, bitis, net_saniye, gun_sonu=None, araliklar=None):
    """Bir oturumun NET suresini (molalar haric) oturumun ait oldugu gunun 24 saatine orantili dagitir.

    - Gun = mantiksal gun (core/gun.py); saat kovalari gercek saattir (0-23), oturum baslangic gunune sayilir.
    - araliklar: oturumun gercek CALISMA ('work' olayi) araliklari [(bas, bit) ISO]. Verilirse agirlik yalniz bu
      araliklardan gelir: duraklama/mola saatleri bos kalir. Verilmezse ya da bos/gecersizse (olaysiz eski ya
      da telefon kaydi) agirlik oturumun baslangic-bitis duvar saati kesisimidir (eski yaklasim).
    - Toplam HER ZAMAN net_saniye'ye esittir.
    - Bitis yok / baslangictan once ise tamami baslangic saatine yazilir.
    - gun_sonu: oturumun mantiksal gununun bitis ani (yerel, saat dilimsiz). Verilmezse takvim gece yarisi (eski).
      Gece yarisini asan ama mantiksal gun icinde kalan kisim kendi saatine (00:00, 01:00 ...) yazilir; yalniz gun
      sonunu asan kisim gunun son saatine (gun_sonu - 1 sa) eklenir.
    """
    sonuc = [0.0] * 24
    if not net_saniye or net_saniye <= 0:
        return sonuc
    bas = _yerel_zaman(baslangic)
    if bas is None:
        return sonuc
    bit = _yerel_zaman(bitis)
    if gun_sonu is None or gun_sonu <= bas or gun_sonu - bas > timedelta(hours=24):
        gun_sonu = datetime(bas.year, bas.month, bas.day) + timedelta(days=1)
    agirlik = [0.0] * 24
    for a_bas, a_bit in araliklar or ():
        ab, ae = _yerel_zaman(a_bas), _yerel_zaman(a_bit)
        if ab is not None and ae is not None and ae > ab:
            _saatlere_bol(agirlik, ab, ae, gun_sonu)
    if sum(agirlik) <= 0:
        if bit is None or bit <= bas:
            sonuc[bas.hour] = float(net_saniye)
            return sonuc
        _saatlere_bol(agirlik, bas, bit, gun_sonu)
    toplam = sum(agirlik)
    if toplam <= 0:
        sonuc[bas.hour] = float(net_saniye)
        return sonuc
    return [net_saniye * a / toplam for a in agirlik]


def calisma_araliklari(conn, oturum_idleri):
    """{oturum_id: [(bas, bit), ...]}: biten 'work' olaylari (zaman cizelgesi). Olaysiz oturum sozlukte yoktur."""
    sonuc = {}
    idler = [int(i) for i in oturum_idleri]
    for i in range(0, len(idler), 500):                 # SQLite degisken siniri
        parca = idler[i:i + 500]
        yer = ",".join("?" * len(parca))
        for sid, b, e in conn.execute(
                f"SELECT session_id, start_ts, end_ts FROM timeline_events WHERE event_type = 'work' "
                f"AND end_ts IS NOT NULL AND session_id IN ({yer}) ORDER BY start_ts", parca).fetchall():
            sonuc.setdefault(sid, []).append((b, e))
    return sonuc


def saatlik_dakika(db, bas_iso, bit_iso):
    """Tek gun icin saat bazinda saniye dagilimi (adi 'dakika' ama deger SANIYE'dir; cizerken birim cevrilir).
    Agirlik oturumlarin gercek calisma araliklarindan gelir (duraklama/mola saatleri bos kalir); toplam net sureye esit.

    Doner: {"toplam": [24], "dersler": [{"ders_id","ad","renk","saniye":[24]}, ...]}  (dersler: toplama gore azalan)
    """
    satirlar = bitmis_oturumlar_aralik(db.conn, bas_iso, bit_iso, dersli=True, pozitif=True)
    try:
        araliklar = calisma_araliklari(db.conn, [r["id"] for r in satirlar])
    except Exception:                                   # zaman cizelgesi yok (eski/el yapimi DB): eski yaklasim
        araliklar = {}
    toplam = [0.0] * 24
    dersler = {}
    aralik_bas = _yerel_zaman(bas_iso)                 # mantiksal gun sinir saati (or. 04:00) araligin basindan
    for r in satirlar:
        ob = _yerel_zaman(r["started_at"])
        gs = _gun_sonu(ob, aralik_bas.time()) if ob is not None and aralik_bas is not None else None
        dagilim = saatleri_dagit(r["started_at"], r["ended_at"], r["net_seconds"], gs, araliklar.get(r["id"]))
        d = dersler.setdefault(r["course_id"], {"ders_id": r["course_id"], "ad": r["course_name"],
                                                "renk": r["course_color"], "saniye": [0.0] * 24})
        for h in range(24):
            toplam[h] += dagilim[h]
            d["saniye"][h] += dagilim[h]
    sirali = sorted(dersler.values(), key=lambda d: -sum(d["saniye"]))
    return {"toplam": toplam, "dersler": sirali}


def gunluk_ders_serisi(db, bas_iso, bit_iso, tarihler, settings=None):
    """Gun gun ders kirilimi. Doner: [{"ders_id","ad","renk","saniye":[len(tarihler)]}], toplama gore azalan."""
    konum = {t: i for i, t in enumerate(tarihler)}
    satirlar = bitmis_oturumlar_aralik(db.conn, bas_iso, bit_iso, dersli=True, pozitif=True)
    dersler = {}
    for r in satirlar:
        i = konum.get(ts_mantiksal_gun(r["started_at"], settings))
        if i is None:
            continue
        d = dersler.setdefault(r["course_id"], {"ders_id": r["course_id"], "ad": r["course_name"],
                                                "renk": r["course_color"], "saniye": [0] * len(tarihler)})
        d["saniye"][i] += r["net_seconds"]
    return sorted(dersler.values(), key=lambda d: -sum(d["saniye"]))
 
 
def haftalik_topla(tarihler, *seriler):
    """Gunluk serileri Pazartesi-baslangicli haftalara toplar.
 
    Doner: (araliklar, [toplamlar_seri1, ...]); araliklar = [(hafta_bas, hafta_bit)] ISO tarih metni,
    istenen aralikla KIRPILMIS (ilk/son hafta eksik olabilir).
    """
    hafta_no, araliklar = {}, []
    toplamlar = [[] for _ in seriler]
    for i, t in enumerate(tarihler):
        d = tarih_sinifi.fromisoformat(t)
        pazartesi = d - timedelta(days=d.weekday())
        if pazartesi not in hafta_no:
            hafta_no[pazartesi] = len(araliklar)
            araliklar.append([t, t])
            for liste in toplamlar:
                liste.append(0)
        k = hafta_no[pazartesi]
        araliklar[k][1] = t
        for s, liste in zip(seriler, toplamlar):
            liste[k] += s[i]
    return [tuple(a) for a in araliklar], toplamlar
 