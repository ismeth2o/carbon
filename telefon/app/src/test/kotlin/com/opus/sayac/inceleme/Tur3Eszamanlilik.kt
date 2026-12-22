package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.BekleyenBitis
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime
import kotlin.coroutines.CoroutineContext
import kotlin.random.Random

/*
 * Tur 3, T1: model testleri eskiden runBlocking'in olay döngüsünde (launch kuyruğa girer) ve hiç askıya almayan
 * depoyla koşuyordu; üretimde kapsam Dispatchers.Main.immediate (launch ilk askıya almaya dek anında koşar) ve depo
 * diske yazarken askıya alır. Bu yüzden yazım sırası yarışları (B1) görünmüyordu. Buradaki düzenek üretime benzer:
 * model kapsamı Unconfined (immediate gibi), deponun G/Ç bağlamı ise bekleten ya da işleri KARIŞIK sırayla koşturan
 * bir dağıtıcı. Süreç ölümü, diske inmiş içerikten yeni bir depo kurularak benzetilir.
 */

/** Kapı kapalıyken işleri biriktiren G/Ç (disk yazımının sürdüğü an). */
internal class KapiDagitici : CoroutineDispatcher() {
    @Volatile var acik = true
    private val bekleyen = ArrayDeque<Runnable>()
    override fun dispatch(context: CoroutineContext, block: Runnable) {
        if (acik) block.run() else synchronized(bekleyen) { bekleyen.add(block) }
    }
    fun ac() {
        acik = true
        while (true) { val r = synchronized(bekleyen) { bekleyen.removeFirstOrNull() } ?: break; r.run() }
    }
}

/**
 * İşleri gönderildikleri sırayla DEĞİL, tohumlu rastgele sırayla koşturan G/Ç: iki eşzamanlı yazımın her olası
 * araya girişi denenir (tek iş parçacığında, belirlenimci).
 */
internal class KarisikDagitici(seed: Long) : CoroutineDispatcher() {
    private val r = Random(seed)
    private val bekleyen = ArrayList<Runnable>()
    override fun dispatch(context: CoroutineContext, block: Runnable) { bekleyen.add(block) }
    /** En çok [n] iş koşturur (her seferinde rastgele biri). */
    fun adim(n: Int) { repeat(n) { if (bekleyen.isEmpty()) return; bekleyen.removeAt(r.nextInt(bekleyen.size)).run() } }
    fun bitir() { var k = 0; while (bekleyen.isNotEmpty()) { adim(1); if (++k > 100_000) error("bitmeyen iş") } }
}

private val T0 = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")
private val KIM = Ders(3, "Kimya", "#B48CFF", 3000)

/** Üretime benzer kurulum: askıya alan G/Ç + immediate benzeri model kapsamı + diske inen içerik. */
private class Kurulum(val io: CoroutineDispatcher) {
    var saat: OffsetDateTime = T0
    val saklama = BellekDepolama()
    val dosya = BellekMetinDosyasi()
    val depo = KaliciYerelDepo(saklama, oturumDosyasi = dosya, io = io)
    val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
    val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
    var n = 0
    val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, { saat }, { "u${++n}" }, geriAlMs = 600_000)

    /** Süreç şimdi ölse yeniden açılışta görülecek kalıcı durum: (süren kaydın uuid'si ve evresi, kuyruk). */
    fun diskte(): Triple<String?, String?, List<String>> = runBlocking {
        val yeni = KaliciYerelDepo(BellekDepolama(saklama.hepsi()), oturumDosyasi = BellekMetinDosyasi(dosya.icerik))
        val s = yeni.surenOturum()
        Triple(s?.uuid, s?.evre?.name, yeni.gonderilmemisOturumlar().map { it.uuid })
    }
    fun kapat() = kapsam.cancel()
}

