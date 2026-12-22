#Requires -Version 5.1
<#
Carbon site engeli yardımcısını kurar (YÖNETİCİ olarak, bir kez çalıştırılır).

Yaptıkları:
  1. C:\ProgramData\OpusSiteEngel\ ve istek\ klasörlerini izinleriyle TEK ADIMDA oluşturur
     ([IO.Directory]::CreateDirectory(yol, DirectorySecurity)). İzinler: SYSTEM + Administrators tam denetim,
     seçilen kullanıcı yalnız okur; istek\ içine yalnız o kullanıcı dosya yazabilir (alt klasör açamaz).
     Klasör zaten varsa yalnız bu kurulumun bıraktığı dar izinlerle duruyorsa kullanılır; değilse kurulum durur.
     İzinlerden sonra içerik taranır: bağlantı (junction/symlink) ya da SYSTEM/Administrators'a ait olmayan öğe
     (istek\ içindeki kullanıcı dosyaları hariç) varsa kurulum durur.
  2. opus_site_yardimci.ps1 ve kaldir_site_yardimci.ps1 dosyalarının karmasını (SHA-256) bu betikteki değerlerle
     karşılaştırır, hedefi siler, izinleriyle yeni oluşturup yazar ve yazılan karmayı yeniden doğrular.
  3. anahtar.txt (rastgele 32 bayt, hex) üretir: SYSTEM/Administrators + o kullanıcı okur.
  4. "OpusSiteEngel" zamanlanmış görevini SYSTEM olarak, açılışta başlayacak şekilde kaydeder ve başlatır
     (tek örnek: MultipleInstances=IgnoreNew).
  5. -DohKapat verilirse (ayrı adım): Chrome/Edge DnsOverHttpsMode=off, Firefox DNSOverHTTPS (Enabled=0, Locked=1)
     ilkelerini yazar; önceki değerler HKLM\SOFTWARE\OpusSiteEngel (DohOnceki) ve doh_onceki.json'a kaydedilir
     (kaldırırken geri yüklenir).

Kullanım (yönetici PowerShell):
  powershell -NoProfile -ExecutionPolicy Bypass -File kur_site_yardimci.ps1 [-Kullanici BILGISAYAR\ad] [-DohKapat]
