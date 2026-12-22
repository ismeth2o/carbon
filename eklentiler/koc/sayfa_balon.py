"""Koc sayfasinin sohbet balonlari, gunluge ekleme dugmesi, oneri karti ve stil parcalari."""
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.tokens import COLORS, DURUM, RADIUS, SPACING, TYPO
from ui.duz_metin import ipucu_ayarla
from .sayfa_sabitleri import GIRIS_MESAJI, CIP_YUKSEKLIK, BALON_EN_AZ, GUNLUK_ETIKETLERI


class SohbetBalonlari:
    """KocSayfasi'na karistirilir: sohbet gorunumu."""

    @staticmethod
    def _ikincil_stil(pill=False):
        r = RADIUS["pill"] if pill else RADIUS["sm"]
        return (f"QPushButton {{ background: transparent; color: {COLORS['text_secondary']}; "
                f"border: 1px solid {COLORS['border']}; border-radius: {r}px; padding: 6px {SPACING['sm']}px; "
                f"font-size: {TYPO['size_label']}px; }} "
                f"QPushButton:hover {{ background: {COLORS['bg_hover']}; color: {COLORS['text_primary']}; }} "
                f"QPushButton:disabled {{ color: {COLORS['disabled_text']}; }}")

    @staticmethod
    def _cip_stili():
        r = CIP_YUKSEKLIK // 2
        return (f"QPushButton {{ background: {COLORS['fill']}; color: {COLORS['text_secondary']}; border: none; "
                f"border-radius: {r}px; padding: 0 {SPACING['sm']}px; font-size: {TYPO['size_label']}px; }} "
                f"QPushButton:hover {{ background: {COLORS['fill_hover']}; color: {COLORS['text_primary']}; }} "
                f"QPushButton:pressed {{ background: {COLORS['fill_pressed']}; }} "
                f"QPushButton:disabled {{ color: {COLORS['disabled_text']}; }}")

    def sohbet_bos_mu(self):
        """Yalniz acilis mesaji varsa sohbet bostur."""
        return all(k == "koc" and m == GIRIS_MESAJI for k, m in self.balonlar)

    def _hazir_guncelle(self):
        if hasattr(self, "hazir_alani"):
            self.hazir_alani.setVisible(self.sohbet_bos_mu())

    # ---- balonlar
    def _satir(self, widget, sag=False):
        satir = QHBoxLayout()
        satir.setContentsMargins(0, 0, 0, 0)
        if sag:
            satir.addStretch(1)
        satir.addWidget(widget)
        if not sag:
            satir.addStretch(1)
        self.sohbet.insertLayout(self.sohbet.count() - 1, satir)
        QTimer.singleShot(0, self._alta_kaydir)

    def _alta_kaydir(self):
        try:
            sb = self.kaydirma.verticalScrollBar()
            sb.setValue(sb.maximum())
        except RuntimeError:
            pass

    def _balon_ekle(self, metin, kim, gunluge=False):
        """kim: 'kullanici' | 'koc' | 'hata'. gunluge: Koc cevabinin altina "Günlüğe ekle" dugmesi (gunluk_fn varsa)."""
        lbl = QLabel(metin)
        lbl.setTextFormat(Qt.PlainText)
        lbl.setWordWrap(True)
        lbl.setMaximumWidth(560)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl.setObjectName({"kullanici": "kocBalonKullanici", "koc": "kocBalonKoc", "hata": "kocBalonHata"}[kim])
        if kim == "kullanici":
            zemin, renk, kenar = COLORS["accent_btn"], COLORS["accent_text"], COLORS["accent_btn"]
        elif kim == "hata":
            zemin, renk, kenar = COLORS["bg_window"], COLORS["text_primary"], DURUM["hata"]
        else:
            zemin, renk, kenar = COLORS["bg_selected"], COLORS["text_primary"], COLORS["bg_selected"]
        lbl.setStyleSheet(f"QLabel {{ background: {zemin}; color: {renk}; border: 1px solid {kenar}; "
                          f"border-radius: {RADIUS['lg']}px; padding: {SPACING['sm']}px {SPACING['md']}px; "
                          f"font-size: {TYPO['size_body']}px; }}")
        lbl.setMinimumWidth(self._balon_en_az(lbl, metin))
        self.balonlar.append((kim, metin))
        self._hazir_guncelle()
        if gunluge and kim == "koc" and self._gunluk_fn is not None:
            kutu = QWidget()
            kutu.setStyleSheet("background: transparent;")
            dv = QVBoxLayout(kutu)
            dv.setContentsMargins(0, 0, 0, 0)
            dv.setSpacing(SPACING["xxs"])
            dv.addWidget(lbl)
            dv.addWidget(self._gunluk_dugmesi(metin), 0, Qt.AlignLeft)
            self._satir(kutu)
        else:
            self._satir(lbl, sag=(kim == "kullanici"))
        return lbl

    @staticmethod
    def _balon_en_az(lbl, metin):
        """Sarilan QLabel cok dar kirilmasin: metnin tek satir genisligi kadar, en fazla BALON_EN_AZ."""
        from PySide6.QtGui import QFontMetrics
        yazi = lbl.font()
        yazi.setPixelSize(TYPO["size_body"])      # stil sayfasindaki boy (fontMetrics henuz onu yansitmaz)
        fm = QFontMetrics(yazi)
        en_uzun = max((fm.horizontalAdvance(s) for s in str(metin).split("\n")), default=0)
        dolgu = 2 * SPACING["md"] + 2 + SPACING["xs"]
        return min(en_uzun + dolgu, BALON_EN_AZ)

    @staticmethod
    def _gunluk_stili():
        return (f"QPushButton {{ background: transparent; color: {COLORS['text_secondary']}; border: none; "
                f"border-radius: {RADIUS['btn_sm']}px; padding: 2px {SPACING['xs']}px; "
                f"font-size: {TYPO['size_hint']}px; }} "
                f"QPushButton:hover {{ background: {COLORS['fill_hover']}; color: {COLORS['text_primary']}; }} "
                f"QPushButton:pressed {{ background: {COLORS['fill_pressed']}; }} "
                f"QPushButton:disabled {{ color: {COLORS['text_muted']}; }}")

    def _gunluk_dugmesi(self, metin):
        b = QPushButton(GUNLUK_ETIKETLERI["ekle"])
        b.setObjectName("kocGunlugeEkle")
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet(self._gunluk_stili())
        b.setToolTip("Bu cevabı bugünün günlük notuna ekle.")
        b.clicked.connect(lambda _=False, b=b, m=metin: self.gunluge_ekle(b, m))
        self.gunluk_dugmeleri.append(b)
        return b

    def gunluge_ekle(self, dugme, metin):
        """Kullanici basinca: metni bugunun gunluk notuna ekletir; basaridan sonra dugme kapanir (cift ekleme yok)."""
        if not dugme.isEnabled():
            return None
        dugme.setEnabled(False)
        try:
            sonuc = self._gunluk_fn(metin)
        except Exception:                       # noqa: BLE001 - eklenemezse tekrar denenebilir
            logging.getLogger("derstakip.eklenti.koc").exception("günlüğe eklenemedi")      # ayrinti yalniz kayda
            dugme.setText(GUNLUK_ETIKETLERI["hata"])
            ipucu_ayarla(dugme, "Günlüğe yazılamadı; ayrıntı kayıt dosyasında. Tekrar deneyebilirsin.")
            dugme.setEnabled(True)
            return "hata"
        dugme.setText(GUNLUK_ETIKETLERI["zaten" if sonuc == "zaten" else "eklendi"])
        dugme.setToolTip("")
        return sonuc

    def _oneri_karti(self, metin, kim="oneri"):
        k = QLabel(metin)
        k.setObjectName("kocOneriKarti")
        k.setWordWrap(True)
        k.setTextFormat(Qt.PlainText)
        k.setMaximumWidth(560)
        k.setStyleSheet(f"QLabel {{ background: transparent; color: {COLORS['text_secondary']}; "
                        f"border: 1px solid {COLORS['border']}; border-radius: {RADIUS['md']}px; "
                        f"padding: {SPACING['xs']}px {SPACING['sm']}px; font-size: {TYPO['size_label']}px; }}")
        self.balonlar.append((kim, metin))
        self._hazir_guncelle()
        self._satir(k)

    def _hata_goster(self, metin):
        self._balon_ekle(metin, "hata")
