"""Kalite denetimi (Dalga 0 + 1): dogrulanmis bulgularin belgeleyici testleri.

xfail(strict=True) = dogrulanmis acik hata/eksik: duzeltilince test XPASS(strict) ile kirmizi olur; o zaman xfail isareti
kaldirilmali. Gecen (isaretsiz) testler dogrulanmis iyi davranisi kilitler. Testler yalniz gecici DB kullanir.
"""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.ekler.aktif_durum import AktifDurumDeposu
from database.migrations import migrate
from services.container import ServiceContainer
from ui.main_window import MainWindow
from ui.pages.main_page import MainPage

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ)
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


class _Ortam:
    def __init__(self, yol):
        self.db = Database(str(yol))
        migrate(self.db)
        self.clock = Clock()
        self.clock.set_fake(T0)
        self.s = ServiceContainer(self.db, self.clock)
        c = self.s.courses.create("Mat", "#38bdf8")
        self.cid = c["id"] if isinstance(c, dict) else c
        self.s.breaks.add_earned(0, 900, reason="work")
        self.page = self.ac()
        self.page.current_course_id = self.cid

    def ac(self):
        self.s = ServiceContainer(self.db, self.clock)
        p = MainPage(self.s)
        p.timer.stop()
        return p

    def ceza(self):
        return tuple(self.db.conn.execute(
            "SELECT COALESCE(SUM(unauthorized_seconds),0), COUNT(*) FROM penalties").fetchone())

    def hareket(self, neden):
        return self.db.conn.execute(
            "SELECT COALESCE(SUM(amount_seconds),0) FROM break_movements WHERE reason=?", (neden,)).fetchone()[0]


@pytest.fixture
def o(tmp_path, app):
    return _Ortam(tmp_path / "k.db")


# ============================================================================ saat geri alinirsa (P1)
def test_saat_geri_alininca_calisma_suresi_azalmaz(o):
    """Dogrulanmis iyi davranis: saat geri alinirsa gosterilen calisma suresi negatife/geriye gitmez."""
    o.page._start_session()
    o.clock.advance(120)
    o.page._yenile()
    assert o.page.elapsed_seconds == 120
    o.clock.advance(-3600)
    o.page._yenile()
    assert o.page.elapsed_seconds == 120
    assert o.page.lbl_time.text() == "02:00"


def test_saat_geri_alinirsa_iade_dusulenden_fazla_olamaz(o):
    o.page._use_break()                         # bakiye 900 dusuldu
    dusulen = -o.hareket("planned_break")
    assert dusulen == 900
    o.clock.advance(-1000)                      # saat 1000 sn geri alindi (elle / NTP duzeltmesi)
    o.page._yenile()
    o.page._resume_session()                    # molayi hemen bitir
    assert o.hareket("break_refund") <= dusulen


def test_kayit_yokken_acik_oturumun_kapali_suresi_calisma_sayilmaz(o):
    sid = o.s.work.start(o.cid)["id"]
    o.clock.advance(5 * 3600)                   # uygulama 5 saat kapaliydi, aktif_durum yok
    o.page = o.ac()
    assert o.s.work.compute_net_seconds(sid) < 600
    assert o.hareket("work") <= 900 + 120       # 5 saatlik calisma odulu verilmemeli


def test_uykuda_biriken_asim_ust_sinirla_sinirlanir(o):
    o.page._use_break()                         # 900 sn
    o.page._yenile()
    o.clock.advance(900 + 8 * 3600)             # mola bitti + 8 saat uyku (zamanlayici calismadi)
    o.page._yenile()
    assert o.page._break_overdue <= 900
    o.page._resume_session()
    assert o.ceza()[0] <= 900

