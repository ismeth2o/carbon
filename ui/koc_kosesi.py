"""Koç'un ana ekrandaki yuzu (ui/koc_kapisi'ndan ayrildi): KocKutusu (kucuk sohbet paneli), sag alt kosedeki
KocBalonu ve onlari yoneten KocKosesi; Koç sayfasina gecis yardimcilari. Claude'u dogrudan cagirmaz."""
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ui.tokens import COLORS, RADIUS, SIZES, SPACING
from ui.koc_metinleri import (
    KOC_SAYFA_ADI, KAPALI_METNI, IZIN_BEKLIYOR_METNI, CLAUDE_YOK_METNI, DUSUNUYOR_METNI, BALON_IPUCU,
    BALON_ACIK_IPUCU, YENI_YANIT_METNI, BILDIRIM_TURLERI, kisa_metin,
)
from ui.duz_metin import ipucu_ayarla

class KocKutusu(QFrame):
    """Koç sohbet paneli (sag alt kosedeki Koç dugmesiyle acilir; bkz. KocKosesi).
    kapi_fn() -> KocKapisi|None; sayfa_ac_fn() kenar cubugunda Koç sayfasini acar.
    Duzen: [Koç  durum ........ Koç sayfasını aç] / son yanit (kaydirmali) / [soru ... Gönder] ya da [Etkinleştir]."""

    boyut_degisti = Signal()      # metin degisti: yuzen panel yuksekligini yeniden hesaplasin
    yeni_yanit = Signal(str)      # kapidan yanit geldi (tur): kosedeki balon bildirim noktasi icin

    def __init__(self, kapi_fn=None, sayfa_ac_fn=None, parent=None):
        super().__init__(parent)
        self.setObjectName("kocKutusu")
        self._kapi_fn = kapi_fn or (lambda: None)
        self._sayfa_ac_fn = sayfa_ac_fn
        self._kapi = None
        v = QVBoxLayout(self)
        p = SPACING["sm"]
        v.setContentsMargins(p, p, p, p)
        v.setSpacing(SPACING["xs"])

        ust = QHBoxLayout()
        ust.setSpacing(SPACING["xs"])
        baslik = QLabel("Koç")
        baslik.setObjectName("kocPanelBaslik")
        ust.addWidget(baslik)
        self.lbl_kapali = QLabel("Kapalı")
        self.lbl_kapali.setObjectName("odakIpucu")
        ust.addWidget(self.lbl_kapali)
        ust.addStretch(1)
        self.btn_sayfa = QPushButton("Koç sayfasını aç")
        self.btn_sayfa.setObjectName("text")
        self.btn_sayfa.setToolTip("Uzun sohbet ve geçmiş için Koç sayfası")
        self.btn_sayfa.setFlat(True)
        self.btn_sayfa.setCursor(Qt.PointingHandCursor)
        self.btn_sayfa.clicked.connect(self.sayfayi_ac)
        ust.addWidget(self.btn_sayfa)
        v.addLayout(ust)

        ayirac = QFrame()
        ayirac.setObjectName("kocAyirac")
        ayirac.setFixedHeight(1)
        v.addWidget(ayirac)

        # Son yanit: uzun olabilir, panel boyu sabit -> kaydirmali alan
        self.lbl_yanit = QLabel()
        self.lbl_yanit.setObjectName("kocKutusuYanit")
        self.lbl_yanit.setWordWrap(True)
        self.lbl_yanit.setTextFormat(Qt.PlainText)
        self.lbl_yanit.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_yanit.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.lbl_bos = QLabel("Kısa bir soru sor; yanıt burada görünür. Uzun sohbet için Koç sayfası.")
        self.lbl_bos.setObjectName("kocKutusuBos")
        self.lbl_bos.setWordWrap(True)
        icerik = QWidget()
        iv = QVBoxLayout(icerik)
        iv.setContentsMargins(0, 0, SPACING["xxs"], 0)
        iv.setSpacing(SPACING["xs"])
        iv.addWidget(self.lbl_bos)
        iv.addWidget(self.lbl_yanit)
        iv.addStretch(1)
        self.alan = QScrollArea()
        self.alan.setWidgetResizable(True)
        self.alan.setFrameShape(QFrame.NoFrame)
        self.alan.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.alan.setWidget(icerik)
        v.addWidget(self.alan, 1)

        alt = QHBoxLayout()
        alt.setSpacing(SPACING["xs"])
        self.soru_satiri = QWidget()
        s = QHBoxLayout(self.soru_satiri)
        s.setContentsMargins(0, 0, 0, 0)
        s.setSpacing(SPACING["xs"])
        self.giris = QLineEdit()
        self.giris.setObjectName("kocKutusuGiris")
        self.giris.setPlaceholderText("Kısa bir soru sor…")
        self.giris.returnPressed.connect(self._gonder_tikla)
        self.btn_gonder = QPushButton("Gönder")
        self.btn_gonder.setCursor(Qt.PointingHandCursor)
        self.btn_gonder.clicked.connect(self._gonder_tikla)
        s.addWidget(self.giris, 1)
        s.addWidget(self.btn_gonder)
        alt.addWidget(self.soru_satiri, 1)
        self.btn_etkinlestir = QPushButton("Etkinleştir")
        self.btn_etkinlestir.setCursor(Qt.PointingHandCursor)
        self.btn_etkinlestir.setToolTip("Koç'u etkinleştir: önce istediği izinleri onaylarsın.")
        self.btn_etkinlestir.clicked.connect(self._etkinlestir_tikla)
        alt.addWidget(self.btn_etkinlestir)
        alt.addStretch(1)
        v.addLayout(alt)
        self.yenile()

    # ---- kapi
    def kapi(self):
        if self._kapi is None:
            k = self._kapi_fn()
            if k is not None:
                self.kapi_bagla(k)
        return self._kapi

    def kapi_bagla(self, kapi):
        if kapi is self._kapi:
            return
        self._kapi = kapi
        kapi.soru_gitti.connect(self._soru_gitti)
        kapi.yanit_geldi.connect(self._yanit_geldi)
        kapi.durum_degisti.connect(self.yenile)
        self.yenile()

    def etkin_mi(self):
        k = self._kapi
        return k is not None and k.etkin_mi()

    def istenen_yukseklik(self, genislik, en_fazla):
        """Icerige gore panel yuksekligi (en_fazla ile sinirli): kapali iken kisa, uzun yanitta kaydirmali."""
        m = self.layout().contentsMargins()
        ic = max(1, genislik - m.left() - m.right())
        sp = self.layout().spacing()
        ust = self.btn_sayfa.sizeHint().height()
        alt = max(self.btn_gonder.sizeHint().height(), self.btn_etkinlestir.sizeHint().height())
        kok = self.alan.widget().layout()
        govde = kok.totalHeightForWidth(ic - SPACING["xxs"]) if kok.hasHeightForWidth() else kok.sizeHint().height()
        govde = max(govde, 0) + 2
        # ust + ayirac(1) + govde + alt, aralarinda 3 bosluk
        return min(en_fazla, m.top() + m.bottom() + ust + 1 + govde + alt + 3 * sp)

    def yenile(self):
        etkin = self.etkin_mi()
        self.soru_satiri.setVisible(etkin)
        self.btn_etkinlestir.setVisible(not etkin)
        self.lbl_kapali.setVisible(not etkin)
        if not etkin:
            k = self._kapi
            self.lbl_yanit.setText((k.kapali_metni() if k is not None else "") or KAPALI_METNI)
        elif not self.lbl_yanit.text() or self.lbl_yanit.text() in (KAPALI_METNI, IZIN_BEKLIYOR_METNI):
            self.lbl_yanit.setText("" if self._kapi.claude_var_mi() else CLAUDE_YOK_METNI)
        self.btn_gonder.setEnabled(etkin and not self._kapi.mesgul_mu())
        self._yanit_gorunurlugu()

    def _yanit_gorunurlugu(self):
        """Panelde yer var: durum/yanit metni gorunur; bos iken kisa yonlendirme. Baslikta kucuk durum etiketi."""
        metin = self.lbl_yanit.text()
        self.lbl_yanit.setVisible(bool(metin))
        self.lbl_bos.setVisible(not metin and self.etkin_mi())
        ipucu_ayarla(self.lbl_kapali, metin if metin in (KAPALI_METNI, IZIN_BEKLIYOR_METNI) else KAPALI_METNI)
        self.lbl_kapali.setText("İzin bekliyor" if metin == IZIN_BEKLIYOR_METNI else "Kapalı")
        self.boyut_degisti.emit()

    # ---- eylemler
    def _gonder_tikla(self):
        m = self.giris.text().strip()
        if m:
            self.gonder(m)

    def gonder(self, mesaj):
        k = self.kapi()
        if k is None:
            self.lbl_yanit.setText(KAPALI_METNI)
            self._yanit_gorunurlugu()
            return False
        ok, metin = k.gonder(mesaj)
        if ok:
            self.giris.clear()
        elif metin:
            self.lbl_yanit.setText(metin)
        self._yanit_gorunurlugu()
        return ok

    def _soru_gitti(self, _metin):
        self.lbl_yanit.setText(DUSUNUYOR_METNI)
        self.btn_gonder.setEnabled(False)
        self._yanit_gorunurlugu()

    def _yanit_geldi(self, tur, metin):
        self.btn_gonder.setEnabled(self.etkin_mi())
        if tur == "oneri":
            self.lbl_yanit.setText(f"{self.lbl_yanit.text()}\n{metin}".strip())
        else:
            self.lbl_yanit.setText(kisa_metin(metin))
        self._yanit_gorunurlugu()
        self.yeni_yanit.emit(tur)

    def _etkinlestir_tikla(self):
        k = self.kapi()
        if k is None:
            self.sayfayi_ac()
            return
        k.etkinlestir()
        self.yenile()

    def sayfayi_ac(self):
        if callable(self._sayfa_ac_fn):
            self._sayfa_ac_fn()


