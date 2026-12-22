"""Ikinci tur: asim cezasi kacis yollari, bekleyen iade, Yuksek seviye ekran tutarliligi.
xfail(strict=True) = dogrulanmis acik hata; duzelince isareti kaldirin."""
import os
from datetime import date, timedelta
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core.clock import Clock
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


def _ceza_sayisi(s):
    return s.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0]


def _suresi_dolsun(page, tick_sayisi=1):
    page._use_break()
    page._break_remaining = 1
    tik(page)                       # sure doldu, overdue=1
    for _ in range(tick_sayisi - 1):
        tik(page)                   # overdue artar


# ------------------------------------------------------------ ceza: cift ceza yok
def test_devam_sonra_durdur_tek_ceza(ortam):
    s, page = ortam
    _suresi_dolsun(page, 5)
    page._resume_session()
    page._stop_session()
    assert _ceza_sayisi(s) == 1


def test_ceza_miktari_asim_saniyesi_kadar(ortam):
    s, page = ortam
    _suresi_dolsun(page, 5)           # sure biten tick + 4 tick
    n = page._break_overdue
    assert n == 4  # sayac sureyi bitiren tick'te degil, sonraki saniyelerde artar
    page._stop_session()
    top = s.db.conn.execute("SELECT SUM(-amount_seconds) FROM break_movements WHERE reason='penalty'").fetchone()[0]
    mult = s.courses.get_settings_at(1).get("unauthorized_penalty_multiplier") or 1.0
    assert top == int(round(n * mult))


def test_ceza_tablosu_ayni_saniye_cakismasi_ana_hareketi_bozmaz(ortam):
    """Ayni asim icin ceza tek kez yazilir (ref_event_id = 'asim:<ders>:<mola bitisi>'; PenaltyService ayni ref'li
    'penalty' hareketi varsa ikinciyi yazmaz). Bu senaryoda Devam bir kez ceza yazar."""
    s, page = ortam
    _suresi_dolsun(page, 3)
    page._resume_session()
    assert _ceza_sayisi(s) == 1


# ------------------------------------------------------------ ceza: kacis yollari
def test_temizle_asim_cezasindan_kacis_yolu_olmamali(ortam):
    s, page = ortam
    _suresi_dolsun(page, 30)
    page._reset_current_timer()
    assert _ceza_sayisi(s) == 1


def test_ihtiyac_molasi_baslatmak_asim_cezasindan_kacis_olmamali(ortam):
    s, page = ortam
    _suresi_dolsun(page, 30)
    page._use_need_break()
    page._stop_session()
    assert _ceza_sayisi(s) == 1


def test_yeni_mola_baslatmak_asim_cezasindan_kacis_olmamali(ortam):
    s, page = ortam
    _suresi_dolsun(page, 30)
    s.breaks.add_earned(0, 600, reason="work")
    page._use_break()
    page._stop_session()
    assert _ceza_sayisi(s) == 1


# ------------------------------------------------------------ bekleyen iade: cift iade yok
def _iade_toplam(s):
    return s.db.conn.execute(
        "SELECT COALESCE(SUM(amount_seconds),0) FROM break_movements WHERE reason='break_refund'").fetchone()[0]


