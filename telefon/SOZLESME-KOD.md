# Opus Sayaç Android — kod sözleşmesi

Kotlin + Jetpack Compose, tek modül `:app`, paket `com.opus.sayac`. minSdk 33 (kullanıcının tek cihazı Android 13,
Redmi Note 12 Pro; daha eski sürüm uyumluluk kodu yazılmasın diye), targetSdk/compileSdk 37 (güncel kararlı).
Release'de küçültme açık (`isMinifyEnabled` + `isShrinkResources`).

Üst belgeler: `docs/sozlesme-esitleme.md` (PC ağ sözleşmesi; tasarım gerekçesi `docs/kripto-v2-tasarim.md`). Eski
tasarım notları (`sozlesme-final.md`, `spec-T1.md`, `spec-T2.md`) depoda değil, `.calisma/2026-12-06-telefon-uygulamasi/`.

## Paket sahipliği (paralel çalışma)
Her kodcu YALNIZ kendi paketine yazar. Ortak dosyalarda değişiklik gerekiyorsa yapmaz, yöneticiye bildirir.

| Paket (`app/src/main/kotlin/com/opus/sayac/…`) | Sahibi | İçerik |
|---|---|---|
| `ui/` (+ `ui/tema/`) | kodcu-android-ui | Ana sayfa (sayaç, ders seçimi, başlat/duraklat/mola/durdur), Program (`ui/program/`: haftalık program sekmesi), İstatistik, Engel, Ayarlar, eşleştirme ekranı, widget, bildirim görünümü |
| `ag/` | kodcu-android-ag | `EsitlemeIstemcisi` gerçeği (`WifiEsitleme`): UDP keşif, ham soket HTTP/1.1 (düz HTTP politikasına takılmaz; içerik AES-GCM mühürlü), kripto v2, Android Keystore, kendi küçük JSON okuyucu/yazıcısı |
| `engel/` | kodcu-android-engel | `OpusVpnServisi` (yalnız DNS süzgeci), `EngelDenetleyici` gerçek uygulaması, ön plan bildirimi |
| `veri/`, `veri/sahte/` (yalnız `src/debug`: gösterim ve testler; yayın APK'sına girmez), `OpusUygulama.kt`, `AnaEtkinlik.kt`, manifest, Gradle dosyaları, `res/values` | yönetici / iskelet | Ortak arayüzler, veri sınıfları, sahteler, bağımlılık bağlama, `veri/OrtakBildirim` (tek bildirim yuvası) |
| `arkaplan/` | yönetici (Aşama 2) | `EsitlemeIsi`: uygulama kapalıyken JobScheduler ile ~15 dk'da bir eşitleme. Tek istisna olarak `ui.UiKapsami.gercek` ile ui'nin `Esitleyici`'sini kullanır (eşitleme kilidi tek kalsın diye) |

- Paketler birbirini doğrudan çağırmaz; yalnız `veri/` arayüzleri üzerinden konuşur. Somut sınıfları
  `OpusUygulama.onCreate()` bağlar (DI kütüphanesi yok). ui: `(application as OpusUygulama).esitleme` vb.
- `YerelDepo` gerçeği `veri/KaliciYerelDepo`: SharedPreferences `opus_depo` (dersler, son eşitleme, tercihler, site
  hedefleri, haftalık program önbelleği `program_onbellek` son 8 hafta, günün molaları), `opus_suren` (süren oturum,
  `commit`; yedek/aktarım dışı) ve `files/oturumlar.txt` (oturum kuyruğu, tur 2: AtomicFile, satır başına bir oturum,
  ilk gerekince Dispatchers.IO'da okunur, her değişiklikte IO'da eşzamanlı yazılır; eski `opus_depo` `oturumlar`
  anahtarı ilk okumada buraya taşınır). Sıra kuralı: biten oturum kuyruğa diske indikten SONRA süren kayıt silinir.
  PC durum/engel önbelleği yalnız bellekte. `SahteYerelDepo` (src/debug) aynı gövdeyi bellek saklamasıyla kullanır.
- Renk hex'leri YALNIZ `ui/tema/Renkler.kt` içinde; yazı ölçüleri `ui/tema/Yazi.kt` (`OpusYazi`), yarıçaplar `OpusSekil`.

## Arayüzler (`veri/Arayuzler.kt`, veri sınıfları `veri/Modeller.kt`)
- `EsitlemeIstemcisi`: `baglanti`, `kesfet()`, `eslestir(adres, kod, cihazAdi)`, `eslesmeyiOnayla()` (telefonda "Tamam";
  doğrulama kodu yalnız telefonda görünür, kullanıcı PC kartına yazar; anahtar ancak bununla kalıcı), `eslesmeyiIptal()` ("Vazgeç"/geri/çıkış), `eslesmeyiKaldir()`, `durumAl()` (`GET /v2/durum`),
  `engelAl()` (`GET /v2/engel`), `oturumlariGonder()` (`POST /v2/oturumlar`; böler, gönderildi işaretini kendisi koyar),
  `elleEngel()`, `simdiEsitle(): AgSonucu<EsitlemeOzeti>`, `programAl(hafta)` (`GET /v2/program[?hafta=YYYY-MM-DD]`;
  önbelleğe yazar; `simdiEsitle` bu haftayı da alır, hatası eşitlemeyi bozmaz), `programDuzenle(istek)` (`POST /v2/program`;
  YENİDEN GÖNDERİLMEZ). Hepsi `AgSonucu<T>` döner, istisna sızdırmaz.
- Haftalık program (`veri/Program.kt`): kurallar PC'de (`services/program_uzak.py`, PC Program sayfasıyla aynı
  `ProgramServisi` yöntemleri); telefon yalnız ön denetim yapar (`ProgramKurallari`), PC'nin onay sorusunu / ret
  mesajını aynen gösterir, kuralı gevşetemez. Yazma PC'de isteğe bağlı `program_yazma` izni açıksa olur
  (Ayarlar › Eklentiler › Telefon; açınca PC uygulaması yeniden başlatılır), kapalıyken telefon programı yalnız gösterir.