def koc_sayfasini_ac(pencere):
    """Kenar cubugunda Koç sayfasina gecer."""
    pages = getattr(pencere, "pages", None) or {}
    if KOC_SAYFA_ADI in pages and getattr(pencere, "sidebar", None) is not None:
        pencere.sidebar.setCurrentRow(list(pages).index(KOC_SAYFA_ADI))


def koc_kapisi_bul(pencere):
    from ui.koc_kapisi import KocKapisi            # kapi bu modulu ice aktarir: dongu olmasin diye burada
    p = (getattr(pencere, "pages", None) or {}).get(KOC_SAYFA_ADI)
    return p if isinstance(p, KocKapisi) else None


class KocBalonu(QPushButton):
    """Sag alt kosedeki sohbet balonu bicimli Koç dugmesi (govde + kuyruk, icinde uc nokta, yazisiz).
    Davranis QPushButton'inki (checkable, tiklama, klavye); yalniz cizim farkli. Renkler ui/tokens.py COLORS'tan.
    bildirim: True iken sag ustte kucuk "yeni yanit" noktasi cizilir."""

    GOVDE_ALT = 32.5                              # govde y 0.5..32.5; kuyruk ucu (35.5, s - 0.5)
    NOKTALAR = (13.5, 20.0, 26.5)                 # uc noktanin x merkezleri; y = 16.5, r = 1.75
    NOKTA_Y, NOKTA_R = 16.5, 1.75
    ROZET_MERKEZ, ROZET_R, ROZET_HALKA = (34.0, 6.0), 4.0, 6.0

    def __init__(self, metin="", parent=None):
        super().__init__(metin, parent)
        self._bildirim = False
        self._yol = self._yol_kur(SIZES["koc_dugme"])

    @classmethod
    def _yol_kur(cls, s):
        r, g = RADIUS["md"], cls.GOVDE_ALT
        govde = QPainterPath()
        govde.addRoundedRect(QRectF(0.5, 0.5, s - 1, g - 0.5), r, r)
        kuyruk = QPainterPath()
        # Cokgen govdenin 1 px icine tasar ki birlesimde bosluk/ic cizgi kalmasin
        kuyruk.addPolygon(QPolygonF([QPointF(21.5, g - 1), QPointF(29.5, g - 1), QPointF(35.5, s - 0.5),
                                     QPointF(21.5, g)]))
        kuyruk.closeSubpath()
        return govde.united(kuyruk).simplified()

    # ---- bildirim
    def bildirim(self):
        return self._bildirim

    def bildirim_ayarla(self, var):
        var = bool(var)
        if var == self._bildirim:
            return
        self._bildirim = var
        self.setAccessibleDescription(YENI_YANIT_METNI if var else "")
        self.update()

    # ---- hal
    def renkler(self):
        """(dolgu, cizgi) renk adlari: basili > acik > uzerine gelince > normal; odak yalniz cizgiyi ezer."""
        if self.isDown():
            dolgu = "fill_pressed"
        elif self.isChecked() or self.underMouse():
            dolgu = "fill_hover"
        else:
            dolgu = "bg_selected"
        cizgi = "focus" if self.hasFocus() else "text_secondary" if self.isChecked() else "border"
        return dolgu, cizgi

    def enterEvent(self, e):
        super().enterEvent(e)
        self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.update()

    def paintEvent(self, _olay):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dolgu, cizgi = self.renkler()
        p.setPen(QPen(QColor(COLORS[cizgi]), 1))
        p.setBrush(QColor(COLORS[dolgu]))
        p.drawPath(self._yol)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(COLORS["text_primary"]))
        for x in self.NOKTALAR:
            p.drawEllipse(QPointF(x, self.NOKTA_Y), self.NOKTA_R, self.NOKTA_R)
        if self._bildirim:
            m = QPointF(*self.ROZET_MERKEZ)
            p.setBrush(QColor(COLORS["bg_window"]))
            p.drawEllipse(m, self.ROZET_HALKA, self.ROZET_HALKA)
            p.setBrush(QColor(COLORS["accent"]))
            p.drawEllipse(m, self.ROZET_R, self.ROZET_R)
        p.end()


