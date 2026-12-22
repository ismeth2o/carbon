"""Istatistik grafiklerinin saf yardimcilari: sure / sayi bicimi, egri, eksen adimlari, renk ve yazi tipi."""
import colorsys
import math

from PySide6.QtGui import QFont

from ui.pages.stats_tokenlar import ASGARI_KONTRAST, YEDEK_DERS_RENKLERI, YAZI
from core.sure_bicimi import sure_sn


# ----------------------------------------------------------------------------- saf fonksiyonlar
def sure_yaz(saniye):
    """Saniyeyi '2 sa 35 dk' bicimine cevirir (core/sure_bicimi)."""
    return sure_sn(saniye, yuvarla=True)


def sayi_yaz(v):
    """Turkce ondalik: 1,5 / 2 / 0,25 (gereksiz sifir yok)."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def sure_kisa(saniye):
    """Eksen/etiket icin kisa sure: '4 sa', '1,5 sa', '45 dk'."""
    if saniye >= 3600:
        return f"{sayi_yaz(saniye / 3600.0)} sa"
    return f"{int(round(saniye / 60.0))} dk"


def fritsch_carlson_egimler(x, y):
    """Monoton kubik Hermite egimleri (Fritsch-Carlson). Gercek noktalar arasinda yeni tepe/dip uretmez."""
    n = len(x)
    if n < 2:
        return [0.0] * n
    h = [x[i + 1] - x[i] for i in range(n - 1)]
    d = [(y[i + 1] - y[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2.0
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        s = a * a + b * b
        if s > 9:
            t = 3.0 / math.sqrt(s)
            m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    return m


def hermite_ornekle(x, y, adim=12):
    """Monoton kubik egriyi her aralikta 'adim' ornekle. Doner: (xs, ys)."""
    m = fritsch_carlson_egimler(x, y)
    xs, ys = [x[0]], [y[0]]
    for i in range(len(x) - 1):
        h = x[i + 1] - x[i]
        for k in range(1, adim + 1):
            t = k / float(adim)
            h00 = 2 * t ** 3 - 3 * t ** 2 + 1
            h10 = t ** 3 - 2 * t ** 2 + t
            h01 = -2 * t ** 3 + 3 * t ** 2
            h11 = t ** 3 - t ** 2
            xs.append(x[i] + t * h)
            ys.append(h00 * y[i] + h10 * h * m[i] + h01 * y[i + 1] + h11 * h * m[i + 1])
    return xs, ys


DAKIKA_ADIMLARI = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 20, 30, 60]


def guzel_tickler(maks, adet=4, dakika=False):
    """Eksen icin 'guzel' adim: (adim, tavan). tavan = adim*adet >= maks.
 
    Saat/genel: 1/2/2.5/5/10 x 10^n.  dakika=True: 15/20/30 gibi dakikaya dogal adimlar da kullanilir.
    """
    if maks <= 0:
        return 1.0, float(adet)
    if dakika:
        for adim in DAKIKA_ADIMLARI:
            if adim * adet >= maks * (1 - 1e-9):
                return float(adim), float(adim * adet)
    ham = maks / float(adet)
    taban = 10 ** math.floor(math.log10(ham))
    for c in (1, 2, 2.5, 5, 10):
        adim = c * taban
        if adim * adet >= maks * (1 - 1e-9):
            return adim, adim * adet
    return 10 * taban, 10 * taban * adet


def _hex_rgb(h):
    h = (h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _parlaklik(rgb):
    def kanal(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (kanal(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast_orani(renk1, renk2):
    """WCAG kontrast orani (1..21)."""
    a, b = _parlaklik(_hex_rgb(renk1)), _parlaklik(_hex_rgb(renk2))
    ust, alt = max(a, b), min(a, b)
    return (ust + 0.05) / (alt + 0.05)


def ders_rengi_goster(renk, zemin, yedek_sira=0):
    """Ders rengini YALNIZCA ekranda okunur hale getirir (kayitli renk degismez).
 
    - Gecersiz/bos renk -> yedek palet.
    - Zemine karsi kontrast 4.5:1'in altindaysa ayni tonun aciklik degeri zeminden uzaklastirilir
      (koyu zeminde yukseltilir, acik Kâğıt zemininde dusurulur).
    """
    try:
        rgb = _hex_rgb(renk)
    except (ValueError, AttributeError):
        rgb = _hex_rgb(YEDEK_DERS_RENKLERI[yedek_sira % len(YEDEK_DERS_RENKLERI)])
    r, g, b = (c / 255.0 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    acik_zemin = _parlaklik(_hex_rgb(zemin)) > 0.4
    while True:
        r2, g2, b2 = colorsys.hls_to_rgb(h, l, s)
        hexa = "#%02X%02X%02X" % (round(r2 * 255), round(g2 * 255), round(b2 * 255))
        if kontrast_orani(hexa, zemin) >= ASGARI_KONTRAST or (l <= 0.03 if acik_zemin else l >= 0.97):
            return hexa
        l = max(0.0, l - 0.02) if acik_zemin else min(1.0, l + 0.02)


def _font(boyut, kalin=False, sayi=False):
    """sayi=True: toplamlar / sureler icin tabular (es genislikli) rakam ailesi."""
    f = QFont()
    f.setFamilies([s.strip() for s in YAZI["sayi_aile" if sayi else "aile"].split(",")])
    f.setPixelSize(boyut)
    f.setWeight(QFont.DemiBold if kalin else QFont.Normal)
    return f
