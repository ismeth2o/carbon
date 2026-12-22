package com.opus.sayac.ui.ana

import android.content.Context
import com.opus.sayac.veri.KocCumlesi
import com.opus.sayac.veri.KocDurum
import java.time.LocalDate

/**
 * Koç cümlesinin "o günkü kaçıncı cümle" sayacı (veri/KocCumlesi seçimi; tercih dosyası `opus_koc`). Durum başına,
 * gün değişince sıfırlanır. Oturum sonu cümlesi sırayı ilerletir ([al]); widget yalnız okur ([oku]), böylece aynı gün
 * yeniden çizilince cümle değişmez. Yalnız gösterim sırası: hiçbir kurala etkisi yok.
 */
object KocSayaci {
    private const val TERCIH = "opus_koc"
    private const val GUN = "gun"
    private val kilit = Any()

    private fun tercih(b: Context) = b.applicationContext.getSharedPreferences(TERCIH, Context.MODE_PRIVATE)

    fun oku(b: Context, durum: KocDurum, bugun: LocalDate): Int = synchronized(kilit) {
        val t = tercih(b)
        if (t.getString(GUN, null) != bugun.toString()) 0 else t.getString(durum.kod, null)?.toIntOrNull()?.coerceIn(0, 1000) ?: 0
    }

    /** Bugünkü sırayı döner ve bir ilerletir. */
    fun al(b: Context, durum: KocDurum, bugun: LocalDate): Int = synchronized(kilit) {
        val sira = oku(b, durum, bugun)
        val t = tercih(b)
        val e = t.edit()
        if (t.getString(GUN, null) != bugun.toString()) {
            KocDurum.entries.forEach { e.remove(it.kod) }
            e.putString(GUN, bugun.toString())
        }
        e.putString(durum.kod, (sira + 1).toString()).apply()
        sira
    }

    /**
     * Durdur sonrası tek cümle (sözleşme "5": kisa_oturum / erken_birakti / hedef_tamam / ders_bitti; seçim PC ile
     * aynı). 1 dk'dan kısa oturumda null (sıra ilerlemez). Sırayı ilerletir.
     */
    fun oturumSonuCumlesi(
        b: Context, netSn: Long, hedefSn: Long, ders: String?, bugun: LocalDate, gunTamam: Boolean = false,
    ): String? {
        val (durum, dk) = KocCumlesi.oturumSonuSecimi(netSn, hedefSn, gunTamam) ?: return null
        return KocCumlesi.cumle(durum, dk, ders, bugun, runCatching { al(b, durum, bugun) }.getOrDefault(0))
    }
}
