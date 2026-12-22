package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.engelSeridiMetni
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.seritPencereleri
import com.opus.sayac.ui.istatistik.Donem
import com.opus.sayac.ui.istatistik.SurenPay
import com.opus.sayac.ui.istatistik.istatistikOzeti
import com.opus.sayac.ui.program.BlokHali
import com.opus.sayac.ui.program.blokHali
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcGecmisi
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.ProgramBicimi
import com.opus.sayac.veri.ProgramDersi
import com.opus.sayac.veri.sahte.SahteProgramPc
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime

/* 22 Aralık telefon taraması: "bugün" her ekranda aynı mantıksal gün (04:00), şerit ve önbellek sınırları. */

private fun an(s: String) = OffsetDateTime.parse("$s:00+03:00")
private fun ot(id: String, bas: String, bit: String) =
    Aralik(an(bas), an(bit)).let { Oturum(id, 1, it.basladi, it.bitti, it.sureSn, listOf(it)) }

fun gunSiniriTestleri() {
    val dersler = listOf(Ders(1, "Matematik", "#FF8FB1"))
    val gece = an("2026-12-22T01:00")
    val gun = PcGecmisi().pcGunu(gece)                       // IstatistikSayfasi'nın "bugün"ü
    fun bugunSn(bugun: LocalDate, l: List<Oturum>, s: SurenPay?, simdi: OffsetDateTime) =
        istatistikOzeti(Donem.BUGUN, bugun, null, dersler, l, l.map { it.uuid }.toSet(), s, simdi = simdi).toplamSn

    test("gün sınırı: 01:00'de İstatistik 'Bugün' Ana sayfadaki 'Bugün' ile aynı") {
        val l = listOf(ot("a", "2026-12-21T20:00", "2026-12-21T22:00"), ot("b", "2026-12-22T00:10", "2026-12-22T00:50"))
        esit(LocalDate.parse("2026-12-21"), gun)
        esit(9600L, gunOzeti(gun, null, l, setOf("a", "b"), 0L).toplamSn)
        esit(9600L, bugunSn(gun, l, null, gece))
    }
    test("gün sınırı: gece süren ders durdurulunca 'Bugün'den kaybolmaz") {
        esit(3000L, bugunSn(gun, emptyList(), SurenPay(1, 3000, gun), gece))
        esit(3000L, bugunSn(gun, listOf(ot("c", "2026-12-22T00:10", "2026-12-22T01:00")), null, gece))
    }
    test("gün sınırı: 04:00'ü aşan süren ders başladığı günde kalır, dönem toplamında bir kez sayılır") {
        val sabah = an("2026-12-22T05:00"); val bugun = PcGecmisi().pcGunu(sabah)
        val s = SurenPay(1, 7200, PcGecmisi().pcGunu(an("2026-12-22T03:00")))
        esit(0L, bugunSn(bugun, emptyList(), s, sabah))
        esit(7200L, istatistikOzeti(Donem.YEDI, bugun, null, dersler, emptyList(), emptySet(), s, simdi = sabah).toplamSn)
    }
    test("gün sınırı: bugünkü blokların hâli tarihle; 01:00'de dünün bloğu geçmiştir") {
        val b = PlanliBlok(1, LocalTime.of(15, 0), LocalTime.of(16, 0))
        fun hal(s: String) = blokHali(gun, b, an(s).toLocalDateTime())
        esit(BlokHali.GECTI, hal("2026-12-22T01:00")); esit(BlokHali.GECTI, hal("2026-12-21T16:00"))
        esit(BlokHali.SURUYOR, hal("2026-12-21T15:00")); esit(BlokHali.SIRADAKI, hal("2026-12-21T14:59"))
    }
    test("engel şeridi: aynı saat bir kez yazılır; acil hak yalnız kendi gününün penceresini kaldırır") {
        esit("Engel 00:00–08:00", engelSeridiMetni(seritPencereleri(listOf(0 to 480), listOf(0 to 480))))
        val b = listOf(1020 to 1140); val y = listOf(0 to 120)
        esit("Engel 00:00–02:00", engelSeridiMetni(seritPencereleri(b, y, bugunKalkti = true)))
        esit(listOf(true, false), seritPencereleri(b, y, bugunKalkti = true).map { it.kalkti })
        esit("Engel bugün kapalı", engelSeridiMetni(seritPencereleri(b, emptyList(), bugunKalkti = true)))
        esit("Engel 17:00–19:00", engelSeridiMetni(seritPencereleri(b, y, yarinKalkti = true)))    // gece 01:00: takvim günü yarın
    }
    test("program önbelleği: ileri ya da geri gezinmek bu haftayı ve açılan haftayı atmaz") {
        val pzt = LocalDate.parse("2026-12-07")
        val h = SahteProgramPc(LocalDate.parse("2026-12-09"), listOf(ProgramDersi(1, "Matematik", "#FF8FB1")), mapOf((0 to 1L) to 60), true).hafta(null)
        for (yon in listOf(1L, -1L)) {
            var l = listOf(h)
            for (i in 1..12) {
                l = ProgramBicimi.ekle(l, h.copy(hafta = pzt.plusWeeks(yon * i)))
                dogru(l.any { it.hafta == pzt } && l.last().hafta == pzt.plusWeeks(yon * i), "kalan ${l.map { it.hafta }}")
            }
            esit(ProgramBicimi.EN_COK_HAFTA, l.size)
        }
    }
}
