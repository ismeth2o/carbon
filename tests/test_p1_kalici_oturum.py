"""P1: saate dayali sureler + kalici oturum durumu (aktif_durum) + kapanip acilinca kaldigi yerden.

'Kapanip acilma' = ayni DB uzerinde yeni ServiceContainer + yeni MainPage (sahte saat ileri alinarak)."""
import os
from datetime import datetime, timedelta, timezone
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from core.oturum_makinesi import DURAKLATILDI_METNI
from database.db import Database
from database.ekler.aktif_durum import AktifDurumDeposu
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages.main_page import MainPage

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ)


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
        """Uygulamayi (yeniden) ac: yeni servisler + yeni ana sayfa, ayni DB."""
        self.s = ServiceContainer(self.db, self.clock)
        p = MainPage(self.s)
        p.timer.stop()
        return p

    def kapat_ve_ac(self, kapali_sn, son_kayit=True):
        if son_kayit:
            self.page.kapanis_kaydi()
        self.page.close()
        self.clock.advance(kapali_sn)
        self.page = self.ac()
        return self.page

    def kayit(self):
        return AktifDurumDeposu(self.db).oku()

    def ceza(self):
        return self.db.conn.execute("SELECT COALESCE(SUM(unauthorized_seconds),0), COUNT(*) FROM penalties").fetchone()


@pytest.fixture
def o(tmp_path, app):
    return _Ortam(tmp_path / "k.db")


