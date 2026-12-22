package com.opus.sayac.ag

import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import java.time.LocalDate

/*
 * Takvim cevabındaki isteğe bağlı `acil` alanı (Aşama 3 sözleşmesi, docs/ASAMA3_SOZLESME.md §2):
 * `"acil": {"kalan": 0|1, "gun": "YYYY-MM-DD" | null}`. Yalnız mühürü doğrulanmış PC cevabından okunur.
 *
 * Katılık: alan yoksa (eski PC) null; alan bozuksa (kalan 0|1 değil, gun geçerli tarih değil, gun PC'nin bugününden
 * sonra) YALNIZ bu alan yok sayılır (null: acil hak yok, engel daha sıkı kalır), takvimin geri kalanı kullanılır.
 * Böylece bozuk / düşmanca bir alan ne takvimi düşürür ne de engeli kaldırır.
 */
internal object AcilCozucu {
    private val TARIH_RE = Regex("[0-9]{4}-[0-9]{2}-[0-9]{2}")

    /**
     * [v]: `acil` değeri. [simdi]: aynı cevaptaki PC `simdi` (epoch sn; yoksa gelecek denetimi yapılmaz). [ofsetDk]:
     * takvimin gün ofseti. Geçersizse null.
     */
    fun coz(v: Any?, simdi: Any?, ofsetDk: Long): AcilHak? {
        val m = v as? Map<*, *> ?: return null
        if (m.size != 2 || !m.containsKey("kalan") || !m.containsKey("gun")) return null      // tam {kalan, gun}
        val kalan = m["kalan"] as? Long ?: return null
        if (kalan != 0L && kalan != 1L) return null
        val gun = when (val g = m["gun"]) {
            null -> null
            is String -> {
                if (!TARIH_RE.matches(g)) return null
                runCatching { LocalDate.parse(g) }.getOrNull() ?: return null       // ISO, katı: 2026-02-30 geçmez
            }
            else -> return null
        }
        val pcSimdi = simdi as? Long
        if (gun != null && pcSimdi != null && pcSimdi in 0..TakvimKurali.EN_GEC_GECERLI) {
            val pcBugun = TakvimKurali.gunIndeksi(pcSimdi, ofsetDk * 60L)
            if (gun.toEpochDay() > pcBugun) return null                              // gelecekteki gün: anlamsız
        }
        return AcilHak(kalan.toInt(), gun)
    }

    /** İç içe `takvim`te acil yoksa üst nesnedeki `acil` (POST cevabının üstüne konmuşsa) kullanılır. */
    fun ustAcilla(c: TakvimCizelgesi, ust: Map<String, Any?>): TakvimCizelgesi =
        if (c.acil != null || !ust.containsKey("acil")) c else c.copy(acil = coz(ust["acil"], ust["simdi"], c.ofsetDk.toLong()))
}
