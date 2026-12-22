"""Tur 3 arayuz incelemesi (asama 4) regresyon testleri: gercek MainWindow / MainPage, gercek SQLite.

1  Tepsideki kullaniciya kapanis hatirlatmasi her gece gelir (bayrak hatirlatma penceresi gecince biter).
4  "Sıfırla" yalniz bostayken etkin; molada cagrilsa da gunu silmez, halka tutarli kalir.
5  Kamera olayinda mesaj message sutununa, zaman +03 ISO; eski yanlis satirlar duzeltilir.
7  Mini pencere gizliyken zamanlayicisi durur, gorununce yeniden baslar.
8  Modal (niyet / oturum sonu) acikken tepsiden Cikis: kapanis temizliginden sonra yeni oturum acilmaz.
9  Koc Yuksek modda yalniz denetcinin onayladigi sitede ilk tiklama kullanici kartina baglidir.
2  PC site engeli: bilinen alt alanlar yazilir; kalan sinir kullaniciya ipucunda soylenir.
"""
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QMessageBox

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.dialogs import niyet_dialog, oturum_sonu
from ui.main_window import MainWindow

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def pencere(tmp_path, app, monkeypatch):
    oy.varsayilan().temizle()
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", lambda *a, **k: None)
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    kim = s.courses.create("Kimya", "#38bdf8")
    mat = s.courses.create("Matematik", "#f59e0b")
    s.breaks.add_earned(0, 900, reason="work")
    s.kim = kim["id"] if isinstance(kim, dict) else kim
    s.mat = mat["id"] if isinstance(mat, dict) else mat
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    w.show()
    yield w
    w.close()
    oy.varsayilan().temizle()


def _ders_sec(ana, cid):
    ana.course_combo.setCurrentIndex(ana.course_combo.findData(cid))


def _acik_oturum_sayisi(s):
    return s.db.conn.execute("SELECT COUNT(*) FROM work_sessions WHERE ended_at IS NULL").fetchone()[0]


# ----------------------------------------------------------------------------- 1: iki gece tepside
def test_kapanis_balonu_tepsideki_kullaniciya_her_gece_gelir(pencere, monkeypatch):
    from services.kapanis_servisi import KapanisServisi
    from ui.dialogs import kapanis_dialog
    zaman = {"mi": True}
    kartlar, balonlar = [], []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda p, kap: kartlar.append(1) or "kart")
    monkeypatch.setattr(KapanisServisi, "hatirlatma_zamani_mi", lambda self, simdi=None: zaman["mi"])
    monkeypatch.setattr(pencere, "_bilgi_balonu", lambda metin: balonlar.append(metin))
    pencere.tepsi = SimpleNamespace(kullanilabilir=True, simge=None, ilk_balon=lambda: None)
    try:
        pencere.hide()
        pencere.kapanis_kontrol()                       # 1. gece 23:35, tepside: balon
        assert len(balonlar) == 1 and kartlar == []
        zaman["mi"] = False
        pencere.kapanis_kontrol()                       # gece yarisi gecti; pencere hic acilmadi
        pencere.pencereyi_goster()                      # ertesi gun 10:00 acilir: kart yok (saat gecti)
        QApplication.processEvents()
        assert kartlar == []
        pencere.hide()
        zaman["mi"] = True
        pencere.kapanis_kontrol()                       # 2. gece 23:35, yine tepside: yeni balon
        assert len(balonlar) == 2
        pencere.kapanis_kontrol()                       # ayni gece ikinci denetim: tek balon
        assert len(balonlar) == 2
        pencere.pencereyi_goster()                      # balona tiklayinca kart gelir
        QApplication.processEvents()
        assert kartlar == [1]
    finally:
        pencere.tepsi = None