- Çevrimdışı program düzenleme (2026-12-16; `veri/YerelProgram.kt`, `ui/YerelProgramGonderimi.kt`): PC'ye
  ulaşılamazken değişiklik telefonda sıraya girer (en çok 30; `program_kuyrugu`, `Q1` satır biçimi), önbellekteki
  haftanın üstüne bindirilir ve eşitlemede sırayla `POST /v2/program`'a gider. Gövdeye isteğe bağlı `zaman` (epoch sn,
  telefonun güvenli saati) eklenir: PC onu kendi saatine kırpar; o günden sonra PC'de değişiklik olduysa `pc_yeni`
  ile reddeder (en yeni kazanır), aynı istek zaten uygulandıysa `tamam` döner. Kurallar gevşemez; düşürme/iptal
  telefonda sorulur, PC kuralları yine uygulanır. İzin (`program_yazma`) kapalıysa sıraya da alınmaz.
- Telefonda oluşturulan ders (`/v2/dersler`): gövdeye isteğe bağlı `hedef_dk` (1..600) + `tarih` (YYYY-MM-DD) birlikte
  eklenebilir; PC yalnız tarih PC'nin bugünü ise ve gün iptal değilse o günün hedefini yükseltir (düşürmez).
- Planlı saatler (2026-12-11; `veri/PlanliSaat.kt`, PC `services/planli_saat_servisi.py`): haftanın her günü için
  ders + başlangıç–bitiş blokları (duvar saati, takvim günü). `/v2/program` gün nesnesinde isteğe bağlı `saatler`
  ([{ders_id, bas, bit}], `HH:MM`), `yapilan` ([{ders_id, dk}], yalnız bugün ve geçmiş günler) ve üstte
  `saat_kurallari` ({en_kisa_dk, en_uzun_dk, en_fazla_blok}); eski PC bunları göndermez (telefon saatleri salt okunur
  hiç göstermez, düzenlemez). Çözüm katıdır (biçim bozuksa hafta kullanılmaz). Yazma `{islem: "saat", tarih, bloklar:
  [[ders_id, "HH:MM", "HH:MM"]], imza, onay}`: PC kuralı "bu günden itibaren her hafta o gün" (geçmiş gün, çakışma,
  5 dk–12 sa, günde en çok 12 blok reddedilir; imza saatleri de kapsar). Önbellek biçimi `P2` (`P1` de okunur).
  Ana sayfa "Sıradaki / Şimdi planlı / saat geçti" kartı ve hatırlatma yalnız önbellekten okur (`yakinHaftalar`).
  Eşitleme PC'de bugün Pazar ise sonraki haftayı da alır (yarının saatleri için).
