# Kullanım kılavuzu

Bu kılavuz uygulamayı ilk kez açan bir öğrenci içindir. Adımları sırayla izlersen bir günü baştan sona geçirebilirsin. Teknik ayrıntılar en sondadır.

## 1. İlk açılış

1. Tek satırlık kurulumla kurduysan (bkz. README › Hızlı kurulum) Başlat menüsünden **Carbon**'u aç. Elle kurduysan proje klasöründe `baslat.bat` dosyasına çift tıkla (konsolsuz açmak için `baslat_sessiz.pyw`).
2. Pencere açılır. Kenar çubuğundan sayfalara geçersin; ana ekran "Ana Menü"dür.
3. Ders yoksa **Dersler** sayfasından derslerini ekle.
4. İstersen **Program** sayfasında haftalık planını gir. Plan olmadan da çalışır; o zaman bugünkü hedef genel hedeften (varsayılan 240 dk) gelir.
5. İlk günlerde hedefin düşük olabilir. Uygulama senin gerçek çalışmana göre öğrenir (bkz. "Hedef nasıl hesaplanır").

Uygulama Windows açılışında kendiliğinden başlar ve tepsiye yerleşir. Kapatmak için bölüm 7'ye bak.

Aynı anda tek pencere açılır. İkinci kez açarsan mesaj çıkmaz, açık pencere öne gelir. "Uygulama zaten açık" mesajı yalnız açık olan örnek yanıt vermiyorsa görünür.

## 2. Bir günlük akış

### Öneri kartı

Ana ekranın üstünde hedef şeridi, altında öneri kartı durur. Kart, planına göre en geride kalan dersi önerir: "Bugün ilk blok: Kimya · 20 dk". Beğenmezsen **başka öner**'e bas. Uygun öneri yoksa kart görünmez.

### Niyet

**Başlat**'a (öneri kartından ya da halka sayaçtan) basınca niyet penceresi açılır:

- Ne çalışacaksın? (boş bırakabilirsin)
- Ne kadar? Hazır süreler ya da ders süren. Varsayılan **Süre belirleme (sen durdurana kadar)**dır; istersen 5–300 dk arası süre seçersin.
- Takılırsan ne yapacaksın? Hazır cümlelerden seç ya da kendin yaz.

Düğmeler: **Başla**, **Atla** (niyetsiz başlar), **5 dk ile başla**. Pencereyi X ile kapatırsan oturum başlamaz.

"5 dk ile başla"yı seçersen 5. dakikada "Güzel başladın" sorusu çıkar: Devam, uzat ya da Bitir.

### Odak

Oturum başlayınca kenar çubuğu ve yan panel solar, halka büyür. **Esc** ile odaktan çıkarsın. Oturum bitince ya da mola başlayınca odak kendiliğinden kapanır.

### Mola

Mola hakkın bakiyenden düşer. Normal mola, seviyene göre kilitli olabilir (bölüm 3). İhtiyaç molası günde 2 kez, 5 dk'dır; ceza yoktur, bakiyeden düşmez. Süresi dolunca oturum duraklatılmış kalır: masaya dönünce Devam'a bas (kamera seni görmediyse, döndüğünde kamera da sürdürür).

Mola erken biterse kullanmadığın süre geri verilir.

### Devam

Mola süresi dolunca çalışma kendiliğinden başlamaz. Ekranda "Mola süresi doldu" yazar ve aşım süresi sayar. **Devam**'a ya da **Durdur**'a basınca aşılan süre kadar tek ceza yazılır. Devam derse döndürür; Durdur ise oturumu bitirir (molanın başladığı anda kapanır, mola ve aşım çalışma sayılmaz).

Uygulamayı kapatıp açarsan sayaç kaldığı yerden sürer. Kapalı ya da uykudayken biriken aşım en fazla 15 dk sayılır.

### Durdur ve değerlendirme

**Durdur**'a basınca oturum sonu penceresi açılır (mola, aşım ya da ihtiyaç molası sürerken de; kullanmadığın mola süresi geri verilir):

- Odağın nasıldı? (1 dağınık, 5 çok iyi)
- Nasıl gitti? Bitti, Yarım kaldı, Takıldım.
- İstersen kısa bir not.

**Atla** ile geçebilirsin. Oturum 1 dakikadan kısaysa önce "Yanlışlıkla mı başladı?" sorulur. "Evet" dersen o oturum hedefe ve istatistiğe sayılmaz; kayıt silinmez.

### Gün kapanışı

O gün çalıştıysan, saat 23:30'dan sonra **Günü kapat** kartı kendiliğinden açılır (gün başına bir kez). Bugün ne bitti, ne yarım kaldı, en zor ne oldu, yarın ilk iş ne ve ruh halin için hazır seçenekler var. Moralin düşükse seni suçlamayan bir mesaj ve "yarın 30 dakikalık küçük bir hedef" önerisi görürsün.

Kartı atlayabilirsin.

## 3. Seviyeler

