# Üçüncü taraf yazılımlar ve lisansları

## Carbon'un kendi lisansı

Carbon (bilgisayar ve telefon uygulaması) **GNU Affero Genel Kamu Lisansı 3.0 (AGPL-3.0)** ile dağıtılır; tam metin
depo kökündeki `LICENSE` dosyasındadır. Kullanabilir, değiştirebilir ve paylaşabilirsin. Değiştirip başkalarına verirsen
ya da ağ üzerinden sunarsan, kaynak kodunu da aynı lisansla açman gerekir. Garanti yoktur.

Aşağıdaki liste, kullanılan dış paketleri, lisanslarını ve dağıtırken yerine getirilmesi gerekenleri kayıt altına alır. Hiçbir paketin kaynak kodu bu
depoya kopyalanmamıştır (tek istisna: Gradle sarmalayıcısı, aşağıda). Sürümler 17 Aralık 2026 itibarıyladır.
Bu dosya uygulamaların içinden de okunur: bilgisayarda **Ayarlar › Genel › Uygulama › Açık kaynak lisansları**, telefonda
**Ayarlar › Açık kaynak lisansları** (telefon ekranı telefonun kendi paketlerini ve Apache-2.0 özetini gösterir).

Özet: kısıtlayıcı (copyleft) lisans iki yerde var. **Ultralytics YOLO (AGPL-3.0)** ve **PySide6/Qt (LGPL-3.0)**.
Carbon'un kendisi AGPL-3.0 olduğu için ikisiyle de uyumludur; dağıtırken aşağıdaki "Dağıtırsan" bölümüne bakın.

## Bilgisayar uygulaması (Python)

| Paket | Sürüm | Lisans | Nerede | Not |
|---|---|---|---|---|
| Python | 3.11 | PSF-2.0 | çalışma ortamı | |
| PySide6 + shiboken6 (Qt for Python) | 6.12 | LGPL-3.0 (ya da GPL-2.0/3.0, ya da ticari) | arayüzün tamamı | Değiştirilmeden pip ile kullanılıyor. |
| Qt 6 (PySide6 ile gelir) | 6.12 | LGPL-3.0 | arayüz | |
| opencv-python | ≥ 4.8 | Apache-2.0 | takipkamera/ | Tekerlek paketi FFmpeg (LGPL-2.1) ve Qt (LGPL-3.0) içerebilir. |
| mediapipe | ≥ 0.10 | Apache-2.0 | takipkamera/ (el, duruş) | |
| MediaPipe modelleri (hand_landmarker, pose_landmarker `.task`) | latest | Apache-2.0 | depoda yok; kurulumda kamera takibi seçilince `install.ps1` indirir | |
| ultralytics | ≥ 8.0 | **AGPL-3.0** (ya da Ultralytics Enterprise) | takipkamera/ (telefon ve duruş algılama) | Kamera sayfası ayrı süreçte çalıştırır. |
| YOLO11 model ağırlıkları (`yolo11*.pt`) | 11 | **AGPL-3.0** | depoda yok (.gitignore); kurulumda kamera takibi seçilince `install.ps1` indirir | |
| PyTorch (torch, torchvision) | kurulumda | BSD-3-Clause | takipkamera/ | NVIDIA kart varsa CUDA sürümü download.pytorch.org'dan kurulur; NVIDIA CUDA çalışma kitaplıkları kendi lisanslarıyla gelir. |
| NumPy | ultralytics/opencv ile gelir | BSD-3-Clause | takipkamera/, testler | |
| pytest | ≥ 7.0 | MIT | yalnız testler | Uygulamaya girmez. |
| Claude Code (claude.exe) | kullanıcının kurulumu | Anthropic ticari koşulları | Koç eklentisi dışarıdan çağırır | Depoda yok, uygulamayla dağıtılmaz; her kullanıcının kendi kurulumu ve hesabı gerekir. |

## Telefon uygulaması (Android, Kotlin)

Sürümler `telefon/gradle/libs.versions.toml` içinde sabittir. Hepsi Google (AndroidX) ve JetBrains (Kotlin) resmî yapıtlarıdır.

| Paket | Sürüm | Lisans |
|---|---|---|
| Jetpack Compose BOM (ui, foundation, material3) | 2026.09.00 | Apache-2.0 |
| androidx.activity:activity-compose | 1.12.4 | Apache-2.0 |
| kotlinx-coroutines-android | 1.11.0 | Apache-2.0 |
| Kotlin standart kütüphanesi ve derleyici eklentisi (compose) | 2.5.0 | Apache-2.0 |
| Android Gradle Plugin | 9.5.3 | Apache-2.0 |
| Gradle ve sarmalayıcı (`gradle-wrapper.jar`, depoda) | 9.9.3 | Apache-2.0 |

