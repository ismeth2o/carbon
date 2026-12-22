#Requires -Version 5.1
<#
Carbon site engeli yardımcısını kaldırır (YÖNETİCİ olarak).

Sırasıyla:
  0. Hiçbir şey değiştirilmeden ÖNCE tüm denetimler: yönetici izni, betiğin güvenli konumda olması ve karması
     doğrulanan yardımcının (kurulu kopya ya da yandaki kopya) belleğe okunması. Biri tutmazsa betik HİÇBİR şeyi
     değiştirmeden durur (görev yerinde kalır, açılış temizliği sürer; blok sahipsiz kalmaz).
  1. "OpusSiteEngel" görevi varsa önce devre dışı bırakılır (yeniden başlatma/tetik yeni örnek açamasın), sonra
     durdurulur, en son silinir. Görev hosts'tan ÖNCE durur; yoksa çalışan yardımcı bloğu geri yazabilirdi.
  2. hosts dosyasındaki OPUS bloğu HER DURUMDA kaldırılır (görev ya da klasör olmasa da): 0. adımda okunan,
     karması doğrulanmış yardımcı baytları yönetici-özel geçici klasöre yazılıp -YalnizTemizle ile çalıştırılır
     (DNS önbelleği yardımcı içinde temizlenir). Blok dışı bayt bayt korunur.
  3. -DohKapat ile yazılmış tarayıcı ilkeleri önceki değerlerine döner: yedek HKLM\SOFTWARE\OpusSiteEngel
     (DohOnceki), yoksa doh_onceki.json. Klasör silinmiş olsa da HKLM yedeğiyle geri alınır.
  4. C:\ProgramData\OpusSiteEngel\ silinir (bağlantıların hedefine inilmez).
hosts temizlenemezse klasör SİLİNMEZ (blok sahipsiz kalmasın); sorun giderilince yeniden çalıştırılabilir.

Kullanım (yönetici PowerShell):
  powershell -NoProfile -ExecutionPolicy Bypass -File kaldir_site_yardimci.ps1
#>
[CmdletBinding()]
param()

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

# Kurulu kopya yoksa kullanilan yandaki opus_site_yardimci.ps1'in beklenen SHA-256 karmasi (test denetler)
$KARMA_YARDIMCI = '5076c7f7a2569414dd5eefc6bf665af7490a5f0b82e338a125795f1b5025fa91'

$GOREV_ADI = 'OpusSiteEngel'
$KAYIT_ANAHTARI = 'HKLM:\SOFTWARE\OpusSiteEngel'
$SistemKlasoru = [Environment]::GetFolderPath('System')
$kok = $env:ProgramData
if (-not $kok) { $kok = 'C:\ProgramData' }
$Klasor = Join-Path $kok 'OpusSiteEngel'
$SYSTEM_SID = New-Object Security.Principal.SecurityIdentifier 'S-1-5-18'
$ADMINS_SID = New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'
$TRUSTED_INSTALLER_SID = New-Object Security.Principal.SecurityIdentifier 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'
# Yazma sayilan haklar: GENERIC_WRITE (0x40000000) ve GENERIC_ALL (0x10000000) dahil
$YAZMA_MASKESI = [long][Security.AccessControl.FileSystemRights]'WriteData, AppendData, WriteExtendedAttributes, WriteAttributes, Delete, DeleteSubdirectoriesAndFiles, ChangePermissions, TakeOwnership' -bor 0x40000000L -bor 0x10000000L
# Ust klasorde alt ogeyi silip/yeniden adlandirmaya ya da izinleri ele gecirmeye yetenler
$UST_KLASOR_MASKESI = [long][Security.AccessControl.FileSystemRights]'DeleteSubdirectoriesAndFiles, ChangePermissions, TakeOwnership' -bor 0x10000000L

