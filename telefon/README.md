# Carbon telefon uygulaması: kurulum

## Günlük kullanım için kurulum (önerilen)

Telefon USB hata ayıklamayla bağlıyken, PowerShell'de `telefon` klasöründe:

```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew installYayin
```

`installYayin` uygulamanın **hata ayıklanamaz** (release) yapısını kurar. Debug yapıda bilgisayardan
`adb shell run-as` ile engelin ve ders kayıtlarının dosyaları okunup değiştirilebiliyordu; bu yapıda olmaz.

- **Anahtar (bir kez):** `installYayin` yerel bir imza anahtarı ister (`telefon/yerel-imza.properties`); yoksa ne
  yapılacağını yazıp durur. Eskiden anahtar yoksa bu bilgisayarın Android debug anahtarı kullanılıyordu; ama aynı
  anahtarla imzalı debug yapı (`installDebug`) uygulamanın üzerine kurulup `run-as` yeniden açılabildiği için koruma boşa
  çıkıyordu. Geçiş bir kez:

  ```powershell
  # 1) Uygulamada bilgisayarla eşitle (gönderilmemiş ders kalmasın).
  .\gradlew yerelAnahtarUret                 # telefon/yerel-imza.jks + yerel-imza.properties (git'e girmez)
  & "$env:ANDROID_HOME\platform-tools\adb" uninstall com.carbon.sayac   # imza değişti: telefondaki veri silinir
  .\gradlew installYayin
  # 4) Uygulamada bilgisayarla yeniden eşleştir.
  ```

  Bundan sonra `installYayin` hep aynı anahtarla, verilerin üzerine kurar. `telefon/yerel-imza.jks` ve
  `telefon/yerel-imza.properties` dosyalarını yedekle: kaybolursa yine kaldırıp kurmak gerekir. GitHub'daki "Sürümü
  güncelle" yayını da bu anahtarla imzalanmalı (`CARBON_IMZA_ANAHTARI` = jks dosyasının base64'ü, `CARBON_IMZA_SIFRESI`,
  `CARBON_IMZA_ADI` = `carbon`). Kendi anahtarınla kurulmuşken debug yapı (`installDebug`) uygulamayı silmeden
  kurulamaz; bu da "debug kurup kayıtları değiştirme" yolunu kapatır.
- **Bilerek eski yol (zayıf koruma):** `.\gradlew installYayin -Pcarbon.debugAnahtariylaYayin=true` bu bilgisayarın debug
  anahtarıyla imzalar (bugüne dek kurulmuş uygulamanın üzerine, veri silmeden).
- **Sürüm numarası** son commit'in zamanından gelir (bilgisayar saatinden değil): aynı commit'ten iki yapı aynı numarayı
  taşır, Android yine üzerine kurar.

## Geliştirme

`.\gradlew installDebug` geliştirme içindir (hata ayıklanabilir). Birim testler: `.\gradlew birimTest`. VPN süzgecinin gerçek Android testi (açık bir öykünücü ister, telefonda çalışmaz): `.\gradlew vpnCihazTesti`.

## Bilinen sınırlar

- Telefondaki site engeli DNS'i süzer. Bilinen genel DNS sunucularına (8.8.8.8, 1.1.1.1 ...) giden sorgular da
  süzülür, onlara şifreli DNS (DoH/DoT) bağlantıları kesilir; ama listede olmayan bir sunucuyla kendi şifreli DNS'ini
  kuran uygulama (IPv4 ya da IPv6 adresli) ya da başka bir VPN engeli aşabilir. Bilinen çözücülerin IPv6 adresleri de
  süzülür.
