package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.engel.BaglantiKorumasi
import com.opus.sayac.engel.KalanSure
import com.opus.sayac.esit
import com.opus.sayac.test

/*
 * Güvenlik taraması G05 (Aşama 3, "bağlantı koptu, ders engeli en çok 90 dk sürer"): açılış sayacının (BOOT_COUNT)
 * ADB ile değiştirilmesi bağlantı korumasını erken bitirmemeli (engel/BaglantiKorumasi.kt kalanSikiMs).
 */

private const val DK = 60_000L
private const val SA = 60 * DK

internal fun g05Testleri() {
    test("G05: ADB ile açılış sayacı değişse de bağlantı koruması erken bitmez") {
        // Telefon 5 sa önce açılmış; taze PC cevabıyla 90 dk koruma kuruldu (açılış 5)
        val k = BaglantiKorumasi.tazeCevap(
            com.opus.sayac.veri.EngelBilgisi(true, com.opus.sayac.veri.EngelNedeni.DERS, null, emptyList(), emptyList(), "s"),
            java.time.OffsetDateTime.parse("2026-12-12T18:00:00+03:00"), 5 * SA, 5,
        )!!
        esit(90 * DK, k.kalanMs)
        // 10 dk sonra `settings put global boot_count 99`: eski hesap açılıştan geçen 5 sa 10 dk'yı düşerdi
        esit(0L, k.simdiKalan(5 * SA + 10 * DK, 99))
        val g = BaglantiKorumasi.guncel(k, 5 * SA + 10 * DK, 99)
        dogru(g != null, "açılış sayacı değişince koruma bitmemeli")
        esit(80 * DK, g!!.kalanMs)
        // Sonraki güncellemeler de gerçek geçen süreyle düşer
        esit(50 * DK, BaglantiKorumasi.guncel(g, 5 * SA + 40 * DK, 99)!!.kalanMs)
        esit(null, BaglantiKorumasi.guncel(g, 5 * SA + 91 * DK, 99))
    }
    test("G05: gerçek yeniden başlatmada açılıştan geçen süre düşülür; hiçbir durumda gerçekten fazla düşülmez") {
        // Kayıt önceki açılışta 30. dk'da (60 dk kaldı); yeni açılışın 10. dk'sı
        esit(50 * DK, BaglantiKorumasi.guncel(KalanSure(60 * DK, 30 * DK, 5), 10 * DK, 6)!!.kalanMs)
        // Yeni açılışta geçen süre kayıttakinden büyük: belirsiz, sıkı yön (en çok kayıttaki kalan, tavan 90 dk)
        val belirsiz = BaglantiKorumasi.guncel(KalanSure(60 * DK, 2 * DK, 5), 12 * DK, 6)!!.kalanMs
        dogru(belirsiz in 1..60 * DK, "kayıttaki kalanı aşmamalı: $belirsiz")
        // Eski hesaptan hiçbir zaman kısa değil, hiçbir zaman tavanı aşmaz
        for (kalan in listOf(1L, 30 * DK, 90 * DK, 600 * DK)) for (kg in listOf(0L, 5 * DK, 3 * SA))
            for (yg in listOf(0L, 1 * DK, 5 * DK, 3 * SA, 3 * SA + 1, 9 * SA)) for (a in listOf(5, 6, -1)) {
                val k = KalanSure(kalan, kg, 5)
                val yeni = BaglantiKorumasi.guncel(k, yg, a)?.kalanMs ?: 0L
                val eski = k.simdiKalan(yg, a).coerceAtMost(BaglantiKorumasi.EN_COK_MS)
                dogru(yeni >= eski, "kısaldı: $k $yg $a -> $yeni < $eski")
                dogru(yeni <= BaglantiKorumasi.EN_COK_MS, "tavan aşıldı")
            }
    }
    test("G05: aynı açılışta kayıt uzamaz ve süre dolunca biter (kalıcı kilitlenme yok)") {
        val k = KalanSure(90 * DK, 10 * DK, 5)
        esit(KalanSure(80 * DK, 20 * DK, 5), BaglantiKorumasi.guncel(k, 20 * DK, 5))
        esit(null, BaglantiKorumasi.guncel(k, 100 * DK, 5))
        esit(null, BaglantiKorumasi.guncel(k, 100 * DK, 77))                   // sayaç değişse de biter
        // Bozuk dev kayıt da en çok 90 dk
        esit(90 * DK, BaglantiKorumasi.guncel(KalanSure(Long.MAX_VALUE / 2, 0, 5), 0, 5)!!.kalanMs)
    }
}