# ----------------------------------------------------------------------------- 4: molada Sifirla
def test_gunu_sifirla_yalniz_bostayken_etkin_ve_molada_gunu_silmez(pencere, monkeypatch):
    from ui import mesaj_kutusu
    ana, s = pencere.pages[ANA], pencere.services
    bilgiler, sorular = [], []
    monkeypatch.setattr(mesaj_kutusu, "bilgi", lambda p, baslik, metin: bilgiler.append(metin))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: sorular.append(1) or QMessageBox.Yes))
    assert ana.btn_gunu_sifirla.isEnabled()
    _ders_sec(ana, s.kim)
    ana._start_session()
    assert ana._makine.durum.mod == "CALISMA" and not ana.btn_gunu_sifirla.isEnabled()
    ana._use_break()
    assert ana._makine.durum.mod == "MOLA" and not ana.btn_gunu_sifirla.isEnabled()
    ana._reset_today()                                  # kisayol / eski cagiran: dugme kapaliyken de guvenli
    assert sorular == [] and len(bilgiler) == 1
    d = ana._makine.durum
    assert d.mod == "MOLA" and d.aktif_oturum is not None and _acik_oturum_sayisi(s) == 1
    assert ana.circular_timer.time_text != "00:00" or d.mola_modu
    ana._stop_session()
    assert ana._makine.durum.mod in ("CALISMA", "BOS")
    if ana._makine.durum.mod == "CALISMA":
        ana._stop_session()
    assert ana._makine.durum.mod == "BOS" and ana.btn_gunu_sifirla.isEnabled()
    ana._reset_today()                                  # bostayken: sorar ve siler
    assert sorular == [1]
    assert s.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0


# ----------------------------------------------------------------------------- 7: mini pencere
def test_mini_pencere_gizliyken_zamanlayici_durur(pencere):
    s = pencere.services
    s.settings.set("general.mini_pencere", "1")
    pencere._mini_guncelle()
    mini = pencere.mini
    assert mini is not None and mini.isVisible() and mini._zaman.isActive()
    s.settings.set("general.mini_pencere", "0")
    pencere._mini_guncelle()
    assert not mini.isVisible() and not mini._zaman.isActive()
    s.settings.set("general.mini_pencere", "1")
    pencere._mini_guncelle()
    assert mini.isVisible() and mini._zaman.isActive()


# ----------------------------------------------------------------------------- 8: modal acikken Cikis
@pytest.fixture
def cikis_yamali(monkeypatch):
    monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: None))


def test_niyet_acikken_cikis_yeni_oturum_acmaz(pencere, monkeypatch, cikis_yamali):
    ana, s = pencere.pages[ANA], pencere.services

    def _niyet(*a, **k):
        pencere.cikis_yap()                             # tepsi "Çıkış": temizlik calisir, ic ice dongu biter
        return None
    monkeypatch.setattr(niyet_dialog, "niyet_al", _niyet)
    _ders_sec(ana, s.kim)
    ana._start_session()
    assert pencere._kapandi and ana._makine.durum.mod == "BOS" and _acik_oturum_sayisi(s) == 0


def test_oturum_sonu_acikken_cikis_ders_gecisinde_yeni_oturum_acmaz(pencere, monkeypatch, cikis_yamali):
    ana, s = pencere.pages[ANA], pencere.services
    _ders_sec(ana, s.kim)
    ana._start_session()
    assert ana._makine.durum.mod == "CALISMA"

    def _sonu(*a, **k):
        pencere.cikis_yap()
        return {"devam": True}                          # "15 dk daha" secilmis olsa bile
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", _sonu)
    _ders_sec(ana, s.mat)
    ana._start_session()                                # Matematik'e gecis: Kimya kapanir, kart acikken Cikis
    assert pencere._kapandi
    assert _acik_oturum_sayisi(s) == 0
    assert s.db.conn.execute("SELECT COUNT(*) FROM work_sessions WHERE course_id = ?", (s.mat,)).fetchone()[0] == 0


