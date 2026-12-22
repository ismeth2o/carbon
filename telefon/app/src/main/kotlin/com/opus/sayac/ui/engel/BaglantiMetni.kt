package com.opus.sayac.ui.engel

import com.opus.sayac.ui.kadarMetni
import com.opus.sayac.veri.BaglantiEngeli
import java.time.OffsetDateTime

/*
 * Aşama 3, A6 "Bağlantı koptu = engel sürer": Engel kartı ve Ana sayfadaki bilgisayar bağlantısı satırının metni.
 * Saf Kotlin (birim testli). Anlar duvar saatindedir (veri/BaglantiEngeli.kt). Kırmızı yok: kopukken amber uyarı.
 */

/** [kopuk]: amber uyarı (simge + metin); değilse sakin yeşil nokta satırı. [alt]: ikinci satır | null. */
data class BaglantiSatiri(val baslik: String, val alt: String?, val kopuk: Boolean)

const val BAGLANTI_NOTU = "Bağlantı kopunca engel en çok 90 dk sürer, sonra kendiliğinden kalkar."

/** Saat + yönelme eki: "19:40'a", "20:00'ye", "16:00'ya" (ui/Bicim.kt kadarMetni ile aynı ünlü uyumu). */
fun dekMetni(z: OffsetDateTime): String = kadarMetni(z).removeSuffix(" kadar")

/**
 * PC ders engeli sürerken satır; yoksa null. [ulasilamiyor]: eşitleme rozeti "Ulaşılamıyor". PC'nin kısa süreli
 * ders izni geçtiyse de bağlantı kopmuş sayılır (son eşitleme başarısız ya da eşitleme hiç gelmedi).
 */
fun baglantiSatiri(b: BaglantiEngeli?, ulasilamiyor: Boolean, simdi: OffsetDateTime): BaglantiSatiri? {
    if (b == null || !b.korumaBitisi.isAfter(simdi)) return null
    val bagli = !ulasilamiyor && b.kiraBitisi?.isAfter(simdi) == true
    if (bagli) {
        val son = b.dersSonu?.takeIf { it.isAfter(simdi) }
        val metin = if (son != null) "Bilgisayara bağlı · ders engeli açık, ${dekMetni(son)} dek" else "Bilgisayara bağlı · ders engeli açık"
        return BaglantiSatiri(metin, null, kopuk = false)
    }
    return BaglantiSatiri("Bilgisayara ulaşılamıyor · ders engeli ${dekMetni(b.korumaBitisi)} dek sürüyor", BAGLANTI_NOTU, kopuk = true)
}
