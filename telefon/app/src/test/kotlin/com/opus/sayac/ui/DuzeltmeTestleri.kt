package com.opus.sayac.ui

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.GunOzeti
import com.opus.sayac.ui.ana.MOLA_SN
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.esitlemeSatiri
import com.opus.sayac.ui.ana.gorunum
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.time.OffsetDateTime

/*
 * Kalite 1. düzeltme turu (2026-12-07) testleri: Durdur'un hemen kalıcı kaydı, Geri al'ın kaydı geri alması, süreç
 * ölümünde tutarlılık, mola süresinin kendiliğinden bitmesi, tekdüze saat, tutarlı dakika yuvarlaması.
 */

private val d0 = OffsetDateTime.parse("2026-12-07T10:00:00+03:00")
private fun ds(n: Long) = d0.plusSeconds(n)
private val KIMYA = Ders(3, "Kimya", "#B48CFF", 50 * 60)

private class Ortam(saklama: BellekDepolama = BellekDepolama()) {
    val saklama = saklama
    val depo = KaliciYerelDepo(saklama)
    val engel = SahteEngelDenetleyici()
    val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), engel)
}

fun duzeltmeTestleri() {
    test("düzeltme: Durdur oturumu hemen kuyruğa yazar, engeli kapatır; Geri al kaydı siler ve sayacı sürdürür") { runBlocking {
        var saat = d0
        val o = Ortam()
        val m = AnaModel(o.b, Esitleyici(o.b, BellekTercihleri(false)), this, { saat }, { "g1" })
        m.dersSec(KIMYA); m.basla()
        saat = ds(600)
        val bb = m.durdur()!!
        yield()
        esit(listOf("g1"), o.depo.gonderilmemisOturumlar().map { it.uuid })
        esit(null, o.depo.surenOturum())
        esit(EngelDurumu.Hazir(false, null), o.engel.durum.value)
        saat = ds(601)
        esit(true, m.geriAl(bb))
        yield()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        esit(emptyList<String>(), o.depo.gonderilmemisOturumlar().map { it.uuid })
        esit("g1", o.depo.surenOturum()?.uuid)
        esit(EngelNedeni.DERS, (o.engel.durum.value as EngelDurumu.Hazir).neden)
        esit(false, m.geriAl(bb))                       // ikinci kez geri alınmaz
        saat = ds(900)
        m.bitisiKaydet(m.durdur()!!).join()
        val k = o.depo.gonderilmemisOturumlar().single()
        esit(900L, k.netSn)
    } }

    test("düzeltme: Geri al penceresi bitince (gönderim gitti) geri alınamaz, kayıt kalır") { runBlocking {
        var saat = d0
        val o = Ortam()
        val m = AnaModel(o.b, Esitleyici(o.b, BellekTercihleri(false)), this, { saat }, { "g2" }, geriAlMs = 0)
        m.dersSec(KIMYA); m.basla()
        saat = ds(300)
        val bb = m.durdur()!!
        yield(); yield()                                 // pencere (0 ms) kapandı
        esit(false, m.geriAl(bb))
        esit(Evre.DURUYOR, m.sayac.value.evre)
        esit(1, o.depo.gonderilmemisOturumlar().size)
    } }

    test("düzeltme: ekrandaki Geri al tuşunun son anı modelin penceresinin içinde kalır (pay kadar önce kalkar)") { runBlocking {
        var saat = d0
        val o = Ortam()
        val pencere = 1_200L
        val m = AnaModel(o.b, Esitleyici(o.b, BellekTercihleri(false)), this, { saat }, { "g3" }, geriAlMs = pencere)
        m.dersSec(KIMYA); m.basla()
        saat = ds(300)
        val bb = m.durdur()!!
        // Snackbar Durdur'dan biraz sonra çizilir (ör. 150 ms); tuşun gösterildiği son an yine pencerede.
        kotlinx.coroutines.delay(150 + AnaModel.geriAlGosterimMs(pencere) - 50)
        esit(true, m.geriAl(bb))
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        dogru(AnaModel.geriAlGosterimMs() in 1 until AnaModel.GERI_AL_MS)
        esit(0L, AnaModel.geriAlGosterimMs(100))
        m.bitisiKaydet(m.durdur()!!).join()
    } }

    test("düzeltme: süren kayıt ve kuyruk aynı oturumu taşıyorsa (Durdur yarıda kaldı) açılışta ders dirilmez") { runBlocking {
        val o = Ortam()
        val s = Sayac().basla(KIMYA, "y1", d0).duraklat(ds(600))
        o.depo.surenOturumYaz(com.opus.sayac.veri.SurenOturum(com.opus.sayac.veri.SurenEvre.DURAKLATILDI, KIMYA, "y1",
            d0, s.araliklar, null, null))
        o.depo.oturumKaydet(Oturum("y1", 3, d0, ds(600), 600, listOf(Aralik(d0, ds(600)))))
        val o2 = Ortam(BellekDepolama(o.saklama.icerik))
        val m = AnaModel(o2.b, Esitleyici(o2.b, BellekTercihleri(false)), this, { ds(5000) })
        yield()
        esit(Evre.DURUYOR, m.sayac.value.evre)
        esit(null, o2.depo.surenOturum())
        esit(1, o2.depo.gonderilmemisOturumlar().size)
    } }

    test("düzeltme: mola 5 dk dolunca biter ve sayaç duraklar ('Mola bitti'); aradaki süre çalışma sayılmaz") { runBlocking {
        var saat = d0
        val o = Ortam()
        val m = AnaModel(o.b, Esitleyici(o.b, BellekTercihleri(false)), this, { saat }, { "m1" }, geriAlMs = 0)
        m.dersSec(KIMYA); m.basla()
        saat = ds(600); m.molaVer()
        saat = ds(600 + MOLA_SN - 1)
        esit(false, m.molaDenetle()); esit(Evre.MOLA, m.sayac.value.evre)
        saat = ds(600 + MOLA_SN + 100)
        esit(true, m.molaDenetle())
        esit(Evre.DURAKLATILDI, m.sayac.value.evre)
        esit(600L, m.sayac.value.gecenSn(saat))
        esit(listOf(Aralik(ds(600), ds(600 + MOLA_SN))), m.molalar.value)
        val g = m.sayac.value.gorunum(saat)
        esit("Mola bitti", g.durumAd); esit("devam edelim mi?", g.durumEk)
        dogru(com.opus.sayac.ui.ana.SayacTusu.DEVAM in g.tuslar, "Devam tuşu olmalı")
        m.devam()
        esit(false, m.sayac.value.molaBitti)
        saat = saat.plusSeconds(60)
        esit(660L, m.sayac.value.gecenSn(saat))
    } }

    test("düzeltme: mola dolduktan sonra 'Molayı bitir' basılırsa çalışma o andan sürer") { runBlocking {
        var saat = d0
        val o = Ortam()
        val m = AnaModel(o.b, Esitleyici(o.b, BellekTercihleri(false)), this, { saat }, { "m2" }, geriAlMs = 0)
        m.dersSec(KIMYA); m.basla()
        saat = ds(600); m.molaVer()
        saat = ds(600 + MOLA_SN + 50); m.molayiBitir()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        saat = ds(600 + MOLA_SN + 110)
        esit(660L, m.sayac.value.gecenSn(saat))
    } }

    test("düzeltme: tekdüze saat duvar saati geri alınsa da ilerler; çapalayınca duvar saatine döner") {
        var duvar = d0
        var gecen = 0L
        val s = MonotonSaat({ duvar }, { gecen })
        gecen = 1_500_000; duvar = ds(-600)             // 25 dk geçti, saat 35 dk geri alındı
        esit(ds(1500), s.simdi())
        s.capala()
        esit(ds(-600), s.simdi())
    }

    test("düzeltme: Sayac.bitir saat geri gittiyse açık aralığı atar, kapalı aralıkları korur") {
        val s = Sayac().basla(KIMYA, "a", d0).duraklat(ds(600)).devam(ds(700))
        val (_, o) = s.bitir(ds(650))                    // açıkken saat 50 sn geri: açık aralık boş
        esit(600L, o!!.netSn); esit(ds(700), o.bitti)
        esit(null, com.opus.sayac.veri.oturumHatasi(o))
    }

    test("düzeltme: dakika payları toplama eşit (en büyük kalan)") {
        esit(listOf(0L, 5L), dakikaPaylari(listOf(11, 299), 310))
        esit(listOf(2L, 1L, 1L), dakikaPaylari(listOf(150, 59, 59)))     // 268 sn = 4 dk
        esit(listOf(60L, 35L), dakikaPaylari(listOf(3600, 2100), 5700))
        esit(listOf(0L, 0L), dakikaPaylari(listOf(0, 0), 0))
        val oz = GunOzeti(310, 11, 299, 0, true)
        esit("Bugün 5 dk · PC 0 dk + telefon 5 dk", esitlemeSatiri(oz, BaglantiDurumu.Bagli("PC", null), null))
    }

    test("düzeltme: PC özeti telefon saatiyle (alindi) kıyaslanır; saat farkı çift/eksik sayım yapmaz") {
        val o = Oturum("s", 3, d0, ds(1500), 1500, listOf(Aralik(d0, ds(1500))))
        fun pc(simdi: OffsetDateTime, alindi: OffsetDateTime?) = com.opus.sayac.veri.PcDurumu("PC", simdi, null,
            com.opus.sayac.veri.BugunOzeti(0, 0, emptyList()), emptyList(), 0, alindi)
        // PC saati 10 dk ileri, özet oturumdan sonra alındı: özette
        esit(false, com.opus.sayac.ui.ana.pcOzetindeYok(o, emptySet(), pc(ds(2200), ds(1600))))
        // PC saati 10 dk geri, özet oturumdan sonra alındı: yine özette
        esit(false, com.opus.sayac.ui.ana.pcOzetindeYok(o, emptySet(), pc(ds(1000), ds(1600))))
        // Özet oturum bitmeden alınmış (eski): özette yok
        esit(true, com.opus.sayac.ui.ana.pcOzetindeYok(o, emptySet(), pc(ds(1600), ds(1400))))
        esit(true, com.opus.sayac.ui.ana.pcOzetindeYok(o, setOf("s"), pc(ds(2200), ds(1600))))
    }

    test("düzeltme (bulgu 9): oturum günü PC gibi başladığı mantıksal gün; gece yarısını aşan oturum başladığı günde") { runBlocking {
        val d = KaliciYerelDepo(BellekDepolama())
        val bas = OffsetDateTime.parse("2026-12-06T23:50:00+03:00")
        val bit = OffsetDateTime.parse("2026-12-07T00:10:00+03:00")
        d.oturumKaydet(Oturum("gy", 3, bas, bit, 1200, listOf(Aralik(bas, bit))))
        esit(listOf("gy"), d.gununOturumlari(bas.toLocalDate()).first().map { it.uuid })
        esit(0, d.gununOturumlari(bit.toLocalDate()).first().size)
    } }
}
