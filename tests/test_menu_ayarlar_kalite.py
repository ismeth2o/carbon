"""Kalite (2026-12-06): gruplu sol menu (ui/kenar_menu) + kategori sutunlu Ayarlar (ui/pages/settings_page) birlikte.
Gecici veritabani: gercek derslik.db'ye yazilmaz."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QLabel, QMessageBox,
                               QSpinBox, QVBoxLayout, QWidget)

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import ayar_bolumleri as ab
from ui import kenar_sayfalari as ks

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "mak.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 6, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    yield s
    db.close()


class _SahteSiteBolumu(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        for i in range(30):                              # uzun bolum: kaydirma gerekir
            v.addWidget(QCheckBox(f"Site satırı {chr(65 + i % 26)}"))


@pytest.fixture
def site_bolumu():
    ab.ayar_bolumu_kaydet("site_engeli.ayarlar", "Site engeli", lambda s: _SahteSiteBolumu(), sira=860)
    yield
    ab.AYAR_BOLUMLERI[:] = [b for b in ab.AYAR_BOLUMLERI if b.anahtar != "site_engeli.ayarlar"]


@pytest.fixture
def pencere(servis, app, monkeypatch, site_bolumu):
    from ui.main_window import MainWindow
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    ks.kenar_sayfasi_kaydet("Bozuk eklenti", lambda s, p: 1 / 0, sahip="ornek")
    monkeypatch.setattr("ui.main_window.ekran_alanlari", lambda: [(1920, 1032)])   # sanal test ekrani 800 birim
    w = MainWindow(servis)
    w.pages["Ana Menü"].timer.stop()
    w.resize(1100, 720)
    w.show()
    app.processEvents()
    yield w
    w.close()


def _ayarlar(w):
    return w.pages["Ayarlar"]


# ------------------------------------------------------------------ menu -> Ayarlar
def test_menuden_ayarlara_gecis_ve_son_kategori_korunur(pencere, app):
    w = pencere
    assert w.sidebar.sayfaya_git("Ayarlar")
    s = _ayarlar(w)
    assert w.stack.currentWidget() is s
    assert s.kategoriye_git("sinav")
    w.sidebar.sayfaya_git("Dersler")
    w.sidebar.sayfaya_git("Ayarlar")
    assert s.aktif_kategori == "sinav" and s.yigin.currentWidget() is s.kategori_sayfalari["sinav"]


def test_bozuk_eklenti_ayarlari_acmayi_engellemez(pencere):
    w = pencere
    assert "Bozuk eklenti" not in w.pages and "Bozuk eklenti" in w.sayfa_hatalari
    assert w.sidebar.sayfaya_git("Ayarlar") and w.stack.currentWidget() is _ayarlar(w)


# ------------------------------------------------------------------ site engeli rozeti -> Ayarlar > Odak korumasi
def test_rozetten_ayarlara_gidis_odak_korumasi_kategorisini_acar(pencere, app):
    """BULGU (Kritik): eklentiler/site_engeli/gorunum_ders.ayarlar_git yalniz menude Ayarlar'i secer ve bolume
    kaydirir; SettingsPage.kategoriye_git cagrilmadigi icin son kategori (ilk acilista Genel) gorunur kalir."""
    from eklentiler.site_engeli import gorunum_ders as gd
    w = pencere
    s = _ayarlar(w)
    assert "site_engeli.ayarlar" in s.bolumler
    assert gd.ayarlara_git(w.pages["Ana Menü"]) is True
    app.processEvents()
    assert w.stack.currentWidget() is s
    bolum = s.bolumler["site_engeli.ayarlar"]
    assert s.aktif_kategori == "odak", f"aktif kategori: {s.aktif_kategori}"
    assert bolum.isVisible()


# ------------------------------------------------------------------ Kaydet: tum kategoriler
def _degistir(alan):
    """Alani varsayilandan farkli gecerli bir degere ceker; yeni degeri dondurur (desteklenmeyen tur: None)."""
    if isinstance(alan, (QSpinBox, QDoubleSpinBox)):
        yeni = alan.value() + alan.singleStep() if alan.value() + alan.singleStep() <= alan.maximum() \
            else alan.value() - alan.singleStep()
        alan.setValue(yeni)
        return alan.value()
    if isinstance(alan, QCheckBox):
        alan.setChecked(not alan.isChecked())
        return alan.isChecked()
    return None


def test_kategori_degistirince_degisiklik_kaybolmaz_kaydet_hepsini_yazar(servis, app, site_bolumu):
    from ui.pages.settings_page import SettingsPage
    s = SettingsPage(servis)
    s.goal_spin.setValue(600)
    beklenen = {}
    for anahtar, kim in s.bolum_kategorileri.items():
        w = s.bolumler.get(anahtar)
        if w is None or not hasattr(w, "alanlar") or anahtar == "hedef":
            continue
        s.kategoriye_git(kim)                             # her kategoride bir alan degistir
        for k, alan in w.alanlar.items():
            yeni = _degistir(alan)
            if yeni is not None:
                beklenen[k] = yeni
                break
    assert len(beklenen) >= 4
    for kim in ("odak", "genel", "oturum", "eklentiler", "sinav"):
        s.kategoriye_git(kim)                             # ileri geri gezin
    assert s.kaydet_cubugu.isHidden() is False            # sinav: cekirdek
    assert s._save() is True
    from core import ayar_gevsetme as ag
    for k, v in beklenen.items():
        # gevseten degisiklik ertelenir (core/ayar_gevsetme): kayit istenen degeri bekleyen olarak tutar
        kayitli = ag.istenen_deger(servis.settings, k, servis.settings.get(k))
        assert kayitli == pytest.approx(v) if isinstance(v, float) else kayitli == v, k
    assert servis.settings.get("work.daily_goal_minutes") == 600


def test_odak_kategorisinde_kaydet_cubugu_yalniz_bekleyen_degisiklik_varken(servis, app, site_bolumu):
    """Aninda uygulanan kategoride Kaydet cubugu yok; Genel'de yapilip kaydedilmeyen degisiklik varsa cubuk orada da
    gorunur, Kaydet'ten sonra yine gizlenir."""
    from ui.pages.settings_page import SettingsPage
    s = SettingsPage(servis)
    s.kategoriye_git("odak")
    assert s.kaydet_cubugu.isHidden()
    s.goal_spin.setValue(321)
    assert not s.kaydet_cubugu.isHidden() and "1 değişiklik" in s.degisiklik_etiketi.text()
    assert servis.settings.get("work.daily_goal_minutes", 240) != 321      # yazilmadi
    assert s._save() is True
    assert s.kaydet_cubugu.isHidden() and s.degisiklik_etiketi.text() == ""


