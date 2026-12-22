# Tasarım rehberi

## 0. Yön: minimal, Apple tarzı (Aralık 2026)

Kullanıcı tercihi: sade, az yazı, macOS Ayarlar / Saat uygulaması hissi.

- **Düğmeler daire değil; genel düğme yumuşak köşeli dikdörtgen:** radius `RADIUS["btn"]` 8 px (küçükler `btn_sm` 6 px).
  Yükseklik `SIZES["button_height"]` 34 px (genel QSS dolgusu 7/14 px ile ~32 px). `PillButton` adı geriye uyum için kalır.
- **Tek istisna: sayaç düğmeleri (`SayacDugmesi`, ui/components.py).** Kullanıcının ilk projesindeki (çinlisayaç) Başlat /
  Duraklat / Devam / Durdur görünümü: 40 px yükseklik (`SIZES["sayac_dugme_h"]`), hap köşe `RADIUS["sayac"]` 20,
  en az 100 px, yatay dolgu 24, yazı 14 px. Birincil = mavi dolgu (`accent_btn`, hover `accent_btn_hover`), ekranda tek ve
  moda göre değişir (Başlat / Duraklat / Devam). İkincil = dolgusuz, hover'da `bg_hover`, basılı `bg_selected`. Durdur =
  dolgusuz `danger` metin (yıkıcı eylem; kullanıcının istediği eski görünüm). Pasif = dolgusuz `disabled_text`.
  Yalnız ana sayaç satırında; Mola/İhtiyaç ve diğer birincil düğmeler genel stilde kalır (ekran tutarlılığı).
