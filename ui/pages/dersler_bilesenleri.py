"""Dersler sayfasinin kucuk bilesenleri (spec-dersler-program.md §1, D1-D3).

Stil tokenlari ui/tokens.py'den okunur; ortak dosyalara (theme.py, components.py) dokunulmaz, stil objectName ile verilir.
"""
from datetime import timedelta

from PySide6.QtCore import QByteArray, QEvent, QLocale, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QAbstractButton, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from ui.pages.stats_grafik import ders_rengi_goster
from ui.tokens import COLORS as C, RADIUS, TYPO
from core.sure_bicimi import sure_dk
from ui.duz_metin import ipucu_ayarla

AILE = TYPO["family"]
TR = QLocale(QLocale.Turkish, QLocale.Turkey)

# Varsayilan ders ayarlari (eski formla ayni)
VARSAYILAN = {"work": 60, "break": 10, "penalty": 2.0, "reward": 1.0}
HIZLI_ADLAR = ["Matematik", "Fizik", "Kimya", "Biyoloji", "Türkçe", "Tarih"]
CEZA_IPUCU = "İzinsiz moladaki süre bu katsayıyla düşülür"
ODUL_IPUCU = "Hedefi aşınca kazanılan mola bu katsayıyla çarpılır"

# 16 x 16 cizgi simgeler (final-dersler-program.html <symbol>)
_SVG = {
    "arti": '<path d="M8 3v10M3 8h10"/>',
    "kalem": '<path d="M10.5 2.8 13.2 5.5 6 12.7l-3.3.6.6-3.3z"/><path d="M9.2 4.1l2.7 2.7"/>',
    "cop": '<path d="M2.5 4h11M6 4V2.5h4V4M4 4l.7 9.5h6.6L12 4"/>',
    "asagi": '<path d="M4 6.5 8 10.5 12 6.5"/>',
    "yukari": '<path d="M4 9.5 8 5.5 12 9.5"/>',
    "ders": '<path d="M8 4.2C6.6 3 4.6 2.6 2.5 2.8v9.6c2.1-.2 4.1.2 5.5 1.4 1.4-1.2 3.4-1.6 5.5-1.4V2.8C11.4 2.6 '
            '9.4 3 8 4.2zM8 4.2v9.6"/>',
}


# ----------------------------------------------------------------------------- saf yardimcilar
def dk_yaz(dk):
    """Dakika -> '2 sa 15 dk' / '45 dk' / '1 sa'; 0 -> '0 dk' (core/sure_bicimi)."""
    return sure_dk(dk, yuvarla=True)


def katsayi_yaz(x, isaret=True):
    """2.0 -> '×2', 1.5 -> '×1,5' (virgul, '.0' duser)."""
    x = round(float(x or 0), 2)
    metin = (f"{x:.2f}".rstrip("0").rstrip(".")).replace(".", ",")
    return ("×" if isaret else "") + metin


def pazartesi(gun):
    return gun - timedelta(days=gun.weekday())


def haftalik_ozet(dersler, kirilim):
    """dersler: list_active sirasi; kirilim: get_subject_breakdown sonucu.
    Doner: {cid: dakika} (yalniz etkin dersler) ve toplam dakika."""
    sure = {d["id"]: 0 for d in dersler}
    for b in kirilim or []:
        cid = b.get("course_id")
        if cid in sure:
            sure[cid] += int(b.get("total_seconds") or 0) // 60
    return sure, sum(sure.values())


def yuzdeler(degerler):
    """Toplami 100 olan tam sayi yuzdeler (en buyuk kalan yontemi)."""
    toplam = sum(degerler)
    if toplam <= 0:
        return [0] * len(degerler)
    ham = [v * 100.0 / toplam for v in degerler]
    taban = [int(h) for h in ham]
    eksik = 100 - sum(taban)
    for i in sorted(range(len(ham)), key=lambda i: ham[i] - taban[i], reverse=True)[:eksik]:
        taban[i] += 1
    return taban


def goster_rengi(renk, sira=0, zemin=None):
    return ders_rengi_goster(renk, zemin or C["bg_sidebar"], sira)


def simge(ad, renk, boyut=16):
    from PySide6.QtSvg import QSvgRenderer
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="%s" '
           'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (renk, _SVG[ad]))
    ekran = QGuiApplication.primaryScreen()
    oran = max(1.0, ekran.devicePixelRatio() if ekran is not None else 1.0)
    pm = QPixmap(int(boyut * oran), int(boyut * oran))
    pm.setDevicePixelRatio(oran)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p)
    p.end()
    return pm


def simge_ikon(ad, renk=None, hover=None):
    ikon = QIcon()
    ikon.addPixmap(simge(ad, renk or C["text_secondary"]), QIcon.Normal)
    ikon.addPixmap(simge(ad, hover or renk or C["text_primary"]), QIcon.Active)
    ikon.addPixmap(simge(ad, C["disabled_text"]), QIcon.Disabled)
    return ikon


