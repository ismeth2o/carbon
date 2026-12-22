"""Uygulama simgesi: dosya depoda, her boyutta okunur; gorev cubugu kimligi hatasi acilisi durdurmaz."""
import struct

import pytest

from core import uygulama_simgesi as us


def test_simge_kucukten_buyuge_boyutlari_icerir():
    veri = us.SIMGE_YOLU.read_bytes()
    _, tur, sayi = struct.unpack("<HHH", veri[:6])
    boyutlar = {veri[6 + 16 * i] or 256 for i in range(sayi)}
    assert tur == 1 and {16, 32, 48, 256} <= boyutlar


def test_qt_simgeyi_acar(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    renk = QIcon(str(us.SIMGE_YOLU)).pixmap(48, 48).toImage().pixelColor(24, 10)
    assert app is not None and renk.blue() > renk.red() + 60                     # kobalt halka


def test_kimlik_yalniz_windowsta_ve_hata_durdurmaz():
    verilen = []
    assert us.kimlik_ver("linux", verilen.append) is False and verilen == []
    assert us.kimlik_ver("win32", verilen.append) is True and verilen == [us.KIMLIK]

    def bozuk(_):
        raise OSError("yok")
    assert us.kimlik_ver("win32", bozuk) is False
