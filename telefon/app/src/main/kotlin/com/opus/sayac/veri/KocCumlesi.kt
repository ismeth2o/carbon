package com.opus.sayac.veri

import java.time.LocalDate

/*
 * Yerel koç cümlesi (sözleşme "5"; PC ikizi `services/koc_cumlesi.py`). Saf Kotlin, Claude çağrısı YOK. Tablo iki
 * tarafta AYNI metindir; ortak test tablosu `tests/vektorler/koc_cumle.json` (kopyası src/test/resources/vektorler/).
 *
 * Seçim: aynı durumda sıra = (gün sırası + o günkü kaçıncı cümle) mod 4. Gün sırası Python `date.toordinal()`
 * anlamındadır (0001-01-01 = 1), Kotlin'de `toEpochDay() + 719163`. `{dk}` = eksik dakika, `{ders}` = ders adı.
 * Cümle yalnız gösterilir: hiçbir durum hedefi, seviyeyi, molayı, engeli ya da acil hakkı değiştirmez.
 */

enum class KocDurum(val kod: String) {
    ERKEN_BIRAKTI("erken_birakti"),
    KISA_OTURUM("kisa_oturum"),
    GERIDE("geride"),
    HEDEF_TAMAM("hedef_tamam"),
    DERS_BITTI("ders_bitti");

    companion object {
        fun koddan(kod: String): KocDurum? = entries.firstOrNull { it.kod == kod }
    }
}

object KocCumlesi {
    /** Python `date(1970, 1, 1).toordinal()`. */
    const val EPOCH_ORDINAL = 719_163L

    /** Bundan kısa oturum "kisa_oturum" sayılır. */
    const val KISA_OTURUM_SN = 10L * 60

    /** Ders adı bilinmezken `{ders}` yerine. */
    const val VARSAYILAN_DERS = "Ders"

    val CUMLELER: Map<KocDurum, List<String>> = mapOf(
        KocDurum.ERKEN_BIRAKTI to listOf(
            "{dk} dakika eksik bıraktın. Bahane değil, süre konuşur. Geri dön.",
            "Yarıda kalan ders, yapılmamış derstir. Masaya dön.",
            "Bu kadar mı? Hedef ortada duruyor, sen kalktın.",
            "Kalkmak kolaydı. Sınav günü kolay olmayacak. Devam et.",
        ),
        KocDurum.KISA_OTURUM to listOf(
            "Bu bir oturum değil, ısınmaydı. En az 25 dakika.",
            "Beş dakikayla TYT çalışılmaz. Tekrar başla.",
            "Oturup kalkmak çalışmak sayılmaz.",
            "Kısa kestin. Telefonu bırak, 25 dakika ver.",
        ),
        KocDurum.GERIDE to listOf(
            "Bugün {dk} dakika eksiksin. Saat geçiyor, sen yerindesin.",
            "Hedef kendi kendine dolmaz. {dk} dakika daha.",
            "Rakiplerin şu an çalışıyor. {dk} dakika açığın var.",
            "{dk} dakika borç. Ertelemek borcu büyütür.",
        ),
        KocDurum.HEDEF_TAMAM to listOf(
            "Hedef tamam. Bu tempoyu yarın da istiyorum.",
            "Bugünkü iş bitti. Yarın aynısı, eksiksiz.",
            "Tamam. Ama bir gün yetmez, seri lazım.",
            "Hedefi doldurdun. Şimdi bunu alışkanlık yap.",
        ),
        KocDurum.DERS_BITTI to listOf(
            "{ders} bitti. Sıradakine geç, mola uzamasın.",
            "Bu oturum tamam. Bir sonrakinde daha fazlası.",
            "İyi iş. Kısa mola, sonra devam.",
            "Bitti. Molanı al ama süresini aşma.",
        ),
    )

    /** Python `date.toordinal()` ile aynı gün sırası. */
    fun gunSirasi(gun: LocalDate): Long = gun.toEpochDay() + EPOCH_ORDINAL

