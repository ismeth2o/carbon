"""Ana sayfa ders listesi: yalniz bugun calisilan + bugunun programindaki dersler; bos hal; ders secimi bozulmaz."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QLabel

from services.program_servisi import ProgramServisi
from ui.main_window import MainWindow
from ui.pages.ana import yan_panel
from tests.test_kalite_dalga2 import ANA, TZ, _oturum, _servisler, app  # noqa: F401

DERSLER = [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}, {"id": 3, "name": "c"}, {"id": 4, "name": "d"}]


def _idler(liste):
    return [c["id"] for c in liste]


def test_bos_plan_ve_sure_yok_bos_liste():
    assert yan_panel.gorunecek_dersler(DERSLER, {}, []) == []
    assert yan_panel.gorunecek_dersler(DERSLER, {1: 0, 2: 0}, []) == []       # 0 sn sayilmaz


def test_program_sirasi_once_sonra_calisilan_ekstra():
    r = yan_panel.gorunecek_dersler(DERSLER, {4: 60, 3: 600, 1: 5}, [3, 2])
    assert _idler(r) == [3, 2, 1, 4]                 # plan sirasi sabit; plan disi calisilanlar ders sirasiyla


def test_courses_disindaki_ders_gosterilmez_ve_tekrar_yok():
    r = yan_panel.gorunecek_dersler(DERSLER, {99: 600, 2: 60}, [99, 2, 2])
    assert _idler(r) == [2]


def _metinler(ana):
    out = []
    lay = ana.course_list_container
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if w is None:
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


def test_planli_gunde_yalniz_program_ve_calisilan(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    fiz = s.courses.create("Fizik", "#22c55e")
    fiz = fiz["id"] if isinstance(fiz, dict) else fiz
    ProgramServisi.servislerden(s).sablon_kaydet({(g, s._dersler["mat"]): 60 for g in range(7)}, "2026-10-26")
    _oturum(s, fiz, datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 1200)
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        metin = _metinler(ana)
        assert len(metin) == 2
        assert metin[0].startswith("Matematik")              # programdaki ders (0 dk olsa da)
        assert metin[1].startswith("Fizik")                  # bugun calisilan
        assert not any(m.startswith("Kimya") for m in metin)  # ne programda ne calisilmis
        # ders secimi listeden bagimsiz: tum aktif dersler secilebilir
        assert ana.course_combo.count() == 3
    finally:
        w.close()


def test_plan_yok_calisma_yok_bos_hal(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        assert _metinler(ana) == ["Bugün henüz ders yok"]
        assert ana.course_combo.count() == 2
    finally:
        w.close()


def test_program_okunamazsa_yalniz_calisilanlar(tmp_path, app, monkeypatch):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ))
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 600)
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        monkeypatch.setattr(ProgramServisi, "etkin_plan", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
        ana._refresh_courses()
        metin = _metinler(ana)
        assert len(metin) == 1 and metin[0].startswith("Kimya")
    finally:
        w.close()


def test_gun_degisince_liste_yenilenir(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 600)
    w = _pencere(s)
    try:
        ana = w.pages[ANA]
        assert _metinler(ana)[0].startswith("Kimya")
        s.clock.set_fake(datetime(2026, 12, 3, 9, 0, tzinfo=TZ))       # ertesi mantiksal gun
        w._gun_degisti(None)
        assert _metinler(ana) == ["Bugün henüz ders yok"]
    finally:
        w.close()


def test_gun_degisince_acik_sayfa_haber_alir_gizli_sayfa_almaz(tmp_path, app, monkeypatch):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ), plan=False)
    w = _pencere(s)
    try:
        sayfalar = {ad: p for ad, p in w.pages.items() if hasattr(p, "gun_degisti")}
        assert len(sayfalar) >= 2
        acik, haber = next(iter(sayfalar)), []
        for ad, p in sayfalar.items():
            monkeypatch.setattr(p, "gun_degisti", lambda ad=ad: haber.append(ad))
            monkeypatch.setattr(p, "isVisible", lambda ad=ad: ad == acik)
        w._gun_degisti(None)
        assert haber == [acik]
    finally:
        w.close()
