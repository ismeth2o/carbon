package com.opus.sayac.inceleme

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.surenOturum
import com.opus.sayac.veri.AnahtarDeger
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Bulgu 12: süren oturum her Duraklat / Devam / Mola'da ana depo dosyasının (1000 oturum, program önbelleği) TAMAMINI
 * yeniden yazdırıyordu ve `apply` ile (süreç hemen ölürse kaybolabilir). Artık süren oturum ayrı, küçük ve eşzamanlı
 * yazılan bir kayıtta; eski sürümün ana dosyadaki kaydı ilk yazımda taşınır.
 */

private val T = OffsetDateTime.parse("2026-12-20T09:00:00+03:00")
private val FIZ = Ders(2, "Fizik", "#AA66FF", 3600)

/** Yazım sayan bellek deposu. */
private class SayanDepo(baslangic: Map<String, String> = emptyMap()) : AnahtarDeger {
    val ic = BellekDepolama(baslangic)
    val yazilan = mutableListOf<String>()
    override fun hepsi() = ic.hepsi()
    override fun yaz(anahtar: String, deger: String?) { yazilan += anahtar; ic.yaz(anahtar, deger) }
}

fun depoYazimTestleri() {
    test("bulgu 12: süren oturum yazımı ana depoya dokunmaz; yeniden açılışta ayrı kayıttan okunur") { runBlocking {
        val ana = SayanDepo()
        val suren = SayanDepo()
        val d = KaliciYerelDepo(ana, BellekMetinDosyasi(), surenDepo = suren)
        val s = Sayac().basla(FIZ, "s1", T)
        d.surenOturumYaz(s.surenOturum())
        d.surenOturumYaz(s.duraklat(T.plusMinutes(5)).surenOturum())
        d.surenOturumYaz(s.duraklat(T.plusMinutes(5)).devam(T.plusMinutes(7)).surenOturum())
        esit(emptyList<String>(), ana.yazilan)
        esit(3, suren.yazilan.size)
        val acilis = KaliciYerelDepo(BellekDepolama(ana.ic.icerik), BellekMetinDosyasi(), surenDepo = BellekDepolama(suren.ic.icerik))
        esit(s.duraklat(T.plusMinutes(5)).devam(T.plusMinutes(7)).surenOturum(), acilis.surenOturum())
        d.surenOturumYaz(null)
        esit(null, KaliciYerelDepo(BellekDepolama(), BellekMetinDosyasi(), surenDepo = BellekDepolama(suren.ic.icerik)).surenOturum())
    } }

    test("bulgu 12: eski sürümün ana dosyadaki süren kaydı okunur ve ilk yazımda ayrı kayda taşınır") { runBlocking {
        val eski = Sayac().basla(FIZ, "eski", T).surenOturum()!!
        val ana = SayanDepo(mapOf("suren_oturum" to KaliciYerelDepo.surenKodla(eski)))
        val suren = SayanDepo()
        val d = KaliciYerelDepo(ana, BellekMetinDosyasi(), surenDepo = suren)
        esit(eski, d.surenOturum())
        d.surenOturumYaz(eski)                                                   // aynı kayıt da taşınır
        esit(KaliciYerelDepo.surenKodla(eski), suren.ic.icerik["suren_oturum"])
        esit(null, ana.ic.icerik["suren_oturum"])
        esit(eski, KaliciYerelDepo(BellekDepolama(ana.ic.icerik), BellekMetinDosyasi(), surenDepo = BellekDepolama(suren.ic.icerik)).surenOturum())
    } }
}
