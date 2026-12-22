package com.opus.sayac.engel

/*
 * Uygulama içi engel (Erişilebilirlik servisi) kuralları. Saf Kotlin: birim testte denenir.
 * VPN/DNS süzgeci bütün bir siteyi keser; YouTube Shorts ya da Instagram Reels gibi bölümler ana uygulamayla aynı
 * sunucudan geldiği için DNS ile ayrılamaz. Bu yüzden ders/engel sürerken o bölüm ekranda görününce geri çıkılır.
 *
 * Görünüm kimlikleri uygulamaların iç adlarıdır; uygulama güncellenince değişebilir. Liste burada tutulur ve
 * `res/xml/uygulama_ici_engel.xml` içindeki `packageNames` ile aynı olmalıdır (servis yalnız bu paketleri görür).
 *
 * Kapsam:
 *  - Uygulamada: YouTube Shorts (ReVanced/Vanced dahil), Instagram Reels, TikTok (Lite dahil; bütünüyle).
 *  - Tarayıcıda: YouTube Shorts, Instagram Reels ve Facebook Reels sayfaları. DNS süzgeci bunları ayıramaz (aynı
 *    alan adı); yaygın tarayıcıların adres çubuğundaki adres [ADRES_YOLLARI] ile karşılaştırılır. Adres yalnız bellekte
 *    karşılaştırılır, saklanmaz. Adres çubuğu kimliği bilinmeyen tarayıcı kapsam dışıdır.
 *  - Kapsam dışı (bilerek): Instagram Lite ve Facebook uygulaması. Reels bölümleri ayırt edilebilir görünüm kimliği
 *    sunmuyor (Lite kendi çizimini yapar); bütün uygulamayı kapatmak mesajlaşmayı da keserdi, bu bir ürün kararıdır.
 *    Site engel listesindeyse VPN süzgeci ikisini de bütünüyle keser.
 */

/**
 * GERI: geri tuşu. OPUS_AC: Opus'u öne getirir (ana ekran tuşu YouTube'u küçük pencereye/PiP'e düşürür, bu
 * yüzden kullanılmaz; Opus "kullanıcı ayrıldı" işareti olmadan açılır, uygulama kendini küçültemez).
 * PIP_KAPAT: küçük pencereyi (resim içinde resim) kapatır. ODAKLA_GERI: bölünmüş ekran / yüzen pencerede o
 * pencereye odaklanıp geri.
 */
enum class IcerikEylemi { GERI, OPUS_AC, PIP_KAPAT, ODAKLA_GERI }

/** Ekrandaki bir uygulama penceresinin bu karar için gereken özeti. */
data class PencereDurumu(
    /** Pencere odakta (tam ekran ya da bölünmüş ekranda seçili yarı). */
    val etkin: Boolean,
    /** Resim içinde resim (küçük pencere). */
    val pip: Boolean,
)

data class IcerikKurali(
    val ad: String,
    val paket: String,
    /** Bölümün ekranda olduğunu gösteren görünüm kimlikleri (kısa ad, `paket:id/` öneki olmadan). Boş: tüm uygulama. */
    val gorunumler: List<String>,
    val eylem: IcerikEylemi,
    /**
     * Yeniden paketlenmiş istemcilerde (ReVanced, Vanced) kaynak tablosu çoğu zaman özgün paket adını korur; görünüm
     * kimliği o zaman `özgün:id/ad` olarak görünür. Verilirse kimlikler her iki önekle de aranır.
     */
    val kaynakPaketi: String? = null,
    /**
     * Boş değilse adres kuralı (tarayıcı): [gorunumler] adres çubuğunun kimlikleridir ve kural yalnız oradaki adres bu
     * yollardan biriyle başlıyorsa eşleşir ([UygulamaIciKurallar.adresEngelli]).
     */
    val adresYollari: List<String> = emptyList(),
) {
    val tumUygulama: Boolean get() = gorunumler.isEmpty()
    val adresKurali: Boolean get() = adresYollari.isNotEmpty()
    fun tamKimlikler(): List<String> =
        listOfNotNull(paket, kaynakPaketi?.takeIf { it != paket }).flatMap { p -> gorunumler.map { "$p:id/$it" } }
}

object UygulamaIciKurallar {
    /**
     * Tarayıcıda engellenen sayfalar (şema ve "www." / "m." öneki atılmış adresin başı). Tarayıcıda geri tuşu sayfadan
     * çıkarır; siteler bütünüyle açık kalır.
     */
    val ADRES_YOLLARI: List<String> = listOf(
        "youtube.com/shorts", "instagram.com/reels", "instagram.com/reel/", "facebook.com/reel",
    )

    private const val TARAYICI_ADI = "Tarayıcıda Shorts/Reels"

