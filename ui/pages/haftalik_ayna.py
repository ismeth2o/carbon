"""Haftam sayfasi: "Haftalik ayna · durtu haritasi" karti (Asama 3, fikir 4). Prototip PC1.

Veri services/durtu_ayna_servisi.py'den (telefonun gonderdigi gunluk saat basi sayilar); bu dosya yalniz gosterir.
7x24 isi seridi QPainter ile cizilir: tek tonlu birincil renk rampasi (COLORS), gun etiketleri, saat olcegi
(00, 06, 12, 18), uzerine gelince ipucu "Sal 22:00–23:00 · 3 dürtü". Altta tek cumle (telefondaki DurtuAyna.cumle ile
ayni), altinda "Az … Çok" renk anahtari, en altta gri seritte gevsetme satiri (bossa gizli). Istatistikler sayfasinin
sag sutununda da ayni kart kullanilir (prototip PC1). Kirmizi yok; durum yalniz renkle verilmez (sayi ipucuda ve cumlede).
"""
import logging
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from core.gevsetme_gunlugu import GevsetmeGunlugu
from services.durtu_ayna_servisi import BOS_METIN, DurtuAynaServisi, hucre_ipucu, seviye
from ui.tokens import COLORS as C, ISI_RAMPASI, TYPO

_log = logging.getLogger("derstakip.ui.pages.haftalik_ayna")

ETIKET_G = 34                 # gun etiketi sutunu
HUCRE_Y = 14                  # satir yuksekligi
OLCEK_Y = 18                  # alttaki saat olcegi
ARA = 1.5                     # hucreler arasi bosluk
OLCEK_SAATLERI = (0, 6, 12, 18)


def _font(boyut):
    f = QFont()
    f.setFamilies(TYPO["family_list"])
    f.setPixelSize(boyut)
    return f


