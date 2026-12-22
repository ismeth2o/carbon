"""Telefon esitleme guvenlik incelemesi (2026-12-11, saldirgan gozuyle): dogrulanmis (muhurlu) ama BOZUK govde ya da
sorgu 500 (ic hata + gunluge yigin izi) degil 400 vermeli. Gercek derslik.db'ye dokunulmaz (gecici veritabani)."""
import json

import pytest

from tests.test_telefon_esitleme_program import _kur


@pytest.fixture
def ortam(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.baglam.geri_al()
    s.db_.close()


@pytest.mark.parametrize("islem", [[], ["hafta"], {}, {"a": 1}, 3, None, True])
def test_program_islem_turu_bozuksa_400(ortam, islem):
    imza = ortam.servis.program(None)[1]["imza"]
    durum, c = ortam.servis.isle("POST", "/v2/program", json.dumps({"islem": islem, "imza": imza}).encode())
    assert durum == 400, c
    assert c["hata"] == "gecersiz_govde"


@pytest.mark.parametrize("bas", ["9999-12-31", "0001-01-01"])
def test_gecmis_uc_tarihler_500_degil(ortam, bas):
    durum, _ = ortam.servis.isle("GET", f"/v2/gecmis?bas={bas}&adet=1", b"")
    assert durum in (200, 400)
