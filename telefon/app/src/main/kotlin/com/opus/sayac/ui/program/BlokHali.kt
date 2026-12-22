package com.opus.sayac.ui.program

import com.opus.sayac.veri.PlanliBlok
import java.time.LocalDate
import java.time.LocalDateTime

/** "Bugünkü bloklar" satırının hâli; başlamış blok kilitlidir. */
enum class BlokHali(val metin: String) {
    GECTI("geçmiş · kilitli"), SURUYOR("sürüyor · kilitli"), SIRADAKI("sıradaki"),
}

/** [gun] tarihli bloğun [simdi]deki hâli. Tarihle kıyaslanır: gece 01:00'de dünün 15:00 bloğu geçmiştir. */
fun blokHali(gun: LocalDate, b: PlanliBlok, simdi: LocalDateTime): BlokHali = when {
    !gun.atTime(b.bit).isAfter(simdi) -> BlokHali.GECTI
    !gun.atTime(b.bas).isAfter(simdi) -> BlokHali.SURUYOR
    else -> BlokHali.SIRADAKI
}
