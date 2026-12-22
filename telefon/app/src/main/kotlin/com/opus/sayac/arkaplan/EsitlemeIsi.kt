package com.opus.sayac.arkaplan

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.net.NetworkCapabilities
import android.os.PersistableBundle
import com.opus.sayac.OpusUygulama
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.gunlukle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Duration
import java.util.concurrent.ConcurrentHashMap
import java.time.OffsetDateTime

/**
 * Uygulama kapalıyken arka plan eşitlemesi (Aşama 2). Sistemin iş zamanlayıcısı (JobScheduler; ek kütüphane yok)
 * yaklaşık 15 dakikada bir, Wi-Fi varken (ölçülü işaretli olsa da) çalıştırır: biten oturumlar PC'ye gider, PC durumu
 * ve engel listesi tazelenir. Tek eşitleme girişi yine `Esitleyici.tazele` (eşitleme kapalıysa / eşleşme yoksa hiçbir
 * şey yapmaz). Uygulama açıkken düzenli döngü zaten çalışır; aynı kilit kullanıldığı için çakışmaz.
 * Aynı servis hızlı eşitlemenin tek seferlik işlerini de (HizliEsitleme, kimlik 4202/4203) çalıştırır.
 */
class EsitlemeIsi : JobService() {
    /** İş kimliğine göre süren eşitleme (periyodik ve hızlı iş aynı servis örneğinde aynı anda sürebilir). */
    private val isler = ConcurrentHashMap<Int, Job>()

    override fun onStartJob(p: JobParameters): Boolean {
        val app = application as? OpusUygulama ?: return false
        // Eşitleme kapalı ya da eşleşme yoksa ui kapsamı hiç kurulmaz (boşuna iş yok).
        if (!app.depo.esitlemeAcik.value || app.esitleme.baglanti.value is BaglantiDurumu.Eslesmemis) return false
        val hizli = HizliEsitleme.hizliMi(p.jobId)
        if (hizli) HizliEsitleme.calisanlar.add(p.jobId)
        val k = UiKapsami.gercek(app)
        isler[p.jobId] = k.kapsam.launch {
            try {
                // Hızlı iş (sözleşme "2"): az önce eşitlendiyse (uygulama açıkken 60 sn'lik döngü) ağa çıkmaz,
                // yalnız sonrakini kurar. tazele() bitince sonrakini Esitleyici kendisi kurar.
                val son = if (hizli) runCatching { app.depo.sonEsitleme.first() }.getOrNull() else null
                val yakin = son != null && Duration.between(son, OffsetDateTime.now()).toMillis() in 0..HizliEsitleme.YAKIN_ESITLEME_MS
                if (yakin) HizliEsitleme.planla(app)
                else withTimeoutOrNull(ZAMAN_ASIMI_MS) { k.esitleyici.tazele() }
            } catch (e: CancellationException) {
                throw e      // onStopJob: sistem işi durdurdu, jobFinished çağrılmaz
            } catch (_: Exception) {
            } finally {
                if (hizli) HizliEsitleme.calisanlar.remove(p.jobId)
            }
            // Başarısızsa (PC kapalı, başka ağ) yeniden deneme istenmez: sonraki dönem zaten gelir.
            isler.remove(p.jobId)
            jobFinished(p, false)
        }
        return true
    }

    override fun onStopJob(p: JobParameters): Boolean {
        isler.remove(p.jobId)?.cancel()
        HizliEsitleme.calisanlar.remove(p.jobId)
        // Hızlı iş yeniden denenmez (sonraki eşitleme ya da ağa dönüş yenisini kurar).
        return !HizliEsitleme.hizliMi(p.jobId)
    }

    companion object {
        private const val KIMLIK = 4201
        private const val DONEM_MS = 15 * 60 * 1000L
        private const val ESNEKLIK_MS = 5 * 60 * 1000L
        private const val ZAMAN_ASIMI_MS = 60_000L

        /**
         * Kurulumun sürümü: dönem, esneklik ya da ağ şartı değişince bir artırılır; kurulu telefondaki eski iş bir
         * sonraki açılışta yenisiyle değiştirilir ([PeriyodikIsKarari]).
         * 2: ağ şartı hızlı işle aynı (Wi-Fi taşıyıcısı; ölçülü işaretli Wi-Fi de olur). Eskiden ölçülmeyen ağ
         * istendiğinden Wi-Fi ölçülü işaretliyse periyodik eşitleme hiç koşmuyordu.
         */
        const val KURULUM_SURUMU = 2
        private const val SURUM_ANAHTARI = "kurulum_surumu"

        /**
         * Uygulama her açıldığında çağrılır; aynı sürümle kuruluysa dokunmaz (dönem sayacı sıfırlanmasın). Cihaz
         * yeniden başlayınca da sürer (persisted).
         */
        fun kur(baglam: Context) {
            val js = baglam.getSystemService(JobScheduler::class.java) ?: return
            val mevcut = runCatching { js.getPendingJob(KIMLIK) }.gunlukle("esitlemeIsi.oku").getOrNull()
            val kurulu = mevcut?.let {
                PeriyodikIsKarari.Kurulu(
                    surum = it.extras.getInt(SURUM_ANAHTARI, -1).takeIf { s -> s >= 0 },
                    donemMs = it.intervalMillis,
                    wifiTasiyici = it.requiredNetwork?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true,
                )
            }
            if (!PeriyodikIsKarari.yenidenKurulmali(kurulu, KURULUM_SURUMU, DONEM_MS)) return
            val ekler = PersistableBundle().apply { putInt(SURUM_ANAHTARI, KURULUM_SURUMU) }
            val bilgi = JobInfo.Builder(KIMLIK, ComponentName(baglam, EsitlemeIsi::class.java))
                .setPeriodic(DONEM_MS, ESNEKLIK_MS)
                .setRequiredNetwork(HizliEsitleme.wifiAgi())
                .setPersisted(true)
                .setExtras(ekler)
                .build()
            runCatching { js.schedule(bilgi) }.gunlukle("esitlemeIsi.kur")
        }
    }
}
