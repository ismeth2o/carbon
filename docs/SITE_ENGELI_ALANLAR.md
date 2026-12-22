# Site engeli: alan listeleri sözleşmesi

Bu belge, bilgisayardaki site engelinin iki tarafının (uygulama içindeki Python kodu ve SYSTEM olarak çalışan
PowerShell yardımcısı) hangi listeleri ve kuralları **birebir aynı** tutmak zorunda olduğunu anlatır. Eskiden bu kural
depoda olmayan bir çalışma notundaydı (`.calisma/2026-12-04-site-engel/sozlesme-alanlar.md`); yardımcı betikteki o
atıf bu belgeye karşılık gelir.

## Taraflar

| Taraf | Dosya | Ne yapar |
|---|---|---|
| Uygulama | `eklentiler/site_engeli/alanlar.py` | Kullanıcının yazdığı alan adını doğrular, hosts satırlarına genişletir, arayüzde reddeder. |
| SYSTEM yardımcısı | `eklentiler/site_engeli/yardimci/opus_site_yardimci.ps1` | hosts dosyasına yazmadan önce gelen isteği **yeniden** doğrular (uygulamaya güvenmez). |

Yardımcı, uygulamanın gönderdiği listeyi yeniden süzdüğü için iki taraf aynı kuralı uygulamazsa ya uygulamanın kabul
ettiği bir site sessizce yazılmaz, ya da (daha kötüsü) yardımcı uygulamanın reddettiği bir korumalı alanı yazar.

## Birebir aynı kalması gerekenler (sıra dahil)

- `KORUMALI_SONEKLER`: Windows / güvenlik altyapısı (güncelleme, sertifika, antivirüs, saat eşitleme). Kendisi ve tüm
  alt alanları engellenemez.
- `PAYLASILAN_ALTYAPI`: birçok uygulamanın ortak altyapısı (Google API'leri, CDN'ler, WhatsApp, Apple ...). Kendisi ve
  alt alanları varsayılan olarak reddedilir.
- `IZINLI_ALT_ALANLAR`: paylaşılan altyapının, hazır grupların gerçekten gerektirdiği tek uygulamaya ait alt alanları
  (tam eşleşme).
- `EN_FAZLA_ALAN` (genişletilmiş toplam üst sınırı) ve istemcideki `EN_UZUN_IZIN_SN`.
- Etiket ve üst düzey alan düzenli ifadeleri (`ETIKET_RE`, `TLD_RE`).

Karar sırası iki tarafta aynıdır: korumalı sonek → red; izinli tam ad → kabul; paylaşılan (kendisi ya da alt alanı)
→ red; aksi kabul.

## Değiştirirken

1. Listeyi iki dosyada birlikte, aynı sırayla değiştir.
2. Yardımcı betik değişince karması da değişir: `kur_site_yardimci.ps1` (yardımcı ve kaldırma betiğinin karmaları) ve
   `kaldir_site_yardimci.ps1` (yardımcının karması) içindeki karmaları güncelle; kurulum betiği kaynak dosyaları bu
   karmalarla karşılaştırır. SYSTEM olarak çalışan kurulu kopya yeni sürüme ancak kullanıcı yardımcıyı yönetici olarak
   yeniden kurunca geçer. Bu yüzden betiğe yalnız açıklama için dokunulmaz.
3. `tests/test_statik_tarama.py` iki tarafı karşılaştırır (`test_korumali_ve_paylasilan_listeler_python_ile_ayni`,
   `test_kur_ve_kaldir_icindeki_karmalar_guncel`); davranışı `tests/test_site_engeli*.py` ve Windows'ta
   `tests/test_guvenlik_8_site_engeli.py` sınar.

## Bilgisayar ile telefon farkı

Telefonda (Wi-Fi DNS) bir alan tüm alt alanlarıyla engellenir. Bilgisayarda (hosts, joker yok) yalnız `genislet()`'in
ürettiği adlar yazılır: `YAYGIN_ON_EKLER` (www., m., mobile.) ve popüler siteler için `BILINEN_ALT_ALANLAR`. Listede
olmayan bir alt alan bilgisayarda ayrıca eklenmelidir; arayüz ve `docs/KULLANIM.md` ("Engellerin sınırları") bunu
kullanıcıya söyler.