# ============================================================================ iki ornek ayni DB (P1)
@pytest.mark.yavas
def test_iki_ornek_ayni_asimi_iki_kez_cezalandirmaz(tmp_path):
    """Duzeltme: koruma UYGULAMA seviyesinde (app/main.py tek_ornek_kilidi, <db>.lock QLockFile). Ikinci ornek
    pencere/ana sayfa kurmadan cikar; bu yuzden ayni asim iki kez cezalandirilamaz. (Eski hali iki MainPage'i ayni
    surecte dogrudan kuruyordu; kilit sayfa degil surec seviyesinde oldugundan test ikinci SURECIN kilidi alamadigini
    dogrular.)"""
    import subprocess
    import sys
    from pathlib import Path
    from app.main import tek_ornek_kilidi
    kok = Path(__file__).resolve().parent.parent
    db_yolu = tmp_path / "k.db"
    kod = ("import sys; sys.path.insert(0, sys.argv[1]); from app.main import tek_ornek_kilidi; "
           "print('ALINAMADI' if tek_ornek_kilidi(sys.argv[2]) is None else 'ALINDI')")

    def ikinci_ornek():
        return subprocess.run([sys.executable, "-c", kod, str(kok), str(db_yolu)], capture_output=True, text=True,
                              env=dict(os.environ, QT_QPA_PLATFORM="offscreen")).stdout.strip()
    kilit = tek_ornek_kilidi(db_yolu)
    assert kilit is not None
    assert ikinci_ornek() == "ALINAMADI"        # birinci acikken ikinci ornek acilmaz
    kilit.unlock()
    assert ikinci_ornek() == "ALINDI"            # birinci kapaninca acilabilir


# ============================================================================ kamera (eski surumde de var)
def test_kamera_molada_calismayi_surdurmez(o):
    o.page._start_session()
    o.page._use_break()
    o.page._handle_camera_event("phone_seen")
    o.page._handle_camera_event("phone_gone")
    acik = o.s.work.timeline.get_open_for_session(o.page.active_session["id"])
    assert o.page._break_mode and acik["event_type"] != "work"


def test_kamera_asimda_calismayi_surdurmez_ve_devamdan_sonra_calisir(o):
    """Dogrulanmis iyi davranis (eski sürümle ayni): asim surerken kamera resume yapmaz; Devam sonrasi yapar."""
    o.page._start_session()
    o.page._use_break()
    o.clock.advance(900 + 60)
    o.page._yenile()
    o.page._handle_camera_event("phone_seen")
    o.page._handle_camera_event("phone_gone")
    sid = o.page.active_session["id"]
    assert o.s.work.timeline.get_open_for_session(sid)["event_type"] != "work"
    o.page._resume_session()
    assert o.s.work.timeline.get_open_for_session(sid)["event_type"] == "work"
    assert o.ceza() == (60, 1)                  # ceza tek sefer


# ============================================================================ mantiksal gun tutarliligi (P2)
def test_molalar_sayfasi_bugunu_mantiksal_gun(o):
    from ui.pages.breaks_page import BreaksPage
    o.clock.set_fake(datetime(2026, 12, 2, 1, 0, 0, tzinfo=TZ))     # gece 01:00 -> mantiksal gun 1 Aralik
    sayfa = BreaksPage(o.s)
    assert sayfa._today() == "2026-12-01"


def test_takvim_eski_kayitlar_yerel_saatte_gorunur(o):
    """Dogrulanmis iyi davranis: takvim saat bloklari metindeki yerel saati gosterir (3 saatlik kayma yok)."""
    from datetime import date
    from services.calendar_adapter import CalendarAdapter
    for bas, bit in (("2026-11-10T23:40:00+03:00", "2026-11-11T00:40:00+03:00"),
                     ("2026-11-11T14:05:00+03:00", "2026-11-11T14:35:00+03:00")):
        o.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                          (o.cid, bas, bit, 1800 if bit.endswith("14:35:00+03:00") else 3600))
    o.db.conn.commit()
    k = CalendarAdapter(o.s)
    saatler = sorted(s["started_at"].strftime("%H:%M") for s in k.get_sessions_for_date(date(2026, 11, 10)))
    assert saatler == ["23:40"]                  # gece yarisini asan oturum 10 Kasim'a ait (mantiksal gun)
    saatler = sorted(s["started_at"].strftime("%H:%M") for s in k.get_sessions_for_date(date(2026, 11, 11)))
    assert saatler == ["14:05"]                  # 00:40'a kadar uzayan kisim 10 Kasim'a ait; 11 Kasim'da yalniz 14:05


