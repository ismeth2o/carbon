package com.opus.sayac.ag

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Eşleşme kaydının ([EsKaydi]: K_kok + PC adresi) bellek önbelleği; Keystore'a her istekte gidilmez. [WifiEsitleme],
 * [EslestirmeAkisi] ve [AdresYenidenBulucu] kaydı yalnız buradan okur ve yazar.
 *
 * "Kayıt yok" ile "kasa okunamadı" ayrıdır (tur 3 B6): kasa okuması istisna verirse sonuç önbelleğe ALINMAZ, sonraki
 * çağrı yeniden dener. Eskiden tek bir geçici Keystore hatası süreç boyunca "eşleşme yok" sayılıyordu (kart "bağlı"
 * gösterirken her eşitleme ESLESMEMIS dönüyordu).
 */
internal class EslesmeKaydiOnbellegi(private val kasa: AnahtarKasasi) {
    @Volatile private var onbellek: EsKaydi? = null
    @Volatile private var okundu = false

    /** Bellekteki kayıt (henüz okunmadıysa ya da eşleşme yoksa null). */
    val guncel: EsKaydi? get() = onbellek

    /** Eşleşme kaydı | null (kayıt yok ya da kasa şu an okunamadı; ikincisi önbelleğe alınmaz). */
    suspend fun oku(): EsKaydi? {
        if (okundu) return onbellek
        return withContext(Dispatchers.IO) {
            val k = try {
                kasa.oku()
            } catch (e: Exception) {
                return@withContext null                       // geçici olabilir: sonraki çağrı yeniden okur
            }
            onbellek = k
            okundu = true
            k
        }
    }

    /** Kasaya yazar (hata çağırana çıkar), sonra belleğe alır. */
    suspend fun yaz(k: EsKaydi) {
        withContext(Dispatchers.IO) { kasa.yaz(k) }
        onbellek = k
        okundu = true
    }

    /** Kasaya yazmayı dener; yazılamazsa kayıt yalnız bu süreçte (bellekte) kullanılır. İptal yutulmaz. */
    suspend fun yazYaDaBellekte(k: EsKaydi) {
        try {
            yaz(k)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            onbellek = k
        }
    }

    /** Eşleşme kaldırıldı: kasa silinir (silinemese de bellekteki anahtar sıfırlanıp bırakılır). */
    suspend fun sil() {
        try {
            withContext(Dispatchers.IO) { kasa.sil() }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // silinemese de bellekteki anahtar bırakılır
        }
        onbellek?.kok?.fill(0)
        onbellek = null
        okundu = true
    }
}