class IsiSeridi(QWidget):
    """7 gun x 24 saat isi seridi. ayarla(gun_adlari, matris, en_cok)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.gun_adlari = [""] * 7
        self.matris = [[0] * 24 for _ in range(7)]
        self.en_cok = 0
        self.renkler = list(ISI_RAMPASI)          # tek tonlu kobalt rampasi (etkin tema)
        self.setMouseTracking(True)
        self.setFixedHeight(7 * HUCRE_Y + OLCEK_Y)
        self.setMinimumWidth(ETIKET_G + 24 * 8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAccessibleName("Dürtü haritası: 7 gün, 24 saat")

    def ayarla(self, gun_adlari, matris, en_cok):
        self.gun_adlari = list(gun_adlari)[:7] + [""] * max(0, 7 - len(gun_adlari))
        self.matris = [list(r)[:24] + [0] * max(0, 24 - len(r)) for r in list(matris)[:7]]
        self.matris += [[0] * 24 for _ in range(7 - len(self.matris))]
        self.en_cok = int(en_cok or 0)
        self.update()

    def _hucre_g(self):
        return max(4.0, (self.width() - ETIKET_G) / 24.0)

    def hucre(self, x, y):
        """Fare konumu -> (gun, saat) | None."""
        if x < ETIKET_G or y < 0 or y >= 7 * HUCRE_Y:
            return None
        h = int((x - ETIKET_G) // self._hucre_g())
        d = int(y // HUCRE_Y)
        return (d, h) if 0 <= h < 24 and 0 <= d < 7 else None

    def ipucu(self, d, h):
        return hucre_ipucu(self.gun_adlari[d], h, self.matris[d][h])

    def mouseMoveEvent(self, e):
        p = e.position()
        k = self.hucre(p.x(), p.y())
        if k is None:
            QToolTip.hideText()
        else:
            QToolTip.showText(e.globalPosition().toPoint(), self.ipucu(*k), self)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        QToolTip.hideText()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cg = self._hucre_g()
        p.setFont(_font(11))
        for d in range(7):
            y = d * HUCRE_Y
            p.setPen(QColor(C["text_secondary"]))
            p.drawText(QRectF(0, y, ETIKET_G - 4, HUCRE_Y), Qt.AlignLeft | Qt.AlignVCenter, self.gun_adlari[d])
            p.setPen(Qt.NoPen)
            for h in range(24):
                p.setBrush(QColor(self.renkler[seviye(self.matris[d][h], self.en_cok)]))
                p.drawRoundedRect(QRectF(ETIKET_G + h * cg, y, cg - ARA, HUCRE_Y - ARA), 2, 2)
        p.setFont(_font(10))
        p.setPen(QColor(C["text_secondary"]))
        for h in OLCEK_SAATLERI:
            x = ETIKET_G + h * cg
            p.drawText(QRectF(x - 2, 7 * HUCRE_Y + 2, cg * 3, OLCEK_Y - 2), Qt.AlignLeft | Qt.AlignVCenter, f"{h:02d}")
        p.end()


class IsiLejanti(QWidget):
    """Seridin altinda "Az ▢▢▢▢▢ Çok (yalnız sayı ve saat)" (prototip isiLejant); renkler seridin rampasi."""

    def __init__(self, renkler, parent=None):
        super().__init__(parent)
        self.renkler = list(renkler)
        self.setFixedHeight(16)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = _font(11)
        p.setFont(f)
        fm = p.fontMetrics()
        x = 0.0
        p.setPen(QColor(C["text_secondary"]))
        p.drawText(QRectF(x, 0, 30, 16), Qt.AlignLeft | Qt.AlignVCenter, "Az")
        x += fm.horizontalAdvance("Az") + 6
        for renk in self.renkler:
            p.setPen(QColor(C["border"]))
            p.setBrush(QColor(renk))
            p.drawRoundedRect(QRectF(x, 2, 14, 12), 2, 2)
            x += 18
        p.setPen(QColor(C["text_secondary"]))
        metin = "Çok  (yalnız sayı ve saat)"
        p.drawText(QRectF(x + 2, 0, max(0.0, self.width() - x - 2), 16), Qt.AlignLeft | Qt.AlignVCenter, metin)
        p.end()


class HaftalikAynaKarti(QFrame):
    """services: ServiceContainer (settings). servis/gevsetme verilirse onlar kullanilir (testler)."""

    def __init__(self, services=None, servis=None, gevsetme=None, parent=None):
        super().__init__(parent)
        ayarlar = getattr(services, "settings", None)
        self.servis = servis or DurtuAynaServisi(ayarlar)
        self.gevsetme = gevsetme or (GevsetmeGunlugu(ayarlar) if ayarlar is not None else None)
        self.setObjectName("hfKart")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        baslik = QLabel("Haftalık ayna · dürtü haritası")
        baslik.setObjectName("hfKartBaslik")
        lay.addWidget(baslik)
        self.lbl_cumle = QLabel("")
        self.lbl_cumle.setObjectName("hfGovde")
        self.lbl_cumle.setWordWrap(True)
        lay.addWidget(self.lbl_cumle)
        self.serit = IsiSeridi()
        lay.addWidget(self.serit)
        self.isi_lejanti = IsiLejanti(self.serit.renkler)
        lay.addWidget(self.isi_lejanti)
        self.lbl_eski = QLabel("")                   # telefon bir suredir esitlenmediyse gri not (bossa gizli)
        self.lbl_eski.setObjectName("hfIkincil")
        self.lbl_eski.setWordWrap(True)
        lay.addWidget(self.lbl_eski)
        self.lbl_gevsetme = QLabel("")
        self.lbl_gevsetme.setObjectName("hfSeritGri")     # prototip .graystrip: gevsetmeler gri seritte
        self.lbl_gevsetme.setWordWrap(True)
        lay.addWidget(self.lbl_gevsetme)
        self.yenile()

    def yenile(self):
        try:
            o = self.servis.ozet()
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[Haftam] durtu aynasi okunamadi: {e}")
            o = {"veri_var": False}
        if not o.get("veri_var"):
            self.lbl_cumle.setText(BOS_METIN)
            self.serit.setVisible(False)
            self.isi_lejanti.setVisible(False)
        else:
            self.lbl_cumle.setText(o["cumle"])
            self.serit.ayarla(o["gun_adlari"], o["matris"], o["en_cok"])
            self.serit.setAccessibleDescription(o["cumle"])
            self.serit.setVisible(True)
            self.isi_lejanti.setVisible(True)
        eski = (o.get("eskime_notu") or "") if o.get("veri_var") else ""
        self.lbl_eski.setText(eski)
        self.lbl_eski.setVisible(bool(eski))
        satir = ""
        if self.gevsetme is not None:
            try:
                satir = self.gevsetme.ozet_satiri()
            except Exception as e:                   # noqa: BLE001
                _log.warning(f"[Haftam] gevsetme satiri okunamadi: {e}")
        self.lbl_gevsetme.setText(satir)
        self.lbl_gevsetme.setVisible(bool(satir))
        return o
