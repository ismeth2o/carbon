# Opus geliştirme — yol haritası

Kaynak: planlama + odaklanma araştırması (1 Aralık 2026).
Kullanıcı tasarım ve kararları proje yöneticisine bıraktı. Bu klasör "çinlisayaç - gelistirme" sürümünün kopyasıdır; o sürüm sağlam sürüm olarak dokunulmadan kalır.

## Vizyon
Uygulama bir "bekçi" değil, yanında oturan bir çalışma arkadaşı gibi hissettirmeli. Her açılışta tek, net ve yapılabilir bir adım sunar ("Kimya · 20 dk · şu konu"); başlamak 5 dk kadar kolaydır. Kötü günde suç değil küçük hedef ve "yarın ilk iş" önerir; iyi anları (seri, biten konu, haftalık artış) görünür kılar. Kural sistemi (mola, aşım, kilit) korunur ama ulaşılabilir hedeflere bağlanır.

## Verilen kararlar (kullanıcı adına proje yöneticisi)
1. Bu sürüm KENDİ klasöründeki derslik.db kopyasını kullanır (eski sürümle paylaşılmaz).
2. Aşım cezası çarpanı 2x kalır; ama ilk 2 dk cezasız dönüş toleransı eklenir.
3. Uygulama kapalıyken biriken aşım üst sınırı: 15 dk (ayarlanabilir).
4. Borç devri gerçekçi (etkin) hedefe göre hesaplanır; borç üst sınırı 60 dk (ayarlanabilir; eski davranışa dönüş ayarı olur).
5. Orta/Yüksek mola kilidi etkin (gerçekçi) hedefe bağlanır; ayarla plana dönülebilir.
6. Gece 00:30 sonrası nazik "yatış" hatırlatması: var, ayardan kapatılabilir.
7. Haftalık gözden geçirme: kenar çubuğunda ayrı sayfa "Haftam".
8. Sınav tarihi: Ayarlar'da isteğe bağlı alan (boşsa geri sayım gösterilmez).
9. (Eski kural, geçersiz) Harici paket kurulmazdı; bugün paketler `requirements.txt` + `requirements-sabit.txt` ile sabitlenir.
10. (Eski kural, geçersiz) Proje artık git ile yönetiliyor (GitHub, ana dal `main`); yedek için `araclar/yedekle.py`.