class KocKosesi(QObject):
    """Ana pencerenin sag alt kosesinde yuzen sohbet balonu Koç dugmesi (KocBalonu) + acilir sohbet paneli (KocKutusu).
    ev: dugme ve panelin ebeveyni (MainWindow'un merkez widget'i); boyutu degisince ikisi de kosede kalir.
    Kutu mantigi (kapi_bagla, gonder, etkin_mi, eklenti kapaninca birakma) aynen KocKutusu'ndadir."""

    def __init__(self, ev, kapi_fn=None, sayfa_ac_fn=None, sayfa_fn=None):
        super().__init__(ev)
        self.ev = ev
        self._sayfa_fn = sayfa_fn or (lambda: None)   # acik sayfa: kosedeki dugmeleri (Kaydet vb.) ortmemek icin
        self._gizli_nedenler = set()             # "koc_sayfasi", "odak"
        self.dugme = KocBalonu("Koç", ev)
        self.dugme.setObjectName("kocDugmesi")
        self.dugme.setCheckable(True)
        self.dugme.setCursor(Qt.PointingHandCursor)
        self.dugme.setToolTip(BALON_IPUCU)
        self.dugme.setAccessibleName(BALON_IPUCU)
        self.dugme.setFixedSize(SIZES["koc_dugme"], SIZES["koc_dugme"])
        self.dugme.toggled.connect(self._dugme_degisti)
        self.kutu = KocKutusu(kapi_fn, self._sayfa_ac(sayfa_ac_fn), ev)
        self.kutu.setVisible(False)
        self.kutu.boyut_degisti.connect(self._boyut)
        self.kutu.yeni_yanit.connect(self._yeni_yanit)
        self.kutu.kapi()                          # Koç sayfasindan sorulan sorular da panele yansisin
        ev.installEventFilter(self)
        self.konumla()
        self.dugme.raise_()

    def _boyut(self):
        if self.acik_mi():
            self.konumla()

    def _yeni_yanit(self, tur):
        """Panel kapaliyken gelen Koç yaniti/onerisi balonda bildirim noktasi yakar. Koç sayfasi acikken (yanit
        zaten ekranda) yakmaz; odak modunda gizliyse nokta kalir, dugme yeniden gorununce gorulur."""
        if tur in BILDIRIM_TURLERI and not self.acik_mi() and "koc_sayfasi" not in self._gizli_nedenler:
            self.dugme.bildirim_ayarla(True)

    def _sayfa_ac(self, fn):
        def ac():
            self.kapat()
            if callable(fn):
                fn()
        return ac

    # ---- gorunurluk
    def acik_mi(self):
        return not self.kutu.isHidden()

    def ac(self):
        self.dugme.setChecked(True)

    def kapat(self):
        self.dugme.setChecked(False)

    def degistir(self):
        self.dugme.setChecked(not self.dugme.isChecked())

    def esc(self):
        """Panel aciksa kapatir ve True doner (pencerenin Esc kisayolu once buraya sorar)."""
        if self.acik_mi():
            self.kapat()
            return True
        return False

    def _dugme_degisti(self, acik):
        self.dugme.setToolTip(BALON_ACIK_IPUCU if acik else BALON_IPUCU)
        if acik:
            self.dugme.bildirim_ayarla(False)
            self.kutu.yenile()
            self.konumla()
            self.kutu.setVisible(True)
            self.kutu.raise_()
            self.dugme.raise_()
            if self.kutu.etkin_mi():
                self.kutu.giris.setFocus()
        else:
            self.kutu.setVisible(False)

    def gizle(self, neden, gizli):
        """neden: "koc_sayfasi" | "odak". Herhangi bir neden varsa dugme ve panel gizli."""
        if gizli:
            self._gizli_nedenler.add(neden)
            if neden == "koc_sayfasi":
                self.dugme.bildirim_ayarla(False)  # yanit Koç sayfasinda zaten gorunuyor
        else:
            self._gizli_nedenler.discard(neden)
        gorunur = not self._gizli_nedenler
        if not gorunur:
            self.kapat()
        self.dugme.setVisible(gorunur)
        if gorunur:
            self.konumla()
            self.dugme.raise_()

    # ---- konum
    def _engeller(self):
        """Acik sayfadaki gorunur dugme/girdilerin ev koordinatlarindaki dikdortgenleri."""
        sayfa = self._sayfa_fn()
        if sayfa is None:
            return []
        rects = []
        for t in (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox):
            for x in sayfa.findChildren(t):
                if x.isVisibleTo(sayfa) and x.isVisible():
                    rects.append(QRect(x.mapTo(self.ev, QPoint(0, 0)), x.size()))
        return rects

    def konumla(self):
        b = SIZES["kose_bosluk"]
        w, h = self.ev.width(), self.ev.height()
        d = self.dugme
        x, y = w - d.width() - b, h - d.height() - b
        # Sayfanin kosesinde bir eylem dugmesi (or. Ayarlar > Kaydet) varsa onun ustune cikar: ortme yok
        try:
            engeller = self._engeller()
        except RuntimeError:
            engeller = []
        for _ in range(4):
            alan = QRect(x, y, d.width(), d.height()).adjusted(-SPACING["xs"], -SPACING["xs"], SPACING["xs"], SPACING["xs"])
            carpan = [r for r in engeller if r.intersects(alan)]
            if not carpan:
                break
            y = max(b, min(r.top() for r in carpan) - SPACING["xs"] - d.height())
        d.move(x, y)
        k = self.kutu
        # Alcak/dar pencerede panel kuculur; dugmenin ustunde kalir, ortusmez
        kw = max(220, min(SIZES["koc_panel_w"], w - 2 * b))
        kmax = max(120, min(SIZES["koc_panel_h"], d.y() - SPACING["xs"] - b))
        k.setFixedSize(kw, max(120, k.istenen_yukseklik(kw, kmax)))
        k.move(max(b, w - k.width() - b), max(b, d.y() - k.height() - SPACING["xs"]))

    def eventFilter(self, nesne, olay):
        if nesne is self.ev and olay.type() in (QEvent.Resize, QEvent.Show):
            self.konumla()
        return False
