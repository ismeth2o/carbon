"""Haftam sayfasinin sabitleri, bicim yardimcilari ve cizim bilesenleri (simge, lejant, cubuklar)."""
from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ui.tokens import COLORS as C, DURUM_CALISMA, TYPO
from ui.duz_metin import ipucu_ayarla


GUN_KISA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
AY_UZUN = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
           "Aralık"]
TREND_METNI = {"yukari": "yükseliyor", "duz": "dengeli", "asagi": "biraz düştü"}
# Olculer (spec §0): sayfa kenari 24 ust / 32 yan, kartlar arasi 12, kart ic bosluk 16, icerik en fazla 1200 px
KENAR_UST, KENAR_YAN, ARALIK, IC_BOSLUK, ICERIK_AZAMI = 24, 32, 12, 16, 1200
GENIS, ORTA = 900, 560                       # metrik: >=900 dort sutun, 560-900 iki, alti tek; alt kartlar <900 alt alta


def _renk(metin, varsayilan=DURUM_CALISMA):
    c = QColor(str(metin or ""))
    return c.name() if c.isValid() else varsayilan


def _font(boyut, kalin=False, tabular=False):
    f = QFont()
    f.setFamilies(TYPO["family_list"])
    f.setPixelSize(boyut)
    f.setWeight(QFont.DemiBold if kalin else QFont.Normal)
    if tabular:
        try:
            f.setFeature(QFont.Tag("tnum"), 1)          # sabit genislikte rakam (Qt 6.7+)
        except Exception:
            pass
    return f


def _tarih_araligi(gunler):
    """'30 Kasım – 6 Aralık' (ilk ve son mantiksal gun)."""
    if not gunler:
        return ""
    try:
        a, b = date.fromisoformat(gunler[0]["tarih"]), date.fromisoformat(gunler[-1]["tarih"])
    except (KeyError, TypeError, ValueError):
        return ""
    return f"{a.day} {AY_UZUN[a.month - 1]} – {b.day} {AY_UZUN[b.month - 1]}"


# ----------------------------------------------------------------------------- kucuk cizimler
class _Simge(QWidget):
    """Kucuk cizilen simge: 'tik_daire', 'tik', 'bilgi' ya da 'nokta' (renk degistirilebilir)."""

    def __init__(self, tur, boyut=16, renk=None, ipucu="", parent=None):
        super().__init__(parent)
        self.tur, self.renk = tur, renk or C["text_secondary"]
        self.setFixedSize(boyut, boyut)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if ipucu:
            ipucu_ayarla(self, ipucu)

    def renk_ayarla(self, renk):
        self.renk = renk
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        renk = QColor(self.renk)
        if self.tur == "nokta":
            p.setPen(Qt.NoPen)
            p.setBrush(renk)
            p.drawEllipse(QRectF(self.rect()))
        else:
            kalem = QPen(renk, 1.6 if self.tur != "tik" else 2.0)
            kalem.setCapStyle(Qt.RoundCap)
            kalem.setJoinStyle(Qt.RoundJoin)
            p.setPen(kalem)
            p.setBrush(Qt.NoBrush)
            if self.tur in ("tik_daire", "bilgi"):
                p.drawEllipse(r)
            w, h = r.width(), r.height()
            if self.tur in ("tik_daire", "tik"):
                k = 0.0 if self.tur == "tik" else 0.18
                yol = QPainterPath(QPointF(r.left() + w * (0.18 + k * 0.5), r.top() + h * 0.52))
                yol.lineTo(QPointF(r.left() + w * 0.42, r.top() + h * (0.76 - k * 0.3)))
                yol.lineTo(QPointF(r.left() + w * (0.84 - k * 0.5), r.top() + h * (0.26 + k * 0.4)))
                p.drawPath(yol)
            elif self.tur == "bilgi":
                cx = r.center().x()
                p.drawLine(QPointF(cx, r.top() + h * 0.46), QPointF(cx, r.top() + h * 0.74))
                p.setPen(Qt.NoPen)
                p.setBrush(renk)
                p.drawEllipse(QPointF(cx, r.top() + h * 0.28), 1.1, 1.1)
        p.end()