- Düğme dolgusu sade: ikincil = `fill` (#323234) kenarsız, hover `fill_hover`, basılı `fill_pressed`; birincil = mavi
  (`accent_btn`), ekranda tek tane. Odak: 1 px `focus` kenarı. Metin düğmesi (`#text`) dolgusuz.
- Combobox ve girdiler düğmeyle aynı dil: radius 8, yükseklik 32, yazı 13 px.
- Yazı ölçeği küçüldü: sayfa başlığı 20 px; gövde/etiket 13 px; ipucu 12 px; kenar çubuğu 13 px.
- **Az yazı:** açıklama paragrafları görünür satır yerine ipucuna (tooltip) taşınır; bilgi silinmez. Tekrar eden
  başlık yok (ör. Ana Menü'de sayfa başlığı yerine yalnız tarih). Kartlar kenarsız, `bg_sidebar` zemin, radius 10.
- Ana ekran: odak sayaçta. Hedef şeridi tek satır + ince çubuk. Öneri ayrı şerit DEĞİL: ders seçicinin hemen altında
  zeminsiz tek satır ikincil metin `Öneri: Kimya · 20 dk` (`QPushButton#oneriSatiri`, 13 px `text_secondary`, hover
  `text_primary`; tıkla = o dersle başlat) + `Başka` (`#oneriBaska`, 12 px `text_secondary`; `text_muted` 12 px'te AA altında kalır). Gerekçe ipucunda; oturum
  sürerken ve öneri yokken gizli (yer kaplamaz).
- Koç: ana ekranda şerit yok. Pencerenin sağ alt köşesinde yüzen 40 x 40 sohbet balonu düğmesi (`#kocDugmesi`,
  `KocBalonu` kendisi çizer: gövde 39 x 32 radius 10 + sağ alta kuyruk, içinde üç nokta, yazısız; `bg_selected`, 1 px `border`;
  üzerine gelince `fill_hover`, basılı `fill_pressed`, açıkken `fill_hover` + `text_secondary` kenar, odakta `focus` kenar;
  panel kapalıyken yeni yanıtta sağ üstte 8 px `accent` nokta). Basınca üstünde 340 x 420 panel
  (`QFrame#kocKutusu`: `bg_sidebar`, 1 px `border`, radius 12): başlık + durum, "Koç sayfasını aç", son yanıt
  (kaydırmalı), soru satırı ya da "Etkinleştir". Tekrar basınca / Esc ile kapanır. Koç sayfasında ve odak modunda gizli.
  Sayfanın köşesinde eylem düğmesi varsa (Ayarlar > Kaydet gibi) düğme onun üstüne çıkar; alçak pencerede panel küçülür.
  Sağ panel başlıksız tek satırlı durum satırları (açıklamalar ipucunda), "Bugün" ve "Dersler" küçük başlıkları.
- Ayarlar: ortada en fazla 640 px sütun, her bölüm `QFrame#ayarGrup` yumuşak köşeli grup kartında, etiket sütunu 260 px.
- Açık tema: Ayarlar'da seçilebiliyor ama palet henüz uygulanmıyor (sayfalar renkleri içe aktarırken sabitliyor);
  açık tema yapılırken `DURUM_ACIK` + aynı ölçüler kullanılacak.

Tek token kaynağı: `ui/tokens.py` (eski `design_tokens.py` / `widgets.py` uyum katmanı kaldırıldı). Widget koduna sabit hex yazılmaz; renk, boyut ve boşluk tokendan gelir. QSS şablonu `ui/theme.py` içindedir.

## 1. Renk tokenları (koyu tema)

Zemin ve metin (`COLORS`):

| Token | Değer | Kullanım |
|---|---|---|
| bg_window | #1E1E1E | pencere zemini |
| bg_sidebar | #282829 | kenar çubuğu |
| bg_hover / bg_selected / bg_input | #323234 / #3A3A3C / #3A3A3C | etkileşim yüzeyleri |
| border | #38383A | ayırıcı, kenarlık |
| text_primary / text_secondary / text_muted | #F5F5F7 / #9A9AA0 / #6E7681 | metin kademeleri |
| disabled_text / disabled_bg | #5A5A60 / #2A2A2D | pasif |

Semantik durum (`DURUM`, `DURUM_*`, `HATA`, `BIRINCIL`):

| Token | Koyu | Açık (hazır) | Anlam |
|---|---|---|---|
| DURUM_CALISMA | #35C987 | #14804F | çalışma, ilerleme |
| DURUM_MOLA | #4DC8C0 | #0E7F79 | mola (yumuşak camgöbeği) |
| DURUM_ASIM | #F5A623 | #B26A00 | aşım, uyarı (amber) |
| HATA | #FF453A | #D70015 | yalnız gerçek hata |
| BIRINCIL | #0A84FF | #0071E3 | yalnız birincil eylem |
| accent_btn / accent_btn_hover | #0071E3 / #1A85EC | | birincil düğme dolgusu |

Açık tema paleti uygulamada henüz uygulanmıyor; `DURUM_ACIK` ileride için hazır. Ayarlar sayfasındaki eski alanlar `AYAR_COLORS` (baslik, alan_zemin, alan_kenar) ile beslenir.

## 2. Tipografi (`TYPO`)

- Aile: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif.
- Tabular rakam (sayaç sallanmasın): "Segoe UI Variable", "Cascadia Mono", "Consolas", monospace. Sayaçta `font-variant-numeric` QSS'te yok; rakam genişliği sabit olmazsa sayaç etiketine `TYPO["family_tabular"]` verilir.
- Sayaç: 60 px, ağırlık 300 (light).
- Sayfa başlığı 20 px (semibold 600); kart başlığı 13-14 px.
- Gövde 14 (az kullanılır), etiket 13 (varsayılan), ipucu 12 px.

## 3. Boşluk, yarıçap, ölçü

- SPACING: xxs 4, xs 8, sm 12, md 16, lg 24, xl 32, xxl 48, xxxl 64; kart iç boşluğu 16, sayfa kenarı 24, bölüm arası 16, öğe arası 8.
- RADIUS: btn 8 (düğme, girdi, combobox), btn_sm 6, sm 8, md 10 (kart), lg 12, xl 16, pill 999 (yalnız ince ilerleme çubuğu; düğmede YOK).
- SIZES: halka 260 px, halka çizgisi 4, düğme yüksekliği 34 (küçük 28), combobox 32, sağ kolon 340.

## 4. Kullanım kuralları

1. Mavi yalnız birincil eylemde (Başlat, Kaydet). Dekoratif mavi yok; ilerleme çubuğu ve seçim de bunu izler.
2. Aşım asla kırmızı değil, amber (DURUM_ASIM). Kullanıcıyı suçlayan görünüm yok.
3. Kırmızı (HATA) yalnız gerçek hata: kayıt başarısız, bağlantı kopuk, veri bozuk. Tek istisna: sayaç satırındaki Durdur
   düğmesinin metni (yıkıcı eylem, kullanıcının ilk projesindeki görünüm; dolgu yok, pasifken gri).
4. BÜYÜK HARF yok. Metinler cümle düzeninde ("Mola bakiyesi", "Bugünkü dersler"), ünlem ve bağıran dil yok.
5. Çalışma yeşil, mola camgöbeği: renk durumu söyler, tek başına bilgi taşımaz; yanında metin de olur.
6. Her ekranda tek birincil (mavi) düğme; ikincil eylemler sade gri dolgu ya da `text` düğmesi.
9. Daire düğme yok; hap biçimi yalnız sayaç düğmelerinde (bölüm 0). Açıklama paragrafı yerine ipucu.
7. Metin kontrastı WCAG AA (normal metin 4.5:1); text_muted yalnız yardımcı ipucunda.
8. Gölge ve gradyan eklenmez; derinlik yüzey tonuyla verilir.

## 5. Ana ekran yerleşim taslağı (eski taslak; güncel yön için bölüm 0)

```
+--------------------------------------------------------------------------------+
| Hedef şeridi:  [#### o ## ......]  62 / 120 dk   çekirdek ✓ (30 dk)  seri 4 gün|
+--------------------------------------------------+-----------------------------+
| Öneri kartı                                      |  Mola bakiyesi              |
| Bugün ilk blok: Kimya · 20 dk                    |   12 dk     [İstersen kullan]|
| Son 7 günde %13 - küçük bir adımla başlayalım    +-----------------------------+
|                          [ Önerilenle başla ]    |  İhtiyaç hakkı     o  o     |
+--------------------------------------------------+  (kalan 2 nokta)            |
|                                                  +-----------------------------+
|                  .-----------.                   |  Bugünkü dersler            |
|                /   ders rengi  \  <- ince şerit   |  ● Kimya        25 dk       |
|               |     24:35      |  60 px light     |  ● Matematik    40 dk       |
|                \   Çalışıyorsun/                  |  ● Biyoloji      0 dk       |
|                 '-----------'                    |                             |
|                  [   Başla   ]  (tek birincil)   |                             |
|           duraklat · mola · bitir (ikincil)      |                             |
+--------------------------------------------------+-----------------------------+
```

QSS notları:
- Hedef şeridi: yükseklik ~40, zemin `bg_sidebar`, ilerleme dolgusu DURUM_CALISMA, 4 px pill çubuk; çekirdek işareti 2 px dikey çizgi (text_secondary). Seri rozeti: pill, zemin `bg_selected`, metin `text_secondary`.
- Öneri kartı: `QFrame#oneriKart` zemin `bg_sidebar`, radius 12 (RADIUS lg), padding 16, 1 px `border`. Başlık 15 px, açıklama `text_secondary` 13 px. Düğme `#primary`.
- Halka: çizim `paintEvent` içinde; iz (arka) `bg_selected`, 4 px; ilerleme yayı duruma göre DURUM_CALISMA / DURUM_MOLA / DURUM_ASIM; ders rengi halkanın dışında 2 px ince şerit. Sayaç `#timerLabel` 60 px light, tabular aile.
- Durum etiketi (`#timerSubtitle`): "Çalışıyorsun", "Moladasın", "Mola süren aşıldı" (amber). Kırmızı yok.
- Sağ kartlar: genişlik 340, aralık 16; her kart `bg_sidebar`, radius 12, başlık `#sectionTitle` (cümle düzeni). İhtiyaç hakkı: iki 10 px daire; dolu = DURUM_MOLA, boş = `bg_selected`.
- Bugünkü dersler: 8 px renk noktası + ad + süre; süre sağa hizalı, `text_secondary`.

## 6. Odak modu taslağı

Oturum başlayınca (Başla, ardından kısa 150-200 ms geçiş):

```
Normal:                                 Odak (oturum sürerken):
+--------+---------------------------+  +----------------------------------------+
| kenar  |  ana ekran + sağ kartlar  |  |                                        |
| çubuğu |                           |  |              .---------.               |
|        |                           |  |             |  24:35    |               |
+--------+---------------------------+  |              '---------'                |
                                        |            [ Duraklat ]                 |
                                        |       Esc ile odaktan çık               |
                                        +----------------------------------------+
```

- Kenar çubuğu ve sağ panel solar (opaklık 1 -> 0, sonra gizle; `QPropertyAnimation`, mantık ana_gorunum'da); halka ortalanır ve ~%15 büyür.
- Çıkış: Esc veya "Odaktan çık" metin düğmesi; oturum bitince ya da mola başlayınca otomatik çıkar. Zamanlayıcı davranışı değişmez, yalnız görünürlük.
- İsteğe bağlı mini pencere: `Qt.WindowStaysOnTopHint | Qt.Tool`, ~220x96, halkasız; sayaç 28 px light, durum rengi noktası, tek düğme (duraklat/devam). Ayarlardan açılır, varsayılan kapalı.
- Odakta renk sakin kalır: yalnız halka yayı ve sayaç; amber yalnız aşımda belirir, dikkat dağıtan animasyon yok.
- Erişilebilirlik: Esc ipucu ekranın alt ortasında `text_muted` 12 px; odak modunda da odak halkası klavye ile ulaşılabilir kalır.

Bu bölümler taslaktır; uygulama sonraki dalgada `ui/pages/ana/ana_gorunum.py` ve `yuvalar.py` içinde yapılır.
