"""P9: Ayarlar bolumleri (dogrulama, kaydetme), yatis hatirlatmasi (oturumda bir kez), sinav geri sayimi."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox, QSizePolicy

from core import ayar_dogrulama as ad
from core import olay_yolu as oy
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
BOLUMLER = ["hedef", "mola_asim", "oturum", "gun", "kamera", "yatis", "sinav"]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz(monkeypatch):
    mesajlar = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: mesajlar.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *a, **k: mesajlar.append(a[2]) or QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.Ok))
    oy.varsayilan().temizle()
    yield mesajlar
    oy.varsayilan().temizle()


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "p9a.db"))
    migrate(db)
    s = ServiceContainer(db)
    s.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    s.courses.create("Kimya", "#35C987", work_minutes=20)
    yield s
    db.close()


def _ayarlar(servis):
    from ui.pages.settings_page import SettingsPage
    return SettingsPage(servis)


# ----------------------------------------------------------------------------- dogrulayicilar
def test_dogrulayicilar():
    assert ad.tam_sayi("30", 5, 240) == 30 and ad.tam_sayi(30.0, 5, 240) == 30
    for kotu in ("4", "241", "abc", "", None, 3.5, True):
        with pytest.raises(ValueError):
            ad.tam_sayi(kotu, 5, 240)
    assert ad.ondalik("1,1", 0.5, 3.0) == 1.1
    with pytest.raises(ValueError):
        ad.ondalik("3.5", 0.5, 3.0)
    assert ad.saat_dogrula("00:30") == "00:30" and ad.saat_dogrula(" 23:59 ") == "23:59"
    for kotu in ("24:00", "0:30", "12:60", "1230", "", "ab:cd"):
        with pytest.raises(ValueError):
            ad.saat_dogrula(kotu)
    assert ad.tarih_dogrula("2027-06-19") == "2027-06-19" and ad.tarih_dogrula("") == ""
    for kotu in ("2027-13-01", "27-06-19", "2027/06/19", "2027-02-30", "yarin"):
        with pytest.raises(ValueError):
            ad.tarih_dogrula(kotu)
    with pytest.raises(ValueError):
        ad.tarih_dogrula("", bos_olabilir=False)


def test_yatis_penceresi():
    d = lambda h, m: datetime(2026, 12, 2, h, m)
    assert ad.yatis_penceresinde_mi(d(0, 30)) and ad.yatis_penceresinde_mi(d(3, 59))
    assert not ad.yatis_penceresinde_mi(d(0, 29)) and not ad.yatis_penceresinde_mi(d(4, 0))
    assert not ad.yatis_penceresinde_mi(d(15, 0))
    assert ad.yatis_penceresinde_mi(d(23, 45), "23:30") and ad.yatis_penceresinde_mi(d(1, 0), "23:30")
    assert not ad.yatis_penceresinde_mi(d(23, 10), "23:30")
    assert ad.yatis_penceresinde_mi(d(0, 30), "gecersiz")                         # bozuk ayar: varsayilan 00:30


def test_sinav_geri_sayim():
    bugun = date(2026, 12, 1)
    assert ad.sinav_geri_sayim("2027-01-15", bugun) == "TYT'ye 45 gün"
    assert ad.sinav_geri_sayim("2026-12-02", bugun) == "TYT'ye 1 gün"
    assert ad.sinav_geri_sayim("2026-12-01", bugun) == "TYT bugün"
    assert ad.sinav_geri_sayim("", bugun) is None and ad.sinav_geri_sayim(None, bugun) is None
    assert ad.sinav_geri_sayim("2026-11-30", bugun) is None                       # gecmis
    assert ad.sinav_geri_sayim("bozuk", bugun) is None


# ----------------------------------------------------------------------------- bolumler
def test_bolumler_ve_gorunum(servis, app):
    s = _ayarlar(servis)
    for k in BOLUMLER + ["eklentiler", "baslangic"]:
        assert k in s.bolumler, k                                                 # mevcut bolumler korunur
    assert not s.bolum_hatalari
    assert s.goal_spin.value() == 240 and list(s.tema_dugmeleri) == ["acik", "koyu"]
    assert [b.text() for b in s.tema_dugmeleri.values()] == ["Aydınlık", "Karanlık"]
    assert s.secili_tema() in ("acik", "koyu")                                    # tema: arayuz deposundan okunur
    assert s.save_btn.sizePolicy().horizontalPolicy() == QSizePolicy.Fixed       # tam genislik degil
    assert s.save_btn.objectName() == "primary"
    h = s.bolumler["hedef"]
    assert set(h.alanlar) == {"hedef.mod", "hedef.elle_dk", "hedef.cekirdek_dk", "hedef.carpan", "work.debt_max_minutes",
                              "work.carry_over_enabled"}
    assert h.alanlar["hedef.mod"].currentData() == "uyarlanir" and h.alanlar["hedef.cekirdek_dk"].value() == 30
    assert set(s.bolumler["mola_asim"].alanlar) == {"break.need_break_daily_quota", "break.kapali_asim_ust_sinir_dk"}
    assert "Program sayfasından" in s.bolumler["mola_asim"].lbl_seviye.text()
    assert set(s.bolumler["oturum"].alanlar) == {"oturum.niyet_sor", "oturum.sonu_sor", "general.odak_modu",
                                                  "general.mini_pencere"}
    assert set(s.bolumler["gun"].alanlar) == {"general.day_start_hour", "kapanis.hatirlat", "kapanis.saat"}
    assert set(s.bolumler["kamera"].alanlar) == {"camera.asim_otomatik_donus"}
    assert s.bolumler["yatis"].alanlar["general.yatis_hatirlatma"].isChecked()
    assert s.bolumler["yatis"].alanlar["general.yatis_saati"].text() == "00:30"
    assert s.bolumler["sinav"].alanlar["general.sinav_tarihi"].text() == ""


def test_dogrulama_hatasi_hicbir_sey_yazmaz(servis, app, _temiz):
    s = _ayarlar(servis)
    s.goal_spin.setValue(200)
    s.bolumler["yatis"].alanlar["general.yatis_saati"].setText("25:99")
    s.bolumler["sinav"].alanlar["general.sinav_tarihi"].setText("19.06.2027")
    s.bolumler["gun"].alanlar["kapanis.saat"].setText("9:5")
    hatalar = s.bolumler["yatis"].dogrula() + s.bolumler["sinav"].dogrula() + s.bolumler["gun"].dogrula()
    assert len(hatalar) == 3 and any("SS:DD" in h for h in hatalar) and any("YYYY-AA-GG" in h for h in hatalar)
    assert s._save() is False
    assert servis.settings.get("work.daily_goal_minutes", 240) == 240              # hicbir sey yazilmadi
    assert servis.settings.get("general.yatis_saati") == "00:30"
    assert "SS:DD" in _temiz[-1]


def test_kaydetme(servis, app, _temiz):
    cagri = []
    from ui.pages.settings_page import SettingsPage
    s = SettingsPage(servis, on_theme_change=lambda: cagri.append(1))
    h = s.bolumler["hedef"]
    h.alanlar["hedef.mod"].setCurrentIndex(h.alanlar["hedef.mod"].findData("plan"))
    h.alanlar["hedef.cekirdek_dk"].setValue(45)
    h.alanlar["hedef.carpan"].setValue(1.25)
    h.alanlar["work.debt_max_minutes"].setValue(90)
    h.alanlar["work.carry_over_enabled"].setChecked(False)
    s.bolumler["mola_asim"].alanlar["break.kapali_asim_ust_sinir_dk"].setValue(20)
    s.bolumler["mola_asim"].alanlar["break.need_break_daily_quota"].setValue(3)
    niyet = s.bolumler["oturum"].alanlar["oturum.niyet_sor"]                      # uc secenek: dolu / sor / sorma
    assert niyet.currentData() == "dolu"                                          # yeni kurulum varsayilani
    niyet.setCurrentIndex(niyet.findData("sorma"))
    s.bolumler["oturum"].alanlar["general.mini_pencere"].setChecked(True)
    s.bolumler["kamera"].alanlar["camera.asim_otomatik_donus"].setChecked(True)
    s.bolumler["gun"].alanlar["kapanis.saat"].setText("22:45")
    s.bolumler["yatis"].alanlar["general.yatis_saati"].setText("01:15")
    s.bolumler["yatis"].alanlar["general.yatis_hatirlatma"].setChecked(False)
    s.bolumler["sinav"].alanlar["general.sinav_tarihi"].setText("2027-06-19")
    s.goal_spin.setValue(200)
    assert s._save() is True and cagri == [1]
    g = servis.settings.get
    from core import ayar_gevsetme as ag                                          # gevsetme ertesi gune ertelenir
    assert g("work.daily_goal_minutes") == 240 and ag.istenen_deger(servis.settings, "work.daily_goal_minutes") == 200
    assert g("hedef.mod") == "uyarlanir" and ag.istenen_deger(servis.settings, "hedef.mod") == "plan"
    assert g("hedef.cekirdek_dk") == 45 and g("hedef.carpan") == 1.25                     # sikilastirma: hemen
    assert g("work.debt_max_minutes") == 90                                             # sikilastirma: hemen
    assert g("work.carry_over_enabled") is True and ag.istenen_deger(servis.settings, "work.carry_over_enabled") is False
    assert g("break.kapali_asim_ust_sinir_dk") == 20
    assert g("break.need_break_daily_quota") == 2 and ag.istenen_deger(servis.settings, "break.need_break_daily_quota") == 3
    assert "geçerli olur" in _temiz[-1]
    assert g("oturum.niyet_sor") is False and g("general.mini_pencere") is True
    assert g("camera.asim_otomatik_donus") is True and g("kapanis.saat") == "22:45"
    assert g("general.yatis_saati") == "01:15" and g("general.yatis_hatirlatma") is False
    assert g("general.sinav_tarihi") == "2027-06-19"
    yeni = _ayarlar(servis)                                                       # yeniden acinca degerler yuklu
    assert yeni.goal_spin.value() == 200 and yeni.bolumler["hedef"].alanlar["hedef.cekirdek_dk"].value() == 45
    assert yeni.bolumler["sinav"].alanlar["general.sinav_tarihi"].text() == "2027-06-19"


def test_gun_baslangic_uyarisi(servis, app, _temiz):
    s = _ayarlar(servis)
    gun = s.bolumler["gun"]
    assert gun.lbl_uyari.isHidden()
    gun.alanlar["general.day_start_hour"].setValue(5)
    assert not gun.lbl_uyari.isHidden() and "hemen geçerli" in gun.lbl_uyari.text()
    gun.alanlar["general.day_start_hour"].setValue(4)
    assert gun.lbl_uyari.isHidden()
    gun.alanlar["general.day_start_hour"].setValue(3)
    assert s._save() is True and servis.settings.get("general.day_start_hour") == 3
    assert "hemen geçerli" in _temiz[-1]


def test_eski_ayarlar_yeniden_kaydedilince_bozulmaz(servis, app):
    s = _ayarlar(servis)
    assert s._save() is True
    for k, v in (("hedef.mod", "uyarlanir"), ("hedef.cekirdek_dk", 30), ("hedef.carpan", 1.1),
                 ("work.debt_max_minutes", 60), ("break.kapali_asim_ust_sinir_dk", 15), ("general.day_start_hour", 4),
                 ("kapanis.saat", "23:30"), ("general.yatis_saati", "00:30"), ("general.sinav_tarihi", "")):
        assert servis.settings.get(k) == v, k


# ----------------------------------------------------------------------------- yatis hatirlatmasi
def _pencere(servis, monkeypatch, mod="CALISMA"):
    from ui.main_window import MainWindow
    w = MainWindow(servis)
    w.pages["Ana Menü"].timer.stop()
    w.balonlar = []
    monkeypatch.setattr(w, "_bilgi_balonu", lambda m: w.balonlar.append(m))
    w.mod = mod
    monkeypatch.setattr(w, "_makine_modu", lambda: w.mod)
    return w


def test_yatis_hatirlatmasi_oturumda_bir_kez(servis, app, monkeypatch):
    w = _pencere(servis, monkeypatch)
    gece = datetime(2026, 12, 2, 0, 45, tzinfo=TZ)
    assert w.yatis_kontrol(datetime(2026, 12, 2, 0, 10, tzinfo=TZ)) is False      # henuz erken
    assert w.yatis_kontrol(gece) is True and w.balonlar == [ad.YATIS_METNI]
    assert "uyku da çalışmanın parçası" in w.balonlar[0] and w.balonlar[0] != w.balonlar[0].upper()
    assert w.yatis_kontrol(gece) is False and len(w.balonlar) == 1               # ayni oturum: tekrar yok
    w.mod = "MOLA"
    assert w.yatis_kontrol(gece) is False and len(w.balonlar) == 1               # mola da ayni oturum
    w.mod = "BOS"
    assert w.yatis_kontrol(gece) is False                                         # oturum bitti: hak yenilenir
    w.mod = "CALISMA"
    assert w.yatis_kontrol(gece) is True and len(w.balonlar) == 2                # yeni oturum
    w.close()


def test_yatis_hatirlatmasi_kosullar(servis, app, monkeypatch):
    w = _pencere(servis, monkeypatch)
    assert w.yatis_kontrol(datetime(2026, 12, 2, 15, 0, tzinfo=TZ)) is False      # gunduz
    assert w.yatis_kontrol(datetime(2026, 12, 2, 4, 30, tzinfo=TZ)) is False      # mantiksal gun basladi
    w.mod = "BOS"
    assert w.yatis_kontrol(datetime(2026, 12, 2, 1, 0, tzinfo=TZ)) is False      # oturum yok
    w.mod = "CALISMA"
    servis.settings.set("general.yatis_saati", "01:30")
    assert w.yatis_kontrol(datetime(2026, 12, 2, 1, 0, tzinfo=TZ)) is False      # ozel saat
    assert w.yatis_kontrol(datetime(2026, 12, 2, 1, 45, tzinfo=TZ)) is True
    w.mod = "BOS"
    w.yatis_kontrol(datetime(2026, 12, 2, 1, 45, tzinfo=TZ))
    w.mod = "CALISMA"
    servis.settings.set("general.yatis_hatirlatma", False)                        # ayardan kapatilabilir
    assert w.yatis_kontrol(datetime(2026, 12, 2, 1, 45, tzinfo=TZ)) is False
    assert len(w.balonlar) == 1
    w.close()


def test_yatis_zamanlayicisi_var(servis, app, monkeypatch):
    w = _pencere(servis, monkeypatch)
    assert w._yatis_zamani.isActive() and w._yatis_zamani.interval() == 60000
    w.close()


# ----------------------------------------------------------------------------- sinav geri sayimi (hedef seridi)
def test_hedef_seridinde_sinav_geri_sayimi(servis, app):
    from ui.main_window import MainWindow
    w = MainWindow(servis)
    ana = w.pages["Ana Menü"]
    ana.timer.stop()
    serit = ana.hedef_seridi
    assert serit is not None
    serit.yenile()
    assert serit.lbl_sinav.isHidden()                                             # bos: gosterilmez
    servis.settings.set("general.sinav_tarihi", "2027-01-15")
    serit.yenile()
    assert not serit.lbl_sinav.isHidden() and "TYT'ye 45 gün" in serit.lbl_sinav.text()
    servis.settings.set("general.sinav_tarihi", "2020-01-01")                     # gecmis: gizlenir
    serit.yenile()
    assert serit.lbl_sinav.isHidden()
    servis.settings.set("general.sinav_tarihi", "")
    serit.yenile()
    assert serit.lbl_sinav.isHidden()
    w.close()
