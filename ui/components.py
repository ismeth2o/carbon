"""
Ortak Bilesenler - Kâğıt (acik tema)
====================================
SectionTitle, StatRow, TextButton, PillButton, RingTimer
"""
from PySide6.QtWidgets import (
    QPushButton, QLabel, QWidget, QHBoxLayout, QVBoxLayout, QSizePolicy, QToolTip
)
from PySide6.QtCore import Qt, QRectF, QEvent, QTimer
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QPainterPath
from ui.duz_metin import ipucu_metni

from ui.tokens import (COLORS as C, FONTS as F, SPACING as S, RADIUS as R, SIZES as Z, TYPO,
                       DURUM_CALISMA, DURUM_MOLA, DURUM_ASIM, DURUM_YAZI)

# Oturum modu -> halka rengi (kirmizi yok; asim amber)
_DURUM_RENK = {
    "CALISMA": DURUM_CALISMA,
    "DURAKLAMA": C["text_secondary"],
    "MOLA": DURUM_MOLA,
    "IHTIYAC": DURUM_MOLA,
    "ASIM": DURUM_ASIM,
    "BOS": C["text_secondary"],
}
# Ayni durumlarin YAZI tonu (acik zeminde okunur koyu karsilik); halka dolgusu _DURUM_RENK'te kalir
_DURUM_YAZI_RENK = {"MOLA": DURUM_YAZI["mola"], "IHTIYAC": DURUM_YAZI["mola"], "ASIM": DURUM_YAZI["asim"]}


def make_font(px, weight=QFont.Weight.Normal, spacing=None, mono=False):
    """Aile listesi + PIKSEL boyutu + harf araligi (QSS bunlari desteklemiyor). mono: sayilar icin tabular aile."""
    f = QFont()
    f.setFamilies(TYPO["family_tabular"] if mono else F["families"])
    f.setPixelSize(px)
    f.setWeight(weight)
    if spacing is not None:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


class SectionTitle(QLabel):
    """Bolum basligi: kucuk, cumle duzeni (BUYUK HARF yok), ikincil renk."""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setFont(make_font(F["size_label"], QFont.Weight.Medium))
        self.setStyleSheet(f"color: {C['text_secondary']}; background: transparent;")


class _IpucuEtiketi(QLabel):
    """Gizli ikincil metin: yazilan metin satirin ipucuna (tooltip) tasinir (gorunur kalabalik olmaz)."""
    def __init__(self, text, satir):
        super().__init__(text)
        self._satir = satir
        self.setVisible(False)
        self.setTextFormat(Qt.PlainText)
        satir.setToolTip(ipucu_metni(text))

    def setText(self, text):
        super().setText(text)
        self._satir.setToolTip(ipucu_metni(text))


class StatRow(QWidget):
    """Durum satiri: tek satir etiket + sag deger; ikincil aciklama (hint) ipucuna tasinir."""
    def __init__(self, label, hint="", value="0", value_color=None, parent=None):
        super().__init__(parent)
        self.setFixedHeight(32)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(S["xs"])

        self.label = QLabel(label)
        self.label.setStyleSheet(f"font-size: {F['size_label']}px; color: {C['text_secondary']}; background: transparent;")
        self.hint = _IpucuEtiketi(hint, self)
        h.addWidget(self.label)
        h.addStretch()

        self.value = QLabel(value)
        self.value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(self.value)
        self._style_value(value_color)

    def _style_value(self, color=None):
        color = color or C["text_primary"]
        self.value.setStyleSheet(
            f"font-size: {F['size_body']}px; font-weight: {F['weight_medium']}; "
            f"color: {color}; background: transparent;"
        )

    def set_value(self, text, color=None):
        self.value.setText(text)
        self._style_value(color)


class TextButton(QPushButton):
    """Kucuk metin butonu (Sifirla gibi)."""
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet(f"""
            QPushButton {{ background: transparent; color: {C['text_secondary']};
                           border: none; padding: 4px 8px; font-size: {F['size_label']}px; }}
            QPushButton:hover {{ color: {C['text_primary']}; }}
        """)


