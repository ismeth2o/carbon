"""Istatistik sayfasi grafik bilesenleri (QPainter; Matplotlib KULLANMAZ, yeni bagimlilik yok).
 
Icerik:
  - Saf fonksiyonlar (Qt'siz test edilebilir): fritsch_carlson_egimler, hermite_ornekle,
    guzel_tickler, kontrast_orani, ders_rengi_goster, sure_yaz
  - Bilesenler: SecimCubugu, IlerlemeCubugu, Halka, DalgaGrafik
Renkler stats_tokenlar.py'den okunur.
"""
import colorsys
import math
 
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget
 
from ui.pages.stats_tokenlar import RENKLER as R, YAZI
from ui.pages.stats_grafik_hesap import (  # noqa: F401
    sure_yaz, sayi_yaz, sure_kisa, fritsch_carlson_egimler, hermite_ornekle, DAKIKA_ADIMLARI, guzel_tickler, _hex_rgb,
    _parlaklik, kontrast_orani, ders_rengi_goster, _font,
)
from ui.pages.stats_grafik_bilesenleri import _SecimDugmesi, SecimCubugu, IlerlemeCubugu, Halka  # noqa: F401
from ui.pages.stats_dalga_cizim import DalgaCizimleri


# ----------------------------------------------------------------------------- Dalga / Sutun / Alan
class DalgaGrafik(DalgaCizimleri, QWidget):
    """Calisma yogunlugu grafigi: dalga | sutun | alan.
 
    model sozlugu:
      mod: 'saatlik'|'gunluk'|'haftalik'   etiketler: [x ekseni]   ipucu_ust: [tooltip ust metin]
      degerler: [saniye]   dersler: [{ad, renk(gosterim), saniye:[...]}]
      hedef: {'saniye', 'etiket'} | None    ozet: erisilebilirlik metni
    """
    SOL, UST, SAG, ALT = 52, 16, 16, 30
    YUKSEKLIK = 236
    LEJANT = 26
 
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tp")
        self.setFixedHeight(self.YUKSEKLIK)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self._model = None
        self._tur = "dalga"
        self._hover = None
        self._odak = None
        self._klavye = False
        self._y = None
        self._secili_ad = None              # lejant cipinden secilen ders: alan kipinde digerleri soluk
        self.setAccessibleName("\u00c7al\u0131\u015fma yo\u011funlu\u011fu grafi\u011fi")

    def secili_ayarla(self, ad):
        """Alan kipinde yalniz bu ders tam renk (None: hepsi). Veri / yigin degismez."""
        self._secili_ad = ad or None
        self.update()
 
    # ------------------------------------------------------------ disariya acik
    def veri_ayarla(self, model):
        self._model = model
        self._hover = self._odak = None
        self._planla()
        self._erisilebilirlik()
        self.update()
 
    def tur_ayarla(self, tur):
        self._tur = tur
        self._hover = None
        self._planla()
        self.update()
 
    def birim_adi(self):
        return {"dk": "dakika", "sa": "saat"}.get(self._y["birim"], "") if self._y else ""
 
    def bos_mu(self):
        return self._y is None
 
    def aktif_indeks(self):
        if not self._y:
            return None
        if self._hover is not None:
            return self._hover
        if self._klavye and self._odak is not None:
            return self._odak
        if self._model["mod"] == "saatlik":      # Bugun: tepe noktasi varsayilan olarak gosterilir
            v = self._model["degerler"]
            return max(range(len(v)), key=lambda i: v[i])
        return None
 
    # ------------------------------------------------------------ planlama
    def _planla(self):
        m = self._model
        if not m or not m.get("degerler") or max(m["degerler"]) <= 0:
            self._y = None
            return
        deg = m["degerler"]
        n = len(deg)
        veri_maks = float(max(deg))
        hedef = m.get("hedef") if m["mod"] != "saatlik" else None   # saatlik gorunumde hedef cizgisi yok
        cizgi = ok = False
        ust_ham = veri_maks
        if hedef and hedef["saniye"] > 0:
            if hedef["saniye"] <= 1.5 * veri_maks:     # hedef grafik araliginda: cizgi
                ust_ham, cizgi = max(veri_maks, hedef["saniye"]), True
            else:                                      # veriden cok yuksek: kenarda ok etiketi
                ok = True
        birim, bolen = ("dk", 60.0) if ust_ham < 3600 else ("sa", 3600.0)
        adim, tavan = guzel_tickler(ust_ham / bolen, 4, dakika=(birim == "dk"))
        etkin, not_metni = self._tur, ""
        if n < 3 and self._tur in ("dalga", "alan"):
            etkin = "sutun"
            not_metni = f"{'Dalga' if self._tur == 'dalga' else 'Alan'} i\u00e7in en az 3 nokta gerekir."
        katmanlar = []
        if etkin == "alan":
            katmanlar = self._katmanlari_hazirla(m.get("dersler") or [], deg)
        lejant = self.LEJANT if (etkin == "alan" and katmanlar) else 0
        self._y = {"n": n, "birim": birim, "bolen": bolen, "adim": adim, "tavan": tavan, "etkin": etkin,
                   "cizgi": cizgi, "ok": ok, "not": not_metni, "katmanlar": katmanlar, "lejant": lejant,
                   "hedef": hedef}
 
    @staticmethod
    def _katmanlari_hazirla(dersler, toplam_serisi):
        """En fazla 6 ders; fazlasi 'Diger' (ikincil renk)."""
        katmanlar = [{"ad": d["ad"], "renk": d["renk"], "saniye": list(d["saniye"])} for d in dersler]
        if len(katmanlar) > 6:
            kalan = katmanlar[5:]
            diger = [sum(k["saniye"][i] for k in kalan) for i in range(len(toplam_serisi))]
            katmanlar = katmanlar[:5] + [{"ad": "Di\u011fer", "renk": R["ikincil"], "saniye": diger}]
        return katmanlar
 
    def _alan(self):
        y = self._y
        return QRectF(self.SOL, self.UST, self.width() - self.SOL - self.SAG,
                      self.height() - self.UST - self.ALT - y["lejant"])
 
    def _x(self, i):
        a = self._alan()
        return a.left() + a.width() / self._y["n"] * (i + 0.5)
 
    def _py(self, saniye):
        a, y = self._alan(), self._y
        return a.bottom() - (saniye / (y["tavan"] * y["bolen"])) * a.height()
 
    def _indeks_x(self, x):
        a = self._alan()
        if x < a.left() - 4 or x > a.right() + 4:
            return None
        return max(0, min(self._y["n"] - 1, int((x - a.left()) / (a.width() / self._y["n"]))))
 
    def _erisilebilirlik(self):
        m = self._model
        if self._y is None:
            self.setAccessibleDescription("Bu d\u00f6nemde \u00e7al\u0131\u015fma kayd\u0131 yok.")
        else:
            self.setAccessibleDescription((m or {}).get("ozet", ""))
 
    # ------------------------------------------------------------ etkilesim
    def mouseMoveEvent(self, e):
        if self._y:
            i = self._indeks_x(e.position().x())
            if i != self._hover:
                self._hover = i
                self.update()
        super().mouseMoveEvent(e)
 
    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(e)
 
    def focusInEvent(self, e):
        self._klavye = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        if self._klavye and self._y and self._odak is None:
            v = self._model["degerler"]
            self._odak = max(range(len(v)), key=lambda i: v[i])
        self.update()
        super().focusInEvent(e)
 
    def focusOutEvent(self, e):
        self._klavye = False
        self.update()
        super().focusOutEvent(e)
 
    def keyPressEvent(self, e):
        if self._y and e.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End):
            n = self._y["n"]
            i = self._odak if self._odak is not None else 0
            i = {Qt.Key_Left: i - 1, Qt.Key_Right: i + 1, Qt.Key_Home: 0, Qt.Key_End: n - 1}[e.key()]
            self._odak, self._klavye = max(0, min(n - 1, i)), True
            self.update()
            return
        super().keyPressEvent(e)
 
    # ------------------------------------------------------------ tooltip metni
    def ipucu_metni(self, i):
        """(ust_metin, deger_metni, [(renk, ad, sure)]) - testlerde de kullanilir."""
        m = self._model
        v = m["degerler"][i]
        ust = m["ipucu_ust"][i] if m.get("ipucu_ust") else m["etiketler"][i]
        deger = sure_yaz(v) if v > 0 else "\u00c7al\u0131\u015fma yok"
        satirlar = []
        if self._y and self._y["etkin"] == "alan":
            for k in self._y["katmanlar"]:
                if k["saniye"][i] > 0:
                    satirlar.append((k["renk"], k["ad"], sure_yaz(k["saniye"][i])))
        return ust, deger, satirlar
 
    # ------------------------------------------------------------ cizim
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._y is None:
            p.setPen(QColor(R["ikincil"]))
            p.setFont(_font(YAZI["govde"] + 1))
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, "Bu d\u00f6nemde \u00e7al\u0131\u015fma kayd\u0131 yok.")
            self._odak_halkasi(p)
            return
        y = self._y
        a = self._alan()
        deg = self._model["degerler"]
        n = y["n"]
        fy = _font(YAZI["yardimci"])
        p.setFont(fy)
        fm = QFontMetrics(fy)
 
        # yatay izgara + y etiketleri (dikey izgara yok)
        for k in range(0, 5):
            deger = y["adim"] * k
            yy = a.bottom() - a.height() * k / 4.0
            p.setPen(QPen(QColor(R["yuksek"]), 1))
            if k > 0:
                p.drawLine(QPointF(a.left(), yy), QPointF(a.right(), yy))
            etiket = "0" if k == 0 else f"{sayi_yaz(deger)} {y['birim']}"
            p.setPen(QColor(R["ikincil"]))
            p.drawText(QRectF(0, yy - 9, self.SOL - 8, 18), Qt.AlignRight | Qt.AlignVCenter, etiket)
        p.setPen(QPen(QColor(R["kenar"]), 1))
        p.drawLine(QPointF(a.left(), a.bottom()), QPointF(a.right(), a.bottom()))
 
        # hedef cizgisi (yalnizca gunluk/haftalik gorunumlerde)
        if y["hedef"] and y["cizgi"]:
            gy = self._py(y["hedef"]["saniye"])
            kalem = QPen(QColor(R["hedef"]), 2)
            kalem.setStyle(Qt.DashLine)
            p.setPen(kalem)
            p.drawLine(QPointF(a.left(), gy), QPointF(a.right(), gy))
            metin = f"{y['hedef']['etiket']} \u00b7 {sure_kisa(y['hedef']['saniye'])}"
            p.setPen(QColor(R["hedef"]))
            ty = gy - 20 if gy - 20 > a.top() - 4 else gy + 4
            p.drawText(QRectF(a.left(), ty, a.width() - 4, 16), Qt.AlignRight | Qt.AlignVCenter, metin)
        elif y["hedef"] and y["ok"]:
            etiket = y["hedef"]["etiket"]
            kisa = "Hedef" if etiket.startswith("G\u00fcnl\u00fck") else etiket
            p.setPen(QColor(R["hedef"]))
            p.drawText(QRectF(a.left(), a.top() - 4, a.width() - 4, 16), Qt.AlignRight | Qt.AlignVCenter,
                       f"{kisa} {sure_kisa(y['hedef']['saniye'])} \u2191")
 
        etkin = y["etkin"]
        if etkin == "sutun":
            self._sutunlari_ciz(p, a, deg)
        elif etkin == "dalga":
            self._dalgayi_ciz(p, a, deg)
        else:
            self._alani_ciz(p, a)
 
        # x etiketleri (sigdigi kadar, seyrekle\u015ftirilmis)
        etiketler = self._model["etiketler"]
        p.setPen(QColor(R["ikincil"]))
        p.setFont(fy)
        genis = max(fm.horizontalAdvance(t) for t in etiketler) + 12
        slot = a.width() / n
        adim = max(1, int(math.ceil(genis / slot)))
        for i, t in enumerate(etiketler):
            if i % adim == 0:
                p.drawText(QRectF(self._x(i) - genis / 2, a.bottom() + 6, genis, 18), Qt.AlignCenter, t)
 
        # alan lejanti
        if y["lejant"]:
            x = a.left()
            ly = self.height() - self.ALT * 0 - 22
            for k in y["katmanlar"]:
                w = fm.horizontalAdvance(k["ad"]) + 24
                if x + w > a.right():
                    p.setPen(QColor(R["ikincil"]))
                    p.drawText(QPointF(x, ly + 13), "\u2026")
                    break
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(k["renk"]))
                p.drawEllipse(QPointF(x + 4, ly + 8), 4, 4)
                p.setPen(QColor(R["metin"]))
                p.drawText(QRectF(x + 14, ly, w, 16), Qt.AlignLeft | Qt.AlignVCenter, k["ad"])
                x += w + 8
 
        if y["not"]:
            p.setPen(QColor(R["ikincil"]))
            p.setFont(fy)
            p.drawText(QRectF(a.left() + 6, a.top() + 2, a.width(), 16), Qt.AlignLeft | Qt.AlignVCenter, y["not"])
 
        i = self.aktif_indeks()
        if i is not None:
            self._ipucu_ciz(p, a, i)
        self._odak_halkasi(p)
