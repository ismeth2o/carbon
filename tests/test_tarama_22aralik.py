"""22 Aralik taramasi: PC arayuzu duzeltmeleri (gecici DB, offscreen)."""
import os
from datetime import date, datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def s(tmp_path, monkeypatch):
    monkeypatch.setenv("CARBON_TAKVIM_DB", str(tmp_path / "takvim.db"))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    c = Clock()
    c.set_fake(datetime(2026, 12, 6, 20, tzinfo=TZ))            # Pazar
    sc = ServiceContainer(db, c)
    sc.kimya = sc.courses.create("Kimya", "#38bdf8")["id"]
    yield sc
    db.close()


def _oturum(s, bas, sn, ders=None):
    cur = s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                            (ders or s.kimya, bas.isoformat(), (bas + timedelta(seconds=sn)).isoformat(), sn))
    s.db.conn.commit()
    return cur.lastrowid


# ---------------------------------------------------------------- oturum sonu: soru alani ve klavye
def _dialog(app):
    from ui.dialogs.oturum_sonu import OturumSonuDialog
    d = OturumSonuDialog("Kimya", 1500)
    d.show()
    d.activateWindow()
    QTest.qWaitForWindowActive(d, 2000)
    app.processEvents()
    return d


def test_soru_alanina_tiklayip_yazilan_sayi_kaybolmaz(app):
    d = _dialog(app)
    QTest.mouseClick(d.soru_alani.lineEdit(), Qt.LeftButton)
    app.processEvents()
    QTest.keyClicks(app.focusWidget(), "40")
    QTest.mouseClick(d.dogru_alani.lineEdit(), Qt.LeftButton)
    app.processEvents()
    QTest.keyClicks(app.focusWidget(), "31")
    QTest.keyClick(app.focusWidget(), Qt.Key_Return)
    assert (d.sonuc["soru"], d.sonuc["dogru"]) == (40, 31)


def test_pencere_acilinca_rakam_tusu_odak_puani_verir(app):
    d = _dialog(app)
    QTest.keyClicks(app.focusWidget(), "4")
    QTest.keyClick(app.focusWidget(), Qt.Key_Return)
    assert d.sonuc["odak"] == 4 and "soru" not in d.sonuc


def test_cipler_klavyeyle_secilir(app):
    d = _dialog(app)
    gorulen = set()
    for _ in range(20):
        QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
        gorulen.add(app.focusWidget())
    # Tek secimli grup: Tab gruba girer, ok tusu gruptaki digerine gecip secer (Qt'nin radyo dugmesi davranisi)
    ilk = next(b for b in d.sonuc_dugmeleri.values() if b in gorulen)
    assert any(b in gorulen for b in d.odak_dugmeleri.values())
    ilk.setFocus()
    QTest.keyClick(ilk, Qt.Key_Space)
    while d.secili_sonuc() != "yarim":
        QTest.keyClick(app.focusWidget(), Qt.Key_Right)
    assert d.secili_sonuc() == "yarim"
    d.reject()


def test_ders_satirinda_duzenle_ve_sil_klavyeyle_ulasilir(app, s):
    from ui.pages.courses_page import CoursesPage
    from ui.pages.dersler_bilesenleri import RenkKaresi
    p = CoursesPage(s)
    p.show()
    p.activateWindow()
    QTest.qWaitForWindowActive(p, 2000)
    kare = p.findChildren(RenkKaresi)[0]
    satir = kare.parent()
    while not hasattr(satir, "btn_duzenle"):
        satir = satir.parent()
    kare.setFocus()
    app.processEvents()
    for beklenen in (satir.btn_duzenle, satir.btn_sil):
        QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
        assert app.focusWidget() is beklenen and beklenen.isVisible()
    p.hide()


# ---------------------------------------------------------------- gun donunce sayfalar
def test_gun_takibi_kurali():
    from ui.pages.gun_takibi import GunTakibi
    gun = [date(2026, 12, 6)]
    t = GunTakibi(lambda: gun[0])
    assert t.guncelle(date(2026, 12, 6)) == date(2026, 12, 6)
    gun[0] = date(2026, 12, 7)
    assert t.guncelle(date(2026, 12, 6), tut=True) == date(2026, 12, 6)      # kaydedilmemis not: bekler
    assert t.guncelle(date(2026, 12, 6)) == date(2026, 12, 7)
    gun[0] = date(2026, 12, 8)
    assert t.guncelle(date(2026, 12, 1)) == date(2026, 12, 1)                # kullanici baska gune gitmis: kalir