    /**
     * Tarayıcılar ve adres çubuklarının görünüm kimlikleri. Chrome ailesi (Chrome, Edge, Brave) aynı kimliği kullanır.
     * Mi Tarayıcı ve Opera kimlikleri gerçek telefonda doğrulanmalı (yanlış kimlik yalnız eşleşmez, zarar vermez).
     */
    val TARAYICILAR: List<Pair<String, List<String>>> = listOf(
        "com.android.chrome" to listOf("url_bar"),
        "com.microsoft.emmx" to listOf("url_bar"),
        "com.brave.browser" to listOf("url_bar"),
        "com.sec.android.app.sbrowser" to listOf("location_bar_edit_text"),
        "org.mozilla.firefox" to listOf("mozac_browser_toolbar_url_view"),
        "com.opera.browser" to listOf("url_field"),
        "com.mi.globalbrowser" to listOf("url", "url_bar"),
    )

    /**
     * Adres çubuğundaki metin engellenen bir sayfa mı: küçük harfe çevrilir, şema ("https://") ve "www.", "m.",
     * "mobile." öneki atılır; kalan [yollar]dan biriyle başlıyorsa true. Arama metni ya da başka alan adı eşleşmez.
     */
    fun adresEngelli(metin: String, yollar: List<String> = ADRES_YOLLARI): Boolean {
        var a = metin.trim().lowercase()
        a = a.removePrefix("https://").removePrefix("http://")
        for (onek in listOf("www.", "m.", "mobile.")) if (a.startsWith(onek)) { a = a.removePrefix(onek); break }
        return yollar.any { a.startsWith(it) }
    }

    private const val YOUTUBE = "com.google.android.youtube"
    private val SHORTS_KIMLIKLERI =
        listOf("reel_recycler", "reel_player_page_container", "reel_watch_player", "reel_progress_bar")

    /**
     * YouTube'un yeniden paketlenmiş istemcileri (ReVanced, ReVanced Extended, eski Vanced). Aynı Shorts ekranı;
     * yalnız paket adı farklı. Gerçek telefonda doğrulanmalı (kimlik öneki).
     */
    val YOUTUBE_ISTEMCILERI: List<String> =
        listOf("app.revanced.android.youtube", "app.rvx.android.youtube", "com.vanced.android.youtube")

    val TUMU: List<IcerikKurali> = listOf(
        IcerikKurali("YouTube Shorts", YOUTUBE, SHORTS_KIMLIKLERI, IcerikEylemi.GERI),
    ) + YOUTUBE_ISTEMCILERI.map { p ->
        IcerikKurali("YouTube Shorts", p, SHORTS_KIMLIKLERI, IcerikEylemi.GERI, kaynakPaketi = YOUTUBE)
    } + listOf(
        IcerikKurali(
            "Instagram Reels", "com.instagram.android",
            listOf("clips_viewer_view_pager", "clips_viewer_container", "clips_video_container"),
            IcerikEylemi.GERI,
        ),
        IcerikKurali("TikTok", "com.zhiliaoapp.musically", emptyList(), IcerikEylemi.OPUS_AC),
        IcerikKurali("TikTok", "com.ss.android.ugc.trill", emptyList(), IcerikEylemi.OPUS_AC),
        // TikTok Lite: TikTok gibi bütünüyle (yalnız ders/engel sürerken).
        IcerikKurali("TikTok", "com.zhiliaoapp.musically.go", emptyList(), IcerikEylemi.OPUS_AC),
    ) + TARAYICILAR.map { (paket, kimlikler) ->
        IcerikKurali(TARAYICI_ADI, paket, kimlikler, IcerikEylemi.GERI, adresYollari = ADRES_YOLLARI)
    }

    val PAKETLER: Set<String> = TUMU.map { it.paket }.toSet()

    /** Kullanıcıya gösterilen kısa liste ("YouTube Shorts, Instagram Reels, TikTok"). */
    val ADLAR: String = TUMU.map { it.ad }.distinct().joinToString(", ")

    /**
     * Ön plandaki [paket] için engellenecek kural (yoksa null). [aktif] false (ders/engel yok) ise hep null.
     * [gorunuyor]: tam görünüm kimliği ekranda görünür bir düğüm olarak var mı. [metinleri]: o kimlikteki görünür
     * düğümlerin metinleri (yalnız adres kuralları, yani tarayıcının adres çubuğu için sorulur).
     */
    fun karar(
        paket: String?, aktif: Boolean, metinleri: (String) -> List<String> = { emptyList() },
        gorunuyor: (String) -> Boolean,
    ): IcerikKurali? {
        if (!aktif || paket == null || paket !in PAKETLER) return null
        return TUMU.firstOrNull { k ->
            k.paket == paket && when {
                k.tumUygulama -> true
                k.adresKurali -> k.tamKimlikler().any { id -> metinleri(id).any { adresEngelli(it, k.adresYollari) } }
                else -> k.tamKimlikler().any(gorunuyor)
            }
        }
    }