    /** Kalıp sırası 0..3: (gün sırası + günlük sıra) mod 4. */
    fun sira(gunSirasi: Long, gunlukSira: Int): Int = Math.floorMod(gunSirasi + gunlukSira, 4L).toInt()

    /** Kalıbı doldurur (dk negatifse 0; ders boşsa [VARSAYILAN_DERS]). */
    fun cumle(durum: KocDurum, dk: Long, ders: String?, gunSirasi: Long, gunlukSira: Int): String {
        val kalip = CUMLELER.getValue(durum)[sira(gunSirasi, gunlukSira)]
        val ad = ders?.trim()?.takeIf { it.isNotEmpty() } ?: VARSAYILAN_DERS
        return kalip.replace("{dk}", maxOf(0L, dk).toString()).replace("{ders}", ad)
    }

    fun cumle(durum: KocDurum, dk: Long, ders: String?, gun: LocalDate, gunlukSira: Int): String =
        cumle(durum, dk, ders, gunSirasi(gun), gunlukSira)

    /** Eksik saniyeyi yukarı yuvarlanmış dakikaya çevirir (en az 0). */
    fun eksikDk(eksikSn: Long): Long = if (eksikSn <= 0) 0 else (eksikSn + 59) / 60

    /** Bundan kısa oturumda (büyük olasılıkla yanlışlıkla başlatıldı) cümle yok (PC `_koc_cumlesi` ile aynı). */
    const val CUMLESIZ_SN = 60L

    /**
     * Oturum sonu durumu (Durdur / bitiş). Öncelik PC `oturum_durumu` ile aynı: [netSn] 10 dk'dan kısaysa
     * `kisa_oturum`, oturum hedefinden ([hedefSn]) önce bırakıldıysa `erken_birakti` (dk = eksik), günün hedefi bu
     * oturumla dolduysa ([gunTamam]) `hedef_tamam`, yoksa `ders_bitti`. Döner: durum ve `{dk}`.
     */
    fun oturumSonu(netSn: Long, hedefSn: Long, gunTamam: Boolean = false): Pair<KocDurum, Long> = when {
        netSn < KISA_OTURUM_SN -> KocDurum.KISA_OTURUM to 0L
        hedefSn > 0 && netSn < hedefSn -> KocDurum.ERKEN_BIRAKTI to eksikDk(hedefSn - netSn)
        gunTamam -> KocDurum.HEDEF_TAMAM to 0L
        else -> KocDurum.DERS_BITTI to 0L
    }

    /** [oturumSonu]; [netSn] [CUMLESIZ_SN]'den kısaysa null (cümle gösterilmez, sıra ilerlemez). */
    fun oturumSonuSecimi(netSn: Long, hedefSn: Long, gunTamam: Boolean = false): Pair<KocDurum, Long>? =
        if (netSn < CUMLESIZ_SN) null else oturumSonu(netSn, hedefSn, gunTamam)

    /**
     * K-TEL-2: "erken bıraktın" için oturum hedefi. Dersin günlük planı ([planSn] > 0) varsa plandan o derste bugün
     * bu oturumdan ÖNCE yapılan ([onceSn]) düşülür (en az 0: plan dolmuşsa erken bırakma yok); plan yoksa
     * [varsayilan] (bugünkü davranış: 50 dk).
     */
    fun kocHedefSn(planSn: Long, onceSn: Long, varsayilan: Long): Long =
        if (planSn > 0) maxOf(0L, planSn - maxOf(0L, onceSn)) else varsayilan

    /**
     * Gün durumu (widget, ders yokken): hedef bilinmiyorsa null; doldurulduysa `hedef_tamam`, gerideyse `geride`
     * (dk = eksik, en çok 1440).
     */
    fun gunDurumu(toplamSn: Long, hedefSn: Long): Pair<KocDurum, Long>? = when {
        hedefSn <= 0 -> null
        toplamSn >= hedefSn -> KocDurum.HEDEF_TAMAM to 0L
        else -> KocDurum.GERIDE to minOf(1440L, eksikDk(hedefSn - toplamSn))
    }
}
