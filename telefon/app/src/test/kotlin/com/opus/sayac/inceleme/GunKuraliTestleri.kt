package com.opus.sayac.inceleme

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.dersBugunSn
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.toplamGunu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.GecmisSayfasi
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.oturumGunu
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Bulgu 9: telefonun "Bugün" toplamı PC ile aynı gün kuralını kullanır (core/gun.py): oturum BAŞLADIĞI mantıksal
 * güne sayılır, gün `gunBaslangicSaati`'nde (varsayılan 04:00) döner. Eskiden telefon bittiği takvim gününü
 * kullanıyordu: 23:00'te başlayan gönderilmemiş ders 00:00-04:00 arası "Bugün"den düşüyor, 01:00'deki ders 04:00'ten
 * sonra yeni güne sayılıp eşitlemede toplamdan çıkıyordu.
 */

private fun z(s: String) = OffsetDateTime.parse("2026-12-${s}+03:00")
private val KIM = Ders(3, "Kimya", "#4DC8C0", 3600)
private fun ot(u: String, bas: String, bit: String, d: Long = 3) =
    Oturum(u, d, z(bas), z(bit), java.time.Duration.between(z(bas), z(bit)).seconds, listOf(Aralik(z(bas), z(bit))))
private fun pc(simdi: String, toplam: Long) = PcDurumu("PC", z(simdi), null,
    BugunOzeti(toplam, 7200, listOf(DersGunluk(3, "Kimya", "#4DC8C0", toplam, 3600))), listOf(KIM), 0, alindi = z(simdi))

fun gunKuraliTestleri() {
    test("bulgu 9: oturum günü = başladığı mantıksal gün (04:00 sınırı, PC'nin gün başlangıcıyla)") {
        esit(LocalDate.of(2026, 12, 6), oturumGunu(ot("a", "06T23:00:00", "07T00:30:00")))
        esit(LocalDate.of(2026, 12, 6), oturumGunu(ot("b", "07T01:00:00", "07T02:00:00")))
        esit(LocalDate.of(2026, 12, 7), oturumGunu(ot("c", "07T04:00:00", "07T05:00:00")))
        esit(LocalDate.of(2026, 12, 7), oturumGunu(ot("d", "07T01:00:00", "07T02:00:00"), gunBaslangicSaati = 0))
        esit(LocalDate.of(2026, 12, 6), toplamGunu(z("07T03:59:59")))
        esit(LocalDate.of(2026, 12, 7), toplamGunu(z("07T04:00:00")))
    }

    test("bulgu 9: 23:00'te başlayan gönderilmemiş ders 00:00-04:00 arası 'Bugün'de kalır (PC toplamıyla birlikte)") {
        val o = ot("gece", "06T23:00:00", "06T23:50:00")
        val simdi = z("07T01:00:00")
        val gun = toplamGunu(simdi)
        // PC'nin canlı özeti de 6 Aralık'ın (PC'nin günü 04:00'te döner): 1 saat PC + 50 dk telefon.
        val oz = gunOzeti(gun, pc("07T00:55:00", 3600), listOf(o), setOf("gece"), 0)
        esit(3600L + 50 * 60, oz.toplamSn)
        esit(true, oz.pcVar)
        esit(3600L + 50 * 60, dersBugunSn(3, gun, pc("07T00:55:00", 3600), listOf(o), setOf("gece")))
    }

    test("bulgu 9: 01:00'deki ders 04:00'ten sonra yeni güne geçmez (eşitlemeden sonra toplam düşmez)") {
        val o = ot("gece", "07T01:00:00", "07T02:00:00")
        val gun = toplamGunu(z("07T05:00:00"))
        esit(LocalDate.of(2026, 12, 7), gun)
        esit(0L, gunOzeti(gun, null, listOf(o), setOf("gece"), 0).toplamSn)
    }

    test("bulgu 9: 04:00'ü geçen süren ders başladığı güne sayılır; PC'nin dünkü özeti bugüne yazılmaz") {
        val s = Sayac().basla(KIM, "s", z("07T03:30:00"))
        val gun = toplamGunu(z("07T04:30:00"))
        esit(0L, gunOzeti(gun, null, emptyList(), emptySet(), s.gecenSn(z("07T04:30:00")), s.basladi).toplamSn)
        esit(3600L, gunOzeti(toplamGunu(z("07T04:30:00")).minusDays(1), null, emptyList(), emptySet(),
            s.gecenSn(z("07T04:30:00")), s.basladi).toplamSn)
        // 03:00'te alınmış PC özeti (6 Aralık'ın) 7 Aralık'ın toplamına girmez
        esit(false, gunOzeti(gun, pc("07T03:00:00", 3600), emptyList(), emptySet(), 0).pcVar)
    }

    test("bulgu 9: depo günü PC'nin gün başlangıç saatini izler (PC geçmişinden)") { runBlocking {
        val d = KaliciYerelDepo(BellekDepolama())
        d.oturumKaydet(ot("x", "07T01:30:00", "07T02:00:00"))
        esit(listOf("x"), d.gununOturumlari(LocalDate.of(2026, 12, 6)).first().map { it.uuid })
        // PC gün başlangıcını 01:00 yaptı: 01:30 artık 7 Aralık
        d.pcGecmisiYaz(GecmisSayfasi(1, 1, null, emptyList(), emptyList(), null), null, null, z("07T05:00:00"))
        esit(listOf("x"), d.gununOturumlari(LocalDate.of(2026, 12, 7)).first().map { it.uuid })
        esit(listOf("x"), d.donemOturumlari(LocalDate.of(2026, 12, 7), LocalDate.of(2026, 12, 7)).first().map { it.uuid })
    } }
}
