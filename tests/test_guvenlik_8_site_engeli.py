"""Guvenlik 8 / site engeli: kaldir_site_yardimci.ps1 adim sirasi.

Bulgu: kaldirma betigi zamanlanmis gorevi, betigin guvenli konumda olup olmadigini ve karmasi dogrulanan yardimcinin
bulunup bulunmadigini denetlemeden ONCE siliyordu. Denetim tutmayinca betik duruyor ama gorev gitmis oluyordu: hosts'taki
OPUS blogu sahipsiz kaliyor (acilis temizligi de artik calismiyor), ustelik guvenilmeyen bir kopya bile gorevi
silebiliyordu. Dogru sira: yalniz okuyan denetimler -> gorev (devre disi, durdur, sil) -> hosts (+DNS onbellegi
yardimcida) -> DoH ilkeleri -> HKLM kaydi -> klasor.

Testler betigi CALISTIRMAZ (gercek hosts/kayit defteri/gorev yok). Siralama metinden denetlenir; Windows'ta ek olarak
betigin ana bolumu, tum komutlari sahte islevlerle degistirilmis halde gecici klasorde calistirilir.
"""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
YARDIMCI = KOK / "eklentiler" / "site_engeli" / "yardimci"
KALDIR = YARDIMCI / "kaldir_site_yardimci.ps1"
KUR = YARDIMCI / "kur_site_yardimci.ps1"
ANA_ISARET = "# ---------------------------------------------------------------- kaldirma"


def _metin(yol):
    return yol.read_text(encoding="utf-8-sig")


def _ana_bolum():
    m = _metin(KALDIR)
    return m[m.index(ANA_ISARET):]


def _islev(metin, ad):
    """'function ad' govdesi (bir sonraki 'function ' ya da ana bolume kadar)."""
    bas = metin.index(f"function {ad}")
    son = len(metin)
    for isaret in ("\nfunction ", "\n" + ANA_ISARET):
        k = metin.find(isaret, bas + 1)
        if k != -1:
            son = min(son, k)
    return metin[bas:son]


# Ana bolumde beklenen sira (her biri ilk gectigi yer)
SIRA = [
    "Test-Yonetici",
    "Test-GuvenliKonum",
    "Get-DogrulanmisYardimci",
    "Get-ScheduledTask",
    "Disable-ScheduledTask",
    "Stop-ScheduledTask",
    "Unregister-ScheduledTask",
    "Clear-HostsBlogu",
    "Restore-Doh",
    "Remove-Item -LiteralPath $KAYIT_ANAHTARI",
    "Remove-YardimciKlasoru",
]
DEGISTIRENLER = ("Disable-ScheduledTask", "Stop-ScheduledTask", "Unregister-ScheduledTask", "Clear-HostsBlogu",
                 "Restore-Doh", "Remove-Item", "Remove-YardimciKlasoru", "Set-", "New-Item", "WriteAllBytes")


def test_ana_bolum_dogru_sirada():
    ana = _ana_bolum()
    konumlar = []
    for adim in SIRA:
        assert adim in ana, f"adim yok: {adim}"
        konumlar.append(ana.index(adim))
    assert konumlar == sorted(konumlar), [a for _, a in sorted(zip(konumlar, SIRA))]


def test_denetimlerden_once_hicbir_sey_degismez():
    """Guvenli konum ve dogrulanmis yardimci denetimi bitmeden degistiren tek komut yok."""
    ana = _ana_bolum()
    denetim_sonu = ana.index("Get-DogrulanmisYardimci") + len("Get-DogrulanmisYardimci")
    once = ana[:denetim_sonu]
    for d in DEGISTIRENLER:
        assert d not in once, f"denetimden once degisiklik: {d}"


