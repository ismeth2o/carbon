"""Istatistikler "Maket" kipi icin saf (Qt'siz) geometri. Prototip PC1 katmanGrafik(mode="maket").

Her ders kendi seridinde cizilir; k. ders (0 = en on) (k*dx, -k*dy) kadar geriye-yukari kaydirilir. Ortak taban
masasi tum seritlerin altindaki paralelkenardir. Bu dosya yalniz hesaplar; cizim stats_maket.MaketGrafik'tedir.
"""

DX, DY = 26.0, 15.0            # prototip: katman basina kaydirma (30 derece civari)
ETIKET_PAYI = 96.0             # seridin sagindaki ders adi icin yer
SOL, UST, ALT = 16.0, 14.0, 34.0
SECILI_DISI_OPAKLIK = 0.15     # secili ders varken digerleri


def golge(renk, oran):
    """'#RRGGBB' rengini oranla koyulastirir (prototip shade()). Gecersiz renkte '#5A6072'."""
    h = (renk or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return "#5A6072"
    try:
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return "#5A6072"
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(c * oran))) for c in (r, g, b))


def yerlesim(genislik, yukseklik, katman_sayisi, dx=DX, dy=DY, etiket_payi=ETIKET_PAYI):
    """Cizim alani: x0 / y0 (on seridin taban cizgisi), plot_w, plot_h, dx, dy.

    Dar alanda kaydirma oranli kuculur (plot_w en az genisligin yarisi kalir)."""
    L = max(0, katman_sayisi - 1)
    kullan = max(1.0, genislik - SOL - etiket_payi)
    if L and L * dx > kullan * 0.5:
        olcek = kullan * 0.5 / (L * dx)
        dx, dy = dx * olcek, dy * olcek
    plot_w = max(1.0, kullan - L * dx)
    y0 = yukseklik - ALT
    plot_h = max(1.0, y0 - UST - L * dy)
    return {"x0": SOL, "y0": y0, "plot_w": plot_w, "plot_h": plot_h, "dx": dx, "dy": dy, "L": L}


def x_konumlari(adet, x0, plot_w):
    """Nokta x'leri: ilk ve son nokta kenarlarda (prototip xs). Tek nokta ortada."""
    if adet <= 0:
        return []
    if adet == 1:
        return [x0 + plot_w / 2.0]
    return [x0 + i * plot_w / (adet - 1) for i in range(adet)]


def olcek(katmanlar, plot_h):
    """Piksel / saniye: en yuksek tek ders degeri plot_h'yi doldurur."""
    tepe = max((max(k) for k in katmanlar if k), default=0)
    return plot_h / float(tepe) if tepe > 0 else 0.0


def serit_noktalari(degerler, k, yer, sc):
    """k. katmanin (0 = on) yansitilmis tepe noktalari [(x, y)]."""
    tx, ty = k * yer["dx"], -k * yer["dy"]
    xs = x_konumlari(len(degerler), yer["x0"], yer["plot_w"])
    return [(x + tx, yer["y0"] - v * sc + ty) for x, v in zip(xs, degerler)]


def serit_cokgeni(degerler, k, yer, sc):
    """Dolgu cokgeni: taban sol -> tepe noktalari -> taban sag."""
    tx, ty = k * yer["dx"], -k * yer["dy"]
    y = yer["y0"] + ty
    return ([(yer["x0"] + tx, y)] + serit_noktalari(degerler, k, yer, sc)
            + [(yer["x0"] + yer["plot_w"] + tx, y)])


def taban_cokgeni(yer, pay=10.0, alt=8.0):
    """Tum seritlerin altindaki masa (paralelkenar)."""
    x0, y0, w, L = yer["x0"], yer["y0"], yer["plot_w"], yer["L"]
    return [(x0 - pay, y0 + alt), (x0 + w + pay, y0 + alt),
            (x0 + w + pay + L * yer["dx"], y0 + alt - L * yer["dy"]),
            (x0 - pay + L * yer["dx"], y0 + alt - L * yer["dy"])]


def cizim_sirasi(adet, secili=None):
    """Arkadan one ciz (k buyuk once); secili katman en sona (en ustte)."""
    sira = list(range(adet - 1, -1, -1))
    if secili is not None and 0 <= secili < adet:
        sira.remove(secili)
        sira.append(secili)
    return sira


def opaklik(k, secili):
    return 1.0 if secili is None or secili == k else SECILI_DISI_OPAKLIK


def icinde(nokta, cokgen):
    """Isin atma: nokta cokgenin icinde mi."""
    x, y = nokta
    ic = False
    j = len(cokgen) - 1
    for i in range(len(cokgen)):
        xi, yi = cokgen[i]
        xj, yj = cokgen[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            ic = not ic
        j = i
    return ic


def isabet(nokta, katmanlar, yer, sc, secili=None, yaricap=9.0):
    """Fare konumu -> (katman k, nokta i) | None. Ustte cizilen once denenir (cizim sirasinin tersi).

    Once bir tepe noktasina yakinlik (yaricap), sonra seridin dolgusu (en yakin x'li nokta) aranir."""
    sira = list(reversed(cizim_sirasi(len(katmanlar), secili)))
    for k in sira:
        for i, (px, py) in enumerate(serit_noktalari(katmanlar[k], k, yer, sc)):
            if (px - nokta[0]) ** 2 + (py - nokta[1]) ** 2 <= yaricap * yaricap:
                return k, i
    for k in sira:
        if icinde(nokta, serit_cokgeni(katmanlar[k], k, yer, sc)):
            xs = [p[0] for p in serit_noktalari(katmanlar[k], k, yer, sc)]
            if not xs:
                return None
            i = min(range(len(xs)), key=lambda j: abs(xs[j] - nokta[0]))
            return k, i
    return None