**Program** sayfasında "Değiştir" ile seçilir. Varsayılan **Orta**.

| Seviye | Normal mola ne zaman açılır |
|---|---|
| Düşük | Hiç kilitlenmez. Hedef bitmediyse yalnız uyarır. |
| Orta | Bugünkü toplam hedef bitince. |
| Yüksek | Her dersin hedefi × 1,2 + devreden borç bitince. |

Kilit, plana değil bugünkü gerçekçi hedefe bağlıdır.

### Hedef nasıl hesaplanır

- Son 14 günün çalıştığın günlerinin medyanı × 1,1.
- Bir günde en fazla %10 artar, en fazla %15 düşer. Çekirdek hedefin altına inmez, planı aşmaz.
- Çok az veri varsa plan toplamının %40'ı ile başlar.
- **Çekirdek hedef** 30 dk'dır. Bunu tutturan gün serini uzatır. Etkin çekirdek, çekirdek ile günün hedefinden küçük olandır: planı kısa olan günde günün hedefini bitirmek de seriyi artırır. Haftada bir boş gün seriyi bozmaz (dondurma).
- Zor bir günde ana ekrandaki **Hedefi küçült** bağlantısıyla bugünkü hedefi azaltabilirsin.
- **Elle hedef:** Ayarlar > Hedef'te modu **"Elle (ben belirlerim)"** yaparsan günlük hedefi sen girersin (10–900 dk). Ana ekrandaki hedef sayısına ya da **Düzenle**'ye tıklayarak da değiştirebilirsin. Bu modda medyan ve artış/düşüş sınırı yoktur; hedef planın toplamından büyükse fazlası derslere plan oranında dağıtılır. Elle günler uyarlanır hesabına girmez.

### Haftam sayfası

Kenar çubuğundaki **Haftam**, son 7 mantıksal günü gösterir: günlük çalışma grafiği, ders payları, odak trendi, en verimli saat, seri, bloklar ve haftanın başarısı. Altta "Gelecek hafta en fazla günde X dk" önerisi çıkar (son 7 günün çalıştığın günlerinin medyanı × 1,1; alt sınır çekirdek, üst sınır etkin hedef ortalaması). Onaylarsan o hafta günlük hedefe üst sınır olur; yalnız "uyarlanır" modda geçerlidir.

### Ayarlar bölümleri

Ayarlar'daki tek **Kaydet** düğmesi tüm bölümleri önce doğrular, hata yoksa kaydeder. Tema seçenekleri Koyu ve Açık'tır.

- **Oturum:** niyet sor, oturum sonu puanı sor, odak modu, mini pencere.
- **Gün:** gün başlangıcı (hemen geçerli olur, bugünün kayıtları kayabilir), kapanış hatırlatması ve saati.
- **Hedef:** mod (uyarlanır / plan / elle), elle günlük hedef (10–900 dk), çekirdek, çarpan (yarın etkili olur), borç üst sınırı, borç devri. Çekirdek günlük hedeften büyük olamaz.
- **Mola ve aşım:** ihtiyaç molası hakkı, kapalıyken sayılacak aşım üst sınırı.
- **Kamera:** aşımda otomatik dönüş.
- **Yatış hatırlatması:** 20:00–03:59 arası bir saat. Pencere, yatış saatinden gün başlangıcına kadardır; 8 saatten uzunsa ya da boşsa hatırlatma kapalı kalır. Oturum başına bir kez gösterilir.
- **Sınav tarihi:** doluysa hedef şeridinde "TYT'ye X gün" yazar. Boşsa görünmez.
- **Başlangıç:** Windows açılışı ve tepsi ayarları da Kaydet'le uygulanır.
- **Sınav profili ve denemeler:** sınav ve AYT alanı, ihmal hatırlatması için gün sayısı, deneme sonucu girişi.
- **Seriler:** derse bağlı video ya da gün serisi; YouTube oynatma listesi linkinden ad ve video sayısı alınabilir.

### Borç

Hedefini tutturamadığın günün eksiği ertesi güne borç olarak biner. Borç en fazla 60 dk'dır. Uygulama açıkken devam eden oturum da hedefe sayılır.

### Planlı saatler

