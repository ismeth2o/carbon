"""CI is akislari (.github/workflows): PC testleri her dalda ve PR'da kosar, guvenlik testleri icin PyYAML kurulur,
ucuncu taraf eylemler degismez bir commit'e (SHA) sabitlidir, checkout kimlik birakmaz, PowerShell betikleri pwsh ile
sozdizimi denetiminden gecer. YAML ayrisirilarak sinanir (yapi; metin aramasi degil)."""
import os
import re
from pathlib import Path

import pytest

if os.environ.get("CARBON_CI_YAML_ZORUNLU"):
    import yaml
else:
    yaml = pytest.importorskip("yaml")

KLASOR = Path(__file__).resolve().parent.parent / ".github" / "workflows"
SHA_RE = re.compile(r"^[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}$")


def _yukle(ad):
    d = yaml.safe_load((KLASOR / ad).read_text(encoding="utf-8"))
    d["on"] = d.pop(True, d.get("on"))           # YAML 1.1: 'on' anahtari True olarak okunur
    return d


def _adimlar(d):
    return [a for j in d["jobs"].values() for a in j.get("steps", ())]


@pytest.mark.parametrize("ad", sorted(p.name for p in KLASOR.glob("*.yml")))
def test_her_eylem_commit_ile_sabitli_ve_checkout_kimlik_birakmaz(ad):
    d = _yukle(ad)
    for a in _adimlar(d):
        if "uses" in a:
            assert SHA_RE.match(a["uses"]), f"{ad}: {a['uses']} etiketle (degisebilir) baglanmis"
            if a["uses"].startswith("actions/checkout@"):
                assert (a.get("with") or {}).get("persist-credentials") is False
    assert d["permissions"] == {"contents": "read"}


def test_pc_testleri_her_dalda_ve_pr_da_kosar():
    d = _yukle("pc-test.yml")
    assert "branches" not in (d["on"]["push"] or {})          # yalniz main degil: her dal
    assert "pull_request" in d["on"]
    linux = d["jobs"]["linux"]
    assert "if" not in linux                                   # her gonderimde
    testler = next(a for a in linux["steps"] if a.get("name") == "Testler")
    assert '-m "not yavas"' in testler["run"] and testler["env"]["CARBON_CI_YAML_ZORUNLU"] == "1"
    assert "--continue-on-collection-errors" not in testler["run"]
    # Windows isi PR'da, main'de ve gece (Windows'a ozgu guvenlik testleri: PowerShell 5.1 site yardimcisi, DPAPI)
    assert d["jobs"]["windows"]["if"] == "${{ github.event_name != 'push' || github.ref == 'refs/heads/main' }}"
    assert d["on"]["schedule"] and d["on"]["schedule"][0]["cron"]


def test_site_yardimcisi_her_dal_gonderiminde_windowsta_kosar():
    """Tur 3: SYSTEM yardimcisinin davranis testleri yalniz Windows'ta kosar; main disi her dal gonderiminde ayri,
    kisa bir Windows isi onlari kosar ve PowerShell 5.1 yoksa atlamak yerine kirilir."""
    d = _yukle("pc-test.yml")
    w, ana = d["jobs"]["windows-yardimci"], d["jobs"]["windows"]
    assert w["runs-on"] == "windows-latest"
    assert w["if"] == "${{ github.event_name == 'push' && github.ref != 'refs/heads/main' }}"
    # iki is birlikte her gonderim olayini kapsar: main'e gonderim -> windows, diger dallar -> windows-yardimci
    testler = next(a for a in w["steps"] if a.get("name") == "Site yardımcısı testleri")
    assert "tests/test_site_yardimci.py" in testler["run"] and "tests/test_site_engeli_entegrasyon.py" in testler["run"]
    assert testler["env"]["CARBON_CI_PS51_ZORUNLU"] == "1"
    assert 'not yavas' not in testler["run"]                     # "yavas" isaretli yardimci testleri de kosar
    assert ana["runs-on"] == "windows-latest"


