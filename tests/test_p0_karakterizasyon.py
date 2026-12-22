"""P0 karakterizasyon testleri: main_page.py bolunmeden ONCE kaydedilen davranis (altin iz) ile birebir karsilastirma.

Her senaryo ana sayfayi gercek servislerle (gecici DB, sahte saat) surer; her adimdan sonra durum bayraklari, dugme
durumlari, etiket/sayac yazilari, gosterilen mesajlar ve sonunda DB hareketleri kaydedilir. Altin iz
tests/p0_karakterizasyon_altin.json dosyasindadir (bolmeden once eski kodla uretildi).
Yeniden uretmek (yalniz bilincli davranis degisikliginde):  python tests/test_p0_karakterizasyon.py --yaz
(oturum sonu penceresi modal acildigi icin dogrudan calistirma takilabilir; pytest altinda conftest kutulari kapatir).
Son bilincli degisiklik (tur 2): odul hareketi oturuma bagli (ref 'oturum:<id>'), ust "Sifirla" bugunun odulunu geri
alir, durum dinleyicisi senaryosu (olu SessionStateManager) kaldirildi.
Tur 3 (bilincli, tests/test_cekirdek_tur3.py): B1 mola/asim/ihtiyac surerken Durdur oturumu BITIRIR (eski iz "MOLA BITTI
-> Calisiliyor · Mat" hatayi kilitliyordu; yeni iz "Oturum tamamlandi"); B4 Mola kullan once calisma parcasini kapatip
odulunu yazar, sonra bakiyeyi okur (mola suresi kazanilan saniyeleri de icerir); ust "Gunu sifirla" sayaci da sifirlar.
alir, durum dinleyicisi senaryosu (olu SessionStateManager) kaldirildi. Tur 3 (asama 4): "Günü sıfırla" oturum/mola
surerken reddedilir (molada silmek halkayi tutarsiz birakiyordu); s_sifirla once reddi, sonra durdurup sifirlamayi izler.
"""
import json
import os
import pathlib
import sys
from datetime import date, datetime, time, timedelta, timezone
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

ALTIN = pathlib.Path(__file__).with_name("p0_karakterizasyon_altin.json")
TZ = timezone(timedelta(hours=3))


class _Kayit:
    def __init__(self):
        self.yazilar = []

    def setText(self, t):
        self.yazilar.append(t)

    def text(self):
        return self.yazilar[-1] if self.yazilar else ""


class _Ortam:
    def __init__(self, yol):
        from ui.pages.main_page import MainPage
        self.mesajlar = []
        db = Database(str(yol))
        migrate(db)
        self.clock = Clock()
        self.gun = date.today()                 # bir kez okunur: kosu gece yarisini gecse de iz ve saat ayni gunde
        self.clock.set_fake(datetime.combine(self.gun, time(10, 0, 0), tzinfo=TZ))   # QDate.currentDate() ile ayni gun
        self.s = ServiceContainer(db, self.clock)
        c = self.s.courses.create("Mat", "#38bdf8")
        self.cid = c["id"] if isinstance(c, dict) else c
        self.page = MainPage(self.s)
        self.page.timer.stop()
        self.page.current_course_id = self.cid
        self.page.lbl_course = _Kayit()
        self.page.lbl_time = _Kayit()
        self.iz = []

    def adim(self, ad):
        p = self.page
        self.iz.append({
            "adim": ad,
            "bayrak": [bool(p.active_session), p._paused, p._paused_by_phone, p._paused_by_body, p._break_mode,
                       p._need_break_mode, p._break_remaining, p._break_overdue, bool(p._asim_aktif),
                       getattr(p, "_pending_refund", 0), p.elapsed_seconds],
            "dugme": [b.isEnabled() for b in (p.b_start, p.b_pause, p.b_resume, p.b_reset, p.btn_mola, p.btn_ihtiyac)],
            "etiket": list(p.lbl_course.yazilar),
            "zaman": list(p.lbl_time.yazilar),
            "mesaj": list(self.mesajlar),
        })
        p.lbl_course.yazilar.clear()
        p.lbl_time.yazilar.clear()
        self.mesajlar.clear()

    def db_ozeti(self):
        c = self.s.db.conn
        hareket = [[r[0], r[1], ("break_stop_*" if str(r[2] or "").startswith(("break_stop_", "asim:")) else r[2])]
                   for r in c.execute("SELECT amount_seconds, reason, ref_id FROM break_movements ORDER BY id")]
        return {
            "hareket": hareket,
            "ihtiyac": [list(r) for r in c.execute("SELECT course_id, used_seconds, overdue_seconds FROM need_breaks ORDER BY id")],
            "zaman_cizelgesi": [list(r) for r in c.execute(
                "SELECT session_id, event_type, start_ts, end_ts FROM timeline_events ORDER BY id")],
            "oturum": [list(r) for r in c.execute("SELECT course_id, started_at, ended_at, net_seconds FROM work_sessions ORDER BY id")],
            "kamera": [list(r) for r in c.execute("SELECT event_type, consumed FROM camera_events ORDER BY id")],
            "ceza": [list(r) for r in c.execute("SELECT course_id, unauthorized_seconds, penalty_seconds FROM penalties ORDER BY id")],
            "bakiye": self.s.breaks.balance(0),
        }