def dugme_qss():
    """Ayarlar finaliyle ayni dugme dili (spec §0). Sayfa ve pencere ayni kurallari kullanir."""
    return f"""
QPushButton#dDugme, QPushButton#dBirincil, QPushButton#dMetin, QPushButton#dTehlike, QPushButton#dCip,
QPushButton#dIkon {{
    font-family: {AILE}; font-size: 13px; font-weight: 600; border: 1px solid {C['ink']}; border-radius: {RADIUS['btn']}px;
    min-height: 32px; max-height: 32px; padding: 0 14px; color: {C['text_primary']}; background: {C['fill']};
}}
QPushButton#dDugme:hover, QPushButton#dCip:hover {{ background: {C['fill_hover']}; }}
QPushButton#dDugme:pressed, QPushButton#dCip:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#dBirincil {{ background: {C['accent_btn']}; color: {C['accent_text']}; border-color: {C['accent_btn']};
    border-bottom: 2px solid {C['accent_golge']}; }}
QPushButton#dBirincil:hover {{ background: {C['accent_btn_hover']}; }}
QPushButton#dBirincil:pressed {{ background: {C['accent_btn_pressed']}; }}
QPushButton#dBirincil:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#dDugme:disabled, QPushButton#dCip:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
QPushButton#dMetin, QPushButton#dTehlike {{ background: transparent; color: {C['accent_yazi']}; padding: 0 8px; border: none; }}
QPushButton#dMetin:hover, QPushButton#dTehlike:hover {{ background: {C['fill_hover']}; color: {C['text_primary']}; }}
QPushButton#dTehlike, QPushButton#dTehlike:hover {{ color: {C['danger']}; }}
QPushButton#dCip {{ min-height: 28px; max-height: 28px; border-radius: 14px; font-size: 12px;
    padding: 0 12px; border-color: {C['text_secondary']}; }}
QPushButton#dIkon {{ min-height: 28px; max-height: 28px; min-width: 28px; max-width: 28px; padding: 0;
    border-radius: {RADIUS['btn_sm']}px; background: transparent; border: none; }}
QPushButton#dIkon:hover {{ background: {C['fill_hover']}; }}
QPushButton#dDugme:focus, QPushButton#dBirincil:focus, QPushButton#dMetin:focus, QPushButton#dTehlike:focus,
QPushButton#dCip:focus, QPushButton#dIkon:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#dBirincil:focus {{ border: 1px solid {C['ink']}; border-bottom: 2px solid {C['ink']}; }}
"""


def dugme(metin, tur="dDugme", ikon=None, ipucu=None):
    b = QPushButton(metin)
    b.setObjectName(tur)
    b.setCursor(Qt.PointingHandCursor)
    if ikon:
        renk = C["accent_text"] if tur == "dBirincil" else C["text_primary"]
        b.setIcon(simge_ikon(ikon, renk, renk))
        b.setIconSize(QSize(14, 14))
    if ipucu:
        ipucu_ayarla(b, ipucu)
    b.setAccessibleName(ipucu or metin)
    return b


def etiket(metin, ad):
    l = QLabel(metin)
    l.setTextFormat(Qt.PlainText)        # ders adlari HTML olarak yorumlanmaz
    l.setObjectName(ad)
    return l


# ----------------------------------------------------------------------------- cizim bilesenleri
class Nokta(QWidget):
    """Ders rengi noktasi / karesi (yalniz gosterim)."""

    def __init__(self, renk, boyut=8, yaricap=None, parent=None):
        super().__init__(parent)
        self.renk = renk
        self.yaricap = boyut / 2 if yaricap is None else yaricap
        self.setFixedSize(boyut, boyut)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.renk))
        p.drawRoundedRect(QRectF(self.rect()), self.yaricap, self.yaricap)


class RenkKaresi(QAbstractButton):
    """Satirdaki 14 x 14 r4 renk karesi; tiklayinca renk degistirilir (hover/odakta ince halka)."""

    def __init__(self, renk, parent=None):
        super().__init__(parent)
        self.renk = renk
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Rengi değiştir")
        self.setAccessibleName("Rengi değiştir")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.hasFocus():
            p.setPen(QColor(C["focus"] if self.hasFocus() else C["text_secondary"]))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1.5, 1.5, 19, 19), 6, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.renk))
        p.drawRoundedRect(QRectF(4, 4, 14, 14), 4, 4)


class MiniCubuk(QWidget):
    """6 px ilerleme cubugu: iz bg_selected, dolgu ders rengi."""

    def __init__(self, renk, oran, parent=None):
        super().__init__(parent)
        self.renk = renk
        self.oran = max(0.0, min(1.0, float(oran or 0)))
        self.setFixedHeight(6)
        self.setMinimumWidth(40)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = QRectF(self.rect())
        p.setBrush(QColor(C["bg_selected"]))
        p.drawRoundedRect(r, 3, 3)
        if self.oran > 0:
            g = max(6.0, r.width() * self.oran)
            p.setBrush(QColor(self.renk))
            p.drawRoundedRect(QRectF(0, 0, g, r.height()), 3, 3)


