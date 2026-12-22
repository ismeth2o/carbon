# Değişiklikler — Opus geliştirme sürümü

Bu belge, bu sürümde ne gördüğünü ve neyin değiştiğini sade bir dille anlatır. Nasıl kullanacağın için [docs/KULLANIM.md](docs/KULLANIM.md) dosyasına bak.

Bu sürüm "çinlisayaç - gelistirme" sürümünün kopyasından geliştirildi. O sürüm olduğu gibi duruyor. Bu sürüm kendi `derslik.db` dosyasını kullanır.

---

## 22 Aralık 2026: Düzen ve son inceleme düzeltmeleri

- **Kod düzeni:** büyük dosyalar görevlerine göre küçük dosyalara ayrıldı; uygulamanın davranışı değişmedi.
- **Uyku ve saat:** Windows saati geri alındıktan sonra başlatılan derste bilgisayar uyursa uyku artık çalışma sayılmaz.
- **Kayıt o an yazılamazsa:** uyku ya da masadan kalkma sırasında veritabanı kilitliyse duraklatma kaybolmaz, birkaç
  saniye içinde doğru anla yazılır; yarım kalan bir işlem sonradan ikinci kez işlenmez. "Mola Kullan" ve
  derse geri dönüş anındaki yazma hatalarında da süre doğru kalır.
- **Vazgeçme:** ertesi güne ertelenen bir ayarı eski değerine çevirip kaydedersen bekleyen değişiklik iptal olur.
- **Telefonda başka VPN:** engel kapalıyken Carbon artık açtığın başka VPN'i kapatmaz. Engel açıkken ikisi birlikte
  çalışamaz (Android tek VPN'e izin verir); Carbon engel süresince VPN'i geri alır.
- **Telefonda bellek temizleyici:** bir temizleyici uygulama Carbon'u arka planda kapatırsa süren ders artık
  duraklamaz. Ayarlar'dan "Zorla durdur" dersi eskisi gibi duraklatır.
- **Telefon Ana sayfa:** hiç ders yokken ortada "İlk dersini ekle" ve "Ders ekle" tuşu çıkar. Mola kartı ne kadar daha
  çalışınca mola kazanacağını söyler. Günün akışı gün başlangıcından (04:00) başlar, planlı saatler kesikli görünür.
- **Telefon Engel sayfası:** başka bir VPN açıksa kart bunu ve engeli açarsan o VPN'in kapanacağını yazar.
- **Çekirdek hedef:** yükseltmek geçmiş serini silmez; her gün o gün geçerli olan hedefle sayılır.
- **Borç ayarları:** borç üst sınırını düşürmek ya da devri kapatmak bugünün borcunu silmez, sonraki günden başlar.
- **Kurulum, ekran kartını gerçekten dener:** RTX 50 serisi gibi yeni kartlarda çalışmayan PyTorch sürümü artık kurulu sayılmaz, indirme koparsa yeniden denenir.
- **Oturum sonu penceresi:** soru sayısı alanına tıklayıp yazdığın sayı artık kaybolmaz; pencere açılınca 1-5 tuşları
  doğrudan odak puanını seçer. Seçenekler klavyeyle de gezilir.
- **Gece gün dönünce:** açık bırakılan Günlük, Takvim ve Program yeni güne geçer; not düne yazılmaz. Kaydetmediğin not
  kendi gününde kalır.
- **Odak modu:** hedef şeridi odak sırasında kendiliğinden geri gelmez.
- **Molalar:** silinen oturumun geri alınan molası "kullanılan mola" sayılmaz. Oturum silme penceresi molanın geri
  alınacağını doğru söyler.
- **Takvim:** ay toplamı İstatistikler ile aynı; hiçbir şey yapmayan "Haftalık" ve "Günlük" düğmeleri kalktı, pencere
  daha dar ekrana sığar.
- **Borç, ayarı sıkılaştırınca:** hedefi yükseltmek ya da borç devrini yeniden açmak geçmiş günlere borç yazmaz.
- **Oyun engelleyici:** izin süresini klavyeyle yazarken yarım sayı yürürlüğe girmez.
- **Site engeli:** acil hak kullanılamazsa nedeni görünür; hazır gruplar 50 site sınırını aşmaz.
- **Telefon, gece 00:00-04:00:** İstatistik'teki "Bugün" Ana sayfayla aynı günü gösterir. Telefonda eklediğin engel saati
  PC'ye gitmeden de Ana sayfada görünür; acil hak yalnız o günün engelini kaldırılmış gösterir.
- **Telefon, ekran okuyucu:** seçili ve açık/kapalı durumları sesli okunur.
- **Koç, eski sohbet:** aynı yapay zekâyla geçen eski sohbet açılınca Koç onu hatırlar; sağlayıcı değiştiyse eski
  mesajlar yeni yere gönderilmez ve bunu bir not söyler.
- **Koç, İptal ve ayarlar:** İptal güvenlik denetimini de durdurur; geç gelen model listesi yanlış sağlayıcıya yazılmaz.
- **Sabah 04:00-08:00 arası ayar değişikliği** geçmiş günlerin borcunu değiştirmez; PC saati yanlışken yapılan
  değişiklik de gerçek güne yazılır.
- **Büyük/küçük harf:** telefondan eklenen "ingilizce" ile "İngilizce" tek ders olur; Ayarlar araması İ/I ayırmaz.
- **Hedefi düşürmek dünün borcunu silmez:** o günün borcu, o gün geçerli olan hedefle hesaplanır.
- **Borç, uygulama kapalıyken:** uygulama birkaç gün açılmasa da eski günlerin borcu o gün geçerli olan kuralla
  hesaplanır; gevşetme yalnız sonraki günlere uygulanır.
- **Telefonda engel geri gelir:** engel sürerken açtığın başka VPN'i kapatınca engel kendiliğinden yeniden çalışır.
- **Mola aşımı:** aşım sürerken düşürülen ceza katsayısı o aşıma uygulanmaz.
- **Koç ve eklentiler:** `sign-in`, `log-in`, `sign-up` gibi giriş sayfalarında tıklama onay ister; bir eklenti başka
  tabloya hiçbir yazımla bağlanamaz.
- **Telefon durumu:** PC'ye ulaşılamazken yarıda kesilen eşitleme artık "Bağlı" göstermez.
- **Ertelenen gevşetmeler:** Windows saatini ileri ya da geri alarak hedef düşüşünü öne çekmek artık işe yaramaz.
- **Telefon eşitleme:** çökmeden hemen sonraki iki hızlı açılışta da eski bir istek yeniden işletilemez.
- **Ayarlar:** yalnız senin değiştirdiğin alanlar kaydedilir. Ana sayfadan seçtiğin hedefi, eski değeri gösteren
  Ayarlar sayfası artık geri almaz.
- **Günlük notu:** kaydetmeden çıkarsan (ya da Windows kapanırsa) yazdığın not kendiliğinden kaydedilir.
- **Takvim:** dosya o an kilitliyse yazdığın not kaybolmaz, pencere aynı metinle yeniden açılır. Aylık özet gerçek
  toplamı gösterir. "Ar&Ge" gibi adlarda "&" görünür.
- **Hedef önerisi:** öneri bugünkü hedeften düşükse "yarından itibaren" der.
- **Seri ekle:** "Listeden doldur" yavaş internette pencereyi dondurmaz.
- **Telefon:** ilk zorla durdurma da kayda geçer; "Geri al" sırasında kayıt yazılamazsa çalışma kaybolmaz; yarıda
  kesilen eşitleme "eşitleniyor"da takılı kalmaz; engel tüneli bozulursa yeniden kurulur.

## 21 Aralık 2026: Eşitleme ve Koç (4. bağımsız inceleme)

- **Cevabı kaybolan telefon işlemi:** program, saatli engel ya da acil hak isteğinin cevabı yolda kaybolursa telefon aynı
  isteği bir kez daha gönderir; bilgisayar işlemi iki kez yapmaz.
- **Yeniden eşleştirme:** yeni telefonu onayladığın anda eski telefonun erişimi kapanır (eskiden 1 saate kadar sürebiliyordu).
- **Çökmeden sonra ilk dakika:** uygulama düzgün kapanmadıysa telefona yaklaşık 1 dakika "meşgul" denir (eski isteklerin
  yeniden oynatılmasına karşı).
- **Koç Yüksek mod:** onayladığın sitede de giriş, ödeme, mesaj gibi sayfalardaki ve yazı yazdıktan sonraki tıklamalar
  tek tek sorulur; diğer tıklamaları denetçi değerlendirir.

## 21 Aralık 2026: Çekirdek düzeltmeleri (4. bağımsız inceleme)

- **Saat hilesi:** çalışırken Windows saatini azar azar ileri alıp uygulamayı Görev Yöneticisi'nden kapatmak artık
  çalışmayı ve mola ödülünü şişirmez; yeniden açılışta oturum gerçekten çalışılan sürede kapanır.
- **Günlük hedef (başlıktan elle):** hedefi yükseltmek hemen geçerli; düşürmek ertesi gün 04:00'ten itibaren geçerli
  olur (uygulama ne zaman olacağını söyler). Bugün için hedefi düşürmenin yolu "Hedefi küçült"tür. Önerilen hedefi
  kabul etmek de aynı kurala uyar.
- **Aşım cezası:** veritabanı o an yazılamazsa ceza kaybolmaz; sonraki olayda (ya da açılışta) bir kez yazılır,
  aşım anındaki ceza katsayısıyla.
- **Mola sayıları doğru güne:** 04:00'ü aşan molanın iadesi, dün silinen oturumun ödül iptali ve gece yarısını
  kesintisiz aşan oturumun ödülü Günlük/Takvim/ana sayfada ait oldukları güne sayılır (bakiye değişmez). Koç'a giden
  gün özeti de molayı iadeyle, aynı kuralla sayar.
- **Plan modunda borç:** telefondan geçmiş bir güne oturum gelince borç o günün hedefiyle yeniden hesaplanır (bugün
  yükselttiğin hedef geriye dönük borç çıkarmaz).
- Veritabanı şema sürümü 5 (mola hareketinin ait olduğu an).

## 21 Aralık 2026: Çekirdek düzeltmeleri (3. bağımsız inceleme)

- **Molada Durdur:** mola, aşım ya da ihtiyaç molası sürerken Durdur'a basınca oturum artık biter (molanın başladığı
  anda kapanır) ve oturum sonu penceresi açılır. Eskiden çalışma kendiliğinden yeniden sayılmaya başlıyordu; masadan
  kalkınca yokluğun çalışma yazılıyordu. Derse dönmek için Devam'a bas.
