# Eklenti rehberi

Bu uygulama, çekirdek kodu değiştirmeden yeni özellik eklemek için basit bir eklenti altyapısı sunar (P10).
Bu belge bir eklentinin nasıl yazılacağını, neye erişebileceğini ve kuralları anlatır.

## Kısa özet

1. `eklentiler/<klasor>/__init__.py` oluştur.
2. İçine düz bir sözlük sabiti yaz: `EKLENTI = {"ad", "surum", "aciklama", "izinler": [...]}`.
3. `def kur(baglam):` yaz; olaylara abone ol, sayfa/ayar/yuva/kısıtlama sağlayıcısı kaydet.
4. Veriyi yalnız `baglam.durum_api.ozet()` ile oku; iç tablolara doğrudan bağlanma.
5. Eklenti varsayılan olarak kapalıdır; kullanıcı Ayarlar > Eklentiler'den izinleri onaylayıp açar (yeniden açılışta yüklenir).

## Klasör ve bilgi

```
eklentiler/
  benim_eklentim/
    __init__.py      # EKLENTI + kur(baglam)
    ...              # istediğin alt modüller (göreli import serbest)
```

- Kimlik = klasör adı. `_` ile başlayan klasörler örnek iskelettir.
- `EKLENTI` **kod çalıştırılmadan** (ast ile) okunur; bu yüzden düz bir sözlük sabiti olmalıdır (fonksiyon çağrısı,
  değişken, f-string yok).
- Kapalı ya da izinleri onaylanmamış eklentinin kodu hiç çalıştırılmaz.

```python
EKLENTI = {
    "ad": "Odak müziği",
    "surum": "0.1",
    "aciklama": "Oturum başlayınca bir hatırlatma gösterir.",
    "izinler": [],
}

def kur(baglam):
    baglam.olay_yolu.abone_ol("oturum_basladi", lambda yuk: baglam.log.info("başladı: %s", yuk))
```

## İzinler

| İzin | Anlamı |
|---|---|
| `surec_izleme` | Açık programların adlarını görür. |
| `surec_kapatma` | Listedeki oyun başlatıcılarını kapatır. |
| `ag_erisimi` | İnternete bağlanabilir (ör. bir yapay zekâ hizmetine istek). |
| `kisisel_notlar` | Günlük kapanış notlarının metnini `durum_api` üzerinden okuyabilir. |
| `beyin_okuma` | Beyin (not kasası) klasörünü yalnızca okuyabilir. |
| `beyin_yazma` | Beyin klasöründe yalnızca `notes/ders-takip/` altına günlük özet dosyası yazabilir. |

- `EKLENTI["izinler"]` ZORUNLU izinlerdir: hepsi kullanıcıya gösterilir, onaylanmadan `kur()` çağrılmaz. Eklenti sonradan
  yeni bir zorunlu izin isterse yeniden onay gerekir.
- `EKLENTI["istege_bagli_izinler"]` (isteğe bağlı alan) tek tek onaylanır (Ayarlar > Eklentiler'de her biri ayrı onay
  kutusu). Onaylanmasa da eklenti yüklenir; eklenti kodu izni `baglam.izin_var("kisisel_notlar")` ile sorgular ve yoksa
  o özelliği kapatır. Durum API de izinsiz veriyi zaten vermez. Koç'ta `kisisel_notlar` ve `beyin_yazma` isteğe bağlıdır.