## Genel kurallar (tüm ajanlar)
- Gerçek kullanıcı verisi: bu klasördeki derslik.db. Testler yalnız tmp_path / geçici DB kullanır; derslik.db'ye test yazmaz.
- DB değişikliği yalnız ekleme: yeni tablolar `CREATE TABLE IF NOT EXISTS` (database/ekler/ altında), mevcut satırlara/kolonlara dokunulmaz, ALTER/DROP yok.
- Paket kurma, internetten indirme yok. .bak dosyası oluşturma yok.
- Eski testler (o gün 253; bugün 3300+) davranış değişikliği kararlaştırılmadıkça DEĞİŞTİRİLMEDEN yeşil kalmalı; her paket kendi tests/test_<paket>.py dosyasını getirir.
- Testler: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest -q -p no:cacheprovider` (sistem python 3.11, PySide6 6.12).
- Kullanıcıya görünen metinler Türkçe, cümle düzeninde, BÜYÜK HARF bağırma yok, suçlayıcı değil.
- Kod tarafında bulunan önemli noktalar: testler MainPage özel alanlarına 125 yerde erişiyor (_break_mode, _tick, _asim_aktif…) → property cephesiyle korunmalı. main_window Program lambda'sı MainPage._use_need_break'i çağırıyor.

## Mimari (P0) — davranış değiştirmeden main_page.py'yi bölmek
- core/oturum_makinesi.py (Qt'siz): OturumDurumu; modlar BOS/CALISMA/DURAKLAMA/MOLA/IHTIYAC/ASIM; olaylar baslat, duraklat, devam, durdur, mola_kullan, ihtiyac_kullan, tik(sn), kamera(olay), sifirla; her geçiş yan etki listesi döndürür (IadeYaz, CezaYaz, WorkPause, WorkResume…); DB'ye dokunmaz.
- services/mola_asim_servisi.py: yan etkileri uygular (iade, aşım cezası penalties.apply_unauthorized_break aynı ref biçimiyle, ihtiyaç kotası need_breaks, bakiye).
- services/kamera_koprusu.py: camera_events okuma.
- core/gun.py: mantiksal_bugun, gun_baslangic_saati (program_servisi yeniden dışa aktarır).
- ui/pages/ana/: ana_gorunum.py (halka sayaç + düğmeler), yan_panel.py (özet kartları), yuvalar.py (ust_yuva, yan_yuva, oturum_basladi/oturum_bitti sinyalleri).
- ui/pages/main_page.py: ince cephe (<300 satır), MainPage adı ve _use_need_break korunur; testlerin eriştiği alanlar property ile.
- Eklenti kayıtları: database/ekler/__init__.py (EK_SEMALAR; migrations hepsini çalıştırır), ui/ayar_bolumleri.py (Ayarlar bölümleri), ui/pages/ana/yuvalar.py.
- ui/arayuz_ayarlari.py: QSettings("DersTakipOpus","Arayuz"); program_mola_kilidi.py:42, program_page.py:203, stats_page.py:88 buna geçer; ilk açılışta eski anahtarlar yalnız okunarak kopyalanır.

## Özellik paketleri
- P1 Kalıcı, saate dayalı oturum durumu (opus): süreler bitiş zaman damgasına göre; aktif_durum tablosu; kapanıp açılınca kaldığı yerden ("Molan 4 dk önce bitti, dönelim mi?"); kapalıyken aşım üst sınırı 15 dk.
- P2 Mantıksal gün her yerde (sonnet): stats_service, stats_grafik_veri, calendar_adapter, ana özet, _reset_today → 04:00 mantıksal gün.
- P3 Gerçekçi hedef + çekirdek hedef + seri (opus): etkin hedef = son 14 mantıksal günün medyanı × 1.1 (kademeli), "Plan: X dk" gri; çekirdek 30 dk; seri çekirdekle artar; haftada 1 dondurma; "hedefi küçült"; kilit ve borç etkin hedefe göre (ayarla eski davranış); tablolar seri_kaydi, hedef_gecmisi.
- P4 Oturum başı niyet + eğer-o zaman + "5 dk ile başla" (sonnet): niyet penceresi (konu, 5/25/50/ders süresi, hazır eğer-o zaman seçenekleri), atlanabilir, ayardan kapatılabilir; oturum_meta tablosu.
- P5 Oturum sonu 2 tık + günlük kapanış + mikro oturum birleştirme (sonnet): odak 1–5, bitti/yarım/takıldım; <60 sn oturum "yanlışlıkla mı?" → yoksay=1; hazır seçenekli kapanış → daily_notes alanları; düşük moralde destekleyici mesaj + "yarın çekirdek 20 dk"; gun_ozeti tablosu.
- P6 Ders dengesi önerisi (sonnet): "Bugün ilk blok: Kimya · 20 dk (son 7 günde %10)" + Başlat → P4 akışı.
- P7 Cezanın yumuşatılması + destekleyici dil (opus): ilk 2 dk tolerans; kötü gün modu (günde 1: hedef=çekirdek, çarpan 1x, kilit Düşük); haftada 1 af hakkı (reason='af' pozitif hareket); ceza nedeni seçimi; ui/metinler.py tek metin kaynağı; ceza_notu, af_kaydi tabloları.
- P8 Kamera otomatik dönüş + bildirim sadeleşmesi (sonnet): camera.asim_otomatik_donus (varsayılan kapalı); oturum başına tek kamera özeti bildirimi; Bildirimler "Önemli" filtresi + "Tümü okundu".
- P9 Haftam sayfası + Ayarlar genişlemesi (sonnet): 7 gün, ders payları, odak trendi, en iyi saatler, seri, gelecek hafta hedef önerisi (onaylı), başarı satırı; Ayarlar bölümleri: Hedef, Mola ve aşım, Kamera, Gün başlangıcı, Bildirimler, Ton, Sınav tarihi, Yatış hatırlatması; hafta_ozeti tablosu.

- P10 Genişletme (eklenti) altyapısı — KULLANICI İSTEĞİ, öncelikli. Kullanıcı ileride şunları ekleyecek: (a) Yüksek/sıkı modda bilgisayar erişimiyle hedefe ulaşana kadar bazı uygulamaların açılmasını engelleme, (b) Claude tabanlı yapay zekâ asistanı. Bunlar ŞİMDİ yazılmayacak; ama eklendiklerinde mevcut kodu değiştirmeden takılabilmeleri gerekiyor:
  - core/olay_yolu.py: Qt'siz, senkron, hata yalıtımlı olay yolu (bir dinleyicinin hatası diğerlerini/uygulamayı bozmaz, loglanır). Standart olaylar (sabit adlar, belgelenmiş yükler): oturum_basladi, oturum_bitti, oturum_duraklatildi, mola_basladi, mola_bitti, asim_basladi, asim_bitti, ceza_yazildi, hedef_guncellendi, cekirdek_tutuldu, gun_tamamlandi (etkin hedefe ulaşıldı), gun_degisti, kilit_degisti, seviye_degisti, kamera_olayi, uygulama_acildi, uygulama_kapaniyor. Mevcut yuvalar.oturum_basladi/bitti sinyalleri bu yola köprülenir.
  - core/durum_api.py: eklentilerin okuyabileceği salt okunur, kararlı "durum özeti" API'si: bugünkü hedef/ilerleme/kalan, seviye, kilit durumu ve nedeni, mod (çalışma/mola/aşım), aktif ders ve niyet, seri, son 7/14 gün özeti, ders dengesi, son günlük kapanış (kişisel not metinleri hariç, isteğe bağlı izinle). Asistan ve uygulama engelleyici bunu kullanacak; iç tablolara doğrudan bağımlı olmayacaklar.
  - core/kilit_saglayicilari.py: "kısıtlama sağlayıcısı" arayüzü: etkinlestir(neden)/devre_disi_birak()/durum(); gun_tamamlandi / kilit_degisti olaylarına göre çekirdek tarafından çağrılır. Şimdilik yalnız boş/kayıt-tutan örnek sağlayıcı (hiçbir şeyi engellemez).
  - eklentiler/ klasörü + core/eklenti_yukleyici.py: her eklenti bir paket (eklentiler/<ad>/__init__.py) ve `EKLENTI = {"ad","surum","aciklama","izinler":[...]}` + `kur(baglam)` fonksiyonu. baglam: olay_yolu, durum_api, servis kaydı, ayar bölümü kaydı (ui/ayar_bolumleri), kenar çubuğu sayfa kaydı, ana ekran yuva kaydı (ui/pages/ana/yuvalar), kilit sağlayıcı kaydı, DB ek şema kaydı (database/ekler), eklentiye özel ayar ad alanı (eklenti.<ad>.*). Eklentiler Ayarlar'dan açılıp kapatılabilir (eklentiler.<ad>.etkin); varsayılan kapalı; yükleme hatası uygulamayı durdurmaz, Ayarlar'da hata olarak görünür. İzinler (ör. "surec_izleme", "ag_erisimi", "kisisel_notlar") Ayarlar'da kullanıcıya gösterilir ve onaylanmadan eklenti kurulmaz.
  - ui/main_window.py: kenar çubuğu sayfaları sabit sözlük yerine kayıttan (çekirdek sayfalar + eklenti sayfaları).
  - docs/EKLENTI_REHBERI.md: nasıl eklenti yazılır; iki örnek iskelet (yalnız iskelet, işlevsiz): eklentiler/_ornek_uygulama_engelleyici (izin: surec_izleme; Yüksek seviyede gun_tamamlandi olana kadar kısıtlama sağlayıcısı olarak kayıt — gerçek engelleme kodu YOK) ve eklentiler/_ornek_asistan (izin: ag_erisimi; kenar çubuğuna "Asistan" sayfası iskeleti; durum_api'den bağlam üreten fonksiyon; API çağrısı YOK). Gerçek uygulama ileride: engelleme için ek paket/sistem erişimi ve asistan için API anahtarı/paket gerekecek → kullanıcı onayı + güvenlik incelemesi şart.
  - Testler: olay yolu hata yalıtımı, eklenti yükleme/kapalı/hatalı eklenti, izin onayı, durum_api kararlılığı (anahtar seti sabit), sayfa/ayar/yuva kaydı.

## Tasarım yönü (tasarimci)
- Tek token kaynağı ui/tokens.py (design_tokens.py birleşir, widgets.py uyum katmanı, ayarlar sayfasındaki sabit hex'ler temizlenir).
- Koyu sakin zemin; mavi yalnız birincil eylem; çalışma yeşil #35C987, mola yumuşak camgöbeği, aşım amber #F5A623, kırmızı yalnız gerçek hata; ders rengi halkada ince şerit.
- Ana ekran: hedef şeridi (çekirdek işaretli, seri rozeti) → öneri kartı → büyük halka sayaç (tek birincil düğme) → sağda sade kartlar (mola bakiyesi, ihtiyaç hakkı 2 nokta, bugünkü dersler).
- Odak modu: oturumda kenar çubuğu/yan panel solar; Esc ile çıkış; isteğe bağlı mini "her zaman üstte" pencere.
- Tipografi: Segoe UI Variable; sayaç 60 px light, tabular rakam; başlıklar 22/15.

## Dalgalar
- Dalga 0: P0 (opus) — kapı: tüm testler yeşil, davranış farkı yok.
- Dalga 1 (paralel): P1 (opus), P2 (sonnet), P4 (sonnet), tasarım (tokens/theme/widgets/ana_gorunum) — yan_panel'e yalnız P2, ana_gorunum'a yalnız tasarımcı.
- Dalga 2 (paralel): P3 (opus), P5 (sonnet), P6 (sonnet), P8 (sonnet).
- Dalga 3: P7 (opus), P9 (sonnet). Son kalite: tam regresyon, gerçek DB kopyasıyla açılış.
- Her dalga sonunda: entegratör kayıt satırlarını ekler, kalite tüm testleri koşar + DB kopyasıyla açılış testi.

## Riskler
Testlerin özel alanlara bağımlılığı; saate dayalı sayaç uyku süresini sayar (belgelenmeli); uyarlanır hedef "kaçış" gibi algılanabilir (ayar ile geri dönüş); kamera örneklemi küçük (otomatik dönüş varsayılan kapalı); hassas notlar kopyalanmaz.
