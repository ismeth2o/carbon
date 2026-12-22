"""Kalite: cekirdek ui eklemeleri (RingTimer kalkan/gecici, baslik_ogesi_ekle) ve Koç balonu.
Eskiden depo DISINDAKI bir yedek klasorundeki (../otomatik_20261204-174437) eski kod yuklenip karsilastirilirdi; yalniz
gelistiricinin bilgisayarinda kosuyordu. Artik karsilastirma, hic kalkan/bildirim gormemis taze bir RingTimer ile
(iz birakmama) ve Koç kosesinin acik beklenen davranisiyla yapilir.
Gercek derslik.db'ye dokunulmaz (MainWindow gecici veritabaniyla kurulur)."""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QToolTip, QWidget

from ui import components, koc_kapisi as kk
from ui.pages.ana import ana_gorunum as ag
from ui.tokens import SIZES

KOK = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _resim(w):
    return w.grab().toImage()


# ------------------------------------------------------------------ RingTimer
DURUMLAR = [
    dict(durum="BOS"),
    dict(durum="BOS", renk="#38bdf8"),
    dict(durum="CALISMA", progress=40, renk="#202020", alt="Kimya"),
    dict(durum="DURAKLAMA", progress=10),
    dict(durum="MOLA", progress=0, alt="Mola"),
    dict(durum="ASIM", progress=100, alt="Çok uzun bir ders adı ki alt satıra sığmasın diye yazıldı"),
]


def _ayarla(r, d):
    r.set_durum(d["durum"])
    r.set_progress(d.get("progress", 0))
    r.set_ders_rengi(d.get("renk"))
    r.set_time("12:34")
    if "alt" in d:
        r.set_subtitle(d["alt"])


@pytest.mark.parametrize("d", DURUMLAR)
def test_ring_kalkan_kalkinca_iz_birakmaz(app, d):
    eski = components.RingTimer()             # referans: hic kalkan gormemis taze halka
    yeni = components.RingTimer()
    for r in (eski, yeni):
        _ayarla(r, d)
    assert _resim(eski) == _resim(yeni)
    yeni.set_kalkan("acik", "x")              # BOS'ta kalkan cizilmez
    if d["durum"] == "BOS":
        assert _resim(eski) == _resim(yeni)
    else:
        assert _resim(eski) != _resim(yeni)
    yeni.set_kalkan(None)
    assert _resim(eski) == _resim(yeni) and yeni._kalkan_rect is None


def test_set_kalkan_gecersiz_durum_none_ve_ipucu(app):
    r = components.RingTimer()
    r.set_kalkan("baska", "ipucu")
    assert r.kalkan is None and r.kalkan_ipucu == "ipucu"
    r.set_kalkan("sorun", None)
    assert r.kalkan == "sorun" and r.kalkan_ipucu == ""


def test_kalkan_rect_alt_yazi_satirinda_ve_halka_icinde(app):
    r = components.RingTimer()
    _ayarla(r, dict(durum="CALISMA", progress=30, alt="Çok uzun bir ders adı ki alt satıra sığmasın diye yazıldı"))
    r.set_kalkan("acik", "Site engeli açık")
    _resim(r)
    k = r._kalkan_rect
    assert k is not None and k.width() == 12
    assert 24 <= k.left() and k.right() <= r.width() - 24   # uzun metin kisaltilir, kalkan tasmaz


def test_goster_gecici_kalkani_bastirir_ve_sure_sonunda_doner(app):
    eski = components.RingTimer()             # referans: hic kalkan / bildirim gormemis taze halka
    r = components.RingTimer()
    for x in (eski, r):
        _ayarla(x, dict(durum="CALISMA", progress=20, alt="Kimya"))
    r.set_kalkan("acik", "ipucu")
    r.goster_gecici("Engel açıldı", 60)
    _resim(r)
    assert r.gecici_metin == "Engel açıldı" and r._kalkan_rect is None
    r.goster_gecici("İkinci", 200)            # yenisi oncekinin yerine gecer, sure bastan
    QTest.qWait(120)
    assert r.gecici_metin == "İkinci"
    QTest.qWait(250)
    assert r.gecici_metin is None
    r.set_kalkan(None)
    assert _resim(eski) == _resim(r)          # bildirim bitince cizim iz birakmaz


def _ipucu_olayi(r, nokta):
    return QHelpEvent(QEvent.ToolTip, nokta, r.mapToGlobal(nokta))


