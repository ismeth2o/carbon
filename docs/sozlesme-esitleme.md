# PC ↔ telefon eşitleme sözleşmesi (protokol v2)

Bu belge, PC eklentisi (`eklentiler/telefon_esitleme/`) ile telefon uygulaması (`telefon/app/src/main/kotlin/com/opus/sayac/ag/`)
arasındaki ağ protokolünün **tek yazılı tanımıdır**. İki dilde birebir aynı olması gereken her şey (bayt biçimleri, AAD
alanları, durum makinesi, hata kodları) buradadır; ortak test vektörleri `tests/vektorler/kripto_v2.json` (telefondaki kopyası
`telefon/app/src/test/resources/vektorler/kripto_v2.json`, iki kopyanın aynılığı testle denetlenir). Tasarım gerekçeleri ve
tehdit modeli: [kripto-v2-tasarim.md](kripto-v2-tasarim.md). Uç noktaların gövde alanlarının ayrıntısı:
`eklentiler/telefon_esitleme/servis.py` modül notu.

| Konu | PC | Telefon |
|---|---|---|
| Kripto temelleri | `kripto.py` | `KriptoV2.kt` |
| Kod, eşleştirme, AAD, mühür, doğrulayıcı | `kimlik.py` (doğrulayıcı) ve `kimlik_*.py` | `KriptoV2.kt`, `Protokol.kt` |
| Eşleştirme durum makinesi, kesinleşme | `denetleyici.py` (`Evre`, `_gecis`) ve `denetleyici_*.py` | `Eslestirici.kt`, `EslestirmeAkisi.kt`, `EslesmeKaydiOnbellegi.kt` |
| HTTP sunucu / istemci, keşif | `ag.py` (sabitler, sunucu, keşif), `ag_baglanti.py` (bağlantı/yuva), `ag_isleyici.py` (tek istek) | `Tasima.kt`, `MuhurluTasima.kt`, `AdresYenidenBulucu.kt` |
| Uç noktalar | `servis.py`, `engel_olaylari.py`, `takvim_acil.py` | `WifiEsitleme.kt`, `Protokol.kt` |

## 1. Taşıma

- Yalnız ev ağı: PC sunucusu yerel özel IPv4'üne bağlanır (0.0.0.0 değil), Windows ağ profili "Özel" değilse açılmaz.
  Kaynak IP özel ağda ve PC'nin alt ağında değilse bağlantı işlenmeden kapanır. Telefon yalnız RFC 1918 ve 169.254/16
  adreslerine bağlanır, ad çözümlemez, vekil kullanmaz, yönlendirme izlemez.
- HTTP/1.0 cevap, istek başına bir bağlantı (`Connection: close`). Kapı 47815 (doluysa 47816-47820).
- İstek gövdesi en çok 64 KiB (`Content-Length` 1-6 ASCII rakam; `Transfer-Encoding` reddedilir). Cevap gövdesi: telefon
  en çok 64 KiB + 28 bayt okur; PC 64 KiB'ı aşan düz cevabı göndermez, yerine mühürlü `500 {"hata":"cevap_buyuk"}` verir
  (bkz. §6). Telefon okuma sınırını aşan cevabı "ulaşılamıyor" saymaz.
- PC aynı anda en çok 8 bağlantı işler (IP başına 2); başlığını 1 sn'de bitirmeyen bağlantı, yuvalar doluyken kesilebilir;
  eşli telefonun son IP'si için bir yuva ayrılmıştır. Eşleştirme kodu ekrandayken eşleştirme için bir yuva daha vardır.
  Yuva, cevap yazılmaya başlamadan geri verilir.

## 2. Kod ve anahtarlar

