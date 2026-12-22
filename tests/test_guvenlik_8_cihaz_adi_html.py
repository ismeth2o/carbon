"""Guvenlik 8: telefondan gelen cihaz adi PC'deki Telefon kartinda HTML olarak yorumlaniyordu.

Eslesme istegindeki cihaz_adi (henuz onaylanmamis, herhangi bir yerel ag cihazindan) "<img src=...>" ya da
"<a href=...>" icerebilir; QLabel'in AutoText bicimi bunu zengin metin olarak cizer. Karttaki tum etiketler duz metin.
"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt                                                        # noqa: E402
from PySide6.QtWidgets import QLabel                                                 # noqa: E402

from eklentiler.telefon_esitleme.gorunum import TelefonKarti, aday_metni            # noqa: E402
from tests.test_telefon_esitleme import Ayar, _den, app                             # noqa: E402,F401

KOTU = '<b>Telefon</b><img src="file:///C:/x.png"><a href="https://ornek.com">tikla</a>'


def test_karttaki_tum_etiketler_duz_metin(app):
    d = _den(app, Ayar())
    k = TelefonKarti(d)
    try:
        etiketler = k.findChildren(QLabel)
        assert etiketler and all(l.textFormat() == Qt.PlainText for l in etiketler)
        k.lbl_aday.setText(aday_metni({"ad": KOTU, "ip": "192.168.1.5"}))
        assert KOTU in k.lbl_aday.text() and k.lbl_aday.textFormat() == Qt.PlainText
        assert k.lbl_esli.textFormat() == Qt.PlainText
    finally:
        k.deleteLater()
