package com.opus.sayac.ui.ana

import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.Esitleyici
import kotlinx.coroutines.CoroutineScope
import java.time.OffsetDateTime
import java.util.UUID

/**
 * Testlerin kısa kurulumu: sahte saatle [BasitSayacSaatleri] kurup üretimdeki AYNI kurucuya ([AnaModel]) verir.
 * Yalnız test kaynağında: uygulama kodu saatleri hep [SayacSaatleri] ile açıkça bağlar.
 */
fun AnaModel(
    b: Bagimliliklar,
    esitleyici: Esitleyici,
    kapsam: CoroutineScope,
    saat: () -> OffsetDateTime,
    uuidUret: () -> String = { UUID.randomUUID().toString() },
    geriAlMs: Long = AnaModel.GERI_AL_MS,
    duvarFarkiMs: () -> Long = { 0L },
    guvenilirAcilisMs: () -> Long? = { null },
    tahminiAcilisMs: () -> Long? = { null },
): AnaModel = AnaModel(b, esitleyici, kapsam, BasitSayacSaatleri(saat, duvarFarkiMs, guvenilirAcilisMs, tahminiAcilisMs),
    uuidUret, geriAlMs)
