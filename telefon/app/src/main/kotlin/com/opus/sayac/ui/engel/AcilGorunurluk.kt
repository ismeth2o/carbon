package com.opus.sayac.ui.engel

import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.TakvimCizelgesi

/*
 * Acil hak düğmesinin görünürlük kuralı (saf; Compose'suz). Ayrı dosyada: Android'siz birim testleri derleyebilsin
 * (AcilHak.kt Compose bileşenleri içerir).
 */

/** Saatli engel kartında "Engeli bugün durdur" (yalnız bugün kalan pencere varken ve PC acil hak bildiriyorsa). */
fun bugunDurdurGorunur(takvim: TakvimCizelgesi?, an: Long): Boolean =
    takvim?.acil != null && !AcilKurali.bugunKalkti(takvim, an) && AcilKurali.bugunEngelKaldi(takvim, an)