def test_cikis_yoksa_ders_gecisi_eskisi_gibi(pencere):
    ana, s = pencere.pages[ANA], pencere.services
    _ders_sec(ana, s.kim)
    ana._start_session()
    _ders_sec(ana, s.mat)
    ana._start_session()
    d = ana._makine.durum
    assert d.mod == "CALISMA" and d.aktif_oturum["course_id"] == s.mat and _acik_oturum_sayisi(s) == 1


# ----------------------------------------------------------------------------- 5: kamera olaylari
def _kamera_db(tmp_path):
    db = tmp_path / "k.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE camera_events (id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL, "
                "course_id INTEGER, message TEXT, ts TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0)")
    con.commit()
    con.close()
    return str(db)


def test_kamera_olayi_mesaji_message_sutununa_ve_tr_saatiyle_yazar(tmp_path):
    from takipkamera import olay_kaydi as ok
    db = _kamera_db(tmp_path)
    an = datetime(2026, 12, 20, 9, 30, 15, 123456, tzinfo=timezone.utc)
    assert ok.write_camera_event("person_lost", "Vucut 7 sn gorulmedi", db_path=db, simdi=an)
    assert ok.write_camera_event("phone_seen", db_path=db, simdi=an, course_id=3)
    with pytest.raises(TypeError):                      # eski yanlis kullanim: metin course_id olamaz
        ok.write_camera_event("x", course_id="Telefon algilandi", db_path=db)
    satirlar = sqlite3.connect(db).execute("SELECT event_type, course_id, message, ts FROM camera_events").fetchall()
    assert satirlar == [("person_lost", None, "Vucut 7 sn gorulmedi", "2026-12-20T12:30:15+03:00"),
                        ("phone_seen", 3, None, "2026-12-20T12:30:15+03:00")]
    # uygulamanin okudugu bicim (Clock.now_iso ile ayni): kamera koprusu olayi tuketebilir
    datetime.fromisoformat(satirlar[0][3])


def test_kamera_olay_yazimi_kapaliyken_yazmaz(tmp_path, monkeypatch):
    from takipkamera import olay_kaydi as ok
    db = _kamera_db(tmp_path)
    monkeypatch.setattr(ok, "OLAY_YAZ", False)
    assert ok.write_camera_event("phone_seen", "m", db_path=db) is False
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM camera_events").fetchone()[0] == 0


def test_eski_kamera_satirlari_duzeltilir_ve_tekrar_zararsiz(tmp_path):
    from takipkamera import olay_kaydi as ok
    db = _kamera_db(tmp_path)
    con = sqlite3.connect(db)
    con.executemany("INSERT INTO camera_events(event_type, course_id, message, ts) VALUES (?,?,?,?)", [
        ("person_lost", "Vucut 7 sn gorulmedi", None, "2026-12-19 21:30:00"),      # eski surum: mesaj + UTC
        ("phone_seen", 2, "dogru", "2026-12-20T10:00:00+03:00"),                   # dogru satir: dokunulmaz
    ])
    con.commit()
    assert ok.eski_satirlari_duzelt(con) == 1
    assert ok.eski_satirlari_duzelt(con) == 0
    assert con.execute("SELECT course_id, message, ts FROM camera_events ORDER BY id").fetchall() == [
        (None, "Vucut 7 sn gorulmedi", "2026-12-20T00:30:00+03:00"), (2, "dogru", "2026-12-20T10:00:00+03:00")]
    assert ok.eski_satirlari_duzelt(sqlite3.connect(":memory:")) == 0           # tablo yok: hata yok


def test_acilista_eski_kamera_satirlari_duzeltilir(tmp_path):
    from app import main as uygulama
    db = Database(str(tmp_path / "a.db"))
    migrate(db)
    db.conn.execute("INSERT INTO camera_events(event_type, course_id, message, ts) VALUES "
                    "('phone_gone', 'Telefon birakildi', NULL, '2026-12-19 08:00:00')")
    db.conn.commit()
    uygulama._kamera_olaylarini_duzelt(db)
    assert tuple(db.conn.execute("SELECT course_id, message, ts FROM camera_events").fetchone()) == (
        None, "Telefon birakildi", "2026-12-19T11:00:00+03:00")


