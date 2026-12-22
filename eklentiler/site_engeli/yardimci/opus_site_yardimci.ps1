#Requires -Version 5.1
<#
Opus Sayac site engeli yardimcisi (PowerShell 5.1).

Kurulumda C:\ProgramData\OpusSiteEngel\ klasorune kopyalanir ve SYSTEM olarak "acilista" calisan zamanlanmis gorev
(OpusSiteEngel) ile baslar. Ag soketi YOK: uygulama istek\istek.json dosyasina imzali istek birakir, yardimci 2 sn'de bir
okur ve hosts dosyasinda YALNIZ "# OPUS-BEGIN" .. "# OPUS-END" blogunu degistirir.

Istek (eklentiler/site_engeli/istemci.py ile birebir):
  {"surum":1, "sira":<epoch ms>, "komut":"engelle"|"temizle", "bitis":<epoch sn>, "alanlar":[...], "imza":"<hex>"}
  imza = HMAC-SHA256(anahtar.txt, "surum|sira|komut|bitis|alan1,alan2,...")
Denetimler: imza; sira son kabul edilenden buyuk ve simdiye +-120 sn yakin; komut yalniz engelle/temizle; engelle icin
1..600 alan, her biri yeniden dogrulanir (alanlar.py ile ayni kurallar; Windows/guvenlik soneklerinin ve paylasilan
altyapinin alt alanlari dahil reddi, yalniz izin listesi istisna),
simdi < bitis <= simdi + 900 sn. IP sabit 0.0.0.0 ve ::. Herhangi bir denetim tutmazsa istegin tamami reddedilir.

Sureli izin: her alanin kendi bitisi vardir; bitisi gecen alan bloktan cikar, hepsi gecince blok kalkar.
Engel yalniz BUYUR, istekle kisalmaz: anahtar.txt'yi okuyabilen biri imzali istek uretebilir, bu yuzden
  - temizle kabul edilir ama suren engeli kaldirmaz; alanlar kendi bitisinde kalkar (uygulama en cok 180 sn ileri ister),
  - engelle yeni alanlari ekler ve alanin bitisini yalniz ileri alir; listede olmayan eski alan kendi bitisine kadar kalir.
Gorev baslarken (acilis) blok temizlenir.

Modlar:
  (varsayilan)    acilis temizligi + sonsuz dongu (tek ornek: gorevin IgnoreNew ayari)
  -TekTur         bir yoklama turu (istek + sure denetimi + hosts esitleme), acilis temizligi YOK; test icin
  -YalnizTemizle  blogu kaldirir, durumu pasif yapar, cikar (kaldir betigi kullanir)
