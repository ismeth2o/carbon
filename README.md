# Carbon

Ders çalışmanı takip eden bir masaüstü uygulaması (PySide6). Dersleri ve haftalık programı tanımlarsın, çalışma ve mola sürelerini sayaçla izlersin, günlük istatistiklerini görürsün.

Bu sürümde uygulama "bekçi" gibi değil, yanında oturan bir çalışma arkadaşı gibi davranır: her açılışta tek bir adım önerir, hedefini son haftalarına göre gerçekçi tutar, kötü günde seni suçlamaz. Neler değiştiği için [DEGISIKLIKLER.md](DEGISIKLIKLER.md), nasıl kullanılacağı için [docs/KULLANIM.md](docs/KULLANIM.md) dosyasına bak.

![Ana menü: sayaç, günlük hedef ve mola bakiyesi](docs/gorseller/ana-menu.png)

| Haftam | İstatistikler |
|---|---|
| ![Haftam: son yedi günün özeti](docs/gorseller/haftam.png) | ![İstatistikler: günün çalışma yoğunluğu](docs/gorseller/istatistikler.png) |

Görsellerdeki dersler ve süreler örnektir.

## Hızlı kurulum (Windows)

PowerShell'i aç (yönetici olarak açmana gerek yok), şu satırı yapıştırıp Enter'a bas:

```powershell
irm https://raw.githubusercontent.com/ismeth2o/carbon/main/install.ps1 | iex
```

Betik ([install.ps1](install.ps1)) şunları yapar:

1. Python 3.10, 3.11 ya da 3.12 arar. Yoksa sorar; onay verirsen winget ile Python 3.11'i yalnız senin kullanıcın için kurar.
2. Carbon'un kodunu bu depodan alır (git kuruluysa `git clone`, değilse ZIP), önce geçici bir klasöre açar ve
   `%LOCALAPPDATA%\Programs\Carbon` klasörüne kopyalar. Kopya yarıda kalırsa (açık kalan bir dosya, antivirüs)
   değişen dosyalar eski hâline döner; yarı yeni yarı eski bir kurulum kalmaz.
3. O klasörde ayrı bir Python ortamı (`.venv`) kurar ve gereken paketleri PyPI'dan indirir.
4. **Kamera takibinin de kurulup kurulmayacağını sorar** (E/H). "E" dersen ve bilgisayarında NVIDIA ekran kartı
   varsa, kamera takibi ekran kartıyla çalışsın diye PyTorch'un CUDA sürümünü kurar; kart yoksa işlemci sürümünü
   kurar. Sonra kamera paketlerini (OpenCV, MediaPipe, Ultralytics) ve üç modeli (YOLO11 telefon ve duruş,
   MediaPipe el) resmî adreslerinden `takipkamera` klasörüne indirir. Ek indirme ekran kartıyla yaklaşık 3-4 GB,
   işlemciyle yaklaşık 1 GB. "H" dersen yalnız uygulama kurulur.
5. Başlat menüsüne "Carbon" kısayolunu ekler ve uygulamayı açar.

Yönetici izni istemez, yürütme ilkesini (ExecutionPolicy) değiştirmez. İndirme yalnız GitHub'dan, PyPI'dan,
(kamera takibinde) PyTorch'un kendi deposundan (download.pytorch.org) ve Google'ın MediaPipe model deposundan, bir de
(Python yoksa, onayınla) winget üzerinden python.org'dan yapılır.

- **Güncellemek:** aynı satırı yeniden çalıştır. Yalnız kod dosyaları yenilenir; `derslik.db` ve ayarların yerinde kalır.
  Çalıştırmadan önce Carbon'u tepsideki simgeden kapat.
- **Belirli bir sürümü kurmak ve doğrulamak:** `-Surum <etiket>` o sürümü kurar. Kodun beklenen sürüm olduğunu
  denetlemek için git ile `-Commit <40 haneli commit>`, ZIP ile `-Sha256 <arşivin özeti>` ver; uymazsa hiçbir
  dosyaya dokunulmadan durur. Kurulan sürüm klasördeki `.carbon_surum.txt` dosyasına yazılır.