- **Kod**: 20 karakter, alfabe `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (100 bit), PC kartında `ABCD-EFGH-...` gösterilir,
  5 dk geçerli. Girdi tire/boşluk atılıp büyük harfe çevrilerek normallenir.
- `kod_anahtari = HKDF-SHA384(ikm = normal kod (ASCII), salt = "opus-v2-kod", info = "", L = 48)`. YALNIZ
  `/v2/eslestir` istek ve cevaplarını HMAC ile imzalar.
- `lp(x)` = 4 bayt big-endian uzunluk + x (metin UTF-8).
- `takım = "p384+modp3072"`, `sürüm = 2`.
- Eşleşmeden sonra iki taraf yalnız `K_kok`'u (48 bayt) saklar. `K_t2p = HKDF-Expand(K_kok, "opus-v2 tel->pc", 32)`,
  `K_p2t = HKDF-Expand(K_kok, "opus-v2 pc->tel", 32)`.

## 3. Eşleştirme (iki adımlı, taahhüt-açma)

Telefon geçici bir P-384 çifti (`A_ec`, 97 bayt SEC1 sıkıştırılmamış) ve MODP-3072 (RFC 3526 grup 15, g = 2) çifti
(`A_dh`) ile 32 baytlık rastgele `r` üretir. PC her eşleştirme için geçici `B_ec`, `B_dh` üretir.

```
C = SHA-384("opus-v2-taahhut" || takım || lp(cihaz_adi) || A_ec || A_dh(384 bayt, big-endian) || r)
T = SHA-384("opus-v2-eslestir" || takım || lp(cihaz_adi) || A_ec || A_dh(384) || B_ec || B_dh(384))
PRK = HKDF-Extract(salt = kod_anahtari, ikm = ss_ec(48) || ss_dh(384))
K_kok = HKDF-Expand(PRK, "opus-v2 kok" || T, 48)
6 hane = (big-endian uint32(HKDF-Expand(PRK, "opus-v2 sas" || T, 4))) mod 10^6, "012345" biçiminde
```

`ss_ec`: ECDH x koordinatı (48 bayt big-endian). `ss_dh`: `B_dh^x mod p` (384 bayt). Gelen her nokta eğri denklemiyle
(`0 <= x, y < p`, `y² = x³ - 3x + b`) ve her DH değeri `2 <= A <= p-2`, `A^q = 1` ile denetlenir. `cihaz_adi`: 1-40
yazdırılabilir karakter, başta/sonda boşluk yok (Python `isprintable`/`strip` anlamında; telefon `cihazAdiTemizle`).

**İstekler** (`POST /v2/eslestir`, düz JSON, `X-Opus-Imza` imzalı; bkz. §5):

| Adım | Gövde (alanlar tam olarak bunlar, bu sırada) | 200 cevabı |
|---|---|---|
| 1. taahhüt | `{"surum":2,"takim":…,"adim":"taahhut","cihaz_adi":…,"C":96 hex}` | `{"surum":2,"takim":…,"B_ec":194 hex,"B_dh":768 hex}` |
| 2. açma | `{"surum":2,"takim":…,"adim":"ac","cihaz_adi":…,"A_ec":194 hex,"A_dh":768 hex,"r":64 hex}` | `{"surum":2,"takim":…,"tamam":true}` |

Hex her zaman küçük harf. Telefon B'yi ilk doğrulanan 1. adım cevabından **sabitler**; A'yı ancak bundan sonra açar.
Sonraki bir 1. adım cevabında farklı B gelirse eşleştirmeyi bırakır (taslağı siler, kod göstermez). Kayıp cevap telafisi:
aynı adım aynı gövdeyle (yeni zaman/nonce/imza) bir kez daha gönderilir; kullanıcı aynı kodla yeniden denerse de aynı
geçici anahtarlar (ve sabitlenmiş B) kullanılır (en çok 5 dk).

**PC durum makinesi** (`denetleyici.py`):

```
kod (bekleyen, 5 dk) --1. adım--> taahhüt (ad, C, gizli B) --2. adım, C tuttu--> aday (K_kok, 6 hane; 5 dk)
aday --kullanıcı telefondaki 6 haneyi yazar, tuttu--> kesinleşme bekleniyor (§4)
```

- Aynı `(cihaz_adi, C)` ile 1. adım tekrarı → aynı B; aynı `(cihaz_adi, A_ec, A_dh, r)` ile 2. adım tekrarı → aynı cevap.
- Süren eşleştirmeye başka her istek (başka C, başka açma, geçersiz açma, eski biçim) → her şey iptal, imzalı
  `409 {"hata":"iptal"}`, kartta "iki cihaz" uyarısı.
- 2. adımda C tutmazsa → iptal, `409 {"hata":"iptal"}`, kartta taahhüt uyarısı.
- Eşleştirme sürmüyorken: bozuk/eksik/fazla alanlı gövde → `400 {"hata":"gecersiz_eslestirme"}` (kod geçerli kalır);
  1. adımsız açma → `400 {"hata":"sira"}`; tek adımlı eski telefon gövdesi (`surum,takim,cihaz_adi,A_ec,A_dh`) →
  `400 {"hata":"surum_eski"}` + kartta "telefonu güncelle" (kod geçerli kalır). Eşli anahtarla mühürlenmiş
  `/v2/eslestir` → `409 {"hata":"zaten_esli"}` (savunma amaçlı; telefon eşleştirmeyi hiçbir zaman eşli anahtarla mühürlemez,
  bu yol gerçek akışta oluşmaz).
- Eşli bir telefon varken PC'de yeni kod üretilince kartta "Yeni telefonu onaylayınca önceki telefonun erişimi hemen kapanır"
  uyarısı çıkar (onaylayınca eski telefonun erişimi hemen kapanır, §4).
- PC 6 haneyi göstermez; kullanıcı telefondakini yazar. Yanlış 6 hane tek denemede her şeyi iptal eder.
- Telefon tarafında: imzalı 400 `gecersiz_eslestirme` 1. adıma gelirse PC eski sürümdür (`SURUM_UYUMSUZ`); `sira` ve
  `iptal` → `IPTAL`; `zaten_esli` → `ZATEN_ESLI`; diğer imzalı redler `REDDEDILDI`; şifresiz 401 → `KOD_GECERSIZ`,
  şifresiz 429 → `REDDEDILDI`; şifresiz `saat` cevabı aynı adımda iki kez gelirse `SAAT_FARKI`.

## 4. Onay yoklaması ve kesinleşme

Telefon 2. adımdan sonra 6 haneyi gösterir ve aday `K_kok` ile mühürlü `GET /v2/durum?eslesme=1` (**onay yoklaması**)
gönderir (2 sn arayla, en çok 305 sn). PC onaydan önce `403 {"hata":"onay_bekliyor"}` (mühürlü) verir. Yoklama cevabı
`GET /v2/durum` ile aynıdır.

PC'de durum tek bir evre alanıdır (`denetleyici.Evre`: YOK, KESINLESME, TEYIT, KARAR); geçişler yalnız izinli geçiş
tablosuyla (`IZINLI_GECISLER`) olur.

```
Onayla: yeni = ESLI (bellekte), eski = ONCEKI (ERİŞİMSİZ, yalnız tanınır: her isteği 401); diske yazılmaz  [KESINLESME]
  ├─ 90 sn içinde yeni anahtarla hiç istek yok → geri al (eski eşleşme aynen; kartta "tamamlanmadı")       → YOK
  └─ yeni anahtarla ilk 2xx (cevap yazılmadan ÖNCE) → KESİNLEŞME:                                        → TEYIT
        yeni anahtar diske; eski eşleşme "onceki_eslesme" olarak diske; ONCEKI erişimsiz ve süresiz (teyit bekleniyor)
        ├─ yeni anahtarla yoklama DIŞI ilk 2xx → TEYİT: onceki_eslesme silinir, eski anahtar unutulur       → YOK
        └─ kesinleşmeden ≥ 90 sn sonra ESKİ anahtarla doğrulanan istek → yine 401; kartta soru (süresiz bekler):  → KARAR
              "Öncekini kes" (eski unutulur) / "Önceki telefona dön" (eski eşleşme ESLI, yeni silinir)       → YOK
