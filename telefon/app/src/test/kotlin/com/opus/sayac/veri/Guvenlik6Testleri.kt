package com.opus.sayac.veri

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolProgram
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.sahte.SahteProgramPc
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/*
 * 6. güvenlik taraması (planlı saatler): bildirim niyeti jetonu (dışa açık AnaEtkinlik'e sahte `planli_ders`),
 * ileri tarihli "son gösterilen" kaydı hatırlatmaları susturmaz, bozuk önbellek ağ çözücüsü kadar katı reddedilir,
 * düşmanca PC cevabı çözücüyü çökertmez (yalnız Json.Hata).
 */

private val G6_CRS: LocalDate = LocalDate.parse("2026-12-09")
private val G6_DRS = listOf(ProgramDersi(1, "Matematik", "#FF8FB1"), ProgramDersi(2, "Fizik", "#6BA7FF"))

private fun g6Blok(d: Long, a: String, b: String) = PlanliBlok(d, LocalTime.parse(a), LocalTime.parse(b))
private fun g6Pc() = SahteProgramPc(G6_CRS, G6_DRS, (0..6).associate { (it to 1L) to 60 }, true, saatDestegi = true)

fun guvenlik6Testleri() {
    // ------------------------------------------------------------ niyet jetonu
    test("güvenlik 6: bildirim niyeti yalnız doğru jetonla ders seçtirir") {
        val j = PlanliNiyetKurali.yeniJeton()
        val k = PlanliNiyetKurali
        esit(32, j.length)
        dogru(j.all { it in '0'..'9' || it in 'a'..'f' }, "onaltılık")
        dogru(j != PlanliNiyetKurali.yeniJeton(), "her kurulumda farklı")
        esit(7L, k.ders(7L, j, j, gecmistenAcildi = false))
        esit(null, k.ders(7L, null, j, false))                                // başka uygulama: jetonsuz
        esit(null, k.ders(7L, "0".repeat(32), j, false))                      // tahmin
        esit(null, k.ders(7L, j.dropLast(1), j, false))                       // kısa
        esit(null, k.ders(7L, j + "0", j, false))                             // uzun
        esit(null, k.ders(7L, j, null, false))                                // jeton hiç üretilmemiş (bildirim yok)
        esit(null, k.ders(7L, "", "", false))                                 // boş jeton eşit sayılmaz
        esit(null, k.ders(7L, j, j, gecmistenAcildi = true))                  // "Son uygulamalar"dan yeniden açılış
        esit(null, k.ders(-1L, j, j, false))
    }

    // ------------------------------------------------------------ hatırlatma durumu
    test("güvenlik 6: çok ileri tarihli 'son gösterilen' hatırlatmaları susturmaz") {
        val p = g6Pc()
        p.saatleriYaz(G6_CRS, listOf(g6Blok(1, "15:00", "16:00")))
        val h = listOf(p.hafta())
        val simdi = G6_CRS.atTime(10, 0)
        val gelecek = LocalDateTime.parse("2030-01-01T00:00")
        val r = PlanliHatirlatmaKurali.siradaki(h, simdi, gelecek)
        esit(G6_CRS.atTime(15, 0), r?.gb?.basAn)
        esit(G6_CRS.atTime(15, 0), PlanliHatirlatmaKurali.simdiGosterilecek(h, G6_CRS.atTime(14, 46), gelecek)?.basAn)
        // Olağan kayıt (az önce gösterilen blok) hâlâ ikinci kez gösterilmez.
        esit(null, PlanliHatirlatmaKurali.simdiGosterilecek(h, G6_CRS.atTime(14, 50), G6_CRS.atTime(15, 0)))
        esit(null, PlanliHatirlatmaKurali.gecerliSon(simdi.plusDays(2), simdi))
        esit(simdi.plusMinutes(16), PlanliHatirlatmaKurali.gecerliSon(simdi.plusMinutes(16), simdi))
    }

    // ------------------------------------------------------------ önbellek
    test("güvenlik 6: bozuk önbellek bloğu haftayı atlatır (çökme yok)") {
        val p = g6Pc()
        p.saatleriYaz(G6_CRS, listOf(g6Blok(1, "15:00", "16:00")))
        p.yapilan[G6_CRS] = mapOf(1L to 20)
        val w = p.hafta()
        val metin = ProgramBicimi.kodla(listOf(w))
        esit(listOf(w), ProgramBicimi.coz(metin))
        fun bos(m: String, ad: String) = dogru(ProgramBicimi.coz(m).isEmpty(), ad)
        bos(metin.replace("15:00~16:00", "16:00~15:00"), "ters blok")
        bos(metin.replace("15:00~16:00", "15:00~15:00"), "sıfır süre")
        bos(metin.replace("1~15:00~16:00", (0 until 49).joinToString(";") { "1~10:00~10:30" }), "49 blok")
        bos(metin.replace("1~15:00~16:00", "1~15:00"), "eksik alan")
        bos(metin.replace("=1:20", "=1:-5"), "negatif yapılan")
        bos(metin.replace("=1:20", "=1:99999999999"), "taşan yapılan")
        bos(metin.replace("|5,720,12", "|0,720,12"), "kural 0")
        bos(metin.replace("|5,720,12", "|60,30,12"), "kısa > uzun")
        bos(metin.replace("|5,720,12", "|5,720,999"), "kural blok")
        bos(metin.replace("|5,720,12", "|5,720"), "kural eksik")
        esit(emptyList<ProgramHaftasi>(), ProgramBicimi.coz("P2\n" + "G|".repeat(10_000) + "\n-\n"))
        esit(emptyList<ProgramHaftasi>(), ProgramBicimi.coz("P3\n"))
    }

    // ------------------------------------------------------------ düşmanca PC cevabı
    test("güvenlik 6: düşmanca saat cevabı yalnız Json.Hata verir") {
        fun metin(saatler: String): String {
            val gunler = (0..6).joinToString(",") { i ->
                val t = LocalDate.parse("2026-12-07").plusDays(i.toLong())
                "{\"tarih\":\"$t\",\"gun\":$i,\"ad\":\"G\",\"plan\":[],\"iptal\":false,\"gecmis\":false,\"bugun\":false" +
                    (if (i == 0) ",\"saatler\":$saatler" else "") + "}"
            }
            return "{\"surum\":1,\"hafta\":\"2026-12-07\",\"bugun\":\"2026-12-07\",\"dersler\":[{\"id\":1,\"ad\":\"M\",\"renk\":\"\"}]," +
                "\"gunler\":[$gunler],\"gunluk_azami_dk\":1440,\"imza\":\"00000000ed3cd685\"}"
        }
        fun blokMetni(d: String, a: String, b: String) = "[{\"ders_id\":$d,\"bas\":$a,\"bit\":$b}]"
        esit(listOf(g6Blok(1, "15:00", "16:00")),
            ProtokolProgram.programHaftasiCoz(Json.oku(metin(blokMetni("1", "\"15:00\"", "\"16:00\"")))).gunler[0].saatler)
        fun bozuk(m: String, ad: String) {
            val r = runCatching { ProtokolProgram.programHaftasiCoz(Json.oku(m)) }
            dogru(r.isFailure && r.exceptionOrNull() is Json.Hata, "$ad: ${r.exceptionOrNull()}")
        }
        bozuk(metin(blokMetni("1", "\"1\u0665:00\"", "\"16:00\"")), "Unicode rakam")
        bozuk(metin(blokMetni("1", "\"16:00\"", "\"16:00\"")), "bitiş = başlangıç")
        bozuk(metin(blokMetni("1", "\"23:59\"", "\"16:00\"")), "ters")
        bozuk(metin(blokMetni("1", "\"15:00:00\"", "\"16:00\"")), "saniyeli")
        bozuk(metin(blokMetni("1", "15", "\"16:00\"")), "sayı")
        bozuk(metin(blokMetni("1", "null", "\"16:00\"")), "null")
        bozuk(metin(blokMetni("1e400", "\"15:00\"", "\"16:00\"")), "taşan ders")
        bozuk(metin(blokMetni("\"1\"", "\"15:00\"", "\"16:00\"")), "metin ders")
        bozuk(metin("[" + "[".repeat(5000) + "]".repeat(5000) + "]"), "derin iç içe")
        bozuk(metin("{\"0\":1}"), "nesne")
    }
}