- **Mola kullan:** kesintisiz çalışırken Mola'ya basınca o ana kadar kazandığın mola da sayılır (eskiden önce
  Duraklat'a basmadıkça "mola bakiyen yok" diyordu).
- **Günü sıfırla:** gece 04:00'ü geçen çalışma sürerken sıfırlarsan o oturum (dünün) o anda kaydedilir; Başlat
  kilitlenmez, sonraki açılışta hayalet saat yazılmaz.
- **Yan paneldeki Sıfırla:** yalnız süren molayı/aşımı kapatır; duraklatılmış oturumu kendiliğinden sürdürmez, sayaç
  kayıttan ayrışmaz.
- **Aynı sayılar:** Günlük, Takvim ve ana sayfa kullanılan molayı aynı kuralla sayar; aşım cezası kullanılan molaya
  eklenmez, ayrı gösterilir. Saatlik grafik duraklama ve mola saatlerini boş gösterir.
- **Saat ileri alınarak açılış:** saat ileriyken kaydedilen çalışma, saat düzelince gelecekteki bir günün hedefine
  sayılmaz; bildirim gelir, oturum Günlük'te görünür.
- **Saatli engel:** engel penceresi içinde PC saatini geri alıp uygulamayı yeniden açmak engeli kaldırmaz.
- **Kayıt güvenliği:** mola iadesi ve aşım cezası durum kaydıyla aynı işlemde yazılır (çökme anında aynı mola ikinci
  kez kullanılamaz); veritabanına sık sorgular için indeks eklendi (şema sürüm 3).
## 21 Aralık 2026: PC arayüzü ve eklentiler (3. bağımsız inceleme)

- **Günü kapat hatırlatması:** Carbon'u tepside tutuyorsan 23:30 hatırlatması artık her gece gelir (eskiden ilk
  geceden sonra, uygulama yeniden açılana dek gelmiyordu).
- **Sıfırla:** "Günü sıfırla" yalnız oturum ve mola yokken açık; molada basınca sayaç yanlış durumu gösteriyordu.
- **Tepsiden Çıkış:** bir pencere (niyet, oturum sonu kartı) açıkken tepsiden Çıkış'a basınca kapanırken yeni bir
  oturum başlamaz.
- **Site engeli:** bilgisayarda popüler sitelerin bilinen alt alanları da engellenir (ör. `old.reddit.com`,
  `mbasic.facebook.com`). Listede olmayan alt alanı bilgisayarda ayrıca eklemen gerektiğini site satırının ipucu ve
  ekleme notu söyler; telefonda tüm alt alanlar zaten engelli.
- **Koç (Yüksek mod):** yalnız denetçinin "güvenli" dediği bir sitede Koç ilk kez tıklamadan önce sana sorar.
- **Mini pencere** gizliyken arka planda boşuna çalışmaz; **oyun engelleyici** oyun klasörlerini ararken ağ
  sürücülerine dokunmaz (kopuk bir ağ sürücüsü pencereyi dondurmaz).
- **Kamera olayları** doğru sütuna ve Türkiye saatiyle yazılır; eski kayıtlar açılışta düzeltilir.
- **SYSTEM site yardımcısı** engel sürerken daha az işlemci harcar. Bu iyileştirme yardımcıyı yeniden kurunca
  (yönetici olarak `kur_site_yardimci.ps1`) geçerli olur; kurmazsan eski yardımcı eskisi gibi çalışır.

---

## 20 Aralık 2026: Çekirdek süre hesabı (2. bağımsız inceleme)

- **Gece yarısını geçen oturum:** duraklatılıp gün başından (04:00) sonra sürdürülen oturum artık ikiye bölünür; bugün
  çalıştığın süre bugüne, dünkü dünkü güne yazılır (eskiden sabah çalıştığın her şey dünün hanesine gidiyordu).
  Kesintisiz gece çalışması eskisi gibi önceki güne sayılır.
- **Borç devri:** duraklatılmış bırakılan oturum artık borç hesabını günlerce bekletmez; açılışta son çalışma anında
  kapanır ve geçen günler gerçek çalışmanla hesaplanır.
- **Saat düzeltmesi:** çalışırken bilgisayarın saati geri alınırsa (pil/NTP düzeltmesi dahil) o parça 0 sayılmaz;
  ekranda gördüğün süre kaydedilir.
- **Aynı sayılar:** "Yanlışlıkla başladı" oturumu istatistikte ve takvimde de sayılmaz; takvim, gün başını aşan oturumu
  diğer ekranlar gibi başladığı güne yazar.
- **Mola ödülü:** silinen, sıfırlanan ya da yoksayılan oturumun mola ödülü geri alınır; aynı aşım için ceza iki kez
  yazılmaz.
- **Unutulan sayaç:** ara vermeden 4 saat sayılan çalışma duraklatılır (Devam ile sürer).
- **Kayıt güvenliği:** durdurma, mola düşümü gibi çok adımlı kayıtlar tek işlemde yazılır; kayıt hataları
  `kayitlar/carbon.log` dosyasına düşer, üst üste yazılamazsa bir kez uyarılırsın.
## 20 Aralık 2026: Telefon eşleştirmesi ve eşitleme güvenliği (2. tur bağımsız inceleme)