@pytest.mark.parametrize("is_", ["linux", "windows", "windows-yardimci"])
def test_pyyaml_kurulur(is_):
    d = _yukle("pc-test.yml")
    kurulum = " ".join(str(a.get("run", "")) for a in d["jobs"][is_]["steps"] if "pip install" in str(a.get("run", "")))
    assert "pyyaml" in kurulum.lower() and "-c requirements-sabit.txt" in kurulum


def test_powershell_betikleri_pwsh_ile_denetlenir():
    d = _yukle("pc-test.yml")
    adim = next(a for a in d["jobs"]["linux"]["steps"] if a.get("shell") == "pwsh")
    assert "Parser]::ParseFile" in adim["run"] and "exit 1" in adim["run"]


def test_cng_karsilastirmasi_her_pr_da_windows_ta_zorunlu():
    """Tur 3 eslesme incelemesi: uretim CNG kripto yolu ile cryptography karsilastirmasi HER PR'da (yol suzgeci yok)
    bir Windows isinde kosar; karsilastirma testi atlanirsa (PASSED satiri yoksa) is kirilir."""
    d = _yukle("kripto-cng.yml")
    pr = d["on"]["pull_request"] or {}
    assert not {"paths", "paths-ignore", "branches", "branches-ignore"} & set(pr)       # her PR
    assert d["on"]["push"]["branches"] == ["main"]
    assert set(d["jobs"]) == {"cng"}
    j = d["jobs"]["cng"]
    assert j["runs-on"].startswith("windows") and "if" not in j
    adim = next(a for a in j["steps"] if "test_telefon_esitleme_kripto.py" in str(a.get("run", "")))
    assert adim["env"]["CARBON_CI_KRIPTO_KARSILASTIR"] == "1" and adim["shell"] == "bash"
    assert "test_arka_uclar_ayni_girdiye_ayni_cikti PASSED" in adim["run"]
    assert "test_ci_windows_iki_arka_uc_birlikte_sinanir PASSED" in adim["run"]
    kurulum = next(a["run"] for a in j["steps"] if "pip install" in str(a.get("run", "")))
    assert "cryptography" in kurulum and "-c requirements-sabit.txt" in kurulum


def test_yavas_testler_her_gece_linux_ve_windows_da_kosar():
    """"yavas" isaretli testler hizli islerde atlanir; gece (schedule) ve elle calistirmada iki isletim sisteminde
    de ayri bir adimda kosar (hicbir CI isinde kosmayan test kalmaz)."""
    d = _yukle("pc-test.yml")
    gece = "${{ github.event_name == 'schedule' || github.event_name == 'workflow_dispatch' }}"
    ly = d["jobs"]["linux-yavas"]
    assert ly["if"] == gece and ly["runs-on"].startswith("ubuntu")
    adim = next(a for a in ly["steps"] if a.get("name") == "Yavaş testler")
    assert "-m yavas" in adim["run"] and "not yavas" not in adim["run"]
    w = next(a for a in d["jobs"]["windows"]["steps"] if a.get("name") == "Yavaş testler (gece ve elle)")
    assert "-m yavas" in w["run"] and "schedule" in w["if"] and "workflow_dispatch" in w["if"]
    assert any("pyyaml" in str(a.get("run", "")).lower() for a in ly["steps"])


def test_linux_isi_kapsami_olcer_ve_alt_sinirla_kirar():
    import configparser
    d = _yukle("pc-test.yml")
    adimlar = d["jobs"]["linux"]["steps"]
    testler = next(a for a in adimlar if a.get("name") == "Testler")
    assert testler["run"].startswith("python -m coverage run -m pytest")
    rapor = next(a for a in adimlar if str(a.get("name", "")).startswith("Kapsam raporu"))
    assert "coverage report" in rapor["run"] and "PIPESTATUS" in rapor["run"]
    kurulum = " ".join(str(a.get("run", "")) for a in adimlar if "pip install" in str(a.get("run", "")))
    assert "coverage" in kurulum
    ayar = configparser.ConfigParser()
    ayar.read(KLASOR.parent.parent / ".coveragerc", encoding="utf-8")
    assert float(ayar["report"]["fail_under"]) >= 80
    kaynak = {s.strip() for s in ayar["run"]["source"].split() if s.strip()}
    assert {"ui", "eklentiler", "app", "core", "services", "database"} <= kaynak