def test_denetci_ayni_yazma_kuralini_kullanir(tmp_path, monkeypatch):
    """denetci.py (cv2/mediapipe ister) sahte modullerle ice aktarilir: konumsal ikinci arguman mesajdir."""
    import importlib
    import sys
    from unittest import mock
    kamera = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "takipkamera")
    for ad in ("cv2", "mediapipe", "mediapipe.tasks", "mediapipe.tasks.python", "mediapipe.tasks.python.vision"):
        monkeypatch.setitem(sys.modules, ad, mock.MagicMock())
    monkeypatch.syspath_prepend(kamera)
    for ad in ("denetci", "olay_kaydi", "kamera_testi", "el_testi", "pose_testi", "yolo_telefon_testi"):
        monkeypatch.delitem(sys.modules, ad, raising=False)
    denetci = importlib.import_module("denetci")
    db = _kamera_db(tmp_path)
    assert denetci.write_camera_event("phone_gone", "Telefon birakildi", db_path=db)
    monkeypatch.setattr(denetci, "OLAY_YAZ", False)
    assert denetci.write_camera_event("phone_seen", "x", db_path=db) is False
    assert sqlite3.connect(db).execute("SELECT event_type, course_id, message FROM camera_events").fetchall() == [
        ("phone_gone", None, "Telefon birakildi")]
    for ad in ("denetci", "olay_kaydi", "kamera_testi", "el_testi", "pose_testi", "yolo_telefon_testi"):
        sys.modules.pop(ad, None)


# ----------------------------------------------------------------------------- 9: Koc tiklama kapisi
C = "mcp__claude-in-chrome__"
GIT = (C + "navigate", {"url": "https://tr.wikipedia.org/wiki/Mol", "tabId": 7})
TIK = (C + "computer", {"action": "left_click", "tabId": 7})


class _Kul:
    def __init__(self, *yanitlar):
        self.yanitlar, self.kartlar = list(yanitlar), []

    def __call__(self, kart):
        self.kartlar.append(kart)
        return self.yanitlar.pop(0) if self.yanitlar else "zaman_asimi"


def _izinler():
    from eklentiler.koc import kapi
    depo = {"k": []}
    return kapi.SiteIzinleri(lambda: depo["k"], lambda k: depo.__setitem__("k", k))


def test_koc_yalniz_denetci_onayli_sitede_ilk_tiklama_kart_ister():
    from eklentiler.koc import kapi
    kul = _Kul("hayir")
    g = kapi.KapiDenetcisi(_izinler(), lambda istek: {"karar": "guvenli", "neden": "ansiklopedi"}, kul, "m")
    assert g.karar(*GIT) == (True, "denetçi: güvenli") and kul.kartlar == []
    izin, neden = g.karar(*TIK)
    assert not izin and "izin vermedi" in neden and len(kul.kartlar) == 1 and kul.kartlar[0]["tur"] == "tiklama"
    assert g.karar(*GIT)[0]                                         # gezinme izni durur
    assert g.karar(*TIK)[0] is False and len(kul.kartlar) == 1      # ayni istekte yeniden sorulmaz
    assert g.izinler.izinli_siteler() == []                         # tiklama reddi kalici "hayir" kaydi degil


def test_koc_tiklama_kartla_onaylaninca_istek_boyunca_serbest():
    from eklentiler.koc import kapi
    kul = _Kul("evet")
    g = kapi.KapiDenetcisi(None, lambda istek: {"karar": "guvenli", "neden": ""}, kul, "m")
    assert g.karar(*GIT)[0]
    assert g.karar(*TIK) == (True, "onaylı sitede tıklama") and len(kul.kartlar) == 1
    assert g.karar(*GIT)[0] and g.karar(*TIK)[0] and len(kul.kartlar) == 1