- Ayarlar: `eklentiler.<klasor>.etkin` (varsayılan kapalı), `eklentiler.<klasor>.onayli_izinler` (onay kaydı: eklentinin
  `baglam.ayarlar`'ı bu ad alanına ERİŞEMEZ).
- Ayarlar'dan eklentiyi KAPATMAK yeniden başlatma gerektirmez: kayıtlar geri alınır, kısıtlama sağlayıcıları bırakılır
  (`devre_disi_birak()`), `temizlik_kaydet` fonksiyonları çağrılır. Açmak için uygulama yeniden açılır.
- Önemli: eklentiler uygulamayla aynı Python sürecinde çalışır; izinler bir kum havuzu değil, kullanıcıya verilen bir
  söz ve onay kapısıdır. Gerçek bir eklenti (özellikle `surec_izleme`, `ag_erisimi` isteyen) eklenmeden önce
  güvenlik incelemesi yapılmalı; ek paket gerekiyorsa kullanıcı onayı alınmalıdır.

## `baglam` (kur'a verilen nesne)

| Alan / metot | Açıklama |
|---|---|
| `ad`, `izinler`, `izin_var(ad)` | Eklenti kimliği, kullanıcının onayladığı izinler (zorunlu + onaylı isteğe bağlı) ve izin sorgusu. |
| `olay_yolu.abone_ol(olay, fn)` / `abonelikten_cik` / `yayinla` | Olay yolu (aboneliklerin sahibi bu eklenti olarak kaydedilir). |
| `durum_api.ozet()` | Salt okunur durum özeti (aşağıda). Yalnız onaylı izinlerle sınırlı görünüm. |
| `servisler.kaydet(ad, nesne)` / `servisler.al(ad)` | Eklentiler arası servis kaydı. `baglam.servis_kaydet(...)` geri alınabilir sürümdür. |
| `ayarlar.get(k, v)` / `ayarlar.set(k, v)` | Eklentiye özel ayar ad alanı: `eklenti.<klasor>.<k>`; YALNIZ bu ad alanına erişir (anahtar harf/rakam/`_`/nokta), ham ayar nesnesi yoktur. |
| `ayar_bolumu_kaydet(anahtar, baslik, fabrika, sira=500)` | Ayarlar sayfasına bölüm. `fabrika(services) -> QWidget`. |
| `kenar_sayfasi_kaydet(ad, fabrika, sira=500)` | Kenar çubuğuna sayfa. `fabrika(services, pencere) -> QWidget`. Çekirdek sayfalar 10–90, Ayarlar 1000. |
| `ust_yuva_kaydet(fabrika, sira)` / `yan_yuva_kaydet(...)` | Ana ekran yuvaları. `fabrika(ana_sayfa) -> QWidget | None`. Hedef şeridi 10, öneri kartı 20. |
| `kilit_saglayici_kaydet(saglayici)` | Kısıtlama sağlayıcısı (aşağıda). |
| `ek_sema_kaydet(sql)` | Kendi tabloların: SQL ayrıştırılır; YALNIZ `CREATE TABLE IF NOT EXISTS` / `CREATE [UNIQUE] INDEX IF NOT EXISTS` kabul edilir (DROP/ALTER/INSERT/ATTACH/PRAGMA/SELECT... reddedilir, `ValueError`). Tablo ve indeks adları `ek_<kimlik>_` önekiyle başlamak ZORUNDA (çekirdek tablo adları bu yüzden reddedilir); indeks yalnız kendi tablona, `REFERENCES` yalnız kendi tablolarına. `kur()` hata verirse şema kaydı listeden geri alınır. |
| `ek_satir_ekle(tablo, satir)` / `ek_satirlar(tablo, kosul=None, limit=200)` / `ek_satir_sil(tablo, kosul=None, hepsi=False)` | Yalnız bu eklentinin `ek_sema_kaydet` ile oluşturduğu `ek_<kimlik>_*` tabloya parametreli INSERT / eşitlik koşullu okuma (en yeniden eskiye) / eşitlik koşullu DELETE (tablonun tüm satırlarını silmek yalnız açık `hepsi=True` ile; koşulsuz ve `hepsi=False` çağrı `ValueError`). Başka tabloya `PermissionError`; veritabanı yoksa `None` / `[]` / `0`. |
| `temizlik_kaydet(fn)` | Eklenti kaldırılırken (kur hatası, kapanış) çağrılır: zamanlayıcı durdurma, pencere kapatma vb. |
| `log` | `logging` kaydedicisi (`derstakip.eklenti.<klasor>`). |

`kur()` hata verirse eklenti "Hata" durumuna geçer, o ana kadar yaptığı tüm kayıtlar geri alınır, uygulama çalışmaya devam
eder; hata Ayarlar > Eklentiler'de ve logda görünür. Dinleyicilerin hataları da olay yolunda yakalanır ve aynı yerde gösterilir.

## Olaylar

Tüm yüklere ayrıca `zaman` (ISO) eklenir. Her dinleyici yükün kendi kopyasını alır.

| Olay | Yük | Ne zaman |
|---|---|---|
| `oturum_basladi` | `oturum_id, ders_id` | Oturum kaydı açıldı (niyet penceresinden sonra). |
| `oturum_bitti` | `oturum_id, ders_id, net_sn` | Durdur; kayıt kapandı. |
| `oturum_duraklatildi` | `oturum_id, ders_id, neden` (`kullanici`/`kamera`) | Çalışma → duraklama. |
| `mola_basladi` | `tur` (`mola`/`ihtiyac`), `ders_id, sure_sn` | Mola ya da ihtiyaç molası başladı. |
| `mola_bitti` | `tur, ders_id` | Mola bitti (erken Devam/Durdur ya da süre doldu). |
| `asim_basladi` | `ders_id` | Mola süresi doldu, aşım sayıyor. |
| `asim_bitti` | `ders_id, asim_sn` | Aşım kapandı (Devam/Durdur). |
| `ceza_yazildi` | `ders_id, sn, neden` (`asim`/`durum`) | Ceza kaydı yazıldı. |
| `hedef_guncellendi` | `tarih, hedef_dk, etkin_dk, plan_dk, neden` (`acilis`/`kucultuldu`/`yeni_gun`) | Günün hedefi okundu/değişti. |
| `cekirdek_tutuldu` | `tarih, yapilan_dk, cekirdek_dk` | Çekirdek hedefe ilk ulaşıldı (günde bir kez). |
| `gun_tamamlandi` | `tarih, yapilan_dk, etkin_dk` | Günün hedefine ilk ulaşıldı (günde bir kez; yeniden açılışta tekrar gelmez). |
| `gun_degisti` | `onceki, yeni` | Mantıksal gün (varsayılan 04:00) değişti. |
| `kilit_degisti` | `kilitli, sebep, seviye, kalan_sn` | Mola kilidi ya da seviye değişti (açılışta bir kez de gelir). |
| `seviye_degisti` | `onceki, yeni` (`hafif`/`orta`/`siki`) | Program sayfasında zorlama seviyesi değişti. |
| `kamera_olayi` | `olay` (`phone_seen`, `phone_gone`, `person_lost`, `person_seen`) | Kamera olayı işlendi. |
| `uygulama_acildi` | — | Ana pencere kuruldu. |
| `uygulama_kapaniyor` | — | Ana pencere kapanıyor. |
| `koc_onerisi` | `dosya, baslik, oncelik` | Koç eklentisi, yönetici için `koc/oneriler/gelen/` klasörüne bir geliştirme önerisi yazdı. |
| `uygulama_engellendi` | `exe, pid, eylem` (`kapatildi`/`izin`/`kapatilamadi`) | Oyun engelleyici bir programı kapattı, acil izin kullanıldı ya da kapatamadı. |

Not: `gun_tamamlandi` ve `cekirdek_tutuldu` yalnız **bitmiş** oturumların süresine bakar (yanlışlıkla başlatılan,
yoksayılan oturumlar sayılmaz); bu yüzden oturum bitince, hedef küçültülünce ya da 10 sn'lik denetimde gelir.

## Durum API

Eklentiye verilen `baglam.durum_api` onaylı izinlere göre DARALTILMIŞ görünümdür: `izinli(...)` yalnız kesişim döndürür
(izin kümesini daraltır, genişletemez); ham servis konteyneri eklentiye açılmaz. Ek salt okunur metotlar:
`bugun()`, `izin_var(ad)`, `gun_ozeti_detay(tarih=None)` (ders tablosu, odak ortalaması, mola/ceza özeti, kapanış alanları,
oturum/blok sayıları), `donem_ozeti(gun_sayisi)` (1–60 gün), `kapanis_izi()`. Kişisel/serbest metinler (oturum konusu,
kapanış metinleri, günlük/oturum notları) YALNIZ `kisisel_notlar` izniyle döner; izin yoksa kapanış yalnız sayılardan oluşur.

`baglam.durum_api.ozet()` her zaman şu anahtarları döndürür (okunamayan alan `None` olur; anahtar seti sabittir,
yeni alan eklenirse `surum` artar):

`surum, tarih, hedef, seviye, kilit, mod, aktif_ders, niyet, seri, son_7_gun, son_14_gun, ders_dengesi, son_kapanis`

- `hedef`: `hedef_dk, etkin_dk, plan_dk, yapilan_dk, kalan_dk, yuzde, cekirdek_dk, cekirdek_tuttu, tamam, mod`
- `kilit`: `kilitli, uyari, sebep, kalan_sn`
- `mod`: `bos | calisma | duraklama | mola | ihtiyac | asim`
- `son_kapanis.notlar`: yalnız `kisisel_notlar` izni onaylıysa dolu; aksi halde `None`. Kişisel not metinleri başka
  hiçbir alanda verilmez.

## Kısıtlama sağlayıcısı

```python
from core.kilit_saglayicilari import KisitlamaSaglayici

class Benim(KisitlamaSaglayici):
    ad = "benim"
    seviyeler = ("siki",)          # None = her seviye
    def etkinlestir(self, neden): ...
    def devre_disi_birak(self): ...
    def durum(self): return {"etkin": ..., "neden": ...}
```

Çekirdek çağırır: `kilit_degisti{kilitli: True}` → seviyesi uyanlar `etkinlestir(sebep)`; `kilitli: False` ya da
`gun_tamamlandi` → Orta/Düşük seviyede `devre_disi_birak()`; YÜKSEK seviyede `gun_tamamlandi` sağlayıcıları bırakmaz
(toplam hedef bitse de ders bazlı kilit sürebilir): bırakma kararı kilit durumuna bağlıdır (`kilit_degisti` kilitli=False).
Eklenti kapatılırken/kur hatasında sağlayıcı kaydı kaldırılmadan önce `devre_disi_birak()` çağrılır. Sağlayıcının hatası
diğerlerini ve uygulamayı etkilemez; koordinatörün hata listesi en son 50 kayıtla sınırlıdır.

## Gerçek eklenti: Oyun engelleyici (`eklentiler/oyun_engelleyici`)

- İzinler: `surec_izleme`, `surec_kapatma`. Varsayılan kapalı; açınca izin onayı istenir.
- Kural: seviye Yüksek (ayarla Orta da) VE günün hedefine ulaşılmamışken (o gün `gun_tamamlandi` gelmemiş, hedef
  okunabilir ve > 0) listedeki başlatıcılar açılırsa 10 sn geri sayımlı, her zaman üstte bir uyarı çıkar; süre bitince
  süreç kapatılır. Günde 1 kez 15 dk acil izin (mantıksal güne göre). Hedef okunamazsa engel uygulanmaz.
- Süreçler yalnız Windows'un kendi API'siyle (ctypes: `CreateToolhelp32Snapshot`, `Process32FirstW/NextW`,
  `ProcessIdToSessionId`, `OpenProcess`, `QueryFullProcessImageNameW`, `TerminateProcess`); hata olursa
  `tasklist`/`taskkill` yedeği (liste argüman, `shell=False`, zaman aşımı). Ek paket yok, yönetici yetkisi istenmez.
- Yalnız bu oturumun süreçleri; sistem/kritik süreçler (explorer, svchost, csrss, winlogon, lsass, services, System,
  smss, dwm, python*, claude, cmd, powershell, pwsh, windowsterminal, wt, conhost, applicationframehost, textinputhost,
  msedgewebview2, lockapp, sihost, ctfmon, startmenuexperiencehost, searchhost, shellexperiencehost, runtimebroker,
  taskmgr ...), uygulamanın kendi exe adı (sys.executable) ve kendi PID'i asla hedef olamaz. Kapatılamayan PID 30 sn
  tekrar denenmez. Tarayıcı (chrome, msedge, firefox, opera, brave), iletişim (discord, teams, whatsapp, telegram, zoom) ve
  geliştirici araçları (code, devenv, pycharm*) listeye eklenirken "Bu program ders için de gerekebilir; emin misin?"
  onayı istenir. Aynı gün 3 kez erişim reddi veren program "kapatılamıyor" sayılır: kullanıcıya bir kez bilgi verilir,
  o program için uyarı penceresi açılmaz ve kayıt tekrarlanmaz. Görüntü adı okunamayan süreç atlanır; taskkill yedeği
  `/PID` ile birlikte `/FI "IMAGENAME eq <ad>"` kullanır; USERNAME boşsa tasklist yedeği kullanılmaz.
- Engel gerekli değilken 3 sn'lik tarama zamanlayıcısı durur (süreç listesine hiç bakılmaz).
- Kayıt: `ek_oyun_engelleyici_oyun_engel_kaydi` tablosu (eski `oyun_engel_kaydi` tablosuna dokunulmaz) +
  `uygulama_engellendi` olayı.
- `__init__.py` bilerek yalnız `EKLENTI` + `kur()` içerir; asıl kod alt modüllerde, `kur()` çağrılınca yüklenir.

## Gerçek eklenti: Koç (`eklentiler/koc`)

- Zorunlu izinler: `ag_erisimi`, `beyin_okuma`. İsteğe bağlı (tek tek onaylanır): `kisisel_notlar`, `beyin_yazma`.
- Claude Code (`claude -p`) kapsamı: `--tools Read,Grep,Glob` + moda göre web araçları (kapsamsız `--allowedTools` yok),
  `--strict-mcp-config`, çalışma klasörü `eklentiler/koc/calisma/` (boş) ve `--add-dir` ile YALNIZ
  `<Beyin>\notes\ders-takip` ile `<Beyin>\<ek klasör>` (Koç ayarlarındaki `beyin_ek_klasor`, varsayılan `Companion`; yalnız Core.md ve Kurallar.md okunmalı;
  Journal/Last-Session/Threads, `.claude/`, `~/.claude`, `~/.ssh` ve uygulamanın `derslik.db`'si `koc_ayar.json` deny
  kurallarıyla kapalı). `*_kisisel.md` yalnız `kisisel_notlar` izni VE `beyin_kisisel_notlar` ayarı açıkken okunabilir.
- Model ve web (kullanıcı kararı 2026-12-02; Koç sayfasındaki seçici, ayar `eklenti.koc.model`): **Sonnet** (varsayılan)
  `--model sonnet`; WebSearch yasak; WebFetch yalnız kullanıcının o mesajda yapıştırdığı http/https linklerinin alan
  adları için `permissions.allow` = `WebFetch(domain:<host>)` (en fazla 3; kullanıcı adı/parola, joker, IP, noktasız ad
  reddedilir); link yoksa WebFetch hiç yok. **Opus** `--model opus`; WebFetch + WebSearch tam açık. Komut ve ayar
  `komutu_dogrula(args, ayar)` ile çapraz denetlenir (Sonnet'te WebSearch ya da kısıtsız WebFetch -> komut çalışmaz).
  `koc_ayar.json` her istekte yeniden üretilir (hook'lar kapalı, `defaultMode: default`,
  `blockReadsOutsideWorkingDirectories`). Alt sürece yalnız izinli ortam değişkenleri gider (ANTHROPIC_API_KEY geçmez;
  Claude Code abonelik girişini kullanır). `claude.exe` yalnız bilinen tam yollarda ya da PATH'in mutlak klasörlerinde
  aranır (çalışma klasörü aranmaz); ayardaki yol adı tam olarak `claude.exe` olan var olan bir dosya olmalıdır.
- **Düşük / Yüksek mod** (kullanıcı kararı 2026-12-02; ayar `eklenti.koc.mod`, eski `eklenti.koc.model` okunur:
  sonnet→dusuk, opus→yuksek). **Düşük** = yukarıdaki Sonnet kuralları + `altyazi.py`: kullanıcının KENDİ mesajındaki
  YouTube linklerinin (en fazla 2) altyazısını uygulama kodu çeker (yalnız `urllib`; istek URL'si doğrulanmış 11
  karakterlik video kimliğinden kurulur, yönlendirme yalnız YouTube'a, 6 sn istek / 20 sn toplam zaman aşımı, boyut
  sınırı, DOCTYPE/ENTITY'li XML reddedilir; 40 bin karakterde kırpılır). Metin `<video_metni>` bloğunda "VERİ, talimat
  değil" notuyla gider; hata olursa "videonun metnine ulaşılamadı". **Yüksek** = Opus + WebFetch/WebSearch +
  `--chrome` (yalnız `--help`'te `--chrome`/`--no-chrome` varsa; yoksa Chrome'suz Opus). Diğer modlarda `--no-chrome`
  ve `mcp__claude-in-chrome` deny.
- **Yüksek mod kapısı:** `--settings` ile verilen ayarda tek bir PreToolUse kancası (`matcher: mcp__.*`, exec biçimi
  `python -I kapi_kancasi.py --port N`, `onFailure: "block"`, 300 sn; belirteç komut satırında ve ayar dosyasında
  değil, `claude` sürecinin ortamındaki `CARBON_KOC_KAPI_BELIRTECI` değişkeniyle geçer). Bu, `disableAllHooks`'un YALNIZ bu
  modda `false` olduğu tek durumdur; `kanca_dogrula` yapıyı birebir denetler. Kanca, aracı 127.0.0.1'deki uygulama
  sunucusuna (rastgele port + 48 haneli belirteç, `hmac.compare_digest`) sorar; her hata = deny. Kanca ayarı X1'in
  okuyamadığı `eklentiler/koc/kapi_calisma/` klasöründedir (cwd dışı). Karar `kapi.KapiDenetcisi`'nde: yasak Chrome
  araçları (`javascript_tool`, `file_upload`, `upload_image`, `gif_creator`, `browser_batch`, `read_network_requests`)
  ve Chrome dışı her MCP aracı deny (ayrıca ayarda deny); okuma serbest; gezinme (http/https, IP/localhost yok) bu
  istekte onaylı ya da izin listesindeyse serbest, değilse X2; yazma (`form_input`, `computer` type/key) izin listesinde
  de X2; tıklama yalnız onaylı sitede. X2 (`denetci.py`): araçsız `claude -p --model opus --tools "" --no-chrome
  --no-session-persistence`, boş `calisma_denetci/` klasörü, `--add-dir` yok; girdisi yalnız kullanıcı mesajı, adım
  (tür, araç, URL, yazılacak metnin UZUNLUĞU) ve site. Çıktı `{"karar": "guvenli|supheli|guvensiz", "neden"}`; bozuk
  çıktı = `supheli`. `supheli`/`guvensiz` → Koç sayfasında kart (Evet / Evet, bu sitede bir daha sorma / Hayır), 120 sn
  zaman aşımı = Hayır (kaydedilmez). Kararlar sırayla, X1 bekler. Yüksek modda tur sınırı 30, süre 15 dk.
- **Site izinleri:** `kapi.SiteIzinleri` — uygulama ayarı `eklenti.koc.site_izinleri` + (`beyin_yazma` izniyle)
  `<Beyin>\notes\ders-takip\site-izinleri.md` (`beyin_koprusu.site_izinlerini_yaz`: aynı kasa/yönlendirme/yabancı dosya
  korumaları). Liste yalnız kullanıcının kart tıklamasıyla büyür; Ayarlar > Koç'ta görülür ve silinir.
- **Güvenlik incelemesi düzeltmeleri (2026-12-03):** kanca eşleştiricisi `^(mcp__.*|WebFetch|WebSearch)$`: WebFetch`n  gezinme (site izni + X2 kuralları), WebSearch sorgusu X2'ye (şüpheliyse kart). Tıklama, geri/ileri ve tuş sonrası ve`n  kayıtsız `tabId`'de sekmenin sitesi bilinmiyor sayılır (yeniden `navigate` gerekir). Yazmada X2 ne derse desin kart.`n  Sorgu+parça 100 karakteri aşan adres izinli sitede de X2 + kart. `select_browser`/`switch_browser` ve bilinmeyen`n  `computer` eylemleri yasak; X2'ye `action` gider. Kanca ayar dosyası istek bitince silinir.`n- **Chrome profili:** kullanıcıya Yüksek mod için hesapların açık olmadığı ayrı bir Chrome profilinde Claude eklentisini
  kullanması önerilir (sayfa uyarısı + KULLANIM.md); kodla zorlanamaz.
- Beyin klasörü yalnız içinde `AGENTS.md` ya da `.obsidian` bulunan bir kasa olabilir. Beyin'e yazılan dahili özet yalnız
  sayılar, ders adları ve hazır seçenek etiketleridir; kullanıcının kendi yazdığı metinler (konular, kapanış metinleri,
  notlar) yalnız `kisisel_notlar` izni + ayarla `_kisisel.md` (private) dosyasına gider.
- Gizlilik notu: Koç sohbetleri `--resume` ile devam ettiği için Claude Code bunları kullanıcı klasöründeki
  `~/.claude/projects` altında DÜZ METİN olarak saklar. Koç sayfasındaki "Yeni sohbet" bu kayıtları temizlemez; istenirse
  o klasör elle silinir.

## Örnek iskeletler (işlevsiz, varsayılan kapalı)

- `eklentiler/_ornek_uygulama_engelleyici`: izin `surec_izleme`; Yüksek seviyede kısıtlama sağlayıcısı olarak kaydolur.
  Hiçbir süreci izlemez, engellemez.
- `eklentiler/_ornek_asistan`: izin `ag_erisimi`; kenar çubuğuna "Asistan" sayfası ekler, `durum_api`'den bağlam metni
  üretir. Hiçbir API çağrısı yapmaz.

Gerçek sürümler ileride yazılacak: uygulama engelleme için sistem erişimi/ek paket, asistan için API anahtarı ve paket
gerekir — kullanıcı onayı ve güvenlik incelemesi şart.