fun tur3EszamanlilikTestleri() {
    test("tur 3 B1: Durdur'un kuyruk yazımı sürerken başlatılan yeni dersin kalıcı kaydı silinmez") {
        val io = KapiDagitici()
        val k = Kurulum(io)
        runBlocking { k.m.geriYukleme.join(); k.depo.gonderilmemisOturumlar() }
        k.m.dersSec(KIM); k.m.basla()
        k.saat = T0.plusMinutes(25)
        io.acik = false                                   // disk yazımı sürüyor
        dogru(k.m.durdur() != null)
        k.saat = T0.plusMinutes(25).plusSeconds(1)
        k.m.basla()
        io.ac()
        esit(Evre.CALISIYOR, k.m.sayac.value.evre)
        esit("u2", k.m.sayac.value.uuid)
        val (suren, evre, kuyruk) = k.diskte()
        esit("u2", suren)                                  // düzeltmeden önce: null (yeni ders kayıttan silinmişti)
        esit("CALISIYOR", evre)
        esit(listOf("u1"), kuyruk)
        k.kapat()
    }

    test("tur 3 B1: Durdur'un kuyruk yazımı sürerken Geri al: ders ne kaybolur ne kuyrukta kalır") {
        val io = KapiDagitici()
        val k = Kurulum(io)
        runBlocking { k.m.geriYukleme.join(); k.depo.gonderilmemisOturumlar() }
        k.m.dersSec(KIM); k.m.basla()
        k.saat = T0.plusMinutes(25)
        io.acik = false
        val bb = k.m.durdur()!!
        k.saat = T0.plusMinutes(25).plusSeconds(1)
        dogru(k.m.geriAl(bb))
        io.ac()
        esit(Evre.CALISIYOR, k.m.sayac.value.evre)
        val (suren, _, kuyruk) = k.diskte()
        esit("u1", suren)                                  // düzeltmeden önce: null ve kuyruk boş (25 dk kayboluyordu)
        esit(emptyList<String>(), kuyruk)
        k.kapat()
    }

    test("Geri al sırasında disk yazılamazsa sayaç yeni kimlikle sürer (kuyrukta kalan oturum PC'de sonrakini gölgelemez)") {
        val ic = BellekDepolama()
        var bozuk = false
        val saklama = object : com.opus.sayac.veri.AnahtarDeger {
            override fun hepsi() = ic.hepsi()
            override fun yaz(anahtar: String, deger: String?) {
                if (bozuk) throw java.io.IOException("disk dolu")
                ic.yaz(anahtar, deger)
            }
        }
        val dosya = BellekMetinDosyasi()
        val depo = KaliciYerelDepo(saklama, oturumDosyasi = dosya, io = Dispatchers.Unconfined)
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined + kotlinx.coroutines.CoroutineExceptionHandler { _, _ -> })
        var saat = T0
        var n = 0
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, { saat }, { "u${++n}" }, geriAlMs = 600_000)
        runBlocking { m.geriYukleme.join(); depo.gonderilmemisOturumlar() }
        m.dersSec(KIM); m.basla()
        saat = T0.plusMinutes(25)
        val bb = m.durdur()!!
        esit("u1", bb.oturum?.uuid)
        bozuk = true
        dogru(m.geriAl(bb))
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        dogru(m.sayac.value.uuid != "u1", "aynı kimlikle sürmemeli")
        esit(listOf("u1"), runBlocking { depo.gonderilmemisOturumlar() }.map { it.uuid })
        kapsam.cancel()
    }

    test("tur 3 B1: kuyruk kilidi bir eşitleme yazımında tutulurken Durdur + Geri al: Geri al sessizce başarısız olmaz") {
        val io = KapiDagitici()
        val k = Kurulum(io)
        runBlocking { k.m.geriYukleme.join(); k.depo.gonderilmemisOturumlar() }
        k.m.dersSec(KIM); k.m.basla()
        k.saat = T0.plusMinutes(25)
        io.acik = false
        // Eşitleme "gönderildi" işaretini yazıyor: kuyruk kilidi disk yazımı bitene dek tutulur.
        val esitleme = k.kapsam.launch(start = CoroutineStart.UNDISPATCHED) { k.depo.reddedildiIsaretle(mapOf("yok" to "x")) }
        val bb = k.m.durdur()!!
        dogru(k.m.geriAl(bb))
        io.ac()
        runBlocking { esitleme.join() }
        esit(Evre.CALISIYOR, k.m.sayac.value.evre)       // düzeltmeden önce: DURUYOR (durdurGeriAlinamadi yolu)
        esit("u1", k.diskte().first)
        esit(emptyList<String>(), k.diskte().third)
        k.kapat()
    }

    test("tur 3 T1: rastgele araya girişlerde (200 tohum x 30 adım) bellekteki sayaç ile diskteki kayıt hep tutarlı") {
        for (tohum in 1L..200L) {
            val io = KarisikDagitici(tohum)
            val k = Kurulum(io)
            val r = Random(tohum * 7919)
            k.m.geriYukleme.let { io.bitir() }
            runBlocking { k.m.geriYukleme.join() }
            k.m.dersSec(KIM)
            io.bitir()
            val bitenler = LinkedHashSet<String>()
            var son: BekleyenBitis? = null
            repeat(30) { adim ->
                k.saat = T0.plusMinutes(adim * 3L + 1)
                when (r.nextInt(6)) {
                    0 -> k.m.basla()
                    1 -> k.m.duraklat()
                    2 -> k.m.devam()
                    3 -> k.m.molaVer()
                    4 -> k.m.durdur()?.let { bb -> son = bb; bb.oturum?.let { bitenler += it.uuid } }
                    else -> son?.let { bb -> if (k.m.geriAl(bb)) bb.oturum?.let { bitenler -= it.uuid }; son = null }
                }
                io.adim(if (r.nextInt(3) == 0) 1 else 0)
            }
            io.bitir()
            val (suren, evre, kuyruk) = k.diskte()
            val s = k.m.sayac.value
            val beklenenSuren = if (s.evre == Evre.DURUYOR) null else s.uuid
            if (suren != beklenenSuren || (s.evre != Evre.DURUYOR && evre != s.evre.name) || kuyruk.toSet() != bitenler) {
                throw AssertionError("tohum $tohum: bellek ${s.evre}/${s.uuid} biten=$bitenler; disk $evre/$suren kuyruk=$kuyruk")
            }
            k.kapat()
        }
    }
}
