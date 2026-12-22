package com.opus.sayac.ag

import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.PcAdresi
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.IOException
import java.security.SecureRandom

/**
 * Mühürlü tek istek (docs/sozlesme-esitleme.md §5-6): istek hazırlar, taşır, cevabı doğrular ve çözer.
 * Eşleşme kaydına, kasaya ve bağlantı durumuna DOKUNMAZ (bunlar [WifiEsitleme]'nin işi); yalnız ölçtüğü saat farkını
 * [saatFarkiBildir] / [olculenFarkBildir] ile bildirir. Hiçbir çağrı istisna sızdırmaz (iptal hariç).
 *
 * Adres bağlama: her istek [Protokol.BASLIK_ADRES] taşır; PC cevap AAD'sine kendi "ip:port"unu ekler. Önce bağlandığımız
 * adresle doğrulanır; [adresBagli] false ise (bu PC'nin bağladığı hiç görülmedi: eski PC ya da eski eşleşme) bağsız
 * AAD de denenir. Sonuçtaki [Cevap.bagli] true ise çağıran bunu kalıcı olarak öğrenir; sonra bağsız cevap reddedilir
 * (aktarıcı ve sürüm düşürme).
 */
internal class MuhurluTasima(
    private val http: HttpTasiyici,
    private val saatMs: () -> Long,
    private val rastgele: SecureRandom,
    private val saatFarkiBildir: (Long?) -> Unit,
    private val olculenFarkBildir: (Long) -> Unit,
) {
    /** Doğrulanmış cevap: [nesne] JSON (ya da null), [bagli] cevap PC'nin adresine bağlıydı. */
    class Cevap(val durum: Int, val nesne: Any?, val bagli: Boolean)

    /** PC tek IP'den en çok 2 eşzamanlı bağlantı kabul eder: istekler sırayla gider. */
    private val tasimaKilidi = Mutex()

    private fun simdiSn(): Long = Math.floorDiv(saatMs(), 1000L)

    /** Ham taşıma (eşleştirme isteği de bunu kullanır). Ağ hatası IOException; büyük gövde [GovdeBuyuk]. */
    suspend fun gonder(adres: PcAdresi, metot: String, yol: String, istek: Protokol.Istek, zamanAsimiMs: Int): HamCevap =
        tasimaKilidi.withLock {
            withContext(Dispatchers.IO) { http.gonder(adres, metot, yol, istek.basliklar, istek.govde, zamanAsimiMs) }
        }

    /**
     * Tek mühürlü istek. Başarı: doğrulanmış 2xx cevap. [sikistirilmis]: 2xx gövdesi şifre çözüldükten sonra zlib
     * (`/v2/gecmis`); açılamazsa / 4 MiB'ı aşarsa GECERSIZ, veri kullanılmaz.
     *
     * [ayniTekrar] (idempotent olmayan yazma): cevap hiç gelmezse ya da doğrulanamazsa beklenip AYNI istek (aynı zaman,
     * nonce, mühür) bir kez daha gönderilir. PC isteği zaten işlediyse işlemi tekrarlamaz, saklanan cevabı yeniden
     * mühürler (§5 "Aynı isteğin tekrarı"); hiç almadıysa ilk kez işler. Bunu bilmeyen eski PC tekrarı şifresiz 401 ile
     * reddeder: o zaman ilk hata döner (sonuç bilinmiyor).
     */
    suspend fun istek(
        kok: ByteArray, adres: PcAdresi, metot: String, yol: String, duz: ByteArray?, adresBagli: Boolean,
        sikistirilmis: Boolean = false, zamanAsimiMs: Int = ISTEK_ZAMAN_ASIMI_MS, ayniTekrar: (suspend () -> Unit)? = null,
    ): AgSonucu<Cevap> {
        val hazir = Protokol.istekHazirla(kok, metot, yol, duz?.let { Protokol.dolgu(it) }, simdiSn(), rastgele)
        val istek = Protokol.Istek(hazir.basliklar + (Protokol.BASLIK_ADRES to "1"), hazir.govde)
        val ilk = gonderVeCoz(kok, adres, metot, yol, istek, adresBagli, sikistirilmis, zamanAsimiMs)
        if (ayniTekrar == null || ilk !is AgSonucu.Hata || ilk.tur !in CEVAP_KAYIP) return ilk
        ayniTekrar()
        val ikinci = gonderVeCoz(kok, adres, metot, yol, istek, adresBagli, sikistirilmis, zamanAsimiMs)
        // Doğrulanamayan (şifresiz) red ilk isteğin işlenip işlenmediğini söylemez: ilk hata ("sonuç bilinmiyor") kalır.
        val belirsiz = ikinci is AgSonucu.Hata &&
            (ikinci.tur == AgHatasi.YETKISIZ || ikinci.ayrinti?.startsWith(SIFRESIZ) == true)
        return if (belirsiz) ilk else ikinci
    }

    private suspend fun gonderVeCoz(
        kok: ByteArray, adres: PcAdresi, metot: String, yol: String, istek: Protokol.Istek, adresBagli: Boolean,
        sikistirilmis: Boolean, zamanAsimiMs: Int,
    ): AgSonucu<Cevap> {
        val ham = try {
            gonder(adres, metot, yol, istek, zamanAsimiMs)
        } catch (e: CancellationException) {
            throw e
        } catch (e: GovdeBuyuk) {
            // PC'ye ulaşıldı, cevap telefonun okuma sınırını aştı: "ulaşılamıyor" değil (yeniden keşif yapılmaz). Gövde
            // okunmadığı için doğrulanamaz: şifresiz sayılır (tek başına hiçbir kararı değiştirmez).
            return AgSonucu.Hata(AgHatasi.GECERSIZ, SIFRESIZ_BUYUK)
        } catch (e: IOException) {
            return AgSonucu.Hata(AgHatasi.ULASILAMIYOR, e.message)
        } catch (e: Exception) {
            return AgSonucu.Hata(AgHatasi.ULASILAMIYOR, e.javaClass.simpleName)
        }
        // Saat farkı: PC isteği anahtarla doğruladı ama zamanı ±60 sn dışında. Cevap mühürsüzdür, yalnız kullanıcıya
        // gerçek nedeni göstermek için kullanılır (tür YETKISIZ kalır; kimlik kararı değişmez).
        SaatFarki.coz(ham.durum, ham.govde, simdiSn())?.let { fark ->
            saatFarkiBildir(fark)
            return AgSonucu.Hata(AgHatasi.YETKISIZ, SaatFarki.ONEK + fark)
        }
        // 400/401/413/429 boş gövde: bilerek şifresiz; durum DEĞİŞTİRİLMEZ, yalnız beklenir / yeniden denenir.
        if (ham.govde.isEmpty() && ham.durum in SIFRESIZ_DURUMLAR) {
            return AgSonucu.Hata(
                when (ham.durum) { 401 -> AgHatasi.YETKISIZ; 429 -> AgHatasi.MESGUL; else -> AgHatasi.GECERSIZ },
                SIFRESIZ + ham.durum,
            )
        }
        val adresMetni = "${adres.ip}:${adres.port}"
        // Şifre çözme, açma (en çok 4 MiB) ve JSON ana iş parçacığında yapılmaz.
        val (duzCevap, bagli) = withContext(Dispatchers.Default) {
            val b = Protokol.cevapAc(kok, metot, yol, ham.durum, istek.nonce, ham.basliklar, ham.govde, simdiSn(), adresMetni)
            when {
                b != null -> b to true
                adresBagli -> null to false
                else -> Protokol.cevapAc(kok, metot, yol, ham.durum, istek.nonce, ham.basliklar, ham.govde, simdiSn()) to false
            }
        }
        if (duzCevap == null) return AgSonucu.Hata(AgHatasi.IMZA_GECERSIZ)
        val nesne = try {
            withContext(Dispatchers.Default) {
                when {
                    duzCevap.isEmpty() -> null
                    sikistirilmis && ham.durum in 200..299 -> Json.oku(String(Sikistirma.zlibAc(duzCevap), Charsets.UTF_8))
                    else -> Json.oku(String(duzCevap, Charsets.UTF_8))
                }
            }
        } catch (e: Sikistirma.Hata) {
            return AgSonucu.Hata(AgHatasi.GECERSIZ, "sıkıştırma: ${e.message}")
        } catch (e: Exception) {
            return AgSonucu.Hata(AgHatasi.GECERSIZ, "bozuk JSON")
        }
        saatFarkiBildir(null)                            // doğrulanmış cevap: saatler uyumlu
        // Zaman başlığı cevap AAD'sindedir (doğrulandı): PC saatine göre fark ölçülür.
        ham.basliklar[Protokol.BASLIK_ZAMAN]?.toLongOrNull()?.let { olculenFarkBildir(Protokol.saatFarki(simdiSn(), it)) }
        if (ham.durum in 200..299) return AgSonucu.Basarili(Cevap(ham.durum, nesne, bagli))
        val hata = (nesne as? Map<*, *>)?.get("hata") as? String
        return AgSonucu.Hata(
            when {
                ham.durum == 403 && hata == "onay_bekliyor" -> AgHatasi.ONAY_BEKLIYOR
                ham.durum == 503 && hata == "mesgul" -> AgHatasi.MESGUL
                else -> AgHatasi.GECERSIZ
            },
            hata ?: "http ${ham.durum}",
        )
    }

    companion object {
        /** Şifresiz (doğrulanamayan, gövdesiz) cevap ayrıntısının öneki: durum yalnız buna göre DEĞİŞTİRİLMEZ. */
        const val SIFRESIZ = "sifresiz http "
        /** Okuma sınırını aşan (doğrulanamayan) cevap: PC'nin mühürlü [Protokol.HATA_CEVAP_BUYUK] cevabıyla aynı anlam. */
        const val SIFRESIZ_BUYUK = SIFRESIZ + "buyuk"
        val SIFRESIZ_DURUMLAR = setOf(400, 401, 413, 429)
        /** İstek PC'ye ulaşıp işlenmiş, yalnız cevabı kaybolmuş olabilir. */
        private val CEVAP_KAYIP = setOf(AgHatasi.ULASILAMIYOR, AgHatasi.IMZA_GECERSIZ)
        const val ISTEK_ZAMAN_ASIMI_MS = 10_000
    }
}
