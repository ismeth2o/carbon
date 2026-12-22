# Carbon kurulum betiği (Windows, yönetici yetkisi gerekmez).
#
# Tek satırla kurmak ya da güncellemek için PowerShell'e yapıştır:
#   irm https://raw.githubusercontent.com/ismeth2o/carbon/main/install.ps1 | iex
#
# Kurulum, kamera takibinin (ders başında olup olmadığını kamerayla izleyen bölüm) de kurulup kurulmayacağını sorar.
# Sormadan kamerayla kurmak için -Kamera, kamerasız kurmak için -KameraYok ver:
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/ismeth2o/carbon/main/install.ps1))) -Kamera
#
# Ne yapar:
#   1. Python 3.10 ile 3.12 arasında bir sürüm arar. Yoksa sorar; onay verirsen winget ile Python 3.11'i yalnız
#      bu kullanıcı için kurar (python.org'dan indirir).
#   2. Carbon'un kodunu GitHub'dan (github.com/ismeth2o/carbon) alır: git kuruluysa `git clone` ile (depo gizliyse
#      git, GitHub hesabınla giriş ister), değilse ZIP olarak. Sürüm sabitlemek için -Surum <etiket>; indirilen kodu
#      doğrulamak için -Commit <40 haneli commit> (git ile) ya da -Sha256 <arşiv özeti> (ZIP ile) ver: uymazsa hiçbir
#      dosyaya dokunulmadan durur. Kod önce geçici klasöre açılır; kopyalama yarıda kalırsa (kilitli dosya, antivirüs)
#      değişen dosyalar eski hâline döndürülür. Kod %LOCALAPPDATA%\Programs\Carbon klasörüne yazılır; güncellemede yalnız kod dosyaları yenilenir;
#      derslik.db gibi kişisel verilerine dokunulmaz. Yeni sürümde silinen kod dosyaları kurulum klasöründen de
#      silinir (yalnız bir önceki kurulumun yazdığı dosyalar; liste: .carbon_kurulum_listesi.txt).
#      Geliştirici öğeleri (araclar\saldiri, örnek eklenti iskeletleri, elle çalıştırılan kamera deneme betikleri,
#      Koç öneri kutusu, geliştirici notları) kullanıcı kurulumuna kopyalanmaz.
#   3. Klasörün içinde ayrı bir Python ortamı (.venv) kurar ve gereken paketleri PyPI'dan pip ile indirir. Sürümler
#      requirements-sabit.txt ile sabitlenir (PySide6 tam sürüm; kamera paketleri uyumlu sürüm hattı).
#   4. Kamera takibine "evet" dersen: NVIDIA ekran kartı varsa ekran kartıyla çalışan PyTorch'u PyTorch'un kendi
#      deposundan (download.pytorch.org), yoksa işlemciyle çalışanı PyPI'dan kurar (sürüm hattı requirements-sabit.txt
#      ile sınırlı); sonra kamera paketlerini ve
#      kamera modellerini resmî adreslerinden, sabit sürümüyle indirir (Ultralytics'in GitHub sayfası, Google'ın
#      MediaPipe model deposu). Her model takipkamera\model_karmalari.json'daki SHA-256 ile denetlenir; uymazsa silinir.
#   5. Başlat menüsüne "Carbon" kısayolunu ekler ve uygulamayı açar.
#   Bunlar dışında (GitHub, PyPI, gerekirse winget/python.org) bir yerden bir şey indirilmez. Yürütme ilkesi
# (ExecutionPolicy) değiştirilmez, yönetici izni istenmez. Betik kayıt defterine yazmaz; uygulama ise varsayılan olarak
# Windows açılışında başlar (Ayarlar'dan kapatılır).