- **Depo gizliyse:** tek satırlık komut çalışmaz (GitHub gizli depodaki dosyaları girişsiz vermez; kurulum bunu
  "404" olarak söyler). [Git for Windows](https://git-scm.com/download/win) kur (`winget install --id Git.Git`),
  sonra yeni bir PowerShell penceresinde:

  ```powershell
  git clone https://github.com/ismeth2o/carbon.git $env:TEMP\carbon-kaynak
  & ([scriptblock]::Create((Get-Content $env:TEMP\carbon-kaynak\install.ps1 -Raw -Encoding UTF8))) -Kaynak $env:TEMP\carbon-kaynak
  ```

  git, GitHub hesabınla giriş ister. Güncellemek için önce `git -C $env:TEMP\carbon-kaynak pull`, sonra ikinci satır.
  Telefondaki **Sürümü güncelle** de Releases sayfası gizli depoda yalnız GitHub'a giriş yapmış hesapla açılır.
- **Kamera takibini sonradan eklemek ya da sormadan kurmak:** uygulama modelleri kendisi indirmez, kurulum indirir.
  Soru sorulmadan kamerayla kurmak için `-Kamera`, kamerasız kurmak için `-KameraYok` ver:

  ```powershell
  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/ismeth2o/carbon/main/install.ps1))) -Kamera
  ```

  Kamera takibi bir kez kurulduysa sonraki güncellemeler onu da günceller. PyTorch ekran kartını göremezse kurulum
  bunu söyler; NVIDIA sürücüsünü güncelleyip komutu yeniden çalıştırınca ekran kartına geçer.
- **Kaldırmak:** Ayarlar'dan "Windows açılışında başlat"ı kapat, sonra `%LOCALAPPDATA%\Programs\Carbon` klasöründe
  `.venv\Scripts\python -m core.baslat_kisayolu --kaldir` çalıştır ve klasörü sil. Verilerin bu klasördeki
  `derslik.db` dosyasındadır; silmeden önce saklamak istersen kopyala.

## Telefon uygulaması (Android)

Carbon'un Android uygulaması Android 13 ya da daha yenisinde çalışır. Releases sayfasında henüz sürüm yoksa uygulamayı
[telefon/README.md](telefon/README.md) dosyasındaki adımlarla kendin derleyebilirsin.

1. Telefonda bu deponun [Releases sayfasını](https://github.com/ismeth2o/carbon/releases/latest) aç.
2. **Assets** altındaki `carbon.apk` dosyasını indir ve aç.
3. Android tarayıcının uygulama kurmasına izin isteyebilir. İzin verip **Yükle**'ye dokun. Kurulumdan sonra bu izni
   Ayarlar › Uygulamalar › tarayıcın › Bilinmeyen uygulamaları yükle bölümünden kapatabilirsin.
4. İsteğe bağlı: dosyanın bozulmadığını görmek için yanındaki `carbon.apk.sha256` ile karşılaştırabilirsin.

Sonraki sürümleri uygulamanın içinden kurarsın: **Ayarlar › Sürümü güncelle** aynı sayfayı açar. Android güncellemeyi
yalnız aynı imzalı Carbon'un üzerine kurar; verilerin silinmez.

Telefonu bilgisayardaki Carbon'la eşleştirmek için [docs/KULLANIM.md](docs/KULLANIM.md) dosyasına bak.

## Elle kurulum (geliştirenler için)

Gereksinimler: Windows ve Python 3.11 (`python` komutu PATH'te olmalı). Proje klasöründe PowerShell aç:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -c requirements-sabit.txt -r requirements.txt
```

`requirements.txt` ne gerektiğini söyler: PySide6 (uygulama), opencv-python / mediapipe / ultralytics (yalnız isteğe
bağlı kamera takibi), pytest (yalnız testler).
`requirements-sabit.txt` kurulacak sürümleri sabitler (PySide6 tam sürüm; kamera paketleri uyumlu sürüm hattı);
`install.ps1` ve CI aynı dosyayı kullanır. Kamera modelleri (`yolo11x.pt`, `yolo11x-pose.pt`, `hand_landmarker.task`)
sabit sürümlü adresten indirilir ve `takipkamera/model_karmalari.json`'daki SHA-256 ile denetlenir: uygulama özeti
uymayan bilinen modeli açmaz. Model eklerken ya da güncellerken dosyanın adresini ve özetini o dosyada birlikte değiştir.

> `baslat.bat` önce proje klasöründeki `.venv\Scripts\python.exe`'yi (kurulum betiğinin kurduğu sanal ortam) kullanır; o yoksa PATH'teki `python` komutuna düşer. Elle kurulumda sanal ortamı `.venv` adıyla oluşturmazsan paketler PATH'teki `python` için kurulu olmalı.

## Çalıştırma

- **`baslat.bat`**: çift tıkla. Konsol penceresi açar, hata varsa orada görürsün.
- **`baslat_sessiz.pyw`**: konsolsuz başlatır. Windows açılışında otomatik başlatma bunu kullanır.
- Elle: `python -m app.main`
- **Başlat menüsü:** uygulama ilk açılışta Başlat menüsüne "Carbon" kısayolunu ekler. Elle eklemek ya da yenilemek için `python -m core.baslat_kisayolu`, masaüstüne de koymak için `python -m core.baslat_kisayolu --masaustu`, ikisini de kaldırmak için `python -m core.baslat_kisayolu --kaldir`.

Aynı anda tek pencere açılır. İkinci kez başlatırsan açık olan pencere öne gelir.

## Klasör yapısı

| Klasör | İçeriği |
|---|---|
| `app/` | Giriş noktası (`main.py`): tek örnek kilidi, hata kaydı, açılış |
| `core/` | Arayüzden bağımsız çekirdek: oturum makinesi, olay yolu, durum API'si, eklenti yükleyici, mantıksal gün, otomatik başlatma |
| `services/` | İş mantığı: çalışma, mola, aşım, borç, hedef, kapanış, ders dengesi, program, istatistik, bildirim |
| `database/` | Veritabanı bağlantısı, şema, depolar; yeni tablolar `database/ekler/` altında |
| `settings/` | Ayar yöneticisi ve varsayılan ayarlar (`manager.py`) |
| `ui/` | Pencere, sayfalar (`ui/pages/`, ana ekran `ui/pages/ana/`), pencereler (`ui/dialogs/`), tepsi, mini pencere, tasarım tokenları |
| `eklentiler/` | Eklentiler: `site_engeli`, `telefon_esitleme`, `oyun_engelleyici`, `koc` ve iki işlevsiz örnek iskelet (`_ornek_*`) |
| `araclar/` | Geliştirici araçları: `yedekle.py` (proje yedeği), `veri_birlestir.py`, `sir_tarama.py` (sır taraması), `paylasim_disa_aktar.py` (paylaşım kopyası), `esitleme_deneme_istemci.py` (telefon eşitleme deneme istemcisi), `saldiri/` (saldırı benzetimi; kullanıcı kurulumuna kopyalanmaz) |
| `koc/` | Koç asistanının geliştirme önerilerini bıraktığı klasör (`koc/oneriler/gelen`, `koc/oneriler/islenen`) |
| `takipkamera/` | İsteğe bağlı kamera takibi ve model dosyaları |
| `docs/` | Belgeler: `KULLANIM.md`, `EKLENTI_REHBERI.md` |
| `tests/` | Otomatik testler |
| `telefon/` | Android uygulaması (Kotlin, Jetpack Compose) |

Kökteki diğer dosyalar: `OPUS_PLAN.md` (geliştirme planı), `CLAUDE.md` (geliştirici kuralları), `ui/TASARIM.md` (tasarım rehberi).

## Veriler nerede

- `derslik.db` (proje klasörü): tüm kayıtların ve ayarların olduğu veritabanı. Bu sürüm kendi kopyasını kullanır; diğer sürümlerle paylaşılmaz.
- `calendar_data.db`: takvim verileri.
- `veri_aktarim/`: Koç eklentisinin Beyin köprüsü açıksa günlük özetin yerel kopyası (kod `beyin_koprusu.py` içinde; dosya ilk aktarımda oluşur).
- `kayitlar/carbon.log`: çalışma sırasındaki hata kaydı (boyut sınırlı, dönen dosya). Sorun bildirirken bu dosyaya bak.

`derslik.db` yoksa uygulama tabloları kendisi kurar. Yedek için [docs/KULLANIM.md](docs/KULLANIM.md) içindeki "Yedekler" bölümüne bak.

## Testler

```powershell
$env:QT_QPA_PLATFORM='offscreen'; python -m pytest -q -p no:cacheprovider
```

Pencere açmaz. GitHub'da (`.github/workflows/pc-test.yml`) Linux işi her dala her gönderimde ve her PR'da koşar;
Windows işinin tamamı PR'da, `main`'e gönderimde, her gece ve elle koşar; `main` dışındaki dallara her gönderimde ayrıca
kısa bir Windows işi yalnız SYSTEM site yardımcısının testlerini (PowerShell 5.1) koşar. Linux'ta da koşar:
Windows'a özgü testler (kayıt defteri, Windows CNG/DPAPI, PowerShell 5.1, `tasklist`) ve opencv isteyen kamera
testleri orada atlanır; PySide6 yoksa Qt testleri toplama hatası vermeden atlanır. Hızlı koşu için `-m "not yavas"`
eklenebilir. Testler gerçek `derslik.db` dosyasına yazmaz.

### Kalıcı eski adlar ("Opus")

Uygulamanın eski adı "Opus Sayaç" idi. Görünen her yerde ad Carbon'dur; ama bazı **kalıcı kimlikler** bilerek eski
adla kalır, çünkü değiştirmek kurulu sistemlerde göç gerektirir ve yarım kalan bir göç engeli ya da verileri bozar:

- Site engeli: Windows zamanlanmış görevi ve klasörü `OpusSiteEngel`, yardımcı betik `opus_site_yardimci.ps1`,
  hosts dosyasındaki blok işaretleri `# OPUS-BEGIN` / `# OPUS-END` (eski adla yazılmış bloğu yeni sürüm de bulup
  kaldırabilmeli).
- Şifreli veriler: Koç API anahtarının DPAPI ek entropisi `opus-sayac-koc-saglayici-v1`, telefon eşleştirme türetme
  etiketleri (`opus-v2-...`), telefondaki şifreli dosya adları (`opus_esitleme_v2`, `opus_engel_saat`); değişirse kayıtlı
  anahtar ve eşleşme çözülemez.
- Eşitleme protokolünün başlıkları (`X-Opus-*`): eski telefon sürümleriyle uyum.
- Telefon uygulamasının Kotlin paket adı (`com.opus.sayac`) ve iç tema/sınıf adları (`OpusRenk`, `OpusYazi` ...);
  uygulama kimliği (applicationId) Carbon'dur.
- PC arayüz ayarlarının Windows kayıt defteri deposu `QSettings("DersTakipOpus", "Arayuz")`.
- Geliştirici ortam değişkenleri ve araçlar: `OPUS_TEMA` (testlerde tema), `OPUS_KOD` / `OPUS_ANAHTAR` (eşitleme deneme
  istemcisi), `opus_surumler` (yedek klasörü), Koç'un Beyin dosyalarındaki `generated_by: ders-takip-opus` başlığı.

Yeni kodda bu adları yeniden kullanma; yeni kalıcı kimlik (ayar deposu, dosya, protokol adı) gerekiyorsa `carbon` ile
başlat.

### Kod içi adlar

- Dil: ilk sürümden kalan modüller ve yöntemler İngilizce adlıdır (`courses_page.py`, `breaks_page.py`,
  `_start_session`); sonradan yazılanlar Türkçedir (`haftalik_page.py`, `molalar_bilesenler.py`, `_niyet_iste`). Eski
  adlar içe aktarma yolları, eklenti kancaları ve testler bunlara bağlı olduğu için yeniden adlandırılmaz; yeni kod
  Türkçe adlandırılır.
- Kayıtçılar (logging): uygulama kodu `derstakip.` ile başlayan sabit bir ad kullanır: arayüz modül yolunu
  (`derstakip.ui.pages.main_page`), eklentiler `derstakip.eklenti.<kimlik>`'i, çekirdek `derstakip.<konu>`'yu.
  `carbon.*` yalnız kayıt altyapısınındır (`core/gunluk_kaydi.py`: yakalanmamış hata, Qt iletileri, standart çıktı).
  `tests/test_statik_tarama.py` arayüz ve eklenti kayıtçılarını denetler.

## Belgeler

- [docs/KULLANIM.md](docs/KULLANIM.md): adım adım kullanım, eklentiler, yedek, sorun giderme
- [DEGISIKLIKLER.md](DEGISIKLIKLER.md): bu sürümde ne değişti
- [docs/EKLENTI_REHBERI.md](docs/EKLENTI_REHBERI.md): eklenti yazmak isteyenler için
- [ui/TASARIM.md](ui/TASARIM.md): renk ve yerleşim kuralları
- [OPUS_PLAN.md](OPUS_PLAN.md): plan ve alınan kararlar


## Lisans

Carbon özgür yazılımdır: [GNU Affero Genel Kamu Lisansı 3.0 (AGPL-3.0)](LICENSE) ile dağıtılır. Kullanabilir,
değiştirebilir ve paylaşabilirsin; değiştirip başkalarına verirsen ya da ağ üzerinden sunarsan kaynak kodunu da aynı
lisansla açman gerekir. Kullanılan dış paketler ve lisansları: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
