"""Zaman cizelgesi araclari: oncelikli kirpma ve tur toplamlari.

clip_intervals: araliklar ONCELIK sirasina gore (yuksek oncelik once, esitlikte erken baslayan once) yerlestirilir;
her aralik yalniz daha once yerlestirilenlerin KAPLAMADIGI kisimlarini alir (ornek: 'paused' 'work'un ustune gelir,
cakisan kisim calisma sayilmaz).

Algoritma (O(n log n)): tum uc noktalar siralanip tekillestirilir; ardisik iki nokta arasi bir 'temel dilim'dir.
Bir aralik [s, e) temel dilimlerin ardisik bir dizisidir. Yerlestirme sirasinda her dilim en fazla bir kez boyanir;
'siradaki boyanmamis dilim' birlesim-bul (yol sikistirmali) ile bulunur. Eski karesel surumle birebir ayni sonucu
(ayni parcalar, ayni sira) verir: bir araligin bos kisimlari, kapsanmamis en uzun ardisik dilim dizileridir.
"""
from bisect import bisect_left

PRIORITY = {'paused': 100, 'planned_break': 80, 'need_break': 70, 'unauthorized_break': 60, 'work': 10}


def clip_intervals(intervals):
    """[(bas, bit, tur)] -> [(bas, bit, tur)] kirpilmis parcalar (yerlestirme sirasinda, her aralikta artan)."""
    ordered = sorted(intervals, key=lambda x: (-PRIORITY.get(x[2], 0), x[0]))
    gecerli = [(s, e, t) for s, e, t in ordered if e > s]
    if not gecerli:
        return []
    noktalar = sorted({s for s, _, _ in gecerli} | {e for _, e, _ in gecerli})
    n = len(noktalar) - 1                      # temel dilim sayisi; dilim k = [noktalar[k], noktalar[k+1])
    sonraki = list(range(n + 1))               # sonraki[k]: k'dan itibaren ilk boyanmamis dilim (n = yok)

    def bul(k):
        kok = k
        while sonraki[kok] != kok:
            kok = sonraki[kok]
        while sonraki[k] != kok:               # yol sikistirma
            sonraki[k], k = kok, sonraki[k]
        return kok

    result = []
    for s, e, typ in gecerli:
        a = bisect_left(noktalar, s)
        b = bisect_left(noktalar, e)
        k = bul(a)
        parca_bas = None
        onceki = None
        while k < b:
            if parca_bas is None:
                parca_bas = k
            elif k != onceki + 1:               # arada boyali dilim var: parca biter
                result.append((noktalar[parca_bas], noktalar[onceki + 1], typ))
                parca_bas = k
            onceki = k
            sonraki[k] = k + 1
            k = bul(k + 1)
        if parca_bas is not None:
            result.append((noktalar[parca_bas], noktalar[onceki + 1], typ))
    return result


def totals_by_type(intervals):
    t = {}
    for s, e, typ in intervals:
        t[typ] = t.get(typ, 0.0) + (e - s)
    return t
