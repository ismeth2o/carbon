# Telefon uygulamasında saatler: hangi karar hangi saatle

Tek tablo. Yeni bir zaman kararı eklerken önce buraya bak; tabloda olmayan bir saat kavramı ekleme.

| Saat | Nerede | Ne zaman ilerler / güvenilir | Kullanan kararlar |
|---|---|---|---|
| **Duvar saati** (`System.currentTimeMillis`, `OffsetDateTime.now`) | Android | Kullanıcı ileri/geri alabilir, NTP düzeltir | Yalnız gösterim ve Android'in kendi zaman damgaları (kapanış geçmişi `ApplicationExitInfo.timestamp`, `PackageInfo.lastUpdateTime`), "gönderildi" işaret anı ↔ `PcDurumu.alindi` karşılaştırması (ikisi de duvar) |
| **Açılıştan geçen süre** (`SystemClock.elapsedRealtime`) | Android | Tekdüze, uykuda da sayar; yeniden başlatmada sıfırlanır | Sayaç süresinin ölçülmesi (MonotonSaat), mola hatırlatma ve sayaç tazeleme alarmları (`ELAPSED_REALTIME*`), engelin kalan süreleri |
| **Güvenli saat** (`EngelMerkezi.simdi`, `GuvenliSaat`, `SaatKaydi` tabanları) | engel/ | Duvar saatinden kurulur, geri gitmez, PC saatine çekilebilir | Bütün engel kararları (DNS, saatli engel, acil hak), mantıksal gün (04:00, PC'nin gün başlangıç saatiyle) |
| **Sayaç çapası** (`EngelMerkezi.sayacSimdi`, `SayacCapasi.capaMs`) | engel/ | `max(güvenli saat, min(görülen en geç an, telefonun kendi saati))`: güvenli saatten geri gitmez; alt sınır, geri gitmeyen iki saatin ERKENİ (biri tek başına ileri kaçtıysa öteki sınırlar). İkisinden biri bilinmiyorsa yalnız güvenli saat | Ders başlarken MonotonSaat'in çapası; oturum zaman damgaları bu çerçevededir |
| **MonotonSaat** (`ui/SayacSaati.kt`) | ui/ | Çapa + `elapsedRealtime` farkı; çapa derse bağlı ve kalıcı (aynı açılışta süreç ölse de sürer) | Sayacın "şimdi"si: Başla/Duraklat/Durdur anları, ekran süresi, kapanış kararının `simdi`si |
| **Ağ saati** (`SystemClock.currentNetworkTimeClock`, API 33) | Android | Yalnız ağdan saat alındıysa; açılışta çoğu zaman henüz yok | Yeniden başlatmada açılış anının doğrulanması (`guvenilirAcilisAni`); yoksa karar ertelenir |
| **Cihaz saatinden açılış tahmini** (sayaç saati − `elapsedRealtime`) | ui/ | Doğrulanmamış | Ertelenen açılış kararı ağ saati gelmeden çözülmek zorundaysa, en çok 2 saatlik üst sınırla |
| **Tekdüze ns** (`System.nanoTime`) | veri/ | Süreç içi | "Geri al" bekletmesinin güvenlik süresi |
| **Kuyruk saklama günü** | veri/ | `min(bugün, kuyruktaki en yeni dersin günü)` | Gönderilmiş (35 gün) ve reddedilmiş (400 gün) oturumların silinmesi: saat ileri alınsa da kayıt silinmez |
| **Commit zamanı** | build.gradle.kts | git | `versionCode` |

## Kurallar

- Süre ölçen her şey `elapsedRealtime` (ya da onun üstündeki MonotonSaat) ile ölçülür; duvar saati yalnız etiket.
- Android'in duvar saatli zaman damgaları sayaç çerçevesine `duvarFarkiMs` (= sayaç saati − duvar saati) ile çevrilir.
- Uygulama süreci içindeki bekleme (`delay`, `Handler.postDelayed`) Doze'da ve dondurulmuş süreçte ilerlemez: süreç
  uyanıkken kolaylık içindir. Kaçırılmaması gereken her an ayrıca bir `AlarmManager` alarmıyla kurulur (mola bitişi
  kesin, gün dönümü/hedef pencereli; `SayacTazelemeAlicisi`, `MolaBildirimi`).
- AnaModel'in kalıcı yazımları (süren kayıt, kuyruk, molalar) yalnız `SiraliYazici` üzerinden: disk sırası çağrı
  sırasıdır. Depo içinde kuyruk ve süren kayıt ayrıca kendi kilitleriyle sıralanır ve önce diske, sonra belleğe yazılır.

## Yeniden başlatma (ders sürerken telefon kapanıp açıldı)

Tek kural, uygulama sürecinin telefon kapanırken canlı olup olmamasından BAĞIMSIZ (`ui/ana/AcilisKapanisi.kt`):

1. Açık aralık, bu açılışın **ağ saatiyle doğrulanmış başlangıç anına** dek sayılır; en çok 6 saat
   (`YENIDEN_BASLATMA_EN_COK_MS`) ve en çok "şimdi". Yani telefonun kapalı kaldığı süre (6 saate dek) çalışma sayılır.
   Sayaç o anda duraklar, Ana sayfada "sayaç durdu" notu çıkar; kullanıcı Devam'a basar.
2. Ağ saati henüz yoksa karar **ertelenir**: sayaç kayıttaki hâliyle sürer, hiçbir kayıt silinmez.
3. Ağ saati hiç gelmeden karar vermek gerekirse (kullanıcı sayaca dokundu ya da bekleme süresi doldu) cihaz saatinden
   tahmin edilen açılış anı en çok 2 saatlik sınırla (`YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS`) kullanılır; tahmin de yoksa
   önceki açılışta son görülen sayaç anı (sıkı kural).

Neden: telefon kapanış anı yalnız süreç canlıyken (`ACTION_SHUTDOWN`) bilinir; Xiaomi süreci sık öldürdüğü için çoğu
zaman bilinmez. İki durumda da bilinen tek an doğrulanmış açılış anıdır. Eskiden süreç canlıysa aralık kapanış anında
kesiliyor, ölmüşse açılışa dek sayılıyordu: kullanıcı için aynı olayın sonucu rastgeleydi. Aynı açılışta süreç ölümü de
sayacı durdurmaz; kural onunla tutarlı. Ders sayılmasın isteniyorsa telefonu kapatmadan önce Duraklat / Durdur.
Saat oynatma koruması: açılış anı ağ saati sayaç saatiyle 2 dk içinde uyuşmazsa güvenilmez; kazanç üstten sınırlı.
