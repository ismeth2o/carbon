package com.opus.sayac.ui

import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/* Ekranlarda kullanılan süre/saat biçimleri. Saf Kotlin (JVM birim testleri koşar). */

private val SAAT_DK = DateTimeFormatter.ofPattern("HH:mm")

/** "2 sa 05 dk", "45 dk", "0 dk". */
fun sureMetni(sn: Long): String {
    val dk = maxOf(0L, sn) / 60
    return if (dk >= 60) "${dk / 60} sa ${(dk % 60).toString().padStart(2, '0')} dk" else "$dk dk"
}

/**
 * Saniye paylarını dakikaya, toplamları ekrandaki toplamla ([toplamSn] / 60, aşağı yuvarlı) aynı olacak şekilde çevirir
 * (en büyük kalan yöntemi). Ör. toplam 5:10 = PC 0:11 + telefon 4:59 -> 0 + 5 dk (ayrı ayrı yuvarlamada 0 + 4).
 */
fun dakikaPaylari(paylarSn: List<Long>, toplamSn: Long = paylarSn.sum()): List<Long> {
    val p = paylarSn.map { maxOf(0L, it) }
    val dk = p.map { it / 60 }.toMutableList()
    var fark = maxOf(0L, toplamSn) / 60 - dk.sum()
    val sira = p.indices.sortedByDescending { p[it] % 60 }
    var i = 0
    while (fark > 0 && p.isNotEmpty()) { dk[sira[i++ % p.size]]++; fark-- }
    while (fark < 0) {
        val j = sira.lastOrNull { dk[it] > 0 } ?: break       // en küçük kalanlıdan düş
        dk[j]--; fark++
    }
    return dk
}

/** Sayaç gösterimi: "24:35", saat geçince "1:02:05". */
fun sayacMetni(sn: Long): String {
    val s = maxOf(0L, sn)
    val sa = s / 3600
    val dk = (s % 3600) / 60
    val sn2 = s % 60
    fun iki(n: Long) = n.toString().padStart(2, '0')
    return if (sa > 0) "$sa:${iki(dk)}:${iki(sn2)}" else "${iki(dk)}:${iki(sn2)}"
}

fun saatMetni(z: OffsetDateTime): String = z.format(SAAT_DK)

/**
 * "18:30'a kadar", "14:20'ye kadar", "16:00'ya kadar" — yönelme eki okunuşun son ünlüsüne göre (a/e); okunuş
 * ünlüyle bitiyorsa kaynaştırma y'si eklenir (yirmi'ye, altı'ya, iki'ye).
 */
fun kadarMetni(z: OffsetDateTime): String {
    val kaynastirma = if (okunusSonu(z).last() in UNLULER) "y" else ""
    return "${saatMetni(z)}'$kaynastirma${saatEki(z, "a", "e")} kadar"
}

/** "21:23'te" gibi bulunma eki. */
fun saatteMetni(z: OffsetDateTime): String = "${saatMetni(z)}'${saatEki(z, "ta", "te").let { sertlestir(z, it) }}"

/*
 * Saatin okunuşundaki son ünlü (dakika 00 ise saat, değilse dakika okunur) ekin ünlüsünü belirler.
 * Okunuşlar: 0 sıfır, 1 bir, 2 iki, 3 üç, 4 dört, 5 beş, 6 altı, 7 yedi, 8 sekiz, 9 dokuz, 10 on, 20 yirmi,
 * 30 otuz, 40 kırk, 50 elli.
 */
private fun okunusSonu(z: OffsetDateTime): String {
    val n = if (z.minute == 0) z.hour else z.minute
    if (n == 0) return "sıfır"
    val birler = arrayOf("", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz")
    val onlar = arrayOf("", "on", "yirmi", "otuz", "kırk", "elli")
    return if (n % 10 != 0) birler[n % 10] else onlar[n / 10]
}

private const val UNLULER = "aeıioöuü"

private fun saatEki(z: OffsetDateTime, kalin: String, ince: String): String {
    val son = okunusSonu(z).last { it in UNLULER }
    return if (son in "aıou") kalin else ince
}

/** Bulunma ekinde sert ünsüzden sonra t (üç'te, beş'te, dört'te, altı'da değil). */
private fun sertlestir(z: OffsetDateTime, ek: String): String {
    val sonHarf = okunusSonu(z).last()
    val sert = sonHarf in "çfhkpsştÇ"
    return if (sert) ek else ek.replace('t', 'd')
}
