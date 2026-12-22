# Eşitleme kripto v2: tasarım ve tehdit modeli

Biçimlerin kendisi [sozlesme-esitleme.md](sozlesme-esitleme.md)'dedir; bu belge **neden böyle** olduğunu, neyi koruyup
neyi korumadığını anlatır. Kod: `eklentiler/telefon_esitleme/kripto.py`, `kimlik.py`, `denetleyici.py`; telefon
`ag/KriptoV2.kt`, `Eslestirici.kt`, `MuhurluTasima.kt`.

## Tehdit modeli

Varlık: ders saatleri, haftalık program, site engeli listesi ve durumu, dürtü özeti; ayrıca PC'de engeli kapatma, oturum
ekleme, program değiştirme yetkisi. Saldırgan: **aynı Wi-Fi'daki** bir cihaz (ev misafiri, ele geçirilmiş IoT, ARP
sahteciliği yapabilen biri). Bu saldırgan paketleri görür, düşürür, sahte UDP/TCP gönderir; PC ekranındaki 20 karakterlik
kodu 5 dk içinde görmüş olabilir. Kapsam dışı: PC'de aynı Windows kullanıcısıyla kod çalıştırabilen süreç (DPAPI'li
anahtarı ve `derslik.db`'yi zaten okur), telefonun ele geçirilmesi (Keystore + yerel veri açık).

## İlkeller

- **P-384 ECDH + MODP-3072** (RFC 3526 grup 15) birlikte: biri kırılsa öteki tutar ("çift sigorta"). Kuantum sonrası
  (PQ) bir yapı DEĞİLDİR. Gelen nokta eğri denklemiyle, DH değeri alt grup denetimiyle (`A^q = 1`) doğrulanır (geçersiz
  eğri / küçük alt grup saldırıları).
- **HKDF-SHA384**, **AES-256-GCM** (96 bit rastgele nonce, 128 bit etiket), **HMAC-SHA384**. PC'de üretimde Windows CNG
  (ctypes, ek paket yok); Windows dışında ve testte `cryptography`. Windows CI iki arka ucu aynı girdiyle karşılaştırır.
- AAD her mesajı yöne ("istek"/"cevap"), metoda, yola (sorgu dahil), zamana ve isteğin nonce'una bağlar: cevap başka
  isteğe, başka uca, başka yöne taşınamaz; yön anahtarları ayrı (`K_t2p`, `K_p2t`) olduğundan yansıtma da işe yaramaz.
  Takım adı her AAD'de ve T'de: geri düşme (sürüm 1) yok.

## Eşleştirme: neden kod + DH + 6 hane + taahhüt

- 20 karakterlik kod (100 bit) yalnız eşleştirme mesajlarını imzalar; çevrimdışı kaba kuvvet anlamsız, 5 dk'lık ömürde
  çevrimiçi tahmin olasılığı ihmal edilebilir (IP kilidi ayrıca yavaşlatır). Kod `K_kok`'a doğrudan girmez: `K_kok` geçici
  DH sırlarından türer, kodu SONRADAN öğrenen eski trafiği çözemez.
- Kodu GÖREN biri (PC ekranı) imzalı mesaj üretebilir. Ona karşı 6 haneli doğrulama (SAS) vardır: telefonda görünen kod
  PC'ye yazılır; araya giren her iki tarafla ayrı anahtar kurduğu için iki taraftaki 6 hane ancak 10^-6 olasılıkla tutar.
- **Taahhüt neden şart**: taahhütsüz akışta telefon A'yı gönderip PC'nin B'sini bekliyordu. Aradaki saldırgan PC'ye kendi
  A'sını verip PC'nin 6 hanesini öğreniyor, sonra telefona vereceği B'yi (her denemede bir modüler çarpma) telefonun
  6 hanesi PC'ninkine eşit olana dek değiştiriyordu: ~10^6 deneme, saf Python'da 12 sn (2. tur incelemesi B1, PoC). Şimdi
  telefon önce yalnız `C = H(A || r)` gönderir ve PC'nin B'sini **sabitledikten sonra** A'yı açar. Saldırgan telefona
  B'yi telefonun A'sını görmeden seçmek zorunda; A açıldıktan sonra farklı B getirirse telefon eşleştirmeyi bırakır.
  PC tarafında da A sonradan değiştirilemez (C tutmaz → iptal). Her iki yönde 6 haneyi tutturma olasılığı 10^-6, PC'de
  tek deneme (yanlış 6 hane her şeyi iptal eder), aynı kodla ikinci cihaz her şeyi iptal eder.
