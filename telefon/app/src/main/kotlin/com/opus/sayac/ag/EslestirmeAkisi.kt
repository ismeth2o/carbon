package com.opus.sayac.ag

import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.withContext

/**
 * Eşleştirme akışı ve kesinleşme (docs/sozlesme-esitleme.md §3-4): kodla doğrulanan iki adımlı istek ([Eslestirici]),
 * PC'de "Onayla" beklenirken aday anahtarla onay yoklaması, K_kok'un kasaya yazılması ve teyit.
 *
 * K_kok, onay yoklamasının (YOL_ESLESME_YOKLAMA) mühürlü İLK 2xx cevabı gelince kasaya yazılır; PC o cevaptan ÖNCE
 * kesinleştirir ama eski eşleşmeyi de saklar ve (sınırlı süre) kabul etmeyi sürdürür. Kasaya yazınca telefon yoklama DIŞI
 * bir istek yapar (teyit): PC bunu görünce eski anahtarı bırakır. Teyit gidene dek kayıtta [EsKaydi.teyitGerek]
 * kalıcı olarak durur; teyit hemen birkaç kez denenir, gitmezse [WifiEsitleme] her eşitlemede ilk iş olarak yeniden
 * gönderir (tur 3 B1: teyit ağda düşürülse bile yeni telefon onu ısrarla tamamlar). 2xx yolda kaybolur, kullanıcı
 * Vazgeç'e basar, süreç ölür ya da kasa yazılamazsa telefon kasadaki eski anahtarla devam eder; PC onu kabul eder ve
 * kullanıcıya sorar. Gönderilmiş yoklamanın 2xx'i akış iptal edilse bile yazılır (PC o anda kesinleştirmiştir).
 */
