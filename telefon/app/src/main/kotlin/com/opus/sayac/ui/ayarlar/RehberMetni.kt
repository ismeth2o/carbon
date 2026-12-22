package com.opus.sayac.ui.ayarlar

/*
 * Ayarlar'daki rehber, lisans ve güncelleme metinleri (saf veri; Compose'suz). Ayrı dosyada: Android'siz birim testleri
 * gerçek metinleri sınasın (eskiden test düzeneği bu metinlerin elle kopyasını kullanıyordu).
 */

/** Rehberin bir başlığı: [baslik] ve paragraf / madde satırları. Saf veri (birim testli). */
data class RehberBolumu(val baslik: String, val satirlar: List<String>)

/** Uygulama rehberi: özellikler ve nasıl etkinleştirildikleri, yeni kullanıcı için sırayla. */
val REHBER: List<RehberBolumu> = listOf(
    RehberBolumu(
        "Carbon ne yapar?",
        listOf(
            "Ders çalışma süreni sayar, bilgisayardaki Carbon uygulamasıyla eşitler ve dikkat dağıtan siteleri, " +
                "kısa videoları senin belirlediğin saatlerde kapatır.",
            "Telefon tek başına da çalışır; bilgisayarla eşleşince dersler, program ve saatli engel ortak olur.",
        ),
    ),
    RehberBolumu(
        "1. Bilgisayarla eşleştir",
        listOf(
            "Bilgisayarda Carbon'u aç: Ayarlar › Eklentiler › Telefon kartında eşleştirmeyi başlat.",
            "Telefonda Ayarlar › Bilgisayar › Bilgisayarı eşle'ye dokun. Telefon 6 haneli bir kod gösterir; bu kodu " +
                "bilgisayardaki karta yaz.",
            "Telefon ve bilgisayar aynı Wi-Fi'dayken eşitleme kendiliğinden olur. Bilgisayarın IP adresi değişse de " +
                "telefon onu yeniden bulur.",
        ),
    ),
    RehberBolumu(
        "2. Ders sayacı",
        listOf(
            "Ana sayfada dersini seçip Başla'ya dokun. Mola ve bitiş de aynı yerden.",
            "Biten dersler bilgisayara gönderilir; Wi-Fi yoksa sırada bekler, bağlanınca gider.",
            "Bildirim ve ana ekran aracı (widget) süreyi gösterir. Uygulamayı zorla durdurursan sayaç duraklar.",
        ),
    ),
    RehberBolumu(
        "3. Telefonda engel (siteler)",
        listOf(
            "Ayarlar › Telefonda engel › VPN izni: bir kez izin ver. Engel yalnız alan adı sorgularını (DNS) süzer; " +
                "diğer trafiğine dokunmaz.",
            "Özel DNS kapalı olmalı: açıkken engel atlanır. Ayarlar'da durumu görürsün.",
            "Engel sürerken bilinen genel DNS sunucularına (ör. 8.8.8.8, 1.1.1.1) giden sorgular da süzülür, şifreli " +
                "DNS'e (DoH/DoT) bağlanmaları kesilir. Yine de tam koruma değildir: listede olmayan bir sunucuyla kendi " +
                "şifreli DNS'ini kuran bir uygulama ya da başka bir VPN engeli aşabilir.",
            "Pil kısıtlaması: Kısıtlamasız seç ki telefon engeli arka planda durdurmasın.",
        ),
    ),
    RehberBolumu(
        "4. Shorts ve Reels engeli (Erişilebilirlik)",
        listOf(
            "Telefonun Ayarlar › Erişilebilirlik bölümünde Carbon'u aç. Ders ya da engel sürerken " +
                "YouTube Shorts, Instagram Reels ve TikTok ekranlarını, tarayıcıda da Shorts ve Reels sayfalarını kapatır.",
            "Carbon ekrandakileri yalnız bu ekranları tanımak için kullanır (tarayıcıda yalnız adres çubuğunu); " +
                "saklamaz ve hiçbir yere göndermez.",
            "Xiaomi telefonlarda: Otomatik başlatma'yı aç, pil tasarrufunda Kısıtlama yok seç. USB hata ayıklamayı " +
                "kapatınca telefon bazı izinleri kapatabilir; o zaman yeniden aç.",
        ),
    ),
    RehberBolumu(
        "5. Saatli engel",
        listOf(
            "Engel sekmesi › Saatli engel › Saat ekle: gün ve saatleri seç. Engel o saatlerde kendiliğinden açılır, " +
                "bilgisayar kapalı olsa da.",
            "Saat eklemek için Wi-Fi gerekmez; eklediğin saat hemen geçerli olur.",
            "Eklediğin saati ilk 5 dakika değiştirebilir ya da kaldırabilirsin (yanlışlık payı). Telefonun saatini " +
                "değiştirmek ya da telefonu yeniden başlatmak bu süreyi uzatmaz.",
            "5 dakikadan sonra saat kesinleşir ve bilgisayara da eklenir. Kaldırmak ya da kısaltmak ancak ertesi gece " +
                "yarısından itibaren geçerli olur.",
            "Telefondan kaldırmak için bilgisayarda Ayarlar › Eklentiler › Telefon'da program düzenleme iznini açman " +
                "gerekir (sonra bilgisayar uygulamasını yeniden başlat).",
            "Günde bir kez acil hakkın var: Engeli bugün durdur. Yarın kendiliğinden geri gelir.",
        ),
    ),
    RehberBolumu(
        "6. Program",
        listOf(
            "Program sekmesi haftalık ders planını gösterir. Telefondan düzenlemek için bilgisayarla aynı Wi-Fi'da " +
                "olmalısın ve program düzenleme izni açık olmalı.",
            "Ayarlar › Planlı saatler › Ders saatinden önce hatırlat açıkken planlı saatten ~15 dk önce bildirim gelir.",
        ),
    ),
    RehberBolumu(
        "7. Görünüm ve güncelleme",
        listOf(
            "Ayarlar › Görünüm: Aydınlık, Karanlık ya da Sistem.",
            "Ayarlar › Sürümü güncelle: en yeni sürümü indirip Android'in kendi kurulum ekranıyla kurarsın. " +
                "Android, güncellemeyi yalnız aynı imzalı uygulamanın üzerine kurar.",
        ),
    ),
    RehberBolumu(
        "Gizlilik",
        listOf(
            "Verilerin telefonda ve kendi bilgisayarında kalır. Eşitleme yalnız aynı Wi-Fi'daki eşleşmiş bilgisayarla, " +
                "şifreli olarak yapılır. Carbon'un kendi sunucusu yoktur; ders verilerin başka bir yere gönderilmez.",
        ),
    ),
)