class PillButton(QPushButton):
    """Yumusak koseli dikdortgen dugme (Apple tarzi; daire ya da hap DEGIL). Ad geriye uyum icin korunur.
    variant: primary (tek mavi eylem) | ghost / default (sade gri dolgu) | danger (yalniz gercek hata/silme)."""
    def __init__(self, text, variant="default", parent=None):
        super().__init__(text, parent)
        self.variant = variant
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(Z["button_height"])
        self.setMinimumWidth(Z["button_min_w"])
        self._apply_style()

    def set_variant(self, variant):
        if variant != self.variant:
            self.variant = variant
            self._apply_style()

    def _apply_style(self):
        r = R["btn"]
        fw = F["weight_medium"]
        if self.variant == "primary":
            bg, fg, fw = C["accent_btn"], C["accent_text"], F["weight_semibold"]
            hover, pressed = C["accent_btn_hover"], C["accent_btn_pressed"]
        elif self.variant == "danger":
            bg, fg = C["fill"], C["danger"]
            hover, pressed = C["fill_hover"], C["fill_pressed"]
        else:                                   # ghost / default: kâğıt zemin, murekkep kenar
            bg, fg = C["fill"], C["text_primary"]
            hover, pressed = C["fill_hover"], C["fill_pressed"]
        kenar = {"primary": C["accent_btn"], "danger": C["danger"]}.get(self.variant, C["ink"])
        alt = C["accent_golge"] if self.variant == "primary" else kenar     # birincil: sert golge alt kenari
        odak = C["ink"] if self.variant == "primary" else C["focus"]
        self.setStyleSheet(f"""
            QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {kenar}; border-bottom: 2px solid {alt};
                           border-radius: {r}px; padding: 0 16px;
                           font-size: {F['size_label']}px; font-weight: {fw}; }}
            QPushButton:hover {{ background: {hover}; }}
            QPushButton:pressed {{ background: {pressed}; }}
            QPushButton:focus {{ border: 1px solid {odak}; border-bottom: 2px solid {odak}; }}
            QPushButton:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']};
                                    border: 1px solid {C['border_strong']}; }}
        """)


class SayacDugmesi(PillButton):
    """Sayac dugmesi: kullanicinin ilk projesindeki gorunum, minimal tokenlarla.
    40 px hap (yaricap = yukseklik/2), 14 px yazi, yatay dolgu 24. primary = mavi dolgu (ekranda tek);
    ghost/default = dolgusuz, hover'da yumusak gri zemin; danger = dolgusuz, kirmizi metin (yalniz Durdur).
    Pasifken dolgusuz soluk metin: kullanilamayan eylem goze batmaz."""
    def __init__(self, text, variant="default", parent=None):
        super().__init__(text, variant, parent)
        self.setFixedHeight(Z["sayac_dugme_h"])
        self.setMinimumWidth(Z["sayac_dugme_min_w"])

    def _apply_style(self):
        r = R["sayac"]
        fw = F["weight_medium"]
        pasif_bg = "transparent"
        kenar = C["ink"]
        if self.variant == "primary":
            bg, fg, fw = C["accent_btn"], C["accent_text"], F["weight_semibold"]
            hover, pressed = C["accent_btn_hover"], C["accent_btn_pressed"]
            pasif_bg = C["disabled_bg"]
            kenar = C["accent_btn"]
        elif self.variant == "danger":
            bg, fg = C["fill"], C["danger"]
            hover, pressed = C["fill_hover"], C["fill_pressed"]
            kenar = C["danger"]
        else:                                   # ghost / default: kâğıt zemin, murekkep kenar
            bg, fg = C["fill"], C["text_primary"]
            hover, pressed = C["fill_hover"], C["fill_pressed"]
        alt = C["accent_golge"] if self.variant == "primary" else kenar
        odak = C["ink"] if self.variant == "primary" else C["focus"]
        self.setStyleSheet(f"""
            QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {kenar}; border-bottom: 2px solid {alt};
                           border-radius: {r}px; padding: 0 24px;
                           font-size: {F['size_body']}px; font-weight: {fw}; }}
            QPushButton:hover {{ background: {hover}; }}
            QPushButton:pressed {{ background: {pressed}; }}
            QPushButton:focus {{ border: 1px solid {odak}; border-bottom: 2px solid {odak}; }}
            QPushButton:disabled {{ background: {pasif_bg}; color: {C['disabled_text']}; border: 1px solid {C['border']}; }}
        """)


