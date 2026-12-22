package com.opus.sayac.inceleme

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.engel.AlanKumesi
import com.opus.sayac.engel.EngelAnligi
import com.opus.sayac.engel.SorguKarari

/*
 * Bulgu 14: DNS tüneli, anlığın geçerlilik süresi dolduğu an sorguyu süzmeden iletiyordu (ana iş parçacığı kararı
 * yenileyene dek engelli alanlar çözülebiliyordu). Artık eski kümeyle karar verilir ve yenileme istenir.
 */
fun dnsKararTestleri() {
    val a = EngelAnligi(AlanKumesi.kur(listOf("youtube.com")), gecerlilikSonuMs = 10_000L)
    test("bulgu 14: süre dolmadan engelli alan engellenir, diğeri iletilir, yenileme yok") {
        esit(SorguKarari(engelle = true, yenile = false), a.karar("m.youtube.com", 9_999L))
        esit(SorguKarari(engelle = false, yenile = false), a.karar("wikipedia.org", 9_999L))
    }
    test("bulgu 14: süre dolunca da eski kümeyle engellenir (şüphede engelle) ve yenileme istenir") {
        esit(SorguKarari(engelle = true, yenile = true), a.karar("youtube.com", 10_000L))
        esit(SorguKarari(engelle = false, yenile = true), a.karar("wikipedia.org", 50_000L))
        esit(SorguKarari(engelle = false, yenile = false), EngelAnligi.KAPALI.karar("youtube.com", Long.MAX_VALUE - 1))
    }
}
