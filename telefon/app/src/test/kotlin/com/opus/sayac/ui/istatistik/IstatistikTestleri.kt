package com.opus.sayac.ui.istatistik

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.OffsetDateTime

private val BUGUN = LocalDate.parse("2026-12-06")          // Pazar
private val SAAT = OffsetDateTime.parse("2026-12-06T21:00:00+03:00")

private fun ot(uuid: String, ders: Long, gunOnce: Long, dk: Long): Oturum {
    val bas = SAAT.minusDays(gunOnce).withHour(10)
    val bit = bas.plusMinutes(dk)
    return Oturum(uuid, ders, bas, bit, dk * 60, listOf(Aralik(bas, bit)))
}

private val DERSLER = listOf(Ders(1, "Matematik", "#FF8FB1", 2700), Ders(2, "Fizik", "#6BA7FF", 3000))

private fun pc(toplamDk: Long, vararg dersler: Pair<Long, Long>) = PcDurumu(
    "PC", SAAT, null,
    BugunOzeti(toplamDk * 60, 7200, dersler.map { (id, dk) -> DersGunluk(id, "D$id", "#35C987", dk * 60, 0) }),
    DERSLER, 0,
)

fun istatistikTestleri() {
    test("istatistik: dönem aralıkları (PC stats_service)") {
        esit(BUGUN to BUGUN, donemAraligi(Donem.BUGUN, BUGUN))
        esit(LocalDate.parse("2026-11-30") to BUGUN, donemAraligi(Donem.YEDI, BUGUN))
        esit(LocalDate.parse("2026-11-07") to BUGUN, donemAraligi(Donem.OTUZ, BUGUN))
        esit(LocalDate.parse("2026-12-01") to BUGUN, donemAraligi(Donem.AY, BUGUN))
        esit(BUGUN to BUGUN, donemAraligi(Donem.TUMU, BUGUN))
        val g = listOf(LocalDate.parse("2026-03-02"), LocalDate.parse("2026-11-20"))
        esit(g[0] to g[1], donemAraligi(Donem.TUMU, BUGUN, g))           // PC: ilk..son veri günü
    }
    test("istatistik: PC yok, yalnız telefon; 7 gün toplamı ve ders sırası") {
        val o = listOf(ot("a", 1, 0, 30), ot("b", 2, 1, 50), ot("c", 1, 3, 20), ot("eski", 1, 8, 99))
        val oz = istatistikOzeti(Donem.YEDI, BUGUN, null, DERSLER, o, setOf("a", "b", "c"), null)
        esit(100L * 60, oz.toplamSn)
        esit(oz.toplamSn, oz.telefonSn)
        esit(0L, oz.pcSn)
        dogru(!oz.pcVar && !oz.pcYalnizBugun)
        esit(listOf("Fizik" to 3000L, "Matematik" to 3000L), oz.dersler.map { it.ad to it.sn })
        esit(7, oz.grafik.etiketler.size)
        esit(gunUzun(BUGUN), oz.grafik.basliklar.last())
        esit(GrafikKipi.GUNLUK, oz.grafik.kip)
        esit(listOf(0L, 0L, 0L, 1200L, 0L, 3000L, 1800L), oz.grafik.toplam)
        esit(2000L, oz.gunlukOrtSn)                // çalışılan 3 günün ortalaması
        esit(3, oz.calisilanGun); esit(7, oz.gunSayisi)
        esit(EnUzunGun(BUGUN.minusDays(1), 3000), oz.enUzunGun)
        esit(1, oz.dersler.first { it.ad == "Fizik" }.gun); esit(2, oz.dersler.first { it.ad == "Matematik" }.gun)
        esit(1500L, oz.dersler.first { it.ad == "Matematik" }.ortSn)
    }
    test("istatistik: bugün PC + gönderilmemiş + süren, çift sayım yok") {
        // PC 60 dk (içinde gönderilmiş 'g' 20 dk var); telefon: g 20 (gönderildi) + y 10 (gitmedi) + süren 5
        val o = listOf(ot("g", 2, 0, 20), ot("y", 1, 0, 10))
        val oz = istatistikOzeti(Donem.BUGUN, BUGUN, pc(60, 1L to 25L, 2L to 35L), DERSLER, o, setOf("y"),
            SurenPay(2, 300))
        esit(75L * 60, oz.toplamSn)
        esit(35L * 60, oz.telefonSn)
        esit(40L * 60, oz.pcSn)
        esit(7200L, oz.hedefSn)
        esit(listOf(2L to 40L * 60, 1L to 35L * 60), oz.dersler.map { it.id to it.sn })
        esit(GrafikKipi.SAATLIK, oz.grafik.kip)
        esit(600L, oz.grafik.toplam[oz.grafik.etiketler.indexOf("10")])   // PC dışı 'y' 10:00-10:10
        dogru(oz.grafik.etiketler.size >= 8)
    }
    test("istatistik: PC toplamı ders listesinden büyükse fark Diğer (sonda)") {
        val oz = istatistikOzeti(Donem.YEDI, BUGUN, pc(60, 1L to 40L), DERSLER, emptyList(), emptySet(), null)
        esit(listOf("Matematik" to 2400L, "Diğer" to 1200L), oz.dersler.map { it.ad to it.sn })
        esit(listOf("Matematik", "Diğer"), oz.grafik.katmanlar.map { it.ad })
        esit(null, oz.grafik.katmanlar.last().renk)
        esit("Matematik", oz.enCokDers?.ad)
    }
    test("istatistik: dünkü PC önbelleği kullanılmaz; geçmiş yoksa PC payı yalnız bugün") {
        val dun = pc(60, 1L to 60L).copy(simdi = SAAT.minusDays(1))
        val oz = istatistikOzeti(Donem.BUGUN, BUGUN, dun, DERSLER, listOf(ot("a", 1, 0, 15)), setOf("a"), null)
        esit(15L * 60, oz.toplamSn); dogru(!oz.pcVar)
        val h = istatistikOzeti(Donem.YEDI, BUGUN, pc(30, 1L to 30L), DERSLER, listOf(ot("b", 2, 2, 10)), emptySet(), null)
        dogru(h.pcVar && h.pcYalnizBugun)
        esit(40L * 60, h.toplamSn); esit(30L * 60, h.pcSn); esit(10L * 60, h.telefonSn)
    }
    test("istatistik: 6'dan çok ders -> 5 katman + Diğer, yığın toplamı korunur") {
        val ders = (1L..8L).map { Ders(it, "D$it", "#35C987") }
        val o = (1L..8L).map { ot("u$it", it, it % 3, it * 5) }
        val oz = istatistikOzeti(Donem.YEDI, BUGUN, null, ders, o, emptySet(), null)
        esit(6, oz.grafik.katmanlar.size)
        esit("Diğer", oz.grafik.katmanlar.last().ad)
        oz.grafik.toplam.indices.forEach { i -> esit(oz.grafik.toplam[i], oz.grafik.katmanlar.sumOf { it.sn[i] }) }
        val halka = halkaPaylari(oz.dersler)
        esit(6, halka.size); esit("Diğer", halka.last().ad); esit(oz.toplamSn, halka.sumOf { it.sn })
    }
    test("istatistik: hiç kayıt yok -> boş durum; başka günde kayıt varsa sayfa") {
        val oz = istatistikOzeti(Donem.AY, BUGUN, null, DERSLER, emptyList(), emptySet(), null)
        dogru(oz.hicKayitYok); dogru(oz.grafik.bos); esit(6, oz.grafik.toplam.size); esit(0L, oz.gunlukOrtSn)
        val dolu = istatistikOzeti(Donem.BUGUN, BUGUN, null, DERSLER, listOf(ot("a", 1, 2, 5)), emptySet(), null)
        dogru(!dolu.hicKayitYok, "önceki günde kayıt varsa sayfa gösterilir")
        esit(0L, dolu.toplamSn)
    }
    test("istatistik: eksen planı ve güzel adımlar") {
        esit(15.0 to 60.0, guzelTikler(50.0, 4, dakika = true))
        esit(1.0 to 4.0, guzelTikler(3.2))
        esit(0.5 to 2.0, guzelTikler(1.8))
        val p = eksenPlani(5400, 7200)            // 1,5 sa veri, 2 sa hedef -> ölçeğe girer
        esit("sa", p.birim); dogru(p.hedefCizgi); dogru(p.tavanSn >= 7200)
        val q = eksenPlani(1200, 7200)            // hedef 6 kat -> çizgi yok, ok etiketi
        esit("dk", q.birim); dogru(!q.hedefCizgi && q.hedefYukarida); esit(20.0 * 60, q.tavanSn)
    }
    test("istatistik: monoton Hermite tepe üretmez, uçlardan geçer") {
        val x = doubleArrayOf(0.0, 1.0, 2.0, 3.0, 4.0)
        val y = doubleArrayOf(0.0, 10.0, 10.0, 0.0, 5.0)
        val (sx, sy) = hermiteOrnekle(x, y, 12)
        esit(4 * 12 + 1, sx.size)
        esit(0.0, sy.first()); esit(5.0, sy.last())
        dogru(sy.all { it >= -1e-9 && it <= 10 + 1e-9 }, "aralık dışına taşmamalı")
        // düz kesimde (1..2) sabit kalır
        dogru((12..24).all { kotlin.math.abs(sy[it] - 10.0) < 1e-9 })
    }
    test("istatistik: biçim yardımcıları") {
        esit("Pz", gunKisa(BUGUN)); esit("Pt", gunKisa(BUGUN.minusDays(6)))
        esit("Pz 6 Ara", gunUzun(BUGUN))
        esit("1,5 sa", sureKisa(5400)); esit("45 dk", sureKisa(2700)); esit("2 sa", sureKisa(7200))
        esit(3, etiketAdimi(50f, 18f)); esit(1, etiketAdimi(10f, 40f))
    }
    test("istatistik: depo dönem sorgusu (salt okunur)") { runBlocking {
        val d = SahteYerelDepo()
        listOf(ot("a", 1, 0, 5), ot("b", 1, 1, 5), ot("c", 1, 5, 5)).forEach { d.oturumKaydet(it) }
        esit(setOf("a", "b"), d.donemOturumlari(BUGUN.minusDays(1), BUGUN).first().map { it.uuid }.toSet())
        esit(3, d.donemOturumlari(BUGUN.minusDays(6), BUGUN).first().size)
        esit(0, d.donemOturumlari(BUGUN, BUGUN.minusDays(1)).first().size)
    } }
    test("istatistik: gün gezgini başlığı ve seçilen geçmiş gün") {
        esit("6 Aralık 2026 · Bugün", gunGezginiBasligi(BUGUN, BUGUN))
        esit("5 Aralık 2026 · Dün", gunGezginiBasligi(BUGUN.minusDays(1), BUGUN))
        esit("2 Aralık 2026 · Çarşamba", gunGezginiBasligi(LocalDate.parse("2026-12-02"), BUGUN))
        esit("29 Kasım 2026", gunGezginiBasligi(LocalDate.parse("2026-11-29"), BUGUN))   // bir haftadan eski: gün adı yok
        esit("29 Kas 2026", gunEtiketi(LocalDate.parse("2026-11-29"), BUGUN))
        esit("Pazartesi", gunEtiketi(LocalDate.parse("2026-11-30"), BUGUN))
        esit(null, seciliGecmisGun(null, BUGUN))
        esit(null, seciliGecmisGun(BUGUN.toEpochDay(), BUGUN))                 // bugün = gezgin kapalı
        esit(null, seciliGecmisGun(BUGUN.plusDays(1).toEpochDay(), BUGUN))     // ileri gün seçilmez
        esit(BUGUN.minusDays(3), seciliGecmisGun(BUGUN.minusDays(3).toEpochDay(), BUGUN))
    }
    test("istatistik: geçmiş bir gün tek başına özetlenir, bugünün canlı PC verisi karışmaz") {
        val o = listOf(ot("a", 1, 0, 30), ot("b", 2, 1, 50), ot("d", 1, 3, 20))
        val dun = BUGUN.minusDays(1)
        val oz = istatistikOzeti(Donem.BUGUN, dun, pc(90, 1L to 90), DERSLER, o, setOf("a", "b", "d"), null)
        esit(dun to dun, oz.bas to oz.bit)
        esit(50L * 60, oz.toplamSn)
        esit(0L, oz.pcSn)
        esit(listOf("Fizik" to 3000L), oz.dersler.map { it.ad to it.sn })
        dogru(oz.kayitVar)
    }

    test("istatistik: geçmiş gün PC özeti olmadan yedek hedefi ve gün adını kullanır") {
        val dun = BUGUN.minusDays(1)
        val o = listOf(ot("b", 2, 1, 50))
        val oz = istatistikOzeti(Donem.BUGUN, dun, null, DERSLER, o, setOf("b"), null, hedefYedekSn = 6000)
            .copy(gecmisGunAdi = gunEtiketi(dun, BUGUN))
        esit(6000L, oz.hedefSn)
        esit(50, oz.hedefYuzde)
        esit("Dün", oz.donemEtiketi)
        esit("Bugün", istatistikOzeti(Donem.BUGUN, BUGUN, null, DERSLER, o, setOf("b"), null).donemEtiketi)
    }
    test("istatistik: kaydı olmayan geçmiş gün sıfır gösterir, çökmez") {
        val oz = istatistikOzeti(Donem.BUGUN, BUGUN.minusDays(30), null, DERSLER, listOf(ot("a", 1, 0, 30)), setOf("a"), null)
        esit(0L, oz.toplamSn)
        dogru(oz.dersler.isEmpty())
    }

}
