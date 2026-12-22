package com.opus.sayac

import kotlinx.coroutines.CancellableContinuation
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Delay
import kotlinx.coroutines.DisposableHandle
import kotlinx.coroutines.InternalCoroutinesApi
import java.util.PriorityQueue
import kotlin.coroutines.CoroutineContext
import kotlin.coroutines.resume

/**
 * Sanal saatli tek iş parçacıklı dağıtıcı (tur 2, B13): `delay` gerçek zamanda beklemez, [ilerle] ile saat elle
 * ilerletilir. Testler gerçek saate ve makinenin hızına bağlı kalmaz (kotlinx-coroutines-test onaylı bağımlılık değil).
 * Kullanım: `CoroutineScope(SanalZaman())`'da başlat, sonra `ilerle(ms)`.
 */
@OptIn(InternalCoroutinesApi::class)
class SanalZaman : CoroutineDispatcher(), Delay {
    var simdiMs = 0L
        private set
    private var sira = 0L
    private class Gorev(val an: Long, val sira: Long, val blok: Runnable, var iptal: Boolean = false)
    private val kuyruk = PriorityQueue<Gorev>(compareBy<Gorev>({ it.an }, { it.sira }))

    override fun dispatch(context: CoroutineContext, block: Runnable) { kuyruk += Gorev(simdiMs, sira++, block) }

    override fun scheduleResumeAfterDelay(timeMillis: Long, continuation: CancellableContinuation<Unit>) {
        val g = Gorev(simdiMs + timeMillis.coerceAtLeast(0L), sira++, Runnable { continuation.resume(Unit) })
        kuyruk += g
        continuation.invokeOnCancellation { g.iptal = true }
    }

    override fun invokeOnTimeout(timeMillis: Long, block: Runnable, context: CoroutineContext): DisposableHandle {
        val g = Gorev(simdiMs + timeMillis.coerceAtLeast(0L), sira++, block)
        kuyruk += g
        return DisposableHandle { g.iptal = true }
    }

    /** Saati [ms] ilerletir; bu sürede vadesi gelen her işi sırayla çalıştırır. */
    fun ilerle(ms: Long = 0L) {
        val hedef = simdiMs + ms
        while (true) {
            val g = kuyruk.peek() ?: break
            if (g.an > hedef) break
            kuyruk.poll()
            simdiMs = maxOf(simdiMs, g.an)
            if (!g.iptal) g.blok.run()
        }
        simdiMs = hedef
    }
}
