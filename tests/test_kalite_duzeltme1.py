"""Kalite duzeltme turu 1 (Dalga 0+1): uygulama acikken uyku, saat geri alma, niyet penceresi X = iptal."""
import os
from datetime import datetime, timedelta, timezone
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from core import oturum_makinesi as om
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))


@pytest.fixture
def o(tmp_path, app):
    from ui.pages.main_page import MainPage

    class _O:
        pass
    x = _O()
    x.db = Database(str(tmp_path / "k.db"))
    migrate(x.db)
    x.clock = Clock()
    x.clock.set_fake(T0)
    x.s = ServiceContainer(x.db, x.clock)
    c = x.s.courses.create("Mat", "#38bdf8")
    x.cid = c["id"] if isinstance(c, dict) else c
    x.s.breaks.add_earned(0, 900, reason="work")
    x.page = MainPage(x.s)
    x.page.timer.stop()
    x.page.current_course_id = x.cid
    return x


# ----------------------------------------------------------------------------- 1) uygulama acikken uyku
def test_calisirken_uyku_calisma_sayilmaz_ve_oturum_duraklatilir(o):
    p = o.page
    p._start_session()
    o.clock.advance(30)
    p._yenile()                                 # son canli an T0+30
    o.clock.advance(2 * 3600)                   # bilgisayar uyudu (zamanlayici calismadi)
    p._yenile()
    assert p._paused and p.lbl_course.text() == om.UYKU_METNI
    assert p.elapsed_seconds == 30
    sid = p.active_session["id"]
    assert o.s.work.timeline.get_open_for_session(sid)["event_type"] == "paused"
    assert o.s.work.compute_net_seconds(sid) == 30          # uyku calisma sayilmadi
    assert p.b_resume.isEnabled()
    p._resume_session()
    o.clock.advance(10)
    p._stop_session()
    assert o.db.conn.execute("SELECT net_seconds FROM work_sessions WHERE id=?", (sid,)).fetchone()[0] == 40


def test_kisa_bosluk_uyku_sayilmaz(o):
    p = o.page
    p._start_session()
    p._yenile()
    o.clock.advance(om.ASKIYA_ALMA_ESIK_SN)     # esik dahil: normal
    p._yenile()
    assert not p._paused and p.elapsed_seconds == om.ASKIYA_ALMA_ESIK_SN


def test_asimdayken_uyku_acik_asim_tam_uyku_sinirli_ve_ayar(o):
    o.s.settings.set("break.kapali_asim_ust_sinir_dk", 5)
    p = o.page
    p._use_break()
    o.clock.advance(900)
    p._yenile()                                 # mola bitti (asim 0)
    for _ in range(20):
        o.clock.advance(1)
        p._yenile()
    assert p._break_overdue == 20
    o.clock.advance(3 * 3600)                   # uyku
    p._yenile()
    assert p._break_overdue == 20 + 300         # acikken 20 sn tam + uykuda en fazla 5 dk
    assert p.lbl_course.text().startswith("Molan ")
    o.clock.advance(5)
    p._yenile()
    assert p._break_overdue == 325              # uyanistan sonra normal sayar (ikinci kez sinirlanmaz)


def test_tik_kaydirmasi_uyku_sayilmaz(o):
    p = o.page
    p._start_session()
    p._yenile()
    p._makine.kaydirma += 300                   # eski arayuz: 'bu kadar sure canliyken gecti'
    tik(p)
    assert not p._paused and p.elapsed_seconds == 301


# ----------------------------------------------------------------------------- 3) saat geri alinirsa
def test_saat_geri_alinip_yeniden_acilinca_kalan_planlanani_asmaz(o):
    p = o.page
    p._use_break()
    p.kapanis_kaydi()
    p.close()
    o.clock.advance(-1000)
    from ui.pages.main_page import MainPage
    p2 = MainPage(ServiceContainer(o.db, o.clock))
    p2.timer.stop()
    assert p2._break_mode and p2._break_remaining == 900
    p2._resume_session()
    iade = o.db.conn.execute("SELECT SUM(amount_seconds) FROM break_movements WHERE reason='break_refund'").fetchone()[0]
    assert iade == 900


# ----------------------------------------------------------------------------- 9) niyet penceresi
def test_niyet_x_iptal_esc_ve_atla_niyetsiz(app):
    from ui.dialogs.niyet_dialog import NiyetDialog
    d = NiyetDialog("Mat")
    d.show()
    d.close()                                   # pencere X
    assert d.iptal and d.sonuc is None
    d = NiyetDialog("Mat")
    d.show()
    QTest.keyClick(d, Qt.Key_Escape)
    assert not d.iptal and d.sonuc is None
    d = NiyetDialog("Mat")
    d.show()
    d.btn_atla.click()
    assert not d.iptal and d.sonuc is None


@pytest.mark.parametrize("kapanis, oturum_var", [("x", False), ("atla", True)])
def test_niyet_penceresi_x_ile_kapaninca_oturum_baslamaz(o, monkeypatch, kapanis, oturum_var):
    from ui.dialogs import niyet_dialog as N

    def sahte_exec(self):
        if kapanis == "x":
            self.close()
        else:
            self.btn_atla.click()
        return 0
    monkeypatch.setattr(N.NiyetDialog, "exec", sahte_exec)
    o.page._start_session()
    assert bool(o.page.active_session) is oturum_var
    assert bool(o.s.work.get_active()) is oturum_var
    assert N.IPTAL is not None and not bool(N.IPTAL)
