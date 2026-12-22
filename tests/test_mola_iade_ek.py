"""Mola iadesi - ek denetim testleri (cift iade, sure dolumu, ihtiyac molasi, istatistik tutarliligi).

xfail(strict=True) isaretli testler GERCEK, dogrulanmis hatalari belgeler; hata duzelince XPASS -> FAIL olur
ve isaret kaldirilmalidir.
"""
import os
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core.clock import Clock
from core.gun import mantiksal_bugun
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages.main_page import MainPage


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path, app):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    db.conn.execute("PRAGMA foreign_keys = OFF")
    s = ServiceContainer(db, Clock())
    s.breaks.add_earned(0, 900, reason="work")
    page = MainPage(s)
    page.timer.stop()
    page.current_course_id = 1
    return s, page


def _net_kullanilan(s):
    rows = s.db.conn.execute("SELECT amount_seconds, reason FROM break_movements").fetchall()
    return (sum(-r[0] for r in rows if r[1] == "planned_break")
            - sum(r[0] for r in rows if r[1] == "break_refund"))


def _iade_sayisi(s):
    return s.db.conn.execute(
        "SELECT COUNT(*) FROM break_movements WHERE reason='break_refund'").fetchone()[0]


# ---------------------------------------------------------------- cift iade
@pytest.mark.parametrize("sira", [
    ["_resume_session", "_stop_session"],
    ["_stop_session", "_stop_session"],
    ["_reset_current_timer", "_stop_session"],
    ["_reset_current_timer", "_resume_session"],
    ["_resume_session", "_reset_current_timer", "_stop_session"],
])
def test_cift_iade_olmaz(ortam, sira):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    for ad in sira:
        getattr(page, ad)()
    assert _iade_sayisi(s) == 1
    assert s.breaks.balance(0) == 600
    assert _net_kullanilan(s) == 300


def test_iade_toplam_bakiyeyi_asmaz(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 900  # hic kullanilmadi
    page._resume_session()
    assert s.breaks.balance(0) == 900


# ---------------------------------------------------------------- sure dolumu
def test_sure_dolunca_iade_yok_ve_negatif_hareket_yok(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)  # sure doldu
    tik(page)  # 1 sn asim
    assert page._break_remaining == 0 and not page._break_mode
    for ad in ("_resume_session", "_stop_session", "_reset_current_timer"):
        getattr(page, ad)()
    assert _iade_sayisi(s) == 0
    # sure doldu: iade yok; asim icin mevcut kuralla yalniz bir ceza hareketi (bakiye = -ceza)
    ceza = s.db.conn.execute("SELECT COALESCE(SUM(amount_seconds),0), COUNT(*) FROM break_movements "
                             "WHERE reason='penalty'").fetchone()
    assert ceza[1] == 1
    assert s.breaks.balance(0) == ceza[0]
    n =s.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE amount_seconds < 0 "
                          "AND reason='break_refund'").fetchone()[0]
    assert n == 0


@pytest.mark.parametrize("ad", ["_resume_session", "_stop_session"])
def test_sure_dolduktan_sonra_devam_asim_sayacini_kapatir(ortam, ad):
    s, page = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    tik(page)  # sureyi bitiren tick asim saymaz; 1 sn asim
    assert page._break_overdue > 0
    getattr(page, ad)()
    assert page._break_overdue == 0
    tik(page)
    assert page._break_overdue == 0  # sayac yeniden artmaz
    # mevcut ceza kurali: asim * carpan kadar 'penalty' hareketi (bakiye 0 -> borc)
    n = s.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0]
    assert n == 1


def test_ihtiyac_molasi_durdur_etiketi_ders_adini_gosterir(ortam):
    s, page = ortam
    page.active_session = {"id": 1, "course_id": 1}
    s.work.resume = lambda sid: None
    s.courses.get = lambda cid: {"name": "MATEMATIK"}
    yazilar = []

    class _Etiket:
        def setText(self, t):
            yazilar.append(t)
    page.lbl_course = _Etiket()
    page._use_need_break()
    page._stop_session()
    assert not page._need_break_mode
    # Ihtiyac molasinda Durdur oturumu bitirir (eskiden "Çalışılıyor · <Ders>" ile calisma surerdi)
    assert "Oturum tamamlandı" in yazilar and not page.active_session


def test_iade_yazilamazsa_sure_kaybolmaz(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    orijinal = s.breaks.add_earned

    def hata(*a, **k):
        raise RuntimeError("db")
    s.breaks.add_earned = hata
    page._resume_session()
    assert s.breaks.balance(0) == 0
    s.breaks.add_earned = orijinal
    page._refund_unused_break()  # yeniden dene
    assert s.breaks.balance(0) == 600


# ---------------------------------------------------------------- ihtiyac molasi
def test_ihtiyac_molasi_durdur_ve_temizle_iade_yok(ortam):
    s, page = ortam
    for ad in ("_stop_session", "_reset_current_timer"):
        page._use_need_break()
        page._break_remaining = 120
        getattr(page, ad)()
        assert _iade_sayisi(s) == 0
        assert s.breaks.balance(0) == 900


def test_ihtiyac_molasi_icinde_normal_mola_iade_edilir(ortam):
    # Duzeltme: ihtiyac molasi suruyorsa "Mola Kullan" reddedilir; bakiye hic dusulmez, modlar cakismaz.
    s, page = ortam
    page._use_need_break()
    page._use_break()
    assert not page._break_mode and page._need_break_mode
    assert not page.btn_mola.isEnabled()
    assert s.breaks.balance(0) == 900
    page._resume_session()
    assert s.breaks.balance(0) == 900


# ---------------------------------------------------------------- istatistik tutarliligi
def test_gunluk_kayit_kazanc_sismez_kullanim_netlenir(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    tarih = mantiksal_bugun(s.clock, s.settings).isoformat()      # takvim tarihi degil MANTIKSAL gun (00:00-04:00 arasi dun)
    earned, used = s.daily_log._break_stats_for_day(tarih)
    assert earned == 900   # iade (600) kazanca eklenmemeli
    assert used == 300


def test_takvim_iadeyi_kullanimdan_dusar(ortam):
    from datetime import date
    from services.calendar_adapter import CalendarAdapter
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    r = CalendarAdapter(s).get_breaks_for_date(mantiksal_bugun(s.clock, s.settings))
    assert r["used_minutes"] == 5
    assert r["earned_minutes"] == 15


def test_ana_sayfa_mola_ozeti_iadeyi_dusurur(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    page._update_summary_data()
    assert page.sum_break.value.text() == "5 dk"


def test_mola_sayfasi_iade_turkce_etiketli(app):
    from ui.pages.breaks_page import reason_tr
    assert reason_tr("break_refund") == "Mola iadesi"


def test_mola_sayfasi_kartlar_iadeyi_dusurur(ortam):
    from ui.pages.breaks_page import BreaksPage
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    bp = BreaksPage(s)
    bp.combo.clear()
    bp.combo.addItem("Genel", 0)
    bp._refresh()
    assert bp.card_used.value_label.text() == "5 dk"
    assert bp.tab_earned_table.table.rowCount() == 1  # yalniz 'work' kazanci; iade kazanc degil


def test_tr_title_sinav_kisaltmasi_korunur():
    from ui.pages.ana.ana_gorunum import tr_title
    assert tr_title("TYT MATEMATİK") == "TYT Matematik"
    assert tr_title("GEOMETRİ") == "Geometri" and tr_title("IŞIK") == "Işık"