def test_dogrulanmis_yardimci_yalniz_okur_ve_karma_denetler():
    m = _metin(KALDIR)
    govde = _islev(m, "Get-DogrulanmisYardimci")
    assert "-ceq $KARMA_YARDIMCI" in govde and "ReadAllBytes" in govde
    for d in ("WriteAllBytes", "Delete(", "Remove-", "Unregister", "Stop-ScheduledTask", "New-YoneticiOzelKlasor",
              "& $ps", "Set-"):
        assert d not in govde, d
    # Bulunamazsa durur (bos baytla devam etmez)
    assert "Stop-Kaldirma" in govde


def test_hosts_temizligi_dogrulanmis_baytlari_kullanir_diskten_yeniden_okumaz():
    m = _metin(KALDIR)
    govde = _islev(m, "Clear-HostsBlogu")
    assert "[byte[]]$Bayt" in govde
    assert "ReadAllBytes" not in govde
    assert "Get-Sha256 $Bayt" in govde and "$KARMA_YARDIMCI" in govde
    assert "New-YoneticiOzelKlasor" in govde and "-YalnizTemizle" in govde
    assert "Clear-HostsBlogu $YardimciBayt" in _ana_bolum()


def test_gorev_hosts_tan_once_durur_ve_once_devre_disi_kalir():
    """Calisan yardimci bloğu geri yazamasin; yeniden baslatma ayari (RestartCount) yeni ornek acamasin."""
    ana = _ana_bolum()
    assert ana.index("Disable-ScheduledTask") < ana.index("Stop-ScheduledTask") < ana.index("Unregister-ScheduledTask")
    assert ana.index("Unregister-ScheduledTask") < ana.index("Clear-HostsBlogu")


def test_hosts_temizlenemezse_doh_kayit_ve_klasor_dokunulmaz():
    """Clear-HostsBlogu basarisizliginda Stop-Kaldirma (exit 1) ile durulur; sonraki adimlar ondan sonra gelir."""
    m = _metin(KALDIR)
    govde = _islev(m, "Clear-HostsBlogu")
    assert govde.count("Stop-Kaldirma") >= 3
    assert "exit 1" in _islev(m, "Stop-Kaldirma")
    ana = _ana_bolum()
    assert ana.index("Clear-HostsBlogu") < ana.index("Restore-Doh") < ana.index("Remove-YardimciKlasoru")


def test_doh_yedegi_klasor_silinmeden_once_okunur():
    """doh_onceki.json klasorde: DoH geri yukleme ve HKLM yedegi silinmeden once, klasor en son silinir."""
    ana = _ana_bolum()
    assert ana.index("Restore-Doh") < ana.index("Remove-Item -LiteralPath $KAYIT_ANAHTARI")
    assert ana.index("Remove-Item -LiteralPath $KAYIT_ANAHTARI") < ana.index("Remove-YardimciKlasoru")


def test_belge_sirayi_anlatir():
    bas = _metin(KALDIR)[:_metin(KALDIR).index("#>")]
    assert "0. Hiçbir şey değiştirilmeden ÖNCE" in bas
    assert "devre dışı" in bas


def test_kur_icindeki_karmalar_guncel():
    """Windows disinda da: kaldir degisti, kur'daki beklenen karma da guncel olmali (yoksa kurulum durur)."""
    def karma(ad):
        return hashlib.sha256((YARDIMCI / ad).read_bytes()).hexdigest()
    kur = _metin(KUR)
    assert f"'kaldir_site_yardimci.ps1' = '{karma('kaldir_site_yardimci.ps1')}'" in kur
    assert f"'opus_site_yardimci.ps1'   = '{karma('opus_site_yardimci.ps1')}'" in kur
    assert f"$KARMA_YARDIMCI = '{karma('opus_site_yardimci.ps1')}'" in _metin(KALDIR)


# ---------------------------------------------------------------- Windows: ana bolumun sahte komutlarla calismasi

