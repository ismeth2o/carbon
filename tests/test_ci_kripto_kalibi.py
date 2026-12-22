"""Kripto CNG isinin "test gercekten kostu" denetimi. pytest -v parametreli testi `ad[cng] PASSED` diye yazar; yalniz
`ad PASSED` arayan is, butun testler gecse de kirilir. PyYAML gerekmez (test_ci_is_akislari.py onsuz atlanir)."""
import re
from pathlib import Path

import pytest

IS = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "kripto-cng.yml"
pytestmark = pytest.mark.skipif(not IS.exists(), reason="kurulu kopyada is akislari yok")


def test_kalip_parametreli_ve_duz_adi_tanir_atlanani_saymaz():
    kaliplar = re.findall(r'grep -qE "([^"]+)" kripto-cng\.txt', IS.read_text(encoding="utf-8"))
    assert [k.split("(")[0] for k in kaliplar] == [
        "test_arka_uclar_ayni_girdiye_ayni_cikti", "test_ci_windows_iki_arka_uc_birlikte_sinanir"]
    for k in kaliplar:
        ad = k.split("(")[0]
        assert re.search(k, f"{ad}[cng] PASSED [ 99%]") and re.search(k, f"{ad} PASSED")
        assert not re.search(k, f"{ad}[cng] SKIPPED") and not re.search(k, f"{ad}[cng] FAILED")