def test_koc_kullanici_onayli_ya_da_izinli_sitede_tiklama_kartsiz():
    from eklentiler.koc import kapi
    # Gezinmeyi kullanici kartla onayladi (denetci gezinmeye supheli, sayfadaki tiklamaya guvenli): tiklama sorulmaz
    kul = _Kul("evet")
    g = kapi.KapiDenetcisi(None, lambda istek: {"karar": "guvenli" if istek["adim"]["tur"] == "tiklama"
                                                else "supheli", "neden": "?"}, kul, "m")
    assert g.karar(*GIT)[0] and len(kul.kartlar) == 1
    assert g.karar(*TIK)[0] and len(kul.kartlar) == 1
    # Kalici izin listesindeki site ("Her zaman"): tiklama kartsiz
    iz = _izinler()
    iz.kaydet("tr.wikipedia.org", "her_zaman")
    kul2 = _Kul()
    g2 = kapi.KapiDenetcisi(iz, lambda istek: {"karar": "guvenli", "neden": ""}, kul2, "m")
    assert g2.karar(*GIT) == (True, "izin listesindeki site")
    assert g2.karar(*TIK)[0] and kul2.kartlar == []


# ----------------------------------------------------------------------------- 2: PC alt alan siniri
def test_pc_site_engeli_bilinen_alt_alanlari_yazar_ve_siniri_soyler():
    from eklentiler.site_engeli import alanlar as al
    g = al.genislet(["reddit.com"])
    assert {"reddit.com", "www.reddit.com", "old.reddit.com", "new.reddit.com", "i.reddit.com"} <= set(g)
    assert "old.www.reddit.com" not in g and len(set(g)) == len(g)
    assert al.genislet(["old.reddit.com"]) == ["old.reddit.com"]          # alt alan genisletilmez
    assert al.genislet(["ornek.com"]) == ["ornek.com", "www.ornek.com", "m.ornek.com", "mobile.ornek.com"]
    not_ = al.pc_kapsam_notu(["reddit.com"])
    assert "old.reddit.com" in not_ and "tüm alt alanlarıyla" in not_ and "ayrıca" in not_
    assert al.pc_kapsam_notu([]) == "" and al.ekleme_notu(["127.0.0.1"]) == ""


def test_site_satiri_ipucu_pc_adlarini_gosterir(app):
    from eklentiler.site_engeli.gorunum_bilesenleri import SiteSatiri
    s = {"kimlik": "r", "ad": "reddit.com", "alanlar": ["reddit.com"], "pc": True, "telefon": True,
         "hedef": "ikisi", "aktif": True}
    r = SiteSatiri(s, lambda *a: None, lambda *a: None)
    assert "old.reddit.com" in r.toolTip() and "Telefonda" in r.toolTip()


# ----------------------------------------------------------------------------- 6: oyun koku kesfi, ag surucusu
def test_oyun_koku_kesfi_yalniz_yerel_sabit_surucuye_dokunur():
    from eklentiler.oyun_engelleyici import surecler as sr
    turler = {"C:\\": sr.DRIVE_FIXED, "D:\\": sr.DRIVE_FIXED, "Z:\\": 4, "E:\\": 2, "F:\\": 5}   # 4 ag, 2 USB, 5 CD

    def tur(kok):
        if kok == "Y:\\":
            raise OSError("okunamadi")
        return turler[kok]
    adaylar = ("C:\\", "D:\\", "E:\\", "F:\\", "Y:\\", "Z:\\")
    assert sr.sabit_suruculer(adaylar, tur) == ("C:\\", "D:\\")
    assert sr.yerel_suruculer(lambda: adaylar, tur) == ("C:\\", "D:\\")
    okunan = []

    def oku(yol):
        okunan.append(yol)
        return None
    kokler = sr.oyun_kokleri(ortam={}, metin_oku=oku, suruculer=lambda: sr.yerel_suruculer(lambda: adaylar, tur),
                             steam_yolu=lambda: None)
    surucu_harfleri = {y[:3].upper() for y in okunan} | {k[:3].upper() for k in kokler}
    assert surucu_harfleri == {"C:\\", "D:\\"}           # ag/USB/CD surucusunde hic dosya acilmaz
    assert sr.yerel_suruculer(lambda: (_ for _ in ()).throw(OSError("x")), tur) == ()


