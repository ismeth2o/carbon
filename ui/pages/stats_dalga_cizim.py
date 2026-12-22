"""DalgaGrafik'in seri cizimleri (sutun, dalga, alan), odak halkasi ve ipucu (mixin)."""
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainterPath, QPen

from ui.pages.stats_tokenlar import RENKLER as R, YAZI
from ui.pages.stats_grafik_hesap import _font, fritsch_carlson_egimler, hermite_ornekle


class DalgaCizimleri:
    """DalgaGrafik karisimi: yalniz cizim yardimcilari; durum DalgaGrafik'tedir."""

    def _odak_halkasi(self, p):
        if self._klavye:
            p.setPen(QPen(QColor(R["vurgu"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 8, 8)

    def _sutunlari_ciz(self, p, a, deg):
        n = self._y["n"]
        slot = a.width() / n
        genislik = min(56.0, slot / 1.4)           # bosluk >= %40 sutun genisligi
        for i, v in enumerate(deg):
            cx = self._x(i)
            if v <= 0:                              # sifir gun: 2 px taban cizgisi
                p.setPen(Qt.NoPen)
                renk = QColor(R["vurgu"]); renk.setAlphaF(0.4)
                p.setBrush(renk)
                p.drawRect(QRectF(cx - genislik / 2, a.bottom() - 2, genislik, 2))
                continue
            ust = min(self._py(v), a.bottom() - 2)
            kutu = QRectF(cx - genislik / 2, ust, genislik, a.bottom() - ust)
            p.save()
            p.setClipRect(kutu)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(R["vurgu"]))
            p.drawRoundedRect(kutu.adjusted(0, 0, 0, 4), 4, 4)   # yalniz ust koseler yuvarlak
            p.restore()

    def _dalgayi_ciz(self, p, a, deg):
        n = self._y["n"]
        xs = [self._x(i) for i in range(n)]
        ys = [self._py(v) for v in deg]
        m = fritsch_carlson_egimler(xs, ys)
        yol = QPainterPath()
        yol.moveTo(xs[0], ys[0])
        for i in range(n - 1):
            h = xs[i + 1] - xs[i]
            yol.cubicTo(xs[i] + h / 3, ys[i] + m[i] * h / 3, xs[i + 1] - h / 3, ys[i + 1] - m[i + 1] * h / 3,
                        xs[i + 1], ys[i + 1])
        alan = QPainterPath(yol)
        alan.lineTo(xs[-1], a.bottom())
        alan.lineTo(xs[0], a.bottom())
        alan.closeSubpath()
        g = QLinearGradient(0, a.top(), 0, a.bottom())
        ust, alt = QColor(R["vurgu"]), QColor(R["vurgu"])
        ust.setAlphaF(0.28); alt.setAlphaF(0.0)
        g.setColorAt(0, ust); g.setColorAt(1, alt)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(alan)
        kalem = QPen(QColor(R["vurgu"]), 2.5)
        kalem.setCapStyle(Qt.RoundCap); kalem.setJoinStyle(Qt.RoundJoin)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        p.drawPath(yol)
        p.setPen(QPen(QColor(R["kart"]), 1.5))
        p.setBrush(QColor(R["vurgu"]))
        for x, yy in zip(xs, ys):                    # yalniz GERCEK noktalarda isaretci (r=3.5)
            p.drawEllipse(QPointF(x, yy), 3.5, 3.5)

    def _alani_ciz(self, p, a):
        y = self._y
        n = y["n"]
        xs = [self._x(i) for i in range(n)]
        katmanlar = y["katmanlar"]
        kumulatif, alt = [], [0.0] * n
        for k in katmanlar:
            alt = [alt[i] + k["saniye"][i] for i in range(n)]
            kumulatif.append(list(alt))
        sinirlar = []
        onceki = None
        for kum in kumulatif:
            sx, sy = hermite_ornekle(xs, kum, 12)
            sy = [max(0.0, v) for v in sy]
            if onceki is not None:                  # katmanlar birbirini kesmesin
                sy = [max(v, o) for v, o in zip(sy, onceki)]
            sinirlar.append((sx, sy))
            onceki = sy
        sx0 = sinirlar[0][0]
        alt_y = [0.0] * len(sx0)
        for k, (sx, sy) in zip(katmanlar, sinirlar):
            yol = QPainterPath()
            yol.moveTo(sx[0], self._py(sy[0]))
            for x, v in zip(sx[1:], sy[1:]):
                yol.lineTo(x, self._py(v))
            for x, v in zip(reversed(sx), reversed(alt_y)):
                yol.lineTo(x, self._py(v))
            yol.closeSubpath()
            renk = QColor(k["renk"])
            renk.setAlphaF(0.7 if not self._secili_ad or k["ad"] == self._secili_ad else 0.15)
            p.setPen(Qt.NoPen)
            p.setBrush(renk)
            p.drawPath(yol)
            alt_y = sy

    def _ipucu_ciz(self, p, a, i):
        ust, deger, satirlar = self.ipucu_metni(i)
        f_ust, f_deger, f_satir = _font(YAZI["yardimci"]), _font(13, True, sayi=True), _font(YAZI["yardimci"])
        genis = max(QFontMetrics(f_ust).horizontalAdvance(ust), QFontMetrics(f_deger).horizontalAdvance(deger))
        yuk = 8 + 16 + 20 + 8
        for _, ad, sure in satirlar:
            genis = max(genis, QFontMetrics(f_satir).horizontalAdvance(f"{ad}  {sure}") + 16)
            yuk += 18
        w, h = genis + 20, yuk
        v = self._model["degerler"][i]
        cx = self._x(i)
        nokta_y = self._py(v) if v > 0 else a.bottom()
        x = max(4.0, min(self.width() - w - 4.0, cx - w / 2))
        yy = nokta_y - h - 12
        if yy < 2:                                  # \u00fcstte yer yok: noktan\u0131n YANINA koy (e\u011friyi \u00f6rtme)
            x = cx + 14
            if x + w > self.width() - 4:
                x = cx - 14 - w
            x = max(4.0, x)
            yy = max(2.0, min(self.height() - h - 2.0, nokta_y - h / 2))
        p.setPen(QPen(QColor(R["murekkep"]), 1))        # Kâğıt ipucu: kâğıt zemin, murekkep kenar
        p.setBrush(QColor(R["kart"]))
        p.drawRoundedRect(QRectF(x, yy, w, h), 8, 8)
        p.setFont(f_ust); p.setPen(QColor(R["ikincil"]))
        p.drawText(QRectF(x + 10, yy + 8, w - 20, 16), Qt.AlignLeft | Qt.AlignVCenter, ust)
        p.setFont(f_deger); p.setPen(QColor(R["metin"]))
        p.drawText(QRectF(x + 10, yy + 26, w - 20, 20), Qt.AlignLeft | Qt.AlignVCenter, deger)
        ky = yy + 48
        p.setFont(f_satir)
        for renk, ad, sure in satirlar:
            p.setPen(Qt.NoPen); p.setBrush(QColor(renk))
            p.drawEllipse(QPointF(x + 14, ky + 9), 3.5, 3.5)
            p.setPen(QColor(R["metin"]))
            p.drawText(QRectF(x + 24, ky, w - 34, 18), Qt.AlignLeft | Qt.AlignVCenter, f"{ad}  {sure}")
            ky += 18
