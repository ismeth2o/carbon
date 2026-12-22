"""Mola defteri hareketlerinin TEK siniflamasi: Gunluk sayfasi, Takvim, ana sayfa ozeti ve Koc'un gun ozeti ayni
sayilari gostersin diye her tuketici gunun break_movements satirlarini buradan siniflar.

Gun atamasi: hareket yazildigi ana (ts) degil, AIT OLDUGU ana (kaynak_ts; yoksa ts) gore. Iade molanin dusuldugu ana,
oturum odulu ve odul_iptal/odul_geri oturumun baslangicina baglidir: 03:50'de baslayip 04:10'da erken biten molanin
iadesi dusumle ayni gune, dun silinen oturumun odul iptali dunun kazancina, 04:00'u kesintisiz asan oturumun odulu
oturumun gunune sayilir (bakiye etkilenmez; yalniz gun ozeti).

reason -> sinif:
- 'penalty' (eksi)                    -> ceza (kullanilan molaya EKLENMEZ; ayri gosterilir)
- 'break_refund' (arti)               -> iade: erken bitirilen molanin geri verilen kismi, kullanimdan DUSULUR
- 'odul_iptal' (eksi) / 'odul_geri'   -> kazanc duzeltmesi: silinen/yoksayilan oturumun odulu (kazanctan dusulur/eklenir)
- diger eksi (planned_break, telefon molasi)  -> kullanilan
- diger arti (work, penalty_clear ...)        -> kazanilan
"""
from dataclasses import dataclass

CEZA = "penalty"
IADE = "break_refund"
KAZANC_DUZELTMELERI = ("odul_iptal", "odul_geri")


@dataclass(frozen=True)
class MolaOzeti:
    kazanilan: int = 0     # sn
    kullanilan: int = 0    # sn (iade dusulmus, ceza haric)
    ceza: int = 0          # sn (katsayi dahil)


def sinifla(satirlar):
    """satirlar: (miktar_sn, reason) ikilileri -> MolaOzeti (negatif toplamlar 0'a kirpilir)."""
    kazanilan = kullanilan = ceza = iade = 0
    for miktar, neden in satirlar:
        m = int(miktar or 0)
        if not m:
            continue
        if neden == CEZA:
            ceza += -m
        elif neden == IADE:
            iade += abs(m)
        elif neden in KAZANC_DUZELTMELERI:
            kazanilan += m
        elif m < 0:
            kullanilan += -m
        else:
            kazanilan += m
    return MolaOzeti(max(0, kazanilan), max(0, kullanilan - iade), max(0, ceza))


def gun_ifadesi(conn, zaman_kolonu="ts"):
    """Hareketin gun atamasinda kullanilan SQL ifadesi: kaynak_ts kolonu varsa COALESCE(kaynak_ts, ts) (indeksli,
    database/migrations surum 5), yoksa zaman kolonu."""
    if zaman_kolonu == "ts" and "kaynak_ts" in {r[1] for r in conn.execute("PRAGMA table_info(break_movements)")}:
        return "COALESCE(kaynak_ts, ts)"
    return zaman_kolonu


def aralik_ozeti(conn, bas_iso, bit_iso, miktar_kolonu="amount_seconds", zaman_kolonu="ts"):
    """[bas_iso, bit_iso) araligina AIT break_movements (gun_ifadesi) -> MolaOzeti. Kolon adlari yalniz eski semalar
    icin degistirilir (sabit adlar; kullanici girdisi degil)."""
    gun = gun_ifadesi(conn, zaman_kolonu)
    satirlar = conn.execute(
        f"SELECT {miktar_kolonu}, reason FROM break_movements WHERE {gun} >= ? AND {gun} < ?",
        (bas_iso, bit_iso)).fetchall()
    return sinifla((r[0], r[1]) for r in satirlar)


def planli_mola_sayisi(conn, bas_iso, bit_iso):
    """Araliga ait planli mola dusumu adedi (PC ve telefon 'Mola kullan')."""
    gun = gun_ifadesi(conn)
    r = conn.execute(f"SELECT COUNT(*) FROM break_movements WHERE reason = 'planned_break' AND {gun} >= ? AND {gun} < ?",
                     (bas_iso, bit_iso)).fetchone()
    return int(r[0] or 0) if r else 0
