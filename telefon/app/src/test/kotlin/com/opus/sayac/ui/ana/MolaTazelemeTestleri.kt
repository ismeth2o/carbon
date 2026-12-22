package com.opus.sayac.ui.ana

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.time.OffsetDateTime

/*
 * Mola hakkı yalnız Ana sayfa ekrandayken tazeleniyordu: arka planda gelen yeni PC bakiyesi bildirim / widget Mola
 * tuşuna ulaşmıyor, kullanıcı arada PC'de mola harcadıysa telefon fazladan mola veriyordu.
 */

private val t0 = OffsetDateTime.parse("2026-12-21T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private val FIZ = Ders(7, "Fizik", "#5AA0FF", 60 * 60)

private fun pc(bakiye: Long, alindi: OffsetDateTime) =
    PcDurumu("PC", t0, null, BugunOzeti(0, 0, emptyList()), listOf(FIZ), bakiye, alindi = alindi)

fun molaTazelemeTestleri() {
    test("mola tazeleme: bildirim Mola tuşu arka planda gelen yeni PC bakiyesini kullanır (bayat hak değil)") { runBlocking {
        var saat = t0
        val depo = KaliciYerelDepo(BellekDepolama(), duvarMs = { saat.toInstant().toEpochMilli() })
        depo.pcDurumOnbellegiYaz(pc(2700, sn(0)))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, uuidUret = { "u1" }, geriAlMs = 10)
        m.geriYukleme.join()
        m.molaHakkiniTazele().join()
        esit(2700L, m.molaHakki.value!!.sn)
        m.dersSec(FIZ); m.basla()
        saat = sn(1200)
        // Arka plan eşitlemesi: kullanıcı PC'de 35 dk mola harcamış, yeni bakiye 10 dk. Ekran kapalı, kimse tazelemedi.
        depo.pcDurumOnbellegiYaz(pc(600, sn(1100)))
        esit(2700L, m.molaHakki.value!!.sn)                                    // model hâlâ eski hakta
        m.molaVerTazeHakla()
        esit(Evre.MOLA, m.sayac.value.evre)
        // Telefonda 20 dk çalışmanın tahmini kazancı (+200 sn) dahil; eski 2700 değil.
        esit(800L, m.sayac.value.bakiyeMolaSn)
        m.molayiBitir(); m.durdur()
    } }

    test("mola tazeleme: her eşitleme anı hakkı tazeler (sekme / ekran fark etmez); iş kapsamla biter") { runBlocking {
        val saat = t0
        val depo = KaliciYerelDepo(BellekDepolama(), duvarMs = { saat.toInstant().toEpochMilli() })
        depo.pcDurumOnbellegiYaz(pc(2700, sn(0)))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, uuidUret = { "u2" }, geriAlMs = 10)
        m.geriYukleme.join()
        m.molaHakkiniTazele().join()
        val akis = MutableStateFlow<OffsetDateTime?>(null)
        val iz = CoroutineScope(coroutineContext + SupervisorJob(coroutineContext[kotlinx.coroutines.Job]))
        m.esitlemeleriIzle(akis, iz)
        repeat(10) { yield() }
        depo.pcDurumOnbellegiYaz(pc(900, sn(-10)))
        akis.value = sn(-5)                                                     // eşitleme bitti
        repeat(30) { yield() }
        esit(900L, m.molaHakki.value!!.sn)
        depo.pcDurumOnbellegiYaz(pc(300, sn(-2)))
        akis.value = sn(-1)
        repeat(30) { yield() }
        esit(300L, m.molaHakki.value!!.sn)
        iz.cancel()                                                             // runBlocking bitebilsin
    } }

    test("mola tazeleme: art arda tazelemeler sırayla biter; son bakiye kalır") { runBlocking(Dispatchers.Default) {
        val saat = t0
        val depo = KaliciYerelDepo(BellekDepolama(), duvarMs = { saat.toInstant().toEpochMilli() })
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Default)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, { saat }, uuidUret = { "u3" }, geriAlMs = 10)
        m.geriYukleme.join()
        for (i in 1..50L) {
            depo.pcDurumOnbellegiYaz(pc(i * 60, sn(-100 + i)))
            m.molaHakkiniTazele()
        }
        m.molaHakkiniTazele().join()
        esit(3000L, m.molaHakki.value!!.sn)
        kapsam.cancel()
    } }
}
