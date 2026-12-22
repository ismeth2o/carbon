package com.opus.sayac.ui.bildirim

import com.opus.sayac.ui.ana.Evre

/*
 * Tur 3, B4 + B12 (saf): kalıcı bildirim ve widget'ın bir sonraki kendiliğinden yenilenme anı. Eskiden yalnız süreç
 * içi `delay` ile bekleniyordu: `delay` uptime saatiyle ilerler, Doze'da / dondurulmuş süreçte durur; mola bitince
 * sayaç duraklamıyor (bildirim kronometresi eksiye sayıyor, "Molada" kalıyordu), hedef aşıldı metni ve 04:00'te gün
 * dönümü (widget dünkü toplamı gösteriyordu) bir olay gelene dek gecikiyordu. Artık aynı an bir alarmla da kurulur
 * (SayacTazelemeAlarmi): mola bitişi kesin (izin varsa), ötekiler pencereli.
 */

/** [gecikmeMs]: şimdiden itibaren; [kesin]: kesin alarm gerekir (mola bitişi), değilse pencereli yeter. */
data class TazelemePlani(val gecikmeMs: Long, val kesin: Boolean)

/** Pencereli tazeleme alarmının penceresi. */
const val TAZELEME_PENCERESI_MS = 60_000L

/**
 * [molaKalanSn]: MOLA evresinde molanın kalan süresi; [hedefKalanSn]: CALISIYOR evresinde hedefe kalan (null/≤0: hedef
 * geçildi); [gunDonumuMs]: mantıksal gün dönümüne (04:00) kalan. Gün dönümü her evrede kurulur (widget toplamı).
 */
fun tazelemePlani(evre: Evre, molaKalanSn: Long, hedefKalanSn: Long?, gunDonumuMs: Long): TazelemePlani {
    val gun = gunDonumuMs.coerceAtLeast(1_000L) + 1_000L
    return when {
        evre == Evre.MOLA -> {
            val mola = molaKalanSn.coerceAtLeast(0L) * 1000 + 500
            if (mola <= gun) TazelemePlani(mola, kesin = true) else TazelemePlani(gun, kesin = false)
        }
        evre == Evre.CALISIYOR && hedefKalanSn != null && hedefKalanSn > 0 ->
            TazelemePlani(minOf(hedefKalanSn * 1000 + 500, gun), kesin = false)
        else -> TazelemePlani(gun, kesin = false)
    }
}
