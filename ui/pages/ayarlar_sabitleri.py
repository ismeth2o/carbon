"""Ayarlar sayfasinin olcu sabitleri, tema notu ve stil sayfasi."""
from PySide6.QtCore import Qt

from ui.tokens import COLORS as _C, RADIUS as _R


_ICERIK_GENISLIK = 640    # okunakli satir boyu (mevcut kural)
_SUTUN_GENISLIK = 200     # kategori sutunu
_VURGU_MS = 1500          # aramadan gelinen satirin vurgu suresi
_ROL = Qt.UserRole + 1    # liste ogesi verisi: ("kategori", kimlik) | ("sonuc", kimlik, widget)
TEMA_NOTU = "Tema kaydedildi. Yeni tema uygulamayı yeniden açınca gelir."
_QSS = f"""
QFrame#ayarKategoriSutun {{ background: {_C["bg_sidebar"]}; border: none; border-right: 1px solid {_C["border"]}; }}
QFrame#ayarKategoriSutun QWidget {{ background: transparent; }}
QFrame#ayarKategoriSutun QLineEdit#ayarArama {{ background: {_C["bg_input"]}; }}
QLabel#ayarSutunBaslik {{ font-size: 15px; font-weight: 600; color: {_C["text_primary"]}; }}
QLineEdit#ayarArama {{
    background: {_C["bg_input"]}; border: 1px solid {_C["border_strong"]}; border-radius: {_R["sm"]}px;
    min-height: 30px; max-height: 30px; padding: 0 8px; font-size: 13px; color: {_C["text_primary"]};
}}
QLineEdit#ayarArama:focus {{ border: 1px solid {_C["focus"]}; }}
QListWidget#ayarKategoriler {{ background: transparent; border: none; outline: 0; }}
QListWidget#ayarKategoriler::item {{
    background: transparent; border: none; border-radius: {_R["sm"]}px; padding: 0 12px; margin: 1px 0;
    color: {_C["text_secondary"]}; font-size: 13px;
}}
QListWidget#ayarKategoriler::item:hover {{ background: {_C["bg_hover"]}; color: {_C["text_primary"]}; }}
QListWidget#ayarKategoriler::item:selected {{ background: {_C["bg_selected"]}; color: {_C["text_primary"]};
    border: none; font-weight: 600; }}
QListWidget#ayarKategoriler::item:disabled {{ background: transparent; color: {_C["text_secondary"]}; }}
QFrame#ayarAyrac {{ background: {_C["border"]}; border: none; }}
QWidget#ayarSonuc, QWidget#ayarAyracKap {{ background: transparent; }}
QLabel#ayarSonucAd {{ font-size: 13px; color: {_C["text_primary"]}; background: transparent; }}
QLabel#ayarSonucKat {{ font-size: 12px; color: {_C["text_secondary"]}; background: transparent; }}
QLabel#ayarDegisiklik {{ font-size: 13px; color: {_C["text_secondary"]}; }}
QLabel#ayarSonucYok {{ font-size: 12px; color: {_C["text_secondary"]}; }}
QLabel#ayarKategoriBaslik {{ font-size: 24px; font-weight: 600; color: {_C["text_primary"]}; }}
QLabel#ayarBolumBasligi {{ font-size: 15px; font-weight: 600; color: {_C["text_primary"]}; }}
QFrame#ayarKaydetCubugu {{ border: none; border-top: 1px solid {_C["border"]}; }}
QFrame#ayarGrup QWidget#temaSec {{ background: {_C["bg_sidebar"]}; border: 1px solid {_C["ink"]}; border-radius: 14px; }}
QFrame#ayarGrup QPushButton#temaSecOge {{
    background: transparent; color: {_C["text_primary"]}; border: 1px solid transparent; border-radius: 12px;
    padding: 0 14px; min-height: 26px; max-height: 26px; font-size: 13px; font-weight: 400;
}}
QFrame#ayarGrup QPushButton#temaSecOge:hover {{ background: {_C["bg_hover"]}; }}
QFrame#ayarGrup QPushButton#temaSecOge:checked {{ background: {_C["ink"]}; color: {_C["ink_yazi"]}; font-weight: 600; }}
QFrame#ayarGrup QPushButton#temaSecOge:focus {{ border: 1px solid {_C["focus"]}; }}
QLabel#temaNotu {{ font-size: 12px; color: {_C["text_secondary"]}; }}
"""
