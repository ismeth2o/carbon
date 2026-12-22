"""Otomatik baslatma (Run degeri), --arka-plan, tepsiye kucultme, tek ornek. Registry SAHTE; gercek registry'ye yazilmaz."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core import otomatik_baslatma as ob
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer


class SahteKayit:
    def __init__(self, deger=None):
        self.deger = deger
        self.yazilan = []

    def oku(self):
        return self.deger

    def yaz(self, d):
        self.deger = d
        self.yazilan.append(d)

    def sil(self):
        self.deger = None


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def servisler(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    return ServiceContainer(db)


class SahteTepsi:
    def __init__(self, kullanilabilir=True):
        self.kullanilabilir = kullanilabilir
        self.gosterildi = False
        self.balon = 0

    def goster(self):
        self.gosterildi = True

    def ilk_balon(self):
        self.balon += 1


def _pencere(servisler, tepsi="yok"):
    from ui.main_window import MainWindow
    w = MainWindow(servisler)
    if tepsi != "yok":
        w.tepsi = tepsi
    return w


# ---------------------------------------------------------------- komut + etkinlestir/kaldir
def test_komut_bicimi_tirnakli_pythonw_ve_arka_plan(tmp_path):
    py = tmp_path / "Python 3" / "python.exe"
    py.parent.mkdir()
    py.write_text("")
    (py.parent / "pythonw.exe").write_text("")
    kok = tmp_path / "proje klasoru"
    k = ob.komut(kok, py)
    assert k == f'"{py.parent / "pythonw.exe"}" "{kok / "baslat_sessiz.pyw"}" --arka-plan'


def test_pythonw_yoksa_python_exe(tmp_path):
    py = tmp_path / "python.exe"
    py.write_text("")
    assert ob.komut(tmp_path, py).startswith(f'"{py}" ')


def test_baslatici_betik_var():
    assert (ob.PROJE_KOKU / "baslat_sessiz.pyw").exists()


def test_etkinlestir_ve_kaldir():
    k = SahteKayit()
    assert not ob.etkin_mi(k)
    ob.etkinlestir(k)
    assert ob.etkin_mi(k) and k.deger == ob.komut()
    ob.devre_disi_birak(k)
    assert not ob.etkin_mi(k) and k.deger is None


# ---------------------------------------------------------------- acilista senkron
def test_senkron_eksikse_ekler_dogruysa_dokunmaz():
    k = SahteKayit()
    assert ob.senkronla(True, k) == "eklendi"
    assert ob.senkronla(True, k) == "degisiklik yok"
    assert len(k.yazilan) == 1


def test_senkron_eski_yolu_gunceller_ve_loglar(caplog):
    k = SahteKayit('"C:\\eski\\pythonw.exe" "C:\\eski\\baslat_sessiz.pyw" --arka-plan')
    with caplog.at_level("WARNING", logger="derstakip.otomatik_baslatma"):
        assert ob.senkronla(True, k) == "guncellendi"
    assert k.deger == ob.komut()
    assert "eski" in caplog.text


def test_senkron_kapaliysa_kaldirir():
    k = SahteKayit("x")
    assert ob.senkronla(False, k) == "kaldirildi"
    assert k.deger is None
    assert ob.senkronla(False, k) == "degisiklik yok"


def test_senkron_hata_uygulamayi_durdurmaz():
    class Bozuk(SahteKayit):
        def yaz(self, d):
            raise OSError("izin yok")
    assert ob.senkronla(True, Bozuk()) == "hata"


# ---------------------------------------------------------------- ayarlar bolumu
def test_ayar_kutusu_registry_okur_ve_yazar(servisler):
    from ui.baslangic_ayarlari import BaslangicBolumu
    k = SahteKayit()
    b = BaslangicBolumu(servisler, kayit=k)
    assert not b.chk_otomatik.isChecked()
    b.chk_otomatik.setChecked(True)                      # Kaydet'e kadar hicbir sey yazilmaz
    assert k.deger is None
    assert b.kaydet() and k.deger == ob.komut() and servisler.settings.get("general.otomatik_baslat") is True
    b.chk_otomatik.setChecked(False)
    b.chk_tepsi.setChecked(False)
    assert b.kaydet()
    assert k.deger is None and servisler.settings.get("general.otomatik_baslat") is False
    assert servisler.settings.get("general.kapatinca_tepsiye") is False


def test_kapatinca_tepsiye_varsayilani_otomatik_baslatmaya_baglidir(servisler):
    from ui.baslangic_ayarlari import kapatinca_tepsiye_mi
    assert kapatinca_tepsiye_mi(servisler.settings) is True          # otomatik baslat varsayilan acik
    servisler.settings.set("general.otomatik_baslat", False)
    assert kapatinca_tepsiye_mi(servisler.settings) is False
    servisler.settings.set("general.kapatinca_tepsiye", True)
    assert kapatinca_tepsiye_mi(servisler.settings) is True


def test_baslangic_bolumu_kayitli():
    import ui.baslangic_ayarlari  # noqa: F401
    from ui.ayar_bolumleri import ayar_bolumleri
    assert any(b.anahtar == "baslangic" for b in ayar_bolumleri())


# ---------------------------------------------------------------- --arka-plan + tepsi
def test_arka_plan_pencereyi_gostermez(servisler):
    from app.main import baslangic_goster
    w = _pencere(servisler)
    t = SahteTepsi()
    baslangic_goster(w, t, arka_plan=True)
    assert t.gosterildi and not w.isVisible() and not w.isMinimized()


def test_arka_plan_tepsi_yoksa_simge_durumunda(servisler):
    from app.main import baslangic_goster
    w = _pencere(servisler)
    baslangic_goster(w, SahteTepsi(kullanilabilir=False), arka_plan=True)
    assert w.isMinimized()


def test_normal_baslangic_pencereyi_gosterir(servisler):
    from app.main import baslangic_goster
    w = _pencere(servisler)
    baslangic_goster(w, SahteTepsi(), arka_plan=False)
    assert w.isVisible()


def test_x_tepsiye_kucultur_ve_balon_bir_kez(servisler):
    t = SahteTepsi()
    w = _pencere(servisler, t)
    w.show()
    assert w.close() is False                   # closeEvent yok sayildi
    assert not w.isVisible() and not w._kapandi and t.balon == 1


def test_gercek_tepsi_balonu_yalniz_ilk_seferde(servisler, app):
    from ui.tepsi import Tepsi
    w = _pencere(servisler)
    t = Tepsi(w)
    gosterilen = []
    t._balon_goster = lambda: gosterilen.append(1)
    assert t.ilk_balon() is True and t.ilk_balon() is False
    assert gosterilen == [1]


def test_ayar_kapaliyken_normal_kapanir(servisler):
    servisler.settings.set("general.kapatinca_tepsiye", False)
    t = SahteTepsi()
    w = _pencere(servisler, t)
    w.show()
    w.close()
    assert w._kapandi and t.balon == 0


def test_tepsi_yoksa_normal_kapanir(servisler):
    w = _pencere(servisler, SahteTepsi(kullanilabilir=False))
    w.show()
    w.close()
    assert w._kapandi


def test_cikis_yap_tepsi_olsa_da_kapatir(servisler, monkeypatch):
    cikti = []
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: cikti.append(1)))
    w = _pencere(servisler, SahteTepsi())
    w.show()
    w.cikis_yap()
    assert w._kapandi and cikti


def test_dosya_menusu_cikis_var(servisler):
    w = _pencere(servisler)
    assert w.eylem_cikis.text() == "Çıkış"


def test_pencereyi_goster_gizliyken_acar(servisler):
    w = _pencere(servisler, SahteTepsi())
    w.show()
    w.close()
    assert not w.isVisible()
    w.pencereyi_goster()
    assert w.isVisible()


# ---------------------------------------------------------------- tek ornek
@pytest.mark.yavas
def test_ikinci_ornek_mevcut_pencereyi_one_getirir(servisler, tmp_path, app):
    from app.main import goster_sunucusu, mevcut_ornege_goster_de, sunucu_adi
    ad = sunucu_adi(tmp_path / "x.db")
    w = _pencere(servisler, SahteTepsi())
    sunucu = goster_sunucusu(ad, w)
    assert not w.isVisible()
    import subprocess
    import sys
    import time
    kod = ("import sys; sys.path.insert(0, sys.argv[1]); "
           "from PySide6.QtWidgets import QApplication; a = QApplication([]); "
           "from app.main import mevcut_ornege_goster_de as m; sys.exit(0 if m(sys.argv[2], 3000) else 1)")
    p = subprocess.Popen([sys.executable, "-c", kod, str(ob.PROJE_KOKU), ad],
                         env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})     # gercek ikinci surec
    bitis = time.time() + 30
    while time.time() < bitis and p.poll() is None:
        app.processEvents()
        time.sleep(0.01)
    assert p.poll() == 0
    app.processEvents()
    assert w.isVisible()
    sunucu.close()


def test_sunucu_yoksa_bildirim_basarisiz(tmp_path, app):
    from app.main import mevcut_ornege_goster_de, sunucu_adi
    assert mevcut_ornege_goster_de(sunucu_adi(tmp_path / "yok.db"), bekleme_ms=100) is False


def test_tek_ornek_kilidi_korunur(tmp_path, app):
    from app.main import tek_ornek_kilidi
    db = tmp_path / "k.db"
    k1 = tek_ornek_kilidi(db)
    assert k1 is not None and tek_ornek_kilidi(db) is None
    k1.unlock()