def test_ipucu_yalniz_kalkan_uzerinde(app):
    r = components.RingTimer()
    _ayarla(r, dict(durum="CALISMA", progress=30, alt="Kimya"))
    r.set_kalkan("sorun", "Engel çalışmıyor")
    r.show()
    _resim(r)
    merkez = r._kalkan_rect.center().toPoint()
    QToolTip.hideText()
    assert r.event(_ipucu_olayi(r, merkez)) is True
    assert QToolTip.isVisible() and QToolTip.text() == "Engel çalışmıyor"
    assert r.event(_ipucu_olayi(r, QPoint(5, 5))) is True
    QTest.qWait(50)
    assert not QToolTip.isVisible() or QToolTip.text() != "Engel çalışmıyor"
    r.close()


# ------------------------------------------------------------------ ana sayfa baslik satiri
@pytest.fixture
def pencere(tmp_path, app, monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    from core.clock import Clock
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    from ui.main_window import MainWindow
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    s.courses.create("Kimya", "#38bdf8")
    w = MainWindow(s)
    w.pages["Ana Menü"].timer.stop()
    w.show()
    app.processEvents()
    yield w
    w.close()
    w.deleteLater()


def _eklenti_ogesi_yok(ana):
    return all(type(o).__name__ != "SiteEngelRozeti" for o in ana._baslik_ogeleri)


def test_baslik_satiri_eklentisiz_eskisiyle_ayni(pencere):
    ana = pencere.pages["Ana Menü"]
    assert ana.baslik_satiri.indexOf(ana.lbl_date) == 0
    if _eklenti_ogesi_yok(ana):
        assert ana._baslik_ogeleri == [] and ana.baslik_satiri.count() == 2   # tarih + esneme (eskisi gibi)
    for o in ana._odak_ogeleri:
        assert o is not ana.lbl_date and o is not ana.circular_timer


def test_baslik_ogesi_sonradan_eklenir_odakta_gizlenir_yer_korunur(pencere, app):
    ana = pencere.pages["Ana Menü"]
    tarih_y = ana.lbl_date.geometry()
    oge = QLabel("rozet")
    assert ag.baslik_ogesi_ekle(ana, oge) is oge
    app.processEvents()
    assert ana.baslik_satiri.indexOf(oge) == ana.baslik_satiri.count() - 1   # satirin sag ucu
    assert oge in ana._odak_ogeleri and ana._odak_ogeleri.count(oge) == 1
    assert oge.sizePolicy().retainSizeWhenHidden()
    yukseklik = ana.baslik_satiri.geometry().height()
    ag.odak_modu_uygula(ana, True, animasyon=False)
    app.processEvents()
    assert oge.isHidden() and not ana.lbl_date.isHidden()
    assert ana.baslik_satiri.geometry().height() == yukseklik
    ag.odak_modu_uygula(ana, False, animasyon=False)
    app.processEvents()
    assert not oge.isHidden() and ana.lbl_date.geometry() == tarih_y


def test_baslik_ogesi_odak_suruyorken_eklenirse_gizli_kalir(pencere, app):
    """Olasi kenar durum: odak modu acikken (oturum surerken) eklenti etkinlesirse oge odakta gorunmemeli."""
    ana = pencere.pages["Ana Menü"]
    ag.odak_modu_uygula(ana, True, animasyon=False)
    oge = QLabel("rozet")
    ag.baslik_ogesi_ekle(ana, oge)
    app.processEvents()
    assert oge.isHidden(), "odak modundayken eklenen baslik ogesi gorunur kaliyor"


def test_odak_modu_esc_ile_cikis_bozulmadi(pencere):
    w = pencere
    ana = w.pages["Ana Menü"]
    ana._start_session()
    QTest.qWait(300)
    assert w.odak_aktif and ana.circular_timer.isVisible()
    QTest.keyClick(w, Qt.Key_Escape)
    QTest.qWait(300)
    assert not w.odak_aktif and w.sidebar.isVisible()


# ------------------------------------------------------------------ Koç kosesi: eskisiyle ayni davranis
class _SahteKapiTabani:
    def etkin_mi(self):
        return True

    def kapali_metni(self):
        return ""

    def claude_var_mi(self):
        return True

    def mesgul_mu(self):
        return False


def _kapi_sinifi():
    from PySide6.QtCore import QObject, Signal

    class SahteKapi(QObject, _SahteKapiTabani):
        soru_gitti = Signal(str)
        yanit_geldi = Signal(str, str)
        durum_degisti = Signal()
    return SahteKapi


@pytest.fixture
def iki_kose(app):
    """(eski uyumluluk adi) yalniz guncel Koç kosesi: [None, (kose, kapi, ev)]."""
    K = _kapi_sinifi()
    ev = QWidget()
    ev.resize(900, 640)
    kapi = K()
    k = kk.KocKosesi(ev, kapi_fn=lambda: kapi)
    ev.show()
    app.processEvents()
    yield [None, (k, kapi, ev)]
    ev.close()
    ev.deleteLater()


def _icinde(ic, dis):
    return dis.contains(ic)


def test_koc_kosesi_boyut_konum_ac_kapat_esc_odak(iki_kose, app):
    _, (k, _, ev) = iki_kose
    alan = ev.rect()
    assert k.dugme.size().width() == SIZES["koc_dugme"] and not k.dugme.isHidden() and not k.acik_mi()
    assert _icinde(k.dugme.geometry(), alan)
    k.ac()
    app.processEvents()
    assert k.acik_mi() and k.dugme.isChecked() and _icinde(k.kutu.geometry(), alan)
    ev.resize(700, 500)                                  # kucuk pencerede de kutu ve dugme icerde kalir
    app.processEvents()
    k.konumla()
    assert _icinde(k.kutu.geometry(), ev.rect()) and _icinde(k.dugme.geometry(), ev.rect())
    k.esc()
    assert not k.acik_mi() and not k.dugme.isChecked()
    k.esc()                                              # kapaliyken Esc zararsiz
    assert not k.acik_mi()
    k.degistir()
    assert k.acik_mi()
    k.gizle("odak", True)                                # odak modu: dugme de kutu da gizli
    app.processEvents()
    assert k.dugme.isHidden() and not k.acik_mi()
    k.gizle("odak", False)
    assert not k.dugme.isHidden()
    k.gizle("koc_sayfasi", True)
    assert k.dugme.isHidden()
    k.gizle("koc_sayfasi", False)
    assert not k.dugme.isHidden()
    QTest.mouseClick(k.dugme, Qt.LeftButton)
    app.processEvents()
    assert k.acik_mi()
    QTest.mouseClick(k.dugme, Qt.LeftButton)
    app.processEvents()
    assert not k.acik_mi()


def test_koc_dugmesi_klavye_bosluk_acar_kapatir(iki_kose, app):
    _, (y, _, ev) = iki_kose
    y.dugme.setFocus()
    QTest.keyClick(y.dugme, Qt.Key_Space)
    app.processEvents()
    assert y.acik_mi()
    assert y.dugme.toolTip() == kk.BALON_ACIK_IPUCU
    y.kapat()
    assert y.dugme.toolTip() == kk.BALON_IPUCU


def test_bildirim_panel_acikken_yanmaz_odakta_gizliyken_yanar(iki_kose, app):
    _, (y, kapi, _) = iki_kose
    y.ac()
    kapi.yanit_geldi.emit("koc", "merhaba")
    assert not y.dugme.bildirim()
    y.gizle("odak", True)                     # odak paneli kapatir
    assert not y.acik_mi()
    kapi.yanit_geldi.emit("oneri", "öneri")
    assert y.dugme.bildirim()
    y.gizle("odak", False)
    assert y.dugme.bildirim() and y.dugme.accessibleDescription() == kk.YENI_YANIT_METNI
    for tur in ("hata", "bilgi"):
        y.ac()
        y.kapat()
        kapi.yanit_geldi.emit(tur, "x")
        assert not y.dugme.bildirim()
    assert y.dugme.accessibleDescription() == ""


def test_koc_qss_kurallari_balon_cizimini_etkilemez(app):
    """theme.py'deki #kocDugmesi kurallari silinse de gorunum degismez mi (kalinti temizligi guvenli mi)."""
    from ui.theme import generate_qss
    ev = QWidget()
    ev.resize(200, 200)
    b = kk.KocBalonu("Koç", ev)
    b.setObjectName("kocDugmesi")
    b.setCheckable(True)
    b.setFixedSize(SIZES["koc_dugme"], SIZES["koc_dugme"])
    ev.show()
    sonuc = {}
    for ad, qss in (("tema", generate_qss()), ("bos", "")):
        ev.setStyleSheet(qss)
        app.processEvents()
        sonuc[ad] = [_resim(b)]
        b.setChecked(True)
        sonuc[ad].append(_resim(b))
        b.setChecked(False)
    assert sonuc["tema"] == sonuc["bos"]
    ev.close()
    ev.deleteLater()
