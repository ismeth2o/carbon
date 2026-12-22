"""Gunluk Kayit Defteri ortak parcalari: palet (yalniz ui/tokens.py), ikonlar, ders zaman seridi.

Zaman seridi (salt gorunum): get_daily_work_sessions satirlarindaki "HH:MM" baslangic/bitis saatleriyle
mantiksal gunun olceginde ders renkli bloklar. Varsayilan olcek 06-24; gun basi saatinden once/24'ten sonra
oturum varsa olcek o saate kadar genisler (gun basi 04 ise en fazla 04-28).
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ui.tokens import COLORS, DURUM_ASIM, DURUM_CALISMA, DURUM_MOLA, DURUM_YAZI, RADIUS, TYPO
from ui.duz_metin import ipucu_ayarla, ipucu_metni

# Sayfanin tek renk kaynagi (tokenlar + durum renkleri). *_yazi: acik zeminde yazi tonu
PALET = dict(COLORS)
PALET.update({"calisma": DURUM_CALISMA, "mola": DURUM_MOLA, "asim": DURUM_ASIM,
              "calisma_yazi": DURUM_YAZI["calisma"], "mola_yazi": DURUM_YAZI["mola"], "asim_yazi": DURUM_YAZI["asim"]})
AILE = TYPO["family"]
R_KART = RADIUS["md"]
ICERIK_AZAMI = 1200


def ikon(kind, color, size=18, width=1.7):
    """Tek ailede cizgi ikonlar. kind: left|right|trash|check|x|search|copy|info."""
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    k = size / 18.0
    pt = lambda x, y: QPointF(x * k, y * k)
    path = QPainterPath()
    if kind == "left":
        path.moveTo(pt(11, 4)); path.lineTo(pt(6, 9)); path.lineTo(pt(11, 14))
    elif kind == "right":
        path.moveTo(pt(7, 4)); path.lineTo(pt(12, 9)); path.lineTo(pt(7, 14))
    elif kind == "check":
        path.moveTo(pt(4, 9.5)); path.lineTo(pt(7.5, 13)); path.lineTo(pt(14, 5.5))
    elif kind == "x":
        path.moveTo(pt(5, 5)); path.lineTo(pt(13, 13))
        path.moveTo(pt(13, 5)); path.lineTo(pt(5, 13))
    elif kind == "search":
        path.addEllipse(pt(8, 8), 4.5 * k, 4.5 * k)
        path.moveTo(pt(11.5, 11.5)); path.lineTo(pt(15, 15))
    elif kind == "copy":
        path.addRoundedRect(QRectF(pt(6.5, 6.5), pt(15, 15)), 2 * k, 2 * k)
        path.moveTo(pt(11.5, 6.5)); path.lineTo(pt(11.5, 4.5)); path.quadTo(pt(11.5, 3), pt(10, 3))
        path.lineTo(pt(4.5, 3)); path.quadTo(pt(3, 3), pt(3, 4.5)); path.lineTo(pt(3, 10))
        path.quadTo(pt(3, 11.5), pt(4.5, 11.5)); path.lineTo(pt(6.5, 11.5))
    elif kind == "info":
        path.addEllipse(pt(9, 9), 6.5 * k, 6.5 * k)
        path.moveTo(pt(9, 8.2)); path.lineTo(pt(9, 12.2))
        path.moveTo(pt(9, 5.8)); path.lineTo(pt(9, 5.9))
    elif kind == "trash":
        path.moveTo(pt(3.5, 5)); path.lineTo(pt(14.5, 5))
        path.moveTo(pt(7, 5)); path.lineTo(pt(7, 3.5)); path.lineTo(pt(11, 3.5)); path.lineTo(pt(11, 5))
        path.moveTo(pt(5, 5)); path.lineTo(pt(5.7, 14.5)); path.lineTo(pt(12.3, 14.5)); path.lineTo(pt(13, 5))
        path.moveTo(pt(7.8, 8)); path.lineTo(pt(7.8, 12))
        path.moveTo(pt(10.2, 8)); path.lineTo(pt(10.2, 12))
    p.drawPath(path)
    p.end()
    return QIcon(pm)


def kalin_genislik(btn, ek=26):
    """Secili hali 600 kalinlikta olan segment dugmesi kirpilmasin: kalin metin genisligine gore asgari en."""
    f = QFont(btn.font())
    f.setFamilies(TYPO["family_list"])
    f.setPixelSize(13)
    f.setWeight(QFont.DemiBold)
    btn.setMinimumWidth(QFontMetrics(f).horizontalAdvance(btn.text()) + ek)


def daire_tik(color, size=16):
    """Dolu daire + koyu tik (tamamlandi isareti)."""
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(0, 0, size, size))
    pen = QPen(QColor(PALET["dolgu_yazi"]), 1.8)   # yesil daire ustunde koyu tik (iki temada)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    k = size / 16.0
    path = QPainterPath()
    path.moveTo(4.5 * k, 8.3 * k); path.lineTo(7 * k, 10.8 * k); path.lineTo(11.5 * k, 5.6 * k)
    p.drawPath(path)
    p.end()
    return pm


# --- ders zaman seridi -----------------------------------------------------------
def _dakika(hhmm):
    try:
        h, m = str(hhmm).split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return None


def zaman_bloklari(sessions, gun_basi=4):
    """Oturumlari mantiksal gun dakikasina cevirir: [(bas_dk, bit_dk, renk, ad, metin)].
    Gun basindan onceki saatler (00:00-gun basi) ertesi takvim gunune aittir -> +24 sa."""
    sinir = gun_basi * 60
    out = []
    for s in sessions or []:
        b, e = _dakika(s.get("start_time")), _dakika(s.get("end_time"))
        if b is None or e is None:
            continue
        if b < sinir:
            b += 1440
        if e < sinir or e < b:
            e += 1440
        if e < b:
            continue
        out.append((b, e, s.get("course_color") or PALET["text_muted"], str(s.get("course_name") or ""),
                    f"{s.get('start_time')} – {s.get('end_time')}"))
    return out


def zaman_olcegi(bloklar, gun_basi=4):
    """(alt_dk, ust_dk): varsayilan 06-24; bloklar tasarsa saat basina yuvarlanarak genisler, gun disina cikmaz."""
    alt_sinir, ust_sinir = gun_basi * 60, gun_basi * 60 + 1440
    alt, ust = max(6 * 60, alt_sinir), min(24 * 60, ust_sinir)
    if alt >= ust:
        alt, ust = alt_sinir, ust_sinir
    for b, e, *_ in bloklar:
        alt = min(alt, b // 60 * 60)
        ust = max(ust, int(math.ceil(e / 60.0)) * 60)
    return max(alt, alt_sinir), min(ust, ust_sinir)


def saat_etiketi(dk):
    h = dk // 60
    return "24" if h == 24 else f"{h % 24:02d}"


class ZamanSeridi(QWidget):
    """10 px serit + 11 px saat etiketleri. Blok uzerine gelince ders ve saat ipucu."""
    SERIT = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bloklar, self.gun_basi = [], 4
        self.alt, self.ust = 6 * 60, 24 * 60
        self.setFixedHeight(2 + self.SERIT + 4 + 14)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self._ipucu_guncelle()

    def set_data(self, sessions, gun_basi=4):
        self.gun_basi = gun_basi
        self.bloklar = zaman_bloklari(sessions, gun_basi)
        self.alt, self.ust = zaman_olcegi(self.bloklar, gun_basi)
        self._ipucu_guncelle()
        self.update()

    def _ipucu_guncelle(self):
        ipucu_ayarla(self, f"{saat_etiketi(self.alt)}:00 – {saat_etiketi(self.ust)}:00")

    def etiketler(self):
        span_h = (self.ust - self.alt) // 60
        adim = 3 if span_h <= 18 else 4
        bas = int(math.ceil(self.alt / 60.0 / adim)) * adim * 60
        out = [self.alt] if bas != self.alt else []
        out += list(range(bas, self.ust + 1, adim * 60))
        if out[-1] != self.ust and self.ust - out[-1] >= 60 * adim / 2:
            out.append(self.ust)
        return out

    def _x(self, dk):
        span = max(1, self.ust - self.alt)
        return (dk - self.alt) / span * self.width()

    def blok_at(self, x):
        for b, e, _renk, ad, metin in self.bloklar:
            x0, x1 = self._x(b), self._x(e)
            if x0 - 2 <= x <= max(x1, x0 + 2) + 2:
                return ad, metin
        return None

    def mouseMoveEvent(self, e):
        pos = e.position()
        hit = self.blok_at(pos.x()) if pos.y() <= 2 + self.SERIT + 3 else None
        if hit:
            QToolTip.showText(e.globalPosition().toPoint(), ipucu_metni(f"{hit[0]} · {hit[1]}"), self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PALET["bg_selected"]))
        p.drawRoundedRect(QRectF(0, 2, w, self.SERIT), self.SERIT / 2, self.SERIT / 2)
        for b, e, renk, *_ in self.bloklar:
            x0 = self._x(b)
            bw = max(2.0, self._x(e) - x0)
            p.setBrush(QColor(renk))
            p.drawRoundedRect(QRectF(x0, 2, bw, self.SERIT), 3, 3)
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(PALET["text_muted"]))
        y = 2 + self.SERIT + 4
        fm = p.fontMetrics()
        for dk in self.etiketler():
            t = saat_etiketi(dk)
            tw = fm.horizontalAdvance(t)
            x = min(max(0.0, self._x(dk) - tw / 2), w - tw)
            p.drawText(QRectF(x, y, tw + 1, 14), Qt.AlignLeft | Qt.AlignVCenter, t)
        p.end()
