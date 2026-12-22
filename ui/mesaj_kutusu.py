"""Mesaj kutularinin tek yeri: metin her zaman DUZ metin, hata ayrintisi yalniz kayda.

`QMessageBox.information/warning/critical` statik islevleri metni `Qt.AutoText` ile gosterir: kullanicinin yazdigi
bir ders adi ("<b>x</b>") HTML olarak yorumlanir. Hata kutularina da ham istisna metni (cogu Ingilizce, teknik)
konuyordu. Buradaki yardimcilar:

- HTML gibi gorunen metni kacirir (ad, site, gorev adlari harfi harfine gorunur; duz metin aynen kalir),
- `hata(...)` cagrildigi anda islenmekte olan istisnayi (varsa) yigin iziyle `kayitlar/carbon.log`'a yazar;
  kullaniciya yalniz verilen sakin Turkce metin gorunur.

Statik QMessageBox islevleri kullanilir (testler bunlari yamalayip metni yakalar).
"""
import logging
import sys

from PySide6.QtGui import Qt
from PySide6.QtWidgets import QMessageBox

from ui.duz_metin import html_kacis

_log = logging.getLogger("derstakip.ui.mesaj_kutusu")


def guvenli_metin(metin):
    """Mesaj kutusu metni: HTML gibi gorunen metin kacirilir (ekranda harfi harfine gorunur); duz metin aynen kalir."""
    metin = "" if metin is None else str(metin)
    if Qt.mightBeRichText(metin):
        return "<p>" + html_kacis(metin).replace("\n", "<br>") + "</p>"
    return metin


def bilgi(parent, baslik, metin):
    return QMessageBox.information(parent, str(baslik), guvenli_metin(metin))


def uyari(parent, baslik, metin):
    return QMessageBox.warning(parent, str(baslik), guvenli_metin(metin))


def hata(parent, baslik, metin, ayrinti=None):
    """Kullaniciya sakin bir metin; islenmekte olan istisna (ya da `ayrinti`) yalniz kayda yazilir.
    Baslik "Hata" degil, olan seyi soyler (orn. "Kaydedilemedi")."""
    if sys.exc_info()[0] is not None:
        _log.error("%s: %s", baslik, metin, exc_info=True)
    elif ayrinti is not None:
        _log.error("%s: %s (%s)", baslik, metin, ayrinti)
    return QMessageBox.critical(parent, str(baslik), guvenli_metin(metin))


def soru(parent, baslik, metin, varsayilan_evet=False):
    """Evet/Hayir; True = Evet. Varsayilan dugme Hayir (yanlislikla onay olmasin)."""
    varsayilan = QMessageBox.Yes if varsayilan_evet else QMessageBox.No
    r = QMessageBox.question(parent, str(baslik), guvenli_metin(metin), QMessageBox.Yes | QMessageBox.No, varsayilan)
    return r == QMessageBox.Yes
