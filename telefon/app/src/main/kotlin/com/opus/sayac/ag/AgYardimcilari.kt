package com.opus.sayac.ag

import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import kotlinx.coroutines.CancellationException

/** Cevabı veri modeline çevirir; bozuk biçim GECERSIZ hatası olur. */
internal inline fun <T> coz(sonuc: AgSonucu<MuhurluTasima.Cevap>, donustur: (Any?) -> T): AgSonucu<T> = when (sonuc) {
    is AgSonucu.Hata -> sonuc
    is AgSonucu.Basarili -> try {
        AgSonucu.Basarili(donustur(sonuc.deger.nesne))
    } catch (e: Exception) {
        AgSonucu.Hata(AgHatasi.GECERSIZ, "biçim: ${e.message}")
    }
}

/** Asıl sonucu bozmaması gereken yan iş (önbellek yazımı); iptal yine yukarı çıkar. */
internal inline fun sessizce(blok: () -> Unit) {
    try {
        blok()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        // yok sayılır
    }
}