PS = shutil.which("powershell.exe") or (Path(os.environ.get("SystemRoot", r"C:\Windows"))
                                       / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
windows = pytest.mark.skipif(os.name != "nt" or not Path(PS).exists(), reason="Windows PowerShell 5.1 gerekli")

# Islevler cmdlet'lerden once gelir: ana bolumdeki TUM dis etkili komutlar asagidaki sahtelere gider.
SAHTELER = r"""
$GOREV_ADI = 'OpusSiteEngel'
$KAYIT_ANAHTARI = 'HKLM:\SOFTWARE\OpusSiteEngel_TEST_YOK'
$Klasor = 'Z:\yok\OpusSiteEngel'
function Adim([string]$m) { [Console]::Out.WriteLine("ADIM $m") }
function Write-Adim([string]$m) { }
function Stop-Kaldirma([string]$m) { Adim 'DUR'; exit 1 }
function Test-Yonetici { Adim 'yonetici'; return $true }
function Test-GuvenliKonum { Adim 'konum'; return [bool]$env:T_KONUM }
function Test-DarKlasor { return $false }
function Get-GuvenliKonumOnerisi { return 'oneri' }
function Get-DogrulanmisYardimci { Adim 'yardimci'; if (-not $env:T_YARDIMCI) { Stop-Kaldirma 'yok' }; return , [byte[]]@(1) }
function Get-ScheduledTask { return 'gorev' }
function Disable-ScheduledTask { Adim 'gorev-devredisi' }
function Stop-ScheduledTask { Adim 'gorev-durdur' }
function Unregister-ScheduledTask { Adim 'gorev-sil' }
function Clear-HostsBlogu { Adim 'hosts'; if (-not $env:T_HOSTS) { Stop-Kaldirma 'hosts' } }
function Restore-Doh { Adim 'doh' }
function Test-Path { return $true }
function Remove-Item { Adim 'kayit-sil' }
function Remove-YardimciKlasoru { Adim 'klasor-sil' }
"""


def _calistir(tmp_path, **ortam):
    betik = tmp_path / "kaldir_sahte.ps1"
    betik.write_text(SAHTELER + _ana_bolum(), encoding="utf-8-sig")
    env = {k: v for k, v in os.environ.items() if not k.startswith("T_")}
    env.update({k: "1" for k, v in ortam.items() if v})
    p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(betik)],
                       capture_output=True, timeout=120, env=env, cwd=str(tmp_path))
    cikti = p.stdout.decode("utf-8", "replace")
    return p.returncode, re.findall(r"^ADIM (\S+)", cikti, re.M)


@windows
def test_win_guvensiz_konumda_gorev_silinmez(tmp_path):
    kod, adimlar = _calistir(tmp_path, T_KONUM=False, T_YARDIMCI=True, T_HOSTS=True)
    assert kod == 1
    assert adimlar == ["yonetici", "konum", "DUR"]


@windows
def test_win_dogrulanmis_yardimci_yoksa_gorev_silinmez(tmp_path):
    kod, adimlar = _calistir(tmp_path, T_KONUM=True, T_YARDIMCI=False, T_HOSTS=True)
    assert kod == 1
    assert adimlar == ["yonetici", "konum", "yardimci", "DUR"]


@windows
def test_win_hosts_temizlenemezse_sonrasi_dokunulmaz(tmp_path):
    kod, adimlar = _calistir(tmp_path, T_KONUM=True, T_YARDIMCI=True, T_HOSTS=False)
    assert kod == 1
    assert adimlar == ["yonetici", "konum", "yardimci", "gorev-devredisi", "gorev-durdur", "gorev-sil", "hosts", "DUR"]


@windows
def test_win_basarili_kaldirma_sirasi(tmp_path):
    kod, adimlar = _calistir(tmp_path, T_KONUM=True, T_YARDIMCI=True, T_HOSTS=True)
    assert kod == 0
    assert adimlar == ["yonetici", "konum", "yardimci", "gorev-devredisi", "gorev-durdur", "gorev-sil", "hosts",
                       "doh", "kayit-sil", "klasor-sil"]
