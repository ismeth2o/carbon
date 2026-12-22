package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.EngelSaatiKurali
import com.opus.sayac.veri.OdakKurali
import com.opus.sayac.veri.OdakKurali.IkinciSoru
import com.opus.sayac.veri.OdakKurali.PlanAraligi
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime
import java.time.ZoneOffset

/* Aşama 3, A3 işinin birim testleri (TestKosucu bunu çağırır). Bu dosya yalnız A3 işine aittir. */

/** Aralık 2026, +03:00: 14 Pazartesi … 20 Pazar. */
private fun sn(gun: Int, sa: Int, dk: Int = 0): Long =
    OffsetDateTime.of(2026, 12, gun, sa, dk, 0, 0, ZoneOffset.ofHours(3)).toEpochSecond()

private fun dk(sa: Int, d: Int = 0) = sa * 60 + d

private fun pen(gun: Int, bas: Int, bit: Int) = TakvimPenceresi(gun, bas, bit)

private fun cz(vararg p: TakvimPenceresi, gevsetme: Boolean = true) =
    TakvimCizelgesi(180, listOf(TakvimSurumu(0L, p.toList())), "0123456789abcdef", gevsetme)

internal fun a3Testleri() {
    // ------------------------------------------------------------ sıradaki pencere ve soru zamanı
    val pzt = cz(pen(0, dk(17), dk(19)))
    test("A3: sıradaki başlangıç Pzt 17:00, soru alarmı 16:45") {
        esit(sn(14, 17), OdakKurali.siradakiBaslangic(pzt, sn(14, 12))?.basSn)
        esit(sn(14, 16, 45), OdakKurali.sonrakiTetik(pzt, sn(14, 12), null, null))
    }
    test("A3: soru yalnız başlangıçtan önceki 16 dk içinde, pencere başladıysa sorulmaz") {
        esit(null, OdakKurali.simdiSorulacak(pzt, sn(14, 16, 40), null))
        esit(sn(14, 17), OdakKurali.simdiSorulacak(pzt, sn(14, 16, 44), null)?.basSn)
        esit(sn(14, 17), OdakKurali.simdiSorulacak(pzt, sn(14, 16, 59), null)?.basSn)
        esit(null, OdakKurali.simdiSorulacak(pzt, sn(14, 17), null))
        esit(null, OdakKurali.simdiSorulacak(pzt, sn(14, 17, 5), null))
    }
    test("A3: başlangıca 5 dk kala kurulursa alarm hemen") {
        esit(sn(14, 16, 55), OdakKurali.sonrakiTetik(pzt, sn(14, 16, 55), null, null))
    }
    test("A3: aynı pencere iki kez sorulmaz, sıradaki hafta") {
        esit(null, OdakKurali.simdiSorulacak(pzt, sn(14, 16, 50), sn(14, 17)))
        esit(sn(21, 17), OdakKurali.siradakiSoru(pzt, sn(14, 16, 50), sn(14, 17))?.basSn)
    }
    test("A3: takvim yok ya da boş: soru yok") {
        esit(null, OdakKurali.sonrakiTetik(null, sn(14, 12), null, null))
        esit(null, OdakKurali.sonrakiTetik(cz(), sn(14, 12), null, null))
    }

    // ------------------------------------------------------------ gece yarısı, art arda
    val gece = cz(pen(0, dk(23), 1440), pen(1, 0, dk(1)))
    test("A3: gece yarısını aşan pencere: 00:00 devamı yeni başlangıç değil") {
        esit(sn(14, 23), OdakKurali.siradakiBaslangic(gece, sn(14, 22))?.basSn)
        dogru(!OdakKurali.yeniBaslangicMi(gece, sn(15, 0)))
        esit(sn(21, 23), OdakKurali.siradakiSoru(gece, sn(14, 23, 30), sn(14, 23))?.basSn)
    }
    test("A3: Pazar 23:50 penceresi: soru Pazar, erteleme tuşu 00:05") {
        val q = OdakKurali.siradakiBaslangic(cz(pen(6, dk(23, 50), 1440), pen(0, 0, dk(1))), sn(20, 20))!!
        esit(sn(20, 23, 50), q.basSn)
        esit("00:05'te sor", OdakKurali.ertelemeTusu(q))
    }
    test("A3: art arda pencereler: 10 dk'dan kısa ara tek odak, uzun ara ayrı soru") {
        val kisa = cz(pen(0, dk(17), dk(18)), pen(0, dk(18, 5), dk(19)))
        dogru(!OdakKurali.yeniBaslangicMi(kisa, sn(14, 18, 5)))
        esit(sn(21, 17), OdakKurali.siradakiSoru(kisa, sn(14, 17, 30), sn(14, 17))?.basSn)
        val uzun = cz(pen(0, dk(17), dk(18)), pen(0, dk(19), dk(20)))
        esit(sn(14, 19), OdakKurali.siradakiSoru(uzun, sn(14, 17, 30), sn(14, 17))?.basSn)
        esit(sn(14, 18, 45), OdakKurali.sonrakiTetik(uzun, sn(14, 17, 30), sn(14, 17), null))
    }
    test("A3: art arda günler: Pzt sorulduysa sıradaki Salı") {
        val ikiGun = cz(pen(0, dk(17), dk(18)), pen(1, dk(17), dk(18)))
        esit(sn(15, 17), OdakKurali.siradakiSoru(ikiGun, sn(14, 17, 30), sn(14, 17))?.basSn)
    }

    // ------------------------------------------------------------ alarm kararı, ders sürüyorken
    test("A3: alarm: soru gösterilir ve son yazılır") {
        val k = OdakKurali.alarmKarari(pzt, sn(14, 16, 50), null, null, dersSuruyor = false)
        esit(sn(14, 17), k.soru?.basSn)
        esit(sn(14, 17), k.son)
        esit(null, k.ikinci)
    }
    test("A3: ders sürüyorken soru gösterilmez ama soruldu sayılır") {
        val k = OdakKurali.alarmKarari(pzt, sn(14, 16, 50), null, null, dersSuruyor = true)
        esit(null, k.soru)
        esit(sn(14, 17), k.son)
    }
    test("A3: erken alarm: hiçbir şey değişmez") {
        esit(OdakKurali.AlarmKarari(null, null, null, null), OdakKurali.alarmKarari(pzt, sn(14, 16), null, null, false))
    }

    // ------------------------------------------------------------ erteleme
    test("A3: erteleme 17:15, ikinci soru bir kez, ders başladıysa sorulmaz") {
        esit(sn(14, 17, 15), OdakKurali.ertelemeAni(sn(14, 17)))
        esit(IkinciSoru.BEKLE, OdakKurali.ikinciSoru(pzt, sn(14, 17, 10), sn(14, 17)))
        esit(IkinciSoru.GOSTER, OdakKurali.ikinciSoru(pzt, sn(14, 17, 15), sn(14, 17)))
        esit(IkinciSoru.SIL, OdakKurali.ikinciSoru(pzt, sn(14, 17, 31), sn(14, 17)))
        esit(null, OdakKurali.ikinciSoru(pzt, sn(14, 17, 15), null))
        val k = OdakKurali.alarmKarari(pzt, sn(14, 17, 16), sn(14, 17), sn(14, 17), dersSuruyor = false)
        esit(sn(14, 17), k.ikinci?.basSn)
        esit(null, k.ertelenen)
        esit(null, k.soru)
        val s = OdakKurali.alarmKarari(pzt, sn(14, 17, 16), sn(14, 17), sn(14, 17), dersSuruyor = true)
        esit(null, s.ikinci)
        esit(null, s.ertelenen)
    }
    test("A3 (kontrol): erteleme: pencere bitip yeni pencere başladıysa ikinci soru düşer; gece yarısı devamında gelir") {
        val iki = cz(pen(0, dk(17), dk(17, 8)), pen(0, dk(17, 20), dk(18)))
        esit(IkinciSoru.SIL, OdakKurali.ikinciSoru(iki, sn(14, 17, 25), sn(14, 17)))
        val kisaAra = cz(pen(0, dk(17), dk(17, 10)), pen(0, dk(17, 12), dk(18)))
        esit(IkinciSoru.GOSTER, OdakKurali.ikinciSoru(kisaAra, sn(14, 17, 15), sn(14, 17)))
        val gyarisi = cz(pen(6, dk(23, 50), 1440), pen(0, 0, dk(1, 0)))
        esit(IkinciSoru.GOSTER, OdakKurali.ikinciSoru(gyarisi, sn(21, 0, 5), sn(20, 23, 50)))
    }
    test("A3: erteleme: pencere bittiyse sorulmaz") {
        val kisa = cz(pen(0, dk(17), dk(17, 15)))
        esit(IkinciSoru.SIL, OdakKurali.ikinciSoru(kisa, sn(14, 17, 16), sn(14, 17)))
    }
    test("A3: bekleyen erteleme alarmı sıradaki sorudan önce") {
        esit(sn(14, 17, 15), OdakKurali.sonrakiTetik(pzt, sn(14, 17, 2), sn(14, 17), sn(14, 17)))
        esit(sn(21, 16, 45), OdakKurali.sonrakiTetik(pzt, sn(14, 17, 40), sn(14, 17), sn(14, 17)))
    }
    test("A3: erteleme tuşu ve metinler") {
        val q = OdakKurali.siradakiBaslangic(pzt, sn(14, 12))!!
        esit("17:15'te sor", OdakKurali.ertelemeTusu(q))
        esit("17:00'de odak saati başlıyor. Kimya ile 5 dk?", OdakKurali.metin(q, "Kimya"))
        esit("Bir ders ile 5 dk?", OdakKurali.soru(null))
        esit("Odak saati 17:00'de başladı.", OdakKurali.ikinciBaslik(q))
        val yarim = OdakKurali.siradakiBaslangic(cz(pen(0, dk(16, 30), dk(18))), sn(14, 12))!!
        esit("16:30'da odak saati başlıyor.", OdakKurali.baslik(yarim))
        esit("16:45'te sor", OdakKurali.ertelemeTusu(yarim))
    }

    // ------------------------------------------------------------ saat değişimi
    test("A3: saat ileri alınıp geri getirildi: bir günden ileri son / erteleme yok sayılır") {
        esit(sn(14, 17), OdakKurali.simdiSorulacak(pzt, sn(14, 16, 50), sn(17, 17))?.basSn)
        esit(IkinciSoru.SIL, OdakKurali.ikinciSoru(pzt, sn(14, 17, 15), sn(16, 17)))
        esit(null, OdakKurali.ertelemeGecerli(sn(16, 17), sn(14, 17)))
    }
    test("A3: eski son (geçen hafta) bu haftanın sorusunu engellemez") {
        esit(sn(14, 17), OdakKurali.simdiSorulacak(pzt, sn(14, 16, 50), sn(7, 17))?.basSn)
    }
    test("A3: gün sınırları takvimin ofsetiyle (telefon dilimi etkilemez)") {
        val utc = TakvimCizelgesi(0, listOf(TakvimSurumu(0L, listOf(pen(0, dk(17), dk(19))))))
        esit(OffsetDateTime.of(2026, 12, 14, 17, 0, 0, 0, ZoneOffset.UTC).toEpochSecond(),
            OdakKurali.siradakiBaslangic(utc, sn(14, 12))?.basSn)
    }
    test("A3: sürüm değişimi: yarından itibaren kaldırılan pencere yarın sorulmaz") {
        val c = TakvimCizelgesi(180, listOf(
            TakvimSurumu(0L, listOf(pen(0, dk(17), dk(19)), pen(1, dk(17), dk(19)))),
            TakvimSurumu(sn(15, 0), listOf(pen(0, dk(17), dk(19)))),
        ))
        esit(sn(14, 17), OdakKurali.siradakiBaslangic(c, sn(14, 12))?.basSn)
        esit(sn(21, 17), OdakKurali.siradakiSoru(c, sn(14, 18), sn(14, 17))?.basSn)
    }

    // ------------------------------------------------------------ ders seçimi
    val mevcut = setOf(1L, 2L, 3L)
    test("A3: ders: pencere başında süren planlı blok") {
        val l = listOf(PlanAraligi(2, sn(14, 16, 30), sn(14, 17, 30)), PlanAraligi(3, sn(14, 17, 5), sn(14, 18)))
        esit(2L, OdakKurali.dersSec(l, sn(14, 17), 1L, mevcut))
    }
    test("A3: ders: 15 dk içinde başlayan en yakın blok") {
        val l = listOf(PlanAraligi(3, sn(14, 17, 10), sn(14, 18)), PlanAraligi(2, sn(14, 17, 5), sn(14, 17, 10)))
        esit(2L, OdakKurali.dersSec(l, sn(14, 17), 1L, mevcut))
        esit(1L, OdakKurali.dersSec(listOf(PlanAraligi(3, sn(14, 17, 20), sn(14, 18))), sn(14, 17), 1L, mevcut))
    }
    test("A3: ders: blok yoksa son seçilen, o da yoksa null; listede olmayan ders atlanır") {
        esit(1L, OdakKurali.dersSec(emptyList(), sn(14, 17), 1L, mevcut))
        esit(null, OdakKurali.dersSec(emptyList(), sn(14, 17), null, mevcut))
        esit(null, OdakKurali.dersSec(emptyList(), sn(14, 17), 9L, mevcut))
        esit(1L, OdakKurali.dersSec(listOf(PlanAraligi(9, sn(14, 17), sn(14, 18))), sn(14, 17), 1L, mevcut))
    }

    // ------------------------------------------------------------ planlı hatırlatmayla çakışma
    test("A3: çakışma: blok pencereyle aynı ya da 15 dk içinde başlıyorsa planlı hatırlatma susar") {
        dogru(OdakKurali.planliyiKapsar(pzt, sn(14, 17)))
        dogru(OdakKurali.planliyiKapsar(pzt, sn(14, 17, 10)))
        dogru(OdakKurali.planliyiKapsar(pzt, sn(14, 16, 45)))
        dogru(!OdakKurali.planliyiKapsar(pzt, sn(14, 17, 30)), "pencere içindeki sonraki blok hatırlatılır")
        dogru(!OdakKurali.planliyiKapsar(pzt, sn(14, 15)))
        dogru(!OdakKurali.planliyiKapsar(null, sn(14, 17)))
        dogru(!OdakKurali.planliyiKapsar(gece, sn(15, 0)), "gece yarısı devamı yeni başlangıç değil")
    }

    // ------------------------------------------------------------ Program: engel saati anahtarı
    val pazartesi = LocalDate.of(2026, 12, 14)
    val blok = PlanliBlok(1, LocalTime.of(17, 0), LocalTime.of(18, 0))
    val p = EngelSaatiKurali.pencere(pazartesi, blok)
    val an = sn(14, 12)
    test("A3: blok -> haftalık pencere (0 = Pazartesi)") {
        esit(pen(0, dk(17), dk(18)), p)
        esit(6, EngelSaatiKurali.pencere(LocalDate.of(2026, 12, 20), blok).gun)
    }
    test("A3: anahtar: takvim yok / geçmiş gün devre dışı; bağlantısız açmak serbest, kapatmak değil") {
        esit(EngelSaatiKurali.Hal(false, false, EngelSaatiKurali.NOT_TAKVIM_YOK, null),
            EngelSaatiKurali.hal(null, p, an, canli = true, gecmis = false))
        esit(EngelSaatiKurali.NOT_GECMIS, EngelSaatiKurali.hal(cz(), p, an, true, true).not)
        // bağlantısız: açmak (sıkılaştırma) serbest, takvim hiç gelmemiş olsa da
        esit(EngelSaatiKurali.Hal(false, true, null, null), EngelSaatiKurali.hal(cz(), p, an, false, false))
        esit(EngelSaatiKurali.Hal(false, true, null, null), EngelSaatiKurali.hal(null, p, an, false, false))
        // bağlantısız kapatmak (gevşetme) yok
        val acikPc = EngelSaatiKurali.hal(cz(pen(0, dk(17), dk(18))), p, an, false, false)
        dogru(acikPc.acik && !acikPc.etkin)
        esit(EngelSaatiKurali.NOT_CEVRIMDISI, acikPc.not)
    }
    test("A3: anahtar: telefondan eklenmiş (PC'ye henüz gitmemiş) saat açık görünür, buradan kapanmaz") {
        for (canli in listOf(true, false)) {
            val h = EngelSaatiKurali.hal(cz(), p, an, canli, false, yerel = listOf(pen(0, dk(16), dk(19))))
            dogru(h.acik && !h.etkin, "canli=$canli")
            esit(EngelSaatiKurali.NOT_YEREL, h.not)
        }
        // başka günün yerel saati bu bloğu açmaz
        dogru(!EngelSaatiKurali.hal(cz(), p, an, false, false, yerel = listOf(pen(1, dk(17), dk(18)))).acik)
    }
    test("A3: anahtar: kapalı ve açılabilir (eklemek izinsiz de serbest); kısa blok") {
        esit(EngelSaatiKurali.Hal(false, true, null, null), EngelSaatiKurali.hal(cz(), p, an, true, false))
        esit(EngelSaatiKurali.Hal(false, true, null, null), EngelSaatiKurali.hal(cz(gevsetme = false), p, an, true, false))
        esit(EngelSaatiKurali.NOT_KISA, EngelSaatiKurali.hal(cz(), pen(0, dk(17), dk(17, 10)), an, true, false).not)
    }
    test("A3: anahtar: zaten kapsıyorsa açık görünür; kaldırma izni yoksa devre dışı") {
        val h = EngelSaatiKurali.hal(cz(pen(0, dk(16), dk(19))), p, an, true, false)
        dogru(h.acik && h.etkin)
        val izinsiz = EngelSaatiKurali.hal(cz(pen(0, dk(17), dk(18)), gevsetme = false), p, an, true, false)
        dogru(izinsiz.acik && !izinsiz.etkin)
        esit(EngelSaatiKurali.NOT_KALDIRMA_IZNI, izinsiz.not)
    }
    test("A3: anahtar: kaldırma bekliyor: kapalı + amber rozet anı") {
        val c = TakvimCizelgesi(180, listOf(
            TakvimSurumu(0L, listOf(pen(0, dk(17), dk(18)))),
            TakvimSurumu(sn(15, 0), emptyList()),
        ), "0123456789abcdef", true)
        val h = EngelSaatiKurali.hal(c, p, an, true, false)
        dogru(!h.acik && h.etkin)
        esit(sn(15, 0), h.bekleyenAn)
        esit("Yarın 00:00'da geçerli", EngelSaatiKurali.rozet(sn(15, 0), an, 180))
        esit("Öbür gün 00:00'da geçerli", EngelSaatiKurali.rozet(sn(16, 0), sn(14, 23, 30), 180))
        esit("18 Aralık 00:00'da geçerli", EngelSaatiKurali.rozet(sn(18, 0), an, 180))
    }
    test("A3: ekle / çıkar: daha geniş pencere bölünür, 15 dk'dan kısa parça kalırsa null") {
        esit(listOf(pen(0, dk(16), dk(18)), pen(1, dk(9), dk(10))),
            EngelSaatiKurali.ekle(listOf(pen(0, dk(16), dk(17)), pen(1, dk(9), dk(10))), p))
        esit(listOf(pen(0, dk(16), dk(17)), pen(0, dk(18), dk(19))), EngelSaatiKurali.cikar(listOf(pen(0, dk(16), dk(19))), p))
        esit(emptyList<TakvimPenceresi>(), EngelSaatiKurali.cikar(listOf(pen(0, dk(17), dk(18))), p))
        esit(null, EngelSaatiKurali.cikar(listOf(pen(0, dk(17), dk(18, 10))), p))
        esit(listOf(pen(2, dk(17), dk(18))), EngelSaatiKurali.cikar(listOf(pen(2, dk(17), dk(18))), p))
        val parca = EngelSaatiKurali.hal(cz(pen(0, dk(16, 50), dk(18))), p, an, true, false)
        dogru(parca.acik && !parca.etkin)
        esit(EngelSaatiKurali.NOT_PARCA, parca.not)
    }
    test("A3: anahtarın eklediği pencere ~10 dk önce sorulur") {
        val c = cz(*EngelSaatiKurali.ekle(emptyList(), p).toTypedArray())
        esit(sn(14, 17), OdakKurali.simdiSorulacak(c, sn(14, 16, 50), null)?.basSn)
    }
}