- Planlı saat hatırlatması (`ui/bildirim/PlanliHatirlatma.kt`): YENİ İZİN YOK, tam zamanlı alarm yok. Bloktan ~15 dk
  önce `setWindow(RTC_WAKEUP, 10 dk pencere)` + Doze yedeği `setAndAllowWhileIdle` (aynı alıcı; gösterilen bloğun
  başlangıcı `opus_hatirlatma` tercih dosyasında, ikinci alarm göstermez). Blok yoksa ertesi gün 00:10'da (uyandırmadan)
  yeniden bakar. Yeniden kurulma: her eşitleme (`sonEsitleme`), Program sekmesinden okuma/yazma (`UiKapsami.planSurumu`),
  tercih değişimi, cihaz açılışı / paket güncellemesi. Ders sürüyorsa ya da başlangıçtan 5 dk geçtiyse gösterilmez.
  Bildirim kanalı `planli` (varsayılan önem), kimlik 2. Dokununca `AnaEtkinlik` (açık, değişmez niyet; ekstra
  `planli_ders` + `planli_jeton`: jeton `opus_hatirlatma` tercihindeki uygulamaya özel rastgele değerle tutmazsa ya da açılış
  "Son uygulamalar"dan ise yok sayılır; yalnız sayaç duruyorsa ve ders listede varsa SEÇER, başlatmaz). "Başla" tuşu
  `PlanliHatirlatmaAlicisi` (exported=false) ile dersi seçip başlatır. Ayarlar › Planlı saatler anahtarı
  (`YerelDepo.hatirlatmaAcik`, `opus_depo` `hatirlatma_acik`, varsayılan açık).