class PayCubugu(QWidget):
    """10 px yigilmis cubuk (r5, dilimler arasi 2 px)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.dilimler = []          # [(renk, deger)]
        self.setFixedHeight(10)

    def ayarla(self, dilimler):
        self.dilimler = [(r, v) for r, v in dilimler if v > 0]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = QRectF(self.rect())
        yol = QPainterPath()
        yol.addRoundedRect(r, 5, 5)
        p.setClipPath(yol)
        toplam = sum(v for _, v in self.dilimler)
        if toplam <= 0:
            p.fillRect(r, QColor(C["bg_selected"]))
            return
        bosluk = 2.0
        kullanilir = r.width() - bosluk * (len(self.dilimler) - 1)
        x = 0.0
        for renk, v in self.dilimler:
            g = kullanilir * v / toplam
            p.fillRect(QRectF(x, 0, g, r.height()), QColor(renk))
            x += g + bosluk


class SimgeKutusu(QWidget):
    """48 x 48 r12 bg_selected kutuda 24 px simge (bos hal)."""

    def __init__(self, ad, parent=None):
        super().__init__(parent)
        self.pm = simge(ad, C["text_primary"], 24)
        self.setFixedSize(48, 48)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["bg_selected"]))
        p.drawRoundedRect(QRectF(self.rect()), RADIUS["lg"], RADIUS["lg"])
        p.drawPixmap(12, 12, self.pm)


# ----------------------------------------------------------------------------- ders ekleme / duzenleme penceresi
class KatsayiKutusu(QDoubleSpinBox):
    """'×1,5' bicimli katsayi girdisi (virgul; '.0' duser)."""

    def __init__(self, alt, ust, adim=0.5):
        super().__init__()
        self.setLocale(TR)
        self.setDecimals(2)
        self.setRange(alt, ust)
        self.setSingleStep(adim)

    def textFromValue(self, v):
        return katsayi_yaz(v)

    def valueFromText(self, metin):
        t = metin.replace("×", "").replace("x", "").replace(",", ".").strip()
        try:
            return float(t)
        except ValueError:
            return self.value()

    def validate(self, metin, konum):
        from PySide6.QtGui import QValidator
        t = metin.replace("×", "").replace(",", ".").strip()
        if t in ("", "."):
            return QValidator.Intermediate, metin, konum
        try:
            float(t)
        except ValueError:
            return QValidator.Invalid, metin, konum
        return QValidator.Acceptable, metin, konum


class SayiAlani(QFrame):
    """32 px sayi girdisi: bg_input r8 kutu, solda deger, sagda 24 x 24 azalt/artir (spec §0 girdi/spinbox)."""

    def __init__(self, spin):
        super().__init__()
        self.setObjectName("dpSayi")
        self.setFixedHeight(32)
        self.spin = spin
        # NoButtons + uygulama temasi ic girdiyi 1 px'e dusuruyor; yerlesik oklar QSS ile 0 genislige indirilir
        spin.setFrame(False)
        spin.setFixedHeight(30)
        spin.installEventFilter(self)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 4, 0)
        h.setSpacing(0)
        h.addWidget(spin, 1)
        for ad, yon, ipucu in (("asagi", -1, "Azalt"), ("yukari", 1, "Artır")):
            b = QPushButton()
            b.setObjectName("dpOk")
            b.setFixedSize(24, 24)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(simge_ikon(ad, C["text_secondary"], C["text_primary"]))
            b.setIconSize(QSize(12, 12))
            ipucu_ayarla(b, ipucu)
            b.setAutoRepeat(True)
            b.clicked.connect(lambda _=False, y=yon: spin.stepBy(y))
            h.addWidget(b)

    def eventFilter(self, nesne, olay):
        if olay.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.setProperty("odak", olay.type() == QEvent.FocusIn)
            self.style().unpolish(self)
            self.style().polish(self)
        return False


class RenkOrnegi(QAbstractButton):
    """24 x 24 r6 renk ornegi; secili: 2 px bosluk + 2 px text_primary halka."""

    def __init__(self, renk, parent=None):
        super().__init__(parent)
        self.renk = renk
        self.setCheckable(True)
        self.setAutoExclusive(False)
        self.setFixedSize(32, 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"Renk {renk}")
        ipucu_ayarla(self, renk)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isChecked() or self.hasFocus():
            p.setPen(QColor(C["text_primary"] if self.isChecked() else C["focus"]))
            p.setBrush(Qt.NoBrush)
            kalem = p.pen()
            kalem.setWidthF(2.0 if self.isChecked() else 1.0)
            p.setPen(kalem)
            p.drawRoundedRect(QRectF(1, 1, 30, 30), 9, 9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.renk))
        p.drawRoundedRect(QRectF(4, 4, 24, 24), RADIUS["btn_sm"], RADIUS["btn_sm"])
