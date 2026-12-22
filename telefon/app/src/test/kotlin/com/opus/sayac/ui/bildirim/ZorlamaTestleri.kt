package com.opus.sayac.ui.bildirim

import com.opus.sayac.dogru
import com.opus.sayac.engel.UygulamaIciKurallar
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.MOLA_SN
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.time.OffsetDateTime
import kotlin.random.Random

/*
 * Aşama 2 zorlama testleri: bildirim/widget tuşlarının rastgele, hızlı ve sırasız basılması; saat ileri-geri
 * oynaması; süreç ölümü (aynı saklamadan yeniden kurulum). Değişmezler: kuyruktaki her oturum PC kurallarına uyar,
 * aynı oturum iki kez kaydedilmez, gösterim hiç patlamaz ve eksi süre göstermez, süren oturum yeniden açılışta korunur.
 */

private val z0 = OffsetDateTime.parse("2026-12-11T09:00:00+03:00")
private val FIZIK = Ders(5, "Fizik", "#4DC8C0", 40L * 60)

private fun uygula(m: AnaModel, t: SayacTusu) {
    when (t) {
        SayacTusu.BASLAT -> m.basla()
        SayacTusu.DURAKLAT -> m.duraklat()
        SayacTusu.DEVAM -> m.devam()
        SayacTusu.MOLA -> m.molaVer()
        SayacTusu.MOLAYI_BITIR -> m.molayiBitir()
        SayacTusu.DURDUR -> m.durdur()
    }
}

fun zorlamaTestleri() {
    for (tohum in listOf(1, 7, 42, 2026)) test("zorlama: rastgele 1500 tuş + saat oynaması + süreç ölümü (tohum $tohum)") { runBlocking {
        val r = Random(tohum)
        var saat = z0
        var n = 0
        var saklama = BellekDepolama()
        fun kur(s: BellekDepolama): AnaModel {
            val depo = KaliciYerelDepo(s)
            val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
            return AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "z-$tohum-${n++}" }, geriAlMs = 0)
        }
        var m = kur(saklama).also { yield() }
        m.dersSec(FIZIK)
        repeat(1500) {
            // Saat: çoğunlukla ileri, bazen büyük sıçrama, bazen geri (NTP / elle ayar).
            saat = when (r.nextInt(20)) {
                0 -> saat.minusMinutes(r.nextLong(1, 90))
                1 -> saat.plusHours(r.nextLong(1, 30))
                else -> saat.plusSeconds(r.nextLong(0, 900))
            }
            when (r.nextInt(40)) {
                0 -> { // süreç öldü: aynı saklamadan yeni model
                    yield()
                    val onceki = m.sayac.value
                    // Eski süreç gitti: yeni süreç diskteki son hâlden kurulur (eski modelin yazımları artık sayılmaz).
                    saklama = BellekDepolama(saklama.icerik)
                    m = kur(saklama)
                    yield()
                    // Yeniden açılışta süren ders kaybolmaz (mola süresi dolduysa duraklatılmış olabilir).
                    if (onceki.evre != Evre.DURUYOR) esit(onceki.uuid, m.sayac.value.uuid)
                    if (m.sayac.value.ders == null) m.dersSec(FIZIK)
                }
                1 -> { m.molaDenetle() }
                else -> uygula(m, SayacTusu.entries[r.nextInt(SayacTusu.entries.size)])
            }
            yield()
            val g = dersGosterimi(m.sayac.value, saat, r.nextBoolean())
            dogru(g.sureSn >= 0, "eksi süre: ${g.sureSn}")
            if (g.evre == Evre.MOLA) dogru(g.sureSn <= MOLA_SN, "mola kalanı mola süresini aştı")
            dogru(g.tuslar.isNotEmpty(), "ders sürerken/seçiliyken tuş yok")
        }
        yield()
        val depo = KaliciYerelDepo(BellekDepolama(saklama.icerik))
        val kuyruk = depo.gonderilmemisOturumlar()
        dogru(kuyruk.isNotEmpty(), "hiç oturum kaydedilmedi")
        esit(kuyruk.size, kuyruk.map { it.uuid }.toSet().size)
        kuyruk.forEach { o -> esit(null, oturumHatasi(o)) }
    } }

    test("zorlama: bildirimden ve widget'tan art arda iki 'Bitir' tek oturum kaydeder") { runBlocking {
        var saat = z0
        val depo = KaliciYerelDepo(BellekDepolama())
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "cift" }, geriAlMs = 0)
        yield()
        m.dersSec(FIZIK); m.basla()
        saat = saat.plusMinutes(20)
        dogru(m.durdur() != null)
        esit(null, m.durdur())
        yield()
        esit(listOf("cift"), depo.gonderilmemisOturumlar().map { it.uuid })
    } }

    test("zorlama: gösterim uç durumları (saat geri, çok uzun ders, boş ad, mola çoktan bitmiş)") {
        val s = Sayac().basla(FIZIK, "u", z0)
        esit(0L, dersGosterimi(s, z0.minusHours(3), false).sureSn)
        esit("27:46:40", dersGosterimi(s, z0.plusSeconds(100_000), false).sureMetni)
        val bos = Sayac().basla(Ders(9, "", "#000000"), "u", z0)
        dogru(dersGosterimi(bos, z0.plusMinutes(1), false).metin.isNotEmpty())
        val mola = s.molaVer(z0.plusMinutes(5))
        esit(0L, dersGosterimi(mola, z0.plusDays(2), false).sureSn)
    }

    test("zorlama: yabancı / bozuk tuş eylemleri yok sayılır") {
        val p = SayacEylemAlicisi.EYLEM_ONEKI
        listOf("", p, p + "durdur", p + "DURDUR ", p + "DURDUR\n", "x$p" + "DURDUR", p + p + "DURDUR", "android.intent.action.BOOT_COMPLETED")
            .forEach { esit(null, SayacEylemAlicisi.tusCoz(it)) }
    }

    test("zorlama: uygulama içi engel yalnız tanımlı paketlerde, büyük/küçük harf hilesi geçmez") {
        esit(null, UygulamaIciKurallar.karar("COM.ZHILIAOAPP.MUSICALLY", true) { true })
        esit(null, UygulamaIciKurallar.karar("com.zhiliaoapp.musically.fake", true) { true })
        esit(null, UygulamaIciKurallar.karar("", true) { true })
        // Görünüm denetimi patlasa bile (servis runCatching ile sarar) liste dışı paket hiç denetlenmez.
        esit(null, UygulamaIciKurallar.karar("com.android.chrome", true) { error("denetlenmemeli") })
    }
}
