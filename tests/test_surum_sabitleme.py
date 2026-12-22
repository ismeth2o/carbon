"""Kurulum surumleri: requirements.txt'teki her paket requirements-sabit.txt'te kisitli; PySide6 tam surumde ve
testlerin kostugu surumle ayni; kisitlar gereksinimlerin alt sinirlariyla celismez."""
from pathlib import Path

import pytest

packaging = pytest.importorskip("packaging")
from packaging.requirements import Requirement  # noqa: E402
from packaging.version import Version  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


def _oku(ad):
    sonuc = {}
    for satir in (KOK / ad).read_text(encoding="utf-8-sig").splitlines():
        satir = satir.split("#")[0].strip()
        if satir:
            r = Requirement(satir)
            sonuc[r.name.lower()] = r
    return sonuc


def test_her_gereksinim_sabitlenmis_ve_celismiyor():
    gerek, sabit = _oku("requirements.txt"), _oku("requirements-sabit.txt")
    assert set(gerek) <= set(sabit), set(gerek) - set(sabit)
    for ad, r in gerek.items():
        alt = [Version(s.version) for s in r.specifier if s.operator == ">="]
        ust_kisit = sabit[ad].specifier
        # kisit en az bir surume izin vermeli ve o surum gereksinimin alt sinirini karsilamali
        aday = [v for v in (Version(s.version) for s in ust_kisit) if v in ust_kisit and v in r.specifier]
        assert aday or not alt, (ad, str(r.specifier), str(ust_kisit))


def test_pyside6_tam_surum_ve_testlerin_surumu():
    sabit = _oku("requirements-sabit.txt")
    p = sabit["pyside6"]
    (tek,) = list(p.specifier)
    assert tek.operator == "=="
    for yan in ("pyside6-essentials", "pyside6-addons", "shiboken6"):
        assert str(sabit[yan].specifier) == f"=={tek.version}", yan
    PySide6 = pytest.importorskip("PySide6")
    assert PySide6.__version__ == tek.version          # testler sabitlenen surumle kosuyor
