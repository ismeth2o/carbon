"""Guvenlik 8 (arayuz): "Bu haftadan itibaren" kaydi ozel gun planlarina takilip sessizce uygulanmamazlik etmez;
uygulanamayan kisim (daha sonraki bir haftadan baslayan kayitli program) kullaniciya soylenir."""
import os
from datetime import timedelta

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

import ui.pages.program_dialoglari as D                                                   # noqa: E402
from tests.test_program_dialoglari import Kayit, duzenleyici                              # noqa: E402
from tests.test_program_sayfasi import BUGUN, MAT, MOCKUP_PLAN, _ortam, _sayfa, app      # noqa: E402,F401

PZT = BUGUN


def test_onceki_sadece_bu_hafta_kaydi_itibaren_kaydini_golgelemez(monkeypatch):
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    Kayit(monkeypatch, kapsam="sadece")
    duzenleyici(monkeypatch, {(3, MAT): 200})                     # once "sadece bu hafta" (Pzt..Paz ozel plan)
    D.programi_duzenle_ac(p)
    k = Kayit(monkeypatch, kapsam="itibaren")
    duzenleyici(monkeypatch, {(3, MAT): 250})                     # sonra "bu haftadan itibaren"
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(days=3))[MAT] == 250  # eskiden 200 kaliyordu, sessizce
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1, days=3))[MAT] == 250
    assert k.bilgi == []


def test_sonraki_kayitli_program_kullaniciya_soylenir(monkeypatch):
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    s.prg.sablon_kaydet({(3, MAT): 15}, PZT + timedelta(weeks=2))
    k = Kayit(monkeypatch, kapsam="itibaren")
    duzenleyici(monkeypatch, {(3, MAT): 250})
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1, days=3))[MAT] == 250
    assert s.prg.etkin_plan(PZT + timedelta(weeks=2, days=3)) == {MAT: 15}
    assert k.bilgi and "daha önce kaydettiğin program" in k.bilgi[0]
