"""10-B2 (bir kismi): telefon CI isi en az yetkiyle calisir, checkout kimlik bilgisini diske birakmaz."""
import json
import os
from pathlib import Path

import pytest

if os.environ.get("CARBON_CI_YAML_ZORUNLU"):     # CI: PyYAML yoksa sessizce atlanmasin, kirilsin
    import yaml
else:
    yaml = pytest.importorskip("yaml")
IS_AKISI = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "telefon.yml"


def test_ust_duzey_yalniz_okuma_izni():
    d = yaml.safe_load(IS_AKISI.read_text(encoding="utf-8"))
    assert d["permissions"] == {"contents": "read"}
    # is duzeyinde genisletilmiyor; tek istisna surum yayini: yalniz yazma(contents), yalniz main dalinda ve elle (yayin),
    # gizli degiskenler yalniz 'yayin' ortaminda, kod cekmez (checkout yok), yalniz derlenmis APK'yi ve SHA-256'sini yayinlar
    genis = {ad: j["permissions"] for ad, j in d["jobs"].items() if "permissions" in j}
    assert genis == {"yayinla": {"contents": "write"}}
    y = d["jobs"]["yayinla"]
    assert y["if"] == "github.ref == 'refs/heads/main' && inputs.is == 'yayin'"
    assert y["environment"] == "yayin"
    # main'e gonderim tek basina yayin baslatmaz: yayinla yalniz elle (workflow_dispatch, is=yayin) calisir (if ustte)
    assert "workflow_dispatch" in d[True]
    assert not any(str(a.get("uses", "")).startswith("actions/checkout") for a in y["steps"])


def test_her_checkout_kimlik_birakmaz():
    d = yaml.safe_load(IS_AKISI.read_text(encoding="utf-8"))
    adimlar = [a for j in d["jobs"].values() for a in j["steps"] if str(a.get("uses", "")).startswith("actions/checkout")]
    assert len(adimlar) >= 3                                  # birim, zorla, erisim (+ derleme): hepsi kimliksiz
    assert all((a.get("with") or {}).get("persist-credentials") is False for a in adimlar)


def test_derleme_isi_gizli_degisken_gormez():
    """Her daldaki derleme kodu calisir; imza anahtari yalniz depo kodu calistirmayan yayin isinde."""
    d = yaml.safe_load(IS_AKISI.read_text(encoding="utf-8"))
    for ad, j in d["jobs"].items():
        if ad != "yayinla":
            assert "secrets." not in json.dumps(j), ad
    adimlar = d["jobs"]["yayinla"]["steps"]
    assert not any("gradlew" in str(a.get("run", "")) for a in adimlar)


def _birim_isi():
    d = yaml.safe_load(IS_AKISI.read_text(encoding="utf-8"))
    return d["jobs"]["birim"]


def test_birim_isi_main_ve_pr_de_yayin_yapisini_da_derler():
    """main'e gonderim ve PR'larda yalniz birim testler kosuyordu; R8/manifest kaynakli yayin kirilmasi gorulmezdi."""
    j = _birim_isi()
    assert "pull_request" in j["if"] and "refs/heads/main" in j["if"]
    gradle = [a["run"] for a in j["steps"] if "gradlew" in str(a.get("run", ""))]
    assert len(gradle) == 1
    gorevler = gradle[0].split("gradlew", 1)[1].split()
    assert "birimTest" in gorevler and "assembleRelease" in gorevler


@pytest.mark.skipif(not Path("/bin/bash").exists(), reason="bash yok")
@pytest.mark.parametrize("hata_ayiklanabilir", [False, True])
def test_birim_isi_hata_ayiklanabilir_yayini_durdurur(tmp_path, hata_ayiklanabilir):
    """Denetim adimi sahte bir aapt2 ile gercekten calistirilir: hata ayiklanabilir yayin APK'si isi dusurur."""
    import subprocess
    adim = next(a for a in _birim_isi()["steps"] if "aapt2" in str(a.get("run", "")))
    arac = tmp_path / "sdk" / "build-tools" / "37.0.0"
    arac.mkdir(parents=True)
    rozet = "package: name='com.carbon.sayac'\\n" + ("application-debuggable\\n" if hata_ayiklanabilir else "")
    (arac / "aapt2").write_text(f"#!/bin/bash\nprintf '{rozet}'\n", encoding="utf-8")
    (arac / "aapt2").chmod(0o755)
    calisma = tmp_path / "telefon"
    apk = calisma / "app/build/outputs/apk/release"
    apk.mkdir(parents=True)
    (apk / "app-release-unsigned.apk").write_bytes(b"PK")
    r = subprocess.run(["bash", "-c", adim["run"]], cwd=calisma, capture_output=True, text=True,
                       env={**os.environ, "ANDROID_HOME": str(tmp_path / "sdk")}, timeout=30)
    assert (r.returncode != 0) == hata_ayiklanabilir, r.stdout + r.stderr
