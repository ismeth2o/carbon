"""Molalar sayfasinin olcu / metin sabitleri, stil sayfasi ve kucuk yardimcilari."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

from ui.tokens import COLORS as C, TYPO, DURUM_MOLA_YAZI, DURUM_ASIM_YAZI, kart_qss


DAR = 820            # bunun altinda: metrikler 2 sutun, govde alt alta
SAG_SUTUN = 288
ICERIK_AZAMI = 1200
HAREKET_SINIRI = 100
SUZGECLER = [("tumu", "Tümü"), ("kazanilan", "Kazanılan"), ("kullanilan", "Kullanılan"),
             ("ihtiyac", "İhtiyaç"), ("ceza", "Ceza")]
CEZA_IPUCU = ("Mola dışında geçen süre ders katsayısıyla çarpılıp "
              "bakiyeden düşülür. Bakiye yetmezse fark borç olarak yazılır.")
SATIR_RENK = {"mola": DURUM_MOLA_YAZI, "asim": DURUM_ASIM_YAZI, "ikincil": C["text_secondary"], "birincil": C["text_primary"]}
F = TYPO["family"]
PAGE_QSS = f"""
BreaksPage {{ background: {C['bg_window']}; }}
BreaksPage QLabel {{ background: transparent; color: {C['text_primary']}; font-family: {F}; font-size: 13px; }}
BreaksPage QWidget#tp {{ background: transparent; }}
QLabel#mlBaslik {{ font-size: 20px; font-weight: 600; }}
QLabel#mlAltBaslik {{ font-size: 13px; color: {C['text_secondary']}; }}
QLabel#mlKartBaslik {{ font-size: 14px; font-weight: 600; }}
QLabel#mlEtiket {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#mlSatirAltAsim {{ font-size: 12px; color: {DURUM_ASIM_YAZI}; }}
QLabel#mlGunBas {{ font-size: 12px; font-weight: 600; color: {C['text_secondary']}; }}
QLabel#mlDeger {{ font-size: 24px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#mlSatirAd {{ font-size: 13px; }}
QLabel#mlMiktar {{ font-size: 13px; font-weight: 600; }}
QLabel#mlBosBaslik {{ font-size: 14px; font-weight: 600; }}
QFrame#mlKart {{ {kart_qss()} }}
QFrame#mlAyirici {{ background: {C['border']}; border: none; }}
QFrame#mlSimgeKutu {{ background: {C['bg_hover']}; border: none; border-radius: 6px; }}
QWidget#mlSatir {{ background: transparent; border-radius: 8px; }}
QWidget#mlSatir:hover {{ background: {C['bg_hover']}; }}
QFrame#mlSeg {{ background: {C['bg_sidebar']}; border: 1px solid {C['ink']}; border-radius: 15px; }}
QPushButton#mlSegDugme {{
    background: transparent; color: {C['text_primary']}; border: none; border-radius: 13px;
    min-height: 28px; max-height: 28px; padding: 0 12px; font-family: {F}; font-size: 13px;
}}
QPushButton#mlSegDugme:hover {{ color: {C['text_primary']}; }}
QPushButton#mlSegDugme:checked {{ background: {C['ink']}; color: {C['ink_yazi']}; font-weight: 600; }}
QPushButton#mlCip {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['text_secondary']}; border-radius: 14px;
    min-height: 28px; max-height: 28px; padding: 0 10px; font-family: {F}; font-size: 12px;
}}
QPushButton#mlCip:hover {{ background: {C['fill_hover']}; color: {C['text_primary']}; }}
QPushButton#mlCip:checked {{ background: {C['ink']}; color: {C['ink_yazi']}; border-color: {C['ink']}; }}
QPushButton#mlCip:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border']}; }}
QPushButton#mlIkincil {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']}; border-radius: 12px;
    min-height: 32px; max-height: 32px; padding: 0 14px; font-family: {F}; font-size: 13px;
}}
QPushButton#mlIkincil:hover {{ background: {C['fill_hover']}; }}
QPushButton#mlIkincil:pressed {{ background: {C['fill_pressed']}; }}
QPushButton#mlIkincil:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; border-color: {C['border_strong']}; }}
BreaksPage QDoubleSpinBox {{
    background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']}; border-radius: 8px;
    padding: 0 12px; font-family: {F}; font-size: 13px;
}}
BreaksPage QDoubleSpinBox::up-button, BreaksPage QDoubleSpinBox::down-button {{ width: 0px; border: none; }}
BreaksPage QDoubleSpinBox:focus {{ border: 1px solid {C['focus']}; }}
BreaksPage QDoubleSpinBox:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; }}
BreaksPage QComboBox {{
    background: {C['fill']}; color: {C['text_primary']}; border: 1px solid {C['ink']}; border-radius: 8px;
    min-height: 30px; max-height: 30px; padding: 0 10px 0 12px; font-family: {F}; font-size: 13px;
}}
BreaksPage QComboBox:focus {{ border: 1px solid {C['focus']}; }}
BreaksPage QComboBox:disabled {{ background: {C['disabled_bg']}; color: {C['disabled_text']}; }}
BreaksPage QComboBox::drop-down {{ border: none; width: 20px; }}
BreaksPage QComboBox QAbstractItemView {{
    background: {C['bg_sidebar']}; color: {C['text_primary']}; border: 1px solid {C['ink']};
    selection-background-color: {C['menu_secili']}; selection-color: {C['text_primary']}; outline: 0; padding: 4px;
}}
BreaksPage QScrollArea {{ background: transparent; border: none; }}
BreaksPage QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
BreaksPage QScrollBar::handle:vertical {{ background: {C['border_strong']}; border-radius: 3px; min-height: 28px; }}
BreaksPage QScrollBar::add-line, BreaksPage QScrollBar::sub-line {{ width: 0px; height: 0px; }}
BreaksPage QScrollBar::add-page, BreaksPage QScrollBar::sub-page {{ background: transparent; }}
"""


def _renk_noktasi(renk):
    pm = QPixmap(10, 10)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(renk))
    p.drawEllipse(QRectF(1, 1, 8, 8))
    p.end()
    return QIcon(pm)


class _SatirSayaci:
    """Eski testler icin uyum: tab_earned_table.table.rowCount() -> suzgecteki kayit sayisi."""

    def __init__(self, sayac):
        self.table = self
        self._sayac = sayac

    def rowCount(self):  # noqa: N802 - Qt adiyla uyum
        return self._sayac()
