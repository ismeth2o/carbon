"""Dersler tablosunun sutun tanimlari, hucre yardimcilari ve ders satiri bileseni."""
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ui.pages.dersler_bilesenleri import (
    VARSAYILAN, MiniCubuk, RenkKaresi, dk_yaz, dugme, etiket, katsayi_yaz, simge_ikon,
)
from ui.tokens import COLORS as C
from ui.duz_metin import ipucu_ayarla


# Tablo sutunlari: (anahtar, baslik, genislik | None=esnek, saga_yasli)
SUTUNLAR = [("ad", "Ders", None, False), ("calisma", "Çalışma", 84, True), ("mola", "Mola", 72, True),
            ("ceza", "Ceza", 64, True), ("odul", "Ödül", 64, True), ("hafta", "Bu hafta", None, False),
            ("eylem", "", 72, False)]
DAR_GIZLENEN = ("mola", "ceza", "odul")        # dar pencerede gizlenen sutunlar (ayarlar duzenleme penceresinde)
DAR_SINIR = 720


def _seffaf(w):
    w.setObjectName("tp")
    return w


def _kart(ad="dKart", ic=16):
    k = QFrame()
    k.setObjectName(ad)
    lay = QVBoxLayout(k)
    lay.setContentsMargins(ic, ic, ic, ic)
    lay.setSpacing(12)
    return k, lay


def _satir_yerlesimi(w):
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 4, 0)
    h.setSpacing(0)
    return h


def _hucre(icerik, genislik, saga=False, sol_bosluk=12):
    kap = _seffaf(QWidget())
    h = QHBoxLayout(kap)
    h.setContentsMargins(sol_bosluk, 0, 0, 0)
    h.setSpacing(0)
    if saga:
        h.addStretch()
    if isinstance(icerik, QWidget):
        h.addWidget(icerik)
    else:
        h.addLayout(icerik)
    if genislik:
        kap.setFixedWidth(genislik)
    else:
        kap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        kap.setMinimumWidth(136)
    return kap


class DersSatiri(QFrame):
    """Tablo satiri (48 px). Eylem ikonlari yalniz hover/odakta gorunur."""

    def __init__(self, sayfa, ders, ayar, renk, hafta_dk, oran, son=False):
        super().__init__()
        self.setObjectName("dSatir")
        self.setProperty("son", son)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFixedHeight(48)
        self.ders = ders
        self.hucreler = {}
        h = _satir_yerlesimi(self)
        cid = ders["id"]

        # Ders: renk karesi + ad
        ad_kutu = QHBoxLayout()
        ad_kutu.setSpacing(6)
        self.renk_karesi = RenkKaresi(renk)
        self.renk_karesi.installEventFilter(self)
        self.renk_karesi.clicked.connect(lambda _=False: sayfa.change_course_color(cid, ders.get("color")))
        ad = etiket(ders["name"], "dDersAd")
        ipucu_ayarla(ad, ders["name"])
        ad.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        ad_kutu.addWidget(self.renk_karesi)
        ad_kutu.addWidget(ad, 1)
        self.hucreler["ad"] = _hucre(ad_kutu, None, sol_bosluk=4)

        wm = int(ayar.get("work_minutes", VARSAYILAN["work"]))
        bm = int(ayar.get("break_minutes", VARSAYILAN["break"]))
        mult = float(ayar.get("unauthorized_penalty_multiplier", VARSAYILAN["penalty"]))
        rew = float(ayar.get("reward_multiplier", VARSAYILAN["reward"]))
        self.hucreler["calisma"] = _hucre(etiket(dk_yaz(wm), "dDeger"), 84, True)
        self.hucreler["mola"] = _hucre(etiket(dk_yaz(bm), "dIkincil"), 72, True)
        self.hucreler["ceza"] = _hucre(etiket(katsayi_yaz(mult), "dIkincil"), 64, True)
        self.hucreler["odul"] = _hucre(etiket(katsayi_yaz(rew), "dIkincil"), 64, True)

        hafta = QHBoxLayout()
        hafta.setSpacing(10)
        hafta.addWidget(MiniCubuk(renk, oran), 1)
        sure = etiket(dk_yaz(hafta_dk), "dDeger")
        sure.setFixedWidth(74)
        sure.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hafta.addWidget(sure)
        self.hucreler["hafta"] = _hucre(hafta, None)

        eylem = QHBoxLayout()
        eylem.setSpacing(2)
        self.btn_duzenle = dugme("", "dIkon", ipucu="Düzenle")
        self.btn_duzenle.setIcon(simge_ikon("kalem", C["text_secondary"], C["text_primary"]))
        self.btn_duzenle.clicked.connect(lambda _=False: sayfa.edit_course(cid))
        self.btn_sil = dugme("", "dIkon", ipucu="Sil")
        self.btn_sil.setIcon(simge_ikon("cop", C["text_secondary"], C["text_primary"]))
        self.btn_sil.clicked.connect(lambda _=False: sayfa.delete_course_by_id(cid))
        for b in (self.btn_duzenle, self.btn_sil):
            sp = b.sizePolicy()
            sp.setRetainSizeWhenHidden(True)
            b.setSizePolicy(sp)
            b.installEventFilter(self)
            eylem.addWidget(b)
        self.hucreler["eylem"] = _hucre(eylem, 72, True, sol_bosluk=0)

        for anahtar, _, gen, _ in SUTUNLAR:
            h.addWidget(self.hucreler[anahtar], 16 if gen is None else 0)
        self.setAccessibleName(f"{ders['name']}: çalışma {dk_yaz(wm)}, mola {dk_yaz(bm)}, "
                               f"ceza {katsayi_yaz(mult)}, ödül {katsayi_yaz(rew)}, bu hafta {dk_yaz(hafta_dk)}")
        self._eylem_goster(False)

    def _eylem_goster(self, goster):
        for b in (self.btn_duzenle, self.btn_sil):
            b.setVisible(goster)

    def _odakta(self):
        return self.btn_duzenle.hasFocus() or self.btn_sil.hasFocus() or self.renk_karesi.hasFocus()

    def enterEvent(self, e):
        self._eylem_goster(True)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._eylem_goster(self._odakta())
        super().leaveEvent(e)

    def eventFilter(self, nesne, olay):
        if nesne is self.renk_karesi and olay.type() == QEvent.FocusIn:
            self._eylem_goster(True)                 # klavyeyle gelince gorunur olur; sonraki Tab Duzenle'ye gider
        elif olay.type() == QEvent.FocusOut:
            self._eylem_goster(self.underMouse() or self._odakta())
        return False

    def sutunlari_ayarla(self, dar):
        for k in DAR_GIZLENEN:
            self.hucreler[k].setVisible(not dar)


def _nokta_ikonu(renk):
    from PySide6.QtGui import QIcon, QPainter, QPixmap
    pm = QPixmap(8, 8)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(renk))
    p.drawEllipse(0, 0, 8, 8)
    p.end()
    return QIcon(pm)
