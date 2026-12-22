package com.opus.sayac.ui.istatistik

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.GecmisBicimi
import com.opus.sayac.veri.GecmisDers
import com.opus.sayac.veri.GecmisGun
import com.opus.sayac.veri.GecmisSayfasi
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.PcGecmisi
import com.opus.sayac.veri.sayfaEkle
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.OffsetDateTime

/* PC ders geçmişi (docs/sozlesme-esitleme.md §9): birleştirme, kalıcılık ve İstatistik hesabı (çift sayım yok). */

private val BUGUN = LocalDate.parse("2026-12-06")                  // Pazar
private val SAAT = OffsetDateTime.parse("2026-12-06T21:00:00+03:00")
private val DERSLER = listOf(Ders(1, "Matematik", "#FF8FB1"), Ders(2, "Fizik", "#6BA7FF"))

private fun saat(vararg p: Pair<Int, Long>) = MutableList(24) { 0L }.also { l -> p.forEach { (h, sn) -> l[h] = sn } }

private fun gg(g: String, vararg d: Pair<Long, Long>, t: Long = 0, k: List<Long> = d.map { it.second },
               s: List<Long> = saat(10 to d.sumOf { it.second })) =
    GecmisGun(LocalDate.parse(g), d.toMap(), s, k, t)

private fun sayfa(vararg g: GecmisGun, hedef: Long? = 3600, sonraki: LocalDate? = null) =
    GecmisSayfasi(1, 4, hedef, listOf(GecmisDers(1, "Matematik", "#FF8FB1", false), GecmisDers(9, "Tarih, eski", "", true)),
        g.toList(), sonraki)

private fun ot(uuid: String, ders: Long, bas: String, dk: Long): Oturum {
    val b = OffsetDateTime.parse(bas)
    return Oturum(uuid, ders, b, b.plusMinutes(dk), dk * 60, listOf(Aralik(b, b.plusMinutes(dk))))
}

