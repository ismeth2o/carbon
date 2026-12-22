package com.opus.sayac.inceleme

import com.opus.sayac.SanalZaman
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.ui.bildirim.DersGosterimi
import com.opus.sayac.ui.bildirim.kronometreTabani
import com.opus.sayac.ui.saniyeAkisi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicInteger

/*
 * Bulgu 15: ekranın saniye döngüsü uygulama arka plandayken de her saniye uyanıyordu; bildirim kronometresi duvar
 * saatine bağlıydı, telefon saati değişince süre kayıyordu (saat değişince yeniden çizim + yeni taban).
 */
fun ekranSaatiTestleri() {
    // Tur 2 (B13): sanal saat; eskiden gerçek delay(150) ile makinenin hızına bağlıydı.
    test("bulgu 15: saniye akışı görünür değilken tıklamaz, görünür olunca hemen ve düzenli tıklar") {
        val z = SanalZaman()
        val gorunur = MutableStateFlow(false)
        val n = AtomicInteger()
        val is_ = CoroutineScope(z).launch { saniyeAkisi(gorunur, { n.incrementAndGet() }, { z.simdiMs }, periyotMs = 1000L) }
        z.ilerle(10_000)
        esit(0, n.get())
        gorunur.value = true
        z.ilerle(0)
        esit(1, n.get())                                     // öne gelince hemen
        z.ilerle(3_000)
        esit(4, n.get())                                     // sonra her saniye sınırında
        gorunur.value = false
        z.ilerle(0)
        z.ilerle(10_000)
        esit(4, n.get())                                     // arka planda uyanmaz
        is_.cancel()
    }

    test("bulgu 15: görünürlük verilmezse eski davranış (hep tıklar), saniye sınırına hizalı") {
        val z = SanalZaman()
        z.ilerle(400)                                        // saniyenin ortasında başlar
        val anlar = mutableListOf<Long>()
        val is_ = CoroutineScope(z).launch { saniyeAkisi(null, { anlar += z.simdiMs }, { z.simdiMs }, periyotMs = 1000L) }
        z.ilerle(3_000)
        is_.cancel()
        esit(listOf(1_000L, 2_000L, 3_000L), anlar)
    }

    test("bulgu 15: kronometre tabanı çizim anının duvar saatinden (saat değişince yeniden çizimde doğru süre)") {
        val ileri = DersGosterimi(Evre.CALISIYOR, "Kimya", "", 600, false, true, listOf(SayacTusu.DURDUR))
        esit(1_000_000L - 600_000L, kronometreTabani(1_000_000L, ileri))
        // Saat 1 sa geri alındı: yeni çizimde taban yeni duvar saatinden, gösterilen süre yine 10 dk
        esit(1_000_000L - 3_600_000L - 600_000L, kronometreTabani(1_000_000L - 3_600_000L, ileri))
        val geri = ileri.copy(geriSayim = true, sureSn = 300)
        esit(1_000_000L + 300_000L, kronometreTabani(1_000_000L, geri))
    }
}