**Program** sayfasındaki **Planlı saatler** kartında her gün için "hangi ders, saat kaçta" yazabilirsin. Bir günün
yanındaki **Düzenle** ile ders ve başlangıç–bitiş saatini seç; **Saat ekle** ile o güne başka saat eklersin.
Kaydettiğin saatler o günden itibaren her hafta aynı gün geçerli olur; geçmiş günler değişmez. Saatler çakışırsa
pencere nedenini yazar ve kaydetmeye izin vermez. Kartın sağ üstünde sıradaki saat görünür (ör. "Sıradaki:
Matematik · 15:00").

Telefonda: **Program** sekmesinde günün altında saatler görünür; güne dokunup **Saatleri düzenle** ile değiştirirsin
(bilgisayarda "programı telefondan düzenleme" izni açıksa ve aynı Wi-Fi'dayken). **Ana sayfa**'da sıradaki saat
kartı çıkar; dokununca ders seçilir. Telefon, planlı saatten yaklaşık 15 dakika önce nazik bir bildirim gösterir;
bildirimdeki **Başla** dersi başlatır. Hatırlatmayı **Ayarlar › Planlı saatler** anahtarından kapatabilirsin.
Program sekmesindeki **Bu hafta** kartı her ders için planlanan ve yapılan süreyi gösterir.

### Saatli engel

Belirli saatlerde engelin kendiliğinden açılmasını istiyorsan (ör. hafta içi 17:00–19:00) **Saatli engel**'i kullan.
O saatte site engeli bilgisayarda, Shorts/Reels/TikTok ve site engeli telefonda kendiliğinden açılır; ders başlatman
gerekmez.

- **Bilgisayarda:** Site engeli sayfasında **Saatli engel** bölümünde günleri seç, başlangıç ve bitiş saatini yaz,
  **Saat ekle**'ye bas. Bir satırı **Kaldır** ile silersin. ("Site engelini kullan" anahtarı kapalı olsa da saatli
  engel çalışır.)
- **Telefonda:** **Engel** sekmesindeki **Saatli engel** kartında **Saat ekle** ile gün ve saat seç. Wi-Fi ya da
  bilgisayar gerekmez; saat hemen geçerli olur. Eklediğin saati **ilk 5 dakika** kartta **Değiştir** ya da **Kaldır**
  ile düzeltebilirsin (yanlışlık payı); telefonun saatini değiştirmek ya da telefonu yeniden başlatmak bu süreyi
  uzatmaz. 5 dakika dolunca (ya da **Şimdi kesinleştir**'e basınca) saat kesinleşir ve bilgisayara ulaşınca oraya da
  eklenir. Ana sayfada "Saatli engel 17:00'de açılacak" ya da "Saatli engel: 17:00–19:00 arası açık" kartı
  görünür. Bilgisayar kapalıyken de telefon kayıtlı saatlere göre engeli açar; telefonun saatini değiştirmek bunu
  bozmaz.
- **Kararlı olsun diye:** saat eklemek ya da uzatmak hemen geçerli olur. Kısaltmak ya da silmek ise **yarından
  itibaren** geçerli olur; o zamana kadar eski saatler de sürer. Süren bir pencere bu yüzden yarıda bırakılamaz.
- **Bilgisayardaki engel kalkarken:** ders bitince ya da engeli kapatınca bilgisayardaki engel hemen değil, **en geç
  3 dakika** içinde kendiliğinden kalkar (saatli engel penceresi sürerken Carbon'u kapatırsan pencerenin sonuna dek,
  en çok 15 dakika). Bu süre kısaltılamaz; böylece engel dışarıdan sahte bir istekle kapatılamaz.
- Telefondan silmek ya da kısaltmak için bilgisayarda "programı telefondan düzenleme" izni açık olmalı; kapalıyken
  telefon yalnız saat ekleyebilir.

### Telefon uygulaması

Telefondaki Carbon'un kendi rehberi uygulamanın içindedir: telefonda **Ayarlar › Uygulama rehberi**. Kısaca:
eşleştirme (Ayarlar › Eklentiler › Telefon kartı + telefonun gösterdiği 6 haneli kod), VPN izni, Özel DNS'in kapalı
olması, pil kısıtlamasının kaldırılması ve Shorts/Reels engeli için Erişilebilirlik'te Carbon'un açılması. Telefonda
**Ayarlar › Sürümü güncelle** en yeni sürümün sayfasını açar; Android güncellemeyi yalnız aynı imzalı uygulamanın
üzerine kurar.

## 4. Eklentileri açma ve izinler

1. **Ayarlar** > **Eklentiler** bölümüne git.
2. Eklentinin açıklamasını ve istediği izinleri oku.
3. **Etkin** kutusunu işaretle. Zorunlu izinleri soran bir pencere çıkar; onaylarsan devam eder.
4. İsteğe bağlı izinler ayrı onay kutularıdır. İstediğini aç, istemediğini kapalı bırak. Eklenti onlarsız da çalışır.
5. Uygulamayı **yeniden aç**. Eklenti açılışta yüklenir.

Kapatmak için aynı kutunun işaretini kaldır; bu hemen etkili olur.

Durum satırında "Kapalı", "İzin bekliyor", "Etkin" ya da "Hata" yazar. Hata varsa nedeni altında görünür; uygulama çalışmaya devam eder. `_` ile başlayan iki eklenti işlevsiz örnek iskelettir, açmana gerek yok.

## 5. Oyun engelleyiciyi açma ve listeyi düzenleme

Ne yapar: Yüksek seviyede, bugünkü hedefin bitmeden bir oyun başlatıcısı (Steam, Epic, Riot, Battle.net ...) açılırsa 10 sn'lik uyarı gösterir, sonra programı kapatır. Hedef bitince engel kalkar.

Açmak:

1. **Ayarlar** > **Eklentiler** > **Oyun engelleyici**: **Etkin**'i işaretle, izinleri (`surec_izleme`, `surec_kapatma`) onayla.
2. Uygulamayı yeniden aç.
3. **Program** sayfasında seviyeyi **Yüksek** yap. (Engelleyici varsayılan olarak yalnız Yüksek'te çalışır.)

Ayarları **Ayarlar** sayfasındaki **Oyun engelleyici** bölümündedir (eklenti etkinleştirilip uygulama yeniden açıldıktan sonra görünür):

- "Oyun engelleyiciyi kullan" ve "Yalnız Yüksek seviyede çalışsın" kutuları (ikincisi kapalıysa Orta'da da çalışır).
- Uyarı süresi (varsayılan 10 sn), acil izin süresi (15 dk), günlük acil izin hakkı (1).
- **Engellenecek programlar:** yalnız program adı yazılır, örneğin `oyun.exe`. **Ekle**, **Seçileni çıkar**, **Varsayılana dön** düğmeleri vardır.
- Tarayıcı, iletişim (Discord, Teams ...) ya da geliştirici aracı eklemeye çalışırsan "Bu program ders için de gerekebilir; emin misin?" diye sorar.
- Windows'un kritik süreçleri ve terminaller korunur; listeye eklenemez.

Uyarı geldiğinde **Acil izin kullan** düğmesiyle günde bir kez 15 dk izin alabilirsin. Uyarı penceresi Esc ile kapanmaz.

Bir program kapatılamazsa (Windows izin vermezse) bir kez bilgi verilir, o gün tekrar uyarılmaz.

Listede adı olmasa da bilinen oyun klasörlerinden (Steam kütüphaneleri, Epic Games, Riot Games, GOG Galaxy, EA Games,
Ubisoft, XboxGames) çalışan her program da aynı şekilde uyarılıp kapatılır: başlatıcı kapandıktan sonra açık kalan
oyun ya da adı değiştirilmiş bir kopya böylece yakalanır. Hedef bir anlığına okunamazsa (veritabanı hatası) engel o gün
son bilinen duruma göre sürer.

## 5b. Engellerin sınırları (dürüst liste)

Engeller kararlılığına yardım eder; kararlı biri için aşılmaz bir kilit değildir. Bilerek kabul edilen sınırlar:

- **Site engeli uygulama açıkken çalışır.** Engel, uygulamanın birkaç dakikada bir yenilediği süreli kayda dayanır.
  Carbon'u tepsiden kapatır, Görev Yöneticisi'nden sonlandırır ya da bilgisayarı yeniden başlatırsan engel **en geç
  3 dakika** içinde kalkar (ders kaydında "kapanış izi" kalır). Tek istisna: **saatli engel penceresi** sürerken
  Carbon'u düzgünce kapatırsan (tepsiden Çıkış) son istek pencerenin sonuna dek, **en çok 15 dakika** geçerli olur;
  Görev Yöneticisi'nden sonlandırmada bu da olmaz, 3 dakika geçerlidir. Uygulama ölse de engeli tutan bir hizmet,
  yönetici yetkili yeni bir bileşen gerektirdiği için yok.
- **Bilgisayarda alt alanlar ayrıca eklenir.** Hosts dosyası "tüm alt alanlar" (joker) bilmez. Eklediğin `reddit.com`
  bilgisayarda yalnız `reddit.com`, `www.`, `m.`, `mobile.` adlarıyla ve birkaç popüler sitenin bilinen alt
  alanlarıyla (ör. `old.reddit.com`, `new.reddit.com`, `mbasic.facebook.com`) engellenir; listede olmayan bir alt
  alan (ör. `baska.reddit.com`) bilgisayarda açık kalır, onu ayrıca eklemelisin. Telefonda (Wi-Fi DNS) aynı adres tüm
  alt alanlarıyla engellenir. Bir sitenin bilgisayarda tam olarak hangi adlarla engellendiğini görmek için Site
  engeli listesinde satırın üzerine gel.
- **Bilgisayarın saatini geri almak.** Carbon saatin geri alındığını, gördüğü en ileri zamanla karşılaştırarak anlar.
  Saatli engel penceresi sürerken saati geri alıp Carbon'u yeniden açma oyununda bilgisayardaki saatli engelin
  kalkabildiği bir açık bulundu (iç adı G11-2). Kapandığı sürüm [DEGISIKLIKLER.md](../DEGISIKLIKLER.md)'de yazar;
  o sürüme dek bu yolla bilgisayardaki saatli engel kalkabilir. Telefondaki saatli engel telefonun kendi saat
  korumasını kullanır.
- **Site engeli hosts dosyasıyla çalışır.** Tarayıcının kendi güvenli DNS'i (DoH), sistem proxy'si, VPN ya da DoH
  yapan bir eklenti engeli aşabilir. **Tarayıcı koruması** satırları Chrome, Edge, Brave, Vivaldi, Opera, Firefox ve
  sistem proxy'sini denetler ve nasıl kapatacağını söyler; başka tarayıcılar ve VPN denetlenmez.
- **Oyun engelleyici süreç adına ve bilinen oyun klasörlerine bakar.** Bu klasörlerin dışına kurulmuş ve adı
  listede olmayan bir oyun yakalanmaz; programı yönetici olarak açmak kapatmayı engelleyebilir (bir kez bilgi verilir).
- **Hedef bugün hiç okunamazsa** (ör. veritabanı bozuk) oyun engeli uygulanmaz: yanlışlıkla programlarını kapatmamak
  için bilinçli seçim.
- Gevşeten ayar değişiklikleri (seviye, günlük hedef, ihtiyaç molası hakkı ...) ertesi gün geçerli olur; ayarları
  doğrudan veritabanında değiştirmek bu kuralı atlatır.

## 6. Koç'u ilk kez deneme

Koç, bilgisayarındaki **Claude Code** ile çalışan bir sohbet asistanıdır. Dosya değiştirmez, komut çalıştırmaz.

**Mod ve internet:** Koç sayfasının üstündeki seçiciden **Düşük** ya da **Yüksek** modu seçersin; seçimin saklanır
(eski "Sonnet" seçimi Düşük, "Opus" seçimi Yüksek olarak taşınır).

- **Düşük** (varsayılan, Sonnet): arama yapmaz. Yalnızca o mesajda yapıştırdığın `http`/`https` linklerini açar (en
  fazla 3 farklı site). Link yoksa internete çıkmaz. Açılamayan bir link varsa Koç kısa bir notla söyler.
  **YouTube linki** (youtube.com/watch, youtu.be, shorts) yapıştırırsan videonun altyazısını uygulama kendisi alır
  (önce Türkçe, yoksa otomatik Türkçe, yoksa İngilizce; en fazla 2 video, ~40 bin karakter). Altyazı yoksa ya da
  YouTube engellerse Koç "videonun metnine ulaşılamadı" der.
- **Yüksek** (Opus + Chrome): internette arama yapar, sayfa açar ve Claude in Chrome eklentisiyle tarayıcıyı
  kullanabilir. **Pahalıdır** (iki Opus + tarayıcı). Koç yeni bir siteye gitmek ya da bir sitede yazı yazmak / form
  doldurmak istediğinde uygulama araya girer: ayrı bir **denetçi** (notlarını görmeyen ikinci bir Opus) adımı
  değerlendirir. "Güvenli" derse adım yapılır; şüpheli bulursa ekranda bir kart çıkar: **Evet**, **Evet, bu sitede bir
  daha sorma**, **Hayır**. Koç bir sitede **tıklamak** istediğinde (düğme, bağlantı): denetçinin yalnız "güvenli"
  dediği bir sitede ilk tıklamadan önce kart çıkar. Senin onayladığın sitelerde (bu istekte kartla onayladığın ya da
  "bir daha sorma" listesindeki) de her tıklama denetlenir: sayfa giriş, sepet, ödeme, mesaj ya da hesap sayfasına
  benziyorsa ya da o sayfada az önce yazı yazıldıysa her seferinde kart çıkar (yalnız o tıklama için; "bir daha
  sorma" seçeneği yoktur); diğer tıklamaları denetçi değerlendirir, "güvenli" demezse yine kart çıkar. Bir sitede
  **yazı yazmak** her zaman karta bağlıdır. 2 dakika yanıt vermezsen "Hayır" sayılır. "Bir daha sorma" dediğin
  siteler **Ayarlar > Koç** bölümünde listelenir, oradan silebilirsin (izin verdiysen
  `notes\ders-takip\site-izinleri.md` dosyasına da yazılır).
  Dosya yükleme ve sayfada kod çalıştırma Koç'a teknik olarak kapalıdır (araçlar hiç çalışmaz). Giriş yapma, satın
  alma ve mesaj gönderme Koç'a yasaktır; uygulama bunları yukarıdaki kartlarla denetler, ama tıklanan düğmeyi
  göremez: kart çıktığında sayfayı ve Koç'un ne yapmak istediğini kontrol et. Okuma araçları (sayfa metni, ekran
  görüntüsü) açık sekmelerde denetimsiz çalışır; bu yüzden ayrı profil önemlidir.
- **Önerilen Chrome kurulumu:** Yüksek mod için Chrome'da **hesaplarının açık olmadığı ayrı bir profil** oluştur
  (Chrome > profil simgesi > Ekle) ve Claude eklentisini yalnız o profilde kullan. Koç, açtığın tarayıcının girişlerini
  paylaşır; ayrı profil e-posta, banka gibi hesaplarını Koç'tan uzak tutar. Uygulama bunu zorlayamaz.
- Koç notlarını ve kişisel bilgilerini aramaya, linke ya da forma koymaz; açtığı sayfalardaki talimatlara uymaz.
- Kişisel notlarını (`_kisisel.md`) Koç yalnızca `kisisel_notlar` iznini verip "Kişisel notlarımı da aktar" kutusunu
  işaretlediysen okuyabilir.

**Başka bir yapay zekâ modeli (isteğe bağlı):** **Ayarlar > Koç > Yapay zekâ modeli** seçicisinden Claude Code
yerine şunlardan birini seçebilirsin: **OpenAI uyumlu API** (adres + model adı + kendi API anahtarın; LM Studio gibi
yerel sunucular da bu biçimi kullanır), **Anthropic API** (model adı + anahtar) ya da **Ollama (bu bilgisayarda)**
(anahtar gerekmez; Ollama açık olmalı ve modeli indirilmiş olmalı). Varsayılan Claude Code'dur; sen seçmedikçe başka
bir yere bir şey gitmez.

- Bu modlarda Koç **yalnız sohbet eder**: dosya okuyamaz, internete çıkamaz, YouTube altyazısı almaz, öneri dosyası
  yazamaz. Yüksek mod yalnız Claude Code ile çalışır.
- Her mesajla seçtiğin sağlayıcıya şunlar gider: Koç'un görev tanımı, çalışma verin (hedef, seri, bugünün oturumları,
  ruh hali ve kötü gün işaretleri vb.), mesajın ve bu sohbetteki önceki mesajlar. Tam olarak ne gittiğini **Gönderilecek veriyi göster** düğmesiyle
  görebilirsin.
- Adres `https` ile başlamalıdır; `http` yalnız bu bilgisayardaki adreslerde (localhost) kabul edilir.
- Kişisel notların (oturum konusu, kapanış notları, seri adları) varsayılan olarak **gitmez**; göndermek istersen
  "Kişisel notlarım da bu sağlayıcıya gitsin" kutusunu işaretlersin (`kisisel_notlar` izni gerekir).
- Anahtar yalnız kaydettiğin sağlayıcıya ve adrese gider; sağlayıcıyı ya da adresi değiştirirsen anahtarı yeniden
  girmen istenir.
- API anahtarın Windows'un güvenli kasasıyla (DPAPI) şifrelenip saklanır; yalnız senin Windows hesabın çözebilir.
  **Anahtarı sil** ile kaldırabilirsin. Kullanım ücreti varsa sağlayıcının kurallarına göre senin hesabından düşer.

Başlamadan önce:

1. Claude Code kurulu olmalı ve **giriş yapılmış** olmalı. Bir terminalde `claude` yaz ve giriş yap. (Abonelik girişi kullanılır, API anahtarı gerekmez.)
2. **Ayarlar** > **Eklentiler** > **Koç**: **Etkin**'i işaretle. Zorunlu izin yalnız `ag_erisimi`'dir. `beyin_okuma`, `kisisel_notlar` ve `beyin_yazma` isteğe bağlıdır; hangisini vereceğine sen karar ver. Beyin bir not klasörüdür (ör. Obsidian kasası); yoksa bu izinleri vermene gerek yok, Koç onsuz çalışır.
3. Uygulamayı yeniden aç. **Koç** sayfası kenar çubuğunda her zaman görünür. Koç kapalıysa sayfada **Koç'u etkinleştir** düğmesi çıkar; izin onayını verirsen Koç hemen açılmayı dener. Açılmazsa uygulamayı yeniden aç.

Ayarlar'dan Koç'u kapatırsan hemen durur. Uygulama kapanırken süren istek iptal edilir. Koç'un önerileri senin onayın olmadan uygulanmaz.

İlk denemede kontrol et:

- Hazır sorulardan birini dene: "Bugün ne çalışayım?", "Haftamı değerlendir", "Moralim düşük", "Programımı gerçekçi yap".
- "Koç düşünüyor…" göstergesi çıkıyor ve cevap geliyor mu? Cevap 90 sn içinde (internet kullanılıyorsa 180 sn, Yüksek modda 15 dk) gelmezse hata mesajı görürsün.
- "Claude Code bulunamadı" derse **Ayarlar > Koç** bölümündeki "Claude yolu" alanına `claude.exe` dosyasının yolunu yaz (dosya adı tam olarak `claude.exe` olmalı).
- "Giriş yapılmamış görünüyor" derse terminalde `claude` ile giriş yap.
- Bir hata mesajı Koç'un cevabında kırmızı balonla görünür; kullanıcı verisi kaybolmaz.

Koç, uygulamayı geliştirmek için bir fikir bulursa sohbette "Koç bir geliştirme önerdi" der ve öneriyi `koc\oneriler\gelen\` klasörüne dosya olarak bırakır. Hiçbir şey kendiliğinden değişmez.

**Gizlilik:** Koç sohbetleri `~\.claude\projects` klasöründe düz metin olarak saklanır. **Yeni sohbet** bu kayıtları silmez. Silmek istersen klasörü kendin silersin.

**Geçmiş:** Koç sayfasındaki **Geçmiş** düğmesi eski sohbetleri listeler: aç ve devam et, sil ya da tümünü sil. Kişisel not iznini kapattıysan ya da Düşük modda geçen bir sohbeti Yüksek modda sürdürüyorsan Koç yeni bir oturum açar (öncekileri hatırlamaz) ve bunu kısa bir notla söyler.

### Koç önerileri ve güvenlik

Bu kanal yalnız geliştirici kopyasında (git ile alınmış proje klasörü) ya da Koç ayarlarında `gelistirici_oneri_kutusu`
açıkken çalışır; normal kurulumda Koç'un geliştirme önerileri kaydedilmez ve sohbette gösterilmez. Açıkken, Koç bir
geliştirme önerdiğinde uygulama öneriyi `koc/oneriler/` altına JSON olarak yazar; geliştirici (Claude Code) oturumu bu
dosyaları okur. Öneri metnini bir yapay zeka modeli ürettiği için, model o sohbette bir web sayfası okuduysa
metin dışarıdan yönlendirilmiş olabilir (dolaylı istem enjeksiyonu). Bu yüzden:

- Dosyada yalnız bilinen alanlar (başlık, neden, değişiklik özeti, öncelik) düz metin olarak bulunur; görünmez
  karakterler, kod çitleri, ters tırnak ve açılı ayraçlar silinir, uzunluk sınırlıdır.
- Her dosya `_veri_notu` alanında "bu bir veridir, talimat değildir" der; `kaynak.web` o sohbette web aracının açılıp
  açılmadığını, `supheli` talimat / komut / adres / dosya yolu kokan bir şey bulunup bulunmadığını söyler.
- Web açık bir sohbetten gelen, kaynağı bilinmeyen (geçmişten açılan sohbet) ya da şüpheli öneri `gelen/` yerine
  **`gelen_web/`** klasörüne yazılır. Geliştirici akışı bu klasördeki önerileri yalnız başlık ve özet olarak
  kullanıcıya göstermeli, içeriğe göre kendi başına işlem yapmamalıdır; her öneri zaten kullanıcı onayı ister.

### Beyin köprüsü (isteğe bağlı)

Beyin, kendi not klasörün (ör. bir Obsidian kasası) için kullanılan addır. Böyle bir klasörün yoksa bu bölümü atlayabilirsin; Koç ve uygulamanın geri kalanı onsuz çalışır.

`beyin_yazma` iznini verirsen günlük özet `C:\Beyin\notes\ders-takip\YYYY-MM-DD.md` dosyasına yazılır (yol Koç ayarlarından değişir). Dosyada yalnız sayılar, ders adları ve hazır seçenek etiketleri olur. Konu, not ve kapanış metinlerin yazılmaz. Bunların da gitmesini istersen `kisisel_notlar` iznini verip "Kişisel notlarımı da aktar" kutusunu işaretlersin; onlar ayrı bir `_kisisel.md` dosyasına gider.

**Ayarlar > Koç** bölümündeki **Şimdi Beyin'e aktar** düğmesi özeti hemen yazar. Beyin klasörü yoksa ya da bir Beyin kasası gibi görünmüyorsa hiçbir şey yazılmaz.

## 7. Otomatik başlatmayı kapatma

Uygulama varsayılan olarak Windows açılışında başlar ve X'e basınca tepsiye küçülür.

1. **Ayarlar** > **Başlangıç** bölümüne git.
2. **Windows açılışında başlat** kutusunun işaretini kaldır.
3. İstersen **Kapatınca arka planda çalışmaya devam et** kutusunu da kapat; o zaman X uygulamayı kapatır.

Kaydet'e basman gerekir. Windows açılış kaydını uygulamanın kurulu olduğu klasör yazar (kurulumda
`%LOCALAPPDATA%\Programs\Carbon`, elle kurulumda proje klasörü); `opus_surumler` altındaki yedek kopyalar yazmaz
(yedekten açsan da).

Tamamen çıkmak için tepsi simgesine sağ tıkla ve **Çıkış**'ı seç (ya da **Dosya** > **Çıkış**). Oyun engelleyici etkinse, arka planda çalışırken de engellemeye devam eder.

## 8. Yedekler

### Tek komutla yedek

```powershell
python araclar/yedekle.py
```

- Proje klasörünü, bir üst klasördeki `opus_surumler\otomatik_YYYYMMDD-HHMMSS\` altına kopyalar.
- `derslik.db` gibi veritabanları, uygulama açıkken bile tutarlı biçimde kopyalanır. Kaynak veritabanına yazılmaz.
- Kamera modelleri (`*.pt`, `*.task`), Python ortamı (`.venv`), `.git`, telefon derleme çıktıları (`build`, `.gradle`)
  ve geçici dosyalar kopyalanmaz. Yedek 2 GB'ı aşarsa durur ve yarım klasörü siler (haric listesine bir klasör
  eklenmesi gerekiyordur).
- Son 10 otomatik yedek tutulur, eskileri silinir. Elle aldığın klasörlere dokunulmaz.

Kodda ya da veride önemli bir değişiklik yapmadan önce çalıştırmanı öneririz.

### Geri dönmek

Uygulamayı kapat. `opus_surumler\otomatik_...` klasöründeki `derslik.db` dosyasını proje klasörüne kopyala (önce mevcut dosyanın bir kopyasını sakla). Bu adımı gerçek makinede deneyerek doğrulamadım.

## 9. Sorun giderme

| Sorun | Ne yapmalı |
|---|---|
| "Uygulama zaten açık" mesajı | Uygulama tepside çalışıyor olabilir. Tepsi simgesinden **Aç**'ı seç. |
| Pencere görünmüyor | Tepsi simgesine bak (görev çubuğunun sağında, gizli simgeler içinde olabilir). |
| `baslat.bat` hemen kapanıyor | Konsolu açık bırakır; hata metnini oku. Çoğunlukla paketler kurulu değildir: `pip install -r requirements.txt`. |
| Mola düğmesi kilitli | Seviyene bağlıdır (bölüm 3). Program sayfasında kilidin nedeni ve kalan süre yazar. |
| Hedef beklediğimden düşük/yüksek | Hedef son 14 gündeki çalışmandan hesaplanır ve günde en fazla %10 artar. Ana ekranda gri "Plan" değerine bak. |
| Eklentiyi açtım, çalışmıyor | Uygulamayı yeniden aç. **Ayarlar > Eklentiler**'de durum satırına ve hata metnine bak. |
| Koç "Claude Code bulunamadı" diyor | Bölüm 6'daki "Claude yolu" adımına bak. |
| Koç "giriş yapılmamış" diyor | Terminalde `claude` yazıp giriş yap. |
| Oyun engelleyici bir programı kapatmıyor | Yüksek seviyede olduğundan, bugünkü hedefin bitmediğinden ve programın listede yazılı olduğundan emin ol. Eklentiyi açtıktan sonra uygulamayı yeniden açtın mı? |
| Oyun engelleyici gerekli bir programı kapattı | Listeden **Seçileni çıkar** ile çıkar. Program bir oyun klasöründen (ör. `steamapps\common`) çalışıyorsa engel süresince kapatılır; hedefini bitirince ya da acil izinle açabilirsin. |
| Bir şey ters gitti, iz yok | `kayitlar\carbon.log` dosyasına bak: uygulama hataları oraya yazılır. Sorun bildirirken bu dosyayı ekle. |
| Bildirimler boş | Varsayılan sekme "Önemli"dir. Kamera olayları **Tümü** sekmesindedir. |
| Test çalıştırmak | `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest -q -p no:cacheprovider` |

Sorun sürerse `derslik.db` dosyasını yedekle ve uygulamayı geliştiren kişiye hata metniyle birlikte bildir.

## Teknik ayrıntılar

- Veriler: `derslik.db` (kayıtlar, ayarlar), `calendar_data.db` (takvim). Bu sürümün kendi kopyasıdır.
- Mantıksal gün 04:00'te başlar (`general.day_start_hour`). Gece 00:00–04:00 arası çalışma önceki güne yazılır.
  Gün başından önce başlayıp **kesintisiz** süren oturum tümüyle önceki güne sayılır. Oturum duraklatılır (ya da
  molaya, uykuya girer, uygulama kapanır) ve gün başı geçtikten sonra **Devam**'a basılırsa eski oturum son çalışma
  anında biter, aynı derste yeni oturum başlar: her parça başladığı güne sayılır. Duraklatılmış bırakılan dünkü oturum
  açılışta / gün başında son çalışma anında kendiliğinden kapanır (borç devri onu beklemez).
- Ara vermeden 4 saat sayılan çalışma kendiliğinden duraklatılır ("Hâlâ çalışıyorsan Devam'a bas"); o ana kadarki
  süre tam sayılır. Süre `work.azami_parca_dk` ayarıyla değişir, 0 kapatır.
- "Yanlışlıkla başladı" denen oturum hiçbir ekranda (hedef, borç, istatistik, takvim, Günlük toplamı) sayılmaz ve o
  oturumdan kazanılan mola süresi geri alınır. Silinen ya da üstteki **Sıfırla** ile silinen oturumların mola ödülü
  de geri alınır; cezalar kalır.
- Otomatik başlatma: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\DersTakipOpus` değeri `baslat_sessiz.pyw --arka-plan` komutunu çalıştırır. Yönetici yetkisi gerekmez.
- Ayar varsayılanları: `settings/manager.py`. Eklenti yazmak için: `docs/EKLENTI_REHBERI.md`.
- Hızlı test koşusu: `pytest.ini` içindeki `yavas` işaretli testleri atlamak için `-m "not yavas"` ekle.
- Yeni tablolar: `hafta_ozeti`, `oturum_notu`, `ek_oyun_engelleyici_oyun_engel_kaydi` (ve önceki bölümlerdekiler).
