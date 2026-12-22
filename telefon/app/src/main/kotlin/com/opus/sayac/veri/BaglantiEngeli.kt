package com.opus.sayac.veri

import java.time.OffsetDateTime

/**
 * Aşama 3, fikir 6 "Bağlantı koptu = engel sürer" (A6). PC'de ders sürerken gelen ders engelinin telefondaki
 * görünümü; ui Engel kartında ve Ana sayfada "Bilgisayara bağlı / ulaşılamıyor" satırını bundan kurar.
 * Anlar DUVAR saatindedir (gösterim için; kararlar engel/ içinde kurcalamaya dayanıklı saatle verilir).
 *
 * [korumaBitisi]: PC'ye ulaşılamazsa ders engelinin en geç süreceği an (son başarılı PC temasından en çok 90 dk,
 * PC ders sonunu bildirdiyse o daha erkense o). [kiraBitisi]: PC'nin son cevabının geçerliliği (kısa süreli; PC'ye
 * ulaşıldıkça yenilenir; geçtiyse bağlantı kopmuş sayılır). [dersSonu]: PC'nin bildirdiği ders sonu | null.
 */
data class BaglantiEngeli(
    val korumaBitisi: OffsetDateTime,
    val kiraBitisi: OffsetDateTime?,
    val dersSonu: OffsetDateTime? = null,
)