def test_dogrulama_hatasi_baska_kategorideyken(servis, app):
    """Hedef > gunluk hedef hatasi Genel'deyken Kaydet'e basilinca hicbir sey yazilmaz."""
    from ui.pages.settings_page import SettingsPage
    s = SettingsPage(servis)
    alan = s.bolumler["hedef"].alanlar.get("hedef.cekirdek_dk")
    assert alan is not None, "Hedef bolumunde hedef.cekirdek_dk alani olmali"
    s.goal_spin.setValue(60)
    alan.setValue(min(alan.maximum(), 120))
    s.kategoriye_git("genel")
    assert s._save() is False
    assert servis.settings.get("work.daily_goal_minutes", 240) == 240     # hicbir sey yazilmadi
    assert s.aktif_kategori == "hedef"                    # hatali alanin kategorisi acilir


# ------------------------------------------------------------------ arama + Esc
def test_ayarlar_aramasinda_esc_pencere_kisayoluna_gitmez(pencere, app):
    """Menudeki arama ShortcutOverride ile Esc'i alir; Ayarlar aramasi da almali (yoksa pencerenin Esc kisayolu
    calisir ve arama temizlenmez)."""
    w = pencere
    w.sidebar.sayfaya_git("Ayarlar")
    s = _ayarlar(w)
    w.activateWindow()
    s.arama.setFocus()
    app.processEvents()
    QTest.keyClicks(s.arama, "tema")
    assert s.kategori_listesi.count() >= 1
    QTest.keyClick(s.arama, Qt.Key_Escape)
    app.processEvents()
    assert s.arama.text() == ""


