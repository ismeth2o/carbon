"""Kullaniciya gosterilen sure metinlerinin TEK kaynagi ("2 sa 35 dk", "45 dk", "1 sa", "30 sn").

Eskiden ayni kural en az 10 yerde ayri ayri yaziliydi (istatistik, gunluk, program, dersler, haftam, site engeli
takvimi, mola kilidi ...) ve kucuk farklar (0 -> "—" / "0 dk", int / round) birikmisti. Farklar burada parametre:
- `bos`: sure 0 ya da negatifken gosterilen metin
- `yuvarla`: kesirli degeri asagi kesmek yerine en yakina yuvarlar
Ozel bicimler bilerek ayri kalir: sayac (core/oturum_makinesi.sure_yaz, saniyeli), kapanis izi (gunlu),
mola satirlari (ui/pages/molalar_veri.fmt_dur, "12 dk 30 sn").
"""
import math


def _sa_dk(dk):
    s, d = divmod(dk, 60)
    if s and d:
        return f"{s} sa {d} dk"
    return f"{s} sa" if s else f"{d} dk"


def sure_dk(dk, bos="0 dk", yuvarla=False):
    """Dakika -> '2 sa 30 dk' / '45 dk' / '1 sa'; 0 ya da eksi -> `bos`."""
    try:
        dk = int(round(dk or 0)) if yuvarla else int(dk or 0)
    except (TypeError, ValueError):
        return bos
    return bos if dk <= 0 else _sa_dk(dk)


def sure_sn(saniye, bos="0 dk", yuvarla=False):
    """Saniye -> '2 sa 35 dk' / '45 dk' / '1 sa'; bir dakikadan kisa -> '30 sn'; 0 ya da eksi -> `bos`."""
    try:
        sn = int(round(saniye or 0)) if yuvarla else int(saniye or 0)
    except (TypeError, ValueError):
        return bos
    if sn <= 0:
        return bos
    if sn < 60:
        return f"{sn} sn"
    return _sa_dk(sn // 60)


def kalan_sn_dk(saniye, bos="\u2014"):
    """Kalan sure: saniye dakikaya YUKARI yuvarlanir (kalan 10 sn -> '1 dk'); 0 -> `bos`."""
    try:
        dk = math.ceil(max(0, float(saniye or 0)) / 60.0)
    except (TypeError, ValueError):
        return bos
    return bos if dk <= 0 else _sa_dk(dk)