# ----------------------------------------------------------------------------- tablo / kayit
def test_tablo_migrate_ile_olusur_ve_bosta_temizlenir(o):
    adlar = {r[0] for r in o.db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "aktif_durum" in adlar
    assert o.kayit() is None
    o.page._use_break()
    k = o.kayit()
    assert k["mod"] == "MOLA" and k["planlanan_sn"] == 900 and k["ders_id"] == o.cid
    assert k["bitis_ts"] == pytest.approx((T0 + timedelta(seconds=900)).timestamp())
    o.page._stop_session()
    assert o.kayit() is None


def test_kalp_atisi_son_canli_ani_yazar(o):
    o.page._start_session()
    ilk = o.kayit()["guncelleme_ts"]
    o.clock.advance(10)
    o.page._yenile()
    assert o.kayit()["guncelleme_ts"] == ilk               # 15 sn dolmadan yazilmaz
    o.clock.advance(10)
    o.page._yenile()
    assert o.kayit()["guncelleme_ts"] == pytest.approx((T0 + timedelta(seconds=20)).timestamp())


# ----------------------------------------------------------------------------- saate dayali sayim
def test_uyku_sonrasi_mola_asimi_gercek_zamanla(o):
    o.page._use_break()                     # 900 sn
    o.clock.advance(1000)                   # uyku: hic tik yok
    o.page._yenile()
    assert o.page._asim_suruyor() and o.page._break_overdue == 100
    o.page._resume_session()
    assert tuple(o.ceza()) == (100, 1)


def test_kalan_sure_saatten_hesaplanir(o):
    o.page._use_break()
    o.clock.advance(123)
    o.page._yenile()
    assert o.page._break_remaining == 777 and o.page.lbl_time.text() == "12:57"


def test_calisma_suresi_saatten(o):
    o.page._start_session()
    o.clock.advance(65)
    o.page._yenile()
    assert o.page.elapsed_seconds == 65 and o.page.lbl_time.text() == "01:05"


# ----------------------------------------------------------------------------- kapanip acilma: mola
def test_mola_icinde_kapanip_acilinca_kaldigi_yerden(o):
    o.page._start_session()
    o.page._use_break()
    o.clock.advance(300)
    p = o.kapat_ve_ac(200)
    assert p._break_mode and p._break_remaining == 400 and p._paused
    assert p.lbl_course.text() == "MOLA: 6 dk"
    assert p.b_resume.isEnabled() and not p.btn_mola.isEnabled()
    p._resume_session()                     # erken bitis: kalan 400 sn iade
    iade = o.db.conn.execute("SELECT SUM(amount_seconds) FROM break_movements WHERE reason='break_refund'").fetchone()[0]
    assert iade == 400 and o.ceza()[1] == 0


def test_mola_kapaliyken_bittiyse_asim_ve_nazik_mesaj(o):
    o.page._use_break()                     # bitis = T0 + 900
    o.clock.advance(100)
    p = o.kapat_ve_ac(800 + 300)            # bitisten 300 sn sonra acildi
    assert p._asim_suruyor() and not p._break_mode and p._break_overdue == 300
    assert p.lbl_course.text().startswith("Molan 5 dk önce bitti, dönelim mi?")
    assert p.b_resume.isEnabled() and p.b_reset.isEnabled() and not p.b_start.isEnabled()
    p._resume_session()
    assert tuple(o.ceza()) == (300, 1)
    assert o.kayit() is None


@pytest.mark.parametrize("ayar_dk, beklenen", [(None, 900), (5, 300)])
def test_kapali_asim_ust_siniri(o, ayar_dk, beklenen):
    if ayar_dk is not None:
        o.s.settings.set("break.kapali_asim_ust_sinir_dk", ayar_dk)
    o.page._use_break()
    p = o.kapat_ve_ac(900 + 2 * 3600)       # bitisten 2 saat sonra
    assert p._break_overdue == beklenen
    assert p.lbl_course.text().startswith("Molan 120 dk önce bitti")
    p._stop_session()
    assert tuple(o.ceza()) == (beklenen, 1)


def test_asimda_kapanip_acilma_acik_asim_tam_kapali_asim_sinirli(o):
    o.page._use_break()
    o.page._break_remaining = 1
    tik(o.page)                          # sure doldu (asim basladi)
    for _ in range(60):
        o.clock.advance(1)
        o.page._yenile()
    assert o.page._break_overdue == 60
    p = o.kapat_ve_ac(3600)
    assert p._break_overdue == 60 + 900     # acikken 60 sn (tam) + kapaliyken 15 dk (sinir)
    p._resume_session()
    assert tuple(o.ceza()) == (960, 1)


def test_son_kayit_yoksa_kalp_atisi_kullanilir(o):
    o.page._use_break()                     # kayit T0
    o.clock.advance(900 + 30)
    o.page._yenile()                        # T0+930: asim basladi (30 sn, gercek), kayit yazildi
    p = o.kapat_ve_ac(3600, son_kayit=False)
    assert p._break_overdue == 30 + 900


# ----------------------------------------------------------------------------- kapanip acilma: ihtiyac molasi
def test_ihtiyac_molasinda_kapanip_acilma(o):
    o.page._start_session()
    o.page._use_need_break()
    o.clock.advance(100)
    p = o.kapat_ve_ac(50)
    assert p._need_break_mode and p._break_remaining == 150 and p._paused
    p._stop_session()                       # 150 sn kullanildi
    assert o.db.conn.execute("SELECT used_seconds FROM need_breaks").fetchone()[0] == 150
    assert o.s.breaks.need_break_count_today() == 1 and o.ceza()[1] == 0


def test_ihtiyac_molasi_kapaliyken_bittiyse_cezasiz_ve_oturum_duraklatik(o):
    o.page._start_session()
    o.page._use_need_break()
    p = o.kapat_ve_ac(3600)
    assert not p._need_break_mode and not p._asim_suruyor() and p._paused
    assert p.lbl_course.text() == DURAKLATILDI_METNI
    assert o.ceza()[1] == 0
    assert o.db.conn.execute("SELECT used_seconds FROM need_breaks").fetchone()[0] == 300


# ----------------------------------------------------------------------------- kapanip acilma: calisma
def test_calisirken_kapanirsa_kapali_sure_calisma_sayilmaz(o):
    o.page._start_session()
    o.clock.advance(600)
    p = o.kapat_ve_ac(3600)
    assert p.active_session and p._paused and p.lbl_course.text() == DURAKLATILDI_METNI
    assert p.b_resume.isEnabled() and not p.b_pause.isEnabled()
    assert p.elapsed_seconds == 600
    o.clock.advance(5)
    p._yenile()
    assert p.elapsed_seconds == 600         # duraklatik: saymaz
    p._resume_session()
    o.clock.advance(60)
    p._stop_session()
    assert o.db.conn.execute("SELECT net_seconds FROM work_sessions").fetchone()[0] == 660


def test_kalp_atisindan_sonra_cokerse_son_canli_an_esas(o):
    o.page._start_session()
    o.clock.advance(20)
    o.page._yenile()                        # kalp atisi T0+20
    o.clock.advance(10)                     # T0+30'da coktu (son kayit yok)
    p = o.kapat_ve_ac(1000, son_kayit=False)
    assert p.elapsed_seconds == 20


def test_kayit_yokken_acik_oturum_duraklatilmis_acilir(o):
    """P1 oncesi kalmis acik oturum (aktif_durum yok): acilista duraklatilir."""
    o.s.work.start(o.cid)
    o.clock.advance(100)
    p = o.ac()
    assert p.active_session and p._paused and p.lbl_course.text() == DURAKLATILDI_METNI
    acik = o.s.work.timeline.get_open_for_session(p.active_session["id"])
    assert acik["event_type"] == "paused"


def test_duraklatilmisken_kapanip_acilma(o):
    o.page._start_session()
    o.clock.advance(30)
    o.page._pause_session()
    p = o.kapat_ve_ac(500)
    assert p._paused and p.elapsed_seconds == 30


# ----------------------------------------------------------------------------- bekleyen iade, gun sifirlama
def test_bekleyen_iade_yeniden_acilista_korunur(o):
    o.page._use_break()
    o.page._break_remaining = 600
    orijinal = o.s.breaks.add_earned
    o.s.breaks.add_earned = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db"))
    o.page._resume_session()
    o.s.breaks.add_earned = orijinal
    assert o.kayit()["bekleyen_iade"] == 600
    p = o.kapat_ve_ac(10)
    assert p._pending_refund == 600
    p._refund_unused_break()
    assert o.s.breaks.balance(0) == 600 and o.kayit() is None


def test_gunu_sifirla_mantiksal_gune_gore(o):
    c = o.db.conn
    for bas in ("2026-12-01T02:00:00+03:00", "2026-12-01T05:00:00+03:00", "2026-12-02T03:00:00+03:00"):
        c.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,60)",
                  (o.cid, bas, bas))
    c.commit()
    o.page._reset_today()                   # saat T0 = 1 Aralik 10:00 -> mantiksal gun 1 Aralik [04:00, 2 Aralik 04:00)
    kalan = [r[0] for r in c.execute("SELECT started_at FROM work_sessions ORDER BY started_at")]
    assert kalan == ["2026-12-01T02:00:00+03:00"]