- Tekrar dayanıklılığı: kaybolan cevap için aynı gövde (aynı C / aynı A) yeniden gönderilir; PC aynı cevabı yeniden
  imzalar. Telefon geçici anahtarları kodun ömrü kadar (5 dk) bellekte tutar; bu süre içinde aynı kodla yeniden deneme de
  aynı değerleri kullanır, böylece PC bunu ikinci cihaz saymaz.
- PC 6 haneyi göstermez (karşılaştır-onayla değil, telefondakini yaz): dikkatsiz kullanıcının "Onayla"ya basmasıyla
  saldırganın cihazı eşleşemez.

## Kesinleşme: neden iki aşama

Yeni anahtar iki tarafta aynı anda kalıcı olmalı; ağ ise bir cevabı her an düşürebilir. Telefon anahtarı yalnız PC'nin
mühürlü 2xx'ini ALINCA yazabilir; PC ise o 2xx'i gönderirken telefonun alıp almadığını bilemez. Bu yüzden:
PC ilk 2xx'ten önce yeni anahtarı kalıcı yapar ama eski eşleşmeyi silmez; telefon anahtarı yazınca **yoklama dışı** bir
istek yapar (yoklama yolu ayrıdır, bkz. sözleşme §4) ve PC ancak bunu görünce eski anahtarı bırakır. Telefon yeni
anahtarı hiç yazamadıysa eski anahtarla gelir; PC onu kabul eder ama yeni eşleşmeyi KENDİLİĞİNDEN geri almaz: 90 sn
sonra eski anahtar hâlâ geliyorsa kartta kullanıcıya sorar ("Önceki telefona dön" / "Öncekini kes"). Eskiden geri alma
otomatikti; teyidi ağda düşürebilen eski cihaz (ya da anahtarını taşıyan saldırgan; tehdit modelinde ARP sahteciliği var)
tek istekle yeni eşleşmeyi silebiliyordu (tur 3 B1). Eski ve yeni anahtar arada en çok 1 saat birlikte geçerlidir
(süresiz değil); telefon teyit gerekli bayrağını kalıcı tutar ve teyit ulaşana dek her eşitlemede yeniden gönderir.
Çalınmış bir cihazı çıkarmanın doğru yolu PC'de "Eşleştirmeyi kaldır"dır (iki anahtarı da hemen siler); eşli bir telefon
varken yeni kod üretilince kart bunu söyler.

## Adres bağlama

PC'nin IP'si değişince telefon UDP keşfiyle yeni adresi arar ve adayı mühürlü bir istekle doğrular. Eskiden gerçek PC'ye
aktaran (relay) bir cihaz da geçerli cevap döndürebildiği için kalıcı olarak "PC adresi" olarak benimsenebiliyordu
(içerik okunamasa da trafik onun üzerinden akar: seçici düşürme, zamanlama). Cevap AAD'sine PC'nin kendi `ip:port`u
eklenince aktarıcının adresinden gelen cevap doğrulanmaz. Eski telefonları bozmamak için bağlama istekle istenir
(`X-Opus-Adres: 1`); başlık doğrulanmadığından telefon "bu PC bağlıyor" bilgisini kalıcı tutar ve sonra bağsız cevabı
reddeder (sürüm düşürme kapanır). Sınır: güncellemeden önceki bir eşleşme, telefon bağlı bir cevabı ilk kez görene dek
korunmaz; ARP sahteciliğiyle PC'nin kendi IP'sini üstlenen saldırganı bağlama durdurmaz (içerik yine mühürlüdür).

## IP kilidi

