"""Kullanici / esitleme kaynakli adlar (ders, gorev, site, eklenti, telefon) ekranda HTML olarak yorumlanmaz.

QLabel ve ipuclari varsayilan Qt.AutoText ile `<b>`, `<img src=..>` iceren metni zengin metin sayar. Bu testler
gercek pencereyi ve diyaloglari kotu adlarla kurar, tum etiketleri gezer: kotu adi tasiyan hicbir etiket zengin
metin bicimiyle gosterilmemeli, hicbir ipucunda ham etiket kalmamali."""
import os
import sys
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QWidget

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.duz_metin import duz_etiket, html_kacis, ipucu_ayarla, ipucu_metni

KOTU = "<b>KALIN</b><img src='x.png'>"
HAM = "<b>KALIN"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


def _ihlaller(kok_listesi):
    """Ham kotu adi tasiyip duz metin olmayan etiketler + ham etiket tasiyan ipuclari."""
    kotu = []
    for kok in kok_listesi:
        adaylar = kok.findChildren(QWidget) + [kok]
        for w in adaylar:
            if isinstance(w, QLabel) and HAM in w.text() and w.textFormat() != Qt.PlainText:
                kotu.append(("etiket", w.objectName(), w.text()[:60]))
            if HAM in (w.toolTip() or ""):
                kotu.append(("ipucu", w.objectName(), w.toolTip()[:60]))
    return kotu


def _servisler(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    ders = s.courses.create(KOTU, "#38bdf8")
    s.daily_log.add_task("2026-12-01", KOTU + " görev", ders["id"])
    oturum = s.work.start(ders["id"])
    clock.set_fake(datetime(2026, 12, 1, 10, 30, 0, tzinfo=timezone(timedelta(hours=3))))
    s.work.stop(oturum["id"])
    s.notifications.create("bilgi", "system", KOTU + " başlık", message=KOTU + " mesaj")
    return s


def test_yardimcilar_duz_metin_uretir(app):
    lbl = duz_etiket(KOTU, ad="x", sar=True)
    assert lbl.textFormat() == Qt.PlainText and lbl.text() == KOTU and lbl.wordWrap()
    # ipucu: HTML gibi gorunen metin kacirilir (ekranda harfi harfine gorunur), duz metin aynen kalir
    assert HAM not in ipucu_metni(KOTU) and "&lt;b&gt;KALIN" in ipucu_metni(KOTU)
    assert ipucu_metni("Kimya · 30 dk") == "Kimya · 30 dk"
    assert ipucu_metni(None) == ""
    w = QWidget()
    ipucu_ayarla(w, KOTU)
    assert HAM not in w.toolTip()
    assert html_kacis("<a href='x'>&") == "&lt;a href=&#x27;x&#x27;&gt;&amp;"


def test_tum_sayfalarda_kotu_ad_zengin_metin_olarak_gosterilmez(tmp_path, app):
    from ui.main_window import MainWindow
    s = _servisler(tmp_path)
    w = MainWindow(s)
    try:
        w.show()
        for i in range(w.stack.count()):          # her sayfayi gorunur yap (tembel kurulan icerik dolsun)
            w.sidebar.setCurrentRow(i)
            app.processEvents()
        # kotu adin gercekten ekrana geldigini dogrula (yoksa test bos gecerdi)
        gorunen = [l for l in w.findChildren(QLabel) if HAM in l.text()]
        assert len(gorunen) >= 5
        assert _ihlaller(app.topLevelWidgets()) == []
    finally:
        w.close()


def test_diyaloglar_ders_adini_duz_metin_gosterir(app):
    from ui.dialogs.niyet_dialog import NiyetDialog
    from ui.dialogs.oturum_sonu import OturumSonuDialog
    from ui.masaya_oturdum_karti import KoseKarti
    n = NiyetDialog(KOTU)
    o = OturumSonuDialog(ders_adi=KOTU, net_sn=1800, koc_cumlesi=KOTU + " koç")
    k = KoseKarti(lambda *a: None, lambda *a: None)
    k.goster(KOTU + " telefondan", 1)              # telefondan gelen ders adi
    try:
        for d in (n, o, k):
            assert any(HAM in l.text() for l in d.findChildren(QLabel))
        assert _ihlaller([n, o, k]) == []
    finally:
        for d in (n, o, k):
            d.close()


def test_eklenti_satiri_ad_ve_aciklamayi_duz_metin_gosterir(app, tmp_path):
    from core import eklenti_yukleyici as ey
    from ui.eklenti_ayarlari import EklentiSatiri

    class _Yukleyici:
        def etkin_mi(self, kimlik): return False
        def onayli_izinler(self, kimlik): return []
        def hatalar(self, kimlik): return [KOTU + " hata"]

    bilgi = ey.EklentiBilgisi(kimlik="kotu", yol=tmp_path, ad=KOTU, surum="1", aciklama=KOTU + " açıklama",
                              hata=KOTU + " hata")
    satir = EklentiSatiri(_Yukleyici(), bilgi)
    assert any(HAM in l.text() for l in satir.findChildren(QLabel))
    assert _ihlaller([satir]) == []
