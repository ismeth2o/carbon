package com.opus.sayac.ui.ana

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.engel.KurulumUyarisi
import com.opus.sayac.ui.engel.engelKartMetni
import com.opus.sayac.ui.engel.kurulumUyarisi
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.MolaBakiyesi
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.VARSAYILAN_MOLA_KURALI
import com.opus.sayac.veri.durumKirilmasi
import com.opus.sayac.veri.molaHakkiHesapla
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime

/* 22 Aralık arayüz önerileri: akış şeridi mantıksal günle, plan çerçevesi, başka VPN bilgisi, molaya kalan çalışma. */

private val GUN = LocalDate.parse("2026-12-06")
private fun an(gun: Int, sa: Int, dk: Int = 0) = OffsetDateTime.parse("2026-12-%02dT%02d:%02d:00+03:00".format(gun, sa, dk))
private fun yakin(beklenen: Float, gercek: Float) = dogru(kotlin.math.abs(beklenen - gercek) < 1e-4f, "beklenen $beklenen, gelen $gercek")

fun onerilerTestleri() {
    test("akış şeridi: gün başlangıcından 24 saat, etiketler 04-10-16-22-04") {
        val s = akisSeridi(GUN, listOf(Aralik(an(6, 10), an(6, 16))), emptyList(), an(6, 22), listOf(7L))
        esit(listOf("04:00", "10:00", "16:00", "22:00", "04:00"), s.etiketler)
        yakin(0.25f, s.calisma[0].start); yakin(0.5f, s.calisma[0].endInclusive); yakin(0.75f, s.simdi)
        esit(listOf<Long?>(7L), s.calismaDers)
        esit("00:00", akisSeridi(GUN, emptyList(), emptyList(), an(6, 1), gunBaslangicSaati = 0).etiketler[0])
    }
    test("akış şeridi: gece yarısından sonraki çalışma günün SONUNDA; gün dışı alınmaz, taşan kesilir") {
        val s = akisSeridi(GUN, listOf(Aralik(an(7, 1), an(7, 2)), Aralik(an(6, 2), an(6, 3)), Aralik(an(7, 3), an(7, 5)), Aralik(an(7, 4), an(7, 5))),
            emptyList(), an(7, 3, 30), listOf(1L, 2L, 3L, 4L))
        esit(listOf<Long?>(1L, 3L), s.calismaDers)
        yakin(21f / 24, s.calisma[0].start); yakin(1f, s.calisma[1].endInclusive); yakin(23.5f / 24, s.simdi)
    }
    test("akış şeridi: saat geri alınmış ters aralık ters çizilmez") {
        val s = akisSeridi(GUN, listOf(Aralik(an(6, 12), an(6, 11))), emptyList(), an(6, 12))
        esit(s.calisma[0].start, s.calisma[0].endInclusive)
    }
    test("akış şeridi: plan bugünün blokları + ertesi günün gece bloğu; bugünün 04:00 öncesi önceki gündedir") {
        fun b(id: Long, x: Int, y: Int) = PlanliBlok(id, LocalTime.of(x, 0), LocalTime.of(y, 0))
        val y = GUN.plusDays(1)
        val s = akisSeridi(GUN, emptyList(), emptyList(), an(6, 12), plan = listOf(GUN to b(1, 16, 18), GUN to b(2, 1, 2), y to b(3, 1, 2), y to b(4, 9, 10)))
        esit(listOf(1L, 3L), s.plan.map { it.dersId })
        yakin(0.5f, s.plan[0].yer.start); yakin(14f / 24, s.plan[0].yer.endInclusive); yakin(21f / 24, s.plan[1].yer.start)
    }
    test("akış şeridi: engel pencereleri aynı eksende; gün başını aşan pencere iki güne bölünür") {
        val p = seritPencereleri(listOf(0 to 300, 17 * 60 to 19 * 60, 60 to 120), listOf(0 to 300, 10 * 60 to 11 * 60))
        esit(listOf(0 to 300, 1020 to 1140, 0 to 300), p.map { it.bas to it.bit })
        yakin(0f, p[0].yer.start); yakin(1f / 24, p[0].yer.endInclusive); yakin(13f / 24, p[1].yer.start)
        yakin(20f / 24, p[2].yer.start); yakin(1f, p[2].yer.endInclusive)
    }
    test("başka VPN: engel kapalıyken bilgi, engel beklerken uyarı; yalnız kapalıyken 'dokunulmuyor'") {
        val bosta = EngelDurumu.Hazir(false, null, baskaVpn = true)
        for (d in listOf(bosta, EngelDurumu.BaskaVpnAcik())) {
            esit("Engel kapalı" to "Başka bir VPN açık, ona dokunulmuyor", engelKartMetni(d, an(6, 12)))
            esit(KurulumUyarisi.BASKA_VPN, kurulumUyarisi(d)); esit("Kapalı" to "Başka VPN açık", engelKarosu(d))
        }
        val bekleyen = EngelDurumu.BaskaVpnAcik(engelBekliyor = true)
        esit("Engel çalışmıyor" to "Başka bir VPN açık", engelKartMetni(bekleyen, an(6, 12)))
        esit(KurulumUyarisi.BASKA_VPN_ENGELLIYOR, kurulumUyarisi(bekleyen)); esit("Çalışmıyor", engelKarosu(bekleyen).first)
        esit("Engel kapalı" to "Süre seç, sonra aç", engelKartMetni(EngelDurumu.Hazir(false, null), an(6, 12)))
        esit(null, kurulumUyarisi(EngelDurumu.Hazir(false, null)))
        esit(null, durumKirilmasi(EngelDurumu.BaskaVpnAcik(), bekleyen, etkin = true))       // aynı VPN ikinci kez kırılma sayılmaz
    }
    test("mola kartı: molaya kalan çalışma dersin kuralıyla; yukarı yuvarlanır") {
        esit(30L, molayaKalanDk(0, VARSAYILAN_MOLA_KURALI)); esit(12L, molayaKalanDk(180, VARSAYILAN_MOLA_KURALI))
        esit(1L, molayaKalanDk(299, VARSAYILAN_MOLA_KURALI)); esit(null, molayaKalanDk(300, VARSAYILAN_MOLA_KURALI))
        esit(25L, molayaKalanDk(0, MolaKurali(25.0, 5.0, 1.0))); esit(null, molayaKalanDk(0, MolaKurali(60.0, 0.0, 1.0)))
        esit(36L, molayaKalanDk(-60, VARSAYILAN_MOLA_KURALI)); esit(null, molayaKalanDk(-7200, VARSAYILAN_MOLA_KURALI))
        // Söylenen süre çalışılınca hak gerçekten hedefe ulaşır.
        for (sn in 0L until MOLA_HEDEFI_SN step 7) dogru(sn + VARSAYILAN_MOLA_KURALI.kazanc(molayaKalanDk(sn, VARSAYILAN_MOLA_KURALI)!! * 60) >= MOLA_HEDEFI_SN)
    }
    test("mola kartı: hak yokken hedef, kullanılabilir hak varken eski kart ve düğme") {
        val h = molaHakkiHesapla(MolaBakiyesi(0, an(6, 9)), emptyList(), an(6, 12))
        val k = molaKarti(h, 0, Sayac(), an(6, 12))
        esit("30 dk daha çalış, 5 dk mola kazan", k.baslik); esit("Şu an 0 dk · PC'den bugün 09:00", k.metin); esit(null, k.dugme)
        esit("Mola hakkın · 3 dk", molaKarti(h, 180, Sayac(), an(6, 12)).baslik)
        val pcsiz = molaHakkiHesapla(null, emptyList(), an(6, 12))
        esit("12 dk daha çalış, 5 dk mola kazan", molaKarti(pcsiz, 180, Sayac(), an(6, 12)).baslik)
        esit("Mola hakkın · 0 dk", molaKarti(h, -7200, Sayac(), an(6, 12)).baslik)                // büyük borç: süre yazılmaz
    }
}