def _kamera(o, tur):
    o.s.db.conn.execute("INSERT INTO camera_events(event_type, ts, consumed) VALUES (?, ?, 0)", (tur, o.clock.now_iso()))
    o.s.db.conn.commit()


# ------------------------------------------------------------------ senaryolar
def s_mola_asim_devam(o):
    p = o.page
    o.s.breaks.add_earned(0, 900, reason="work")
    p._start_session(); o.adim("baslat")
    o.clock.advance(100); tik(p); o.adim("tik")
    p._use_break(); o.adim("mola")
    p._break_remaining = 2
    tik(p); o.adim("tik1")
    tik(p); o.adim("sure_doldu")
    for i in range(3):
        o.clock.advance(1); tik(p)
    o.adim("asim3")
    p._resume_session(); o.adim("devam")
    o.clock.advance(50); tik(p); o.adim("tik_calisma")
    p._stop_session(); o.adim("durdur")


def s_mola_asim_durdur_ve_dugmeler(o):
    p = o.page
    p._start_session()
    o.clock.advance(1800); o.adim("baslat")
    p._pause_session(); o.adim("duraklat")
    p._resume_session(); o.adim("devam")
    o.clock.advance(60)
    p._use_break(); o.adim("mola")
    p._break_remaining = 1
    tik(p); tik(p); tik(p); o.adim("asim2")
    p._stop_session(); o.adim("durdur_asim")
    p._stop_session(); o.adim("durdur_ders")
    p._use_break(); o.adim("mola2")
    p._break_remaining = 0
    tik(p); o.adim("tik_sifir")
    p._use_break(); o.adim("mola3_bakiye_yok")


def s_iade(o):
    p = o.page
    o.s.breaks.add_earned(0, 900, reason="work")
    p._use_break(); o.adim("mola")
    p._break_remaining = 600
    p._resume_session(); o.adim("devam_iade")
    p._use_break(); o.adim("mola2")
    p._break_remaining = 100
    p._reset_current_timer(); o.adim("temizle")
    p._use_break(); o.adim("mola3")
    orijinal = o.s.breaks.add_earned
    o.s.breaks.add_earned = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db"))
    p._break_remaining = 50
    p._stop_session(); o.adim("durdur_iade_hata")
    o.s.breaks.add_earned = orijinal
    p._refund_unused_break(); o.adim("bekleyen_iade")


def s_ihtiyac(o):
    p = o.page
    o.s.breaks.add_earned(0, 600, reason="work")
    p._start_session(); o.adim("baslat")
    p._use_need_break(); o.adim("ihtiyac1")
    p._use_break(); o.adim("mola_red")
    p._use_need_break(); o.adim("ihtiyac_tekrar")
    p._break_remaining = 2
    tik(p); tik(p); o.adim("ihtiyac_bitti")
    p._use_need_break(); o.adim("ihtiyac2")
    p._break_remaining = 100
    p._stop_session(); o.adim("ihtiyac2_durdur")
    p._use_need_break(); o.adim("ihtiyac3_red")
    p._use_break(); o.adim("mola")
    p._use_need_break(); o.adim("mola_surerken_ihtiyac")
    p._stop_session(); o.adim("mola_durdur")