IP başına 1 dk'da 20'den fazla hatalı istek 5 dk kilit getirir. Anahtarla doğrulanmış ama zamanı pencere dışındaki istek
ilk kez görülen nonce için şifresiz "saat" cevabı alır (saati kayık telefon nedeni görsün); aynı nonce'un tekrarı ve IP
başına dakikada 10'u aşan "saat" hata sayılır: yakalanmış isteği defalarca yeniden göndermek kilide sayılır ve anahtarın
hâlâ geçerli olup olmadığını istek başına en çok bir kez gösterir (tur 3 B2). Tablo (256 IP) doluyken ortak kovanın kilidi
tabloda olmayan IP'lere de uygulanır (B9). Kilitliyken eşleştirme HMAC'i hiç hesaplanmaz ve mühürlü
istekte yalnız eşli anahtar denenir (tek GCM): saldırgan kilitliyken sunucuya anahtar başına iş yaptıramaz, ama aynı IP'deki
eşli telefon çalışmayı sürdürür (TCP kaynak adresi yerel ağda bağlantı kurmadan taklit edilemez; kilit bilgi sızdırmasın
diye doğrulanmış isteği reddetmek gerekmez). Kod tahmininin asıl engeli 100 bitlik koddur; kilit yalnız yükü sınırlar.

## Keşif

Kod kapalıyken PC etiketsiz keşif isteğine cevap vermez: HTTP'de Server başlığı kaldırılmışken UDP'nin "Opus" cevabı
uygulamanın varlığını ağdaki herkese söylüyordu (tur 3 B8). Eşleşmiş telefon yeniden keşifte K_kok'tan türeyen anahtarla
HMAC'li, zamanlı ve tek kullanımlık bir istek gönderir; PC yalnız onu doğrularsa isteğe ve kendi IP + kapısına bağlı HMAC'li
cevap verir. (HTTP kapısı açık olduğundan kapı taraması dinleyen bir servisi yine görür; içerik ya da uygulama adı vermez.)
UDP keşif cevabı tek başına adres benimsetmez; kaynak IP yerel ağda taklit edilebilir. Kod açıkken PC cevaba kodla HMAC'lenmiş bir
etiket ekler (bu IP + kapı); telefon eşleştirme listesinde yalnız etiketi tutanları gösterir. Liste zaman aşımına dek
toplanır (64 IP) ve ancak süzgeçten sonra 8'e kesilir; önce gelen sahte cevaplar gerçek PC'yi dışarıda bırakamaz. Kalan
açık (hizmet engeli): 64'ten fazla sahte IP'den gerçek PC'den önce cevap gelirse liste dolar; elle IP girişi her zaman
mümkündür.

## İleri gizlilik (bilerek uygulanmadı)

Eşleştirme ileri gizlidir (geçici P-384 + MODP-3072). Eşleşmeden sonraki trafik ise `K_kok`'tan türeyen iki sabit yön
anahtarıyla mühürlenir: `K_kok`'u ele geçiren, aynı Wi-Fi'da önceden kaydettiği trafiği çözebilir ve cihazı taklit
edebilir (kullanıcı eşleştirmeyi kaldırana / yeniden eşleştirene dek). `K_kok`'a erişim yolları: PC'de aynı Windows
kullanıcısıyla çalışan süreç (DPAPI) ki bu saldırgan `derslik.db`'yi de düz okur; telefonda Keystore, pratikte cihazın
ele geçirilmesi. İleri gizlilik bu iki durumda yeni bir sır korumaz; yalnız "trafiği kaydedip anahtarı SONRA çalan" dar
senaryoyu kapatır. Neden eklenmedi: istek başına geçici ECDH ek bir tur (ya da cevapta taşınan durum) ister; anahtar
mandalı (her eşitlemede `K_kok' = HKDF(K_kok)`) iki tarafın aynı anda ilerlemesini gerektirir ve kaybolan bir cevap iki
tarafı kalıcı olarak ayırır (kesinleşmedeki sorunun aynısı, her istekte). Yapılacaksa: istek başına telefon geçici P-384
açık anahtarı + PC'nin her cevapta gönderdiği bir sonraki geçici anahtar, oturum anahtarı `HKDF(K_kok, ECDH || nonce'lar)`,
`K_kok` yalnız kimlik doğrulamada; ortak vektör `kripto_v2.json`'a, uçtan uca deneme gerçek cihazla.

## Üst veri

Yol ve metot düz HTTP satırındadır (ağ dinleyicisi hangi ucun çağrıldığını görür). Gövde boyları 512 baytlık kovalara
doldurulur (engelin açık olup olmadığı, kaç oturum gönderildiği boydan anlaşılmasın). Tek sabit yol + mühür içinde gerçek
yol da bir protokol değişikliğidir; aynı nedenle (iki dil, cihazda deneme) yapılmadı.
