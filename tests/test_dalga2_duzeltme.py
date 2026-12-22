"""Kalite Dalga 2 duzeltmeleri: canli oturum hedefe yansir, dusus yumusatma, oneri karti korumasi, kapanis notu."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime

import pytest

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from services.hedef_servisi import DUSUS_SINIRI, etkin_hedef_hesapla
from services.program_servisi import ProgramServisi
from ui.dialogs import niyet_dialog
from tests.test_kalite_dalga2 import ANA, TZ, _ilerlet, _oturum, _servisler, app, pencere  # noqa: F401


def test_dusus_en_fazla_yuzde15_cekirdek_ve_plan_siniri():
    assert DUSUS_SINIRI == 0.15
    r = etkin_hedef_hesapla([40] * 6, 600, onceki_dk=200)           # medyan x 1.1 = 45; taban 200 x 0.85 = 170
    assert r["etkin_dk"] == 170 and r["dusus_sinir"] is True
    assert etkin_hedef_hesapla([40] * 6, 600, onceki_dk=200 / 0.85 * 0.5)["etkin_dk"] >= 30
    assert etkin_hedef_hesapla([10] * 6, 600, onceki_dk=33)["etkin_dk"] == 30      # taban 28 < cekirdek 30: cekirdek altina inmez
    assert etkin_hedef_hesapla([40] * 6, 100, onceki_dk=200)["etkin_dk"] == 100    # plan toplamini asmaz
    assert etkin_hedef_hesapla([300] * 6, 600, onceki_dk=190)["etkin_dk"] == 205   # A1: tavan 209 -> 205


def test_canli_oturum_hedefe_yansir_orta_kilit_acilir_duraklayinca_artmaz(pencere, monkeypatch):
    ana, s = pencere.pages[ANA], pencere.services
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    prg = ProgramServisi.servislerden(s)
    ana._start_session()
    _ilerlet(s, ana, 30 * 60)
    ozet = prg.hedef.hedef_ozeti()
    assert ozet["canli_dk"] == 30 and ozet["yapilan_dk"] == 30 and ozet["biten_dk"] == 0
    assert ozet["cekirdek_tuttu"] is True                       # gosterim canli; olaylar biten_dk'ya gore
    assert prg.kilit_ozeti(seviye="orta")["kilitli"] is True    # hedef 50 dk, 30 yapildi
    assert prg.hedef.seri_ozeti()["bugun_tuttu"] is False       # seri yalniz biten oturum
    ana._pause_session()
    once = prg.hedef.canli_dk(date(2026, 12, 2))
    _ilerlet(s, ana, 10 * 60)
    assert prg.hedef.canli_dk(date(2026, 12, 2)) == once        # duraklama canli sureyi artirmaz
    ana._resume_session()
    _ilerlet(s, ana, 21 * 60)
    k = prg.kilit_ozeti(seviye="orta")
    assert k["kilitli"] is False and k["tamam"] is True         # oturum surerken hedef doldu
    ana._stop_session()


def test_oneri_karti_oturum_surerken_pasif(pencere, monkeypatch):
    ana = pencere.pages[ANA]
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    assert ana.oneri_karti.btn_baslat.isEnabled()
    ana._start_session()
    sid = ana.active_session["id"]
    assert not ana.oneri_karti.btn_baslat.isEnabled()
    assert ana.oneri_karti.btn_baslat.toolTip() == "Önce mevcut oturumu bitir"
    assert ana.oneri_karti.isHidden()                       # oturum surerken oneri satiri gizli
    ana.oneri_ile_baslat(pencere.services._dersler["mat"], 20)
    assert ana.active_session["id"] == sid
    ana._stop_session()
    assert ana.oneri_karti.btn_baslat.isEnabled()
    assert not ana.oneri_karti.isHidden()


def test_denge_ve_yan_panel_yoksay_saymaz(pencere):
    from ui.pages.ana import yan_panel
    s = pencere.services
    _oturum(s, s._dersler["mat"], datetime(2026, 12, 2, 9, 0, tzinfo=TZ), 600, yoksay=1)
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 300)
    assert yan_panel.ders_sureleri_oku(s.db, "2026-12-02", s.settings) == {s._dersler["kimya"]: 300}
    assert yan_panel.bugun_ozeti_oku(s.db, "2026-12-02", s.settings)[0] == 300
