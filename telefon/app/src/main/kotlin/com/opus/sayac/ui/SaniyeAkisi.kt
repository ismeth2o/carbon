package com.opus.sayac.ui

import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest

/*
 * Ekranın saniye saati (bulgu 15; saf, birim testli). Ana sayfa ve İstatistik her saniye yeniden hesaplanıyordu;
 * döngü ekranın yaşam döngüsüne bağlı olmadığından uygulama arka plandayken (etkinlik onStop, kompozisyon yaşıyor)
 * de her saniye uyanıyor, ders dururken her tıkta saat yeniden çapalanıyordu. Artık [gorunur] (UiKapsami.gorunur:
 * AnaEtkinlik onStart/onStop) false iken tıklamaz; görünür olunca hemen bir kez, sonra saniye sınırlarında tıklar.
 */

/**
 * [tikla]'yı saniye sınırlarına hizalı çağırır ([periyotMs]; [duvarMs] hizalama için). [gorunur] null: her zaman
 * (eski davranış). Kapsam iptal edilene dek döner.
 */
suspend fun saniyeAkisi(
    gorunur: StateFlow<Boolean>?,
    tikla: () -> Unit,
    duvarMs: () -> Long = System::currentTimeMillis,
    periyotMs: Long = 1000L,
) {
    suspend fun dongu() {
        while (true) {
            delay(periyotMs - Math.floorMod(duvarMs(), periyotMs))
            tikla()
        }
    }
    if (gorunur == null) { dongu(); return }
    gorunur.collectLatest { acik ->
        if (acik) {
            tikla()                                   // öne gelince ekran beklemeden tazelensin
            dongu()
        }
    }
}