def test_gun_donunce_gunluk_takvim_program_yeni_gune_gecer(app, s):
    from ui.pages.calendar_page import CalendarPage
    from ui.pages.daily_log_page import DailyLogPage
    from ui.pages.program_page import ProgramPage
    g, t, p = DailyLogPage(s), CalendarPage(s), ProgramPage(s)
    for w in (g, t, p):
        w.show()
        w.hide()
    s.clock.set_fake(datetime(2026, 12, 7, 10, tzinfo=TZ))
    for w in (g, t, p):
        w.show()
    app.processEvents()
    assert g.current_date == t._selected_date == p._hafta == date(2026, 12, 7)
    g.gun_degisti()
    assert g.current_date == date(2026, 12, 7)
    for w in (g, t, p):
        w.hide()


def test_gun_donerken_kaydedilmemis_not_kendi_gununde_kalir(app, s):
    from ui.pages.daily_log_page import DailyLogPage
    g = DailyLogPage(s)
    g.show()
    g._dirty = True
    s.clock.set_fake(datetime(2026, 12, 7, 10, tzinfo=TZ))
    g.gun_degisti()
    assert g.current_date == date(2026, 12, 6)
    g._dirty = False
    g.gun_degisti()
    assert g.current_date == date(2026, 12, 7)
    g.hide()


# ---------------------------------------------------------------- odak modu
def test_odak_modunda_hedef_seridi_periyodik_yenilemede_geri_gelmez(app, s):
    from ui.main_window import MainWindow
    w = MainWindow(s)
    a = w.pages["Ana Menü"]
    a.timer.stop()
    w.show()
    app.processEvents()
    w.odak_gir(animasyon=False)
    w._periyodik_denetim()
    assert a.hedef_seridi.isHidden()
    w.odak_cik(animasyon=False)
    w._periyodik_denetim()
    assert not a.hedef_seridi.isHidden()
    w.hide()


# ---------------------------------------------------------------- sayilar ve metinler
def test_silinen_oturumun_odulu_kullanilan_mola_sayilmaz(app, s):
    from ui.pages.breaks_page import BreaksPage
    from ui.pages.molalar_veri import hareket_ogesi
    s.clock.set_fake(datetime(2026, 12, 6, 12, tzinfo=TZ))
    o = s.work.start(s.kimya)
    s.clock.advance(3600)
    s.work.stop(o["id"])
    assert s.breaks.balance() > 0 and s.daily_log.delete_work_session(o["id"])
    assert s.breaks.balance() == 0 and s.breaks.gun_ozeti("2026-12-06").kullanilan == 0
    p = BreaksPage(s)
    p._refresh()
    assert p.card_used.value_label.text().strip() == "0 dk"
    oge = hareket_ogesi({"amount_seconds": -720, "reason": "odul_iptal", "ts": "2026-12-06T13:00:00+03:00"})
    assert oge["tur"] == "kazanc" and oge["ad"] == "Silinen oturumun molası"


def test_takvim_ay_toplami_bir_kez_yuvarlanir(app, s):
    from ui.pages.calendar_page import CalendarPage
    from core.sure_bicimi import sure_sn
    for i in range(10):
        _oturum(s, datetime(2026, 12, 1, 8 + i, tzinfo=TZ), 89)       # 890 sn = 14 dk; tek tek yuvarlaninca 10 dk
    t = CalendarPage(s)
    assert t._ay_sn == 890 and sure_sn(t._ay_sn) == "14 dk"


def test_gecmis_gunun_ozeti_bugun_demez(s):
    assert "Bugün henüz çalışma kaydı yok." in str(s.daily_log.get_daily_report("2026-12-06"))
    eski = str(s.daily_log.get_daily_report("2026-12-01"))
    assert "Bugün" not in eski and "Bu gün için çalışma kaydı yok." in eski


def test_eski_bildirim_tarihi_turkce():
    from ui.pages.notifications_page import __dict__ as nd
    f = next(v for k, v in nd.items() if callable(v) and getattr(v, "__module__", "") == nd["__name__"]
             and "az önce" in (getattr(getattr(v, "__code__", None), "co_consts", None) or ()))
    assert f("2020-02-03T10:00:00+03:00") == "3 Şub 2020"


def test_seri_listesi_ayarlar_acilinca_tazelenir(app, s):
    from ui.seri_ayarlari import SeriBolumu
    b = SeriBolumu(s)
    a = b.servis.ekle("Türev", 10)
    b.servis.ekle("Limit", 5)
    b.tazele()
    assert b.liste.count() == 2
    kimlik = a["id"] if isinstance(a, dict) else a
    for i in range(2):
        if b.liste.item(i).data(256) == kimlik:
            b.liste.setCurrentRow(i)
    b.tazele()
    assert b.liste.currentItem().data(256) == kimlik


def test_grafik_cipinde_ve_isareti_gorunur(app):
    from ui.pages import stats_maket as sm
    sinif = next(v for v in vars(sm).values() if isinstance(v, type) and "_tiklandi" in vars(v))
    l = sinif()
    l.ayarla([{"ad": "Ar&Ge", "renk": "#38bdf8", "saniye": [60]}])
    assert l._cipler["Ar&Ge"].text().startswith("Ar&&Ge")