def test_menu_aramasi_esc_temizler(pencere, app):
    w = pencere
    w.sidebar.arama.setFocus()
    QTest.keyClicks(w.sidebar.arama, "ayar")
    QTest.keyClick(w.sidebar.arama, Qt.Key_Return)
    app.processEvents()
    assert w.stack.currentWidget() is _ayarlar(w) and w.sidebar.arama.text() == ""


def test_ayar_aramasi_sonucu_kategoriye_goturur(servis, app, site_bolumu):
    from ui.pages.settings_page import SettingsPage
    s = SettingsPage(servis)
    s.arama.setText("Site satırı A")
    assert s.kategori_listesi.count() >= 1
    QTest.keyClick(s.arama, Qt.Key_Return)
    assert s.aktif_kategori == "odak" and s.arama.text() == ""


# ------------------------------------------------------------------ odak modu, mini pencere, tema
def test_odak_modu_menuyu_gizler_ve_geri_getirir_ayarlar_acikken(pencere, app):
    w = pencere
    w.sidebar.sayfaya_git("Ayarlar")
    w.odak_gir(animasyon=False)
    assert w.sidebar.isHidden()
    w.odak_cik(animasyon=False)
    assert w.sidebar.isVisible() and w.stack.currentWidget() is _ayarlar(w)
    assert w.sidebar.currentRow() == list(w.pages).index("Ayarlar")


def test_kaydet_sonrasi_tema_ve_mini_pencere_menuyu_bozmaz(pencere, app):
    w = pencere
    w.sidebar.sayfaya_git("Ayarlar")
    s = _ayarlar(w)
    mini = next(b.alanlar["general.mini_pencere"] for b in s.bolumler.values()
                if "general.mini_pencere" in getattr(b, "alanlar", {}))
    mini.setChecked(True)
    assert s._save() is True
    app.processEvents()
    assert w.mini is not None
    assert w.stack.currentWidget() is s and w.sidebar.currentRow() == list(w.pages).index("Ayarlar")
    assert "#kenarMenu" in QApplication.instance().styleSheet()
    w.mini.close()


def test_dar_pencerede_ayarlar_sigar(pencere, app):
    w = pencere
    w.sidebar.sayfaya_git("Ayarlar")
    w.resize(800, 560)
    app.processEvents()
    s = _ayarlar(w)
    # Pencerenin en az genisligi ui/pencere_boyutu.EN_DAR_ICERIK (22 Aralik oncesi Takvim yuzunden ~1400 px idi). O genislikte
    # Ayarlar'in hicbir kategorisi yatay kaydirma gerektirmemeli (menu 220 + sutun 200 + icerik ~626 = ~1046 px).
    for sayfa in s.kategori_sayfalari.values():
        assert sayfa.widget().minimumSizeHint().width() + 200 + w.sidebar.width() <= w.width()
    sayfa = s.yigin.currentWidget()
    assert sayfa.horizontalScrollBar().maximum() == 0 or not sayfa.horizontalScrollBar().isVisible()


def test_koc_kapisi_menuden_acilir(pencere, app):
    from ui.koc_kapisi import koc_sayfasini_ac, koc_kapisi_bul
    w = pencere
    koc_sayfasini_ac(w)
    assert w.stack.currentWidget() is koc_kapisi_bul(w)
    assert w.sidebar.currentRow() == list(w.pages).index("Koç")