Test parametreleri: -Klasor, -HostsYolu, -FlushAtla, -SaatSn (epoch sn; 0 = gercek saat).
#>
[CmdletBinding()]
param(
    [string]$Klasor = '',
    [string]$HostsYolu = '',
    [switch]$TekTur,
    [switch]$YalnizTemizle,
    [switch]$FlushAtla,
    [long]$SaatSn = 0,
    [ValidateRange(1, 60)][int]$AraSn = 2
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$SistemKlasoru = [Environment]::GetFolderPath('System')
if (-not $Klasor) {
    $kok = $env:ProgramData
    if (-not $kok) { $kok = 'C:\ProgramData' }
    $Klasor = Join-Path $kok 'OpusSiteEngel'
}
if (-not $HostsYolu) { $HostsYolu = Join-Path $SistemKlasoru 'drivers\etc\hosts' }

$SURUM = 1
$EN_FAZLA_ALAN = 600
$EN_FAZLA_TOPLAM = 1200                     # eski alanlar kendi bitisine kadar + yeni istek
$EN_UZUN_IZIN_SN = 900
$SIRA_TOLERANS_MS = 120000
$ISTEK_EN_BUYUK = 262144
$HOSTS_EN_BUYUK = 8388608
$ISARET_BAS = '# OPUS-BEGIN'
$ISARET_BAS_EK = '# OPUS-BEGIN +satirsonu'     # blogu eklerken onceki satira satir sonu biz ekledik (kaldirirken geri alinir)
$ISARET_SON = '# OPUS-END'
$BLOK_ACIKLAMA = '# Opus Sayac site engeli - bu blogu elle degistirmeyin'
$GIRDI_RE = '^(?:0\.0\.0\.0|::)[ \t]+[a-z0-9.-]+[ \t]*\z'
$ETIKET_RE = '^(?!-)[a-z0-9-]{1,63}(?<!-)\z'
$TLD_RE = '^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})\z'

# alanlar.py KORUMALI_SONEKLER, PAYLASILAN_ALTYAPI, IZINLI_ALT_ALANLAR ile BIREBIR ayni, sira dahil
# (.calisma/2026-12-04-site-engel/sozlesme-alanlar.md; degisirse ikisi birlikte guncellenir; testler denetler).
# Kural: korumali sonek -> red; izinli tam ad -> kabul; paylasilan (kendisi ya da alt alani) -> red; aksi kabul.
$KORUMALI_SONEKLER = @(
    'localhost', 'local', 'microsoft.com', 'windows.com', 'windows.net', 'windowsupdate.com', 'msftncsi.com',
    'msftconnecttest.com', 'live.com', 'microsoftonline.com', 'office.com', 'office.net', 'azure.com', 'msecnd.net',
    'azureedge.net', 'azurefd.net', 'msedge.net', 'msauth.net', 'msftauth.net', 'msocsp.com', 'trafficmanager.net',
    's-microsoft.com', 'aka.ms', 'digicert.com', 'verisign.com', 'letsencrypt.org', 'lencr.org', 'globalsign.com',
    'sectigo.com', 'usertrust.com', 'comodoca.com', 'pki.goog', 'entrust.net', 'identrust.com', 'amazontrust.com',
    'ssl.com', 'certum.pl', 'accounts.google.com', 'mozilla.org', 'mozilla.net', 'mozilla.com', 'avast.com',
    'avg.com', 'kaspersky.com', 'kaspersky-labs.com', 'eset.com', 'bitdefender.com', 'bitdefender.net', 'norton.com',
    'symantec.com', 'mcafee.com', 'malwarebytes.com', 'sophos.com', 'trendmicro.com',
    # SURUM 2
    'avcdn.net', 'e5.sk', 'sophosupd.com', 'sophosxl.net', 'mwbsys.com', 'avira.com', 'f-secure.com', 'drweb.com',
    'webroot.com', 'godaddy.com', 'starfieldtech.com', 'symcd.com', 'symcb.com', 'kamusm.gov.tr', 'brave.com',
    'opera.com', 'pool.ntp.org'
)
$PAYLASILAN_ALTYAPI = @(
    'google.com', 'googleapis.com', 'gstatic.com', 'googlevideo.com', 'googleusercontent.com', 'ggpht.com',
    'gvt1.com', 'gvt2.com', 'fbcdn.net', 'facebook.net', 'whatsapp.com', 'whatsapp.net', 'akamaihd.net',
    'akamaized.net', 'akamai.net', 'akamaiedge.net', 'cloudflare.com', 'cloudflare.net', 'cloudfront.net',
    'amazonaws.com', 'fastly.net', 'fastlylb.net', 'edgekey.net', 'edgesuite.net', 'jsdelivr.net', 'apple.com',
    'icloud.com', 'github.com', 'githubusercontent.com', 'bytedance.com', 'byteoversea.com', 'ibytedtos.com'
)
$IZINLI_ALT_ALANLAR = @(
    'youtubei.googleapis.com', 'youtube.googleapis.com', 'yt3.ggpht.com'
)

$Inv = [Globalization.CultureInfo]::InvariantCulture
$Ord = [StringComparison]::Ordinal
$Utf8 = New-Object Text.UTF8Encoding($false)
$Latin1 = [Text.Encoding]::GetEncoding(28591)    # bayt <-> karakter birebir: blok disi bayt bayt korunur

# ---------------------------------------------------------------- yardimcilar

function Get-SimdiSn {
    if ($script:SaatSn -gt 0) { return [long]$script:SaatSn }
    return [long][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
}

function Get-SimdiMs {
    if ($script:SaatSn -gt 0) { return [long]$script:SaatSn * 1000 }
    return [long][DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
}

function Write-Kayit([string]$Mesaj) {
    try {
        $yol = Join-Path $Klasor 'kayit.log'
        $fi = New-Object IO.FileInfo $yol
        if ($fi.Exists -and $fi.Length -gt 262144) {
            $onceki = Join-Path $Klasor 'kayit.onceki.log'
            if ([IO.File]::Exists($onceki)) { [IO.File]::Delete($onceki) }
            [IO.File]::Move($yol, $onceki)
        }
        $zaman = [DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss', $Inv)
        [IO.File]::AppendAllText($yol, "$zaman $Mesaj`r`n", $Utf8)
    } catch { }
}

function Get-Ozellik($Nesne, [string]$Ad) {
    if ($null -eq $Nesne -or $Nesne -isnot [PSCustomObject]) { return $null }
    $p = $Nesne.PSObject.Properties[$Ad]
    if ($null -eq $p) { return $null }
    return , $p.Value
}

function Test-Tamsayi($Deger) {
    return ($Deger -is [int]) -or ($Deger -is [long])
}

function Test-ReparseNoktasi([string]$Yol) {
    $a = [IO.File]::GetAttributes($Yol)
    return [bool]($a -band [IO.FileAttributes]::ReparsePoint)
}

function Write-JsonAtomik([string]$Yol, $Nesne) {
    $metin = ConvertTo-Json -InputObject $Nesne -Depth 4 -Compress
    if ([IO.File]::Exists($Yol)) {
        try { if ([IO.File]::ReadAllText($Yol, $Utf8) -ceq $metin) { return } } catch { }
    }
    $gecici = "$Yol.$PID.tmp"
    [IO.File]::WriteAllText($gecici, $metin, $Utf8)
    try {
        if ([IO.File]::Exists($Yol)) { [IO.File]::Replace($gecici, $Yol, [NullString]::Value) }
        else { [IO.File]::Move($gecici, $Yol) }
    } finally {
        if ([IO.File]::Exists($gecici)) { [IO.File]::Delete($gecici) }
    }
}

function ConvertTo-Hex([byte[]]$Bayt) {
    $sb = [Text.StringBuilder]::new($Bayt.Length * 2)
    foreach ($b in $Bayt) { [void]$sb.Append($b.ToString('x2', $Inv)) }
    return $sb.ToString()
}

# ---------------------------------------------------------------- alan dogrulama (alanlar.py ile ayni kurallar)

# Dogrulama sonucu yalniz alan adina baglidir (listeler sabit). Engel surerken her turda (2 sn) ic_durum.json'daki
# en cok 1200 alan yeniden dogrulanir; her biri ~100 sonek karsilastirmasi PowerShell 5.1'de surekli CPU harcatir.
# Sonuc bu yuzden ada gore saklanir (buyuk-kucuk harf duyarli). Sinir asilinca onbellek bosaltilir.
$ALAN_ONBELLEK_SINIRI = 4096
$script:AlanOnbellegi = New-Object 'System.Collections.Generic.Dictionary[string,bool]' ([StringComparer]::Ordinal)

function Test-Alan($Alan) {
    if ($Alan -isnot [string]) { return $false }
    if ($script:AlanOnbellegi.ContainsKey($Alan)) { return $script:AlanOnbellegi[$Alan] }
    $sonuc = [bool](Test-AlanKurallari $Alan)
    if ($script:AlanOnbellegi.Count -ge $ALAN_ONBELLEK_SINIRI) { $script:AlanOnbellegi.Clear() }
    $script:AlanOnbellegi[$Alan] = $sonuc
    return $sonuc
}

function Test-AlanKurallari([string]$Alan) {
    if ($Alan.Length -lt 3 -or $Alan.Length -gt 253) { return $false }
    $etiketler = $Alan.Split([char]'.')
    if ($etiketler.Count -lt 2) { return $false }
    foreach ($e in $etiketler) { if ($e -cnotmatch $ETIKET_RE) { return $false } }
    if ($etiketler[-1] -cnotmatch $TLD_RE) { return $false }
    foreach ($s in $KORUMALI_SONEKLER) {
        if ($Alan -ceq $s -or $Alan.EndsWith('.' + $s, $Ord)) { return $false }
    }
    # Paylasilan altyapi: kendisi ve TUM alt alanlari varsayilan red; yalniz izin listesindeki tam adlar kabul
    if ($IZINLI_ALT_ALANLAR -ccontains $Alan) { return $true }
    foreach ($s in $PAYLASILAN_ALTYAPI) {
        if ($Alan -ceq $s -or $Alan.EndsWith('.' + $s, $Ord)) { return $false }
    }
    return $true
}

# ---------------------------------------------------------------- durum dosyalari

function Read-IcDurum {
    # Yalniz SYSTEM/Yoneticilerin yazabildigi ic durum (son kabul edilen sira, etkin engel)
    $ic = @{ son_sira = [long]0; son_ozet = ''; aktif = $false; bitis = [long]0; alanlar = @(); alan_bitisleri = @();
             son_hata = $null; hosts_hata = $null }
    $yol = Join-Path $Klasor 'ic_durum.json'
    if (-not [IO.File]::Exists($yol)) { return $ic }
    try {
        $j = [IO.File]::ReadAllText($yol, $Utf8) | ConvertFrom-Json
        $v = Get-Ozellik $j 'son_sira'; if (Test-Tamsayi $v) { $ic.son_sira = [long]$v }
        $v = Get-Ozellik $j 'son_ozet'; if ($v -is [string]) { $ic.son_ozet = $v }
        $v = Get-Ozellik $j 'son_hata'; if ($v -is [string]) { $ic.son_hata = $v }
        $v = Get-Ozellik $j 'hosts_hata'; if ($v -is [string]) { $ic.hosts_hata = $v }
        $v = Get-Ozellik $j 'bitis'; if (Test-Tamsayi $v) { $ic.bitis = [long]$v }
        $v = Get-Ozellik $j 'alanlar'; $vb = Get-Ozellik $j 'alan_bitisleri'
        if ($v -is [Array]) {
            $liste = New-Object 'System.Collections.Generic.List[string]'
            $bl = New-Object 'System.Collections.Generic.List[long]'
            $esli = ($vb -is [Array]) -and ($vb.Count -eq $v.Count)     # eski surumun dosyasi: tek ortak bitis
            # Saat ileriyken yazilmis bitis, saat duzelince en cok izin suresi kadar surer (gunlerce takili kalmaz)
            $tavan = (Get-SimdiSn) + $EN_UZUN_IZIN_SN
            if ($ic.bitis -gt $tavan) { $ic.bitis = $tavan }
            for ($i = 0; $i -lt $v.Count -and $liste.Count -lt $EN_FAZLA_TOPLAM; $i++) {
                if (-not (Test-Alan $v[$i])) { continue }
                $b = $ic.bitis
                if ($esli -and (Test-Tamsayi $vb[$i]) -and [long]$vb[$i] -lt $b) { $b = [long]$vb[$i] }
                $liste.Add([string]$v[$i]); $bl.Add($b)
            }
            $ic.alanlar = @($liste); $ic.alan_bitisleri = @($bl)
            if ($bl.Count -gt 0) { $ic.bitis = [long]($bl | Measure-Object -Maximum).Maximum }
        }
        $v = Get-Ozellik $j 'aktif'; if ($v -is [bool]) { $ic.aktif = $v }
        if ($ic.alanlar.Count -eq 0) { $ic.aktif = $false }
    } catch {
        Write-Kayit 'ic_durum.json okunamadi; bos durumla devam'
    }
    return $ic
}

function Save-Durum($Ic) {
    $ic_yaz = [ordered]@{
        son_sira = [long]$Ic.son_sira; son_ozet = [string]$Ic.son_ozet; aktif = [bool]$Ic.aktif
        bitis = [long]$Ic.bitis; alanlar = @($Ic.alanlar); alan_bitisleri = @($Ic.alan_bitisleri)
        son_hata = $Ic.son_hata; hosts_hata = $Ic.hosts_hata
    }
    Write-JsonAtomik (Join-Path $Klasor 'ic_durum.json') $ic_yaz
    # Kullanicinin okudugu kucuk ozet (istemci.py durum(); 64 KB siniri): alan listesi yok
    $hata = $Ic.hosts_hata
    if (-not $hata) { $hata = $Ic.son_hata }
    $bitis = $null
    if ($Ic.aktif) { $bitis = [long]$Ic.bitis }
    $durum = [ordered]@{
        surum = $SURUM; aktif = [bool]$Ic.aktif; bitis = $bitis; alan_sayisi = @($Ic.alanlar).Count
        son_sira = [long]$Ic.son_sira; son_hata = $hata
    }
    Write-JsonAtomik (Join-Path $Klasor 'durum.json') $durum
}

# ---------------------------------------------------------------- istek

function Read-Anahtar {
    $yol = Join-Path $Klasor 'anahtar.txt'
    if (-not [IO.File]::Exists($yol)) { return $null }
    $metin = [IO.File]::ReadAllText($yol, [Text.Encoding]::ASCII).Trim()
    if ($metin -cnotmatch '^[0-9a-fA-F]{64}\z') { return $null }
    $bayt = New-Object byte[] 32
    for ($i = 0; $i -lt 32; $i++) { $bayt[$i] = [Convert]::ToByte($metin.Substring($i * 2, 2), 16) }
    return , $bayt
}

function Test-EsitSabitSure([string]$A, [string]$B) {
    if ($A.Length -ne $B.Length) { return $false }
    $fark = 0
    for ($i = 0; $i -lt $A.Length; $i++) { $fark = $fark -bor ([int]$A[$i] -bxor [int]$B[$i]) }
    return $fark -eq 0
}

function Test-Istek([byte[]]$Bayt, $Ic) {
    # Donus: @{ ok; hata; sira; komut; bitis; alanlar }
    $red = { param($m) return @{ ok = $false; hata = $m } }
    try {
        $metin = $Utf8.GetString($Bayt).TrimStart([char]0xFEFF)
        $j = ConvertFrom-Json -InputObject $metin
    } catch { return (& $red 'istek JSON degil') }
    if ($j -isnot [PSCustomObject]) { return (& $red 'istek nesne degil') }
    $surum = Get-Ozellik $j 'surum'; $sira = Get-Ozellik $j 'sira'; $komut = Get-Ozellik $j 'komut'
    $bitis = Get-Ozellik $j 'bitis'; $alanlar = Get-Ozellik $j 'alanlar'; $imza = Get-Ozellik $j 'imza'
    if (-not (Test-Tamsayi $surum) -or $surum -ne $SURUM) { return (& $red 'desteklenmeyen surum') }
    if (-not (Test-Tamsayi $sira) -or -not (Test-Tamsayi $bitis)) { return (& $red 'sira/bitis tamsayi degil') }
    if ($komut -isnot [string]) { return (& $red 'komut yok') }
    if ($alanlar -isnot [Array]) { return (& $red 'alanlar liste degil') }
    foreach ($a in $alanlar) { if ($a -isnot [string]) { return (& $red 'alan metin degil') } }
    if ($alanlar.Count -gt $EN_FAZLA_ALAN) { return (& $red "en fazla $EN_FAZLA_ALAN alan") }
    if ($imza -isnot [string] -or $imza -cnotmatch '^[0-9a-f]{64}\z') { return (& $red 'imza bicimi gecersiz') }

    $anahtar = Read-Anahtar
    if ($null -eq $anahtar) { return (& $red 'anahtar.txt yok ya da bozuk') }
    $imzali = '{0}|{1}|{2}|{3}|{4}' -f ([long]$surum).ToString($Inv), ([long]$sira).ToString($Inv), $komut,
        ([long]$bitis).ToString($Inv), ([string[]]$alanlar -join ',')
    $hmac = New-Object Security.Cryptography.HMACSHA256 (, $anahtar)
    try { $beklenen = ConvertTo-Hex $hmac.ComputeHash($Utf8.GetBytes($imzali)) } finally { $hmac.Dispose() }
    if (-not (Test-EsitSabitSure $beklenen $imza)) { return (& $red 'imza gecersiz') }

    $sira = [long]$sira; $bitis = [long]$bitis
    if ($sira -le $Ic.son_sira) { return (& $red 'sira eski (yeniden oynatma)') }
    if ([Math]::Abs($sira - (Get-SimdiMs)) -gt $SIRA_TOLERANS_MS) { return (& $red 'sira saatle uyusmuyor') }

    if ($komut -ceq 'temizle') {
        return @{ ok = $true; sira = $sira; komut = 'temizle'; bitis = [long]0; alanlar = @() }
    }
    if ($komut -cne 'engelle') { return (& $red 'bilinmeyen komut') }
    if ($alanlar.Count -lt 1) { return (& $red 'engelle icin alan yok') }
    $temiz = New-Object 'System.Collections.Generic.List[string]'
    foreach ($a in $alanlar) {
        if (-not (Test-Alan $a)) { return (& $red 'gecersiz ya da korumali alan adi') }
        if (-not $temiz.Contains($a)) { $temiz.Add($a) }
    }
    $simdi = Get-SimdiSn
    if ($bitis -le $simdi) { return (& $red 'bitis gecmiste') }
    if ($bitis -gt $simdi + $EN_UZUN_IZIN_SN) { return (& $red "bitis $EN_UZUN_IZIN_SN sn'den uzak") }
    return @{ ok = $true; sira = $sira; komut = 'engelle'; bitis = $bitis; alanlar = $temiz.ToArray() }
}

function Read-IstekBayt([string]$Yol) {
    # Dosya en kisa surede, paylasim bayraklariyla acilir/kapanir (uygulama os.replace yapiyor). Anlik yarista
    # (yok / paylasim ihlali) kisa araliklarla yeniden denenir; olmazsa @{yok=$true} doner, son_hata kirletilmez.
    for ($deneme = 1; $deneme -le 4; $deneme++) {
        try {
            $fs = New-Object IO.FileStream($Yol, [IO.FileMode]::Open, [IO.FileAccess]::Read,
                ([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete), 4096, [IO.FileOptions]::SequentialScan)
            try {
                if ($fs.Length -gt $ISTEK_EN_BUYUK) { return @{ yok = $false; bayt = $null } }
                $bayt = New-Object byte[] $fs.Length
                $okunan = 0
                while ($okunan -lt $bayt.Length) {
                    $n = $fs.Read($bayt, $okunan, $bayt.Length - $okunan)
                    if ($n -le 0) { break }
                    $okunan += $n
                }
            } finally { $fs.Dispose() }
            if ($okunan -ne $bayt.Length) { throw (New-Object IO.IOException 'kisa okuma') }
            return @{ yok = $false; bayt = $bayt }
        } catch [IO.FileNotFoundException] {
            return @{ yok = $true }
        } catch [IO.IOException], [UnauthorizedAccessException] {
            if ($deneme -eq 4) { Write-Kayit "istek okunamadi (yeniden denenecek): $($_.Exception.Message)" }
            else { Start-Sleep -Milliseconds 50 }
        }
    }
    return @{ yok = $true }
}

function Invoke-Istek($Ic) {
    $yol = Join-Path $Klasor 'istek\istek.json'
    if (-not [IO.File]::Exists($yol)) { return }
    try { $reparse = Test-ReparseNoktasi $yol } catch [IO.IOException] { return }
    if ($reparse) {
        $ozet = 'reparse'
        if ($Ic.son_ozet -cne $ozet) { $Ic.son_ozet = $ozet; $Ic.son_hata = 'istek dosyasi baglanti (reparse) olamaz'
            Write-Kayit "istek reddedildi: $($Ic.son_hata)" }
        return
    }
    $okuma = Read-IstekBayt $yol
    if ($okuma.yok) { return }                   # tam o an degistiriliyor / okunamadi: sonraki turda yeniden
    $bayt = $okuma.bayt

    if ($null -eq $bayt) { $ozet = 'buyuk' }
    else {
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $ozet = ConvertTo-Hex $sha.ComputeHash($bayt) } finally { $sha.Dispose() }
    }
    if ($ozet -ceq $Ic.son_ozet) { return }      # ayni istek zaten islendi (kabul ya da red)
    $Ic.son_ozet = $ozet

    if ($null -eq $bayt) { $s = @{ ok = $false; hata = 'istek dosyasi cok buyuk' } }
    else { $s = Test-Istek $bayt $Ic }
    if (-not $s.ok) {
        $Ic.son_hata = $s.hata
        Write-Kayit "istek reddedildi: $($s.hata)"
        return
    }
    $Ic.son_sira = $s.sira
    $Ic.son_hata = $null
    if ($s.komut -ceq 'temizle') {
        # Suren engel istekle kaldirilmaz (sahte temizle ile kacis olmasin): alanlar kendi bitisinde kalkar
        if ($Ic.aktif) { Write-Kayit 'temizle istegi alindi; engel suresi dolunca kalkacak' }
        else { Write-Kayit 'temizle istegi kabul edildi' }
        return
    }
    # Suresi dolmamis eski alan HIC erken dusmez (yer kalmazsa yeni alan eklenmez, eski korunur); yazim sirasi:
    # once istekteki alanlar (istek sirasiyla), sonra istekte olmayan eski alanlar
    $simdi = Get-SimdiSn
    $eski_bitis = @{}
    $eski_sira = New-Object 'System.Collections.Generic.List[string]'
    if ($Ic.aktif) {
        $eski = @($Ic.alanlar); $eb = @($Ic.alan_bitisleri)
        for ($i = 0; $i -lt $eski.Count -and $i -lt $eb.Count; $i++) {
            $a = [string]$eski[$i]; $e = [long]$eb[$i]
            if ($e -le $simdi -or $eski_bitis.ContainsKey($a)) { continue }
            $eski_bitis[$a] = $e; $eski_sira.Add($a)
        }
    }
    $bos_yer = $EN_FAZLA_TOPLAM - $eski_sira.Count
    $yeni_alan = New-Object 'System.Collections.Generic.List[string]'
    $yeni_bitis = New-Object 'System.Collections.Generic.List[long]'
    $eklendi = @{}
    $atlanan = 0
    foreach ($a in $s.alanlar) {
        $a = [string]$a
        if ($eklendi.ContainsKey($a)) { continue }
        if ($eski_bitis.ContainsKey($a)) {
            $b = [long]$s.bitis
            if ($eski_bitis[$a] -gt $b) { $b = $eski_bitis[$a] }        # bitis istekle geri cekilmez
        } elseif ($bos_yer -gt 0) { $b = [long]$s.bitis; $bos_yer-- }
        else { $atlanan++; continue }
        $eklendi[$a] = $true; $yeni_alan.Add($a); $yeni_bitis.Add($b)
    }
    foreach ($a in $eski_sira) {
        if ($eklendi.ContainsKey($a)) { continue }
        $eklendi[$a] = $true; $yeni_alan.Add($a); $yeni_bitis.Add([long]$eski_bitis[$a])
    }
    $Ic.alanlar = @($yeni_alan); $Ic.alan_bitisleri = @($yeni_bitis)
    $Ic.bitis = [long]($yeni_bitis | Measure-Object -Maximum).Maximum
    $Ic.aktif = $true
    Write-Kayit ("engelle istegi kabul edildi: {0} alan, toplam {1}, bitis {2}" -f $s.alanlar.Count, $yeni_alan.Count, $Ic.bitis)
    if ($atlanan -gt 0) { Write-Kayit "toplam alan siniri: $atlanan yeni alan eklenmedi (suren alanlar korundu)" }
}

function Remove-DolanAlanlar($Ic) {
    # Bitisi gelen alanlari cikarir; hic kalmazsa engel kalkar
    if (-not $Ic.aktif) { return }
    $simdi = Get-SimdiSn
    $kalan = New-Object 'System.Collections.Generic.List[string]'
    $kb = New-Object 'System.Collections.Generic.List[long]'
    $eski = @($Ic.alanlar); $eb = @($Ic.alan_bitisleri)
    for ($i = 0; $i -lt $eski.Count -and $i -lt $eb.Count; $i++) {
        if ([long]$eb[$i] -gt $simdi) { $kalan.Add([string]$eski[$i]); $kb.Add([long]$eb[$i]) }
    }
    if ($kalan.Count -eq 0) {
        $Ic.aktif = $false; $Ic.bitis = [long]0; $Ic.alanlar = @(); $Ic.alan_bitisleri = @()
        Write-Kayit 'sureli izin doldu; engel kaldiriliyor'
        return
    }
    if ($kalan.Count -ne $eski.Count) {
        Write-Kayit ("{0} alanin suresi doldu; {1} alan kaldi" -f ($eski.Count - $kalan.Count), $kalan.Count)
    }
    $Ic.alanlar = @($kalan); $Ic.alan_bitisleri = @($kb)
    $Ic.bitis = [long]($kb | Measure-Object -Maximum).Maximum
}

# ---------------------------------------------------------------- hosts

function Split-Satir([string]$Metin) {
    # Her satir: @(govde, satir_sonu) ; satir_sonu "`r`n", "`n", "`r" ya da '' (dosya sonu)
    $liste = New-Object 'System.Collections.Generic.List[object]'
    $i = 0; $n = $Metin.Length
    $sonlar = [char[]]@([char]13, [char]10)
    while ($i -lt $n) {
        $j = $Metin.IndexOfAny($sonlar, $i)
        if ($j -lt 0) { $liste.Add(@($Metin.Substring($i), '')); break }
        if ($Metin[$j] -eq [char]13 -and $j + 1 -lt $n -and $Metin[$j + 1] -eq [char]10) { $son = "`r`n" }
        else { $son = [string]$Metin[$j] }
        $liste.Add(@($Metin.Substring($i, $j - $i), $son))
        $i = $j + $son.Length
    }
    return , $liste
}

function Remove-OpusBlok([string]$Metin) {
    $satirlar = Split-Satir $Metin
    $sb = New-Object Text.StringBuilder
    $i = 0
    while ($i -lt $satirlar.Count) {
        $govde = [string]$satirlar[$i][0]
        if (-not $govde.StartsWith($ISARET_BAS, $Ord)) {
            [void]$sb.Append($govde).Append([string]$satirlar[$i][1]); $i++; continue
        }
        $son = -1
        for ($k = $i + 1; $k -lt $satirlar.Count; $k++) {
            if (([string]$satirlar[$k][0]).StartsWith($ISARET_SON, $Ord)) { $son = $k; break }
        }
        if ($son -ge 0) {
            # Satir sonunu biz eklediysek ve blok dosyanin sonundaysa onu da geri al
            if ($govde.TrimEnd() -ceq $ISARET_BAS_EK -and $son -eq $satirlar.Count - 1) {
                $t = $sb.ToString()
                if ($t.EndsWith("`r`n", $Ord)) { $sb.Length = $sb.Length - 2 }
            }
            $i = $son + 1
            continue
        }
        # Bitis isareti yok (bozuk blok): yalniz isareti ve hemen ardindaki bizim bicimdeki satirlari at
        $i++
        while ($i -lt $satirlar.Count) {
            $g = [string]$satirlar[$i][0]
            if ($g -cmatch $GIRDI_RE -or $g -ceq $BLOK_ACIKLAMA) { $i++ } else { break }
        }
    }
    return $sb.ToString()
}

function Add-OpusBlok([string]$Temel, [string[]]$Alanlar) {
    if ($null -eq $Alanlar -or $Alanlar.Count -eq 0) { return $Temel }
    $sb = [Text.StringBuilder]::new($Temel)
    $bas = $ISARET_BAS
    if ($Temel.Length -gt 0 -and -not ($Temel.EndsWith("`n", $Ord) -or $Temel.EndsWith("`r", $Ord))) {
        [void]$sb.Append("`r`n")
        $bas = $ISARET_BAS_EK
    }
    [void]$sb.Append($bas).Append("`r`n").Append($BLOK_ACIKLAMA).Append("`r`n")
    foreach ($a in $Alanlar) {
        [void]$sb.Append('0.0.0.0 ').Append($a).Append("`r`n")
        [void]$sb.Append(':: ').Append($a).Append("`r`n")
    }
    [void]$sb.Append($ISARET_SON).Append("`r`n")
    return $sb.ToString()
}

function Set-HostsBlok([string[]]$Alanlar) {
    # Donus: $true hosts degisti. Icerik ayniysa yazmaz.
    $var = [IO.File]::Exists($HostsYolu)
    $eski = ''
    if ($var) {
        if (Test-ReparseNoktasi $HostsYolu) { throw 'hosts bir baglanti (reparse); dokunulmadi' }
        $fi = New-Object IO.FileInfo $HostsYolu
        if ($fi.Length -gt $HOSTS_EN_BUYUK) { throw 'hosts cok buyuk; dokunulmadi' }
        $eski = $Latin1.GetString([IO.File]::ReadAllBytes($HostsYolu))
    }
    $yeni = Add-OpusBlok (Remove-OpusBlok $eski) $Alanlar
    if ($yeni -ceq $eski) { return $false }
    $hostsKlasoru = [IO.Path]::GetDirectoryName($HostsYolu)
    $gecici = Join-Path $hostsKlasoru "hosts.opus.$PID.tmp"
    [IO.File]::WriteAllBytes($gecici, $Latin1.GetBytes($yeni))
    try {
        if ($var) {
            $yedek = Join-Path $Klasor 'hosts.onceki'
            try { [IO.File]::Replace($gecici, $HostsYolu, $yedek) }
            catch [IO.IOException] {
                # Yedek farkli birimdeyse yedeksiz (yine atomik) degistir
                [IO.File]::Replace($gecici, $HostsYolu, [NullString]::Value)
            }
        } else {
            [IO.File]::Move($gecici, $HostsYolu)
        }
    } finally {
        if ([IO.File]::Exists($gecici)) { [IO.File]::Delete($gecici) }
    }
    if (-not $FlushAtla) {
        try { & (Join-Path $SistemKlasoru 'ipconfig.exe') '/flushdns' | Out-Null } catch { Write-Kayit 'flushdns basarisiz' }
    }
    return $true
}

function Sync-Hosts($Ic) {
    $hedef = @()
    if ($Ic.aktif) { $hedef = @($Ic.alanlar) }
    try {
        if (Set-HostsBlok $hedef) { Write-Kayit ("hosts guncellendi: {0} alan" -f $hedef.Count) }
        $Ic.hosts_hata = $null
    } catch {
        $m = "hosts yazilamadi: $($_.Exception.Message)"
        if ($Ic.hosts_hata -cne $m) { Write-Kayit $m }
        $Ic.hosts_hata = $m
    }
}

# ---------------------------------------------------------------- turlar

function Reset-IleriSira($Ic) {
    # Saat geri alindiysa (yanlis ileri saat duzeltildi) kayitli son_sira simdiden tolerans kadar ileride kalir ve
    # tum istekler 'sira eski' ile reddedilirdi. Sifirlamak tekrar oynatmayi acmaz: her istek yine simdiye
    # +-120 sn yakin olmak zorunda ve kabul edilen her istek son_sira'yi yeniden yukseltir.
    if ($Ic.son_sira -gt (Get-SimdiMs) + $SIRA_TOLERANS_MS) {
        Write-Kayit 'son_sira saatten ileride (saat geri alinmis); sifirlandi'
        $Ic.son_sira = [long]0
    }
}

function Invoke-Tur {
    $ic = Read-IcDurum
    Reset-IleriSira $ic
    try { Invoke-Istek $ic } catch {
        $ic.son_hata = "istek okunamadi: $($_.Exception.Message)"
        Write-Kayit $ic.son_hata
    }
    Remove-DolanAlanlar $ic
    Sync-Hosts $ic
    Save-Durum $ic
}

function Invoke-AcilisTemizligi {
    $ic = Read-IcDurum
    $ic.aktif = $false; $ic.bitis = [long]0; $ic.alanlar = @(); $ic.alan_bitisleri = @()
    Sync-Hosts $ic
    Save-Durum $ic
}

# ---------------------------------------------------------------- giris

if (-not [IO.Directory]::Exists($Klasor)) {
    Write-Error "Klasor yok: $Klasor"
    exit 1
}

if ($YalnizTemizle) {
    Invoke-AcilisTemizligi
    exit 0
}
if ($TekTur) {
    Invoke-Tur
    exit 0
}

# Tek ornek: zamanlanmis gorev MultipleInstances=IgnoreNew. Adli nesne (mutex) BILEREK yok: kullanici onceden
# olusturup yardimciyi baslatmadan cikartabilirdi.
Write-Kayit 'yardimci basladi; acilis temizligi'
try { Invoke-AcilisTemizligi } catch { Write-Kayit "acilis temizligi hatasi: $($_.Exception.Message)" }
while ($true) {
    try { Invoke-Tur } catch { Write-Kayit "tur hatasi: $($_.Exception.Message)" }
    Start-Sleep -Seconds $AraSn
}
