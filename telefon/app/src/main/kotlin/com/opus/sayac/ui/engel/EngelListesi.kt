package com.opus.sayac.ui.engel

import com.opus.sayac.ui.kadarMetni
import com.opus.sayac.ui.saatteMetni
import com.opus.sayac.ui.sayacMetni
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.SiteHedefi
import java.time.Duration
import java.time.OffsetDateTime
import java.util.Locale

/*
 * Engel sekmesinin SALT OKUNUR liste görünümü (spec-T2 §3). Düzenleme PC'de yapılır; telefon PC'nin
 * `GET /v1/engel` önbelleğini ve site hedeflerini (telefonda/bilgisayarda) gösterir. Saf Kotlin.
 */

/** Cihaz yarımının görünümü. KISMI yalnız grup satırında (bazı sitelerde açık). */
enum class CihazHali { ACIK, KAPALI, KISMI }

data class SiteSatiri(val alan: String, val telefon: CihazHali, val bilgisayar: CihazHali) {
    /** İki yarım da kapalı: site duraklatılmış (ad soluk). */
    val duraklatildi get() = telefon == CihazHali.KAPALI && bilgisayar == CihazHali.KAPALI
}

data class GrupSatiri(val kimlik: String, val ad: String, val siteler: List<SiteSatiri>) {
    /** Grupta listede site varsa grup seçili sayılır (seçim PC'de yapılır). */
    val secili get() = siteler.isNotEmpty()
    val telefon get() = ozet(siteler.map { it.telefon })
    val bilgisayar get() = ozet(siteler.map { it.bilgisayar })
}

data class EngelListesi(val gruplar: List<GrupSatiri>, val kendi: List<SiteSatiri>)

private fun ozet(l: List<CihazHali>): CihazHali = when {
    l.isEmpty() || l.all { it == CihazHali.KAPALI } -> CihazHali.KAPALI
    l.all { it == CihazHali.ACIK } -> CihazHali.ACIK
    else -> CihazHali.KISMI
}

/**
 * [bilgi] null: PC'den hiç liste gelmedi. Bir sitenin cihaz bayrağı, alan adlarından biri için [hedefler]
 * içinde kayıt varsa oradan okunur; kayıt yoksa iki cihazda da engelli sayılır (PC listesinin varsayılanı).
 */
fun engelListesi(bilgi: EngelBilgisi?, hedefler: List<SiteHedefi>): EngelListesi {
    if (bilgi == null) return EngelListesi(emptyList(), emptyList())
    val hedefHaritasi = hedefler.associateBy { it.alan.lowercase(Locale.ROOT) }
    fun satir(alanlar: List<String>, ad: String): SiteSatiri {
        val h = alanlar.firstNotNullOfOrNull { hedefHaritasi[it.lowercase(Locale.ROOT)] }
        fun hal(b: Boolean) = if (b) CihazHali.ACIK else CihazHali.KAPALI
        return SiteSatiri(ad, hal(h?.telefonda ?: true), hal(h?.bilgisayarda ?: true))
    }
    fun gorunenAd(alanlar: List<String>, ad: String) = alanlar.firstOrNull() ?: ad
    val grupAdlari = bilgi.gruplar.associate { it.kimlik to it.ad }
    val gruplu = bilgi.siteler.filter { it.grup != null }.groupBy { it.grup!! }
    // Sıra: PC'nin grup sırası, sonra listede olup grup tanımı gelmeyenler.
    val kimlikler = bilgi.gruplar.map { it.kimlik } + (gruplu.keys - bilgi.gruplar.map { it.kimlik }.toSet())
    val gruplar = kimlikler.map { k ->
        GrupSatiri(k, grupAdlari[k] ?: k, gruplu[k].orEmpty().map { satir(it.alanlar, gorunenAd(it.alanlar, it.ad)) })
    }
    val kendi = bilgi.siteler.filter { it.grup == null }.map { satir(it.alanlar, gorunenAd(it.alanlar, it.ad)) }
    return EngelListesi(gruplar, kendi)
}

