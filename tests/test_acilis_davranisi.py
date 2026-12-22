"""app/main.py ve baslat_sessiz.pyw acilis sirasi DAVRANIS olarak (eskiden kaynak metni aranarak sinaniyordu):
tek ornek kilidi veritabanindan once, migrate ServiceContainer'dan once, Windows acilisi ve Baslat kisayolu esitlenir,
acilis hatasi kayda yazilir, sessiz baslatici calistir()'i kullanir ve ice aktarma hatasini kaydeder."""
import os
import runpy
import shutil
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
import app.main as M  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


class _Dur(Exception):
    """main()'i istenen adimda durdurmak icin."""


@pytest.fixture
def sahne(monkeypatch, tmp_path):
    adimlar = []
    monkeypatch.setattr("core.gunluk_kaydi.kur", lambda kok: adimlar.append("kayit"))
    simgeler = []
    monkeypatch.setattr("core.uygulama_simgesi.kimlik_ver", lambda: simgeler.append("kimlik"))
    monkeypatch.setattr(M, "QIcon", lambda yol: yol)
    monkeypatch.setattr(M, "QApplication", lambda argv: types.SimpleNamespace(setWindowIcon=simgeler.append))
    mesajlar = []
    monkeypatch.setattr(M.QMessageBox, "information", staticmethod(lambda *a, **k: mesajlar.append(a[2])))
    return types.SimpleNamespace(adimlar=adimlar, mesajlar=mesajlar, simgeler=simgeler, tmp=tmp_path)


def test_ikinci_ornek_veritabanini_hic_acmadan_bilgiyle_kapanir(sahne, monkeypatch):
    monkeypatch.setattr(M, "tek_ornek_kilidi", lambda yol: sahne.adimlar.append("kilit") or None)
    monkeypatch.setattr(M, "mevcut_ornege_goster_de", lambda ad: False)
    monkeypatch.setattr(M, "Database", lambda *a: (_ for _ in ()).throw(AssertionError("DB acilmamaliydi")))
    with pytest.raises(SystemExit) as e:
        M.main()
    assert e.value.code == 0 and sahne.adimlar == ["kayit", "kilit"]
    assert sahne.mesajlar == [M.ZATEN_ACIK_METNI] and M.ZATEN_ACIK_METNI.startswith("Uygulama zaten açık")


def test_ikinci_ornek_mevcut_pencereyi_one_getirirse_mesaj_yok(sahne, monkeypatch):
    monkeypatch.setattr(M, "tek_ornek_kilidi", lambda yol: None)
    monkeypatch.setattr(M, "mevcut_ornege_goster_de", lambda ad: True)
    with pytest.raises(SystemExit):
        M.main()
    assert sahne.mesajlar == []


def test_acilis_sirasi_kilit_db_migrate_servis_esitlemeler_pencere(sahne, monkeypatch):
    from database.db import Database
    a = sahne.adimlar
    monkeypatch.setattr(M, "tek_ornek_kilidi", lambda yol: a.append("kilit") or object())
    monkeypatch.setattr(M, "Database", lambda yol: a.append("db") or Database(str(sahne.tmp / "d.db")))
    import database.migrations as mg
    asil_migrate = mg.migrate
    monkeypatch.setattr(mg, "migrate", lambda db: a.append("migrate") or asil_migrate(db))
    asil_servis = M.ServiceContainer
    monkeypatch.setattr(M, "ServiceContainer", lambda db: a.append("servis") or asil_servis(db))
    monkeypatch.setattr(M.otomatik_baslatma, "senkronla", lambda istenen: a.append(f"run:{istenen}"))
    import core.baslat_kisayolu as bk
    monkeypatch.setattr(bk, "senkronla", lambda *x, **k: a.append("kisayol"))
    monkeypatch.setattr(M, "MainWindow", lambda s: a.append("pencere") or (_ for _ in ()).throw(_Dur()))
    with pytest.raises(_Dur):
        M.main()
    import time
    son = time.monotonic() + 5
    while "kisayol" not in a and time.monotonic() < son:          # Baslat kisayolu arka plan is parcaciginda
        time.sleep(0.01)
    assert a[:6] == ["kayit", "kilit", "db", "migrate", "servis", "run:True"]
    assert "kisayol" in a and a.index("pencere") > a.index("run:True")
    assert sahne.simgeler[0] == "kimlik" and sahne.simgeler[1].endswith("carbon.ico")    # kimlik QApplication'dan once


def test_acilis_hatasi_kayda_yazilir_ve_cikis_kodu_1(monkeypatch):
    yazilan = []
    monkeypatch.setattr(M, "main", lambda: (_ for _ in ()).throw(RuntimeError("bozuk modul")))
    monkeypatch.setattr(M, "_acilis_hatasini_yaz", lambda e: yazilan.append(str(e)))
    with pytest.raises(SystemExit) as e:
        M.calistir()
    assert e.value.code == 1 and yazilan == ["bozuk modul"]


def _sessiz_kopya(tmp_path):
    hedef = tmp_path / "kurulum"
    hedef.mkdir()
    shutil.copy(KOK / "baslat_sessiz.pyw", hedef / "baslat_sessiz.pyw")
    return hedef


def test_sessiz_baslatici_calistiri_cagirir(tmp_path, monkeypatch):
    hedef = _sessiz_kopya(tmp_path)
    cagri = []
    sahte = types.ModuleType("app.main")
    sahte.calistir = lambda: cagri.append("calistir")
    monkeypatch.setitem(sys.modules, "app.main", sahte)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    runpy.run_path(str(hedef / "baslat_sessiz.pyw"), run_name="__main__")
    assert cagri == ["calistir"] and Path(os.getcwd()) == hedef           # cwd kurulum klasoru


def test_sessiz_baslatici_ice_aktarma_hatasini_kaydeder(tmp_path, monkeypatch):
    hedef = _sessiz_kopya(tmp_path)
    monkeypatch.setitem(sys.modules, "app.main", None)                     # ice aktarma ImportError verir
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(hedef / "baslat_sessiz.pyw"), run_name="__main__")
    assert e.value.code == 1
    kayit = (hedef / "carbon_hata.log").read_text(encoding="utf-8")
    assert "içe aktarma" in kayit and "app.main" in kayit
