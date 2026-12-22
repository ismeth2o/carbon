package com.opus.sayac.ui.bildirim

import com.opus.sayac.ui.ana.SayacTusu

/**
 * Güvenlik G15 K14 (saf): bildirim / widget tuşu uygulanır mı. Cihaz kilitliyken dersi bitiren "Bitir" (DURDUR)
 * uygulanmaz (dersi bitirmek ders engelini kaldırır); öteki tuşlar engeli kaldırmaz, eskisi gibi.
 */
fun tusKabul(tus: SayacTusu, kilitli: Boolean): Boolean = !(tus == SayacTusu.DURDUR && kilitli)

/** Ş2 (tur 3): kilitliyken gelen "Bitir" için kilidin açılması en çok bu kadar beklenir. */
const val KILIT_BEKLEME_MS = 1_500L

/**
 * Ş2 (tur 3, saf): `setAuthenticationRequired` tuşunda SystemUI niyeti kilit açılırken gönderir; `isDeviceLocked` o
 * anda bir an daha true okunabilir ve meşru "Bitir" sessizce yok sayılırdı. [kilitli] [sureMs] boyunca [adimMs]
 * aralıkla yeniden okunur: kilit açılırsa true. Kilit açılmazsa (bildirim erişimli başka bir uygulama niyeti kilitliyken
 * ateşledi) false: G15 K14 koruması sürer.
 */
suspend fun kilitAcilirsa(kilitli: () -> Boolean, sureMs: Long = KILIT_BEKLEME_MS, adimMs: Long = 100L): Boolean {
    var gecen = 0L
    while (true) {
        if (!kilitli()) return true
        if (gecen >= sureMs) return false
        kotlinx.coroutines.delay(adimMs)
        gecen += adimMs
    }
}
