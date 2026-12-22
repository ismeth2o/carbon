package com.opus.sayac.veri

import java.net.URLDecoder
import java.net.URLEncoder
import java.time.OffsetDateTime
import java.util.UUID

/*
 * Bulgu 5 (20 Aralık; saf Kotlin, birim testli): engel cihaz yöneticisi olmayan bir uygulamada tam kapatılamaz
 * (Zorla durdur, VPN'i kesmek, başka VPN, Özel DNS...). Asıl eksik, kırılmanın HİÇBİR YERE yansımamasıydı. Artık engel
 * etkinken olan kırılmalar telefonda kalıcı bir deftere yazılır ve sonraki eşitlemede PC'ye gönderilmek üzere sırada
 * bekler (EsitlemeIstemcisi.engelOlaylariGonder; PC alınanları onaylayınca defterden düşer).
 *
 * Protokol (PC: eklentiler/telefon_esitleme/engel_olaylari.py; telefon: WifiEsitleme.engelOlaylariGonder; eski PC'de
 * uç yok -> 404, telefon sırayı korur):
 *   POST /v2/engel-olaylari {olaylar: [{kimlik: uuid, tur: kod, an: ISO-8601, neden: "ders"|"takvim"|"elle"|null}]}
 *   -> {tamam: true, alinan: [kimlik, ...]}; kimlikle idempotent (aynı kimlik ikinci kez yazılmaz). Tek istekte en çok
 *   [EngelOlayDefteri.ISTEK_BASINA_EN_COK] olay.
 */

/** Kırılma türü; [kod] protokoldeki değer. */
enum class EngelOlayiTuru(val kod: String) {
    /** Engel etkinken uygulama kullanıcı tarafından durduruldu (Ayarlar › Zorla durdur; REASON_USER_REQUESTED). */
    ZORLA_DURDURMA("zorla_durdurma"),
    /** Engel etkinken VPN kesildi: kullanıcı VPN'i kapattı ya da başka bir VPN açıldı (VpnService.onRevoke). */
    VPN_KESILDI("vpn_kesildi"),
    /** Engel etkinken telefonda Özel DNS açıldı (süzgeç atlanır). */
    OZEL_DNS("ozel_dns"),
    /** Engel etkinken VPN izni geri alındı / başka VPN açık (durum satırı "VPN izni gerekli" / "Başka VPN açık"). */
    VPN_IZNI_YOK("vpn_izni_yok"),
    ;

    companion object {
        fun koddan(k: String): EngelOlayiTuru? = entries.firstOrNull { it.kod == k }
    }
}

/** Bir kırılma: [an] güvenli saatle (EngelMerkezi.simdi), [neden] o an engeli açık tutan neden (bilinmiyorsa null). */
data class EngelOlayi(val kimlik: String, val tur: EngelOlayiTuru, val an: OffsetDateTime, val neden: EngelNedeni?)

/**
 * Kırılma defteri: PC'ye gitmemiş olaylar (kalıcı, [AnahtarDeger] üstünde). Sınırlar: en çok [EN_COK] olay (eskiler
 * düşer), [SAKLAMA_GUN] günden eskiler atılır. Aynı tür olay [YINELEME_SN] içinde ikinci kez yazılmaz (ör. ağ değişince
 * durum satırı tekrar hesaplanır); VPN'in kesilmesi ile ardından gelen "VPN izni yok" durumu tek olaydır. Hata atmaz.
 */
class EngelOlayDefteri(private val d: AnahtarDeger, private val kimlikUret: () -> String = { UUID.randomUUID().toString() }) {
    private val kilit = Any()

    fun olaylar(): List<EngelOlayi> = synchronized(kilit) { coz(runCatching { d.hepsi()[ANAHTAR] }.gunlukle("olay.oku").getOrNull()) }

    /** Olay ekler (yinelenmiyorsa); eklendiyse olay döner. */
    fun ekle(tur: EngelOlayiTuru, an: OffsetDateTime, neden: EngelNedeni?): EngelOlayi? = synchronized(kilit) {
        val l = olaylar()
        if (l.any { grup(it.tur) == grup(tur) && Math.abs(it.an.toEpochSecond() - an.toEpochSecond()) < YINELEME_SN }) return null
        val o = EngelOlayi(kimlikUret(), tur, an, neden)
        yaz(saklananlar(l + o, an))
        o
    }

    /** PC'nin aldığı olaylar defterden düşer. */
    fun gonderildi(kimlikler: Collection<String>) = synchronized(kilit) {
        if (kimlikler.isEmpty()) return@synchronized
        val k = kimlikler.toSet()
        yaz(olaylar().filterNot { it.kimlik in k })
    }

    /** Sıradaki gönderim (en eskiden; en çok [ISTEK_BASINA_EN_COK]). */
    fun gonderilecek(): List<EngelOlayi> = olaylar().sortedBy { it.an.toInstant() }.take(ISTEK_BASINA_EN_COK)