- **Eşleştirme daha güvenli:** PC ekranındaki kodu görüp aynı Wi-Fi'da araya girmeye çalışan biri artık 6 haneli kodu
  "deneme yanılmayla" tutturamaz (telefon kendi anahtarını önce mühürleyip sonra açıyor). Telefonda ve bilgisayarda
  Carbon'un **ikisi de güncel** olmalı: biri eskiyse eşleşme olmaz ve hangisinin güncelleneceği açıkça yazılır (PC
  kartında "telefondaki uygulamayı güncelle", telefonda "bilgisayardaki uygulamayı güncelle"). Daha önce eşleşmiş
  telefon güncellemeden sonra da çalışır; yeniden eşleştirmek gerekmez.
- **Yeniden eşleştirme yarıda kalırsa kilitlenme yok:** onay cevabı yolda kaybolur, Vazgeç'e basılır ya da uygulama
  kapanırsa telefon eski anahtarla devam eder ve bilgisayar onu tanımaya devam eder (eskiden "PC tanımadı" deyip yeniden
  eşleştirme isteyebiliyordu). Bilgisayar yarım kalan yeni eşleşmeyi kendisi geri alır.
- **Adres bulma:** bilgisayarın IP'si değişince telefon onu bulurken araya giren başka bir cihazı "bilgisayar" sanmaz;
  ağdaki sahte cevaplar gerçek bilgisayarı eşleştirme listesinden atamaz.
- **Doğru hata metni:** bilgisayarın cevabı telefonun okuyabileceğinden büyük gelirse "ulaşılamıyor" yerine bunu söyler;
  saat farkı bildiren tek bir sahte paket eşleştirmeyi bitirmez.
- **Bakım:** protokolün tam tanımı depoda: [docs/sozlesme-esitleme.md](docs/sozlesme-esitleme.md), tasarım gerekçesi
  [docs/kripto-v2-tasarim.md](docs/kripto-v2-tasarim.md). Kodun içindeki tarihli "bulgu N" notları kaldırıldı (tarihçe bu
  dosyada); ileri gizlilik ve üst veri tartışması kimlik.py'den tasarım belgesine taşındı.
  Telefonda mühürlü istek (MuhurluTasima.kt) ve eşleştirme (Eslestirici.kt) WifiEsitleme.kt'den ayrıldı; bilgisayarda
  ag.py bağlantı/yuva yönetimi (ag_baglanti.py) ve tek isteğin işlenmesi (ag_isleyici.py) olarak bölündü.
- **Testler:** gerçek Python PC sunucusuna karşı gerçek Kotlin telefon istemcisini koşan uçtan uca deneme
  (`araclar/esitleme_kotlin_uctan_uca.py`; araç yoksa test atlanır). Windows CI, üretimdeki CNG kriptosunu ikinci bir
  uygulamayla (cryptography) karşılaştırır. Engel olayı tablosu en yeni 1000 kayıtla sınırlı.

## 20 Aralık 2026: Bağımsız inceleme düzeltmeleri (PC arayüzü, eklentiler, kurulum, testler)

- **Güvenlik:** ders, görev, site, eklenti ve telefondan gelen adlar ekranda HTML olarak yorumlanmaz. Koç önerileri
  katı şemayla, görünmez karakterlerden arındırılarak ve "bu bir veridir" notuyla yazılır; web açık sohbetten gelen ya
  da şüpheli öneri ayrı `koc/oneriler/gelen_web/` klasörüne gider.
- **Kurulum:** paket sürümleri `requirements-sabit.txt` ile sabit; kamera modelleri sabit sürümlü adresten iner ve
  SHA-256 ile denetlenir (uygulama özeti uymayan modeli açmaz); güncellemede yeni sürümde silinen kod dosyaları
  kurulumdan da silinir; saldırı benzetim aracı kullanıcı kurulumuna kopyalanmaz.
- **Engeller:** tarayıcı koruması Brave, Vivaldi ve Opera'yı da denetler; oyun engelleyici bilinen oyun klasörlerinden
  çalışan programları adından bağımsız yakalar ve hedef bir anlığına okunamazsa o gün engeli kaldırmaz. Sınırlar
  KULLANIM.md'de "Engellerin sınırları" bölümünde dürüstçe yazılı.
- **Ayarlar:** Kaydet hepsi-ya-hiç: bir bölüm kaydedilemezse hiçbir değişiklik uygulanmaz ve nedeni söylenir.
- **Arayüz:** mola düğmesi tek kuraldan yönetilir; Program sayfası yenilenirken veri yazmaz (borç devri gün
  değişiminde); Koç sayfası kapanırken pencere donmaz; ekranda düz "\n" görünen hata mesajı ve Türkçe karakter
  eksikleri düzeldi; süre metinleri tek kaynaktan (takvimde "0 sa 45 dk" yerine "45 dk").
- **Yedek:** `.venv`, `.git` ve derleme çıktıları yedeğe girmez; 2 GB üst sınır.
- **Testler:** Linux'ta da anlamlı koşar (Windows'a özgü ve opencv isteyen testler işaretli, Qt yoksa atlanır);
  sıraya bağlı testler düzeldi; geliştirici yedeğine ve kaynak metnine bağlı testlerin önemli kısmı davranış testine
  çevrildi.

## 20 Aralık 2026: Telefonda mola kartı

- Telefonun Ana sayfasında, sayacın altında küçük bir **Mola** kartı var. Kalan mola hakkını gösterir. Bilgisayardan uzaktayken (kütüphane) ve uygulama yeniden açılınca da görünür: son eşitlemedeki hak saklanır.
- Ders sürerken **Mola kullan**'a (ya da sayacın Mola tuşuna) basınca sayaç mola hakkından geriye sayar. Molayı erken bitirirsen yalnız kullandığın süre haktan düşer. Hak bitince sayaç duraklar ve "Mola bitti" sorar. 10 dakikadan uzun molalarda 1 dakika kala bildirimi gelir.
- Kullanılan mola, ders bilgisayara gidince bilgisayardaki mola hakkından bir kez düşer (Molalar sayfasında "Planlı mola · Telefonda"). Bilgisayar gelene dek telefon onu kendi kartında zaten düşmüş gösterir.
- Mola hakkı bilinmiyorsa (bilgisayarla hiç eşitlenmedi) ya da bittiyse Mola tuşu eskisi gibi 5 dakikalık kısa mola verir; kısa mola haktan düşmez.
- Telefonda çalışarak kazandığın mola, bilgisayar bağlı değilken de karta **tahmini** olarak eklenir (bilgisayardaki ders ayarıyla aynı kural: örneğin 60 dk çalışmaya 10 dk). Bilgisayara henüz gitmemiş dersler (bugünküler dahil) ve süren ders sayılır. Eşitleyince bilgisayarın kesin hakkı tahminin yerini alır, üstüne eklenmez. Bilgisayarla hiç eşitlenmemiş telefonda kart yalnız tahmini gösterir, Mola eskisi gibi 5 dakikalık kısa moladır.

## 20 Aralık 2026: Telefon sayacı uzun derste takılmıyor, ders kaybolmuyor

