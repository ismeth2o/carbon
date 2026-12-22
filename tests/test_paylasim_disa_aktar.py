"""Paylasim kopyasi: gecmissiz, kisisel veri bulgusu yok, lisans var, guncelleme adresi yeni depoya gore."""
import shutil
import subprocess

import pytest

from araclar import paylasim_disa_aktar as pd

pytestmark = pytest.mark.skipif(shutil.which("git") is None or subprocess.run(
    ["git", "-C", str(pd.KOK), "rev-parse", "HEAD"], capture_output=True).returncode != 0, reason="git deposu yok")


def test_temiz_kopya_kisisel_veri_bulmaz_ve_adresleri_degistirir(tmp_path):
    hedef = tmp_path / "kopya"
    bulgular = pd.disa_aktar(hedef, "ornek/carbon", "main", ["".join(("HIC", "GECMEYEN", "4729"))])
    assert bulgular == []
    assert not (hedef / ".git").exists()
    assert not [d for d in pd.DISARIDA if (hedef / d).exists()]
    for ad in ("README.md", "DEGISIKLIKLER.md"):                                 # cikarilan nota bag kalmasin
        assert "GUVENLIK_TUR" not in (hedef / ad).read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (hedef / "LICENSE").read_text(encoding="utf-8")
    # Güncelleme adresi tur 2'de Bilgiler.kt'den saf RehberMetni.kt'ye taşındı.
    bilgi = (hedef / "telefon/app/src/main/kotlin/com/opus/sayac/ui/ayarlar/RehberMetni.kt").read_text(encoding="utf-8")
    assert "https://github.com/ornek/carbon/releases/latest" in bilgi and pd.ESKI_DEPO not in bilgi
    assert "refs/heads/main" in (hedef / ".github/workflows/telefon.yml").read_text(encoding="utf-8")
    assert not any(p.suffix.lower() in pd.YASAK_UZANTILAR for p in hedef.rglob("*") if p.is_file())


def test_yasak_kelime_ve_bos_olmayan_hedef(tmp_path):
    bulgular = pd.disa_aktar(tmp_path / "a", "ornek/carbon", "main", ["Carbon"])
    assert any("yasak kelime: Carbon" in b for b in bulgular)
    with pytest.raises(SystemExit):
        pd.disa_aktar(tmp_path / "a", "ornek/carbon", "main", [])
    with pytest.raises(SystemExit):
        pd.disa_aktar(tmp_path / "b", "kotu depo adi", "main", [])
