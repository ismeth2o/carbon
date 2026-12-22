package com.opus.sayac.veri

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolProgram
import com.opus.sayac.ag.jNesne
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.yerelProgramiGonder
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteProgramPc
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.LocalTime

/*
 * Bağlantısız program düzenleme (veri/YerelProgram.kt, ui/YerelProgramGonderimi.kt) ve telefonda eklenen dersin
 * hedefi (`POST /v2/dersler` hedef_dk + tarih), 2026-12-16.
 */

private val YP_BUGUN: LocalDate = LocalDate.parse("2026-12-09")        // Çarşamba
private val YP_PZT: LocalDate = LocalDate.parse("2026-12-07")
private val YP_DERSLER = listOf(ProgramDersi(1, "Matematik", "#FF8FB1"), ProgramDersi(2, "Fizik", "#6BA7FF"))

private fun ypPc() = SahteProgramPc(YP_BUGUN, YP_DERSLER, (0..6).flatMap { g -> listOf((g to 1L) to 60, (g to 2L) to 30) }.toMap(), true)

/** Senaryolu istemci: gönderilen istekleri saklar, sıradaki cevabı verir. */
private class SiraliIstemci(val cevaplar: ArrayDeque<AgSonucu<ProgramSonucu>>) : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
    val giden = mutableListOf<ProgramIstegi>()
    override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> {
        giden += istek
        return cevaplar.removeFirstOrNull() ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    }
}

private fun tamam(h: ProgramHaftasi): AgSonucu<ProgramSonucu> = AgSonucu.Basarili(ProgramSonucu(true, null, "Program kaydedildi.", false, h))
private fun red(kod: String, onay: Boolean = false): AgSonucu<ProgramSonucu> = AgSonucu.Basarili(ProgramSonucu(false, kod, "PC metni", onay, null))