- Saatli engel (2026-12-12; `veri/TakvimEngel.kt` saf kurallar, `engel/TakvimAlarmi.kt`, `ui/engel/TakvimKarti.kt`;
  PC `services/takvim_engel_servisi.py`, tablo `takvim_engel`): haftanın günlerine başlangıç–bitiş pencereleri
  (`gun` 0=Pzt, `bas`/`bit` gece yarısından dakika, `bit` ≤ 1440; en kısa 15 dk, günde en çok 6, girdi en çok 60).
  Pencere içinde engel kendiliğinden açıktır (`EngelNedeni.TAKVIM`; gösterim önceliği DERS > TAKVIM > ELLE;
  `durdur` takvime dokunmaz). Çizelge sürümlüdür: `[(gecerli, pencereler)]`, `t` anında `gecerli ≤ t` olan son sürüm
  (ilkinden önce ilki) geçerlidir; gün/saat sabit ofsetle (`ofset_dk`, Türkiye +180) hesaplanır, saat
  `guvenliSimdi()` ile okunur (cihaz saati ileri/geri alınsa da engel sürer). PC tek doğruluk kaynağıdır.
  **Sıkılık:** sıkılaştırma (mevcudu kapsayan istek) hemen; gevşetme (kısaltma, silme, gün çıkarma) her zaman
  ertelenir: geçit = `şimdi + 1 sa` sonrasındaki ilk yerel gece yarısı ("yarından itibaren"), o ana kadar eski ∪ yeni
  geçerli; bekleyen tarih asla öne çekilmez. Telefon PC'den gelen çizelgeyi `TakvimKurali.birlestir(eski, yeni,
  guvenliSimdi, kendiSaat)` ile alır: iki saatin erkeninden geçide (iki saatle hesaplanan geçitlerin geçi) dek eski ∪
  yeni, sonra yeni; böylece PC saati ileri/geri alınsa da, telefon yazsa da gevşetme hemen işlemez. **İki saat
  (güvenlik 2026-12-12):** `guvenliSimdi` PC'nin `simdi`sine çekildiğinden takvim ayrıca telefonun KENDİ tabanıyla
  (`EngelMerkezi` `k_duvar/k_gecen/k_acilis`; PC saati değiştirmez, yalnız duvar saati ile PC saati 2 dk içinde
  uyuşunca duvar saatine çekilir) değerlendirilir: `EngelHali.kaymaSn` = kendi − karar; pencere iki saatten birinde
  sürüyorsa sürer, alarm/zamanlayıcı ikisinin erken sınırına kurulur. Önbellek `opus_engel` içindeki engel kaydında
  (`takvim` anahtarı, `v1|ofset|izin|imza|gecerli:g-b-e,...`), PC kapalıyken de uygulanır. Kayıt ve PC cevabı YAPI
  denetiminden geçer (`TakvimKurali.yapiGecerli`: aralık, ≥ 15 dk, sürümde en çok 672 pencere, `gecerli` ≤ 2100): birleşim
  sürümleri günde 6'yı / toplam 60'ı aşabilir, bu yüzden günlük sınır yalnız kullanıcı girdisinde (`dogrula`) uygulanır.
  Ağ: `GET /v2/takvim-engel` → `{surum: 1, simdi, ofset_dk, surumler: [{gecerli, pencereler: [[gun,bas,bit]]}], imza,
  gevsetme_izni, kurallar}` (telefon katı çözer: sürüm 1, en çok 16 sürüm, pencereler yapıca doğrulanır); `POST /v2/takvim-engel` gövdesi YALNIZ `{pencereler: [[gun,bas,bit]], imza}` (imza = 16 hex,
  bayat imza `degisti` ile reddedilir; sorgu dizgesi, fazla alan, bozuk biçim → 400). Cevap `{tamam, kod, mesaj,
  gecerli, takvim}`; kod `hemen | ertelendi | degisiklik_yok | izin_yok | degisti | kural`. POST YENİDEN GÖNDERİLMEZ.
  Mühür, tekrar koruması ve hız sınırı diğer `/v2` yollarıyla aynı. `/v2/engel` nedeni `takvim` olabilir.
  **İzin (yeni izin YOK):** okuma eşleşmiş her telefona açık. Yazma PC'de `site_engelleme`, `oturum_yazma` ya da
  `program_yazma` izinlerinden birini ister; gevşetme ek olarak `site_engelleme` (PC eklentisi) ya da isteğe bağlı
  `program_yazma` (telefon) ister. Yalnız `oturum_yazma` ile telefon sadece sıkılaştırabilir (`gevsetme_izni=false`;
  kartta "Kaldır" kapalı). Telefon çizelgeyi `simdiEsitle` ile alır (hatası eşitlemeyi bozmaz), ui `Esitleyici`
  `engel.takvimUygula` ile uygular.
  Sınır alarmı (`engel.TakvimAlarmi`, alıcı `TakvimAlicisi` exported=false, intent-filter yok, açık değişmez
  PendingIntent, istek kodları 7301/7302): YENİ İZİN YOK, tam zamanlı alarm yok; sonraki pencere başı/sonu için
  `setWindow(ELAPSED_REALTIME_WAKEUP, 60 sn)` + Doze yedeği `setAndAllowWhileIdle`. Her `EngelMerkezi.servisiEsitle`
  (açılış alıcısı, eşitleme işi dahil) yeniden kurar. Erişilebilirlik servisi engel etkinken VPN çalışmıyorsa en çok
  60 sn'de bir başlatmayı dener (Android arka plandan ön plan servisini engelleyebilir; uygulama içi Shorts/Reels
  engeli bundan bağımsız çalışır). Ana sayfa "Saatli engel" kartı pencere açıkken ya da 24 saat içinde başlayacaksa.
- PC adresi değişirse (2026-12-11): kayıtlı adrese istek `ULASILAMIYOR` biterse `WifiEsitleme` kısa UDP keşfi yapar
  (en çok 60 sn'de bir, aynı anda tek; `tasimaKilidi` tutulmaz). Kayıtlıdan farklı her yerel adaya (IP ya da kapı)
  eşleşme anahtarıyla mühürlü `GET /v2/durum` gider; yalnız cevabı K_kok ile doğrulanan aday benimsenir ve kasaya yazılır
  (anahtar, PC adı, son eşitleme korunur). Keşif cevabı tek başına ASLA benimsenmez. İstek yeni adrese yalnız idempotentse
  bir kez daha gider; `POST /v2/program` gibi idempotent olmayanlar yeniden gönderilmez. PC tarafı telefonun IP'sini
  sabitlemez (IP yalnız hız sınırı / alt ağ denetimi / `son_ip` gösterimi için). Keşif `ag.PcKesifci` (testte sahte).
- Eşitleme rolleri: `simdiEsitle` tek eşitleme girişidir (ağ + önbellek yazımı + rozet). ui `Esitleyici` yalnız ne zaman
  eşitleneceğine karar verir (UiKapsami'da 60 sn'lik düzenli döngü; hata sonrası 120 sn) ve taze cevabı engele uygular.
- `EngelDenetleyici`: `durum` (`Hazir(acik, bitis, neden)`), `izinNiyeti()`, `baslat(neden, bitis)`, `durdur(neden)`
  (ders bitişi DERS, Engel kartı ELLE; TAKVIM yalnız `takvimUygula(cizelge)` ile, `durdur` kapatmaz; `takvim` akışı), `listeGuncelle(alanlar)`, `pcSaati(pcSimdi)`, `pcEngeliUygula(bilgi)`, `durumuYenile()`,
  `guvenliSimdi()` (kurcalamaya dayanıklı saat; ui ders sayacı çapasını bununla alır, saat geri alınınca süre şişmesin).
- `KapanisGecmisi` (gerçeği `veri/AndroidKapanisGecmisi`: `ActivityManager.getHistoricalProcessExitReasons`, izin
  yok; işlenenler `opus_kapanis` tercih dosyasında; sahteler/gösterim `KapanisGecmisi.Yok`, testte `SahteKapanisGecmisi`).
  `Bagimliliklar.kapanislar` ile ui'ye gelir. `AnaModel.geriYukleme` açılışta bir kez `ui/ana/Kapanis.kt`
  `kapanisKarari`'nı uygular: yalnız `REASON_USER_REQUESTED` (Zorla durdur / kaydırma) ve işlenmemiş kapanış, süren
  açık aralığın (molada molanın) başından sonraysa sayaç o anda DURAKLATILDI'ya geçer (molada mola orada biter), arada
  geçen süre sayılmaz; Ana sayfada "Opus kapatıldığında sayaç 14:05'te durdu. Devam etmek için Devam'a dokun." notu.
  Bellek/çökme/pil yöneticisi kapanışları sayaca dokunmaz; ilk açılışta eski kapanışlar yalnız işlenmiş sayılır.
  Kapanış zamanı (duvar saati) güvenli saat çerçevesine çevrilir (`AnaModel.duvarFarkiMs`); şimdiden en çok 5 dk
  ileriyse şimdiye çekilir, daha ileriyse (saat ileri alınıp kapatıldı) açık aralık hiç sayılmaz.
- Ana sayfa "Shorts engeli kapalı" kartı (`ui/ana/Uyarilar.kt` `shortsUyarisiGorunur`): ders sürerken (duraklatılmış /
  molada dahil) ya da engel açıkken uygulama içi engel (Erişilebilirlik) kapalıysa; dokununca Erişilebilirlik ayarı.
  Servis durumu ekran her öne gelince (`onPlanaGelis`) yeniden okunur. Ders/engel yokken görünmez.
- `YerelDepo`: dersler (+ son seçilen), süren oturum, oturumlar + aralıklar (gönderildi işareti), PC durum/engel önbelleği,
  son eşitleme, eşitleme tercihi, site hedefleri (`telefonda`/`bilgisayarda`), program önbelleği (`programOnbellegi(hafta)`,
  `programOnbellegiYaz`, `programOnbellegiSil`), planlı saat hatırlatma tercihi (`hatirlatmaAcik`; arayüz varsayılanı
  hep açık).
- Ortak kural yardımcıları (`veri/OturumKurallari.kt`): `oturumHatasi()` (PC'nin aralık kurallarının aynası), `oturumlariBol()`.

## İzinler (manifest — yeni izin yönetici onayıyla)
INTERNET, ACCESS_NETWORK_STATE, ACCESS_WIFI_STATE, FOREGROUND_SERVICE, FOREGROUND_SERVICE_SYSTEM_EXEMPTED
(VPN servisinin ön plan türü `systemExempted`), POST_NOTIFICATIONS (ilk açılışta istenir), RECEIVE_BOOT_COMPLETED
(`engel.AcilisAlicisi`, exported=false: açılış / paket güncellemesinde süren engeli geri kurar); `OpusVpnServisi`
`BIND_VPN_SERVICE` ile korunur. `dataExtractionRules`: `opus_esitleme_v2` ve `opus_engel_saat` yedek/aktarım dışı.
Ders sayacı ayrı ön plan servisi KULLANMAZ (sayaç zaman damgasıyla yürür, bildirim `setUsesChronometer`); gerekirse
tür (`specialUse`) yöneticiye sorulur.
Aşama 2 (yeni uses-permission YOK): `ui.bildirim.SayacEylemAlicisi` (bildirim/widget tuşları, exported=false),
`ui.pencere.SayacPenceresi` (widget), `engel.UygulamaIciServis` (`BIND_ACCESSIBILITY_SERVICE`; yalnız
`engel/UygulamaIciKurallar.PAKETLER` paketlerini izler, `res/xml/uygulama_ici_engel.xml` ile aynı tutulur),
`arkaplan.EsitlemeIsi` (`BIND_JOB_SERVICE`), `engel.TakvimAlicisi` (saatli engel sınır alarmı; exported=false,
intent-filter yok), `ui.bildirim.PlanliHatirlatmaAlicisi` (planlı saat alarmı ve "Başla";
exported=false, BOOT_COMPLETED / MY_PACKAGE_REPLACED; yalnız uygulamanın açık, değişmez PendingIntent'leri). Ders ve VPN bildirimi aynı kimliği `veri/OrtakBildirim` üzerinden paylaşır. Kamera (QR) izni yok: eşleştirme şimdilik "Kodu elle gir" ile.

Aşama 3 (yeni uses-permission YOK; bkz. `docs/ASAMA3_SOZLESME.md`): `ui.ana.DurtuHatirlatmaAlicisi` (dürtü kartı
"10 dk sonra tekrar sor"; kanal `durtu`, bildirim 7101, istek kodları 7111–7113, tercih `opus_durtu`; exported=false,
intent-filter yok), `ui.bildirim.OdakBaslangiciAlicisi` (saatli engelden ~10 dk önce "Başla" sorusu, tercih `opus_odak`;
exported=false, BOOT_COMPLETED / MY_PACKAGE_REPLACED). Dürtü kartı Intent ile değil süreç içi `engel/DurtuSinyali`
akışıyla açılır. Koruma kartı ve onun `<queries>` / `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` kullanımı tur 2'de silindi
(`opus_koruma` eski kurulum kalıntısı olarak yedek/aktarım dışı kalır). Dürtü günlüğü
`files/durtuler.json` (yedek/aktarım dışı). Bağlantı koruması (ders engeli PC'ye ulaşılamayınca en çok 90 dk sürer)
`engel/BaglantiKorumasi`, kalan süre `opus_engel_saat` içinde `d_kalan`/`d_gecen`/`d_acilis`; `EngelDenetleyici.baglantiEngeli`
ve `EngelBilgisi.dersSonu` arayüze bu iş için eklendi. `WifiEsitleme` isteğe bağlı `durtuler` parametresi alır (haftalık
ayna gönderimi, `POST /v2/durtuler`); ısı rengi `OpusRenk.isiRampasi`.

Engel kırılmaları (bulgu 5, 20 Aralık): `veri/EngelOlayi.kt` defteri -> `Esitleyici` -> `WifiEsitleme.engelOlaylariGonder`
-> `POST /v2/engel-olaylari` `{olaylar: [{kimlik, tur, an, neden}]}` (en çok 50) -> `{tamam, alinan}`. PC tarafı
`eklentiler/telefon_esitleme/engel_olaylari.py` (kimlikle idempotent ek tablo; Telefon kartının olay şeridinde gösterilir).
Eski PC 404 verir: olaylar telefonda sırada kalır.

## Bağımlılıklar
Yalnız `gradle/libs.versions.toml` içindekiler (sürümler sabit). Yalnız Google (AndroidX) ve JetBrains (Kotlin) resmî
kütüphaneleri; üçüncü taraf YOK (JUnit dahil). Yeni bağımlılık = yönetici onayı.

## Komutlar (kök: `telefon/`, PowerShell)
```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
.\gradlew.bat assembleDebug                       # APK: app\build\outputs\apk\debug\app-debug.apk
.\gradlew.bat birimTest                           # JVM birim testleri (testDebugUnitTest de bunu çalıştırır)
.\gradlew.bat assembleRelease                     # küçültülmüş (imzasız) release
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb install -r app\build\outputs\apk\debug\app-debug.apk
& $adb shell am start -n com.carbon.sayac/com.opus.sayac.AnaEtkinlik
& $adb logcat --pid=$(& $adb shell pidof com.carbon.sayac)   # yalnız uygulamanın günlüğü
& $adb exec-out screencap -p > ekran.png                     # PowerShell'de: cmd /c "adb exec-out screencap -p > ekran.png"
```

## Test
Birim testler `app/src/test/kotlin/com/opus/sayac/TestKosucu.kt` (JUnit'siz düz Kotlin; `test("ad") { … }`).
Yalnız Android'e bağımlı olmayan kod (veri/ kuralları, sahteler, ag/ içindeki saf kripto/JSON yardımcıları) burada test edilir.
Her paket kendi test dosyasını `app/src/test/kotlin/com/opus/sayac/<paket>/` altına koyup `TestKosucu.main`'e tek satırla bağlar.
