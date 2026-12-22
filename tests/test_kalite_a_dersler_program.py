"""Kalite-A (2026-12-06): Dersler / Program / ana sayfa ders listesi capraz kontrolleri.

Gecici SQLite (tmp_path); derslik.db'ye yazilmaz.
"""
import os
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from services.program_servisi import ProgramServisi
from ui.main_window import MainWindow
from ui.pages.courses_page import CoursesPage
from ui.pages.ders_penceresi import DersPenceresi
from tests.test_kalite_dalga2 import ANA, TZ, _servisler, app  # noqa: F401


def _metinler(ana):
    out = []
    lay = ana.course_list_container
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if w is None or w.isHidden() and not isinstance(w, QLabel):
            continue
        if isinstance(w, QLabel):
            out.append(w.text())
        else:
            out.append(" | ".join(l.text() for l in w.findChildren(QLabel)))
    return out


def _pencere(s):
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    return w


def _ana_sayfaya_don(w):
    """Kullanici Program sayfasindan Ana menuye doner (kenar menu ile)."""
    sira = list(w.pages).index("Program")
    w.sidebar.setCurrentRow(sira)
    QApplication.processEvents()
    w.sidebar.setCurrentRow(list(w.pages).index(ANA))
    QApplication.processEvents()


# ----------------------------------------------------------------------------- Program <-> ana sayfa listesi
def test_program_degisince_ana_liste_yenilenir(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    mat, kim = s._dersler["mat"], s._dersler["kimya"]
    ProgramServisi.servislerden(s).sablon_kaydet({(g, mat): 60 for g in range(7)}, "2026-10-26")
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        assert [m.split(" | ")[0] for m in _metinler(ana)] == ["Matematik"]
        prg = w.pages["Program"].program
        bugun = prg.bugun()
        prg.sadece_bu_hafta_kaydet({(g, kim): 60 for g in range(7)}, bugun=bugun)   # Program sayfasi yolu
        w.pages["Program"].yenile()
        _ana_sayfaya_don(w)
        assert [m.split(" | ")[0] for m in _metinler(ana)] == ["Kimya"]
    finally:
        w.close()


def test_gun_iptal_edilince_ana_liste_yenilenir(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    mat = s._dersler["mat"]
    ProgramServisi.servislerden(s).sablon_kaydet({(g, mat): 60 for g in range(7)}, "2026-10-26")
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        prg = w.pages["Program"].program
        prg.gunu_iptal_et(prg.bugun(), "Hastalık")
        w.pages["Program"].yenile()
        _ana_sayfaya_don(w)
        assert _metinler(ana) == ["Bugün henüz ders yok"]
    finally:
        w.close()


# ----------------------------------------------------------------------------- Dersler: duzenleme yazma yolu
def _dersler_ortami(tmp_path, monkeypatch):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    uyarilar = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: uyarilar.append(a[2])))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: uyarilar.append(a[2])))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    return s, uyarilar


def _yakala(p, monkeypatch, islem):
    monkeypatch.setattr(p, "_pencere_ac", lambda **kw: islem(DersPenceresi(p, **kw)))


def test_duzenlemede_var_olan_ada_cevirme_uyarir_ve_degistirmez(tmp_path, app, monkeypatch):
    s, uyarilar = _dersler_ortami(tmp_path, monkeypatch)
    kim = s._dersler["kimya"]
    p = CoursesPage(s)
    sonuc = {}

    def islem(d):
        d.ad_girdi.setText("Matematik")
        d.btn_kaydet.click()
        sonuc["acik"] = d.result() == 0
    _yakala(p, monkeypatch, islem)
    p.edit_course(kim)
    assert s.courses.get(kim)["name"] == "Kimya"
    assert uyarilar and "zaten var" in uyarilar[0]
    assert sonuc["acik"]                                   # pencere kapanmadi


def test_yalniz_renk_degisince_ayar_surumu_yazilmaz(tmp_path, app, monkeypatch):
    s, _ = _dersler_ortami(tmp_path, monkeypatch)
    kim = s._dersler["kimya"]
    n0 = s.db.conn.execute("SELECT COUNT(*) FROM course_settings WHERE course_id=?", (kim,)).fetchone()[0]
    p = CoursesPage(s)

    def islem(d):
        d.ornekler[3].click()
        d.btn_kaydet.click()
    _yakala(p, monkeypatch, islem)
    p.edit_course(kim)
    n1 = s.db.conn.execute("SELECT COUNT(*) FROM course_settings WHERE course_id=?", (kim,)).fetchone()[0]
    assert n1 == n0


def test_aralik_disi_eski_ayar_yalniz_renk_degisince_korunur(tmp_path, app, monkeypatch):
    """Ayar penceresinin araligi disinda kalan eski deger (or. ceza x0,5) renk degisikliginde sessizce degismemeli."""
    s, _ = _dersler_ortami(tmp_path, monkeypatch)
    kim = s._dersler["kimya"]
    s.clock.set_fake(datetime(2026, 12, 2, 16, 1, tzinfo=TZ))
    s.courses.update_settings(kim, unauthorized_penalty_multiplier=0.5, work_minutes=25.5)
    assert s.courses.get_settings_at(kim)["unauthorized_penalty_multiplier"] == 0.5
    s.clock.set_fake(datetime(2026, 12, 2, 16, 2, tzinfo=TZ))
    p = CoursesPage(s)

    def islem(d):
        d.ornekler[3].click()
        d.btn_kaydet.click()
    _yakala(p, monkeypatch, islem)
    p.edit_course(kim)
    a = s.courses.get_settings_at(kim)
    assert a["unauthorized_penalty_multiplier"] == 0.5
    assert a["work_minutes"] == 25.5


def test_ders_silinince_programdaki_ders_ana_listede_gorunmez(tmp_path, app, monkeypatch):
    s, _ = _dersler_ortami(tmp_path, monkeypatch)
    mat, kim = s._dersler["mat"], s._dersler["kimya"]
    ProgramServisi.servislerden(s).sablon_kaydet({(g, c): 60 for g in range(7) for c in (mat, kim)}, "2026-10-26")
    w = _pencere(s)
    try:
        dp = w.pages["Dersler"]
        assert dp.delete_course_by_id(mat) is True
        w.pages[ANA]._refresh_courses()
        assert [m.split(" | ")[0] for m in _metinler(w.pages[ANA])] == ["Kimya"]
        w.pages["Program"].yenile()                          # silinen ders Program sayfasini cokertmez
    finally:
        w.close()
