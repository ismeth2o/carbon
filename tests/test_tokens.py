import re

from ui import tokens

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def test_durum_tokenlari():
    assert tokens.DURUM_CALISMA == "#35C987"
    assert tokens.DURUM_ASIM == "#F5A623"
    for v in (tokens.DURUM_MOLA, tokens.HATA, tokens.BIRINCIL):
        assert HEX.match(v)
    assert tokens.DURUM_ASIM != tokens.HATA
    assert set(tokens.DURUM) == set(tokens.DURUM_ACIK)


def test_tipografi_ve_olcekler():
    assert tokens.TYPO["size_timer"] == 60
    assert "Segoe UI Variable" in tokens.TYPO["family_list"]
    assert "Cascadia Mono" in tokens.TYPO["family_tabular"]
    assert tokens.RADIUS["lg"] == 12 and tokens.SPACING["md"] == 16


def test_tema_qss_uretilir():
    from ui.theme import generate_qss
    qss = generate_qss()
    assert tokens.COLORS["accent_btn"] in qss
    assert "border-radius: 10px" in qss