/** Telefonun DNS süzgecine verilecek alan adları: hedef kaydı yoksa ya da telefonda=true ise. */
fun telefonAlanlari(bilgi: EngelBilgisi, hedefler: List<SiteHedefi>): Set<String> {
    val h = hedefler.associateBy { it.alan.lowercase(Locale.ROOT) }
    return bilgi.siteler.flatMap { s ->
        val telefonda = s.alanlar.firstNotNullOfOrNull { h[it.lowercase(Locale.ROOT)] }?.telefonda ?: true
        if (telefonda) s.alanlar.map { it.lowercase(Locale.ROOT) } else emptyList()
    }.toSet()
}

/** Engel kartı: başlık + alt satır (spec-T2 §3). */
fun engelKartMetni(d: EngelDurumu, simdi: OffsetDateTime): Pair<String, String> {
    val acik = d is EngelDurumu.Hazir && d.acik
    if (d is EngelDurumu.BaskaVpnAcik && d.engelBekliyor) return "Engel çalışmıyor" to "Başka bir VPN açık"
    if (d is EngelDurumu.BaskaVpnAcik || (d is EngelDurumu.Hazir && !d.acik && d.baskaVpn))
        return "Engel kapalı" to "Başka bir VPN açık, ona dokunulmuyor"
    if (!acik) return "Engel kapalı" to "Süre seç, sonra aç"
    val baslik = if ((d as EngelDurumu.Hazir).neden == EngelNedeni.TAKVIM) "Saatli engel açık" else "Engel açık"
    val bitis = d.bitis ?: return baslik to suresizMetni(d)
    val kalan = maxOf(0L, Duration.between(simdi, bitis).seconds)
    return baslik to "${sayacMetni(kalan)} kaldı · ${saatteMetni(bitis)} kapanır"
}

/** Bitişi olmayan açık engelin alt satırı: ders nedeni sürüyorsa ders bitince kalkar. */
fun suresizMetni(d: EngelDurumu.Hazir): String = when (d.neden) {
    EngelNedeni.DERS -> "Ders bitene kadar"
    EngelNedeni.TAKVIM -> "Saatli engel bitene kadar"
    else -> "Sen kapatana kadar"
}

/** Kurulum uyarısı (öncelik sırası EngelDurumu'nda). null: uyarı yok. */
enum class KurulumUyarisi(val metin: String, val tus: String) {
    VPN_IZNI("VPN izni gerekli", "İzin ver"),
    OZEL_DNS("Özel DNS açık: engel atlanır", "Düzelt"),
    /** Engel kapalı: bilgi. Android'de aynı anda tek VPN çalışır; engel açılırsa diğeri kapanır. */
    BASKA_VPN("Engeli açarsan diğer VPN kapanır. Telefonda aynı anda tek VPN çalışabilir.", "Ayarlar"),
    BASKA_VPN_ENGELLIYOR("Engelin çalışması için diğer VPN'i kapat", "Ayarlar"),
}

fun kurulumUyarisi(d: EngelDurumu): KurulumUyarisi? = when (d) {
    EngelDurumu.VpnIzniYok -> KurulumUyarisi.VPN_IZNI
    EngelDurumu.OzelDnsAcik -> KurulumUyarisi.OZEL_DNS
    is EngelDurumu.BaskaVpnAcik -> if (d.engelBekliyor) KurulumUyarisi.BASKA_VPN_ENGELLIYOR else KurulumUyarisi.BASKA_VPN
    is EngelDurumu.Hazir -> if (!d.acik && d.baskaVpn) KurulumUyarisi.BASKA_VPN else null
}

/** Ayarlar'daki "Engel" satırının değeri. */
fun engelAyarMetni(d: EngelDurumu): String = when (d) {
    is EngelDurumu.Hazir -> when {
        !d.acik -> "Kapalı"
        d.bitis != null -> "Açık · ${kadarMetni(d.bitis)}"
        else -> "Açık"
    }
    else -> "Kurulum gerekli"
}
