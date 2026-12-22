package com.opus.sayac.engel

import com.opus.sayac.veri.Durtu
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Aşama 3 (fikir 1): uygulama içi engelin yakaladığı son dürtü, dürtü kartı için. Yalnız süreç içi bellekte durur;
 * yazan tek yer aynı süreçteki [UygulamaIciServis]'tir. Kart bilerek Intent ekstrasıyla AÇILMAZ: AnaEtkinlik dışa
 * açık olduğundan başka bir uygulama ekstrayı sahteleyebilirdi; süreç içi akışa dışarıdan yazılamaz.
 *
 * [anMs] SystemClock.elapsedRealtime (tekdüze): telefon saati ileri/geri alınsa da kartın "son 20 sn" kararı bozulmaz.
 */
data class DurtuOlayi(val durtu: Durtu, val anMs: Long)

object DurtuSinyali {
    private val _son = MutableStateFlow<DurtuOlayi?>(null)
    val son: StateFlow<DurtuOlayi?> = _son.asStateFlow()

    /** Kapatılan (gösterilip seçilen ya da süresi dolan) son dürtünün zamanı: aynı dürtü için kart yeniden açılmaz. */
    @Volatile var kapatilan: Long? = null
        private set

    /** Servis yakaladı (aynı dürtünün yinelenen yakalamaları da yazar; kart kapatıldıysa yeniden açılmaz). */
    internal fun bildir(d: Durtu, anMs: Long) { _son.value = DurtuOlayi(d, anMs) }

    fun kapandi(zamanMs: Long) { kapatilan = zamanMs }
}
