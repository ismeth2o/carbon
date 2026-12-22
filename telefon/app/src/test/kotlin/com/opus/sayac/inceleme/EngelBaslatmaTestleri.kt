package com.opus.sayac.inceleme

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.engel.AlarmKurali
import com.opus.sayac.engel.AlarmPlani
import com.opus.sayac.engel.AlarmTuru
import com.opus.sayac.engel.BaslatmaIzleyici

/*
 * Bulgu 4: saatli engel / VPN arka plandan başlatılamayınca sessizce açılmıyordu. Kesin alarm izni varsa sınır alarmı
 * kesin ve uykuda da çalışır (ön plan servisi muafiyeti); başlatma reddedilince ve engel hâlâ etkinken kullanıcı
 * uyarılır, servis başlayınca uyarı kalkar.
 */
fun engelBaslatmaTestleri() {
    test("bulgu 4: kesin alarm izni varsa ana alarm kesin, yoksa pencereli; yedek her durumda bir pencere sonra") {
        esit(listOf(AlarmPlani(AlarmTuru.KESIN, 5_000L, AlarmKurali.ISTEK_ANA),
            AlarmPlani(AlarmTuru.YEDEK, 5_000L + AlarmKurali.PENCERE_MS, AlarmKurali.ISTEK_YEDEK)), AlarmKurali.plan(5_000L, true))
        esit(listOf(AlarmTuru.PENCERELI, AlarmTuru.YEDEK), AlarmKurali.plan(5_000L, false).map { it.tur })
        // Aynı istek kodları: yeni plan eskisinin yerine geçer (iki ana alarm birikmez)
        esit(AlarmKurali.plan(1L, true).map { it.istek }, AlarmKurali.plan(9L, false).map { it.istek })
    }

    test("bulgu 4: başlatma reddedilince ve engel etkinken uyarı; servis başlayınca ya da engel bitince yok") {
        val b = BaslatmaIzleyici()
        esit(false, b.uyari(etkin = true, calisiyor = false))                // hiç denenmedi/başarısız olmadı
        b.basarisiz(1_000L)
        b.basarisiz(2_000L)
        esit(1_000L, b.basarisizAnMs)                                          // ilk başarısızlık anı korunur
        esit(2, b.basarisizSayisi)
        esit(true, b.uyari(etkin = true, calisiyor = false))
        esit(false, b.uyari(etkin = false, calisiyor = false))                // pencere bitti: uyarı yok
        esit(false, b.uyari(etkin = true, calisiyor = true))                  // başka yoldan başladı
        b.basladi()
        esit(false, b.uyari(etkin = true, calisiyor = false))
        esit(null, b.basarisizAnMs)
    }
}