    /**
     * Android'in kullanıcı kapanışlarını işler ([zorlaDurdurmaOlaylari]): engel etkinken olanlar [ZORLA_DURDURMA] olarak
     * yazılır ([an]: duvar saati ms -> olay anı ve o anki neden). Son işlenen an kalıcı tutulur. Yazılan olay sayısı.
     */
    fun zorlaDurdurmalariIsle(
        kapanislar: List<SurecKapanisi>, etkindi: (Long) -> Boolean, an: (Long) -> Pair<OffsetDateTime, EngelNedeni?>,
    ): Int = synchronized(kilit) {
        val son = runCatching { d.hepsi()[SON_ZORLA]?.toLongOrNull() }.gunlukle("olay.son_zorla_oku").getOrNull()
        val (olaylar, yeniSon) = zorlaDurdurmaOlaylari(kapanislar, son, etkindi)
        var n = 0
        for (ms in olaylar) {
            val (t, neden) = an(ms)
            if (ekle(EngelOlayiTuru.ZORLA_DURDURMA, t, neden) != null) n++
        }
        if (yeniSon != son) runCatching { d.yaz(SON_ZORLA, yeniSon?.toString()) }.gunlukle("olay.son_zorla_yaz")
        n
    }

    private fun yaz(l: List<EngelOlayi>) {
        runCatching { d.yaz(ANAHTAR, if (l.isEmpty()) null else kodla(l)) }.gunlukle("olay.yaz")
    }

    companion object {
        const val ANAHTAR = "engel_olaylari"
        /** İşlenmiş son kullanıcı kapanışı (Android ApplicationExitInfo zamanı, ms). */
        const val SON_ZORLA = "son_zorla_durdurma"
        const val EN_COK = 100
        const val SAKLAMA_GUN = 60L
        const val YINELEME_SN = 60L
        const val ISTEK_BASINA_EN_COK = 50

        /** Aynı eylemin iki belirtisi tek olay sayılır (VPN kesildi -> durum "VPN izni yok"). */
        private fun grup(t: EngelOlayiTuru) = if (t == EngelOlayiTuru.VPN_IZNI_YOK) EngelOlayiTuru.VPN_KESILDI else t

        fun saklananlar(l: List<EngelOlayi>, simdi: OffsetDateTime): List<EngelOlayi> {
            val sinir = simdi.minusDays(SAKLAMA_GUN).toInstant()
            return l.filter { it.an.toInstant().isAfter(sinir) }.sortedBy { it.an.toInstant() }.takeLast(EN_COK)
        }

        private fun e(s: String) = URLEncoder.encode(s, "UTF-8")
        private fun c(s: String) = URLDecoder.decode(s, "UTF-8")

        fun kodla(l: List<EngelOlayi>): String =
            l.joinToString("\n") { "${e(it.kimlik)},${it.tur.kod},${it.an},${it.neden?.name ?: ""}" }

        /** Bozuk satır atlanır. */
        fun coz(k: String?): List<EngelOlayi> = k?.takeIf { it.isNotEmpty() }?.split('\n')?.mapNotNull { s ->
            runCatching {
                val a = s.split(',')
                if (a.size != 4) return@runCatching null
                val tur = EngelOlayiTuru.koddan(a[1]) ?: return@runCatching null
                val neden = a[3].takeIf { it.isNotEmpty() }?.let { n -> EngelNedeni.entries.firstOrNull { it.name == n } }
                EngelOlayi(c(a[0]), tur, OffsetDateTime.parse(a[2]), neden)
            }.getOrNull()
        } ?: emptyList()
    }
}

/**
 * Zorla durdurma kırılmaları (saf): Android'in kullanıcı kapanışlarından ([SurecKapanisi.kullaniciDurdurdu]) [sonIslenenMs]'den
 * sonra olan ve o anda engelin etkin olduğu ([etkindi]: duvar saati ms -> etkin mi) olanlar. İlk kez (kayıt yok,
 * [sonIslenenMs] null) eski kapanışlar yalnız işlenmiş sayılır. Sonuç: (olay anları, yeni son işlenen).
 */
fun zorlaDurdurmaOlaylari(
    kapanislar: List<SurecKapanisi>, sonIslenenMs: Long?, etkindi: (Long) -> Boolean,
): Pair<List<Long>, Long?> {
    val kullanici = kapanislar.filter { it.kullaniciDurdurdu }.map { it.zamanMs }
    val enYeni = (kullanici + listOfNotNull(sonIslenenMs)).maxOrNull()
    // Hiç kapanış yoksa da işaret (0) yazılır: yoksa bundan sonraki İLK zorla durdurma "eski kapanış" sanılıp kaybolurdu.
    if (sonIslenenMs == null) return emptyList<Long>() to (enYeni ?: 0L)
    val yeni = kullanici.filter { it > sonIslenenMs }.sorted()
    return yeni.filter { runCatching { etkindi(it) }.gunlukle("olay.etkindi").getOrDefault(false) } to enYeni
}

/**
 * Durum satırı engeli kırılan bir hâle GEÇTİ mi (saf): engel etkinken ([etkin]) durum [onceki]'den [yeni]'ye Özel DNS /
 * VPN izni yok / başka VPN olarak değiştiyse olay türü, değilse null. [onceki] null (süreç yeni açıldı, önceki durum
 * bilinmiyor): olay yazılmaz; her süreç açılışında aynı kırık durum yeniden yazılmasın.
 */
fun durumKirilmasi(onceki: EngelDurumu?, yeni: EngelDurumu, etkin: Boolean): EngelOlayiTuru? {
    if (!etkin || onceki == null || onceki == yeni) return null
    if (onceki is EngelDurumu.BaskaVpnAcik && yeni is EngelDurumu.BaskaVpnAcik) return null
    return when (yeni) {
        EngelDurumu.OzelDnsAcik -> EngelOlayiTuru.OZEL_DNS
        EngelDurumu.VpnIzniYok, is EngelDurumu.BaskaVpnAcik -> EngelOlayiTuru.VPN_IZNI_YOK
        is EngelDurumu.Hazir -> null
    }
}