/** Bir lisans satırı: bileşen, sürüm, lisans. */
data class LisansSatiri(val ad: String, val surum: String, val lisans: String)

/** Telefon uygulamasına giren üçüncü taraf bileşenler (gradle/libs.versions.toml ile aynı; THIRD_PARTY_LICENSES.md). */
val LISANSLAR: List<LisansSatiri> = listOf(
    LisansSatiri("Jetpack Compose (ui, foundation, material3)", "BOM 2026.09.00", "Apache License 2.0"),
    LisansSatiri("AndroidX Activity Compose", "1.12.4", "Apache License 2.0"),
    LisansSatiri("Kotlin standart kitaplığı", "2.5.0", "Apache License 2.0"),
    LisansSatiri("kotlinx.coroutines", "1.11.0", "Apache License 2.0"),
)

/** Carbon'un kendi lisansı (depo kökündeki LICENSE). */
const val PROJE_LISANSI = "Carbon özgür yazılımdır: GNU Affero Genel Kamu Lisansı 3.0 (AGPL-3.0) ile dağıtılır. Kullanabilir, " +
    "değiştirebilir ve paylaşabilirsin; değiştirip başkalarına verirsen ya da ağ üzerinden sunarsan kaynak kodunu da aynı " +
    "lisansla açman gerekir. Garanti yoktur. Tam metin: https://www.gnu.org/licenses/agpl-3.0.html"

const val APACHE_OZETI = "Apache License 2.0: kullanma, değiştirme ve dağıtma serbesttir. Dağıtırken lisans metni ve " +
    "telif bildirimleri korunur, değiştirilen dosyalar belirtilir. Tam metin: https://www.apache.org/licenses/LICENSE-2.0"

/** Güncelleme sayfası (bu deponun son telefon sürümü). Telefonda GitHub'a giriş yapılmış olmalı (depo gizli). */
const val GUNCELLEME_ADRESI = "https://github.com/ismeth2o/carbon/releases/latest"