class _Lejant(QWidget):
    """'■ Net çalışma   ┄ Hedef' (12 px, ikincil renk)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(18)
        self._font = _font(12)
        fm = QFontMetrics(self._font)
        self._g1 = fm.horizontalAdvance("Net çalışma")
        self._g2 = fm.horizontalAdvance("Hedef")
        self.setFixedWidth(10 + 6 + self._g1 + 16 + 14 + 6 + self._g2 + 2)
        self.setAccessibleName("Lejant: yeşil çubuk net çalışma, kesik çizgi hedef")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self._font)
        orta = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(DURUM_CALISMA))
        p.drawRoundedRect(QRectF(0, orta - 5, 10, 10), 3, 3)
        p.setPen(QColor(C["text_secondary"]))
        x = 16
        p.drawText(QRectF(x, 0, self._g1 + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "Net çalışma")
        x += self._g1 + 16
        kalem = QPen(QColor(C["text_secondary"]), 2)
        kalem.setDashPattern([2, 1.5])
        p.setPen(kalem)
        p.drawLine(QPointF(x, orta), QPointF(x + 14, orta))
        x += 20
        p.setPen(QColor(C["text_secondary"]))
        p.drawText(QRectF(x, 0, self._g2 + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "Hedef")
        p.end()


class GunCubuklari(QWidget):
    """7 gunluk net sure cubuk grafigi: ders izgarasi, yesil cubuk, kesik hedef cizgisi; altta gun ve dakika."""

    YUKSEKLIK = 172
    TABAN = 128          # cizim tabani (y); ust cizgi 8
    UST = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.gunler = []
        self.bugun = None
        self.setFixedHeight(self.YUKSEKLIK)
        self.setMinimumWidth(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Son 7 günün çalışma süreleri")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def ayarla(self, gunler, bugun=None):
        self.gunler = list(gunler or [])
        self.bugun = bugun
        ipucu_ayarla(self, "\n".join(f"{g['tarih']}: {g['net_dk']} dk (hedef {g['hedef_dk']} dk)" for g in self.gunler))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        ust, taban = self.UST, self.TABAN
        h = taban - ust
        # Izgara: taban duz, %50 ve %100 kesik (2-4)
        for oran, kesik in ((0.0, False), (0.5, True), (1.0, True)):
            kalem = QPen(QColor(C["border"]), 1)
            if kesik:
                kalem.setDashPattern([2, 4])
            p.setPen(kalem)
            y = taban - h * oran + 0.5
            p.drawLine(QPointF(0, y), QPointF(w, y))
        n = len(self.gunler)
        veri_var = any(g.get("net_dk", 0) > 0 for g in self.gunler)
        if n:
            zirve = max([1] + [max(g["net_dk"], g["hedef_dk"]) for g in self.gunler])
            slot = w / n
            gen = min(36.0, slot * 0.55)
            for i, g in enumerate(self.gunler):
                orta = i * slot + slot / 2
                x = orta - gen / 2
                yuk = h * g["net_dk"] / zirve
                if yuk > 0:
                    yuk = max(yuk, 3.0)
                    rr = min(6.0, gen / 2, yuk)
                    yol = QPainterPath(QPointF(x, taban))           # yalniz ust koseler yuvarlak
                    yol.lineTo(x, taban - yuk + rr)
                    yol.quadTo(x, taban - yuk, x + rr, taban - yuk)
                    yol.lineTo(x + gen - rr, taban - yuk)
                    yol.quadTo(x + gen, taban - yuk, x + gen, taban - yuk + rr)
                    yol.lineTo(x + gen, taban)
                    yol.closeSubpath()
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(DURUM_CALISMA))
                    p.drawPath(yol)
                if g["hedef_dk"] > 0:
                    y = taban - h * g["hedef_dk"] / zirve
                    kalem = QPen(QColor(C["text_secondary"]), 2)
                    kalem.setDashPattern([2, 1.5])                  # 4-3 px (kalem genisligi katinda)
                    kalem.setCapStyle(Qt.FlatCap)
                    p.setPen(kalem)
                    p.drawLine(QPointF(x - 6, y), QPointF(x + gen + 6, y))
                try:
                    gun = date.fromisoformat(g["tarih"])
                    bugun_mu = self.bugun is not None and g["tarih"] == self.bugun
                    ad = "Bugün" if bugun_mu else GUN_KISA[gun.weekday()]
                except (KeyError, TypeError, ValueError):
                    bugun_mu, ad = False, ""
                p.setFont(_font(12, kalin=bugun_mu))
                p.setPen(QColor(C["text_primary"] if bugun_mu else C["text_secondary"]))
                p.drawText(QRectF(i * slot, taban + 6, slot, 17), Qt.AlignHCenter | Qt.AlignVCenter, ad)
                p.setFont(_font(12, tabular=True))
                p.setPen(QColor(C["text_secondary"] if g["net_dk"] > 0 else C["text_muted"]))
                p.drawText(QRectF(i * slot, taban + 23, slot, 17), Qt.AlignHCenter | Qt.AlignVCenter,
                           f"{g['net_dk']} dk")
        if not veri_var:
            p.setFont(_font(13))
            p.setPen(QColor(C["text_secondary"]))
            p.drawText(QRectF(0, ust, w, h), Qt.AlignCenter, "Henüz veri yok")
        p.end()


class PayCubugu(QWidget):
    """Tek ince cubuk: dolgu = gerceklesen pay (ders rengi), dikey isaret = plan payi. Oranlar 0..1, olcege gore."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plan = 0.0
        self.gercek = 0.0
        self.olcek = 1.0
        self.renk = DURUM_CALISMA
        self.setFixedHeight(14)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def ayarla(self, plan, gercek, renk, olcek=1.0):
        self.plan, self.gercek, self.renk = max(0.0, plan), max(0.0, gercek), _renk(renk)
        self.olcek = max(0.01, min(1.0, float(olcek or 1.0)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, orta = self.width(), self.height() / 2
        p.setBrush(QColor(C["bg_selected"]))
        p.drawRoundedRect(QRectF(0, orta - 3, w, 6), 3, 3)
        if self.gercek > 0:
            p.setBrush(QColor(self.renk))
            p.drawRoundedRect(QRectF(0, orta - 3, max(4.0, w * min(1.0, self.gercek / self.olcek)), 6), 3, 3)
        if self.plan > 0:
            x = min(w - 2.0, w * min(1.0, self.plan / self.olcek))
            p.setBrush(QColor(C["text_primary"]))
            p.drawRoundedRect(QRectF(x - 1, 0, 2, self.height()), 1, 1)
        p.end()
