"""install.ps1: ekran kartı PyTorch'u gerçekten çalışan sürümle kurulur, Python doğru bulunur. Paket indirilmez; Python yerine sahte işlev konur."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
PS = shutil.which("powershell")
pytestmark = pytest.mark.skipif(PS is None, reason="Windows PowerShell yok")

BETIK = r"""
$ErrorActionPreference = 'Stop'
$agac = [System.Management.Automation.Language.Parser]::ParseFile('__YOL__', [ref]$null, [ref]$null)
$adlar = 'Python-Sor', 'Torch-Cuda', 'Kart-Calisiyor', 'Torch-Kart-Kur'
$agac.FindAll({ param($d) $d -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $adlar -contains $d.Name }, $true) |
    ForEach-Object { . ([scriptblock]::Create($_.Extent.Text)) }
function Yaz($m) { }
$global:kurulu = __KURULU__; $global:calisan = '__CALISAN__'; $global:kopan = __KOPAN__; $global:denenen = @()
function SahtePython {
    $m = $args -join ' '; $global:LASTEXITCODE = 0
    if ($m -match 'pip install') {
        $cu = ($m -split '/')[-1]; $global:denenen += $cu + $(if ($m -match 'force-reinstall') { '+zorla' } else { '' })
        if ($global:kopan -gt 0) { $global:kopan--; $global:LASTEXITCODE = 1 } else { $global:kurulu = $cu }
    } elseif ($global:kurulu -eq $null) { $global:LASTEXITCODE = 1
    } elseif ($m -match 'version.cuda') { if ($global:kurulu -eq 'cpu') { '' } else { $global:kurulu }
    } elseif ($global:kurulu -eq $global:calisan) { '512' } else { $global:LASTEXITCODE = 1 }
}
$venvPython = 'SahtePython'; $sabit = 'x'; $kartTamam = $null
$once = Kart-Calisiyor
Torch-Kart-Kur
@{ once = $once; tamam = $kartTamam; kurulu = $global:kurulu; denenen = @($global:denenen) } | ConvertTo-Json -Compress
"""


def _kos(tmp_path, kurulu, calisan, kopan):
    b = (BETIK.replace("__YOL__", str(KOK / "install.ps1").replace("'", "''")).replace("__CALISAN__", calisan)
         .replace("__KURULU__", f"'{kurulu}'" if kurulu else "$null").replace("__KOPAN__", str(kopan)))
    p = tmp_path / "dene.ps1"
    p.write_text(b, encoding="utf-8-sig")
    r = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(p)], capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[-1])


@pytest.mark.parametrize("kurulu,calisan,kopan,tamam,sonuc,denenen", [
    (None, "cu128", 0, True, "cu128", ["cu128"]),
    (None, "cu128", 1, True, "cu128", ["cu128", "cu128"]),                             # indirme koptu: eskiye düşmeden yeniden
    ("cu126", "cu128", 0, True, "cu128", ["cu128+zorla"]),                             # görünen ama hesap yapamayan sürüm değişir
    (None, "cu126", 0, True, "cu126", ["cu128", "cu128+zorla", "cu126+zorla"]),
    (None, "yok", 0, False, "cpu", ["cu128", "cu128+zorla", "cu126+zorla", "cpu+zorla"]),  # bozuk sürüm yerinde kalmaz
    (None, "cu128", 3, False, None, ["cu128", "cu128", "cu126"]),
])
def test_kartla_gercekten_calisan_surum_kurulur(tmp_path, kurulu, calisan, kopan, tamam, sonuc, denenen):
    r = _kos(tmp_path, kurulu, calisan, kopan)
    assert r["once"] is False
    assert (r["tamam"], r["kurulu"], r["denenen"]) == (tamam, sonuc, denenen)


PYTHON_BUL = r"""
$agac = [System.Management.Automation.Language.Parser]::ParseFile('__YOL__', [ref]$null, [ref]$null)
$agac.FindAll({ param($d) $d -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $d.Name -eq 'Python-Bul' }, $true) |
    ForEach-Object { . ([scriptblock]::Create($_.Extent.Text)) }
function Python-Surumu($exe, $on) { $global:denenen += @($exe); return $null }
$global:denenen = @(); $env:PATH = '__YEM__;' + $env:PATH
Python-Bul | Out-Null
ConvertTo-Json -Compress @($global:denenen)
"""


@pytest.mark.parametrize("kabuk", ["powershell", "pwsh"])
def test_uzantisiz_py_dosyasi_calistirilmaz(tmp_path, kabuk):
    exe = shutil.which(kabuk)
    if exe is None:
        pytest.skip(f"{kabuk} yok")
    yem = tmp_path / "yem"
    yem.mkdir()
    for ad in ("py", "python"):
        (yem / ad).write_bytes(b"")
    p = tmp_path / "bul.ps1"
    p.write_text(PYTHON_BUL.replace("__YOL__", str(KOK / "install.ps1").replace("'", "''")).replace("__YEM__", str(yem)),
                 encoding="utf-8-sig")
    r = subprocess.run([exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(p)], capture_output=True, timeout=60)
    denenen = json.loads(r.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
    assert denenen and all(str(d).lower().endswith(".exe") for d in denenen), denenen
