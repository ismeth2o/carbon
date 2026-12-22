"""Kullanici / esitleme kaynakli metni Qt'de duz metin olarak gostermenin tek yeri.

QLabel ve ipuclari (tooltip) varsayilan olarak `Qt.AutoText` kullanir: metin `<b>`, `<img src=..>`, `<a href>` gibi
etiket iceriyorsa HTML olarak yorumlanir (yerel resim yuklenebilir, duzen bozulur). Ders, gorev, site, eklenti ve
telefondan gelen adlar bu yuzden her zaman buradaki yardimcilardan gecer:

- `duz_etiket(metin)`: duz metin bicimli yeni QLabel
- `duz_yap(lbl)`: var olan QLabel'i duz metne cevirir (zincirleme icin etiketi dondurur)
- `ipucu_ayarla(widget, metin)`: ipucunu duz metin olarak ayarlar
- `html_kacis(metin)`: bilerek zengin metin kurulan yerde (renkli nokta + ad gibi) adi kacirir
"""
from html import escape as _escape

from PySide6.QtCore import Qt
from PySide6.QtGui import Qt as _GuiQt
from PySide6.QtWidgets import QLabel


def duz_yap(lbl):
    lbl.setTextFormat(Qt.PlainText)
    return lbl


def duz_etiket(metin="", ad=None, sar=False):
    lbl = QLabel(str(metin) if metin is not None else "")
    lbl.setTextFormat(Qt.PlainText)
    if ad:
        lbl.setObjectName(ad)
    lbl.setWordWrap(sar)
    return lbl


def ipucu_metni(metin):
    """Ipucu icin guvenli metin: HTML gibi gorunen metin kacirilip <p> icine alinir (ekranda harfi harfine gorunur);
    duz metin oldugu gibi kalir (gorunus degismez)."""
    metin = "" if metin is None else str(metin)
    if _GuiQt.mightBeRichText(metin):
        return _GuiQt.convertFromPlainText(metin)
    return metin


def ipucu_ayarla(widget, metin):
    widget.setToolTip(ipucu_metni(metin))


def html_kacis(metin):
    return _escape("" if metin is None else str(metin), quote=True)