-Kullanici verilmezse konsolda oturum açmış kullanıcı kullanılır.
#>
[CmdletBinding()]
param(
    [string]$Kullanici = '',
    [switch]$DohKapat
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

# Kaynak dosyalarin beklenen SHA-256 karmalari (betikler degisince guncellenir; test denetler)
$BEKLENEN_KARMA = @{
    'opus_site_yardimci.ps1'   = '5076c7f7a2569414dd5eefc6bf665af7490a5f0b82e338a125795f1b5025fa91'
    'kaldir_site_yardimci.ps1' = 'dae93c226366228e1b2c0db275fc2c129e9e9b540a56982b2945f33fb8b3a3ac'
}

$GOREV_ADI = 'OpusSiteEngel'
$KAYIT_ANAHTARI = 'HKLM:\SOFTWARE\OpusSiteEngel'
$SistemKlasoru = [Environment]::GetFolderPath('System')
$kok = $env:ProgramData
if (-not $kok) { $kok = 'C:\ProgramData' }
$Klasor = Join-Path $kok 'OpusSiteEngel'
$IstekKlasoru = Join-Path $Klasor 'istek'
$Kaynak = $PSScriptRoot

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

$DOH_AYARLARI = @(
    @{ Yol = 'HKLM:\SOFTWARE\Policies\Google\Chrome'; Ad = 'DnsOverHttpsMode'; Deger = 'off'; Tur = 'String' },
    @{ Yol = 'HKLM:\SOFTWARE\Policies\Microsoft\Edge'; Ad = 'DnsOverHttpsMode'; Deger = 'off'; Tur = 'String' },
    @{ Yol = 'HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS'; Ad = 'Enabled'; Deger = 0; Tur = 'DWord' },
    @{ Yol = 'HKLM:\SOFTWARE\Policies\Mozilla\Firefox\DNSOverHTTPS'; Ad = 'Locked'; Deger = 1; Tur = 'DWord' }
)

function Write-Adim([string]$Mesaj) { Write-Host "[Carbon site engeli] $Mesaj" }

function Stop-Kurulum([string]$Mesaj) {
    Write-Host "[Carbon site engeli] Kurulum tamamlanamadı: $Mesaj" -ForegroundColor Yellow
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

function New-Kural($Sid, [Security.AccessControl.FileSystemRights]$Haklar,
                   [Security.AccessControl.InheritanceFlags]$Miras = 'None',
                   [Security.AccessControl.PropagationFlags]$Yayilim = 'None') {
    return New-Object Security.AccessControl.FileSystemAccessRule($Sid, $Haklar, $Miras, $Yayilim, 'Allow')
}

function New-Guvenlik([bool]$KlasorMu, [object[]]$EkKurallar) {
    # Miras kesik; sahip Administrators; SYSTEM + Administrators tam denetim + verilen ek kurallar
    if ($KlasorMu) {
        $g = New-Object Security.AccessControl.DirectorySecurity
        $miras = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    } else {
        $g = New-Object Security.AccessControl.FileSecurity
        $miras = [Security.AccessControl.InheritanceFlags]'None'
    }
    $g.SetOwner($ADMINS_SID)
    $g.SetAccessRuleProtection($true, $false)
    foreach ($sid in @($SYSTEM_SID, $ADMINS_SID)) { $g.AddAccessRule((New-Kural $sid 'FullControl' $miras)) }
    foreach ($k in $EkKurallar) { $g.AddAccessRule($k) }
    return $g
}

function Test-YonetimHesabi($Sid) {
    return ($Sid -eq $SYSTEM_SID) -or ($Sid -eq $ADMINS_SID)
}

function Get-KuralImzalari($Guvenlik) {
    # Karsilastirma icin kurallarin sirasiz, metin hali
    $liste = foreach ($r in $Guvenlik.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        '{0}|{1}|{2}|{3}|{4}|{5}' -f $r.IdentityReference.Value, [int]$r.FileSystemRights, [int]$r.InheritanceFlags,
            [int]$r.PropagationFlags, $r.AccessControlType, $r.IsInherited
    }
    return (@($liste) | Sort-Object) -join ';'
}

function Test-DarKlasor([string]$Yol) {
    # Bu kurulumun biraktigi gibi mi: baglanti degil, sahibi yonetim, miras kesik, yonetim disinda yazma hakki yok
    $di = New-Object IO.DirectoryInfo $Yol
    if ($di.Attributes -band [IO.FileAttributes]::ReparsePoint) { return $false }
    $acl = [IO.Directory]::GetAccessControl($Yol)
    if (-not (Test-YonetimHesabi $acl.GetOwner([Security.Principal.SecurityIdentifier]))) { return $false }
    if (-not $acl.AreAccessRulesProtected) { return $false }
    foreach ($r in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if (Test-YonetimHesabi $r.IdentityReference) { continue }
        if ($r.AccessControlType -eq 'Allow' -and (([long]$r.FileSystemRights -band $YAZMA_MASKESI) -ne 0)) { return $false }
    }
    return $true
}

function Initialize-AnaKlasor($Guvenlik) {
    if (-not [IO.Directory]::Exists($Klasor)) {
        [void][IO.Directory]::CreateDirectory($Klasor, $Guvenlik)        # izinleriyle tek adimda
    }
    # Yeni de olsa denetlenir: arada baskasi olusturmus olabilir (CreateDirectory var olani sessizce dondurur)
    if (-not (Test-DarKlasor $Klasor)) {
        Stop-Kurulum ("$Klasor bu kurulumun bıraktığı izinlerle durmuyor (başka biri oluşturmuş ya da değiştirmiş " +
            "olabilir). Önce kaldir_site_yardimci.ps1'i çalıştır ya da klasörü silip yeniden dene.")
    }
    # Klasor zaten dar (kullanici yazamaz, baglantiya ceviremez): yeniden uygulamak bosluk acmaz
    [IO.Directory]::SetAccessControl($Klasor, $Guvenlik)
}

function Initialize-IstekKlasoru($Guvenlik) {
    $yeni = $false
    if (-not [IO.Directory]::Exists($IstekKlasoru)) {
        # Ana klasor dar oldugundan arada baskasi istek\ olusturamaz: bu klasor bizim
        [void][IO.Directory]::CreateDirectory($IstekKlasoru, $Guvenlik)
        $yeni = $true
    }
    $di = New-Object IO.DirectoryInfo $IstekKlasoru
    if ($di.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        Stop-Kurulum "$IstekKlasoru bir bağlantı. Önce kaldir_site_yardimci.ps1'i çalıştır."
    }
    $acl = [IO.Directory]::GetAccessControl($IstekKlasoru)
    if (-not (Test-YonetimHesabi $acl.GetOwner([Security.Principal.SecurityIdentifier]))) {
        Stop-Kurulum "$IstekKlasoru başka bir hesaba ait. Önce kaldir_site_yardimci.ps1'i çalıştır."
    }
    # Kullanicinin yazabildigi bu klasore YOL uzerinden ACL uygulanmaz (yarista baglantiya donusebilir):
    # izinler zaten beklenen gibi olmali; degilse (or. baska kullanici) once kaldirma.
    if (-not $yeni -and (-not $acl.AreAccessRulesProtected -or
            (Get-KuralImzalari $acl) -cne (Get-KuralImzalari $Guvenlik))) {
        Stop-Kurulum "$IstekKlasoru izinleri beklenenden farklı (başka bir kullanıcı için kurulmuş olabilir). Önce kaldir_site_yardimci.ps1'i çalıştır."
    }
}

function Test-Icerik {
    # Baglantilari IZLEMEDEN tarar. Klasor disinda yonetim disi sahip/baglanti -> dur. istek\ icinde yalniz duz dosya.
    $yigin = New-Object 'System.Collections.Generic.Stack[string]'
    $yigin.Push($Klasor)
    while ($yigin.Count -gt 0) {
        $d = $yigin.Pop()
        $istekIci = ($d -eq $IstekKlasoru)
        foreach ($o in (New-Object IO.DirectoryInfo $d).GetFileSystemInfos()) {
            if ($o.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                Stop-Kurulum "$($o.FullName) bir bağlantı (junction/symlink). Önce kaldir_site_yardimci.ps1'i çalıştır."
            }
            $klasorMu = [bool]($o.Attributes -band [IO.FileAttributes]::Directory)
            if ($istekIci) {
                if ($klasorMu) { Stop-Kurulum "$($o.FullName): istek\ içinde klasör olamaz. Önce kaldir_site_yardimci.ps1'i çalıştır." }
                continue
            }
            if ($klasorMu) { $sahip = [IO.Directory]::GetAccessControl($o.FullName, 'Owner') }
            else { $sahip = [IO.File]::GetAccessControl($o.FullName, 'Owner') }
            if (-not (Test-YonetimHesabi $sahip.GetOwner([Security.Principal.SecurityIdentifier]))) {
                Stop-Kurulum "$($o.FullName) başka bir hesaba ait. Önce kaldir_site_yardimci.ps1'i çalıştır."
            }
            if ($klasorMu) { $yigin.Push($o.FullName) }
        }
    }
}

function Write-KorumaliDosya([string]$Yol, [byte[]]$Bayt, $Guvenlik) {
    # Hedef silinir, izinleriyle YENI olusturulur (acik tanitici devralinamaz), yazilan karma dogrulanir
    if ([IO.File]::Exists($Yol)) { [IO.File]::Delete($Yol) }
    $fs = New-Object IO.FileStream($Yol, [IO.FileMode]::CreateNew, [Security.AccessControl.FileSystemRights]::Write,
        [IO.FileShare]::None, 4096, [IO.FileOptions]::WriteThrough, $Guvenlik)
    try { $fs.Write($Bayt, 0, $Bayt.Length) } finally { $fs.Dispose() }
    if ((Get-Sha256 ([IO.File]::ReadAllBytes($Yol))) -cne (Get-Sha256 $Bayt)) {
        Stop-Kurulum "$Yol yazıldıktan sonra karması tutmadı."
    }
}

function Get-YeniAnahtar {
    $bayt = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bayt) } finally { $rng.Dispose() }
    return (-join ($bayt | ForEach-Object { $_.ToString('x2') }))
}

