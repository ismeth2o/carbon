"""Gruplu, aranabilir sol ana menu (ui/kenar_menu) + KenarSayfasi grup / gorunen alanlari."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import kenar_sayfalari as ks
from ui.kenar_menu import KenarMenu, katla


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "t.db"))          # gercek derslik.db'ye yazilmaz
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 6, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    return ServiceContainer(db, clock)


@pytest.fixture
def pencere(servis, app, monkeypatch):
    from ui.main_window import MainWindow
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    ks.kenar_sayfasi_kaydet("Örnek eklenti", lambda s, p: QLabel("ornek"), sira=300, sahip="ornek")
    ks.kenar_sayfasi_kaydet("Bozuk eklenti", lambda s, p: 1 / 0, sahip="ornek")
    ks.kenar_sayfasi_kaydet("Ders notu", lambda s, p: QLabel("not"), sahip="ornek", grup="Ders", gorunen="Ders notum")
    w = MainWindow(servis)
    w.pages["Ana Menü"].timer.stop()
    w.resize(1100, 720)
    w.show()
    app.processEvents()
    yield w
    w.close()


def _gorunen_liste(menu):
    """Ekrandaki ust liste: (metin, tur) tur = baslik / sayfa / pasif; gizli ogeler atlanir."""
    sonuc = []
    for i in range(menu.liste.count()):
        o = menu.liste.item(i)
        if o.isHidden():
            continue
        etiket = menu.liste.itemWidget(o)
        if etiket is not None:
            sonuc.append((etiket.text(), "baslik"))
        elif o.flags() & Qt.ItemIsSelectable:
            sonuc.append((o.text(), "sayfa"))
        else:
            sonuc.append((o.text(), "pasif"))
    return sonuc


# ------------------------------------------------------------------------------------------ kayit
def test_kenar_sayfasi_eski_cagri_bozulmaz_yeni_alanlar_istege_bagli(monkeypatch):
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    k = ks.kenar_sayfasi_kaydet("Eski", lambda s, p: None, 200, "x")
    assert (k.ad, k.sira, k.sahip, k.grup, k.gorunen) == ("Eski", 200, "x", None, None)
    k2 = ks.kenar_sayfasi_kaydet("Yeni", lambda s, p: None, grup="Takip", gorunen="Yeni sayfa")
    assert (k2.grup, k2.gorunen, k2.sira) == ("Takip", "Yeni sayfa", 500)
    assert ks.KenarSayfasi("A", None, 10).grup is None


def test_katla_turkce_harf_ve_aksan_duyarsiz():
    assert katla("İstatistikler") == katla("istatistikler") == katla("ISTATISTIKLER".replace("I", "İ"))
    assert "gunluk" in katla("Günlük Kayıt Defteri") and "kayit" in katla("Günlük Kayıt Defteri")
    assert katla("  KOÇ ") == "koc"


# ------------------------------------------------------------------------------------------ yerlesim
def test_menu_gruplu_ayarlar_altta_eklentiler_gorunur(pencere):
    m = pencere.sidebar
    assert isinstance(m, KenarMenu) and m.width() == 220
    assert _gorunen_liste(m) == [
        ("Ana menü", "sayfa"),
        ("Ders", "baslik"), ("Dersler", "sayfa"), ("Program", "sayfa"), ("Molalar", "sayfa"), ("Takvim", "sayfa"),
        ("Ders notum", "sayfa"),
        ("Takip", "baslik"), ("İstatistikler", "sayfa"), ("Haftam", "sayfa"), ("Günlük kayıt defteri", "sayfa"),
        ("Bildirimler", "sayfa"),
        ("Araçlar", "baslik"), ("Kamera", "sayfa"), ("Örnek eklenti", "sayfa"), ("Bozuk eklenti", "pasif"),
        ("Koç", "sayfa"),
    ]
    assert [m.alt.item(i).text() for i in range(m.alt.count())] == ["Ayarlar"]
    # hicbir sayfa kaybolmaz: her kurulan sayfa menude bir ogeye sahip
    assert all(m.satir_ogesi(i) is not None for i in range(m.count()))
    pasif = [m.liste.item(i) for i in range(m.liste.count()) if m.liste.item(i).text() == "Bozuk eklenti"][0]
    assert "ZeroDivisionError" in pasif.toolTip() and "Bozuk eklenti" not in pencere.pages


def test_eski_liste_api_si_korunur(pencere):
    m, adlar = pencere.sidebar, list(pencere.pages)
    assert [m.item(i).text() for i in range(m.count())] == adlar          # sozluk anahtari, gorunen ad degil
    assert m.item(0).gorunen() == "Ana menü" and m.item(99) is None
    assert m.currentRow() == 0 and pencere.stack.currentIndex() == 0
    m.setCurrentRow(adlar.index("Ayarlar"))
    assert pencere.stack.currentWidget() is pencere.pages["Ayarlar"]
    assert m.alt.currentItem() is not None and m.liste.currentItem() is None
    assert m.sayfaya_git("Haftam") and pencere.stack.currentWidget() is pencere.pages["Haftam"]
    assert m.liste.currentItem().text() == "Haftam" and not m.alt.selectedItems()
    assert not m.sayfaya_git("Yok böyle") and m.currentRow() == adlar.index("Haftam")


def test_koc_kapisi_ve_tiklama_sayfa_degistirir(pencere):
    from ui.koc_kapisi import KOC_SAYFA_ADI, koc_sayfasini_ac
    m, adlar = pencere.sidebar, list(pencere.pages)
    koc_sayfasini_ac(pencere)
    assert m.currentRow() == adlar.index(KOC_SAYFA_ADI)
    o = m.satir_ogesi(adlar.index("Takvim"))
    QTest.mouseClick(m.liste.viewport(), Qt.LeftButton, pos=m.liste.visualItemRect(o).center())
    assert pencere.stack.currentWidget() is pencere.pages["Takvim"] and m.currentRow() == adlar.index("Takvim")
    m.liste.setCurrentItem(m.satir_ogesi(adlar.index("Örnek eklenti")))   # klavye ile gezinme de sayfa acar
    assert pencere.stack.currentWidget() is pencere.pages["Örnek eklenti"]


def test_odak_modunda_tum_menu_gizlenir(pencere):
    pencere.odak_gir(animasyon=False)
    assert pencere.sidebar.isHidden() and not pencere.sidebar.arama.isVisible()
    pencere.odak_cik(animasyon=False)
    assert pencere.sidebar.isVisible()


# ------------------------------------------------------------------------------------------ arama
def test_arama_suzer_enter_acar_liste_geri_gelir(pencere):
    m, adlar = pencere.sidebar, list(pencere.pages)
    m.arama.setText("ISTAT")
    assert _gorunen_liste(m) == [("Sayfalar", "baslik"), ("İstatistikler", "sayfa")]
    assert pencere.stack.currentIndex() == 0                               # yazmak sayfayi degistirmez
    assert m.liste.currentItem().text() == "İstatistikler"                 # ilk sonuc secili
    QTest.keyClick(m.arama, Qt.Key_Return)
    assert pencere.stack.currentWidget() is pencere.pages["İstatistikler"]
    assert m.arama.text() == "" and ("Takip", "baslik") in _gorunen_liste(m)
    assert m.liste.currentItem().text() == "İstatistikler"


def test_arama_ok_tuslari_esc_ve_sonuc_yok(pencere):
    m = pencere.sidebar
    m.arama.setFocus()
    m.arama.setText("ta")                                                  # Takvim, İstatistikler, Haftam
    sonuc = [o.text() for o in m.gorunen_sonuclar()]
    assert sonuc == ["Takvim", "İstatistikler", "Haftam"]
    QTest.keyClick(m.arama, Qt.Key_Down)
    QTest.keyClick(m.arama, Qt.Key_Down)
    assert m.liste.currentItem().text() == "Haftam" and pencere.stack.currentIndex() == 0
    QTest.keyClick(m.arama, Qt.Key_Up)
    assert m.liste.currentItem().text() == "İstatistikler"
    QTest.keyClick(m.arama, Qt.Key_Escape)                                  # odak modu degil, arama temizlenir
    assert m.arama.text() == "" and m.liste.currentItem().text() == "Ana menü"
    m.arama.setText("zzz")
    yok = [o for o, t in _gorunen_liste(m)]
    assert yok == ["Sonuç yok"]
    m.arama.setText("ayar")                                                 # yalniz altta sabit Ayarlar eslesir
    assert [o.text() for o in m.gorunen_sonuclar()] == ["Ayarlar"]
    QTest.keyClick(m.arama, Qt.Key_Return)
    assert pencere.stack.currentWidget() is pencere.pages["Ayarlar"]


def test_aramada_tiklama_ve_gorunen_ad_ile_arama(pencere):
    m = pencere.sidebar
    m.arama.setText("notum")                                               # gorunen ad
    assert [o.text() for o in m.gorunen_sonuclar()] == ["Ders notum"]
    pencere.sidebar.setCurrentRow(list(pencere.pages).index("Kamera"))
    m.arama.setText("ana")
    o = m.gorunen_sonuclar()[0]
    QTest.mouseClick(m.liste.viewport(), Qt.LeftButton, pos=m.liste.visualItemRect(o).center())
    assert pencere.stack.currentIndex() == 0 and m.arama.text() == ""
