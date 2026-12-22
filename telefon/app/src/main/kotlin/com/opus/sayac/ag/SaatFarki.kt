package com.opus.sayac.ag

/*
 * Saat farkı teşhisi. Telefon ile PC saati 60 sn'den fazla farklıysa PC isteği reddeder; anahtarla
 * doğrulanmış istekte cevap boş değil, şifresiz `401 {"hata":"saat","pc_zaman":<epoch sn>}` olur (kimlik.py SAAT).
 * Bu cevap DOĞRULANAMAZ (mühürsüz): YALNIZ kullanıcıya gerçek nedeni söylemek için kullanılır; kimlik kararı, telefon
 * saati ya da istek zamanı buna göre DEĞİŞTİRİLMEZ. Saf Kotlin (JVM birim testleri koşar).
 */
internal object SaatFarki {
    /** `AgSonucu.Hata.ayrinti` öneki: "saat:<telefon - PC sn>" (tür YETKISIZ kalır; eski ekranlar yine çalışır). */
    const val ONEK = "saat:"

    /** pc_zaman makul aralıkta mı (2000-01-01 .. 2100-01-01); değilse yok sayılır. */
    private const val EN_ERKEN = 946_684_800L
    private const val EN_GEC = 4_102_444_800L
    private const val EN_BUYUK_GOVDE = 256

    /**
     * 401 cevabı saat farkı bildiriyorsa telefon - PC farkı (sn; artı: telefon ileride), değilse null. Gövde boşsa
     * (eski PC ya da anahtar gerçekten yanlış) null: eski davranış ("tanımadı") sürer.
     */
    fun coz(durum: Int, govde: ByteArray, telefonSn: Long): Long? {
        if (durum != 401 || govde.isEmpty() || govde.size > EN_BUYUK_GOVDE) return null
        val m = try {
            Json.oku(String(govde, Charsets.UTF_8)) as? Map<*, *>
        } catch (e: Exception) {
            null
        } ?: return null
        if (m["hata"] != "saat") return null
        val pc = m["pc_zaman"] as? Long ?: return null
        if (pc !in EN_ERKEN..EN_GEC) return null
        return telefonSn - pc
    }

    /** Hata ayrıntısındaki fark (sn); saat hatası değilse null. */
    fun ayrintidan(ayrinti: String?): Long? =
        ayrinti?.takeIf { it.startsWith(ONEK) }?.removePrefix(ONEK)?.toLongOrNull()

    /** "3 gün 2 saat", "2 saat 5 dakika", "7 dakika" (en az 1 dakika). */
    fun sureYazisi(sn: Long): String {
        val dk = maxOf(1L, kotlin.math.abs(sn) / 60)
        val gun = dk / 1440
        val sa = (dk % 1440) / 60
        val d = dk % 60
        return when {
            gun > 0 -> if (sa > 0) "$gun gün $sa saat" else "$gun gün"
            sa > 0 -> if (d > 0) "$sa saat $d dakika" else "$sa saat"
            else -> "$d dakika"
        }
    }

    private fun yon(farkSn: Long) = if (farkSn > 0) "ileride" else "geride"

    /** Uzun açıklama (Program sekmesi, eşleştirme): neden + ne yapılacağı. */
    fun metin(farkSn: Long): String =
        if (kotlin.math.abs(farkSn) < 60) {
            "Telefonun saati bilgisayarınkinden birkaç saniye ${yon(farkSn)}. Bir dakika içinde kendiliğinden düzelir; " +
                "sürerse iki cihazda da tarih ve saati otomatik ayara al."
        } else {
            "Telefonun saati bilgisayarınkinden ${sureYazisi(farkSn)} ${yon(farkSn)}. İki cihazda da tarih ve saati " +
                "otomatik ayara alınca eşitleme kendiliğinden düzelir; yeniden eşleştirmen gerekmez."
        }

    /** Ana sayfadaki tek satırlık eşitleme satırı için kısa hâli. */
    fun kisaMetin(farkSn: Long): String =
        if (kotlin.math.abs(farkSn) < 60) "Telefon saati birkaç saniye ${yon(farkSn)} · birazdan düzelir"
        else "Telefon saati ${sureYazisi(farkSn)} ${yon(farkSn)} · otomatik saati aç"
}