function Get-EksikAnahtarlar([string]$Yol) {
    # Yol zincirinde henuz olmayan kayit defteri anahtarlari (ustten alta)
    $eksik = @()
    $p = $Yol
    while ($p -and -not (Test-Path -LiteralPath $p)) {
        $eksik = @($p) + $eksik
        $p = Split-Path -Path $p -Parent
    }
    return , $eksik
}

function Get-DohOnceki {
    # Onceki DoH degerleri: once HKLM isareti, sonra eski kurulumun dosyasi; ikisi de yoksa simdi okunur
    if (Test-Path -LiteralPath $KAYIT_ANAHTARI) {
        $k = Get-Item -LiteralPath $KAYIT_ANAHTARI
        if ($k.GetValueNames() -contains 'DohOnceki') { return [string]$k.GetValue('DohOnceki') }
    }
    $dosya = Join-Path $Klasor 'doh_onceki.json'
    if (Test-Path -LiteralPath $dosya) { return [IO.File]::ReadAllText($dosya) }
    $kayit = @()
    $olusturulan = @()
    foreach ($a in $DOH_AYARLARI) {
        foreach ($e in (Get-EksikAnahtarlar $a.Yol)) { if ($olusturulan -notcontains $e) { $olusturulan += $e } }
        $girdi = [ordered]@{ yol = $a.Yol; ad = $a.Ad; vardi = $false; deger = $null; tur = $null }
        if (Test-Path -LiteralPath $a.Yol) {
            $k = Get-Item -LiteralPath $a.Yol
            if ($k.GetValueNames() -contains $a.Ad) {
                $girdi.vardi = $true
                $girdi.tur = $k.GetValueKind($a.Ad).ToString()
                $girdi.deger = $k.GetValue($a.Ad, $null, 'DoNotExpandEnvironmentNames')
            }
        }
        $kayit += [pscustomobject]$girdi
    }
    return (ConvertTo-Json -InputObject ([ordered]@{ surum = 1; degerler = $kayit; olusturulan_anahtarlar = $olusturulan }) -Depth 5)
}