internal fun yerelProgramTestleri() {
    val h = ypPc().hafta()

    test("yerel program: kayıt biçimi dört işlem + not gidip gelir; bozuk satır atılır") {
        val k = ProgramKuyrugu(
            listOf(
                BekleyenProgram(1, ProgramIstegi.Hafta(YP_PZT, ProgramKapsami.ITIBAREN, mapOf((0 to 1L) to 45, (3 to 2L) to 0), "a".repeat(16)), 100),
                BekleyenProgram(2, ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90), "b".repeat(16), onay = true), 200),
                BekleyenProgram(3, ProgramIstegi.Iptal(YP_BUGUN, "Plan değişti|~;", "c".repeat(16), onay = true), 300),
                BekleyenProgram(4, ProgramIstegi.Saat(YP_BUGUN, listOf(PlanliBlok(1, LocalTime.of(17, 0), LocalTime.of(18, 30))), "d".repeat(16)), 400),
                BekleyenProgram(5, ProgramIstegi.Bugun(YP_BUGUN, emptyMap(), "e".repeat(16)), 500),
            ),
            listOf("Bir not | ~ ;\nikinci satır"),
        )
        val metin = YerelProgram.kodla(k)
        esit(k, YerelProgram.coz(metin))
        val bozuk = metin.replace("B|2|200", "B|x|200") + "B|9|1|zz|0|hafta|bozuk\nçöp\n"
        esit(k.bekleyen.filterNot { it.id == 2L }, YerelProgram.coz(bozuk).bekleyen)
        esit(ProgramKuyrugu(), YerelProgram.coz("başka"))
        esit(ProgramKuyrugu(), YerelProgram.coz(null))
        // aşırı dakika / ters blok okunmaz
        dogru(YerelProgram.coz("Q1\nB|1|1|x|0|bugun|2026-12-09~1:5000\n").bekleyen.isEmpty())
        dogru(YerelProgram.coz("Q1\nB|1|1|x|0|saat|2026-12-09~1/18:00/17:00\n").bekleyen.isEmpty())
    }
    test("yerel program: sıra en çok 30; not en çok 3 ve tekrarsız") {
        var k = ProgramKuyrugu()
        repeat(YerelProgram.EN_FAZLA) { i -> k = YerelProgram.ekle(k, i.toLong(), ProgramIstegi.Bugun(YP_BUGUN, emptyMap(), "x"), 1)!! }
        esit(null, YerelProgram.ekle(k, 99, ProgramIstegi.Bugun(YP_BUGUN, emptyMap(), "x"), 1))
        var n = ProgramKuyrugu()
        listOf("a", "b", "a", "c", "d").forEach { n = YerelProgram.notEkle(n, it) }
        esit(listOf("a", "c", "d"), n.notlar)
    }
    test("yerel program: önbellek günü yalnız ileri gider") {
        val ertesi = YerelProgram.tazele(h, YP_BUGUN.plusDays(1))
        esit(YP_BUGUN.plusDays(1), ertesi.bugun)
        dogru(ertesi.gunler[2].gecmis && !ertesi.gunler[2].bugun && ertesi.gunler[3].bugun, "Perşembe bugün")
        esit(h, YerelProgram.tazele(h, YP_BUGUN.minusDays(2)))        // saat geri: geçmiş gün açılmaz
        val sonrakiHafta = YerelProgram.tazele(h, YP_PZT.plusDays(8))
        dogru(!sonrakiHafta.duzenlenebilir && !sonrakiHafta.bugunDuzenlenebilir && sonrakiHafta.gunler.all { it.gecmis }, "hafta geçti")
    }
    test("yerel program: sıradakiler gösterime uygulanır (geçmiş gün değişmez, itibaren bugünü düşürmez)") {
        val hafta = ProgramIstegi.Hafta(YP_PZT, ProgramKapsami.SADECE,
            (0..6).associate { (it to 1L) to 90 }, h.imza)
        val u = YerelProgram.uygula(h, listOf(BekleyenProgram(1, hafta, 1)))
        esit(h.gunler[0].plan, u.gunler[0].plan)                       // Pazartesi geçmiş
        esit(listOf(ProgramKalemi(1, 90)), u.gunler[4].plan)
        esit(listOf(ProgramKalemi(1, 90)), u.gunler[2].plan)           // sadece bu hafta: bugün de (onay telefonda sorulur)
        val itibaren = hafta.copy(kapsam = ProgramKapsami.ITIBAREN)
        val v = YerelProgram.uygula(h, listOf(BekleyenProgram(1, itibaren, 1)))
        esit(h.gunler[2].plan, v.gunler[2].plan)                       // bugünün Fizik'i düşmez (PC gibi sabit)
        esit(listOf(ProgramKalemi(1, 90)), v.gunler[5].plan)
        val gelecek = ypPc().hafta(YP_PZT.plusWeeks(1))
        esit(listOf(ProgramKalemi(1, 90)), YerelProgram.uygula(gelecek, listOf(BekleyenProgram(1, itibaren, 1))).gunler[0].plan)
        esit(gelecek, YerelProgram.uygula(gelecek, listOf(BekleyenProgram(1, hafta, 1))))   // sadece: başka hafta değişmez
        val iptal = YerelProgram.uygula(h, listOf(BekleyenProgram(2, ProgramIstegi.Iptal(YP_BUGUN, "Sınav", h.imza, true), 1)))
        dogru(iptal.gunler[2].iptal && !iptal.bugunIptalEdilebilir, "iptal görünür")
        val blok = PlanliBlok(2, LocalTime.of(17, 0), LocalTime.of(18, 0))
        val saat = ProgramIstegi.Saat(YP_BUGUN, listOf(blok), h.imza)
        esit(listOf(blok), YerelProgram.uygula(h, listOf(BekleyenProgram(3, saat, 1))).gunler[2].saatler)
        esit(listOf(blok), YerelProgram.uygula(gelecek, listOf(BekleyenProgram(3, saat, 1))).gunler[2].saatler)
        esit(h.gunler[1].saatler, YerelProgram.uygula(h, listOf(BekleyenProgram(3, saat, 1))).gunler[1].saatler)
        // iki kez uygulamak aynı sonucu verir (önbellek de, ekran da uygular)
        val l = listOf(BekleyenProgram(1, itibaren, 1), BekleyenProgram(2, ProgramIstegi.Bugun(YP_BUGUN, mapOf(2L to 10), h.imza, true), 2))
        esit(YerelProgram.uygula(h, l), YerelProgram.uygula(YerelProgram.uygula(h, l), l))
    }
    test("yerel program: telefonda sorulacaklar (düşürme, iptal)") {
        esit(YerelProgram.IPTAL_SORUSU, YerelProgram.onaySorusu(h, ProgramIstegi.Iptal(YP_BUGUN, "Sınav", h.imza)))
        esit(null, YerelProgram.onaySorusu(h, ProgramIstegi.Iptal(YP_BUGUN, "Sınav", h.imza, onay = true)))
        esit(YerelProgram.DUSURME_SORUSU, YerelProgram.onaySorusu(h, ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 60), h.imza)))
        esit(null, YerelProgram.onaySorusu(h, ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 60, 2L to 45), h.imza)))
        val tum = ProgramKurallari.gunuDegistir(h, 2, mapOf(1L to 60))
        esit(YerelProgram.DUSURME_SORUSU, YerelProgram.onaySorusu(h, ProgramIstegi.Hafta(YP_PZT, ProgramKapsami.SADECE, tum, h.imza)))
        esit(null, YerelProgram.onaySorusu(h, ProgramIstegi.Hafta(YP_PZT, ProgramKapsami.ITIBAREN, tum, h.imza)))
        esit(null, YerelProgram.onaySorusu(h, ProgramIstegi.Saat(YP_BUGUN, emptyList(), h.imza)))
    }

    test("yerel program: mantıksal gün PC'nin gün başlangıç saatinde değişir") {
        val an = java.time.OffsetDateTime.parse("2026-12-17T05:30:00+03:00")
        esit(java.time.LocalDate.parse("2026-12-17"), YerelProgram.mantiksalGun(an))
        esit(java.time.LocalDate.parse("2026-12-16"), YerelProgram.mantiksalGun(an, 6))
        esit(java.time.LocalDate.parse("2026-12-17"), YerelProgram.mantiksalGun(an, 0))
        esit(java.time.LocalDate.parse("2026-12-16"), YerelProgram.mantiksalGun(an, 99))      // 23'e kırpılır
    }

    // ------------------------------------------------------------ gönderim
    test("gönderim: yapıldığı anla gider; kabulden sonra aynı haftanın sonraki değişikliği yeni imzayla") { runBlocking {
        val depo = SahteYerelDepo()
        val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90, 2L to 30), "eski1")
        val b = ProgramIstegi.Saat(YP_BUGUN, emptyList(), "eski1")
        depo.programKuyruguDegistir { YerelProgram.ekle(YerelProgram.ekle(it, 1, a, 1000)!!, 2, b, 2000) }
        val ist = SiraliIstemci(ArrayDeque(listOf(tamam(h.copy(imza = "yeni2")), tamam(h))))
        dogru(yerelProgramiGonder(ist, depo), "sıra boşaldı")
        esit(listOf<ProgramIstegi>(a.copy(zaman = 1000), b.copy(imza = "yeni2", zaman = 2000)), ist.giden)
        esit(ProgramKuyrugu(), depo.programKuyrugu())
    } }
    test("gönderim: bilgisayardaki daha yeniyse not düşer; sonraki değişiklik eski imzasıyla (zamana göre) gider") { runBlocking {
        val depo = SahteYerelDepo()
        val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90, 2L to 30), "eski1")
        depo.programKuyruguDegistir { YerelProgram.ekle(YerelProgram.ekle(it, 1, a, 1000)!!, 2, a, 2000) }
        val pcHali: AgSonucu<ProgramSonucu> = AgSonucu.Basarili(ProgramSonucu(false, "pc_yeni", "PC metni", false, h.copy(imza = "pc")))
        val ist = SiraliIstemci(ArrayDeque(listOf(pcHali, red("onay", onay = true))))
        dogru(yerelProgramiGonder(ist, depo))
        esit(listOf("eski1", "eski1"), ist.giden.map { it.imza })
        esit(listOf(YerelProgram.PC_YENI_NOTU, YerelProgram.ONAY_NOTU), depo.programKuyrugu().notlar)
    } }
    test("gönderim: kabulden sonra bağlantı koparsa kalanlar yeni imzayı kalıcı taşır (kendi değişikliğine takılmaz)") { runBlocking {
        val depo = SahteYerelDepo()
        val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90, 2L to 30), "eski1")
        val b = ProgramIstegi.Saat(YP_BUGUN, emptyList(), "eski1")
        val baska = ProgramIstegi.Hafta(YP_BUGUN.plusWeeks(1).let { ProgramKurallari.pazartesi(it) }, ProgramKapsami.SADECE, emptyMap(), "obur")
        depo.programKuyruguDegistir { k ->
            YerelProgram.ekle(YerelProgram.ekle(YerelProgram.ekle(k, 1, a, 1000)!!, 2, b, 2000)!!, 3, baska, 3000)
        }
        // a kabul edilir, sonra PC'ye ulaşılamaz
        dogru(!yerelProgramiGonder(SiraliIstemci(ArrayDeque(listOf(tamam(h.copy(imza = "yeni2"))))), depo))
        val kalan = depo.programKuyrugu().bekleyen
        esit(listOf(2L, 3L), kalan.map { it.id })
        esit(listOf("yeni2", "obur"), kalan.map { it.istek.imza })        // yalnız aynı hafta
        esit(listOf(2000L, 3000L), kalan.map { it.sn })
        // yeniden yükleme (kalıcı kayıttan) de aynı
        esit(listOf("yeni2", "obur"), YerelProgram.coz(YerelProgram.kodla(depo.programKuyrugu())).bekleyen.map { it.istek.imza })
    } }
    test("gönderim: yeni imza onayı yalnız PC 'imza tuttu' ya da 'zaten uygulanmış' dediyse taşır (tarama 2026-12-17)") { runBlocking {
        for ((sira, onayKalir) in listOf("imza" to true, "zaten" to true, "zaman" to false, null to false)) {
            val depo = SahteYerelDepo()
            val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 60, 2L to 30), "eski1")
            val b = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 10), "eski1", onay = true)
            depo.programKuyruguDegistir { YerelProgram.ekle(YerelProgram.ekle(it, 1, a, 1000)!!, 2, b, 2000) }
            val kabul = AgSonucu.Basarili(ProgramSonucu(true, null, "ok", false, h.copy(imza = "yeni2"), sira))
            val ist = SiraliIstemci(ArrayDeque(listOf(kabul, tamam(h))))
            dogru(yerelProgramiGonder(ist, depo))
            esit("yeni2", ist.giden[1].imza)
            dogru(ist.giden[1].onay == onayKalir, "sira=$sira")
        }
    } }
    test("gönderim: bugünün iptali sıradaki onayını hiç kaybetmez (PC iptalde onayı hep ister)") { runBlocking {
        for (sira in listOf("zaman", null)) {
            val depo = SahteYerelDepo()
            val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 60, 2L to 30), "eski1")
            val b = ProgramIstegi.Iptal(YP_BUGUN, "Sınav", "eski1", onay = true)
            depo.programKuyruguDegistir { YerelProgram.ekle(YerelProgram.ekle(it, 1, a, 1000)!!, 2, b, 2000) }
            val kabul = AgSonucu.Basarili(ProgramSonucu(true, null, "ok", false, h.copy(imza = "yeni2"), sira))
            val ist = SiraliIstemci(ArrayDeque(listOf(kabul, tamam(h))))
            dogru(yerelProgramiGonder(ist, depo))
            dogru(ist.giden[1].onay, "iptal onayı düştü: sira=$sira")
        }
    } }
    test("gönderim: ulaşılamazsa ya da izin kapalıysa sıra kalır") { runBlocking {
        val depo = SahteYerelDepo()
        val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90), "eski1")
        depo.programKuyruguDegistir { YerelProgram.ekle(it, 1, a, 1000) }
        dogru(!yerelProgramiGonder(SiraliIstemci(ArrayDeque()), depo))
        esit(1, depo.programKuyrugu().bekleyen.size)
        dogru(!yerelProgramiGonder(SiraliIstemci(ArrayDeque(listOf(red("izin_yok")))), depo))
        esit(1, depo.programKuyrugu().bekleyen.size)
        // başka ret: düşer, PC'nin metni not olur
        dogru(yerelProgramiGonder(SiraliIstemci(ArrayDeque(listOf(red("gun")))), depo))
        dogru(depo.programKuyrugu().notlar.single().endsWith("PC metni"))
    } }
    test("gönderim: gövdede zaman yalnız sıradan giden istekte") {
        val i = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90), "0123456789abcdef")
        dogru("zaman" !in Json.oku(String(ProtokolProgram.programGovdesi(i))).jNesne().keys)
        esit(1700000000L, Json.oku(String(ProtokolProgram.programGovdesi(i.copy(zaman = 1700000000L)))).jNesne()["zaman"])
        esit(i.copy(onay = true, zaman = 5), i.copy(zaman = 5).onayli())
    }

    // ------------------------------------------------------------ depo
    test("depo: sıra kalıcı, önbellek üstünde görünür, yeni eşleşmede silinir") { runBlocking {
        val saklama = BellekDepolama()
        val d1 = KaliciYerelDepo(saklama)
        d1.programOnbellegiYaz(h)
        val a = ProgramIstegi.Bugun(YP_BUGUN, mapOf(1L to 90, 2L to 30), h.imza, true)
        d1.programKuyruguDegistir { YerelProgram.notEkle(YerelProgram.ekle(it, 7, a, 1234)!!, "not") }
        val d2 = KaliciYerelDepo(saklama)
        esit(listOf(BekleyenProgram(7, a, 1234)), d2.programKuyrugu().bekleyen)
        esit(listOf("not"), d2.programKuyrugu().notlar)
        esit(listOf(ProgramKalemi(1, 90), ProgramKalemi(2, 30)), d2.programOnbellegi(YP_BUGUN)!!.gunler[2].plan)
        esit(h.imza, d2.programOnbellegi(YP_BUGUN)!!.imza)
        d2.programOnbellegiSil()
        esit(ProgramKuyrugu(), KaliciYerelDepo(saklama).programKuyrugu())
    } }

    // ------------------------------------------------------------ telefonda eklenen dersin hedefi
    test("ders hedefi: eklendiği gün saklanır, gövdede hedef_dk + tarih; PC kimliği gelince silinir") { runBlocking {
        val saklama = BellekDepolama()
        val d = KaliciYerelDepo(saklama) { YP_BUGUN }
        val yeni = d.dersEkle("Biyoloji", "#35C987", 45 * 60L)
        esit(YP_BUGUN, d.yeniDersGunu(yeni.id))
        esit(YP_BUGUN, KaliciYerelDepo(saklama).yeniDersGunu(yeni.id))
        val m = Json.oku(String(Protokol.dersGovdesi(yeni, YP_BUGUN))).jNesne()
        esit(setOf("ad", "renk", "hedef_dk", "tarih"), m.keys)
        esit(45L, m["hedef_dk"]); esit("2026-12-09", m["tarih"])
        esit(setOf("ad", "renk"), Json.oku(String(Protokol.dersGovdesi(yeni))).jNesne().keys)
        esit(setOf("ad", "renk"), Json.oku(String(Protokol.dersGovdesi(yeni.copy(planSn = 0), YP_BUGUN))).jNesne().keys)
        esit(setOf("ad", "renk"), Json.oku(String(Protokol.dersGovdesi(yeni.copy(planSn = 601 * 60L), YP_BUGUN))).jNesne().keys)
        d.dersKimligiDegistir(yeni.id, Ders(12, "Biyoloji", "#35C987"))
        esit(null, d.yeniDersGunu(yeni.id))
        esit(listOf(12L), d.dersler.first().filter { it.ad == "Biyoloji" }.map { it.id })
    } }
}