    /**
     * Uygulanacak eylem (tam ekran, odaktaki pencere). Geri tuşu bölümü kapatamadıysa (kısa sürede aynı kural yeniden
     * yakalandı) Opus öne getirilir: bazı uygulamalarda geri, bir önceki Shorts videosuna gider.
     */
    fun eylemSec(kural: IcerikKurali, oncekiKural: IcerikKurali?, oncekiMs: Long, simdiMs: Long): IcerikEylemi =
        eylemSec(kural, PencereDurumu(etkin = true, pip = false), oncekiKural, oncekiMs, simdiMs)

    /**
     * Pencerenin hâline göre eylem: küçük pencere (PiP) kapatılır; odakta olmayan pencerede (bölünmüş ekran, yüzen
     * pencere) önce odaklanıp geri, yetmezse Opus öne gelir. Hiçbir durumda ana ekran tuşu kullanılmaz (YouTube onu
     * "küçült" sayıp videoyu küçük pencerede oynatmayı sürdürür).
     */
    fun eylemSec(
        kural: IcerikKurali, pencere: PencereDurumu, oncekiKural: IcerikKurali?, oncekiMs: Long, simdiMs: Long,
        oncekiEylem: IcerikEylemi? = null,
    ): IcerikEylemi {
        if (pencere.pip) return IcerikEylemi.PIP_KAPAT
        val tekrar = oncekiKural == kural && simdiMs - oncekiMs < TEKRAR_MS
        // Tekrarda Opus öne getirilir; o da yetmediyse (Xiaomi'de "arka planda açılır pencere" izni yoksa öne getirme
        // sessizce yutulur) sıradaki deneme geri tuşudur: ikisi dönüşümlü denenir, hiçbir zaman tek yolda takılmaz.
        if (tekrar) return if (oncekiEylem == IcerikEylemi.OPUS_AC) IcerikEylemi.GERI else IcerikEylemi.OPUS_AC
        return if (!pencere.etkin && kural.eylem == IcerikEylemi.GERI) IcerikEylemi.ODAKLA_GERI else kural.eylem
    }

    /**
     * Ekrandaki pencerelerden engellenecek olanı seçer (önce küçük pencere, sonra odaktaki, sonra diğerleri).
     * [eslesir]: o pencerede kuralın görünüm kimliği var mı (küçük pencerede görünürlük aranmaz: ölçek küçüktür).
     */
    fun <P> pencereSec(
        pencereler: List<P>, aktif: Boolean, paketi: (P) -> String?, durumu: (P) -> PencereDurumu,
        eslesir: (P, String) -> Boolean,
        metinleri: (P, String) -> List<String> = { _, _ -> emptyList() },
    ): Pair<P, IcerikKurali>? {
        if (!aktif) return null
        val sirali = pencereler.sortedBy { p -> durumu(p).let { if (it.pip) 0 else if (it.etkin) 1 else 2 } }
        for (p in sirali) {
            val k = karar(paketi(p), true, metinleri = { kimlik -> metinleri(p, kimlik) }) { kimlik -> eslesir(p, kimlik) }
                ?: continue
            return p to k
        }
        return null
    }

    /**
     * Uygulama içi engel açık mı: telefonda ders sürüyor ya da engel MANTIKSAL olarak etkin (elle, ders, PC kirası).
     * VPN'in sağlığına (izin geri alındı, Özel DNS açıldı, başka VPN) BAĞLI DEĞİLDİR: VPN'i kapatmak site engelini
     * düşürür ama Shorts/Reels engelini de düşürmemeli (yoksa PC'deki ders sırasında VPN'i kapatan kaçardı).
     */
    fun aktifMi(dersSuruyor: Boolean, engelEtkin: Boolean, engelKartiAcik: Boolean): Boolean =
        dersSuruyor || engelEtkin || engelKartiAcik

    /** Geri çıkarken gösterilen kısa not: saatli engel (ders yokken) kendi adıyla, diğerleri "Ders sürüyor". */
    fun uyariMetni(kuralAdi: String, saatliEngel: Boolean): String =
        if (saatliEngel) "Saatli engel açık: $kuralAdi şimdilik kapalı" else "Ders sürüyor: $kuralAdi şimdilik kapalı"

    /** Bir eylemden sonra pencereler bu aralıklarla yeniden taranır (küçük pencereye kaçış, hızlı yeniden açma). */
    val TAKIP_MS: List<Long> = listOf(400, 900, 1_600, 2_500, 4_000)

    /** Aynı kural bu süre içinde yeniden yakalanırsa geri yetmemiş sayılır. */
    const val TEKRAR_MS = 2_000L

    /**
     * İki eylem arasında en az bu kadar beklenir (eylem sonrası gelen olaylar yeniden tetiklemesin). Bu sürede gelen
     * olaylar atılmaz: süre bitince bir tarama ertelenir, böylece hızlı yeniden açma kaçmaz.
     */
    const val BEKLEME_MS = 700L
}