param(
    [switch]$Kamera,                                              # sormadan kamera takibini de kur
    [switch]$KameraYok,                                           # sormadan kamerasız kur
    [string]$Klasor = (Join-Path $env:LOCALAPPDATA 'Programs\Carbon'),
    [string]$Dal = 'main',
    [string]$Surum = '',                                          # belirli bir sürüm etiketi (ör. v1.4.0); boşsa $Dal
    [string]$Commit = '',                                         # git ile alınan kodun beklenen commit'i (doğrulama)
    [string]$Sha256 = '',                                         # ZIP arşivinin beklenen SHA-256 özeti (doğrulama)
    [string]$Kaynak = '',                                         # yerel bir klasörden kur (deneme ve CI için)
    [switch]$Acma                                                 # kurulumdan sonra uygulamayı açma
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'                          # Windows PowerShell'de indirmeyi çok yavaşlatıyor

function Yaz([string]$metin) { Write-Host "  $metin" }
function Adim([string]$metin) { Write-Host ""; Write-Host "> $metin" -ForegroundColor Cyan }
function Dur([string]$metin) { Write-Host ""; Write-Host "Kurulum durdu: $metin" -ForegroundColor Yellow; throw $metin }

function Python-Surumu([string]$exe, [string[]]$on) {
    try {
        $cikti = & $exe @on -c "import sys; print('%d.%d' % sys.version_info[:2]); print(sys.executable)" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $cikti) { return $null }
        $satirlar = @($cikti)
        $s = [version]$satirlar[0]
        if ($s -ge [version]'3.10' -and $s -lt [version]'3.13') { return @{ Surum = $satirlar[0]; Yol = $satirlar[1].Trim() } }
    } catch { }
    return $null
}

function Python-Bul {
    # Uzantısıyla aranır: PATH'teki uzantısız boş bir 'py' dosyası 'Bir uygulama seçin' penceresi açıp kurulumu durduruyordu.
    $py = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($py) {
        foreach ($s in '-3.11', '-3.12', '-3.10') {
            $b = Python-Surumu @($py)[0].Source @($s)
            if ($b) { return $b }
        }
    }
    $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($python) {                                                      # Store'un boş yönlendiricisi hata verir, atlanır
        $b = Python-Surumu @($python)[0].Source @()
        if ($b) { return $b }
    }
    foreach ($s in '311', '312', '310') {
        $aday = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$s\python.exe"
        if (Test-Path $aday) { $b = Python-Surumu $aday @(); if ($b) { return $b } }
    }
    return $null
}

$DepoAdresi = 'https://github.com/ismeth2o/carbon'
$GizliDepoMetni = ("Kod GitHub'dan indirilemedi (404). Depo gizli olabilir ya da istenen sürüm yok. Gizli depo için " +
    "Git for Windows'u kur (winget install --id Git.Git), yeni bir PowerShell penceresinde komutu yeniden çalıştır; " +
    "git GitHub hesabınla giriş ister. Ya da depoyu kendin indirip kurulumu -Kaynak <klasör> ile çalıştır (README).")

function Kod-Git([string]$ref, [string]$hedef) {
    # git varsa sığ kopya (gizli depoda Git Credential Manager GitHub girişini sorar). Başarısızsa $null (ZIP denenir).
    $git = Get-Command git -ErrorAction SilentlyContinue
    if (-not $git) { return $null }
    $ErrorActionPreference = 'Continue'                           # git'in stderr ilerleme satırları betiği durdurmasın
    try {
        & $git.Source -c advice.detachedHead=false clone --quiet --depth 1 --branch $ref "$DepoAdresi.git" $hedef 2>&1 |
            ForEach-Object { Yaz "git: $_" }
        if ($LASTEXITCODE -ne 0) {
            Remove-Item -LiteralPath $hedef -Recurse -Force -ErrorAction SilentlyContinue
            return $null
        }
        $c = ([string](& $git.Source -C $hedef rev-parse HEAD)).Trim().ToLowerInvariant()
        if ($c -notmatch '^[0-9a-f]{40}$') { return $null }
        return $c
    } catch { return $null }
}