İlk eşleşmede (eski yok) de teyit beklenir: 90 + 30 sn içinde gelmezse kartta uyarı (eşleşme silinmez).
DPAPI yeni anahtarı saramazsa diskteki eski kayda dokunulmaz (yeni eşleşme yalnız bu oturumda geçerli).
```

Telefon yoklamanın 2xx'ini alınca anahtarı kasaya yazar (kullanıcı bu arada Vazgeç'e basmış olsa da; gönderilmiş yoklama
iptal edilmez) ve kayıtta kalıcı **teyit gerekli** bayrağını tutar; sonra yoklama dışı `GET /v2/durum` (**teyit**)
gönderir (en çok 3 deneme). Teyit PC'ye ulaşmazsa bayrak kalır ve telefon her eşitlemede ilk iş olarak teyidi yeniden
gönderir; yeni anahtarla doğrulanmış herhangi bir cevap bayrağı siler. 2xx yolda kaybolur, kullanıcı vazgeçer, süreç
ölür ya da kasa yazılamazsa telefon kasadaki eski anahtarla devam eder; PC bu anahtarla gelen hiçbir isteği işlemez ama
tanır ve geri dönüşü kullanıcıya bırakır. Eski anahtar kendiliğinden yeni eşleşmeyi silemez: teyidi ağda düşüren eski cihaz (ya da
anahtarını taşıyan saldırgan) yeni telefonu düşüremez. Onay yoklamasında şifresiz (doğrulanamayan)
400/401/413, büyük gövde ve şifresiz `saat` cevabı art arda 15 kez gelirse akış biter; mühürlü (doğrulanmış) red hemen.

## 5. İstek ve cevap biçimi

Başlıklar: `X-Opus-Zaman` (epoch saniye, 1-12 rakam), `X-Opus-Nonce` (32 küçük hex, 16 rastgele bayt),
`X-Opus-Imza` (yalnız eşleştirme; 96 küçük hex), `X-Opus-Muhur` (yalnız GET; 56 küçük hex), `X-Opus-Adres` (§6).

```
istek AAD = lp("opus-v2") || lp(takım) || lp("istek") || lp(METOT) || lp(YOL) || lp(zaman) || lp(nonce)
cevap AAD = lp("opus-v2") || lp(takım) || lp("cevap") || lp(METOT) || lp(YOL) || lp(durum kodu) || lp(cevap zamanı)
            || lp(İSTEĞİN nonce'u) [|| lp("ip:port")  yalnız adres bağlamada, §6]
mühür     = gcm_nonce(12, her mesajda rastgele) || AES-256-GCM(şifreli || etiket 16)
eşleştirme imzası = hex(HMAC-SHA384(kod_anahtari, AAD || lp(SHA-384(gövde))))
```

YOL sorgu dizgisi dahil istek satırındaki yoldur. Eşli istek: POST gövdesi = `mühür(K_t2p, JSON)`; GET'te gövde yok,
`X-Opus-Muhur` = boş metnin mühürü. Cevap: aynı `X-Opus-Zaman`/`X-Opus-Nonce` (isteğin nonce'u) başlıklarıyla
`mühür(K_p2t, JSON)`; eşleştirme cevabı düz JSON + `X-Opus-Imza`. Mühürlü JSON (istek ve cevap) sonuna ASCII boşluk
eklenerek 512 baytın katına doldurulur (`/v2/gecmis` zlib gövdesi ve boş gövde hariç); JSON okuyucular sondaki boşluğu
yok sayar.

**Doğrulama (PC)**: zaman ±60 sn; nonce 5 dk içinde tek kullanımlık (yalnız doğrulanan istek kaydedilir; en çok 5000);
PC açılışı aşağıda ("Açılış penceresi"). Anahtar sırası: ESLI, ADAY, ONCEKI (mühür), BEKLEYEN (imza).
IP başına 1 dk'da 20'den fazla hata → 5 dk kilit; kilitliyken eşleştirme HMAC'i hiç denenmez ve mühürlü istekte yalnız
eşli anahtar denenir (eşli telefon çalışmayı sürdürür), hatalı istek 429. Hata tablosu (256 IP) doluyken tabloda olmayan
IP'ler ortak kovaya sayılır ve kilidi de ortak kovadan okunur; yalnız ortak kova kilitliyken eşleştirme HMAC'i ve aday
anahtar yine denenir (yabancı hatalar yeni eşleştirmeyi engellemesin). Anahtarla doğrulanmış ama zamanı pencere dışında istek
(aşağıda `saat`): aynı nonce ikinci kez gelirse (kabul edilmiş isteğin bayat tekrarı dahil) ya da IP başına 1 dk'da 10'dan
fazlaysa `saat` cevabı verilmez, hata sayılır (boş 401, kilide dahil).

**Cevap kodları**: doğrulanamayan istek `401` boş gövde (şifresiz), kilitli `429` boş; bozuk istek `400`/`413` boş. Anahtarla
doğrulanan ama zamanı pencere dışında istek: `401` + şifresiz `{"hata":"saat","pc_zaman":epoch}` (yalnız teşhis; telefon
bununla kimlik kararı vermez, eşleştirmede tek başına akışı bitirmez). Aday anahtarla her istek mühürlü `403
{"hata":"onay_bekliyor"}`. Ana iş parçacığı 5 sn'de cevap vermezse mühürlü `503 {"hata":"mesgul"}`. Telefon boş gövdeli
400/401/413/429'u doğrulanamaz sayar, durumu değiştirmez.

**Açılış penceresi (PC)**: nonce defteri bellektedir; temiz kapanışta son 120 sn'nin nonce'ları ayara yazılır, açılışta
bir kez okunup silinir. Defter yoksa ya da bozuksa (çökme, elektrik kesintisi) diskten yüklenen anahtarla gelen ve zamanı
`açılış + 60 sn`'den önce olan istek işlenmez: mühürlü `503 {"hata":"mesgul"}` (telefon biraz sonra yeni istekle dener).
Aynı nonce ikinci kez gelirse ya da 1 dk'da 10'dan fazlaysa `saat`'teki gibi boş 401.

**Aynı isteğin tekrarı**: PC kabul ettiği her eşli POST'un cevabını isteğin nonce'u altında 120 sn saklar (en çok 64 kayıt,
1 MiB). Telefon idempotent olmayan yazmada cevap alamazsa (ulaşılamadı ya da mühür açılmadı) AYNI isteği (aynı zaman, nonce,
gövde baytları) bir kez daha gönderir. PC metot, yol, zaman ve gövdesi birebir aynı olan tekrarda işlemi YAPMAZ, saklanan
cevabı yeni cevap zamanıyla yeniden mühürler; ilk istek sürüyorsa sonucunu bekler. Gövdesi farklı tekrar yeniden oynatmadır
(401). Bunu bilmeyen eski PC tekrara boş 401 verir; telefon o zaman ilk hatayı gösterir.

**Doğrulama (telefon)**: cevap zamanı ±60 sn, `X-Opus-Nonce` isteğinkiyle aynı, mühür açılmalı; açılmazsa cevap kullanılmaz
(`IMZA_GECERSIZ`). Doğrulanmış cevabın zamanından PC saat farkı ölçülür (±60 ile sınırlı).

## 6. Adres bağlama

Telefon her mühürlü isteğe `X-Opus-Adres: 1` ekler. Bu başlık varsa PC cevap AAD'sinin sonuna dinlediği `"ip:port"`u
(sunucu soketinin adresi) ekler; başlık yoksa (eski telefon) eklemez. Telefon önce bağlandığı adresle doğrular. Kayıtta
`adresBagli` false ise (eski PC ya da eski eşleşme) bağsız AAD'yi de dener; bağlı cevap bir kez doğrulanınca `adresBagli`
kalıcı olarak true olur ve bundan sonra bağsız cevap reddedilir (başlığı silerek sürüm düşürme işe yaramaz). İki adımlı
eşleştirmeyle kurulan eşleşme baştan `adresBagli = true`'dur. Sonuç: PC'nin IP'si değişince yapılan yeniden keşifte gerçek
PC'ye aktaran başka bir cihaz (aktarıcı) geçerli cevap üretemez ve adres olarak benimsenmez.

## 7. Keşif (UDP)

Telefon `OPUS?v2`'yi 47815'e yayınlar (255.255.255.255 + Wi-Fi alt ağ yayını). PC (kaynak izinliyse, IP başına 2/sn hız
sınırıyla) YALNIZ eşleştirme kodu açıkken `OPUS!v2 <port> <etiket>` döner; kod kapalıyken etiketsiz isteğe hiç cevap
vermez (ağdaki cihazlar uygulamanın varlığını UDP'den öğrenemez):

```
etiket = ilk 32 hex(HMAC-SHA384(kod_anahtari, "opus-v2 kesif" || lp(ip) || lp(port ondalık metni)))
```

Eşleşmiş telefonun yeniden keşfi HMAC'li istekle yapılır (PC yalnız doğrulayabildiği isteğe cevap verir; doğrulama hata
sayılmaz, UDP kaynağı taklit edilebilir):

```
K_kesif = HKDF-Expand-SHA384(K_kok, "opus-v2 kesif-esli", 32)
istek   = "OPUS?v2 <zaman> <nonce 32 hex> <ilk 32 hex(HMAC-SHA384(K_kesif, "opus-v2 kesif-istek" || lp(zaman) || lp(nonce)))>"
          (zaman ±60 sn, nonce tek kullanımlık; ESLI ya da ONCEKI anahtarla)
cevap   = "OPUS!v2 <port> <ilk 32 hex(HMAC-SHA384(K_kesif, "opus-v2 kesif-cevap" || lp(nonce) || lp(ip) || lp(port)))>"
```

Eski PC'lerle uyum için telefon yeniden keşifte etiketsiz isteği de gönderir (eski PC `Opus` döner); etiketi doğrulanan
adaylar önce gelir.

Telefon zaman aşımına dek IP başına ilk cevabı (en çok 64 IP) toplar, kendi arayüz adreslerinden gelenleri atar; eşleştirme
listesinde etiketi doğrulananlar (yoksa hepsi) gelir ve liste ancak süzgeçten sonra 8'e kesilir. Keşif cevabı tek başına
güvenilmez: adres yeniden bulmada aday yalnız eşleşme anahtarıyla mühürlü (ve §6'ya göre adrese bağlı) `GET /v2/durum`
cevabı verirse benimsenir (60 sn'de en çok bir keşif, adaylara toplam 20 sn).

## 8. Uç noktalar

Hepsi mühürlü; yalnız eşli (ESLI) anahtar; ONCEKI her uçta `401` alır (§4). Gövde alanları `servis.py` modül notunda.

| Uç | Not |
|---|---|
| `GET /v2/durum` | PC adı, saat, süren ders, bugün, dersler, mola bakiyesi, seri/mola/koç/mola kuralı (isteğe bağlı) |
| `GET /v2/durum?eslesme=1` | onay yoklaması (§4); cevap `/v2/durum` ile aynı |
| `GET /v2/engel` | site engeli özeti + `{etkin, neden, bitis}`; engel eklentisi yoksa mühürlü 503 |
| `POST /v2/oturumlar` | en çok 50 oturum / 500 aralık; uuid ile idempotent; `{alinan, reddedilen:[{uuid, neden}]}`. Zamanlar telefon saatiyle gelir; PC, isteğin doğrulanmış `X-Opus-Zaman`'ından ölçtüğü fark 2 sn'yi aşarsa hepsini PC saatine kaydırır (engel olaylarını telefon kendisi çevirir). Aynı ders + ±3 sn baş/son "tekrar" |
| `POST /v2/elle-engel` | `{islem: baslat, sure_dk}` / `{islem: durdur}` |
| `POST /v2/dersler` | telefonda eklenen ders; adla idempotent |
| `GET /v2/gecmis?bas=&adet=` | §9 |
| `GET/POST /v2/program` | haftalık program; yazma `program_yazma` izniyle |
| `GET/POST /v2/takvim-engel`, `POST /v2/takvim/acil` (eşdeğer `/v2/takvim-engel/acil`) | saatli engel, günlük acil hak |
| `POST /v2/durtuler` | haftalık dürtü özeti |
| `POST /v2/engel-olaylari` | telefondaki engel kırılmaları; kimlikle idempotent (PC en yeni 1000 kaydı tutar) |

Bilinmeyen yol mühürlü `404 {"hata":"bulunamadi"}`, yanlış metot `405`. Eski PC'de olmayan uçlar 404 verir; telefon bunu
"PC eski" sayar ve sıradaki veriyi bekletir.

## 9. `/v2/gecmis`

`GET /v2/gecmis?bas=YYYY-MM-DD&adet=N` (ikisi de isteğe bağlı, her biri en çok bir kez; `adet` 1-120). Cevap gövdesi
JSON değil, mühür içinde `zlib(UTF-8 JSON)`'dur (en çok 60 KiB; sığmazsa gün sayısı azaltılır ve `sonraki` ona göre
verilir; telefon açılmış hâli en çok 4 MiB kabul eder):

```
{"surum":1, "uretim":epoch, "gun_baslangic_saati":h, "gunluk_hedef_sn":n|null, "dersler":[{id, ad, renk, arsiv}],
 "gunler":[{"g":"YYYY-MM-DD", "d":{"<ders_id>":sn}, "s":[24 dk], "k":[blok sn], "t":telefondan gelen sn,
            "sd":{"<ders_id>":[24 dk]} (isteğe bağlı)}], "sonraki":"YYYY-MM-DD"|null}
```

Telefon `sonraki` null olana dek (en çok 400 sayfa) çeker; ilerlemeyen sayfada durur.

## 10. Sürüm uyumu

- Eski telefon (tek adımlı eşleştirme) + yeni PC: eşleşemez; PC kartı "telefonu güncelle" der, telefon imzalı reddi
  `REDDEDILDI` olarak gösterir. Daha önce eşleşmiş eski telefon çalışmayı sürdürür (adres başlığı göndermez, bağsız cevap
  alır).
- Yeni telefon + eski PC: eşleşemez (`SURUM_UYUMSUZ`: "bilgisayardaki uygulamayı güncelle"); daha önce eşleşmiş telefon
  çalışmayı sürdürür (eski PC adres bağlamaz; kayıt `adresBagli=false` kalır).
- Takım ve AAD önekleri değişmedi; `K_kok` ve yön anahtarları eski eşleşmelerle aynı formülle türer.
