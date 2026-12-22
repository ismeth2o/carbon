package com.opus.sayac.inceleme

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.GunBlogu
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.PlanliHatirlatmaKurali
import java.time.LocalDate
import java.time.LocalTime

/*
 * İncelemede okunmamış dosyaların gözden geçirilmesinde bulunan hatalar (20 Aralık).
 */
fun gozdenGecirmeTestleri() {
    test("planlı hatırlatma başlığı: bulunma eki saatin okunuşuna göre (eskiden hep 'te: \"10:00'te\")") {
        fun b(sa: Int, dk: Int) = GunBlogu(LocalDate.of(2026, 12, 21), PlanliBlok(1, LocalTime.of(sa, dk), LocalTime.of(sa + 1, dk)))
        esit("Matematik 15:00'te başlıyor", PlanliHatirlatmaKurali.baslik("Matematik", b(15, 0)))
        esit("Ders 10:00'da başlıyor", PlanliHatirlatmaKurali.baslik(null, b(10, 0)))
        esit("Kimya 09:00'da başlıyor", PlanliHatirlatmaKurali.baslik("Kimya", b(9, 0)))
        esit("Kimya 20:00'de başlıyor", PlanliHatirlatmaKurali.baslik("Kimya", b(20, 0)))
        esit("Kimya 16:30'da başlıyor", PlanliHatirlatmaKurali.baslik("Kimya", b(16, 30)))
        esit("Kimya 13:45'te başlıyor", PlanliHatirlatmaKurali.baslik("Kimya", b(13, 45)))
    }
}