if ($env:OS -ne 'Windows_NT') { Dur 'Carbon''un bilgisayar uygulaması yalnız Windows''ta çalışır.' }

Write-Host "Carbon kuruluyor: $Klasor"

# 1. Python ----------------------------------------------------------------------------------------------------
Adim 'Python aranıyor'
$python = Python-Bul
if (-not $python) {
    Yaz 'Python 3.10, 3.11 ya da 3.12 bulunamadı.'
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        Dur 'Python 3.11''i python.org''dan kur ("Add python.exe to PATH" seçili olsun), sonra bu komutu yeniden çalıştır.'
    }
    $cevap = Read-Host '  Python 3.11''i winget ile yalnız bu kullanıcı için kurayım mı? (E/H)'
    if ($cevap -notmatch '^[EeYy]') { Dur 'Python olmadan devam edilemez. Python 3.11''i kurup komutu yeniden çalıştır.' }
    & $winget.Source install --id Python.Python.3.11 --scope user --exact --silent --accept-package-agreements --accept-source-agreements
    $python = Python-Bul
    if (-not $python) { Dur 'Python kuruldu ama bulunamadı. Yeni bir PowerShell penceresi açıp komutu yeniden çalıştır.' }
}
Yaz "Python $($python.Surum): $($python.Yol)"

# 1b. Kamera takibi sorusu ---------------------------------------------------------------------------------------
# Soru başta sorulur ki kurulumun geri kalanı başında beklemeden sürsün.
$nvidia = @(Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match 'NVIDIA' } | ForEach-Object { $_.Name })
$kameraKurulu = Test-Path (Join-Path $Klasor 'takipkamera\yolo11x.pt')
if ($Kamera) {
    $kameraKur = $true
} elseif ($KameraYok) {
    $kameraKur = $false
} elseif ($env:CARBON_KAMERA_CEVAP) {                             # sorusuz kurulum (deneme ve CI için): E ya da H
    $kameraKur = $env:CARBON_KAMERA_CEVAP -match '^\s*[EeYy]'
} elseif ($kameraKurulu) {
    $kameraKur = $true
    Adim 'Kamera takibi zaten kurulu; o da güncellenecek.'
} else {
    Adim 'Kamera takibi'
    Yaz 'Carbon, kamerayla ders başında olup olmadığını izleyebilir (isteğe bağlı; görüntü bilgisayardan çıkmaz).'
    if ($nvidia.Count -gt 0) {
        Yaz "Ekran kartın: $($nvidia[0]). Kamera takibi bu kartla çalışır."
        Yaz 'Ek indirme yaklaşık 3-4 GB (ekran kartı için PyTorch, kamera paketleri ve modeller).'
    } else {
        Yaz 'NVIDIA ekran kartı bulunamadı; kamera takibi işlemciyle çalışır (daha yavaş).'
        Yaz 'Ek indirme yaklaşık 1 GB (PyTorch, kamera paketleri ve modeller).'
    }
    try {
        $cevap = Read-Host '  Kamera takibi de kurulsun mu? (E/H)'
    } catch {
        $cevap = 'H'                                              # soru sorulamıyorsa (etkileşimsiz pencere) kamerasız kur
    }
    $kameraKur = $cevap -match '^\s*[EeYy]'
    if (-not $kameraKur) { Yaz 'Kamerasız kuruluyor. Sonradan eklemek için komutu -Kamera ile çalıştırman yeterli.' }
}

# 2. Kod -------------------------------------------------------------------------------------------------------
$guncelleme = Test-Path (Join-Path $Klasor 'app\main.py')
$calisan = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*$Klasor*" }
if ($calisan) { Dur 'Carbon şu an açık. Tepsideki simgeden kapatıp komutu yeniden çalıştır.' }