internal class EslestirmeAkisi(
    private val tasima: MuhurluTasima,
    private val eslestirici: Eslestirici,
    private val kayitlar: EslesmeKaydiOnbellegi,
    private val saatMs: () -> Long,
    private val bekle: suspend (Long) -> Unit,
    private val onayYoklamaMs: Long,
    private val onaySuresiMs: Long,
    private val redEsigi: Int,
    /** Anahtar kasaya yazıldı: bağlantı durumu, önbellekler (çağıran [WifiEsitleme]). */
    private val eslesmeYazildi: suspend (EsKaydi, PcDurumu?) -> Unit,
) {
    private val adayKilidi = Any()
    private var eslesmeSuruyor = false
    private var sonEslesmeYazildi = false             // son akış anahtarı kasaya yazdı (onaylandiMi true döner)
    @Volatile private var adayIptal = false

    fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> = flow {
        if (!YerelAg.gecerliAdres(adres)) {
            emit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ULASILAMIYOR)); return@flow
        }
        val kodAnahtari = KriptoV2.kodAnahtari(kod)
        if (kodAnahtari == null) {
            emit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.KOD_GECERSIZ)); return@flow
        }
        synchronized(adayKilidi) {
            eslesmeSuruyor = true
            sonEslesmeYazildi = false
        }
        adayIptal = false
        // Kod isteği hata verir ya da iptal edilirse "eşleşme sürüyor" bayrağı açık kalmaz (onaylandiMi yanlış true dönmez).
        fun istekBitti() = synchronized(adayKilidi) { eslesmeSuruyor = false }
        val sonuc = try {
            emit(EslestirmeAdimi.Gonderiliyor)
            eslestirici.istek(adres, kodAnahtari, KriptoV2.cihazAdiTemizle(cihazAdi))
        } catch (e: Throwable) {
            istekBitti(); throw e
        } finally {
            kodAnahtari.fill(0)
        }
        val turetim = when (sonuc) {
            is Eslestirici.Sonuc.Hata -> { istekBitti(); emit(EslestirmeAdimi.Basarisiz(sonuc.neden)); return@flow }
            is Eslestirici.Sonuc.Tamam -> sonuc.turetim
        }
        emit(EslestirmeAdimi.DogrulamaKodu(KriptoV2.kodGoster(turetim.dogrulamaKodu)))
        emit(EslestirmeAdimi.OnayBekleniyor)
        // PC'de "Onayla" beklenir: aday anahtarla mühürlü onay yoklaması, onaya dek 403 onay_bekliyor. Bu PC iki adımlı
        // eşleştirmeyi bildiğine göre cevap adresini de bağlar: bağsız cevap kabul edilmez.
        val kok = turetim.kok
        var teslim = false                                  // kok kasaya yazıldı mı
        try {
            var gecen = 0L
            val sifresiz = SifresizRedSayaci(redEsigi)
            while (gecen <= onaySuresiMs) {
                if (adayIptal) { emit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IPTAL)); return@flow }
                // Gönderilen yoklama iptal edilemez: PC 2xx verdiyse eşleşmeyi KESİNLEŞTİRMİŞTİR; cevap atılırsa telefon
                // eski anahtarla devam eder (PC onu da kabul eder ama yeni eşleşme boşa gider). İptal yoklamalar ARASINDA
                // (bekle) ve yeni yoklamadan önce işler.
                val r = withContext(NonCancellable) {
                    tasima.istek(kok, adres, "GET", Protokol.YOL_ESLESME_YOKLAMA, null, true, false,
                        MuhurluTasima.ISTEK_ZAMAN_ASIMI_MS)
                }
                when (r) {
                    is AgSonucu.Basarili -> {
                        val durum = try { Protokol.pcDurumuCoz(r.deger.nesne) } catch (e: Exception) { null }
                        val k = EsKaydi(kok, adres, durum?.pcAdi, saatMs(), adresBagli = r.deger.bagli, teyitGerek = true)
                        teslim = true
                        eslestirici.birak()
                        // PC onayladı ve kesinleştirdi: kullanıcı bu arada Vazgeç'e bassa da anahtar yazılır.
                        if (!withContext(NonCancellable) { kaydet(k, durum) }) {
                            emit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.REDDEDILDI)); return@flow
                        }
                        withContext(NonCancellable) { teyitEt(k, TEYIT_DENEME) }
                        emit(EslestirmeAdimi.Tamam(esPcAdi(k))); return@flow
                    }
                    is AgSonucu.Hata -> when (val karar = sifresiz.isle(r)) {
                        null -> Unit
                        else -> { emit(EslestirmeAdimi.Basarisiz(karar)); return@flow }
                    }
                }
                bekle(onayYoklamaMs)
                gecen += onayYoklamaMs
            }
            eslestirici.birak()                             // kodun ömrü de doldu
            emit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ZAMAN_ASIMI))
        } finally {
            if (!teslim) kok.fill(0)                        // başarısız / iptal edilen eşleşmenin anahtarı bırakılır
            synchronized(adayKilidi) { eslesmeSuruyor = false }
        }
    }.flowOn(Dispatchers.IO)

    /**
     * Teyit: yeni anahtarla yoklama DIŞI `GET /v2/durum` (PC bunu görünce eski eşleşmeyi bırakır). En çok [deneme] kez
     * (aralarda kısa bekleme); doğrulanmış cevap gelince kayıttaki [EsKaydi.teyitGerek] kalıcı olarak silinir. Dönüş:
     * teyit PC'ye ulaştı mı. Gitmezse bayrak kalır ve sonraki eşitleme yeniden dener.
     */
    suspend fun teyitEt(k: EsKaydi, deneme: Int = 1): Boolean {
        repeat(deneme.coerceAtLeast(1)) { i ->
            if (i > 0) bekle(WifiEsitleme.TEKRAR_BEKLEME_MS)
            val r = try {
                tasima.istek(k.kok, k.adres, "GET", Protokol.YOL_DURUM, null, k.adresBagli, false,
                    WifiEsitleme.ADAY_ZAMAN_ASIMI_MS)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                null
            }
            if (r is AgSonucu.Basarili) {
                teyitGitti(k)
                return true
            }
        }
        return false
    }

    /** Yeni anahtarla doğrulanmış bir cevap alındı (teyit PC'ye ulaştı): kalıcı bayrak silinir. */
    suspend fun teyitGitti(k: EsKaydi) {
        val guncel = kayitlar.oku() ?: return
        if (!guncel.teyitGerek || !guncel.kok.contentEquals(k.kok)) return
        kayitlar.yazYaDaBellekte(guncel.ile(teyitGerek = false))
    }

    /**
     * Kullanıcı doğrulama kodunu bilgisayara yazdığını onayladı ("Tamam"). Anahtar artık bu onayı BEKLEMEZ: PC
     * onaylayınca akış kendisi yazar. Dönüş: bu eşleşme sürüyor ya da anahtar yazıldı (true); sürmekte olan
     * eşleşme yoksa / vazgeçildiyse false.
     */
    fun onaylandiMi(): Boolean = synchronized(adayKilidi) { sonEslesmeYazildi || (eslesmeSuruyor && !adayIptal) }

    /**
     * Kullanıcı vazgeçti: sürmekte olan eşleşme bir sonraki yoklamadan önce durur (akış Basarisiz(IPTAL) yayar).
     * Kasadaki önceki eşleşmeye dokunulmaz; PC (onayladıysa) yeni anahtar hiç kullanılmadığı için ~90 sn sonra önceki
     * eşleşmeye döner. PC onayı zaten alınıp anahtar yazıldıysa geri alınmaz (iki taraf da yeni anahtarda).
     */
    fun iptal() {
        adayIptal = true
    }

    /** PC'nin kesinleştirdiği eşleşmeyi kasaya yazar. Yazılamazsa false (anahtar sıfırlanır). */
    private suspend fun kaydet(k: EsKaydi, durum: PcDurumu?): Boolean {
        try {
            kayitlar.yaz(k)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            k.kok.fill(0)
            return false
        }
        synchronized(adayKilidi) { sonEslesmeYazildi = true }
        eslesmeYazildi(k, durum)
        return true
    }

    companion object {
        /** Eşleşme biter bitmez teyidin en çok deneme sayısı (sonra her eşitlemede yeniden). */
        const val TEYIT_DENEME = 3
    }
}