function Set-DohKapali {
    $metin = Get-DohOnceki
    # Yedek iki yerde: HKLM isareti (klasor silinse de kaldirma geri alabilsin) + klasordeki dosya
    if (-not (Test-Path -LiteralPath $KAYIT_ANAHTARI)) { New-Item -Path $KAYIT_ANAHTARI -Force | Out-Null }
    New-ItemProperty -LiteralPath $KAYIT_ANAHTARI -Name 'DohOnceki' -Value $metin -PropertyType String -Force | Out-Null
    New-ItemProperty -LiteralPath $KAYIT_ANAHTARI -Name 'DohUygulandi' -Value 1 -PropertyType DWord -Force | Out-Null
    $dosya = Join-Path $Klasor 'doh_onceki.json'
    Write-KorumaliDosya $dosya ((New-Object Text.UTF8Encoding($false)).GetBytes($metin)) $DosyaGuvenligi
    foreach ($a in $DOH_AYARLARI) {
        if (-not (Test-Path -LiteralPath $a.Yol)) { New-Item -Path $a.Yol -Force | Out-Null }
        New-ItemProperty -LiteralPath $a.Yol -Name $a.Ad -Value $a.Deger -PropertyType $a.Tur -Force | Out-Null
    }
    Write-Adim 'Chrome, Edge ve Firefox için güvenli DNS (DoH) ilkesi kapatıldı. Tarayıcıları yeniden başlatman gerekebilir.'
}

# ---------------------------------------------------------------- kurulum

if (-not (Test-Yonetici)) {
    Stop-Kurulum 'Bu kurulum yönetici izni ister. PowerShell''i "Yönetici olarak çalıştır" ile açıp yeniden dene.'
}

# Bulgu 4: kur ve kaynaklar yalniz yoneticinin yazabildigi bir konumdan calismali (OneDrive/masaustu degil)
$kaynakDosyalari = @($PSCommandPath, (Join-Path $Kaynak 'opus_site_yardimci.ps1'), (Join-Path $Kaynak 'kaldir_site_yardimci.ps1'))
if (-not (Test-GuvenliKonum $Kaynak $kaynakDosyalari)) { Stop-Kurulum (Get-GuvenliKonumOnerisi $Kaynak) }

