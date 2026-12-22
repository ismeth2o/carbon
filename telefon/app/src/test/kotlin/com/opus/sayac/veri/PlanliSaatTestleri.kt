package com.opus.sayac.veri

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolProgram
import com.opus.sayac.ag.jNesne
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.program.ProgramBildirimi
import com.opus.sayac.ui.program.ProgramModel
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteProgramPc
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/*
 * Planlı saatler (telefon): kural aynası, düzenleyici yardımcıları, sıradaki blok, hatırlatma zamanı, Ana sayfa
 * kartı, haftalık özet, önbellek biçimi (P2 + P1 uyumu), protokol çözme/gövde, sahte PC ve ProgramModel akışı.
 */

private val CRS: LocalDate = LocalDate.parse("2026-12-09")          // Çarşamba
private val PZT: LocalDate = LocalDate.parse("2026-12-07")
private val DRS = listOf(ProgramDersi(1, "Matematik", "#FF8FB1"), ProgramDersi(2, "Fizik", "#6BA7FF"))

private fun t(s: String): LocalTime = LocalTime.parse(s)
private fun blok(d: Long, a: String, b: String) = PlanliBlok(d, t(a), t(b))
private fun an(tarih: LocalDate, s: String): LocalDateTime = tarih.atTime(t(s))
private fun pc(destek: Boolean = true) =
    SahteProgramPc(CRS, DRS, (0..6).flatMap { g -> listOf((g to 1L) to 60, (g to 2L) to 30) }.toMap(), true, saatDestegi = destek)

