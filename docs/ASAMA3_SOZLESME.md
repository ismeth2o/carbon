# Aşama 3 ortak sözleşmesi (12 Aralık 2026)

Dal `asama-3-fikirler` = `asama-2-telefon` + `guvenlik-7-taramasi`. main ve asama-2-telefon DEĞİŞMEZ.
Prototip (kaynak): `opus-prototip/index.html` (proje klasöründe), fikir hakemi raporu: Baş ajan B.

Kullanıcı kararı (12 Ara 08:38): **seviyeyi "Düşük"e almak, günlük hedef ve mola hakkı ANINDA değişir**,
ertesi güne bağlanmaz. `core/ayar_gevsetme.py` bağlanmaz. Fikir 2'deki "gevşetme yarın geçerli" yalnız **engel
saatleri** (saatli engel pencerelerini kısaltma/silme; zaten ertesi gece yarısı geçerli) için görünür kılınır;
"günde 1 acil hak" da yalnız saatli engel için.

## Altı fikir ve sahipler

| # | Fikir | Telefon işi | PC işi |
|---|---|---|---|
| 1 | Dürtü kartı | A1 | — |
| 2 | Gevşetme yarın + günde 1 acil hak (saatli engel) | A2 | B2 |
| 3 | Engel = ders başlangıcı (10 dk önce "Başla") | A3 | B3 |
| 4 | Haftalık ayna (dürtü haritası) | A4 | B1 |
| 5 | Koruma n/7 kartı | A5 | B4 |
| 6 | Bağlantı koptu = engel sürer (en çok 90 dk) | A6 | B4 (yalnız not metni) |

## Ortak veri (önceden yazıldı, değiştirmeden kullanın)

- Telefon `veri/Durtu.kt`: `DurtuGunlugu` (ekle/sonuclandir/hepsi/gunun/surum), `DurtuSonucu`
  (ENGELDE, DERSE_DONDU, ERTELEDI), `durtuEtiketi(paket)`, `DurtuAyna` (gunluk/isi/enZorSaat/ozet/cumle).
  Tek örnek: `(application as OpusUygulama).durtuler` (dosya `files/durtuler.json`, yedek dışı).
  Testleri `test/.../asama3/DurtuTestleri.kt`.
- PC `core/gevsetme_gunlugu.py`: `GevsetmeGunlugu(ayarlar).ekle(ACIL|YARIN|VAZGECILDI, kaynak, aciklama)`,
  `son_gunler()`, `ozet_satiri()`. Testleri `tests/test_asama3_gevsetme_gunlugu.py`.
- Telefon testleri: her iş YALNIZ kendi `test/.../asama3/AnTestleri.kt` dosyasına yazar (TestKosucu'da satırı hazır).
- PC testleri: her iş kendi `tests/test_asama3_<is>.py` dosyasına yazar.

## Ağ sözleşmesi (telefon <-> PC, mevcut şifreli v2 kanalı)

### 1. `POST /v2/durtuler` (A4 gönderir, B1 alır)
Gövde: `{"gunler": [{"tarih": "YYYY-MM-DD", "saatler": [24 tamsayı], "derse_donen": tamsayı}]}`
- En çok 8 gün; her `saatler` tam 24 eleman, her eleman 0..500; `derse_donen` 0..toplam.
- Tarih PC'nin bugününe göre son 8 gün içinde olmalı (gelecek ya da eski gün reddedilir).
- PC aynı tarihi ÜZERİNE YAZAR (idempotent). Cevap: `{"tamam": true, "gun": n}`.
- Hata: `{"hata": "gecersiz"}` (400). Eski PC 404 verir: telefon sessizce geçer (eşitlemeyi bozmaz).
- Telefon bunu `simdiEsitle` içinde, son 7 günün `DurtuAyna.gunluk` özetiyle gönderir.
- Uygulama adı, an, içerik GİTMEZ; yalnız saat başı sayı.

### 2. Takvim cevabında `acil` alanı (B2 üretir, A2 okur)
`GET /v2/takvim-engel` ve `POST /v2/takvim-engel` cevabına isteğe bağlı:
`"acil": {"kalan": 0|1, "gun": "YYYY-MM-DD" | null}`
- `gun` bugünse saatli engel bugün 00:00'a (ertesi gece yarısı) dek kalkmıştır: hem PC site engeli hem telefon.
- Eski PC alanı göndermez: telefon acil hakkı göstermez ("Bilgisayara bağlanınca kullanılabilir").

### 3. `POST /v2/takvim-engel/acil` (A2 çağırır, B2 karşılar)

Gerçek yol `/v2/takvim-engel/acil`; PC eşdeğer `/v2/takvim/acil` yolunu da kabul eder, telefon önce onu dener, 404 alırsa gerçek yola düşer.
Gövde: `{"gun": "YYYY-MM-DD"}` (telefonun bugünü; PC kendi bugünüyle eşleşmezse reddeder).
- PC günde en çok 1 acil hak verir (PC ve telefon toplamı); kullanılmışsa 409 `{"hata": "hak_yok"}`.
- Başarıda cevap `GET /v2/takvim` ile aynı biçim (`GET /v2/takvim-engel`; yeni `acil` alanıyla). PC `GevsetmeGunlugu.ekle(ACIL, "telefon")`.
- Telefon çevrimdışıyken acil hak KULLANILAMAZ (telefon kendine izin veremez; fikir 6 ile tutarlı).
- 30 sn bekleme arayüzdedir (iki tarafta da), kalan hedef görünür.

## Ortak metinler (prototip dili; suçlamayan, kırmızısız)
- Amber rozet: "Yarın 00:00'da geçerli" + "Vazgeç". Yeşil rozet: "Hemen geçerli".
- Acil: "Acil hak kullan (bugün 1 kaldı)" / "Bugünkü acil hakkın kullanıldı" / "Acil hak her gün 00:00'da yenilenir."
- Acil bekleme: 30 sn halka, "Dürtü dalga gibi, birkaç dakikada geçer.", kalan hedef, "Engeli bugün kaldır".
- Dürtü kartı: "Shorts şimdilik kapalı." / "5 dk başla · {ders}" / "2 dk soru çöz" / "10 dk sonra tekrar sor".
- Ders başlangıcı bildirimi: "17:00'de odak saati başlıyor. {ders} ile 5 dk?" düğmeler "Başla" / "17:15'te sor".
- Bağlantı: "Bilgisayara ulaşılamıyor · ders engeli 19:40'a dek sürüyor" + "Bağlantı kopunca engel en çok 90 dk
  sürer, sonra kendiliğinden kalkar."
- Ayna: `DurtuAyna.cumle` + gri "Gevşetmeler: …" satırı.
- Koruma: "Koruma 5/7", her satır ✓ / ! + metin + "Düzelt".

## Tasarım
Mevcut tema belirteçleri kullanılır (telefon `ui/tema/Renkler.kt`, `OpusYazi`, `OpusSekil`; PC `COLORS`). Renk hex'i
yalnız tema dosyasında. Durum yalnız renkle verilmez (simge + metin). Dokunma alanı ≥ 48 dp. Kırmızı yalnız gerçek
hata. Prototipin yerleşimi, metinleri ve akışı izlenir; tam "Kâğıt" tema değişimi bu aşamanın dışında.