# ----------------------------------------------------------------------------- surdurulebilirlik
def test_kapanis_temizligi_ana_sayfa_zamanlayicilarini_durdurur(pencere):
    """Yigindaki MainPage'in closeEvent'i uretimde cagrilmaz; temizlik zamanlayicilarini kendisi durdurur."""
    from PySide6.QtCore import QTimer
    ana = pencere.pages[ANA]
    ana.timer.start()
    assert any(t.isActive() for t in ana.findChildren(QTimer))
    pencere._kapanis_temizligi()
    assert not any(t.isActive() for t in ana.findChildren(QTimer))


def test_arayuz_hatalari_print_yerine_gunluge_yazilir(pencere, monkeypatch, caplog, capsys):
    from services.kapanis_servisi import KapanisServisi

    def patla(self, simdi=None):
        raise RuntimeError("deneme hatasi")
    monkeypatch.setattr(KapanisServisi, "hatirlatma_zamani_mi", patla)
    caplog.set_level("WARNING", logger="derstakip.ui.main_window")
    assert pencere.kapanis_kontrol() is None
    assert any(r.levelname == "WARNING" and "deneme hatasi" in r.getMessage() for r in caplog.records)
    assert "deneme hatasi" not in capsys.readouterr().out


# ----------------------------------------------------------------------------- kapsanmayan yollar
def test_ana_sayfaya_donunce_ders_kutusu_tazelenir(pencere):
    """MainPage yigina (ParentChange) baglanir: baska sayfada eklenen ders, ana sayfaya donunce kutuda gorunur."""
    ana, s = pencere.pages[ANA], pencere.services
    pencere.sidebar.setCurrentRow(1)                    # Dersler
    assert pencere.stack.currentWidget() is not ana
    yeni = s.courses.create("Fizik", "#10b981")
    yeni_id = yeni["id"] if isinstance(yeni, dict) else yeni
    assert ana.course_combo.findData(yeni_id) < 0
    pencere.sidebar.setCurrentRow(0)                    # ana sayfaya don
    assert pencere.stack.currentWidget() is ana and ana.course_combo.findData(yeni_id) >= 0


def test_windows_oturum_kapanisi_son_ani_ve_kapanis_izini_yazar(pencere, monkeypatch):
    """commitDataRequest (Windows oturumu kapanirken): pencere tepside olsa da son canli an ve "cikis" izi yazilir,
    temizlik (eklentilerin kaldirilmasi) yapilmaz; kapanis iptal edilirse uygulama oldugu gibi surer."""
    ana = pencere.pages[ANA]
    olaylar = []
    monkeypatch.setattr(ana, "kapanis_kaydi", lambda: olaylar.append("son_an"))
    monkeypatch.setattr(pencere, "_kapanis_izi_yaz", lambda tur: olaylar.append(tur))
    kaldirilan = []
    monkeypatch.setattr(pencere.eklentiler, "kaldir_hepsi", lambda: kaldirilan.append(1))
    pencere.hide()
    pencere.oturum_kapanisi_hazirla(object())
    assert olaylar == ["son_an", "cikis"] and kaldirilan == [] and not pencere._kapandi
    pencere._kapanis_temizligi()                        # gercek cikis: iz yine yazilir, temizlik bir kez
    olaylar.clear()
    pencere.oturum_kapanisi_hazirla(object())           # temizlikten sonra ikinci kez iz yazilmaz
    assert olaylar == ["son_an"] and kaldirilan == [1]
