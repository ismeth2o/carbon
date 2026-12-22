"""Koc sayfasinin izin karti: kapi kullaniciya sorunca gosterme, yanitlama ve kapatma."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ui.tokens import COLORS, DURUM, RADIUS, SPACING, TYPO
from .sayfa_sabitleri import KART_DUGMELERI, KART_SONUC_METINLERI, _Bekleyen


class IzinKarti:
    """KocSayfasi'na karistirilir: izin karti."""

    # ---- kapi kartlari (Yuksek mod)
    def kullaniciya_sor(self, kart):
        """Sunucu is parcacigindan cagrilir (BLOKLAR). -> evet | her_zaman | hayir | zaman_asimi."""
        b = _Bekleyen(kart)
        try:
            self.kapi_istegi.emit(b)
        except RuntimeError:                     # sayfa silinmis
            return "zaman_asimi"
        if not b.olay.wait(self.kart_zaman_asimi):
            b.yanitla("zaman_asimi")
        try:
            self.kapi_bitti.emit(b)
        except RuntimeError:
            pass
        return b.sonuc or "zaman_asimi"

    def _kart_goster(self, b):
        if b.olay.is_set():
            return
        cerceve = QFrame()
        cerceve.setObjectName("kocKapiKarti")
        cerceve.setMaximumWidth(560)
        cerceve.setStyleSheet(f"QFrame#kocKapiKarti {{ background: {COLORS['bg_window']}; "
                              f"border: 1px solid {DURUM['hata']}; border-radius: {RADIUS['md']}px; }}")
        dikey = QVBoxLayout(cerceve)
        dikey.setContentsMargins(SPACING["sm"], SPACING["sm"], SPACING["sm"], SPACING["sm"])
        lbl = QLabel(str(b.kart.get("metin") or ""))
        lbl.setTextFormat(Qt.PlainText)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"color: {COLORS['text_primary']}; font-size: {TYPO['size_body']}px; background: transparent;")
        dikey.addWidget(lbl)
        satir = QHBoxLayout()
        b.dugmeler = {}
        for anahtar, ad in KART_DUGMELERI:
            d = QPushButton(ad)
            d.setObjectName(f"kocKapi_{anahtar}")
            d.setCursor(Qt.PointingHandCursor)
            d.setStyleSheet(self._ikincil_stil())
            d.clicked.connect(lambda _=False, a=anahtar, b=b: self._kart_yaniti(b, a))
            satir.addWidget(d)
            b.dugmeler[anahtar] = d
            if anahtar == "her_zaman" and b.kart.get("tek_sefer"):
                d.setVisible(False)             # yalniz bu tiklama sorulur: kalici "bir daha sorma" yok
        satir.addStretch(1)
        dikey.addLayout(satir)
        b.widget, b.etiket = cerceve, lbl
        self.bekleyenler.append(b)
        self.balonlar.append(("kapi", b.kart.get("metin") or ""))
        self._hazir_guncelle()
        self._satir(cerceve)

    def _kart_yaniti(self, b, sonuc):
        b.yanitla(sonuc)
        self._kart_kapat(b)

    def _kart_kapat(self, b):
        if b in self.bekleyenler:
            self.bekleyenler.remove(b)
        for d in getattr(b, "dugmeler", {}).values():
            try:
                d.setEnabled(False)
            except RuntimeError:
                pass
        etiket = getattr(b, "etiket", None)
        if etiket is not None:
            try:
                etiket.setText(f"{b.kart.get('metin') or ''}\n→ {KART_SONUC_METINLERI.get(b.sonuc, '')}")
            except RuntimeError:
                pass