class RingTimer(QWidget):
    """Dairesel sayac: ince halka, ortada ust etiket / buyuk sure / alt yazi."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(Z["timer_ring"], Z["timer_ring"])
        self.progress = 0
        self.time_text = "00:00"
        self.subtitle = "Başlamaya hazır"
        self._font_time = make_font(F["size_timer"], QFont.Weight.Light, -1, mono=True)
        try:                                    # tabular rakam: sayac sallanmasin (Qt >= 6.7)
            self._font_time.setFeature("tnum", 1)
        except Exception:
            pass
        self._font_sub = make_font(F["size_label"])
        self.durum = "BOS"
        self.ders_rengi = None
        self.kalkan = None                      # eklenti (site engeli): None | "acik" | "sorun"
        self.kalkan_ipucu = ""
        self._kalkan_rect = None
        self.gecici_metin = None                # goster_gecici: alt yazi yerine kisa bildirim
        self._gecici_zaman = None

    def set_kalkan(self, durum, ipucu=""):
        """Alt yazinin yaninda kucuk kalkan (yalniz oturum surerken cizilir). durum: None | "acik" | "sorun"."""
        durum = durum if durum in ("acik", "sorun") else None
        if (durum, ipucu) != (self.kalkan, self.kalkan_ipucu):
            self.kalkan, self.kalkan_ipucu = durum, ipucu or ""
            self.update()

    def goster_gecici(self, metin, ms=4000):
        """Alt yazi yerine metin ms boyunca gosterilir; yeni bildirim oncekinin yerine gecer, sure bastan baslar."""
        if self._gecici_zaman is None:
            self._gecici_zaman = QTimer(self)
            self._gecici_zaman.setSingleShot(True)
            self._gecici_zaman.timeout.connect(self._gecici_bitti)
        self.gecici_metin = metin
        self._gecici_zaman.start(int(ms))
        self.update()

    def _gecici_bitti(self):
        self.gecici_metin = None
        self.update()

    def event(self, e):
        r = self._kalkan_rect
        if e.type() == QEvent.ToolTip and r is not None and self.kalkan_ipucu:   # kalkan yoksa olay normal islenir
            if r.adjusted(-4, -4, 4, 4).contains(e.position() if hasattr(e, "position") else e.pos()):
                QToolTip.showText(e.globalPos(), self.kalkan_ipucu, self)
                return True
            if not self.toolTip():
                QToolTip.hideText()
                e.ignore()
                return True
        return super().event(e)

    @staticmethod
    def kalkan_ciz(p, x, y, boyut, renk):
        """16 birimlik kalkan yolu (spec-II 0) boyut/16 olcekle; kalem 1.4 birim, yuvarlak birlesim."""
        k = boyut / 16.0
        yol = QPainterPath()
        yol.moveTo(x + 8 * k, y + 1.8 * k)
        yol.lineTo(x + 13 * k, y + 3.6 * k)
        yol.lineTo(x + 13 * k, y + 7.6 * k)
        yol.cubicTo(x + 13 * k, y + 10.7 * k, x + 10.9 * k, y + 13.1 * k, x + 8 * k, y + 14.2 * k)
        yol.cubicTo(x + 5.1 * k, y + 13.1 * k, x + 3 * k, y + 10.7 * k, x + 3 * k, y + 7.6 * k)
        yol.lineTo(x + 3 * k, y + 3.6 * k)
        yol.closeSubpath()
        kalem = QPen(QColor(renk))
        kalem.setWidthF(1.4 * k)
        kalem.setJoinStyle(Qt.RoundJoin)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(kalem)
        p.setBrush(Qt.NoBrush)
        p.drawPath(yol)
        p.restore()

    def set_durum(self, mod):
        """mod: BOS | CALISMA | DURAKLAMA | MOLA | IHTIYAC | ASIM -> halka rengi."""
        if mod != self.durum:
            self.durum = mod
            self.update()

    def set_ders_rengi(self, renk):
        renk = renk if (isinstance(renk, str) and QColor(renk).isValid()) else None
        if renk != self.ders_rengi:
            self.ders_rengi = renk
            self.update()

    def durum_rengi(self):
        return _DURUM_RENK.get(self.durum, C["text_secondary"])

    def durum_yazi_rengi(self):
        """Alt yazi rengi: durum renginin acik zeminde okunur koyu tonu."""
        return _DURUM_YAZI_RENK.get(self.durum, C["text_secondary"])

    SERIT_MIN_ACIKLIK = 0.45                    # HSL L: cok koyu ders renkleri koyu zeminde de gorunsun
    SERIT_BOS_OPAKLIK = 0.35                    # bosta serit soluk (hata/uyari gibi algilanmasin)

    def serit_rengi(self):
        """Dis serit rengi (QColor) ya da None: ders rengi, acikligi en az %45; bosta %35 opaklik."""
        if not self.ders_rengi:
            return None
        c = QColor(self.ders_rengi)
        h, s, l, a = c.getHslF()
        if l < self.SERIT_MIN_ACIKLIK:
            c = QColor.fromHslF(max(0.0, h), s, self.SERIT_MIN_ACIKLIK, a)
        if self.durum == "BOS":
            c.setAlphaF(self.SERIT_BOS_OPAKLIK)
        return c

    def set_progress(self, val):
        val = max(0, min(100, val))
        if val != self.progress:
            self.progress = val
            self.update()

    def set_time(self, text):
        if text != self.time_text:
            self.time_text = text
            self.update()

    def set_subtitle(self, text):
        if text != self.subtitle:
            self.subtitle = text
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pw = Z["timer_ring_width"]
        m = pw / 2 + 2
        rect = QRectF(m, m, w - 2 * m, h - 2 * m)

        serit = self.serit_rengi()
        if serit is not None:                   # ders rengi: halkanin disinda ince serit
            sp = QPen(serit)
            sp.setWidth(2)
            p.setPen(sp)
            p.drawEllipse(QRectF(1, 1, w - 2, h - 2))

        iz = QColor(C["iz"])                  # iz: masa zemininde de seçilir
        if self.progress == 0 and self.durum in ("CALISMA", "MOLA", "IHTIYAC", "ASIM"):
            iz = QColor(self.durum_rengi())     # ilerleme yokken bile durum rengi gorunsun
            iz.setAlpha(110)
        pen = QPen(iz)
        pen.setWidth(pw)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 0, 360 * 16)

        if self.progress > 0:
            pen = QPen(QColor(self.durum_rengi()))
            pen.setWidth(pw)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, -int(self.progress * 360 * 16 / 100))

        p.setFont(self._font_time)
        th = p.fontMetrics().height()
        top = (h - th) / 2
        p.setPen(QColor(C["text_primary"]))
        p.drawText(QRectF(0, top, w, th), Qt.AlignCenter, self.time_text)

        p.setFont(self._font_sub)              # yalniz durum satiri: odak sayacta
        p.setPen(QColor(C["text_secondary"]))
        if self.durum in ("MOLA", "IHTIYAC", "ASIM"):
            p.setPen(QColor(self.durum_yazi_rengi()))
        alt = QRectF(24, top + th + 6, w - 48, 20)
        self._kalkan_rect = None
        if self.gecici_metin:                   # kisa bildirim: kalkan bu surede cizilmez
            p.setPen(QColor(C["text_primary"]))
            p.drawText(alt, Qt.AlignCenter, self.gecici_metin)
        elif self.kalkan and self.durum != "BOS":
            ks, ara = 12, 6                     # kalkan 12 px, metinle arasi 6 px; ikisi birlikte ortali
            fm = p.fontMetrics()
            metin = fm.elidedText(self.subtitle, Qt.ElideRight, int(alt.width() - ks - ara))
            tw = fm.horizontalAdvance(metin)
            x0 = alt.center().x() - (tw + ara + ks) / 2
            p.drawText(QRectF(x0, alt.top(), tw + 1, alt.height()), Qt.AlignLeft | Qt.AlignVCenter, metin)
            self._kalkan_rect = QRectF(x0 + tw + ara, alt.center().y() - ks / 2, ks, ks)
            renk = DURUM_YAZI["asim"] if self.kalkan == "sorun" else C["text_secondary"]
            self.kalkan_ciz(p, self._kalkan_rect.x(), self._kalkan_rect.y(), ks, renk)
        else:
            p.drawText(alt, Qt.AlignCenter, self.subtitle)
