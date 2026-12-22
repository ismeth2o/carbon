package com.opus.sayac.ui.ana

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni

/* Ana sayfadaki "Shorts engeli kapalı" kartı: yalnız ders/engel sürerken ve Erişilebilirlik servisi kapalıyken. */
fun uyariTestleri() {
    val kapali = EngelDurumu.Hazir(false, null)
    val acik = EngelDurumu.Hazir(true, null, EngelNedeni.ELLE)
    test("shorts uyarısı: göster/gizle tablosu") {
        // (ders sürüyor, engel, iç engel açık) -> görünür
        val tablo = listOf(
            Triple(false, kapali, false) to false,              // ders yok, engel yok: dırdır yok
            Triple(false, kapali, true) to false,
            Triple(true, kapali, false) to true,                // ders sürüyor, servis kapalı
            Triple(true, kapali, true) to false,                // servis açık: kart yok
            Triple(false, acik, false) to true,                 // elle engel açık, servis kapalı
            Triple(false, acik, true) to false,
            Triple(true, acik, false) to true,
            Triple(false, EngelDurumu.VpnIzniYok, false) to false,   // engel kurulmamış, ders yok
            Triple(true, EngelDurumu.OzelDnsAcik, false) to true,     // ders sürüyorsa VPN durumu fark etmez
        )
        for ((g, beklenen) in tablo) esit(beklenen, shortsUyarisiGorunur(g.first, g.second, g.third))
    }
    test("shorts uyarısı: duraklatılmış / moladaki ders de 'sürüyor' sayılır (servis o zaman da çalışır)") {
        val s = Sayac().basla(com.opus.sayac.veri.Ders(1, "Fizik", "#4DC8C0", 3000), "u",
            java.time.OffsetDateTime.parse("2027-01-15T10:00:00+03:00"))
        val t = java.time.OffsetDateTime.parse("2027-01-15T10:10:00+03:00")
        esit(true, shortsUyarisiGorunur(s.duraklat(t).calisiyor, kapali, false))
        esit(true, shortsUyarisiGorunur(s.molaVer(t).calisiyor, kapali, false))
        esit(false, shortsUyarisiGorunur(Sayac().calisiyor, kapali, false))
    }
    test("shorts uyarısı: metinler") {
        esit("Shorts engeli kapalı", SHORTS_UYARI_BASLIGI)
        esit("Ders sürerken Shorts ve Reels'i kapatabilmem için Erişilebilirlik'te Carbon'u aç.", shortsUyarisiMetni(true))
        esit("Engel açıkken Shorts ve Reels'i kapatabilmem için Erişilebilirlik'te Carbon'u aç.", shortsUyarisiMetni(false))
    }
    test("shorts uyarısı: hizmet ayarda açık ama çalışmıyor") {
        esit("Shorts engeli çalışmıyor", shortsUyarisiBasligi(true))
        esit("Shorts engeli kapalı", shortsUyarisiBasligi(false))
        esit("Telefon engel hizmetini durdurmuş. Erişilebilirlik'te Carbon'u kapatıp yeniden açman yeterli.", shortsUyarisiMetni(true, true))
        esit(shortsUyarisiMetni(false), shortsUyarisiMetni(false, false))
    }
}
