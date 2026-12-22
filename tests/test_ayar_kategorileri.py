"""Ayarlar sayfasi kategori sutunu: esleme tablosu, kategoriler, Kaydet cubugu, ayar ici arama."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core import olay_yolu as oy
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import ayar_bolumleri as ab
from ui import ayar_kategorileri as ak

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz(monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "kat.db"))            # gecici veritabani: gercek derslik.db'ye dokunulmaz
    migrate(db)
    s = ServiceContainer(db)
    s.clock.set_fake(datetime(2026, 12, 6, 12, 0, tzinfo=TZ))
    yield s
    db.close()


@pytest.fixture
def eklenti_bolumleri():
    """Eklentilerin baglam.ayar_bolumu_kaydet ile ekledigi "<kimlik>.<anahtar>" bolumlerini taklit eder."""
    eklenen = {"site_engeli.ayarlar": "Site engeli", "oyun_engelleyici.ayarlar": "Oyun engelleyici",
               "koc.koc": "Koç", "bilinmeyen.ayar": "Bilinmeyen eklenti"}
    for anahtar, baslik in eklenen.items():
        ab.ayar_bolumu_kaydet(anahtar, baslik, lambda s, b=baslik: QLabel(f"{b} içerik"), sira=800)
    yield eklenen
    ab.AYAR_BOLUMLERI[:] = [b for b in ab.AYAR_BOLUMLERI if b.anahtar not in eklenen]


def _sayfa(servis):
    from ui.pages.settings_page import SettingsPage
    return SettingsPage(servis)


# ----------------------------------------------------------------------------- esleme tablosu
def test_sekiz_kategori_ve_sira():
    assert [k.ad for k in ak.KATEGORILER] == ["Genel", "Hedef", "Oturum ve mola", "Gün ve hatırlatma",
                                              "Sınav ve seriler", "Odak koruması", "Koç", "Eklentiler"]
    assert [k.kimlik for k in ak.KATEGORILER if k.cekirdek] == ["genel", "hedef", "oturum", "gun", "sinav"]
    assert [k.kimlik for k in ak.KATEGORILER if k.ayrac_once] == ["odak"]


def test_bolum_esleme_ve_bilinmeyen_eklentiler():
    beklenen = {"baslangic": "genel", "hedef": "hedef", "oturum": "oturum", "mola_asim": "oturum", "kamera": "oturum",
                "gun": "gun", "yatis": "gun", "sinav": "sinav", "seriler": "sinav", "eklentiler": "eklentiler",
                "site_engeli.ayarlar": "odak", "oyun_engelleyici.ayarlar": "odak", "koc.koc": "koc",
                "koc.baska": "koc", "yeni_eklenti.ayar": "eklentiler", "": "eklentiler", None: "eklentiler",
                "deneme": "eklentiler"}
    for anahtar, kim in beklenen.items():
        assert ak.kategori_bul(anahtar) == kim, anahtar


def test_kategori_ad_ya_da_kimlikle_bulunur():
    assert ak.kategori("odak").ad == "Odak koruması"
    assert ak.kategori("odak koruması").kimlik == "odak"
    assert ak.kategori("Yok") is None and ak.kategori(None) is None


# ----------------------------------------------------------------------------- sayfa
def test_her_cekirdek_bolum_dogru_kategoride_ve_hicbiri_kaybolmaz(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    kayitli = {b.anahtar for b in ab.ayar_bolumleri()}
    assert kayitli <= set(s.bolumler) | set(s.bolum_hatalari)            # hicbir bolum dusmez
    assert set(s.bolum_kategorileri) == kayitli
    k = s.bolum_kategorileri
    assert k["baslangic"] == "genel" and k["hedef"] == "hedef" and k["seriler"] == "sinav"
    assert k["site_engeli.ayarlar"] == k["oyun_engelleyici.ayarlar"] == "odak"
    assert k["koc.koc"] == "koc" and k["bilinmeyen.ayar"] == "eklentiler"
    for anahtar, kim in k.items():                                       # her bolum kendi kategori sayfasinda
        assert s.kategori_sayfalari[kim].isAncestorOf(s.bolumler[anahtar]), anahtar
    assert s.kategori_sayfalari["genel"].isAncestorOf(s.tema_secici)
    assert s.kategori_sayfalari["hedef"].isAncestorOf(s.goal_spin)


def test_kategori_listesi_ayrac_ve_ilk_acilis_genel(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    liste = s.kategori_listesi
    metinler = [liste.item(i).text() for i in range(liste.count())]
    assert metinler == ["Genel", "Hedef", "Oturum ve mola", "Gün ve hatırlatma", "Sınav ve seriler", "",
                        "Odak koruması", "Koç", "Eklentiler"]
    assert liste.item(5).flags() == Qt.NoItemFlags                       # ayrac secilemez
    assert s.aktif_kategori == "genel" and liste.currentItem().text() == "Genel"
    from PySide6.QtWidgets import QFrame
    assert s.findChild(QFrame, "ayarKategoriSutun").maximumWidth() == 200


def test_bos_eklenti_kategorisi_gizli(servis, app):
    s = _sayfa(servis)                       # Koç / site engeli yuklu degil
    assert "koc" not in s.kategori_sayfalari and "odak" not in s.kategori_sayfalari
    assert s.kategoriye_git("Koç") is False and s.aktif_kategori == "genel"
    assert "eklentiler" in s.kategori_sayfalari


def test_kaydet_cubugu_yalniz_cekirdek_kategorilerde(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    for k in ak.KATEGORILER:
        assert s.kategoriye_git(k.ad) is True
        assert s.yigin.currentWidget() is s.kategori_sayfalari[k.kimlik]
        assert s.kaydet_cubugu.isHidden() is (not k.cekirdek), k.ad


def test_kategori_tiklayinca_sayfa_degisir_ve_son_kategori_hatirlanir(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    liste = s.kategori_listesi
    satir = [liste.item(i).text() for i in range(liste.count())].index("Odak koruması")
    liste.setCurrentRow(satir)
    assert s.aktif_kategori == "odak" and s.kaydet_cubugu.isHidden()
    s.kategoriye_git("hedef")
    assert liste.currentItem().text() == "Hedef" and s._son_kategori == "hedef"


def test_kaydet_baska_kategorideyken_de_tum_cekirdegi_yazar(servis, app):
    s = _sayfa(servis)
    s.kategoriye_git("Genel")
    s.goal_spin.setValue(300)
    s.bolumler["yatis"].alanlar["general.yatis_saati"].setText("23:45")
    assert s._save() is True
    assert int(servis.settings.get("work.daily_goal_minutes")) == 300
    assert servis.settings.get("general.yatis_saati") == "23:45"


# ----------------------------------------------------------------------------- arama
def test_arama_etiket_bulur_ve_kategoriye_gider(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    sonuc = s.ara("yatış")
    assert sonuc and all(kim == "gun" for _e, kim, _w in sonuc)
    assert any(e == "Tema" for e, *_ in s.ara("tema"))
    assert any(kim == "odak" for _e, kim, _w in s.ara("site engeli"))
    assert s.ara("") == [] and s.ara("xyzqw") == []
    assert s.ara("TEMA") == s.ara("tema") and s.ara("YATIŞ") == sonuc          # Turkce buyuk harf (I/ı, İ/i)
    assert s.ara("SİTE ENGELİ") == s.ara("site engeli")

    s.arama.setText("çekirdek")
    liste = s.kategori_listesi
    assert liste.count() >= 1 and liste.currentItem() is liste.item(0)
    assert liste.item(0).data(Qt.UserRole + 1)[0] == "sonuc"
    QTest.keyClick(s.arama, Qt.Key_Return)
    assert s.aktif_kategori == "hedef" and s.arama.text() == ""
    assert liste.currentItem().text() == "Hedef"                         # kategori listesi geri geldi


def test_arama_sonuc_yok_ve_esc_temizler(servis, app):
    s = _sayfa(servis)
    s.arama.setText("xyzqw")
    liste = s.kategori_listesi
    assert liste.count() == 1 and liste.item(0).flags() == Qt.NoItemFlags
    QTest.keyClick(s.arama, Qt.Key_Escape)
    assert s.arama.text() == "" and liste.item(0).text() == "Genel"


def test_arama_ok_tuslari_sonuclar_arasinda_gezer(servis, app):
    s = _sayfa(servis)
    s.arama.setText("saat")
    liste = s.kategori_listesi
    assert liste.count() >= 2, "'saat' aramasi en az iki kategori bulmali (yoksa ok tuslari sinanamaz)"
    QTest.keyClick(s.arama, Qt.Key_Down)
    assert liste.currentRow() == 1
    QTest.keyClick(s.arama, Qt.Key_Up)
    assert liste.currentRow() == 0


def test_odak_korumasinda_site_engeli_once_gelir(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    site, oyun = s.bolumler["site_engeli.ayarlar"], s.bolumler["oyun_engelleyici.ayarlar"]
    s.kategoriye_git("odak")
    s.resize(880, 720)
    s.show()
    QApplication.processEvents()
    assert site.mapTo(s, site.rect().topLeft()).y() < oyun.mapTo(s, oyun.rect().topLeft()).y()
    s.close()


def test_sonuctan_gidince_satir_vurgulanir_ve_eski_stil_geri_gelir(servis, app, monkeypatch):
    from ui.pages import settings_page as sp
    zamanlayicilar = []
    monkeypatch.setattr(sp.QTimer, "singleShot", staticmethod(lambda ms, fn: zamanlayicilar.append((ms, fn))))
    s = _sayfa(servis)
    etiket, kim, w = next(k for k in s.ara("Tema") if k[0] == "Tema")
    eski = w.styleSheet()
    s._sonuca_git(kim, w)
    assert s.aktif_kategori == "genel" and "background" in w.styleSheet()
    assert zamanlayicilar and zamanlayicilar[0][0] == 1500
    zamanlayicilar[0][1]()
    assert w.styleSheet() == eski


def test_bolume_git_kategoriyi_acar(servis, app, eklenti_bolumleri):
    s = _sayfa(servis)
    assert s.bolume_git("site_engeli.ayarlar") is True and s.aktif_kategori == "odak"
    assert s.bolume_git("bilinmeyen.ayar") is True and s.aktif_kategori == "eklentiler"
    assert s.bolume_git("yok.boyle") is False and s.aktif_kategori == "eklentiler"


def test_vurgu_cocuk_girdilere_yayilmaz(servis, app, monkeypatch):
    from ui.pages import settings_page as sp
    monkeypatch.setattr(sp.QTimer, "singleShot", staticmethod(lambda ms, fn: None))
    s = _sayfa(servis)
    _e, kim, w = next(k for k in s.ara("Hedef") if k[2] is s.bolumler["hedef"])
    s._sonuca_git(kim, w)
    kart = s.bolumler["hedef"].parentWidget()
    assert kart.property("ayarVurgu") is True and 'QFrame[ayarVurgu="true"]' in kart.styleSheet()
    assert not s.bolumler["hedef"].property("ayarVurgu")


def test_acilista_odak_arama_kutusunda_degil(servis, app):
    s = _sayfa(servis)
    s.show()
    s.activateWindow()
    QApplication.processEvents()
    assert not s.arama.hasFocus()
    s.close()


def test_dogrulama_hatasinda_hatali_bolumun_kategorisi_acilir(servis, app):
    s = _sayfa(servis)
    s.kategoriye_git("genel")
    s.bolumler["yatis"].alanlar["general.yatis_saati"].setText("12:00")
    assert s._save() is False and s.aktif_kategori == "gun"
