package com.opus.sayac.ag

import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId

/*
 * Aşama 3, A6: `GET /v2/engel` cevabındaki `nedenler` listesinden ders nedeninin bitişi (PC ders sonunu biliyorsa).
 * PC `nedenler`i site engeli özetinden aynen geçirir: `[{"kaynak": "ders"|"takvim"|"elle"|..., "bitis": epoch sn|null}]`.
 * Üst düzey `bitis` ders sürerken PC'nin KISA süreli iznidir (birkaç dk; her yenilemede uzar), ders sonu değildir.
 *
 * Bu alan engeli yalnız KISALTABİLİR (bağlantı kopunca engel min(ders sonu, son temas + 90 dk)'ya dek sürer), bu
 * yüzden sıkı ve bağışlayıcı okunur: biçimi bozuk, aralık dışı ya da belirsiz her değer null sayılır (90 dk tavanı
 * geçerli kalır); eşitlemeyi asla bozmaz (istisna fırlatmaz).
 */

/** 2020-01-01 .. 2100-01-01 (epoch sn): bunun dışındaki ders sonu yok sayılır. */
private const val EN_ERKEN_SN = 1_577_836_800L
private const val EN_GEC_SN = 4_102_444_800L

/** `nedenler` dizisindeki ilk "ders" kaynağının bitişi; yoksa / bozuksa null. [bolge]: gösterim dilimi. */
internal fun dersSonuOku(nedenler: Any?, bolge: ZoneId = ZoneId.systemDefault()): OffsetDateTime? {
    val liste = nedenler as? List<*> ?: return null
    if (liste.size > 64) return null
    val ders = liste.firstOrNull { (it as? Map<*, *>)?.get("kaynak") == "ders" } as? Map<*, *> ?: return null
    val sn = when (val b = ders["bitis"]) {
        is Long -> b
        is Double -> if (b % 1.0 == 0.0 && b > 0 && b < 9.0e15) b.toLong() else return null
        else -> return null                                   // null (ders sonu bilinmez) ya da başka tür
    }
    if (sn !in EN_ERKEN_SN..EN_GEC_SN) return null
    return OffsetDateTime.ofInstant(Instant.ofEpochSecond(sn), bolge)
}
