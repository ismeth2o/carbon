"""Kosedeki Koç dugmesi: sohbet balonu (secenek B, uc nokta) + yeni yanit bildirim noktasi."""
import inspect
import re

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QObject, QPointF, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from ui import koc_kapisi as kk
from ui.tokens import COLORS, SIZES


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class SahteKapi(QObject):
    """KocKutusu.kapi_bagla'nin bekledigi en kucuk arayuz (eklenti yuklu, claude var)."""
    soru_gitti = Signal(str)
    yanit_geldi = Signal(str, str)
    durum_degisti = Signal()

    def etkin_mi(self):
        return True

    def kapali_metni(self):
        return ""

    def claude_var_mi(self):
        return True

    def mesgul_mu(self):
        return False


@pytest.fixture
def kose(app):
    ev = QWidget()
    ev.resize(800, 600)
    kapi = SahteKapi()
    k = kk.KocKosesi(ev, kapi_fn=lambda: kapi)
    ev.show()
    app.processEvents()
    yield k, kapi, ev
    ev.close()
    ev.deleteLater()


def _renk(img, x, y):
    return QColor(img.pixel(x, y)).name().lower()


def test_balon_qpushbutton_olcu_konum_ayni(kose):
    k, _, ev = kose
    d = k.dugme
    assert isinstance(d, kk.KocBalonu) and isinstance(d, QPushButton)
    assert d.isCheckable() and d.objectName() == "kocDugmesi"
    s, b = SIZES["koc_dugme"], SIZES["kose_bosluk"]
    assert d.width() == s and d.height() == s
    assert d.geometry().right() == ev.width() - b - 1 and d.geometry().bottom() == ev.height() - b - 1
    assert d.toolTip() == "Koç ile konuş" and d.accessibleName() == "Koç ile konuş"


def test_balon_sekli_govde_ve_kuyruk(app):
    yol = kk.KocBalonu._yol_kur(SIZES["koc_dugme"])
    assert yol.contains(QPointF(20, 16))                 # govde ortasi
    assert yol.contains(QPointF(30, 34))                 # kuyruk ici (govde altinda)
    assert not yol.contains(QPointF(5, 37))              # sol alt bos (kuyruk sagda)
    assert not yol.contains(QPointF(1, 1))               # yuvarlak kose disi
    r = yol.boundingRect()
    assert r.left() == pytest.approx(0.5) and r.top() == pytest.approx(0.5)
    assert r.right() == pytest.approx(39.5) and r.bottom() == pytest.approx(39.5)


def test_haller_renk_secimi(kose, monkeypatch):
    d = kose[0].dugme
    d.clearFocus()
    assert d.renkler() == ("bg_selected", "border")
    monkeypatch.setattr(d, "underMouse", lambda: True)
    assert d.renkler() == ("fill_hover", "border")
    d.setDown(True)
    assert d.renkler() == ("fill_pressed", "border")      # basili > uzerine gelince
    d.setDown(False)
    monkeypatch.setattr(d, "underMouse", lambda: False)
    d.setChecked(True)
    assert d.renkler() == ("fill_hover", "text_secondary")
    monkeypatch.setattr(d, "hasFocus", lambda: True)
    assert d.renkler() == ("fill_hover", "focus")         # odak yalniz cizgiyi ezer
    d.setDown(True)
    assert d.renkler() == ("fill_pressed", "focus")
    d.setDown(False)
    d.setChecked(False)


def test_cizim_uc_nokta_ve_govde_renkleri(kose):
    d = kose[0].dugme
    d.clearFocus()
    img = d.grab().toImage()
    for x in kk.KocBalonu.NOKTALAR:
        assert _renk(img, int(x), 16) == COLORS["text_primary"].lower()
    assert _renk(img, 8, 26) == COLORS["bg_selected"].lower()       # govde dolgusu (noktalar disi)
    assert _renk(img, 34, 6) == COLORS["bg_selected"].lower()       # bildirim yokken rozet yok


def test_yeni_yanit_bildirimi_panel_kapaliyken(kose):
    k, kapi, _ = kose
    d = k.dugme
    assert not d.bildirim() and d.accessibleDescription() == ""
    kapi.yanit_geldi.emit("koc", "Merhaba")
    assert d.bildirim() and d.accessibleDescription() == "Yeni yanıt var"
    img = d.grab().toImage()
    assert _renk(img, 34, 6) == COLORS["accent"].lower()
    k.ac()                                                # panel acilinca soner
    assert k.acik_mi() and not d.bildirim() and d.accessibleDescription() == ""
    assert d.toolTip() == "Koç panelini kapat (Esc)"
    kapi.yanit_geldi.emit("koc", "Panel acikken")         # panel acikken yanmaz
    assert not d.bildirim()
    k.kapat()
    assert d.toolTip() == "Koç ile konuş"
    kapi.yanit_geldi.emit("oneri", "Öneri notu")
    assert d.bildirim()


def test_hata_ve_bilgi_bildirim_yakmaz(kose):
    k, kapi, _ = kose
    kapi.yanit_geldi.emit("hata", "olmadi")
    kapi.yanit_geldi.emit("bilgi", "iptal")
    assert not k.dugme.bildirim()


def test_koc_sayfasi_acikken_bildirim_yok_odakta_kalir(kose):
    k, kapi, _ = kose
    kapi.yanit_geldi.emit("koc", "x")
    k.gizle("koc_sayfasi", True)                          # Koç sayfasi acildi: yanit orada gorunuyor
    assert not k.dugme.bildirim()
    kapi.yanit_geldi.emit("koc", "y")
    assert not k.dugme.bildirim()
    k.gizle("koc_sayfasi", False)
    k.gizle("odak", True)
    kapi.yanit_geldi.emit("koc", "z")                     # odak modunda gizli: nokta beklesin
    k.gizle("odak", False)
    assert k.dugme.bildirim()