fun planliSaatTestleri() {
    // ------------------------------------------------------------ kural aynası
    test("planlı saat: doğrulama (PC bloklari_dogrula aynası)") {
        esit(null, PlanliSaatKurallari.hata(listOf(blok(1, "09:00", "10:00"), blok(2, "10:00", "11:30"))))
        dogru(PlanliSaatKurallari.hata(listOf(blok(1, "10:00", "09:00")))!!.contains("bitiş saati"), "ters")
        dogru(PlanliSaatKurallari.hata(listOf(blok(1, "10:00", "10:00")))!!.contains("bitiş saati"), "eşit")
        dogru(PlanliSaatKurallari.hata(listOf(blok(1, "10:00", "10:04")))!!.contains("en az 5"), "kısa")
        dogru(PlanliSaatKurallari.hata(listOf(blok(1, "08:00", "20:01")))!!.contains("en çok 12"), "uzun")
        val c = PlanliSaatKurallari.hata(listOf(blok(2, "10:30", "11:30"), blok(1, "10:00", "11:00")))!!
        esit("10:00–11:00 ile 10:30–11:30 çakışıyor; birini kaydırman yeterli.", c)
        val cok = (0 until 13).map { blok(1, "%02d:00".format(it), "%02d:30".format(it)) }
        dogru(PlanliSaatKurallari.hata(cok)!!.contains("en çok 12"), "13 blok")
        esit(null, PlanliSaatKurallari.hata(cok.take(12)))
        dogru(PlanliSaatKurallari.hata(cok.take(4), SaatKurallari(5, 720, 3)) != null, "PC kuralı kullanılır")
    }
    test("planlı saat: yeni blok, süre −/+, başlangıç ayarı gün sonunu aşmaz") {
        esit(blok(1, "15:00", "16:00"), PlanliSaatKurallari.yeniBlok(1, emptyList()))
        esit(blok(2, "17:30", "18:30"), PlanliSaatKurallari.yeniBlok(2, listOf(blok(1, "16:00", "17:30"))))
        esit(t("22:00"), PlanliSaatKurallari.yeniBlok(1, listOf(blok(1, "22:00", "23:00"))).bas)
        esit(75, PlanliSaatKurallari.sureyiDegistir(blok(1, "09:00", "10:00"), true).dk)
        esit(55, PlanliSaatKurallari.sureyiDegistir(blok(1, "09:00", "10:00"), false).dk)
        esit(5, PlanliSaatKurallari.sureyiDegistir(blok(1, "09:00", "09:05"), false).dk)
        esit(t("23:59"), PlanliSaatKurallari.sureyiDegistir(blok(1, "23:00", "23:55"), true).bit)
        val sinir = blok(1, "23:57", "23:58")
        esit(sinir, PlanliSaatKurallari.sureyiDegistir(sinir, true))                  // sığmıyor: istisna yok, değişmez
        val b = PlanliSaatKurallari.basiAyarla(blok(1, "09:00", "10:30"), t("13:15"))
        esit(blok(1, "13:15", "14:45"), b)
        esit(t("23:59"), PlanliSaatKurallari.basiAyarla(blok(1, "09:00", "11:00"), t("23:00")).bit)
    }
    test("planlı saat: düzenlenebilirlik ve istek (sıralı, imzalı)") {
        val p = pc()
        val h = p.hafta()
        dogru(saatDuzenlenebilir(h, h.gunler[2], canli = true), "bugün")
        dogru(saatDuzenlenebilir(h, h.gunler[6], canli = true), "gelecek gün")
        dogru(!saatDuzenlenebilir(h, h.gunler[1], canli = true), "geçmiş gün")
        dogru(!saatDuzenlenebilir(h, h.gunler[2], canli = false), "önbellekten")
        val eski = pc(destek = false).hafta()
        dogru(!saatDuzenlenebilir(eski, eski.gunler[2], canli = true), "eski PC")
        val i = saatIstegi(h, h.gunler[3], listOf(blok(2, "18:00", "19:00"), blok(1, "09:00", "10:00"))) as ProgramIstegi.Saat
        esit(listOf(blok(1, "09:00", "10:00"), blok(2, "18:00", "19:00")), i.bloklar)
        esit(h.imza, i.imza); esit(CRS.plusDays(1), i.tarih); dogru(i.onayli().onay, "onaylı kopya")
    }

    // ------------------------------------------------------------ sahte PC
    test("planlı saat: sahte PC sürümleri (o günden itibaren), ret mesajları, imza değişir") {
        val p = pc()
        val h0 = p.hafta()
        val r = p.duzenle(ProgramIstegi.Saat(CRS, listOf(blok(1, "15:00", "16:00")), h0.imza))
        dogru(r.tamam, "kaydedildi"); esit("Saatler kaydedildi.", r.mesaj)
        dogru(r.hafta!!.imza != h0.imza, "imza değişir")
        esit(listOf(blok(1, "15:00", "16:00")), r.hafta!!.gunler[2].saatler)
        esit(listOf(blok(1, "15:00", "16:00")), p.hafta(PZT.plusWeeks(3)).gunler[2].saatler)  // sonraki çarşambalar
        esit(emptyList<PlanliBlok>(), p.hafta(PZT.minusWeeks(1)).gunler[2].saatler)         // öncekiler değişmez
        val bayat = p.duzenle(ProgramIstegi.Saat(CRS, emptyList(), h0.imza))
        dogru(!bayat.tamam, "bayat imza reddedilir")
        val gecmis = p.duzenle(ProgramIstegi.Saat(CRS.minusDays(1), emptyList(), p.hafta().imza))
        esit("Geçmiş günlerin saatleri değiştirilemez.", gecmis.mesaj)
        val cakisan = p.duzenle(ProgramIstegi.Saat(CRS, listOf(blok(1, "15:00", "16:00"), blok(2, "15:30", "16:30")), p.hafta().imza))
        dogru(!cakisan.tamam && cakisan.mesaj!!.contains("çakışıyor"), "çakışma")
        val bos = p.duzenle(ProgramIstegi.Saat(CRS, emptyList(), p.hafta().imza))
        dogru(bos.tamam && bos.hafta!!.gunler[2].saatler.isEmpty(), "boş liste temizler")
        val eski = pc(destek = false)
        dogru(!eski.duzenle(ProgramIstegi.Saat(CRS, emptyList(), eski.hafta().imza)).tamam, "eski PC")
    }

    // ------------------------------------------------------------ sıradaki / hatırlatma
    val h = pc().also { p ->
        p.saatleriYaz(CRS, listOf(blok(1, "15:00", "16:00"), blok(2, "18:00", "18:45")))
        p.saatleriYaz(CRS.plusDays(1), listOf(blok(2, "09:00", "10:00")))
    }.hafta()
    test("planlı saat: günün blokları ve ders adı") {
        esit(listOf(blok(2, "09:00", "10:00")), gunBloklari(listOf(h), CRS.plusDays(1)))
        esit(null, gunBloklari(listOf(h), PZT.plusWeeks(1)))
        esit("Fizik", planliDersAdi(listOf(h), 2)); esit(null, planliDersAdi(listOf(h), 9))
    }
    test("planlı saat: hatırlatma zamanı 15 dk önce; aynı blok iki kez hatırlatılmaz") {
        val k = PlanliHatirlatmaKurali
        val a = k.siradaki(listOf(h), an(CRS, "10:00"), null)!!
        esit(an(CRS, "14:45"), a.tetik); esit(t("15:00"), a.gb.blok.bas)
        esit(an(CRS, "14:50"), k.siradaki(listOf(h), an(CRS, "14:50"), null)!!.tetik)     // geç kurulduysa hemen
        esit(t("18:00"), k.siradaki(listOf(h), an(CRS, "14:50"), an(CRS, "15:00"))!!.gb.blok.bas)
        esit(t("18:00"), k.siradaki(listOf(h), an(CRS, "15:10"), null)!!.gb.blok.bas)      // süren blok hatırlatılmaz
        val yarin = k.siradaki(listOf(h), an(CRS, "19:00"), an(CRS, "18:00"))!!
        esit(an(CRS.plusDays(1), "08:45"), yarin.tetik)
        esit(null, k.siradaki(listOf(h), an(CRS.plusDays(1), "09:30"), null))
        esit(an(CRS.plusDays(1), "00:10"), k.yenidenBak(an(CRS, "21:00")))
    }
    test("planlı saat: alarm gelince gösterilecek blok (erken / geç / tekrar)") {
        val k = PlanliHatirlatmaKurali
        esit(null, k.simdiGosterilecek(listOf(h), an(CRS, "14:30"), null))                  // çok erken
        esit(t("15:00"), k.simdiGosterilecek(listOf(h), an(CRS, "14:44"), null)?.blok?.bas) // pencerenin başı
        esit(t("15:00"), k.simdiGosterilecek(listOf(h), an(CRS, "14:55"), null)?.blok?.bas)
        esit(t("15:00"), k.simdiGosterilecek(listOf(h), an(CRS, "15:05"), null)?.blok?.bas) // biraz geç: yine
        esit(null, k.simdiGosterilecek(listOf(h), an(CRS, "15:06"), null))                  // çok geç: atlanır
        esit(null, k.simdiGosterilecek(listOf(h), an(CRS, "14:55"), an(CRS, "15:00")))      // ikinci alarm
        val gb = GunBlogu(CRS, blok(1, "15:00", "16:00"))
        esit("Matematik 15:00'te başlıyor", k.baslik("Matematik", gb))
        esit("Ders 15:00'te başlıyor", k.baslik(null, gb))
        dogru(k.metin(gb).startsWith("15:00–16:00 planlı."), "metin")
    }

    // ------------------------------------------------------------ Ana sayfa kartı
    test("planlı saat: Ana sayfa kartı (şimdi / sıradaki / kaçan; nazik metin)") {
        val b = gunBloklari(listOf(h), CRS)!!
        val k = PlanKartiKurali
        val sifir: (Long) -> Long = { 0L }
        val s = k.karar(CRS, b, an(CRS, "14:20"), sifir) as PlanKarti.Siradaki
        esit(40L, s.kalanDk); esit("Sıradaki: Matematik · 15:00", k.baslik(s, "Matematik"))
        esit("15:00–16:00 · 40 dk sonra", k.metin(s))
        val uzak = k.karar(CRS, b, an(CRS, "12:30"), sifir) as PlanKarti.Siradaki
        esit("15:00–16:00 · 2 sa 30 dk sonra", k.metin(uzak))
        esit("15:00–16:00 · 2 sa sonra", k.metin(k.karar(CRS, b, an(CRS, "13:00"), sifir)!!))
        esit(60L, (k.karar(CRS, b, an(CRS, "14:00").plusSeconds(30), sifir) as PlanKarti.Siradaki).kalanDk)  // yukarı yuvarlanır
        val sm = k.karar(CRS, b, an(CRS, "15:20"), sifir)
        dogru(sm is PlanKarti.Simdi, "süren"); esit("Şimdi planlı: Matematik", k.baslik(sm!!, "Matematik"))
        esit("16:00'e kadar · dersi seçip başlayabilirsin.", k.metin(sm))
        // 16:30: sıradaki Fizik 18:00 önce gelir (kaçan yalnız sıradaki yokken)
        dogru(k.karar(CRS, b, an(CRS, "16:30"), sifir) is PlanKarti.Siradaki, "sıradaki öncelikli")
        val kacan = k.karar(CRS, b, an(CRS, "19:00"), sifir)
        dogru(kacan is PlanKarti.Kacan && kacan.gb.blok.dersId == 2L, "kaçan: son blok")
        dogru(k.metin(kacan!!).startsWith("Sorun değil"), "suçlamayan metin")
        esit(null, k.karar(CRS, b, an(CRS, "19:00")) { if (it == 2L) 600L else 0L })      // çalışıldı
        esit(null, k.karar(CRS, b, an(CRS, "22:00"), sifir))                               // 3 saatten eski
        esit(null, k.karar(CRS, emptyList(), an(CRS, "10:00"), sifir))
    }

    // ------------------------------------------------------------ haftalık özet
    test("planlı saat: haftalık planlanan / yapılan özeti") {
        val p = pc()
        p.yapilan[PZT] = mapOf(1L to 45)
        p.yapilan[CRS] = mapOf(1L to 20, 2L to 30)
        val w = p.hafta()
        dogru(HaftaOzetiKurali.yapilanVar(w), "bu hafta")
        val o = HaftaOzetiKurali.ozet(w)
        esit(listOf(1L, 2L), o.map { it.dersId })
        esit(420, o[0].planDk); esit(65, o[0].yapilanDk); esit(210, o[1].planDk); esit(30, o[1].yapilanDk)
        dogru(o[1].oran > 0.14f && o[1].oran < 0.15f, "oran")
        dogru(!HaftaOzetiKurali.yapilanVar(p.hafta(PZT.plusWeeks(1))), "gelecek hafta")
        esit("0 dk", HaftaOzetiKurali.dk(0)); esit("45 dk", HaftaOzetiKurali.dk(45))
        esit("2 sa", HaftaOzetiKurali.dk(120)); esit("1 sa 5 dk", HaftaOzetiKurali.dk(65))
    }

    // ------------------------------------------------------------ önbellek biçimi
    test("planlı saat önbelleği: P2 gidiş-dönüş (saat, yapılan null/boş/dolu), P1 okunur") {
        val p = pc()
        p.saatleriYaz(CRS, listOf(blok(1, "15:00", "16:00"), blok(2, "18:00", "18:45")))
        p.yapilan[CRS] = mapOf(1L to 20, 2L to 30)
        val w = p.hafta()
        esit(listOf(w), ProgramBicimi.coz(ProgramBicimi.kodla(listOf(w))))
        dogru(w.gunler[0].yapilan == emptyMap<Long, Int>() && w.gunler[6].yapilan == null, "boş ile yok ayrı")
        val eski = pc(destek = false).hafta()
        esit(listOf(eski), ProgramBicimi.coz(ProgramBicimi.kodla(listOf(eski))))
        // P1: H satırında 10, G satırında 9 alan (saat/yapılan yok).
        val p1 = ProgramBicimi.kodla(listOf(eski)).lines().joinToString("\n") { s ->
            when {
                s == "P2" -> "P1"
                s.startsWith("H|") -> s.substringBeforeLast('|')
                s.startsWith("G|") -> s.split('|').take(9).joinToString("|")
                else -> s
            }
        }
        esit(listOf(eski), ProgramBicimi.coz(p1))
        dogru(ProgramBicimi.coz(ProgramBicimi.kodla(listOf(w)).replace("15:00~16:00", "25:00~16:00")).isEmpty(), "bozuk saat")
    }
    test("planlı saat önbelleği: yakın haftalar (yarın sonraki haftadaysa o da)") { runBlocking {
        val p = pc()
        val d = SahteYerelDepo()
        d.programOnbellegiYaz(p.hafta())
        esit(1, yakinHaftalar(d, CRS).size)
        esit(emptyList<ProgramHaftasi>(), yakinHaftalar(d, PZT.plusWeeks(2)))
        val paz = PZT.plusDays(6)
        esit(listOf(PZT), yakinHaftalar(d, paz).map { it.hafta })                          // sonraki hafta yok
        d.programOnbellegiYaz(p.hafta(PZT.plusWeeks(1)))
        esit(listOf(PZT, PZT.plusWeeks(1)), yakinHaftalar(d, paz).map { it.hafta })
    } }

    test("planlı saat önbelleği: PC saatleri okuyamazsa eldeki saatler korunur") { runBlocking {
        val tam = pc().hafta().let { h ->
            h.copy(gunler = h.gunler.map { g -> if (g.gun == 2) g.copy(saatler = listOf(blok(1, "15:00", "16:00"), blok(9, "17:00", "18:00"))) else g },
                saatKurallari = SaatKurallari())
        }
        val eksik = tam.copy(gunler = tam.gunler.map { it.copy(saatler = emptyList()) }, saatKurallari = null, saatlerOkunamadi = true)
        val korunan = eksik.saatleriKoru(tam)
        esit(listOf(blok(1, "15:00", "16:00")), korunan.gunler[2].saatler)           // silinmiş ders (9) düşer
        esit(SaatKurallari(), korunan.saatKurallari)
        dogru(eksik.copy(saatlerOkunamadi = false).saatleriKoru(tam).gunler[2].saatler.isEmpty(), "bayrak yoksa PC'ninki geçerli")
        dogru(eksik.saatleriKoru(null).gunler[2].saatler.isEmpty(), "önceki yoksa olduğu gibi")
        dogru(eksik.saatleriKoru(tam.copy(hafta = PZT.plusWeeks(1))).gunler[2].saatler.isEmpty(), "başka hafta karışmaz")
        val d = KaliciYerelDepo(BellekDepolama())
        d.programOnbellegiYaz(tam)
        d.programOnbellegiYaz(eksik)
        esit(listOf(blok(1, "15:00", "16:00")), d.programOnbellegi(PZT)!!.gunler[2].saatler)
    } }

    // ------------------------------------------------------------ protokol
    test("planlı saat protokol: saatler / yapılan / kurallar katı çözülür, yoksa eski hâl") {
        fun gun(ek: Map<String, Any?>) = linkedMapOf<String, Any?>(
            "tarih" to "2026-12-07", "gun" to 0L, "ad" to "Pazartesi", "plan" to emptyList<Any>(), "toplam_dk" to 0L,
            "iptal" to false, "iptal_sebebi" to null, "gecmis" to false, "bugun" to false,
        ).also { it.putAll(ek) }
        fun hafta(ilk: Map<String, Any?>, ust: Map<String, Any?> = emptyMap()) = linkedMapOf<String, Any?>(
            "surum" to 1L, "hafta" to "2026-12-07", "bugun" to "2026-12-07",
            "dersler" to listOf(mapOf("id" to 1L, "ad" to "Matematik", "renk" to "#FF8FB1")),
            "gunler" to (0..6).map { i ->
                if (i == 0) gun(ilk) else gun(emptyMap()).also {
                    val tt = PZT.plusDays(i.toLong()); it["tarih"] = tt.toString(); it["gun"] = i.toLong()
                    it["ad"] = ProgramKurallari.GUN_ADLARI[i]
                }
            },
            "duzenlenebilir" to true, "bugun_duzenlenebilir" to true, "bugun_iptal_edilebilir" to false,
            "duzenleme_izni" to true, "not" to null, "kapsamlar" to listOf("itibaren"), "iptal_sebepleri" to listOf("Diğer"),
            "gunluk_azami_dk" to 1440L, "imza" to "00000000ed3cd685",
        ).also { it.putAll(ust) }
        fun coz(ilk: Map<String, Any?>, ust: Map<String, Any?> = emptyMap()) =
            ProtokolProgram.programHaftasiCoz(Json.oku(Json.yaz(hafta(ilk, ust))))
        fun bozuk(ilk: Map<String, Any?>, ust: Map<String, Any?> = emptyMap()) = runCatching { coz(ilk, ust) }.isFailure

        val eski = coz(emptyMap())
        dogru(eski.gunler[0].saatler.isEmpty() && eski.gunler[0].yapilan == null && eski.saatKurallari == null, "eski PC")
        dogru(!eski.saatlerOkunamadi && coz(emptyMap(), mapOf("saatler_okunamadi" to true)).saatlerOkunamadi, "okunamadı bayrağı")
        val kural = mapOf("saat_kurallari" to mapOf("en_kisa_dk" to 5L, "en_uzun_dk" to 720L, "en_fazla_blok" to 12L))
        val yeni = coz(mapOf(
            "saatler" to listOf(mapOf("ders_id" to 1L, "bas" to "15:00", "bit" to "16:30")),
            "yapilan" to listOf(mapOf("ders_id" to 1L, "dk" to 25L)),
        ), kural)
        esit(listOf(blok(1, "15:00", "16:30")), yeni.gunler[0].saatler)
        esit(mapOf(1L to 25), yeni.gunler[0].yapilan)
        esit(SaatKurallari(), yeni.saatKurallari)
        esit(emptyMap<Long, Int>(), coz(mapOf("yapilan" to emptyList<Any>())).gunler[0].yapilan)
        dogru(bozuk(mapOf("saatler" to listOf(mapOf("ders_id" to 1L, "bas" to "9:00", "bit" to "10:00")))), "HH:MM değil")
        dogru(bozuk(mapOf("saatler" to listOf(mapOf("ders_id" to 1L, "bas" to "24:00", "bit" to "10:00")))), "24:00")
        dogru(bozuk(mapOf("saatler" to listOf(mapOf("ders_id" to 1L, "bas" to "10:00")))), "bit yok")
        dogru(bozuk(mapOf("saatler" to "15:00")), "liste değil")
        dogru(bozuk(mapOf("saatler" to (0 until 49).map { mapOf("ders_id" to 1L, "bas" to "10:00", "bit" to "10:30") })), "çok blok")
        dogru(bozuk(mapOf("yapilan" to listOf(mapOf("ders_id" to 1L, "dk" to -1L)))), "negatif yapılan")
        dogru(bozuk(mapOf("yapilan" to listOf(mapOf("ders_id" to 1L, "dk" to 5000L)))), "yapılan > 2 gün")
        dogru(bozuk(emptyMap(), mapOf("saat_kurallari" to mapOf("en_kisa_dk" to 0L, "en_uzun_dk" to 720L, "en_fazla_blok" to 12L))), "kural 0")
        dogru(bozuk(emptyMap(), mapOf("saat_kurallari" to mapOf("en_kisa_dk" to 5L, "en_uzun_dk" to 720L, "en_fazla_blok" to 99L))), "kural blok")
        dogru(bozuk(emptyMap(), mapOf("saat_kurallari" to "x")), "kural nesne değil")
    }
    test("planlı saat protokol: yazma gövdesi") {
        val g = Json.oku(String(ProtokolProgram.programGovdesi(
            ProgramIstegi.Saat(CRS, listOf(blok(1, "09:05", "10:00")), "abc", onay = false),
        ), Charsets.UTF_8)).jNesne()
        esit("saat", g["islem"]); esit("2026-12-09", g["tarih"]); esit("abc", g["imza"]); esit(false, g["onay"])
        esit(listOf(listOf(1L, "09:05", "10:00")), g["bloklar"])
    }

    // ------------------------------------------------------------ ProgramModel
    test("planlı saat: ProgramModel kaydı kısa not, ret pencere; değişince haber verir") { runBlocking {
        val p = pc()
        val ist = object : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
            override val baglanti = kotlinx.coroutines.flow.MutableStateFlow<BaglantiDurumu>(BaglantiDurumu.Bagli("PC", null))
            override suspend fun programAl(hafta: LocalDate?): AgSonucu<ProgramHaftasi> = AgSonucu.Basarili(p.hafta(hafta))
            override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> = AgSonucu.Basarili(p.duzenle(istek))
        }
        var haber = 0
        val m = ProgramModel(Bagimliliklar(SahteYerelDepo(), ist, SahteEngelDenetleyici()), BellekTercihleri(true),
            CoroutineScope(Dispatchers.Unconfined), degisti = { haber++ }, bugun = { CRS })
        m.yukleBekle(null)
        esit(1, haber)
        val v = m.ekran.value.veri!!
        m.gonderBekle(saatIstegi(v, v.gunler[2], listOf(blok(1, "15:00", "16:00"))))
        esit(ProgramBildirimi.Not("Saatler kaydedildi."), m.bildirim.value)
        esit(2, haber)
        esit(listOf(blok(1, "15:00", "16:00")), m.ekran.value.veri!!.gunler[2].saatler)
        m.bildirimOkundu()
        val v2 = m.ekran.value.veri!!
        m.gonderBekle(saatIstegi(v2, v2.gunler[2], listOf(blok(1, "15:00", "16:00"), blok(2, "15:30", "16:00"))))
        val b = m.bildirim.value
        dogru(b is ProgramBildirimi.Bilgi && b.metin.contains("çakışıyor"), "ret penceresi: $b")
    } }
    test("planlı saat: tercih varsayılan açık, kalıcı depoda saklanır") {
        val d = SahteYerelDepo()
        dogru(d.hatirlatmaAcik.value, "varsayılan açık")
        d.hatirlatmaAcikYaz(false)
        dogru(!d.hatirlatmaAcik.value, "kapandı")
        dogru(BellekTercihleri(true).hatirlatmaAcik.value, "bellek tercihi açık")
    }
}
