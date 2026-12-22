package com.opus.sayac.ui.istatistik

import com.opus.sayac.veri.AynaOzeti
import com.opus.sayac.veri.Durtu
import com.opus.sayac.veri.DurtuAyna
import com.opus.sayac.veri.TakvimKurali
import java.time.LocalDate
import java.time.ZoneId

/*
 * Aşama 3 fikir 4 (haftalık ayna): İstatistik "Dürtü haritası" kartının saf hesapları (Compose'suz; JVM testinde koşar).
 * Satır sırası DurtuAyna.gunluk ile aynı: 0 = 6 gün önce, 6 = bugün (en alt). Yalnız saat başı sayı gösterilir.
 */

/** Renk rampasındaki düzey sayısı (0 boş, 1, 2, 3, 4 ve üstü); OpusRenk.isiRampasi ile aynı uzunlukta. */
internal const val ISI_DUZEY_SAYISI = 5

/** Hücrenin renk düzeyi: sayının kendisi, 4 ve üstü en koyu (prototip `ISI_RENK[min(c,4)]`). */
internal fun isiDuzeyi(sayi: Int): Int = sayi.coerceIn(0, ISI_DUZEY_SAYISI - 1)

private fun iki(n: Int): String = n.toString().padStart(2, '0')

/** Satır etiketi: "Pzt" … "Paz". */
internal fun isiGunKisa(gun: LocalDate): String = TakvimKurali.GUN_KISA[gun.dayOfWeek.value - 1]

/** Dokunulan hücrenin bilgisi: "Sal 22:00–23:00 · 3 dürtü". */
internal fun isiHucreMetni(gun: LocalDate, saat: Int, sayi: Int): String =
    "${isiGunKisa(gun)} ${iki(saat)}:00–${iki((saat + 1) % 24)}:00 · $sayi dürtü"

/** Kartın yazılı (erişilebilirlik) özeti: "Son 7 gün dürtü haritası, 12 dürtü, en zor saat 22–23". */
internal fun haritaAciklamasi(o: AynaOzeti): String =
    if (o.toplam == 0) "Son 7 gün dürtü haritası, yakalanan dürtü yok"
    else "Son 7 gün dürtü haritası, ${o.toplam} dürtü" +
        (o.enZorSaat?.let { ", en zor saat ${iki(it)}–${iki((it + 1) % 24)}" } ?: "")

/** Kartın gösterdiği her şey: 7 gün (eskiden bugüne), 7×24 sayı, özet ve tek cümle. */
internal class DurtuHaritaVerisi(val gunler: List<LocalDate>, val isi: Array<IntArray>, val ozet: AynaOzeti) {
    val cumle: String get() = DurtuAyna.cumle(ozet)
    val aciklama: String get() = haritaAciklamasi(ozet)
    val bos: Boolean get() = ozet.toplam == 0
    fun sayi(gun: Int, saat: Int): Int = isi.getOrNull(gun)?.getOrNull(saat) ?: 0
}

internal fun durtuHaritaVerisi(kayitlar: List<Durtu>, bugun: LocalDate, bolge: ZoneId): DurtuHaritaVerisi {
    val g = DurtuAyna.gunluk(kayitlar, bugun, bolge)
    return DurtuHaritaVerisi(g.map { it.tarih }, g.map { it.saatler }.toTypedArray(), DurtuAyna.ozet(kayitlar, bugun, bolge))
}

/**
 * Izgara yerleşimi (px): solda [solPx] genişliğinde gün etiketi sütunu, sağa doğru 24 saat sütunu, yukarıdan aşağı 7 gün
 * satırı ([satirPx] yükseklik). [hucre] dokunulan noktanın (gün, saat) indeksini verir; ızgara dışı (etiketler) null.
 */
internal class IsiIzgarasi(val solPx: Float, val genislikPx: Float, val satirPx: Float) {
    val hucreGen: Float get() = (genislikPx - solPx) / 24f

    fun hucre(x: Float, y: Float): Pair<Int, Int>? {
        if (hucreGen <= 0f || satirPx <= 0f) return null
        if (x < solPx || x >= genislikPx || y < 0f || y >= satirPx * 7) return null
        val saat = ((x - solPx) / hucreGen).toInt().coerceIn(0, 23)
        val gun = (y / satirPx).toInt().coerceIn(0, 6)
        return gun to saat
    }
}