# ============================================================================ odak modu (E)
@pytest.fixture
def pencere(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(T0)
    s = ServiceContainer(db, clock)
    s.courses.create("Kimya", "#38bdf8")
    s.breaks.add_earned(0, 900, reason="work")
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    w.show()
    yield w
    w.close()


def _bekle(kosul, en_cok_ms=3000):
    """Kosul saglanana kadar olay dongusunu dondurur (sabit uyku yok); sure dolarsa son degeri doner."""
    import time
    bitis = time.monotonic() + en_cok_ms / 1000
    while not kosul() and time.monotonic() < bitis:
        QTest.qWait(10)
    return kosul()


def test_moladan_devamda_odak_geri_girer(pencere):
    w = pencere
    ana = w.pages[ANA]
    ana._start_session()
    assert _bekle(lambda: w.odak_aktif)
    ana._use_break()
    assert _bekle(lambda: not w.odak_aktif)
    ana._resume_session()
    assert _bekle(lambda: w.odak_aktif)


def test_odak_asimda_ve_geri_yuklemede_beklenen_durum(pencere):
    """Karakterizasyon: asim surerken odak kapali (mola basinda cikildi), Esc tekrar cagrilsa zararsiz."""
    w = pencere
    ana = w.pages[ANA]
    ana._start_session()
    assert _bekle(lambda: w.odak_aktif)
    ana._use_break()
    assert _bekle(lambda: not w.odak_aktif)        # odak kontrolu molayi gorup cikar
    w.services.clock.advance(900 + 30)
    ana._yenile()
    assert _bekle(lambda: ana._asim_suruyor() and not w.odak_aktif and w.sidebar.isVisible())
    QTest.keyClick(w, Qt.Key_Escape)
    assert not w.odak_aktif


# ============================================================================ halka rengi (E)
def test_bos_halka_dis_seridi_ders_rengidir_hata_degil(pencere):
    """Entegratorun 'bosta halkanin dis kenari koyu kirmizi' bulgusu: hata degil, ders rengi seridi
    (RingTimer.paintEvent ince serit). Derse #aa0000 verilirse serit koyu kirmizidir; durum rengi (BOS) ikincil metin
    rengidir. Gercek hata kirmizisi (danger) halkada kullanilmaz."""
    from ui.components import _DURUM_RENK
    from ui.tokens import COLORS
    ana = pencere.pages[ANA]
    cid = ana.current_course_id
    pencere.services.db.conn.execute("UPDATE courses SET color='#aa0000' WHERE id=?", (cid,))
    pencere.services.db.conn.commit()
    ana._update_buttons()
    assert ana.circular_timer.ders_rengi == "#aa0000"
    assert ana.circular_timer.durum_rengi() == COLORS["text_secondary"]
    assert COLORS["danger"] not in _DURUM_RENK.values()
    # Duzeltme 1: bosta serit %35 opaklikla (soluk) cizilir; oturumda tam opak
    serit = ana.circular_timer.serit_rengi()
    assert abs(serit.alphaF() - 0.35) < 0.01
    ana.circular_timer.set_durum("CALISMA")
    assert ana.circular_timer.serit_rengi().alphaF() == 1.0
    # Cok koyu ders rengi (ör. #00087f) koyu zeminde gorunsun: serit acikligi HSL L >= %45
    ana.circular_timer.set_ders_rengi("#00087f")
    assert ana.circular_timer.serit_rengi().lightnessF() >= 0.449
    ana.circular_timer.set_ders_rengi("#38bdf8")                  # zaten acik renk degismez
    assert ana.circular_timer.serit_rengi().name() == "#38bdf8"


# ============================================================================ aktif_durum tutarliligi (P1)
def test_asim_ve_devam_sonrasi_tablolar_tutarli(o):
    """Uctan uca tutarlilik: mola -> kapanip acilma -> (kapaliyken) asim siniri -> Devam -> Durdur."""
    o.page._start_session()
    o.clock.advance(120)
    o.page._yenile()
    o.page._use_break()                         # 900 sn
    sid = o.page.active_session["id"]
    o.page.kapanis_kaydi()
    o.page.close()
    o.clock.advance(900 + 3600)                 # kapaliyken mola bitti, +1 saat
    p = o.ac()
    assert p._break_overdue == 900              # 15 dk siniri
    p._resume_session()
    assert o.ceza() == (900, 1)                 # tek ceza
    assert AktifDurumDeposu(o.db).oku()["mod"] == "CALISMA"
    o.clock.advance(60)
    p._stop_session()
    assert AktifDurumDeposu(o.db).oku() is None
    net = o.db.conn.execute("SELECT net_seconds FROM work_sessions WHERE id=?", (sid,)).fetchone()[0]
    assert net == 180                           # 120 + 60; kapali sure ve asim calisma sayilmadi
    assert o.hareket("break_refund") == 0       # mola tamamen kullanildi, iade yok



