"""P0 eklenti noktalari: core.gun yeniden disa aktarimi, database/ekler (EK_SEMALAR), ui/ayar_bolumleri,
ui/arayuz_ayarlari (eski depodan yalniz okuyarak goc), ui/pages/ana/yuvalar (yuva + oturum sinyalleri)."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


# ----------------------------------------------------------------------------- core.gun
def test_mantiksal_gun_eski_yoldan_ayni_fonksiyon():
    import core.gun as G
    import services.program_servisi as P
    assert P.mantiksal_bugun is G.mantiksal_bugun and P.gun_baslangic_saati is G.gun_baslangic_saati
    assert G.gun_baslangic_saati(None) == 4 and G.gun_baslangic_saati({"general.day_start_hour": 30}) == 23


# ----------------------------------------------------------------------------- database/ekler
def test_migrate_ek_semalari_calistirir(tmp_path, monkeypatch):
    import database.ekler as E
    cagrilan = []
    monkeypatch.setattr(E, "EK_SEMALAR", [])
    import database.migrations as M
    monkeypatch.setattr(M, "EK_SEMALAR", E.EK_SEMALAR)
    E.ek_sema_kaydet("CREATE TABLE IF NOT EXISTS p0_deneme(id INTEGER PRIMARY KEY);")
    E.ek_sema_kaydet("CREATE TABLE IF NOT EXISTS p0_deneme(id INTEGER PRIMARY KEY);")   # cift kayit yok
    E.ek_sema_kaydet(lambda db: cagrilan.append(db))
    assert len(E.EK_SEMALAR) == 2
    db = Database(str(tmp_path / "e.db"))
    migrate(db)
    migrate(db)                                               # tekrar calismasi guvenli
    adlar = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "p0_deneme" in adlar and "work_sessions" in adlar and len(cagrilan) == 2
    db.close()


def test_ek_sema_listesi_varsayilan_bos():
    from database.ekler import EK_SEMALAR
    assert isinstance(EK_SEMALAR, list)


# ----------------------------------------------------------------------------- ui/ayar_bolumleri
def test_ayar_bolumu_kayit_ve_sira(monkeypatch):
    import ui.ayar_bolumleri as A
    monkeypatch.setattr(A, "AYAR_BOLUMLERI", [])
    A.ayar_bolumu_kaydet("b", "B", lambda s: None, sira=20)
    A.ayar_bolumu_kaydet("a", "A", lambda s: None, sira=10)
    A.ayar_bolumu_kaydet("b", "B2", lambda s: None, sira=5)    # ayni anahtar yerine gecer
    assert [b.baslik for b in A.ayar_bolumleri()] == ["B2", "A"]


# ----------------------------------------------------------------------------- ui/arayuz_ayarlari
def _ini(yol):
    return QSettings(str(yol), QSettings.IniFormat)


def test_eski_depodan_yalniz_okuyarak_kopyalar(tmp_path, app):
    from ui.arayuz_ayarlari import GOC_ANAHTARI, eski_depodan_kopyala
    eski = _ini(tmp_path / "eski.ini")
    eski.setValue("program/zorlama_seviyesi", "siki")
    eski.setValue("istatistik/grafik_turu", "alan")
    eski.sync()
    once = (tmp_path / "eski.ini").read_bytes()

    class _SaltOkunur:                                        # eskiye yazma girisimi testi dusurur
        def allKeys(self):
            return eski.allKeys()

        def value(self, k, v=None):
            return eski.value(k, v)

        def __getattr__(self, ad):
            raise AssertionError(f"eski depoda yasak islem: {ad}")
    yeni = _ini(tmp_path / "yeni.ini")
    assert eski_depodan_kopyala(yeni, _SaltOkunur()) == 2
    assert yeni.value("program/zorlama_seviyesi") == "siki" and yeni.value("istatistik/grafik_turu") == "alan"
    assert yeni.value(GOC_ANAHTARI) is not None
    assert (tmp_path / "eski.ini").read_bytes() == once       # eski depo dosyasi degismedi
    eski.setValue("program/zorlama_seviyesi", "hafif")       # eski sonradan degisse de yeniden kopyalanmaz
    assert eski_depodan_kopyala(yeni, _SaltOkunur()) == 0 and yeni.value("program/zorlama_seviyesi") == "siki"


def test_yeni_depo_doluysa_dokunulmaz(tmp_path, app):
    from ui.arayuz_ayarlari import eski_depodan_kopyala
    eski = _ini(tmp_path / "eski.ini")
    eski.setValue("program/zorlama_seviyesi", "siki")
    yeni = _ini(tmp_path / "yeni.ini")
    yeni.setValue("program/zorlama_seviyesi", "orta")
    assert eski_depodan_kopyala(yeni, eski) == 0 and yeni.value("program/zorlama_seviyesi") == "orta"


# ----------------------------------------------------------------------------- yuvalar + sinyaller
@pytest.fixture
def ortam(tmp_path, app, monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    c = s.courses.create("Mat", "#38bdf8")
    return s, (c["id"] if isinstance(c, dict) else c)


def test_yuvalar_ve_oturum_sinyalleri(ortam, monkeypatch):
    import ui.pages.ana.yuvalar as Y
    from ui.pages.main_page import MainPage
    s, cid = ortam
    monkeypatch.setattr(Y, "UST_YUVA", [])
    monkeypatch.setattr(Y, "YAN_YUVA", [])
    monkeypatch.setattr(Y, "OTURUM_DINLEYICILERI", {"oturum_basladi": [], "oturum_bitti": []})
    olaylar = []
    Y.ust_yuva_kaydet(lambda sayfa: QLabel("ust-kart"))
    Y.yan_yuva_kaydet(lambda sayfa: QLabel("yan-kart"))
    Y.yan_yuva_kaydet(lambda sayfa: (_ for _ in ()).throw(RuntimeError("bozuk")))   # bozuk eklenti sayfayi bozmaz
    Y.oturum_dinleyicisi_kaydet("oturum_basladi", lambda o: olaylar.append(("basladi", o["id"])))
    Y.oturum_dinleyicisi_kaydet("oturum_bitti", lambda o: olaylar.append(("bitti", o["id"])))
    with pytest.raises(ValueError):
        Y.oturum_dinleyicisi_kaydet("yok", print)
    page = MainPage(s)
    page.timer.stop()
    metinler = {w.text() for w in page.findChildren(QLabel)}
    assert {"ust-kart", "yan-kart"} <= metinler
    page.current_course_id = cid
    page._start_session()
    sid = page.active_session["id"]
    page._stop_session()
    assert olaylar == [("basladi", sid), ("bitti", sid)]


def test_yuva_yokken_ek_oge_olusmaz(ortam):
    from ui.pages.main_page import MainPage
    import ui.pages.ana.yuvalar as Y
    s, cid = ortam
    assert Y.UST_YUVA == [] and Y.YAN_YUVA == []
    page = MainPage(s)
    page.timer.stop()
    assert not any(w.text() in ("ust-kart", "yan-kart") for w in page.findChildren(QLabel))


def test_cephe_eski_alanlari_ve_metotlari_korur(ortam):
    from ui.pages.main_page import MainPage
    s, cid = ortam
    page = MainPage(s)
    page.timer.stop()
    for ad in ("_break_mode", "_asim_aktif", "_need_break_mode",
               "_pending_refund", "_paused", "_paused_by_phone", "_paused_by_body", "_need_break_row",
               "active_session", "current_course_id", "elapsed_seconds"):
        onceki = getattr(page, ad)
        setattr(page, ad, 3)
        assert getattr(page, ad) == 3
        setattr(page, ad, onceki)
    # P1: sure alanlari saatten hesaplanir (kalan yalniz mola/ihtiyac modunda, asim yalniz asimda anlamli)
    page._break_mode = True
    page._break_remaining = 3
    assert page._break_remaining == 3
    page._break_mode = False
    page._break_overdue = 3
    assert page._break_overdue == 3 and page._asim_aktif
    page._asim_aktif = False
    for ad in ("_resume_session", "_stop_session", "_reset_current_timer", "_use_break", "_use_need_break",
               "_update_buttons", "_update_summary_data", "_handle_camera_event",
               "_refund_unused_break", "_asim_suruyor", "_pause_session", "_start_session"):
        assert callable(getattr(page, ad))
    assert (page.NEED_BREAK_DAILY_QUOTA, page.NEED_BREAK_DURATION_SEC) == (2, 300)
    assert page._servis.ihtiyac_hakki(page.NEED_BREAK_DAILY_QUOTA) == 2 and page._servis.ihtiyac_kullanilan() == 0
    assert page._format_time_str(303) == "5 dk 3 sn"
