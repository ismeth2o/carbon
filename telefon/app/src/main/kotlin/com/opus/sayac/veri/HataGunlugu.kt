package com.opus.sayac.veri

import kotlin.coroutines.cancellation.CancellationException

/**
 * Bilerek yutulan hataların izi. Uygulama bir hatayı yutup çalışmayı sürdürdüğünde (bozuk kayıt atlanır, okunamayan
 * dosya yeniden denenir) sahada "oturum neden görünmüyor" sorusunun cevabı günlükte kalsın diye her yutma buraya yazılır.
 *
 * Yalnız sabit bir yer etiketi ve istisnanın tür adı yazılır: değişken içerik (ders adı, oturum, adres) günlüğe
 * girmez. Uygulama açılışında [yazici] Android günlüğüne bağlanır (OpusUygulama); testlerde ve bağlanmamışken
 * hiçbir şey yazılmaz, testler [yazici]'yı değiştirip yutulan hataları sayabilir. [yazici] kendisi istisna atarsa yutulur.
 * Saf: birim testli.
 */
object HataGunlugu {
    @Volatile var yazici: (yer: String, tur: String) -> Unit = { _, _ -> }

    fun yaz(yer: String, hata: Throwable) = olay(yer, hata.javaClass.simpleName)

    /** İstisna olmayan, kendiliğinden düzeltilmiş bir durumun izi ([tur]: sabit kısa kod). */
    fun olay(yer: String, tur: String) {
        try { yazici(yer, tur) } catch (_: Exception) {}
    }
}

/** Başarısız sonucun hatasını [yer] etiketiyle [HataGunlugu]'na yazar; sonucu aynen döndürür. */
fun <T> Result<T>.gunlukle(yer: String): Result<T> {
    exceptionOrNull()?.let { HataGunlugu.yaz(yer, it) }
    return this
}

/**
 * Askıya alınan [govde]'yi çalıştırır; hata verirse günlüğe yazıp null döner. İptal (CancellationException) yutulmaz:
 * `runCatching` kapsamın iptalini de yutardı.
 */
suspend fun <T> yutVeGunlukle(yer: String, govde: suspend () -> T): T? = try {
    govde()
} catch (e: CancellationException) {
    throw e
} catch (e: Exception) {
    HataGunlugu.yaz(yer, e)
    null
}