def s_kamera(o):
    p = o.page
    p._start_session(); o.adim("baslat")
    for tur in ("phone_seen", "phone_gone", "person_lost", "person_seen", "phone_gone", "person_seen"):
        o.clock.advance(10)
        _kamera(o, tur)
        tik(p)
        o.adim(tur)
    o.s.breaks.add_earned(0, 300, reason="work")
    p._use_break(); p._break_remaining = 1; tik(p); tik(p); o.adim("asim")
    _kamera(o, "phone_seen"); _kamera(o, "phone_gone"); tik(p); o.adim("asimda_kamera")
    p._handle_camera_event("person_lost"); p._handle_camera_event("person_seen"); o.adim("asimda_kisi")
    p._resume_session(); o.adim("devam")


def s_sifirla(o, monkeypatch=None):
    p = o.page
    p._start_session()
    o.clock.advance(120); tik(p); o.adim("baslat")
    p._stop_session(); o.adim("durdur")
    p._start_session(); o.clock.advance(30); o.adim("baslat2")
    p._reset_today(); o.adim("gunu_sifirla_oturumda")      # tur 3: oturum surerken reddedilir (bilgi mesaji)
    p._stop_session(); o.adim("durdur2")
    p._reset_today(); o.adim("gunu_sifirla")
    p._update_summary_data()
    o.adim("ozet")


def s_ozet(o):
    p = o.page
    o.s.breaks.add_earned(0, 900, reason="work")
    p._start_session(); o.clock.advance(2000); p._stop_session()
    p._use_break(); p._break_remaining = 600; p._resume_session()
    p._update_summary_data()
    o.adim("ozet")
    o.iz[-1]["ozet"] = [p.sum_work.value.text(), p.sum_break.value.text(), p.sum_deficit.value.text(),
                        p.t_val.text(), p.t_hint.text(), p.progress.value(), p.course_combo.count(),
                        p.course_combo.currentText()]


SENARYOLAR = {f.__name__: f for f in (s_mola_asim_devam, s_mola_asim_durdur_ve_dugmeler, s_iade, s_ihtiyac,
                                       s_kamera, s_sifirla, s_ozet)}


def _calistir(ad, yol, mesajlar_kur):
    o = _Ortam(yol)
    mesajlar_kur(o)
    SENARYOLAR[ad](o)
    ham = json.dumps({"iz": o.iz, "db": o.db_ozeti()}, ensure_ascii=False)
    return json.loads(ham.replace(o.gun.isoformat(), "BUGUN"))


def _mesaj_yamasi(setattr_fn):
    def kur(o):
        for tur in ("warning", "information", "critical", "question"):
            def f(ust, baslik, metin, *a, _t=tur, **k):
                o.mesajlar.append([_t, baslik, metin])
                return QMessageBox.Yes
            setattr_fn(QMessageBox, tur, staticmethod(f))
    return kur


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("ad", list(SENARYOLAR))
def test_davranis_altin_izle_ayni(app, tmp_path, monkeypatch, ad):
    altin = json.loads(ALTIN.read_text(encoding="utf-8"))
    sonuc = _calistir(ad, tmp_path / "k.db", _mesaj_yamasi(monkeypatch.setattr))
    sonuc = json.loads(json.dumps(sonuc))
    assert sonuc["db"] == altin[ad]["db"]
    for beklenen, gercek in zip(altin[ad]["iz"], sonuc["iz"]):
        assert gercek == beklenen, beklenen["adim"]
    assert len(sonuc["iz"]) == len(altin[ad]["iz"])


if __name__ == "__main__" and "--yaz" in sys.argv:
    import tempfile
    _app = QApplication.instance() or QApplication([])
    eski = {}

    def _set(obj, ad, deger):
        eski.setdefault(ad, getattr(obj, ad))
        setattr(obj, ad, deger)
    cikti = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        for i, ad in enumerate(SENARYOLAR):
            cikti[ad] = json.loads(json.dumps(_calistir(ad, pathlib.Path(d) / f"{i}.db", _mesaj_yamasi(_set))))
        for w in list(_app.topLevelWidgets()):
            w.close()
    ALTIN.write_text(json.dumps(cikti, ensure_ascii=False, indent=1), encoding="utf-8")
    print("yazildi:", ALTIN)