def test_bekleyen_iade_tekrar_denemede_bir_kez_yazilir(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    orijinal = s.breaks.add_earned

    def hata(*a, **k):
        raise RuntimeError("db")
    s.breaks.add_earned = hata
    page._resume_session()
    s.breaks.add_earned = orijinal
    for _ in range(4):                 # art arda tekrar cagrilar
        page._refund_unused_break()
        page._stop_session()
        page._reset_current_timer()
    assert _iade_toplam(s) == 600
    assert s.breaks.balance(0) == 600


def test_bekleyen_iade_yeni_molayla_toplanmaz_cift_yazilmaz(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    orijinal = s.breaks.add_earned
    s.breaks.add_earned = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db"))
    page._resume_session()
    s.breaks.add_earned = orijinal
    page._use_break()                  # basinda bekleyen iade yazilir (600), sonra tum bakiye (600) dusulur
    assert _iade_toplam(s) == 600
    page._break_remaining = 100
    page._resume_session()
    assert _iade_toplam(s) == 700
    assert s.breaks.balance(0) == 100   # 600 yeniden dusuldu, 100 iade


# ------------------------------------------------------------ B: Yuksek seviye
def _yuksek_ortam():
    from tests.test_program_sayfasi import _ortam, _sayfa, BUGUN, MAT
    s = _ortam(plan={(BUGUN.weekday(), MAT): 60}, calisma=[(MAT, BUGUN.isoformat(), 3600)])
    return s, _sayfa, BUGUN, MAT


def test_yuksek_hedef_tam_ama_esik_alti_kilitli_kalan_720():
    s, _, bugun, mat = _yuksek_ortam()
    o = s.prg.kilit_ozeti(seviye="siki")
    assert o["kilitli"] and o["kalan_sn"] == 720
    assert s.prg.kilit_ozeti(seviye="orta")["kilitli"] is False
    assert s.prg.kilit_ozeti(seviye="hafif")["kilitli"] is False
    assert s.prg.kilit_ozeti(seviye="bilinmeyen")["kilitli"] is False  # Orta gibi


def test_yuksek_esikte_tam_acilir():
    from tests.test_program_sayfasi import _ortam, BUGUN, MAT
    s = _ortam(plan={(BUGUN.weekday(), MAT): 60}, calisma=[(MAT, BUGUN.isoformat(), 4320)])
    assert s.prg.kilit_ozeti(seviye="siki")["kilitli"] is False
    s2 = _ortam(plan={(BUGUN.weekday(), MAT): 60}, calisma=[(MAT, BUGUN.isoformat(), 4319)])
    assert s2.prg.kilit_ozeti(seviye="siki")["kalan_sn"] == 1


def test_yuksek_ders_basi_sinir_diger_dersin_fazlasi_acigi_kapatmaz():
    from tests.test_program_sayfasi import _ortam, BUGUN, MAT, FIZ
    g = BUGUN.weekday()
    s = _ortam(plan={(g, MAT): 60, (g, FIZ): 60},
               calisma=[(MAT, BUGUN.isoformat(), 9999), (FIZ, BUGUN.isoformat(), 3600)])
    assert s.prg.kilit_ozeti(seviye="siki")["kalan_sn"] == 720


def test_hedef_sifir_ders_kilitlemez():
    from tests.test_program_sayfasi import _ortam, BUGUN, MAT
    s = _ortam(plan={(BUGUN.weekday(), MAT): 0})
    for sv in ("hafif", "orta", "siki"):
        assert s.prg.kilit_ozeti(seviye=sv)["kilitli"] is False


def test_plan_yok_ve_iptal_gununde_yuksek_kilitlemez():
    from tests.test_program_sayfasi import _ortam, BUGUN, MAT
    s = _ortam()
    assert s.prg.kilit_ozeti(seviye="siki")["kilitli"] is False
    s = _ortam(plan={(BUGUN.weekday(), MAT): 60})
    s.prg.gunu_iptal_et(BUGUN, "Hastal\u0131k")
    assert s.prg.kilit_ozeti(seviye="siki")["kilitli"] is False


def test_yuksek_ekran_kilitliyken_tamam_demez():
    s, sayfa, bugun, mat = _yuksek_ortam()
    from tests.test_program_sayfasi import _Gecici
    from ui.pages.program_page import ProgramPage
    ay = _Gecici()
    ay.setValue("program/zorlama_seviyesi", "siki")
    p = ProgramPage(s, program=s.prg, ayarlar=ay)
    p.show()
    QApplication.processEvents()
    assert p.durum["kilitli"] is True
    assert p.lbl_kalan_buyuk.text() != "Tamam"
    assert "Mola açık" not in p.lbl_bugun_bos.text()