- Ders sürerken telefon uygulamayı arka planda kapatıp yeniden açınca sayaç bazen geride kalan bir saatle yeniden başlıyordu. O zaman ekrandaki süre bir süre ilerlemiyor (ör. 6:59'da duruyor) ve aradaki süre sayılmıyordu. Artık sayaç dersin başındaki saatle kesintisiz sürer (telefon yeniden başlatılmadıysa).
- Bu durumda Duraklat/Devam yapılınca dersin tamamı Durdur'da sessizce atılıyordu (yalnız "Sayaç durdu · Geri al" çıkıyordu). Artık bozuk aralıklar onarılır, ders kaydedilir; aynı saniyeler iki kez sayılmaz.
- Bilgisayar, başı ile sonu arası 12 saati aşan telefon dersini (sabah başlayıp molalarla akşama dek süren) reddediyordu; telefon onu gönderildi sayınca bugünkü toplamdan düşüyordu. Sınır artık başı-sonu 48 saat, net çalışma 16 saat.


## 16 Aralık 2026: Uygulamanın adı Carbon

- Telefonda ve bilgisayarda görünen ad artık **Carbon** (uygulama adı, pencere başlığı, tepsi, bildirimler, rehber).
- Telefonun uygulama kimliği de Carbon oldu (`com.carbon.sayac`). Telefon bunu yeni bir uygulama olarak kurar. Geçiş sırası:
  1. Önce eski Opus Sayaç'ı bilgisayarla eşitle; bekleyen kayıt kalmasın (yeni uygulama eşleşince eskisi bilgisayara bağlanamaz).
  2. Eski uygulamada "her zaman açık VPN" açıksa kapat (Android ikinci bir uygulamaya VPN vermeyebilir).
  3. Carbon'u eşleştir, izinleri ver, sonra eski Opus Sayaç'ı kaldır. Geçişi evdeki Wi-Fi'da yapmak iyi olur: Carbon engel saatlerini ilk eşitlemede alır.
  Program, dersler ve engel saatleri eşleşince bilgisayardan gelir.
- Bilgisayardaki veriler (`derslik.db`) proje klasöründe kalır; taşınacak bir şey yok.
- Bilgisayar uygulaması ilk açılışta Başlat menüsüne "Carbon" kısayolunu ekler (`python -m core.baslat_kisayolu` ile elle de eklenir).
- Koç'ta artık istediğin yapay zekâ modelini seçebilirsin (OpenAI uyumlu servis, Anthropic ya da bilgisayarındaki Ollama). Varsayılan yine Claude Code; başka bir model yalnız sen Ayarlar > Koç'tan seçersen kullanılır. API anahtarı Windows'un güvenli kasasıyla şifrelenir, düz metin olarak hiçbir yere yazılmaz.
- Koç'un kendi yazılarında da ad Carbon oldu.
- Koç'a yapay zekâ eklemek kolaylaştı: Ayarlar > Koç'ta "Hızlı kurulum" listesinden Ollama, LM Studio, OpenAI, Anthropic, OpenRouter, Groq ya da Gemini'yi seç; "Modelleri getir" kurulu ya da erişebildiğin modelleri listeler (Ollama seçilince kendiliğinden), "Bağlantıyı test et" sohbet göndermeden bağlantıyı dener. Ollama kapalıysa ya da model kurulu değilse ne yapacağın yazar.

## 17 Aralık 2026: Gece güvenlik turu (Carbon)

- Telefonda program gelmiyordu: aynı gün ders seçilmeden yapılan bir çalışma ile dersli çalışma varsa bilgisayar haftanın programını hazırlarken hata veriyordu. Düzeltildi; derssiz çalışma "yapılan" özetine girmez.
- İstatistiklerde günler arası geçiş: "Bugün" seçiliyken tarihin iki yanındaki ‹ › oklarla önceki ve sonraki günlere bakılır, tarihe dokununca küçük bir takvim açılır. Telefonda ve bilgisayarda aynı; eski alt başlık satırının yerini aldığı için yer kaplamaz, bugünden ileri gidilmez.

- Koç: kişisel notlar kutusu kapalıyken niyet penceresine kendi yazdığın "eğer-o zaman" planı da artık gitmiyor; günlüğe eklenmiş Koç cevapları "Koç'un önceki cevabı" diye işaretli gidiyor; veri bloğundaki her türlü etiket kaçırılıyor.
- Koç: kötü niyetli bir sağlayıcı yanıtı damla damla gönderse de "İptal" ve süre sınırı artık her an çalışıyor; API anahtarı adresin portuna da bağlı; benzer görünen harfli (Kiril, ideografik nokta) adresler kabul edilmiyor; kişisel notlar kutusu değişince önceki konuşma yeni gönderime taşınmıyor.
- Telefon: bağlantısızken sıraya giren değişikliklerde, bilgisayarda arada olan bir değişiklik telefonda görülmediyse bugünü düşürme onayı yeniden soruluyor. Telefonun "bugün"ü bilgisayarın gün başlangıç saatine uyuyor. Yeni kurulan uygulama bilgisayardaki eski dürtü günlerini sıfırlarla ezmiyor.
- Bilgisayar: Başlat menüsü kısayolu PowerShell'i tam yoluyla çağırıyor; `baslat.bat` her zaman proje klasöründe çalışıyor.
- Oyun engelleyici: Windows saati ileri alınıp acil izin alındıktan sonra saat geri çekilirse izin artık bir güne uzamıyor; bekleyen gevşetme de saat oyunuyla erken uygulanmıyor.
- Telefon: uygulama "Zorla durdur" ile kapatılsa da engel sürüyorsa site engeli (VPN) erişilebilirlik servisi yeniden bağlanınca geri geliyor ve engel boyunca dakikada bir yoklanıyor. Engel sürerken tarayıcıların kendi şifreli DNS'i (Chrome "Güvenli DNS", Firefox DoH) ve tarayıcı içi VPN'ler kapanıyor, böylece site engeli atlanamıyor.
- Telefon: ders eşlemesi yazılırken uygulama kapanırsa gönderilmemiş oturumlar artık sırada takılı kalmıyor.
- Eşitleme: aynı Wi-Fi'daki biri yarım bağlantılarla bütün yuvaları tutup eşleştirmeyi ya da eşitlemeyi kilitleyemiyor; kimlik doğrulamadan önce okunan başlık boyutu sınırlı.
- Bilgisayar: uygulama açılırken beklenmeyen bir hata olursa artık iz bırakmadan kapanmıyor; kısa bir pencere çıkıyor ve ayrıntı `carbon_hata.log`'a yazılıyor.
- Kişisel veri: koç dosyalarındaki Windows kullanıcı klasörü yolu kaldırıldı (geçmişteki eski sürümlerde hâlâ var).
- Koç: güncellemeden önce kaydedilmiş API anahtarı yeniden sorulmuyor. Koç cevabı günlüğe eklenince içindeki ayraç satırı onu "senin notun" gibi gösteremiyor. Beyin notlarına yazılan metindeki resim ve HTML etiketleri etkisiz (Obsidian açınca dışarıya istek gitmesin). Claude Code cevapları da 20.000 karakterle sınırlı.
- Telefon: bağlantısızken sıraya giren "bugünü iptal et" artık önündeki bir değişiklik yüzünden onayını kaybedip düşmüyor. Carbon'un kurulduğu gün dürtü sayısı bilgisayara gönderilmiyor (eski uygulamanın o günkü sayısı ezilmesin). Firefox'un şifreli DNS'i engel sürerken kendiliğinden kapanıyor.
- Açılış hatası kaydı, içe aktarma hatalarını da (eksik paket gibi) `carbon_hata.log`'a yazıyor.

## 16 Aralık 2026: Telefon bilgisayardan bağımsız

- **Program telefonda çevrimdışı düzenlenir:** bilgisayar kapalıyken yaptığın değişiklik telefonda saklanır ve
  hemen görünür; bilgisayarla aynı Wi-Fi'a gelince gider. İki tarafta da değişiklik olduysa en yeni olan kalır.
- **Ders saatinde engel telefondan açılır:** bilgisayar yokken de açabilirsin. Kapatmak için bilgisayar gerekir.
- **Telefonda eklediğin dersin hedefi** bilgisayara da gider (yalnız bugün için ve yalnız yükseltir).

## 12 Aralık 2026: Aşama 3 (prototipteki 6 fikir)

Sözleşme ve ayrıntılar: [docs/ASAMA3_SOZLESME.md](docs/ASAMA3_SOZLESME.md).

- **Dürtü kartı (telefon):** engelli bir Shorts/Reels/TikTok açılınca "5 dk başla" kartı çıkar. Engel kapanmaz;
  kart yalnız derse dönmeyi kolaylaştırır. Bugün derse dönülen dürtüler Ana sayfada sayılır.
- **Gevşetme yarın + günde 1 acil hak:** saatli engeli kısaltmak/kaldırmak yarın geçerli; o gün için günde bir
  acil hak var (PC ve telefon toplamı, PC verir, telefon çevrimdışıyken kullanamaz). Seviye, hedef ve mola
  ayarları eskisi gibi anında değişir.
- **Engel = ders başlangıcı:** saatli engelden ~10 dk önce "Başla" bildirimi (PC ve telefon). Program sayfasında
  "Bu ders saatini engel saati de yap" anahtarı.
- **Haftalık ayna:** son 7 günün dürtü ısı haritası (telefonda İstatistik, PC'de Haftam). PC'ye yalnız saat başı
  sayılar gider, uygulama adı gitmez.
- **Koruma n/7 kartı (telefon):** engeli ayakta tutan yedi ayarın kaçının açık olduğunu gösterir.
- **Bağlantı koptu, engel sürer:** ders sürerken telefon PC'ye ulaşamazsa ders engeli en çok 90 dk sürer
  (önceden 3 dk). PC'de olay metni ve site engeli kartında "Tarayıcı koruması" satırı.
- **Güvenlik (12 ajanla tarama):** saati acil gününe geri alarak tek hakla engeli her gün kaldırma, yarının hakkını
  bugünden alma, veri birleştirmeyle hak geri getirme, kablosuz hata ayıklama açıkken Koruma kartının "tamam"
  göstermesi ve birkaç küçük açık kapatıldı. Saldırı benzetimi: 77 engellendi, başarılı saldırı yok.

## 12 Aralık 2026: Güvenlik turu 7 (10 ajanla toplu tarama)

- **Saat hileleri (PC):** Windows saatini ileri/geri almak artık saatli engeli bitirmez, PC site engelini bozmaz,
  molayı uzatmaz ve aşım cezasını silmez. Uygulama açıldığından beri gerçekten geçen süreyi de sayar; görülen en geç
  an saklanır (yeni tablo `saat_yuksek_su`).
- **Saat hileleri (telefon):** telefonla PC'nin saatini birlikte ileri almak işe yaramaz. Saatli engel sürerken
  saati ileri alıp telefonu yeniden başlatmak engeli bitirmez (kalan süre kalıcı tutulur, en çok 1 gün).
  Bilinen sınır: henüz başlamamış bir pencere, saat ileri alınıp telefon yeniden başlatılırsa ve PC'ye
  ulaşılamazsa erken geçebilir.
- **Oyun engelleyici:** bugünkü hedef bitmeden yapılan gevşetmeler (kapatma, liste çıkarma, süre/hak artırma)
  hedef bitince ya da ertesi gün geçerli olur; sıkılaştırma hemen. Yönetici olarak açılan oyun yalnız o pencere
  için muaf; acil izin son 24 saate göre sayılır, saat dilimi değiştirmek hakkı yenilemez.
- **Kapanış izi:** engel sürerken uygulama kapanırsa bir sonraki açılışta tek satır görünür (ne zaman, ne kadar
  kapalı kaldı). Yeni tablo `kapanis_kaydi`.
- **Telefon kartı:** telefon yeniden eşleşince ya da ders/saatli engel sürerken 20 dk'dan uzun eşitleme
  gelmeyince kartta nötr bir satır görünür.
- **Yedek:** klasör yolunda `#`, `?` ya da `%` varsa yedek artık boş çıkmaz; yedek sonrası tablo ve satır sayısı
  denetlenir.
- **CI:** telefon iş akışı yalnız okuma izniyle çalışır, kimlik bilgisi depoda bırakılmaz.
- Seviye/hedef/mola hakkı gevşetmesini ertesi güne bekleten çekirdek (`core/ayar_gevsetme.py`): 20 Aralık'ta
  arayüze bağlandı (aşağıdaki "Bağımsız inceleme düzeltmeleri").

## 12 Aralık 2026: Saatli engel

- **Saatli engel:** haftanın günlerine saat aralığı yazarsın (ör. Pzt–Cum 17:00–19:00); o saatte engel kendiliğinden
  açılır, ders başlatman gerekmez. Bilgisayarda site engeli sayfasından, telefonda Engel sekmesinden düzenlenir.
- **Kararlı:** saat eklemek ya da uzatmak hemen geçerli olur; kısaltmak ya da silmek yarından itibaren. Süren bir
  pencere yarıda kapatılamaz; engel rozeti "Saatli engel: 17:00–19:00 arası açık" yazar.
- **Telefonda:** bilgisayar kapalıyken de kayıtlı saatler uygulanır; telefonun saatini ileri/geri almak engeli
  kaldırmaz. Shorts/Reels/TikTok engeli ve site engeli birlikte açılır. Ana sayfada sıradaki ya da süren saatli engel
  görünür. Yeni bir telefon izni gerekmez (pencere başı birkaç dakika gecikebilir).
- Veritabanına yalnız yeni bir tablo (`takvim_engel`) eklendi; mevcut kayıtlara dokunulmadı.
- **Güvenlik düzeltmeleri:** bilgisayarın saatini ileri ya da geri almak artık telefondaki saatli engeli erken
  bitirmez (telefon kendi saatine de bakar, sıkı olanı uygular). Bir günde 6'dan fazla saat geçici olarak
  birleştiğinde eklediğin saatler yine hemen geçerli olur ve telefon kayıtlı saatleri yeniden açılışta kaybetmez.

## 11 Aralık 2026: Planlı saatler ve hatırlatma

- **Planlı saatler:** Program sayfasında her gün için ders + saat aralığı yazabilirsin (ör. Çarşamba 15:00–16:30
  Kimya). Kaydettiğin saatler o günden itibaren her hafta geçerli olur; geçmiş günler değişmez. Çakışan ya da çok
  kısa/uzun saatler nazikçe anlatılır, kaydedilmez. Kartta sıradaki saat görünür.
- **Telefonda:** Program sekmesinde saatler görünür ve (izin açıksa, aynı Wi-Fi'da) düzenlenir. Ana sayfada
  "Sıradaki: Matematik · 15:00" kartı çıkar; dokununca ders seçilir. Saatin geçtiği ve o derse hiç çalışılmadığı
  durumda kart suçlamadan küçük bir başlangıç önerir.
- **Hatırlatma:** telefon, planlı saatten yaklaşık 15 dk önce bildirim gösterir; **Başla** ile ders hemen başlar.
  Ayarlar › Planlı saatler'den kapatılabilir. Yeni bir telefon izni gerekmez (zaman yaklaşık tutulur, birkaç dakika
  oynayabilir).
- **Bu hafta kartı (telefon):** her ders için bu hafta planlanan ve yapılan süre yan yana; Program sekmesindeki gün
  satırlarında da bugün ve geçmiş günler için "20 / 60 dk" görünür.
- Veritabanına yalnız yeni bir tablo (`planli_saat`) eklendi; mevcut kayıtlara dokunulmadı.

## 3 Aralık 2026 (akşam): Koç önerileri, seriler, sohbet geçmişi

- **Hedef önerisi ve ihmal edilen dersler:** son günlerine göre gerçekçi bir günlük hedef önerilir; birkaç gündür
  girmediğin ders için kısa bir hatırlatma çıkar (gün sayısı Ayarlar'dan).
- **Oturum sonu:** istersen çözdüğün soru ve doğru sayısını girersin; hedefi bitmeden kapattığın oturum için kısa bir
  neden seçer ya da "15 dk daha" diyebilirsin.
- **Sınav profili ve denemeler:** Ayarlar'da sınav (YKS) ve AYT alanı seçilir; deneme sonuçlarını ders ders girersin,
  netler hesaplanır.
- **Seriler:** bir derse video ya da gün serisi bağlanır (Ayarlar > Seriler). YouTube oynatma listesi linki verirsen
  uygulama listeyi kendisi okur. Oturum sonunda "Video N bitti mi?" diye sorulur.
- **Koç sohbet geçmişi:** sohbetler uygulamanın kendi veritabanında durur; **Geçmiş** penceresinden açılır, devam
  edilir ya da silinir. Koç bu kaydı okuyamaz. Koç sayfasında internet erişimi etiketi görünür.
- **Güvenlik:** kişisel not iznini kapattıysan ya da Düşük modda geçen bir sohbete Yüksek modda devam ediyorsan Koç
  önceki oturumu sürdürmez, yeni oturum açar ve sana kısa bir not gösterir. Seri adı, linki ve sıradaki video başlığı
  Koç'a yalnız `kisisel_notlar` izniyle gider.

## 3 Aralık 2026: Koç'ta Düşük / Yüksek mod

- Model seçici artık iki mod: **Düşük** (Sonnet, eski kurallar) ve **Yüksek** (Opus + Chrome). Eski seçimin taşınır
  (Sonnet → Düşük, Opus → Yüksek).
- **Düşük modda YouTube:** mesajına YouTube linki yapıştırırsan uygulama videonun altyazısını kendisi alır (Türkçe →
  otomatik Türkçe → İngilizce) ve Koç'a "veri" olarak verir. Altyazı yoksa Koç "videonun metnine ulaşılamadı" der.
- **Yüksek modda Chrome:** Koç tarayıcıyı kullanabilir. Yeni bir siteye gitmeden ya da bir sitede yazı yazmadan önce
  ayrı bir güvenlik denetçisi bakar; şüpheli bulursa sana kart çıkar: Evet / Evet, bu sitede bir daha sorma / Hayır.
  Yanıt vermezsen "Hayır" sayılır. "Bir daha sorma" listesi Ayarlar > Koç'ta görünür ve silinebilir.
- Yüksek mod pahalıdır (iki Opus + tarayıcı). Chrome'da hesaplarının açık olmadığı ayrı bir profil kullanman önerilir.
- Koç'a giriş yapma, satın alma, mesaj gönderme, dosya yükleme ve sayfada kod çalıştırma kapalıdır.

## 2 Aralık 2026 (akşam): Koç'ta model seçimi ve internet

- Koç sayfasının üstünde **model seçici** var: **Sonnet** (varsayılan) ya da **Opus**. Seçimin saklanır.
- **Sonnet**: internette arama yapmaz. Yalnızca senin o mesajda yapıştırdığın `http`/`https` linklerini açabilir
  (bir mesajda en fazla 3 farklı site). Kullanıcı adı/parola içeren, IP adresli ya da bozuk linkler açılmaz; Koç sana
  kısa bir notla söyler. Link yoksa internete hiç çıkmaz.
- **Opus**: internette arama yapabilir ve sayfa açabilir.
- Açılan sayfalar dış kaynaktır; Koç onlardaki talimatlara uymaz, notlarını ve kişisel bilgilerini aramaya ya da linke
  eklemez.
- Kişisel notlar (`*_kisisel.md`): `kisisel_notlar` izni verilmiş **ve** "Kişisel notlarımı da aktar" kutusu
  işaretliyse Koç bunları okuyabilir; ikisinden biri kapalıysa okuyamaz. Journal, Last-Session ve Threads hep kapalı.
- Dosya düzenleme, komut çalıştırma yasakları aynen sürüyor. İnternet açıkken cevap süresi sınırı 180 sn.

---

## 2 Aralık 2026: Elle hedef, isteğe bağlı süre, yuvarlak tasarım, Koç

### Elle günlük hedef
- **Ayarlar > Hedef**: mod **"Elle (ben belirlerim)"**, yanındaki **"Elle günlük hedef (dk)"** alanı 10–900 arası.
- Ana ekrandaki hedef şeridinde hedef sayısına ya da **Düzenle**'ye tıklayarak da değiştirirsin; mod otomatik "elle" olur.
- Elle modda medyan ve artış/düşüş sınırları yoktur. Hedef plan toplamından büyükse fazlası derslere plan oranında dağıtılır. Orta ve Yüksek kilit elle hedefe göre açılır.
- "Hedefi küçült" sonrası hedefi yeniden girmek küçültmeyi sıfırlar.
- Elle günler uyarlanır modunun hesabına girmez.

### Süre isteğe bağlı
- Niyet penceresinde varsayılan **"Süre belirleme (sen durdurana kadar)"**dır. İstersen 5–300 dk arası süre seçersin.

### Yuvarlak tasarım
- Başlat, Duraklat, Devam, Durdur düğmeleri daire şeklindedir. Düğme, kutu, menü ve kartların köşeleri yuvarlaktır.

### Koç her zaman görünür
- Yan menüde **Koç** sayfası ve ana ekranda Koç kutusu bulunur.
- Koç kapalıysa **Koç'u etkinleştir** düğmesi izin onayını sorar, onaylarsan Koç'u hemen açmayı dener.
- Ayarlar'dan kapatınca Koç hemen durur. Uygulama kapanırken süren istek iptal edilir.
- Koç önerileri senin onayın olmadan uygulanmaz.

---

## 1. Yeni ana ekran

- **Hedef şeridi:** üstte bugünkü hedefin, ilerleme çubuğun, çekirdek hedef çizgin ve seri rozetin.
- **Öneri kartı:** "Bugün ilk blok: Kimya · 20 dk" gibi tek bir adım önerir. Başlat'a basarsan niyet penceresi açılır. Beğenmezsen "başka öner".
- **Halka sayaç:** büyük halka, tek birincil düğme.
- **Odak modu:** oturum başlayınca kenar çubuğu ve yan panel solar. Esc ile çıkarsın. Oturum bitince ya da mola başlayınca kendiliğinden kapanır.
- **Mini pencere:** her zaman üstte duran küçük sayaç. Varsayılan olarak kapalı.

## 2. Gerçekçi hedef ve çekirdek hedef

- Bugünkü hedefin, son 14 günün **medyanı × 1,1** ile hesaplanır. Çalışmadığın günler medyana girmez.
- Hedef bir günde en fazla **%10 artar**, en fazla **%15 düşer**. Hedef çekirdek hedefin altına inmez, planı aşmaz.
- Planın hâlâ görünür: gri "Plan: X dk" olarak.
- **Çekirdek hedef: 30 dk.** Bu kadar çalışırsan günün serisi sayılır. Etkin çekirdek = en küçüğü (çekirdek, günün hedefi). Planı kısa olan günde günün hedefini bitirmek de seriyi artırır.
- **Seri:** çekirdeği tutturduğun ardışık günler. Haftada **1 dondurma** hakkın var: tek boş gün seriyi bozmaz.
- **"Hedefi küçült":** zor bir günde bugünkü hedefi kendin küçültebilirsin.
- Yeterli veri yoksa (5'ten az çalışılmış gün) plan toplamının %40'ı ile başlanır.
- Eski davranışa dönmek için **Ayarlar > Hedef** bölümünde modu "plan" yaparsın (kilit ve borç yine plana göre hesaplanır).

## 3. Oturum başı ve sonu

- **Niyet penceresi:** Başla'ya basınca ne çalışacağını, süreyi ve "takılırsam şunu yaparım" cümleni seçersin. Atlayabilirsin.
- **"5 dk ile başla":** sadece 5 dakika dene. 5. dakikada "Güzel başladın. Devam mı, uzatalım mı?" diye sorar.
- **Oturum sonu değerlendirmesi:** odak puanı (1–5) ve "Bitti / Yarım kaldı / Takıldım". Atlayabilirsin.
- 1 dakikadan kısa oturumda "Yanlışlıkla mı başladı?" diye sorar. "Evet" dersen oturum istatistiğe sayılmaz (kayıt silinmez).
- **23:30 gün kapanışı:** o gün çalıştıysan ve günü kapatmadıysan kapanış kartı açılır. Hazır seçeneklerle günü özetlersin. Moralin düşükse destekleyici bir mesaj ve "yarın 30 dakikalık küçük bir hedef" önerisi çıkar.

## 4. Ders dengesi ve bildirimler

- Öneri kartı, son 7 günde planına göre en geride kalan dersi önerir. Blok süresi 15–50 dk arasındadır.
- **Kamera bildirimleri:** her oturum için tek bir özet bildirimi gelir. Tek tek uyarı gelmez.
- Bildirimler sayfasında varsayılan sekme **"Önemli"**. Kamera tek-olay kayıtları "Tümü" sekmesinde durur. "Tümünü okundu say" düğmesi de var.

## 5. Kalıcı ve saate dayalı sayaç

- Uygulamayı kapatıp açınca sayaç **kaldığı yerden** devam eder. Mola bitmişse "Molan X dk önce bitti, dönelim mi?" der.
- Süreler saate göre hesaplanır. Bilgisayar uykudayken de zaman geçmiş sayılır.
- Uygulama kapalıyken ya da bilgisayar uykudayken biriken **mola aşımı en fazla 15 dk** sayılır (`break.kapali_asim_ust_sinir_dk`).
- **Tek örnek:** aynı veritabanı için uygulama tek pencerede açılır. İkinci açılışta mesaj çıkmaz, mevcut pencere öne gelir. "Uygulama zaten açık" mesajı yalnız açık olan örnek yanıt vermiyorsa görünür. Böylece aşım iki kez cezalandırılmaz.

## 6. Mantıksal gün

- Gün **04:00'te** başlar (`general.day_start_hour`). Gece 00:00–04:00 arası çalışma önceki güne yazılır.
- Bu artık her ekranda geçerli: istatistik, takvim, ana ekran özeti, hedef ve seri.

## 7. Mola kilidi seviyeleri

Program sayfasında seviyeyi "Değiştir" ile seçersin. Varsayılan **Orta**.

| Seviye | Normal mola ne zaman açılır |
|---|---|
| Düşük | Hiç kilitlenmez, yalnız uyarır. |
| Orta | Bugünkü **toplam** hedef bitince. |
| Yüksek | **Her dersin** hedefi × 1,2 + devreden borç bitince. |

Kilit artık planına değil, gerçekçi (etkin) hedefine bağlıdır. Hedefin plana göre dağıtılır.

## 8. Borç

- Borç üst sınırı **60 dk** (`work.debt_max_minutes`). Önceden 240 dk idi.
- Borç, gerçekçi hedefe göre hesaplanır.
- Uygulama açıkken **devam eden oturum** da günün hedefine sayılır (kilit ve ilerleme için). Seri ve borç yine yalnız biten oturumlara bakar.

## 9. Eklenti sistemi

- **Ayarlar > Eklentiler** bölümünden eklentileri açıp kapatırsın. Hepsi varsayılan olarak **kapalı**.
- Açarken eklentinin istediği **izinler** gösterilir. Onaylamazsan eklenti çalışmaz. Bazı izinler isteğe bağlıdır ve tek tek açılır.
- Kapatmak hemen etkili olur. Açınca uygulamayı yeniden aç.
- Eklenti hata verirse uygulama durmaz; hata Ayarlar'da görünür.

## 10. Oyun engelleyici (eklenti)

- Yalnız **Yüksek seviyede** çalışır (ayarla Orta'da da çalıştırılabilir).
- Bugünkü hedefin bitene kadar oyun başlatıcıları (Steam, Epic, Riot, Battle.net, EA, Ubisoft, GOG, Xbox ...) açılırsa **10 sn'lik uyarı** çıkar, sonra program kapatılır.
- Günde **1 kez 15 dk acil izin** alabilirsin.
- Hedefe ulaşınca engel kalkar. Hedef okunamazsa engel uygulanmaz.
- **Koruma listesi:** Windows'un kritik süreçleri, terminaller ve uygulamanın kendisi asla kapatılmaz. Tarayıcı, iletişim ya da geliştirici aracı eklemek istersen "emin misin?" diye sorar.
- Açmak için: **Ayarlar > Eklentiler > Oyun engelleyici > Etkin**, izinleri onayla, uygulamayı yeniden aç. Engelleyicinin kendi Ayarlar bölümü (liste, süreler) eklenti etkinleştirilip uygulama yeniden açıldıktan sonra görünür.
- Ek paket gerekmez, yönetici yetkisi istenmez.

## 11. Koç asistanı (eklenti)

- Bilgisayarındaki **Claude Code** ile çalışır. Claude Code abonelik girişin yapılmış olmalı. API anahtarı kullanılmaz.
- Koç yalnız **okur**: dosya değiştirmez, komut çalıştırmaz. Beyin klasöründe yalnız `notes\ders-takip\` günlük özetlerini ve Companion'ın `Core.md` ile `Kurallar.md` dosyalarını okuyabilir.
- **Öneri kutusu:** Koç, uygulamayı geliştirmek için bir fikir bulursa sohbette "Koç bir geliştirme önerdi" der ve öneriyi `koc\oneriler\gelen\` klasörüne dosya olarak bırakır. Öneri kendiliğinden uygulanmaz; geliştirici onayınla karar verir.
- **Gizlilik notu:** Koç sohbetleri, Claude Code tarafından kullanıcı klasöründeki `~\.claude\projects` altında **düz metin** olarak saklanır. "Yeni sohbet" bu kayıtları silmez. İstersen o klasörü elle silebilirsin.

## 12. Beyin köprüsü (Koç eklentisi)

- İsteğe bağlı `beyin_yazma` izniyle, günlük özet `C:\Beyin\notes\ders-takip\YYYY-MM-DD.md` dosyasına yazılır. Klasör yolu Koç ayarlarından değiştirilebilir.
- Dosyada yalnız sayılar, ders adları ve hazır seçenek etiketleri olur. Yazdığın konu, not ve kapanış metinleri bu dosyaya girmez.
- Metinlerin de gitmesini istersen ayrıca `kisisel_notlar` iznini ve ayarını açman gerekir; o zaman ayrı bir `_kisisel.md` dosyasına yazılır.
- Beyin klasörü yoksa ya da Beyin kasası gibi görünmüyorsa (içinde `AGENTS.md` ya da `.obsidian` yoksa) hiçbir şey yazılmaz ve klasör oluşturulmaz.

## 13. Windows açılışı, tepsi ve X

- Uygulama **Windows açılışında kendiliğinden başlar** (varsayılan açık). Açılışta pencere açmadan tepsiye yerleşir.
- X'e basınca uygulama kapanmak yerine **tepsiye küçülür**; ilk seferde bir bilgi balonu çıkar. Oyun engelleyici de arka planda çalışmaya devam eder.
- Tamamen kapatmak için tepsi simgesinden ya da Dosya menüsünden **Çıkış**'ı seç.
- Kapatmak için: **Ayarlar > Başlangıç**. Bu bölüm de artık tek **Kaydet** düğmesiyle uygulanır.
- Windows açılış kaydını (Run değeri) uygulamanın kurulu olduğu klasör yazar (kurulumda `%LOCALAPPDATA%\Programs\Carbon`). `opus_surumler` altındaki yedek kopyalar yazmaz; yedekten açsan da bu geçerlidir. (Düzeltme: önceki sürüm notu yalnız "opus geliştirme" klasörünün yazdığını söylüyordu; kod klasör adına değil yedek klasöründe olmamaya bakar.)

## 13a. Haftam sayfası

Kenar çubuğunda yeni **Haftam** sayfası var. Son 7 mantıksal günü sade gösterir:

- günlük çalışma grafiği, ders payları, odak trendi, en verimli saat,
- seri, bloklar (birleşen kısa oturumlar), haftanın başarısı.
- **Gelecek hafta önerisi:** "Gelecek hafta en fazla günde X dk". Hesap: son 7 günün çalıştığın günlerinin medyanı × 1,1. Alt sınır çekirdek hedef, üst sınır etkin hedeflerin ortalaması. Onaylarsan o hafta için günlük hedefe üst sınır olur. Yalnız "uyarlanır" modda geçerlidir.
- Kişisel not metinleri bu sayfada görünmez.

## 13b. Ayarlar genişledi

Ayarlar'da artık şu bölümler var; tek **Kaydet** düğmesi hepsini önce doğrular, hata yoksa kaydeder. Tema etiketleri **Koyu** ve **Açık**.

- **Oturum:** niyet sor, oturum sonunda odak puanı sor, odak modu, mini pencere.
- **Gün:** gün başlangıcı (varsayılan 04:00), kapanış hatırlatması ve saati (varsayılan 23:30). Gün başlangıcını değiştirmek **hemen** geçerli olur; bugünün kayıtları başka güne kayabilir.
- **Hedef:** mod (uyarlanır / plan), çekirdek hedef, çarpan, borç üst sınırı, borç devri. Çekirdek, günlük hedeften büyük olamaz. Çarpan değişikliği **yarın** etkili olur.
- **Mola ve aşım:** günlük ihtiyaç molası hakkı, uygulama kapalıyken sayılacak aşım üst sınırı.
- **Kamera:** mola aşımında kişi görününce otomatik çalışmaya dönme (varsayılan kapalı).
- **Yatış hatırlatması:** 20:00–03:59 arası bir saat seçersin. Hatırlatma penceresi yatış saatinden gün başlangıcına kadardır. Pencere 8 saatten uzunsa ya da boşsa hatırlatma kapalı kalır. Oturum başına bir kez bilgi balonu çıkar.
- **Sınav tarihi:** doluysa hedef şeridinde "TYT'ye X gün" yazar. Sınav adı sabittir (TYT). Boşsa geri sayım görünmez.

## 14. Küçük eklemeler

- Arayüz ayarları (seviye seçimi vb.) artık bu sürüme özel (`DersTakipOpus`). Eski sürümün ayarları ilk açılışta yalnız okunup kopyalanır.
- `araclar\yedekle.py` ile tek komutta yedek alınır.

## 15. Bilinen sınırlar ve ilk kullanımda denenmesi gerekenler

Bilinen sınırlar:

- Uygulama kapanınca mola iadesi ve aşım cezası, açılışta hesaplanıp yazılır. Kapalı kalınan süre en fazla 15 dk aşım sayılır.
- Program sayfası saat dilimini +03:00 sabit kabul eder.
- Eklentiyi açmak için uygulamanın yeniden açılması gerekir.
- Oyun engelleyici yalnız listedeki program adlarına bakar. Listede olmayan oyunu kapatmaz.
- Kapatılamayan (erişimi reddeden) bir program için aynı gün bir kez bilgi verilir, sonra tekrar uyarılmaz.
- Koç'un yanıtı Claude Code'a bağlıdır; giriş yoksa ya da 90 sn içinde cevap gelmezse hata mesajı gösterir.

İlk kullanımda dene:

1. Uygulamayı aç, bir ders seç, **Başla**'ya bas. Niyet penceresi açılıyor mu?
2. Oturum sürerken uygulamayı kapat, tekrar aç. Sayaç kaldığı yerden devam ediyor mu?
3. Kısa bir oturumu (1 dk'dan az) durdur. "Yanlışlıkla mı başladı?" soruluyor mu?
4. X'e bas. Uygulama tepsiye küçülüyor mu? Tepsi simgesinden tekrar aç.
5. Oyun engelleyiciyi **Yüksek seviyede** açmadan önce listeyi kontrol et. Bir oyun başlatıcısı açıp uyarının geldiğini gör ve gerekirse acil izni dene.
6. Koç'u açmadan önce bir terminalde `claude` yazıp giriş yaptığından emin ol.
7. 23:30'dan sonra (o gün çalıştıysan) kapanış kartı açılıyor mu?

Windows'ta gerçek açılış, tepsi, kayıt defteri ve oyun kapatma davranışları otomatik testlerde sahte nesnelerle denendi; gerçek makinede elle denemen önerilir.

---

## Teknik ayrıntılar

- **Testler:** `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest -q -p no:cacheprovider` → **821 geçti, 2 atlandı** (~75 sn). `pytest.ini` içinde `yavas` işareti var (gerçek süreç/saat bekleyen testler); hızlı koşu için `-m "not yavas"` eklenebilir.
- **Veritabanı:** yalnız ekleme yapıldı (`CREATE TABLE IF NOT EXISTS`, `database/ekler/`). Yeni tablolar: `hedef_gecmisi`, `seri_kaydi`, `oturum_meta`, `gun_ozeti`, `oturum_notu`, `aktif_durum`, `hafta_ozeti` ve oyun engelleyicinin `ek_oyun_engelleyici_oyun_engel_kaydi` tablosu. Eski tablo ve kolonlara dokunulmadı.
- **Çekirdek:** `core/oturum_makinesi.py` (arayüzsüz durum makinesi), `core/olay_yolu.py` (hata yalıtımlı olay yolu), `core/durum_api.py` (eklentiler için salt okunur durum özeti), `core/kilit_saglayicilari.py`, `core/eklenti_yukleyici.py`, `core/gun.py` (mantıksal gün), `core/otomatik_baslatma.py`.
- **Servisler:** `hedef_servisi.py`, `kapanis_servisi.py`, `denge_servisi.py`, `mola_asim_servisi.py`, `kamera_koprusu.py`, `oturum_meta_servisi.py`.
- **Otomatik başlatma:** `HKCU\Software\Microsoft\Windows\CurrentVersion\Run\DersTakipOpus`; yönetici yetkisi gerekmez. Değer `pythonw.exe` ile `baslat_sessiz.pyw --arka-plan` komutunu çalıştırır. Açılışta ayar ile kayıt defteri eşitlenir; başka klasörü gösteren eski değer bu sürümle değiştirilir.
- **Yeni ayar varsayılanları** (`settings/manager.py`): `work.debt_max_minutes` 60, `break.kapali_asim_ust_sinir_dk` 15, `hedef.mod` uyarlanir, `hedef.cekirdek_dk` 30, `hedef.carpan` 1.1, `oturum.niyet_sor` açık, `oturum.sonu_sor` açık, `general.odak_modu` açık, `general.mini_pencere` kapalı, `kapanis.saat` 23:30, `kapanis.hatirlat` açık, `camera.asim_otomatik_donus` kapalı.
- **Eklenti geliştirme:** [docs/EKLENTI_REHBERI.md](docs/EKLENTI_REHBERI.md).

---

## Önceki sürüm: "çinlisayaç - gelistirme" (1 Aralık 2026)

Bu sürümün çıkış noktası. Kısaca:

- **Temizlik:** yüzlerce tek seferlik yama ve `.bak` dosyası, tekrar eden model dosyaları (~169 MB) ve bozuk `.venv` kaldırıldı. Kamera modelleri `takipkamera\` klasöründen okunur hâle geldi, `pytest.ini` eklendi.
- **Hata düzeltmeleri:** mola erken bitirilince yalnız kullanılan süre sayılıyor ve kalan süre iade ediliyor; moladan sonra "Mola Kullan" düğmesi kilitli kalmıyor; ihtiyaç ve normal mola birbirini engelliyor; veritabanı şeması gerçek veritabanıyla uyumlu; testlerin kapanışta çökmesi giderildi.
- **Program seviyeleri:** Düşük, Orta, Yüksek (Yüksek'te her dersin hedefi %20 fazlasıyla bitmeden mola kilitli).
- **Mola aşım cezası:** mola dolunca çalışma kendiliğinden başlamaz; Devam ya da Durdur'a basınca aşılan süre kadar tek ceza kesilir.
- **İhtiyaç molası:** günde 2 hak, 5 dk, gün başlangıcında yenilenir.
- **Borç devri:** hedefin tutmadığı günün eksiği ertesi güne borç olarak taşınır (o sürümde üst sınır 240 dk, en fazla 7 gün geriye bakış).
- **Gün sınırı:** program, kilit ve borç için 04:00. (İstatistik ve takvim hâlâ takvim gününü kullanıyordu; bu sürümde düzeltildi.)
- Bu sürümde değişenler: borç üst sınırı 60 dk, kilit ve borç gerçekçi hedefe bağlı, uygulama kapalıyken aşım üst sınırı 15 dk, arayüz ayarları ayrı depoda.