fun gecmisTestleri() {
    test("geçmiş: sayfa kapsamındaki eski günler silinir, dışındakiler kalır") {
        val t = SAAT
        var p = PcGecmisi().sayfaEkle(sayfa(gg("2026-12-01", 1L to 60), gg("2026-12-02", 1L to 60), gg("2026-12-03", 1L to 60)), null, null, t)
        p = p.sayfaEkle(sayfa(gg("2026-12-03", 2L to 120)), LocalDate.parse("2026-12-02"), null, t.plusHours(1))
        esit(listOf("2026-12-01", "2026-12-03"), p.gunler.keys.map { it.toString() })
        esit(mapOf(2L to 120L), p.gunler.getValue(LocalDate.parse("2026-12-03")).dersSn)
        esit(t.plusHours(1), p.alindi(LocalDate.parse("2026-12-05")))
        esit(t, p.alindi(LocalDate.parse("2026-12-01")))
    }
    test("geçmiş: aynı çekişin sayfaları tek kapsamda birleşir; yeni tam çekiş eskileri atar") {
        val t = SAAT
        var p = PcGecmisi().sayfaEkle(sayfa(gg("2026-01-05", 1L to 60)), null, LocalDate.parse("2026-05-01"), t)
        p = p.sayfaEkle(sayfa(gg("2026-06-05", 1L to 60)), LocalDate.parse("2026-05-02"), null, t)
        esit(1, p.kapsamlar.size); esit(null, p.kapsamlar[0].bas); esit(null, p.kapsamlar[0].bit)
        p = p.sayfaEkle(sayfa(gg("2026-12-01", 1L to 60)), LocalDate.parse("2026-11-29"), null, t.plusMinutes(1))
        esit(2, p.kapsamlar.size)
        p = p.sayfaEkle(sayfa(gg("2026-12-01", 1L to 60)), null, null, t.plusMinutes(2))
        esit(1, p.kapsamlar.size)
        esit(listOf(LocalDate.parse("2026-12-01")), p.gunler.keys.toList())
    }
    test("geçmiş: kalıcı biçim gidip gelir (virgüllü ad, boş blok); bozuk metin boş") {
        val p = PcGecmisi().sayfaEkle(sayfa(gg("2026-12-01", 1L to 60, 9L to 30, t = 30, k = emptyList())), null, null, SAAT)
        val geri = GecmisBicimi.coz(GecmisBicimi.kodla(p)).copy(kapsamlar = GecmisBicimi.kapsamCoz(GecmisBicimi.kapsamKodla(p.kapsamlar)))
        esit(p, geri)
        esit("Tarih, eski", geri.dersler[1].ad); dogru(geri.dersler[1].arsiv)
        dogru(GecmisBicimi.coz("çöp").bos); dogru(GecmisBicimi.coz(null).gunler.isEmpty())
        // ders saatleri (7. alan) gidip gelir; eski 6 alanlı satır boş ders saatiyle okunur
        val sd = gg("2026-12-02", 1L to 60, 2L to 30).copy(dersSaatSn = mapOf(1L to saat(10 to 60), 2L to saat(10 to 30)))
        val p2 = PcGecmisi().sayfaEkle(sayfa(sd), null, null, SAAT)
        esit(p2.gunler, GecmisBicimi.coz(GecmisBicimi.kodla(p2)).gunler)
        val eski = GecmisBicimi.coz("pcgecmis1\ngun,2026-12-03,0,1:60," + saat(10 to 60).joinToString(";") + ",60\n")
        esit(emptyMap<Long, List<Long>>(), eski.gunler.getValue(LocalDate.parse("2026-12-03")).dersSaatSn)
    }
    test("istatistik+geçmiş: gece 00-04 arası PC'nin canlı özeti dünündür, bugüne yazılmaz (gün aynı görünmez)") {
        val dun = BUGUN.minusDays(1)
        val h = PcGecmisi().sayfaEkle(sayfa(gg(dun.toString(), 1L to 3600)), null, null, SAAT.minusDays(1))
        val gece = OffsetDateTime.parse("2026-12-06T01:30:00+03:00")      // PC günü hâlâ 5 Aralık
        val pc = PcDurumu("PC", gece, null, BugunOzeti(3600, 7200, listOf(DersGunluk(1, "Matematik", "", 3600, 0))), DERSLER, 0)
        val bugun = istatistikOzeti(Donem.BUGUN, BUGUN, pc, DERSLER, emptyList(), emptySet(), null, h)
        esit(0L, bugun.toplamSn)
        esit(3600L, istatistikOzeti(Donem.BUGUN, dun, null, DERSLER, emptyList(), emptySet(), null, h).toplamSn)
        val hafta = istatistikOzeti(Donem.YEDI, BUGUN, pc, DERSLER, emptyList(), emptySet(), null, h)
        esit(listOf(3600L, 0L), hafta.grafik.toplam.takeLast(2))           // dünün çubuğu dünde, bugün boş
    }
    test("geçmiş: ders saati olmayan eski günler varken PC ders saati yolluyorsa bir kez tüm geçmiş çekilir") {
        val eski = gg("2026-11-01", 1L to 3600)
        val yeni = gg("2026-12-05", 1L to 3600).copy(dersSaatSn = mapOf(1L to saat(10 to 3600)))
        dogru(!PcGecmisi().sayfaEkle(sayfa(eski), null, null, SAAT).dersSaatiYenilenmeli, "eski PC: hiç ders saati yok")
        dogru(PcGecmisi().sayfaEkle(sayfa(eski, yeni), null, null, SAAT).dersSaatiYenilenmeli)
        val tam = eski.copy(dersSaatSn = mapOf(1L to saat(10 to 3600)))
        dogru(!PcGecmisi().sayfaEkle(sayfa(tam, yeni), null, null, SAAT).dersSaatiYenilenmeli, "tam çekişten sonra döngü yok")
        dogru(!PcGecmisi().sayfaEkle(sayfa(gg("2026-11-02", 1L to 60), yeni), null, null, SAAT).dersSaatiYenilenmeli,
            "çok kısa günün ders saati yuvarlanıp yok olabilir: yeniden çekişe sebep olmaz")
    }
    test("istatistik: süren ders bugünün saat grafiğine de girer") {
        val oz = istatistikOzeti(Donem.BUGUN, BUGUN, null, DERSLER, emptyList(), emptySet(), SurenPay(2, 1800), simdi = SAAT)
        esit(1800L, oz.toplamSn); esit(1800L, oz.saatlik[20])
        esit(listOf("Fizik"), oz.grafik.katmanlar.map { it.ad })
        esit(1800L, oz.grafik.toplam.sum())
    }
    test("istatistik+geçmiş: günlük grafik dersleri ayrı renkte; ders saati bilinmeyen eski gün tek renk") {
        val dun = "2026-12-05"
        val yeni = gg(dun, 1L to 3600, 2L to 1800, s = saat(9 to 1800, 10 to 3600))
            .copy(dersSaatSn = mapOf(1L to saat(10 to 3600), 2L to saat(9 to 1800)))
        val ders = listOf(Ders(1, "Matematik", "#FF8FB1"), Ders(2, "Fizik", "#6BA7FF"))
        fun oz(h: GecmisGun, o: List<Oturum> = emptyList()) = istatistikOzeti(Donem.BUGUN, LocalDate.parse(dun), null, ders, o,
            o.map { it.uuid }.toSet(), null, PcGecmisi().sayfaEkle(sayfa(h), null, null, SAAT))
        val a = oz(yeni).grafik
        esit(GrafikKipi.SAATLIK, a.kip); dogru(!a.yalnizToplam)
        esit(listOf("Matematik" to "#FF8FB1", "Fizik" to "#6BA7FF"), a.katmanlar.map { it.ad to it.renk })
        esit(3600L, a.katmanlar[0].sn[a.etiketler.indexOf("10")]); esit(1800L, a.katmanlar[1].sn[a.etiketler.indexOf("09")])
        a.toplam.indices.forEach { i -> esit(a.toplam[i], a.katmanlar.sumOf { it.sn[i] }) }
        // eski PC (ders saati yok), iki ders: tek "Toplam" katmanı (eski görünüm)
        val eski = oz(gg(dun, 1L to 3600, 2L to 1800, s = saat(9 to 1800, 10 to 3600))).grafik
        dogru(eski.yalnizToplam); esit(5400L, eski.katmanlar[0].sn.sum())
        // eski PC, tek ders: saatler o derse
        esit(listOf("Matematik"), oz(gg(dun, 1L to 3600, s = saat(10 to 3600))).grafik.katmanlar.map { it.ad })
        // eski PC iki ders + PC'de olmayan telefon oturumu: telefonunki kendi renginde, PC'ninki "Diğer"
        val tel = ot("t", 2, "2026-12-05T14:00:00+03:00", 20)
        esit(listOf("Fizik", "Diğer"), oz(gg(dun, 1L to 3600, 2L to 1800, s = saat(9 to 1800, 10 to 3600)), listOf(tel)).grafik.katmanlar.map { it.ad })
        // yuvarlama farkı (ders dakikaları toplamdan 1 dk az): ayrı "Diğer" katmanı açılmaz
        val yuv = gg(dun, 1L to 3600, s = saat(10 to 3660)).copy(dersSaatSn = mapOf(1L to saat(10 to 3600)))
        esit(listOf("Matematik"), oz(yuv).grafik.katmanlar.map { it.ad })
    }
    test("geçmiş: depo kalıcı (dosya + kapsam), dosya yoksa kapsam yok sayılır, sil temizler") { runBlocking {
        val kv = BellekDepolama(); val dosya = BellekMetinDosyasi()
        val d = KaliciYerelDepo(kv, dosya)
        d.pcGecmisiYaz(sayfa(gg("2026-12-01", 1L to 60)), null, null, SAAT)
        val d2 = KaliciYerelDepo(BellekDepolama(kv.icerik), BellekMetinDosyasi(dosya.icerik))
        esit(d.pcGecmisi.value, d2.pcGecmisi.value)
        esit(3600L, d2.pcGecmisi.value.gunlukHedefSn)
        val d3 = KaliciYerelDepo(BellekDepolama(kv.icerik), BellekMetinDosyasi(null))
        dogru(d3.pcGecmisi.value.bos, "dosyasız kapsam kullanılmamalı")
        // Değişmeyen gün verisinde dosya yeniden yazılmaz (yalnız kapsam).
        dosya.icerik = "DOKUNULMADI-" + dosya.icerik
        val oncesi = dosya.icerik
        d.pcGecmisiYaz(sayfa(gg("2026-12-01", 1L to 60)), null, null, SAAT.plusMinutes(1))
        esit(oncesi, dosya.icerik)
        esit(SAAT.plusMinutes(1), d.pcGecmisi.value.sonAlindi)
        d.pcGecmisiSil()
        dogru(d.pcGecmisi.value.bos); esit(null, dosya.icerik); esit(null, kv.icerik[KaliciYerelDepo.GECMIS_KAPSAM])
    } }

    // ------------------------------------------------------------------ istatistik + geçmiş
    // Geçmiş 4 Ara 12:00'de çekildi. 4 Ara: Matematik 60 dk (PC) + Fizik 20 dk (telefondan gelmiş 'g', t=1200).
    val cekis = OffsetDateTime.parse("2026-12-04T12:00:00+03:00")
    val gecmis = PcGecmisi().sayfaEkle(
        sayfa(gg("2026-12-04", 1L to 3600, 2L to 1200, t = 1200, k = listOf(3600, 1200)),
            gg("2026-11-20", 1L to 1800, k = listOf(1800))),
        null, null, cekis,
    )
    val g = ot("g", 2, "2026-12-04T10:00:00+03:00", 20)            // gönderildi, çekişten önce bitti -> PC'de
    val y = ot("y", 1, "2026-12-04T11:00:00+03:00", 10)            // gönderilmedi -> eklenir
    val yeni = ot("yeni", 1, "2026-12-05T09:00:00+03:00", 15)      // gönderildi ama çekişten SONRA -> eklenir

    test("istatistik+geçmiş: PC günü + PC'de olmayan telefon oturumları, çift sayım yok") {
        val oz = istatistikOzeti(Donem.YEDI, BUGUN, null, DERSLER, listOf(g, y, yeni), setOf("y"), null, gecmis)
        esit((60 + 20 + 10 + 15) * 60L, oz.toplamSn)
        esit((20 + 10 + 15) * 60L, oz.telefonSn)
        esit(60 * 60L, oz.pcSn)
        dogru(oz.pcVar && !oz.pcYalnizBugun)
        esit(listOf(1L to 85 * 60L, 2L to 20 * 60L), oz.dersler.map { it.id to it.sn })
        esit(2, oz.calisilanGun)
        esit(EnUzunGun(LocalDate.parse("2026-12-04"), 90 * 60L), oz.enUzunGun)
        esit(3600L, oz.hedefSn)
        esit(Math.round(105 * 60 * 100.0 / (3600 * 7)).toInt(), oz.hedefYuzde)
        // Bloklar: PC'nin iki bloğu + telefondan y ve yeni (PC'de olmayan)
        esit(4, oz.bloklar.sayi)
        // Saatlik: PC 10:00'da 80 dk + y 11:00 10 dk + yeni 09:00 15 dk
        esit(80 * 60L, oz.saatlik[10]); esit(10 * 60L, oz.saatlik[11]); esit(15 * 60L, oz.saatlik[9])
    }
    test("istatistik+geçmiş: canlı PC özetinin günü geçmişten alınmaz; bugün gunOzeti kuralı") {
        val bugunGecmis = gecmis.sayfaEkle(sayfa(gg("2026-12-06", 1L to 9999)), BUGUN, null, SAAT.minusMinutes(1))
        val pc = PcDurumu("PC", SAAT, null, BugunOzeti(1800, 7200, listOf(DersGunluk(1, "Matematik", "", 1800, 0))), DERSLER, 0)
        val oz = istatistikOzeti(Donem.BUGUN, BUGUN, pc, DERSLER, emptyList(), emptySet(), null, bugunGecmis)
        esit(1800L, oz.toplamSn)
        val h = istatistikOzeti(Donem.YEDI, BUGUN, pc, DERSLER, listOf(g), emptySet(), null, bugunGecmis)
        esit((60 + 20) * 60L + 1800, h.toplamSn)
        // Canlı özet yokken geçmişteki bugün kullanılır.
        esit(9999L, istatistikOzeti(Donem.BUGUN, BUGUN, null, DERSLER, emptyList(), emptySet(), null, bugunGecmis).toplamSn)
    }
    test("istatistik+geçmiş: Tümü ilk..son veri günü; 60 günden uzunsa haftalık, hedef × 7") {
        val uzun = PcGecmisi().sayfaEkle(sayfa(gg("2026-08-01", 1L to 600), gg("2026-10-15", 2L to 1200), gg("2026-12-01", 1L to 300)),
            null, null, SAAT)
        val oz = istatistikOzeti(Donem.TUMU, BUGUN, null, DERSLER, emptyList(), emptySet(), null, uzun)
        esit(LocalDate.parse("2026-08-01"), oz.bas); esit(LocalDate.parse("2026-12-01"), oz.bit)
        esit(GrafikKipi.HAFTALIK, oz.grafik.kip)
        esit("1 Ağu", oz.grafik.etiketler.first())
        esit(2100L, oz.grafik.toplam.sum()); esit(2100L, oz.toplamSn)
        esit(3600L * 7, oz.grafik.hedefSn)
        esit("Matematik", oz.dersler.first { it.id == 1L }.ad)
        esit("Fizik", oz.dersler.first { it.id == 2L }.ad)                 // telefondaki ders listesinden
        val kisa = istatistikOzeti(Donem.TUMU, BUGUN, null, DERSLER, emptyList(), emptySet(), null, gecmis)
        esit(GrafikKipi.GUNLUK, kisa.grafik.kip)
        dogru(donemAltBasligi(kisa).endsWith("· Tüm zamanlar"))
    }
    test("istatistik: PC saat dağıtma, blok ve medyan kuralları") {
        val a = saatleriDagit(ot("a", 1, "2026-12-04T10:30:00+03:00", 60).copy(netSn = 3000))
        esit(1500.0, a[10]); esit(1500.0, a[11]); esit(3000.0, a.sum())
        val gece = saatleriDagit(ot("b", 1, "2026-12-04T23:30:00+03:00", 60))
        esit(3600.0, gece[23])
        val l = listOf(ot("1", 1, "2026-12-04T10:00:00+03:00", 20), ot("2", 1, "2026-12-04T10:21:00+03:00", 10),
            ot("3", 2, "2026-12-04T10:32:00+03:00", 10), ot("4", 2, "2026-12-04T10:50:00+03:00", 5))
        esit(listOf(1800L, 600L, 300L), yerelBloklar(l))
        val b = blokOzeti(listOf(600, 3000, 1500, 6000))
        esit(4, b.sayi); esit(2250L, b.medyanSn); esit(6000L, b.enUzunSn); esit(listOf(1, 1, 1, 1), b.dagilim.map { it.second })
        esit(1500L, blokOzeti(listOf(600, 1500, 3000)).medyanSn)
        esit("<%1", yuzdeMetni(0.4)); esit("%12", yuzdeMetni(12.4))
    }
}