function Test-GuvenilirHesap($Sid) {
    return ($Sid -eq $SYSTEM_SID) -or ($Sid -eq $ADMINS_SID) -or ($Sid -eq $TRUSTED_INSTALLER_SID)
}

function Test-YalnizYoneticiYazar([string]$Yol, [long]$Maske) {
    # Sahip guvenilir; guvenilir olmayan hicbir hesap nesnenin KENDISINE uygulanan (InheritOnly olmayan) yazma hakki tasimiyor
    if ([IO.Directory]::Exists($Yol)) { $acl = [IO.Directory]::GetAccessControl($Yol) }
    elseif ([IO.File]::Exists($Yol)) { $acl = [IO.File]::GetAccessControl($Yol) }
    else { return $false }
    if (-not (Test-GuvenilirHesap $acl.GetOwner([Security.Principal.SecurityIdentifier]))) { return $false }
    foreach ($r in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if (Test-GuvenilirHesap $r.IdentityReference) { continue }
        if ($r.AccessControlType -ne 'Allow') { continue }
        if ($r.PropagationFlags -band [Security.AccessControl.PropagationFlags]::InheritOnly) { continue }
        if (([long]$r.FileSystemRights -band $Maske) -ne 0) { return $false }
    }
    return $true
}

function Test-GuvenliKonum([string]$Klasor, [string[]]$Dosyalar) {
    # Betigin calistigi klasor ve dosyalari yalniz yonetici yazar; ust klasorlerde de kimse onlari degistiremez
    if (-not (Test-YalnizYoneticiYazar $Klasor $YAZMA_MASKESI)) { return $false }
    foreach ($f in $Dosyalar) { if (-not (Test-YalnizYoneticiYazar $f $YAZMA_MASKESI)) { return $false } }
    $ust = [IO.Path]::GetDirectoryName($Klasor.TrimEnd('\'))
    while ($ust) {
        if (-not (Test-YalnizYoneticiYazar $ust $UST_KLASOR_MASKESI)) { return $false }
        $ust = [IO.Path]::GetDirectoryName($ust)
    }
    return $true
}

function Get-GuvenliKonumOnerisi([string]$Kaynak) {
    $hedef = 'C:\Program Files\OpusSiteEngel Kurulum'
    return ("Betikler senin de değiştirebildiğin bir klasörde ($Kaynak). Güvenlik için önce yalnız yöneticinin " +
        "yazabildiği bir klasöre kopyala ve oradan çalıştır. Bu yönetici PowerShell penceresinde:`n" +
        "  New-Item -ItemType Directory -Force '$hedef'`n" +
        "  Copy-Item -LiteralPath (Join-Path '$Kaynak' 'kur_site_yardimci.ps1'), (Join-Path '$Kaynak' 'opus_site_yardimci.ps1'), (Join-Path '$Kaynak' 'kaldir_site_yardimci.ps1') -Destination '$hedef'`n" +
        "  powershell -NoProfile -ExecutionPolicy Bypass -File '$hedef\<betik adı>.ps1'")
}
$IZINLI_DOH_YOLLARI = @('HKLM:\SOFTWARE\Policies\Google\Chrome', 'HKLM:\SOFTWARE\Policies\Microsoft\Edge',
                        'HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS')

function Write-Adim([string]$Mesaj) { Write-Host "[Carbon site engeli] $Mesaj" }

function Stop-Kaldirma([string]$Mesaj) {
    Write-Host "[Carbon site engeli] Kaldırma tamamlanamadı: $Mesaj" -ForegroundColor Yellow
    exit 1
}

function Test-Yonetici {
    $kimlik = [Security.Principal.WindowsIdentity]::GetCurrent()
    $asil = New-Object Security.Principal.WindowsPrincipal $kimlik
    return $asil.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-Sha256([byte[]]$Bayt) {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return (-join ($sha.ComputeHash($Bayt) | ForEach-Object { $_.ToString('x2') })) } finally { $sha.Dispose() }
}

function Get-Ozellik($Nesne, [string]$Ad) {
    if ($null -eq $Nesne) { return $null }
    $p = $Nesne.PSObject.Properties[$Ad]
    if ($null -eq $p) { return $null }
    return , $p.Value
}

function Test-DarKlasor([string]$Yol) {
    # Yalniz yonetimin yazabildigi, baglanti olmayan klasor mu (kurulu yardimciya guvenmek icin)
    $di = New-Object IO.DirectoryInfo $Yol
    if (-not $di.Exists -or ($di.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    $acl = [IO.Directory]::GetAccessControl($Yol)
    $sahip = $acl.GetOwner([Security.Principal.SecurityIdentifier])
    if ($sahip -ne $SYSTEM_SID -and $sahip -ne $ADMINS_SID) { return $false }
    if (-not $acl.AreAccessRulesProtected) { return $false }
    foreach ($r in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if ($r.IdentityReference -eq $SYSTEM_SID -or $r.IdentityReference -eq $ADMINS_SID) { continue }
        if ($r.AccessControlType -eq 'Allow' -and (([long]$r.FileSystemRights -band $YAZMA_MASKESI) -ne 0)) { return $false }
    }
    return $true
}

function New-YoneticiOzelKlasor {
    # Kullanicinin yazamadigi, tek kullanimlik gecici klasor (izinleriyle tek adimda)
    $g = New-Object Security.AccessControl.DirectorySecurity
    $g.SetOwner($ADMINS_SID)
    $g.SetAccessRuleProtection($true, $false)
    foreach ($sid in @($SYSTEM_SID, $ADMINS_SID)) {
        $g.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($sid, 'FullControl',
            'ContainerInherit, ObjectInherit', 'None', 'Allow')))
    }
    $yol = Join-Path $kok ('OpusSiteEngel_kaldir_' + [guid]::NewGuid().ToString('N'))
    if ([IO.Directory]::Exists($yol)) { Stop-Kaldirma 'Geçici klasör adı çakıştı; yeniden dene.' }
    [void][IO.Directory]::CreateDirectory($yol, $g)
    if (-not (Test-DarKlasor $yol)) { Stop-Kaldirma 'Geçici klasör güvenli oluşturulamadı.' }
    return $yol
}

function Clear-HostsBlogu([byte[]]$Bayt) {
    # $Bayt: Get-DogrulanmisYardimci'nin dondurdugu (karmasi dogrulanmis) yardimci; yonetici-ozel gecici klasore
    # yazilip oradan calistirilir. Diskteki kopya bu noktada yeniden OKUNMAZ.
    if ($null -eq $Bayt -or (Get-Sha256 $Bayt) -cne $KARMA_YARDIMCI) {
        Stop-Kaldirma 'Karması doğrulanan opus_site_yardimci.ps1 yok; hosts temizlenemedi.'
    }
    $ps = Join-Path $SistemKlasoru 'WindowsPowerShell\v1.0\powershell.exe'
    $gecici = New-YoneticiOzelKlasor
    $yardimci = Join-Path $gecici 'opus_site_yardimci.ps1'
    [IO.File]::WriteAllBytes($yardimci, $Bayt)
    $durumKlasoru = $gecici
    try {
        & $ps -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $yardimci -YalnizTemizle -Klasor $durumKlasoru
        $kod = $LASTEXITCODE
    } finally {
        if ($gecici) { [IO.Directory]::Delete($gecici, $true) }
    }
    if ($kod -ne 0) { Stop-Kaldirma 'hosts dosyasındaki OPUS bloğu kaldırılamadı. Klasör korunuyor; sonra yeniden dene.' }
    $hostsYolu = Join-Path $SistemKlasoru 'drivers\etc\hosts'
    if ((Test-Path -LiteralPath $hostsYolu) -and (Select-String -LiteralPath $hostsYolu -SimpleMatch '# OPUS-BEGIN' -Quiet)) {
        Stop-Kaldirma 'hosts dosyasında OPUS bloğu hâlâ duruyor. Klasör korunuyor; sonra yeniden dene.'
    }
    Write-Adim 'hosts dosyasındaki engel bloğu kaldırıldı.'
}

function Get-DogrulanmisYardimci {
    # Aday kopyalar: kurulu kopya (klasor darsa) ve bu betigin yanindaki kopya. Her biri bir kez okunur, karmasi
    # $KARMA_YARDIMCI ile karsilastirilir; tutan ilk kopyanin baytlari dondurulur. Hicbir sey DEGISTIRMEZ: gorev
    # silinmeden once cagrilir, bulunamazsa kaldirma hicbir adim atilmadan durur.
    $adaylar = @()
    if (Test-DarKlasor $Klasor) { $adaylar += (Join-Path $Klasor 'opus_site_yardimci.ps1') }
    $adaylar += (Join-Path $PSScriptRoot 'opus_site_yardimci.ps1')
    $bayt = $null
    foreach ($a in $adaylar) {
        if (-not [IO.File]::Exists($a)) { continue }
        $b = [IO.File]::ReadAllBytes($a)
        if ((Get-Sha256 $b) -ceq $KARMA_YARDIMCI) { $bayt = $b; break }
        Write-Adim "$a beklenen sürüm değil (karma tutmadı); kullanılmadı."
    }
    if ($null -eq $bayt) {
        Stop-Kaldirma 'Karması doğrulanan opus_site_yardimci.ps1 bulunamadı; hiçbir şey değiştirilmedi. Betikleri yeniden kopyalayıp dene.'
    }
    return , $bayt
}

function Get-DohYedegi {
    if (Test-Path -LiteralPath $KAYIT_ANAHTARI) {
        $k = Get-Item -LiteralPath $KAYIT_ANAHTARI
        if ($k.GetValueNames() -contains 'DohOnceki') { return [string]$k.GetValue('DohOnceki') }
    }
    $dosya = Join-Path $Klasor 'doh_onceki.json'
    if ((Test-DarKlasor $Klasor) -and [IO.File]::Exists($dosya)) { return [IO.File]::ReadAllText($dosya) }
    return $null
}

function Restore-Doh {
    $metin = Get-DohYedegi
    if (-not $metin) { return }
    $veri = $metin | ConvertFrom-Json
    foreach ($g in @(Get-Ozellik $veri 'degerler')) {
        if ($null -eq $g) { continue }
        $anahtar = [string](Get-Ozellik $g 'yol'); $ad = [string](Get-Ozellik $g 'ad')
        if ($IZINLI_DOH_YOLLARI -notcontains $anahtar) { continue }        # yalniz kendi yazdigimiz yerler
        if ($ad -notin @('DnsOverHttpsMode', 'Enabled', 'Locked')) { continue }
        if (Get-Ozellik $g 'vardi') {
            $tur = [string](Get-Ozellik $g 'tur'); $deger = Get-Ozellik $g 'deger'
            switch ($tur) {
                'DWord' { $deger = [int]$deger }
                'QWord' { $deger = [long]$deger }
                'Binary' { $deger = [byte[]]@($deger) }
                'MultiString' { $deger = [string[]]@($deger) }
                'ExpandString' { $deger = [string]$deger }
                default { $tur = 'String'; $deger = [string]$deger }
            }
            if (-not (Test-Path -LiteralPath $anahtar)) { New-Item -Path $anahtar -Force | Out-Null }
            New-ItemProperty -LiteralPath $anahtar -Name $ad -Value $deger -PropertyType $tur -Force | Out-Null
        } elseif (Test-Path -LiteralPath $anahtar) {
            Remove-ItemProperty -LiteralPath $anahtar -Name $ad -ErrorAction SilentlyContinue
        }
    }
    # Kurulumun olusturdugu anahtarlar bossa (alttan uste) silinir
    $olusturulan = @(Get-Ozellik $veri 'olusturulan_anahtarlar')
    [array]::Reverse($olusturulan)
    foreach ($a in $olusturulan) {
        if (-not $a) { continue }
        $a = [string]$a
        if (-not $a.StartsWith('HKLM:\SOFTWARE\Policies\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        if (-not (Test-Path -LiteralPath $a)) { continue }
        $k = Get-Item -LiteralPath $a
        if ($k.ValueCount -eq 0 -and $k.SubKeyCount -eq 0) { Remove-Item -LiteralPath $a -Force }
    }
    Write-Adim 'Tarayıcı güvenli DNS (DoH) ilkeleri önceki hâline döndürüldü.'
}

function Remove-YardimciKlasoru {
    if (-not [IO.Directory]::Exists($Klasor)) { return }
    $bilgi = New-Object IO.DirectoryInfo $Klasor
    if ($bilgi.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        [IO.Directory]::Delete($Klasor, $false)       # yalniz baglanti silinir, hedefe dokunulmaz
        return
    }
    # .NET ozyinelemeli silme baglantilarin hedefine inmez (baglantinin kendisini siler)
    try { [IO.Directory]::Delete($Klasor, $true) }
    catch { Stop-Kaldirma "Engel kaldırıldı ama $Klasor silinemedi ($($_.Exception.Message)); klasörü elle silebilirsin." }
    Write-Adim "$Klasor silindi."
}

# ---------------------------------------------------------------- kaldirma

if (-not (Test-Yonetici)) {
    Stop-Kaldirma 'Bu işlem yönetici izni ister. PowerShell''i "Yönetici olarak çalıştır" ile açıp yeniden dene.'
}

# Sira onemli: once YALNIZ OKUYAN denetimler (konum, dogrulanmis yardimci), sonra gorev, sonra hosts, DoH, kayit, klasor.
# Bulgu 4: kaldir yalniz yoneticinin yazabildigi bir konumdan calismali (kurulu kopya: C:\ProgramData\OpusSiteEngel)
if (-not (Test-GuvenliKonum $PSScriptRoot @($PSCommandPath, (Join-Path $PSScriptRoot 'opus_site_yardimci.ps1')))) {
    $kurulu = Join-Path $Klasor 'kaldir_site_yardimci.ps1'
    if ((Test-DarKlasor $Klasor) -and [IO.File]::Exists($kurulu)) {
        Stop-Kaldirma "Bu kopya güvenli bir klasörde değil ($PSScriptRoot). Kurulu kopyayı çalıştır:`n  powershell -NoProfile -ExecutionPolicy Bypass -File '$kurulu'"
    }
    Stop-Kaldirma (Get-GuvenliKonumOnerisi $PSScriptRoot)
}
$YardimciBayt = Get-DogrulanmisYardimci

$gorev = Get-ScheduledTask -TaskName $GOREV_ADI -ErrorAction SilentlyContinue
if ($gorev) {
    # Once devre disi (yeniden baslatma ayari/tetik yeni ornek acamasin), sonra durdur, en son sil
    Disable-ScheduledTask -TaskName $GOREV_ADI -ErrorAction SilentlyContinue | Out-Null
    Stop-ScheduledTask -TaskName $GOREV_ADI -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $GOREV_ADI -Confirm:$false
    Write-Adim "Zamanlanmış görev '$GOREV_ADI' silindi."
}

Clear-HostsBlogu $YardimciBayt

try { Restore-Doh } catch { Stop-Kaldirma "DoH ilkeleri geri yüklenemedi: $($_.Exception.Message)" }
if (Test-Path -LiteralPath $KAYIT_ANAHTARI) { Remove-Item -LiteralPath $KAYIT_ANAHTARI -Recurse -Force }

Remove-YardimciKlasoru
Write-Adim 'Kaldırma tamamlandı.'
exit 0