AndroidX'in geçişli bağımlılıkları (androidx.core, lifecycle, annotation, collection, JetBrains annotations, JSpecify,
Guava listenablefuture vb.) de Apache-2.0'dır.

## Görseller ve yazı tipleri

- `assets/icons/chevron-down.svg`, `chevron-up.svg`: projenin kendi çizdiği tek çizgilik oklar (16 Aralık 2026'da
  yeniden çizildi; dış simge kütüphanesinden alınmadı).
- `assets/icons/carbon.ico`: uygulama simgesi; telefondaki `ic_uygulama.xml` ile aynı, projenin kendi çizimi.
- Bilgisayar arayüzündeki diğer simgeler (`eklentiler/site_engeli/simgeler.py`, `ui/kenar_menu.py` vb.): uygulamanın
  kendi tasarım belgesinden çizilmiş SVG yolları.
- Telefon simgeleri (`ui/Simgeler.kt`): uygulamanın kendi tasarım dosyalarından çizilmiş yollar; dış simge kütüphanesi yok.
- Yazı tipi dosyası depoda yok; iki uygulama da işletim sisteminin yazı tiplerini kullanır (ör. Windows'un Consolas ve
  Cascadia Mono'su yalnız adıyla istenir, dosyası dağıtılmaz).
- `docs/gorseller/*.png`: uygulamanın kendi ekran görüntüleri (örnek veriyle).
- Ses ve model dosyası depoda yok. Kamera modellerini uygulama kendisi indirmez; kurulum betiği kamera takibi seçilince resmî adreslerinden indirir (yukarıdaki tablo).
- Başka şirketlerin logosu ya da markalı görseli kullanılmaz.

## Dış hizmetler (lisans değil, kullanım koşulları)

- **YouTube altyazısı (Koç, `eklentiler/koc/altyazi.py`):** kullanıcının kendi mesajındaki videonun altyazısını
  YouTube'un resmî olmayan uç noktasından okur. Kişisel kullanımda sorun çıkması beklenmez; ancak uygulama herkese
  açılırsa bu yöntem YouTube kullanım koşullarıyla çelişebilir. Açmadan önce bu özelliğin kapatılması ya da kaldırılması
  önerilir (sahibinin kararı).
- **YouTube RSS (Seriler, `services/seri_servisi.py`):** YouTube'un herkese açık RSS akışlarını okur.
- **Claude Code / yapay zekâ hizmetleri:** her kullanıcı kendi hesabını ve anahtarını kullanır; uygulamayla hiçbir
  anahtar ya da model dosyası dağıtılmaz.

## Dağıtırsan (başkasına verirsen) yapılması gerekenler

1. **Ultralytics / YOLO (AGPL-3.0):** Carbon'un kendisi de AGPL-3.0 olduğu için ek bir şey gerekmez: kaynak kodu
   herkese açık depoda durduğu sürece bu yükümlülük karşılanır. Dağıttığın her sürümün kaynağı (aynı commit) depoda
   bulunmalıdır.
2. **PySide6 / Qt (LGPL-3.0):** dağıtımda Qt kütüphanelerinin değiştirilebilir kalması (ayrı DLL olarak gelmesi), LGPL
   metninin ve Qt'nin telif bildiriminin eklenmesi gerekir. pip ile kurulan hâli buna zaten uyar.
3. **Apache-2.0 paketleri (telefon uygulaması, MediaPipe, OpenCV):** APK ya da program başkasına verilirse lisans metni
   ve telif bildirimleri uygulamayla birlikte verilmelidir. Bunun için iki uygulamaya da "Açık kaynak lisansları"
   ekranı eklendi (16 Aralık 2026).
4. **BSD / MIT paketleri:** dağıtımda telif bildirimi ve lisans metni eklenir.
5. **Carbon (AGPL-3.0):** APK'yı ya da programı paylaşırken `LICENSE` dosyası ve kaynak kodun adresi birlikte verilir.
   GitHub Releases sayfası aynı depoda olduğu için bu kendiliğinden sağlanır.

Lisans metinlerinin tam hâlleri: https://www.apache.org/licenses/LICENSE-2.0 · https://www.gnu.org/licenses/lgpl-3.0.html ·
https://www.gnu.org/licenses/agpl-3.0.html · https://opensource.org/license/bsd-3-clause · https://opensource.org/license/mit

Bu liste hukuki danışmanlık değildir; uygulamayı herkese açmadan ya da satmadan önce bir uzmana danışılması önerilir.