# Kaynaklar bir kez belleğe okunur ve karmalari dogrulanir; kopyalanan bu baytlardir
$KaynakBayt = @{}
foreach ($dosya in @('opus_site_yardimci.ps1', 'kaldir_site_yardimci.ps1')) {
    $yol = Join-Path $Kaynak $dosya
    if (-not (Test-Path -LiteralPath $yol)) { Stop-Kurulum "$dosya bulunamadı ($Kaynak)." }
    $bayt = [IO.File]::ReadAllBytes($yol)
    if ((Get-Sha256 $bayt) -cne $BEKLENEN_KARMA[$dosya]) {
        Stop-Kurulum "$dosya beklenen sürüm değil (karma tutmadı). Dosyaları yeniden indirip/kopyalayıp dene."
    }
    $KaynakBayt[$dosya] = $bayt
}

if (-not $Kullanici) {
    $Kullanici = [string](Get-CimInstance -ClassName Win32_ComputerSystem).UserName
}
if (-not $Kullanici) { Stop-Kurulum 'Oturum açmış kullanıcı bulunamadı; -Kullanici BILGISAYAR\ad ile belirt.' }
try {
    $KullaniciSid = (New-Object Security.Principal.NTAccount $Kullanici).Translate([Security.Principal.SecurityIdentifier])
} catch {
    Stop-Kurulum "Kullanıcı bulunamadı: $Kullanici"
}
Write-Adim "Kullanıcı: $Kullanici ($KullaniciSid)"

$okuma = [Security.AccessControl.FileSystemRights]'ReadAndExecute, Synchronize'
$KlasorGuvenligi = New-Guvenlik $true @(New-Kural $KullaniciSid $okuma 'ContainerInherit, ObjectInherit')
# istek\: kullanici bu klasore dosya olusturur (alt klasor/baglanti acamaz), kendi dosyalarini degistirip silebilir
$IstekGuvenligi = New-Guvenlik $true @(
    (New-Kural $KullaniciSid ([Security.AccessControl.FileSystemRights]'ReadAndExecute, CreateFiles, Synchronize')),
    (New-Kural $KullaniciSid ([Security.AccessControl.FileSystemRights]'Modify, Synchronize') 'ObjectInherit' 'InheritOnly')
)
$DosyaGuvenligi = New-Guvenlik $false @(New-Kural $KullaniciSid $okuma)
$AnahtarGuvenligi = New-Guvenlik $false @(New-Kural $KullaniciSid ([Security.AccessControl.FileSystemRights]'Read, Synchronize'))

# Calisan gorevi durdur (betik guncellenecek)
$gorev = Get-ScheduledTask -TaskName $GOREV_ADI -ErrorAction SilentlyContinue
if ($gorev) { Stop-ScheduledTask -TaskName $GOREV_ADI -ErrorAction SilentlyContinue }

Initialize-AnaKlasor $KlasorGuvenligi
Initialize-IstekKlasoru $IstekGuvenligi
Test-Icerik

foreach ($dosya in @('opus_site_yardimci.ps1', 'kaldir_site_yardimci.ps1')) {
    Write-KorumaliDosya (Join-Path $Klasor $dosya) $KaynakBayt[$dosya] $DosyaGuvenligi
}
Write-KorumaliDosya (Join-Path $Klasor 'anahtar.txt') ([Text.Encoding]::ASCII.GetBytes((Get-YeniAnahtar))) $AnahtarGuvenligi
Write-Adim 'Klasör, izinler ve anahtar hazır.'

$ps = Join-Path $SistemKlasoru 'WindowsPowerShell\v1.0\powershell.exe'
$betik = Join-Path $Klasor 'opus_site_yardimci.ps1'
$eylem = New-ScheduledTaskAction -Execute $ps `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$betik`""
$tetik = New-ScheduledTaskTrigger -AtStartup
$sorumlu = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$ayar = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $GOREV_ADI -Action $eylem -Trigger $tetik -Principal $sorumlu -Settings $ayar `
    -Description 'Carbon site engeli yardımcısı: ders oturumunda hosts dosyasındaki OPUS blogunu yönetir.' `
    -Force | Out-Null
Start-ScheduledTask -TaskName $GOREV_ADI
Write-Adim "Zamanlanmış görev '$GOREV_ADI' kaydedildi ve başlatıldı."

if ($DohKapat) {
    Set-DohKapali
} else {
    Write-Adim 'Not: Tarayıcıların güvenli DNS (DoH) ayarı açıksa engel atlanabilir. Kapatmak için kurulumu -DohKapat ile yeniden çalıştır.'
}
Write-Adim 'Kurulum tamamlandı. Kaldırmak için: kaldir_site_yardimci.ps1 (yönetici olarak).'
exit 0