$gecici = Join-Path ([IO.Path]::GetTempPath()) ('carbon-kurulum-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $gecici | Out-Null
try {
    $surumKaydi = $null
    if ($Kaynak) {
        Adim "Kod yerel klasörden alınıyor: $Kaynak"
        $kaynakKlasor = (Resolve-Path $Kaynak).Path
    } else {
        Adim ($(if ($guncelleme) { 'Kodun en yeni hâli alınıyor (güncelleme)' } else { 'Kod alınıyor' }))
        $ref = $(if ($Surum) { $Surum } else { $Dal })
        $kodKlasoru = Join-Path $gecici 'kod'
        # Dikkat: PowerShell'de değişken adları büyük/küçük harf ayırmaz ($Commit parametresiyle çakışmasın)
        $alinanCommit = Kod-Git $ref $kodKlasoru
        if ($alinanCommit) {
            Yaz "Kod git ile alındı ($ref, commit $($alinanCommit.Substring(0, 12)))."
            if ($Commit -and $alinanCommit -ne $Commit.Trim().ToLowerInvariant()) {
                Dur "Alınan kod beklenen sürüm değil (commit $alinanCommit, beklenen $Commit). Hiçbir dosya değiştirilmedi."
            }
            $kaynakKlasor = $kodKlasoru
            $surumKaydi = "git $ref $alinanCommit"
        } else {
            if ($Commit) { Dur '-Commit doğrulaması için git gerekir (winget install --id Git.Git). Hiçbir dosya değiştirilmedi.' }
            $zip = Join-Path $gecici 'carbon.zip'
            $tur = $(if ($Surum) { 'tags' } else { 'heads' })
            $adres = "$DepoAdresi/archive/refs/$tur/$ref.zip"
            try {
                Invoke-WebRequest -Uri $adres -OutFile $zip -UseBasicParsing
            } catch {
                $durumKodu = $null
                try { $durumKodu = [int]$_.Exception.Response.StatusCode } catch { }
                if ($durumKodu -eq 404) { Dur $GizliDepoMetni }
                Dur "Kod indirilemedi ($($_.Exception.Message)). İnternet bağlantını kontrol edip yeniden dene."
            }
            $ozet = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($Sha256 -and $ozet -ne $Sha256.Trim().ToLowerInvariant()) {
                Dur "İndirilen kod arşivi beklenen dosya değil (SHA-256 $ozet). Hiçbir dosya değiştirilmedi."
            }
            if ($Sha256) { Yaz 'Arşivin SHA-256 özeti doğru.' }
            Expand-Archive -Path $zip -DestinationPath (Join-Path $gecici 'acik') -Force
            $kaynakKlasor = (Get-ChildItem (Join-Path $gecici 'acik') -Directory | Select-Object -First 1).FullName
            $surumKaydi = "zip $ref sha256:$ozet"
        }
    }
    if (-not (Test-Path (Join-Path $kaynakKlasor 'app\main.py'))) { Dur 'İndirilen dosyada Carbon bulunamadı.' }

    New-Item -ItemType Directory -Path $Klasor -Force | Out-Null
    # Yalnız depodaki dosyalar kopyalanır. derslik.db, .venv, günlükler ve ayarlar depoda olmadığı için yerinde kalır.
    $atla = @('.git', '.github', 'telefon', 'tests', '.claude', 'koc')
    # Geliştirici öğeleri: saldırı benzetimi, örnek (işlevsiz) eklenti iskeletleri, elle çalıştırılan kamera deneme
    # betikleri, geliştirici notları. Kullanıcı kurulumuna girmez.
    $atlaDesen = '^(araclar\\saldiri\\|eklentiler\\_ornek_[^\\]+\\|takipkamera\\[^\\]+_testi\.py$|CLAUDE\.md$|OPUS_PLAN\.md$)'
    $kaynakTam = (Resolve-Path $kaynakKlasor).Path.TrimEnd('\') + '\'
    $kopyalanacak = New-Object System.Collections.Generic.List[string]
    Get-ChildItem -Path $kaynakKlasor -Recurse -File -Force | ForEach-Object {
        $goreli = $_.FullName.Substring($kaynakTam.Length)
        $ust = ($goreli -split '\\')[0]
        if ($atla -contains $ust) { return }
        if ($goreli -match $atlaDesen) { return }
        if ($goreli -match '(^|\\)__pycache__\\') { return }
        $kopyalanacak.Add($goreli)
    }
    # Kopyalama "ya hep ya hiç": üzerine yazılacak her dosya önce yedeklenir; bir dosya kilitli olduğu için kopya
    # yarıda kalırsa yedekler geri konur, yeni eklenenler silinir ve kurulum listesi değişmez.
    $yedek = Join-Path $Klasor '.kurulum_yedek'
    if (Test-Path -LiteralPath $yedek) { Remove-Item -LiteralPath $yedek -Recurse -Force }
    $yedeklenen = New-Object System.Collections.Generic.List[string]
    $eklenen = New-Object System.Collections.Generic.List[string]
    $yeniListe = New-Object System.Collections.Generic.List[string]
    try {
        foreach ($goreli in $kopyalanacak) {
            $hedefDosya = Join-Path $Klasor $goreli
            if (Test-Path -LiteralPath $hedefDosya -PathType Leaf) {
                $yedekDosya = Join-Path $yedek $goreli
                New-Item -ItemType Directory -Path (Split-Path $yedekDosya -Parent) -Force | Out-Null
                Copy-Item -LiteralPath $hedefDosya -Destination $yedekDosya -Force
                $yedeklenen.Add($goreli)
            } else {
                New-Item -ItemType Directory -Path (Split-Path $hedefDosya -Parent) -Force | Out-Null
                $eklenen.Add($goreli)
            }
            Copy-Item -LiteralPath (Join-Path $kaynakTam $goreli) -Destination $hedefDosya -Force
            $yeniListe.Add($goreli)
        }
    } catch {
        $neden = $_.Exception.Message
        foreach ($g in $yedeklenen) {
            Copy-Item -LiteralPath (Join-Path $yedek $g) -Destination (Join-Path $Klasor $g) -Force -ErrorAction SilentlyContinue
        }
        foreach ($g in $eklenen) { Remove-Item -LiteralPath (Join-Path $Klasor $g) -Force -ErrorAction SilentlyContinue }
        Remove-Item -LiteralPath $yedek -Recurse -Force -ErrorAction SilentlyContinue
        Dur "Bir dosya kopyalanamadı ($neden). Önceki sürüm geri yüklendi. Carbon'u ve açık Python pencerelerini kapatıp, gerekirse antivirüsün taramasını bekleyip komutu yeniden çalıştır."
    }
    Remove-Item -LiteralPath $yedek -Recurse -Force -ErrorAction SilentlyContinue
    # Yeni sürümde silinen dosyalar: YALNIZ bir önceki kurulumun yazdığı (listede olan) dosyalar silinir. Kullanıcı
    # verisi listede hiç olmadığından dokunulmaz; ayrıca korunanlar listesi ikinci bir güvencedir.
    $listeDosyasi = Join-Path $Klasor '.carbon_kurulum_listesi.txt'
    $korunan = '^(derslik\.db|calendar_data\.db|.*\.db(-wal|-shm|-journal)?|kayitlar\\|koc\\oneriler\\|veri_aktarim\\|\.venv\\|takipkamera\\[^\\]+\.(pt|task|tflite))'
    if (Test-Path $listeDosyasi) {
        $yeniKume = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
        foreach ($g in $yeniListe) { [void]$yeniKume.Add($g) }
        $silinen = 0
        $kokTam = (Resolve-Path $Klasor).Path.TrimEnd('\')
        foreach ($eski in (Get-Content -LiteralPath $listeDosyasi -Encoding UTF8)) {
            $eski = $eski.Trim()
            if (-not $eski -or $yeniKume.Contains($eski)) { continue }
            if ($eski -match '\.\.' -or [IO.Path]::IsPathRooted($eski) -or $eski -match $korunan) { continue }
            $yol = Join-Path $kokTam $eski
            if (Test-Path -LiteralPath $yol -PathType Leaf) {
                Remove-Item -LiteralPath $yol -Force -ErrorAction SilentlyContinue
                $silinen++
                # silinen dosyanın klasörü (ör. kaldırılan bir eklenti) boşaldıysa o da kaldırılır; yukarı doğru, kurulum
                # kökünde durur. Yalnız derleme önbelleği (__pycache__) kalan klasör boş sayılır.
                $klasorYolu = Split-Path $yol -Parent
                while ($klasorYolu -and $klasorYolu.Length -gt $kokTam.Length -and
                       $klasorYolu.StartsWith($kokTam + '\', [StringComparison]::OrdinalIgnoreCase)) {
                    $kalan = @(Get-ChildItem -LiteralPath $klasorYolu -Recurse -File -Force -ErrorAction SilentlyContinue |
                               Where-Object { $_.FullName -notmatch '\\__pycache__\\' })
                    if ($kalan.Count -gt 0) { break }
                    Remove-Item -LiteralPath $klasorYolu -Recurse -Force -ErrorAction SilentlyContinue
                    $klasorYolu = Split-Path $klasorYolu -Parent
                }
            }
        }
        if ($silinen) { Yaz "Yeni sürümde kaldırılan $silinen eski dosya silindi." }
    }
    # Önceki sürümlerin kopyaladığı saldırı benzetim aracı kullanıcı kurulumunda kalmasın
    $eskiSaldiri = Join-Path $Klasor 'araclar\saldiri'
    if (Test-Path -LiteralPath $eskiSaldiri) { Remove-Item -LiteralPath $eskiSaldiri -Recurse -Force -ErrorAction SilentlyContinue }
    Set-Content -LiteralPath $listeDosyasi -Value $yeniListe -Encoding UTF8
    if ($surumKaydi) { Set-Content -LiteralPath (Join-Path $Klasor '.carbon_surum.txt') -Value $surumKaydi -Encoding UTF8 }
    Yaz 'Kod dosyaları yerinde.'
} finally {
    Remove-Item -Path $gecici -Recurse -Force -ErrorAction SilentlyContinue
}

# 3. Python ortamı ve paketler ---------------------------------------------------------------------------------
$venvPython = Join-Path $Klasor '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    Adim 'Python ortamı hazırlanıyor (.venv)'
    & $python.Yol -m venv (Join-Path $Klasor '.venv')
    if ($LASTEXITCODE -ne 0) { Dur 'Python ortamı oluşturulamadı.' }
}

Adim 'Gereken paketler kuruluyor (PyPI)'
$gereksinim = Join-Path $Klasor 'requirements.txt'
$sabit = Join-Path $Klasor 'requirements-sabit.txt'               # sürüm kısıtları (pip -c)
if (-not (Test-Path $sabit)) { Dur 'requirements-sabit.txt bulunamadı; kurulum dosyaları eksik.' }
$tumPaketler = @(Get-Content $gereksinim | Where-Object { $_ -match '\S' -and $_ -notmatch '^\s*#' -and $_ -notmatch 'pytest' } |
    ForEach-Object { $_.Trim() })
$arayuzPaketleri = @($tumPaketler | Where-Object { $_ -match '^PySide6' })
if (-not $arayuzPaketleri) { $arayuzPaketleri = @('PySide6>=6.12') }
& $venvPython -m pip install --disable-pip-version-check --upgrade -c $sabit @arayuzPaketleri
if ($LASTEXITCODE -ne 0) { Dur 'Paketler kurulamadı. İnternet bağlantını kontrol edip yeniden dene.' }

function Python-Sor([string]$kod) {
    # Ortamdaki Python'a küçük bir soru sorar; hata olursa $null döner (Windows PowerShell 5.1'de yönlendirilen
    # hata çıktısı 'Stop' ile betiği durdurmasın diye yerel olarak 'Continue').
    $ErrorActionPreference = 'Continue'
    try {
        $c = & $venvPython -c $kod 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        return ([string](@($c)[-1])).Trim()
    } catch { return $null }
}
function Torch-Cuda {
    # Kurulu PyTorch'un CUDA sürümü ('' = işlemci sürümü, $null = kurulu değil)
    return (Python-Sor "import torch; print(torch.version.cuda or '')")
}

function Kart-Calisiyor {
    # Kartın görünmesi yetmez: yeni kartlar (RTX 50 serisi) eski CUDA sürümünde görünür ama ilk hesapta hata verir.
    # Bu yüzden kartla gerçekten küçük bir çarpma yapılır.
    return ((Python-Sor "import torch; x = torch.ones(8, 8, device='cuda'); print(int((x @ x).sum()))") -eq '512')
}
function Torch-Kart-Kur {
    # Karta uyan PyTorch'u kurar; sonuç $script:kartTamam. İndirme koparsa aynı sürüm bir kez daha denenir.
    $script:kartTamam = $false
    foreach ($cu in 'cu128', 'cu128', 'cu126') {
        # Başka bir sürüm kuruluysa yalnız torch/torchvision değiştirilir; diğer paketler yerinde kalır.
        $ek = @(); if ((Torch-Cuda) -ne $null) { $ek = @('--force-reinstall', '--no-deps') }
        & $venvPython -m pip install --disable-pip-version-check @ek -c $sabit torch torchvision --index-url "https://download.pytorch.org/whl/$cu"
        if ($LASTEXITCODE -ne 0) { Yaz "$cu sürümü indirilemedi, yeniden deneniyor."; continue }
        if (Kart-Calisiyor) { $script:kartTamam = $true; return }
        Yaz "$cu sürümü bu kartla çalışmadı."
    }
    Yaz 'Ekran kartı sürümü kurulamadı; işlemci sürümü kurulacak.'
    if ((Torch-Cuda) -ne $null) {
        & $venvPython -m pip install --disable-pip-version-check --force-reinstall --no-deps -c $sabit torch torchvision --index-url 'https://download.pytorch.org/whl/cpu'
    }
}

if ($kameraKur) {
    $mevcut = Torch-Cuda
    if ($nvidia.Count -gt 0) {
        if ($mevcut -and (Kart-Calisiyor)) {
            Adim "Ekran kartı için PyTorch zaten kurulu (CUDA $mevcut)"
        } else {
            Adim 'Ekran kartıyla çalışan PyTorch kuruluyor (download.pytorch.org)'
            Torch-Kart-Kur
        }
    } elseif ($mevcut -eq $null) {
        Adim 'PyTorch (işlemci sürümü) kuruluyor'
    }
    Adim 'Kamera paketleri kuruluyor (PyPI)'
    $kameraPaketleri = @($tumPaketler | Where-Object { $_ -notmatch '^PySide6' })
    # torch yukarıda kurulduysa ultralytics onu olduğu gibi kullanır; kurulmadıysa PyPI'dan işlemci sürümünü getirir.
    & $venvPython -m pip install --disable-pip-version-check --upgrade -c $sabit @kameraPaketleri
    if ($LASTEXITCODE -ne 0) { Dur 'Kamera paketleri kurulamadı. İnternet bağlantını kontrol edip yeniden dene.' }
    $cihaz = Python-Sor "import torch; print('ekran karti: ' + torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'islemci')"
    if ($cihaz) {
        if ($cihaz -like 'ekran karti*') {
            Yaz "Kamera takibi ekran kartıyla çalışacak: $($cihaz -replace '^ekran karti: ', '')"
        } elseif ($nvidia.Count -gt 0) {
            Yaz 'PyTorch ekran kartını göremedi; kamera takibi şimdilik işlemciyle çalışır. NVIDIA sürücüsünü güncelleyip komutu yeniden çalıştırınca ekran kartına geçer.'
        } else {
            Yaz 'Kamera takibi işlemciyle çalışacak.'
        }
    }
}

# 3b. Kamera modelleri (yalnız kamera takibi kurulurken) -------------------------------------------------------------
# Uygulama modelleri kendisi indirmez (güvenlik gereği yalnız yerel dosyayı açar). Kamera takibi kurulurken varsayılan
# ayarların istediği üç model resmî adreslerinden takipkamera klasörüne indirilir (toplam yaklaşık 250 MB).
if ($kameraKur) {
    Adim 'Kamera modelleri indiriliyor'
    # Adres (sabit sürüm) ve SHA-256 tek kaynaktan: takipkamera\model_karmalari.json (uygulama da açmadan önce denetler)
    $karmaDosyasi = Join-Path $Klasor 'takipkamera\model_karmalari.json'
    $modeller = (Get-Content -LiteralPath $karmaDosyasi -Raw -Encoding UTF8 | ConvertFrom-Json).modeller
    function Karma([string]$yol) { return (Get-FileHash -LiteralPath $yol -Algorithm SHA256).Hash.ToLowerInvariant() }
    foreach ($m in $modeller.PSObject.Properties) {
        $ad = $m.Name; $adres = $m.Value.adres; $beklenen = ([string]$m.Value.sha256).ToLowerInvariant()
        $hedef = Join-Path $Klasor "takipkamera\$ad"
        if (Test-Path $hedef) {
            if ((Karma $hedef) -eq $beklenen) { Yaz "$ad zaten var (özet doğru)."; continue }
            Yaz "$ad beklenen dosya değil (SHA-256 uymuyor); yeniden indirilecek."
            Remove-Item -LiteralPath $hedef -Force
        }
        Yaz "$ad indiriliyor: $adres"
        try {
            Invoke-WebRequest -Uri $adres -OutFile "$hedef.indiriliyor" -UseBasicParsing
            $gercek = Karma "$hedef.indiriliyor"
            if ($gercek -ne $beklenen) {
                Remove-Item -LiteralPath "$hedef.indiriliyor" -Force -ErrorAction SilentlyContinue
                Yaz "$ad indirildi ama SHA-256 uymuyor ($gercek); dosya silindi, kullanılmayacak."
                continue
            }
            Move-Item -Path "$hedef.indiriliyor" -Destination $hedef -Force
        } catch {
            Remove-Item -Path "$hedef.indiriliyor" -Force -ErrorAction SilentlyContinue
            Yaz "$ad indirilemedi; kamera sayfası eksik modeli söyler. Komutu daha sonra yeniden çalıştırabilirsin."
        }
    }
}

# 4. Başlat menüsü ve açılış ----------------------------------------------------------------------------------
Adim 'Başlat menüsüne ekleniyor'
Push-Location $Klasor
try {
    & $venvPython -X utf8 -m core.baslat_kisayolu
    if ($LASTEXITCODE -ne 0) { Yaz 'Kısayol eklenemedi; uygulama ilk açılışta yeniden dener.' }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "Carbon hazır. Başlat menüsünde 'Carbon' olarak bulursun." -ForegroundColor Green
Yaz "Klasör: $Klasor  (verilerin buradaki derslik.db dosyasında)"
Yaz 'Güncellemek için aynı komutu yeniden çalıştırman yeterli.'

if (-not $Acma) {
    $pythonw = Join-Path $Klasor '.venv\Scripts\pythonw.exe'
    Start-Process -FilePath $pythonw -ArgumentList ('"' + (Join-Path $Klasor 'baslat_sessiz.pyw') + '"') -WorkingDirectory $Klasor
}
