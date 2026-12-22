package com.opus.sayac.arkaplan

import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import com.opus.sayac.OpusUygulama
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.GunBlogu
import com.opus.sayac.veri.HizliEsitlemeKarari
import com.opus.sayac.veri.gunBloklari
import com.opus.sayac.veri.yakinHaftalar
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.concurrent.ConcurrentHashMap

/*
 * Hızlı eşitleme (sözleşme "2"): karar `veri/HizliEsitlemeKarari`. Yeni izin YOK, konum YOK, yeni ağ yolu YOK:
 * yalnız tek seferlik JobScheduler işi (`setMinimumLatency`, Wi-Fi taşıyıcısı şartı; periyodik işle aynı EsitlemeIsi
 * servisi, aynı `Esitleyici.tazele`). Pencere dışında iş kurulmaz, eski hız (≈15 dk periyodik iş) sürer.
 * K-TEL-8: şart "ölçülmeyen ağ" değil Wi-Fi taşıyıcısı (Wi-Fi "ölçülü" işaretlenince de çalışır; eşitleme zaten yalnız
 * Wi-Fi'da); PC'ye art arda [HizliEsitlemeKarari.ULASILAMADI_ESIGI] kez ulaşılamazsa hızlı iş kurulmaz (yabancı Wi-Fi,
 * PC kapalı: 90 sn'de bir istek + keşif yok), ağa dönüş ya da başarılı eşitleme sıfırlar.
 *
 * Çalışan iş aynı kimlikle yeniden kurulursa sistem onu durdurur; bu yüzden iki kimlik kullanılır: o an çalışan
 * işlerin kimliği hiç yeniden kurulmaz / iptal edilmez (K-TEL-11: çalışanlar küme; ikisi de çalışıyorsa dokunulmaz).
 */
object HizliEsitleme {
    internal const val KIMLIK_A = 4202
    internal const val KIMLIK_B = 4203
    /** Hızlı iş bu kadar yakın zamanda eşitleme olduysa ağa çıkmaz (uygulama açıkken 60 sn'lik döngü zaten döner). */
    internal const val YAKIN_ESITLEME_MS = 45_000L

    /** Şu an çalışan hızlı işlerin kimlikleri (EsitlemeIsi ekler / çıkarır). */
    internal val calisanlar: MutableSet<Int> = ConcurrentHashMap.newKeySet()

    /** Art arda PC'ye ulaşılamayan eşitleme sayısı (yalnız bellekte; süreç ölünce sıfırlanır). */
    @Volatile internal var ardisikUlasilamadi = 0

    fun hizliMi(kimlik: Int) = kimlik == KIMLIK_A || kimlik == KIMLIK_B

    /** Bugünün ve yarının planlı blokları (yalnız önbellekten; ağ yok). */
    private suspend fun bloklar(app: OpusUygulama, bugun: LocalDate): List<GunBlogu> {
        val h = yakinHaftalar(app.depo, bugun)
        return listOf(bugun, bugun.plusDays(1)).flatMap { t -> gunBloklari(h, t).orEmpty().map { GunBlogu(t, it) } }
    }

    /**
     * Sonraki hızlı eşitlemeyi kurar ya da (gerek yoksa / eşitleme kapalıysa) kaldırır. Her eşitlemeden sonra
     * (`Esitleyici.tazele`, [sonuc]: true başarılı, false PC'ye ulaşılamadı, null bilinmiyor), ağa dönüşte ve hızlı iş
     * eşitlemeyi atladığında çağrılır. Hata sızdırmaz.
     */
    suspend fun planla(baglam: Context, agDondu: Boolean = false, sonuc: Boolean? = null) {
        val ardisik = HizliEsitlemeKarari.ardisikUlasilamadi(ardisikUlasilamadi, sonuc, agDondu)
        ardisikUlasilamadi = ardisik
        val app = baglam.applicationContext as? OpusUygulama ?: return
        val js = app.getSystemService(JobScheduler::class.java) ?: return
        val acik = app.depo.esitlemeAcik.value && app.esitleme.baglanti.value !is BaglantiDurumu.Eslesmemis &&
            HizliEsitlemeKarari.hizliKalsinMi(ardisik, agDondu)
        val gecikme = if (!acik) null else runCatching {
            val simdi = OffsetDateTime.now()
            HizliEsitlemeKarari.gecikme(
                simdi.toLocalDateTime(), bloklar(app, simdi.toLocalDate()),
                HizliEsitlemeKarari.pcDersiSuruyor(app.depo.pcDurumOnbellegi(), simdi), agDondu,
            )
        }.getOrNull()
        val suren = calisanlar.toSet()
        // İkisi de çalışıyor: hiçbirine dokunma (biten iş tazele -> sonra ile yenisini kurar).
        val hedef = HizliEsitlemeKarari.hedefKimlik(suren, KIMLIK_A, KIMLIK_B) ?: return
        val diger = if (hedef == KIMLIK_A) KIMLIK_B else KIMLIK_A
        runCatching {
            if (diger !in suren) js.cancel(diger)
            if (gecikme == null) {
                js.cancel(hedef)
            } else {
                js.schedule(
                    JobInfo.Builder(hedef, ComponentName(app, EsitlemeIsi::class.java))
                        .setMinimumLatency(gecikme)
                        .setRequiredNetwork(wifiAgi())
                        .build(),
                )
            }
        }
    }

    /**
     * Wi-Fi taşıyıcısı + internet (ölçülü işaretli Wi-Fi de olur). Sistemin NETWORK_TYPE_* şartları gibi VPN'li ağı
     * dışlamaz (uygulamanın kendi engel VPN'i kendisini zaten hariç tutar). Periyodik iş de aynı şartı kullanır.
     */
    internal fun wifiAgi(): NetworkRequest = NetworkRequest.Builder()
        .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
        .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
        .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
        .build()
}

/**
 * Ağa dönüş dinleyicisi (süreç yaşadıkça; ACCESS_NETWORK_STATE zaten var). Varsayılan ağ Wi-Fi olunca (K-TEL-8:
 * "ölçülü" işaretli Wi-Fi de) ve öncesinde Wi-Fi yoksa [dondu] çağrılır (karar `HizliEsitlemeKarari.agDondu`).
 */
class AgDonusDinleyici(baglam: Context, private val dondu: () -> Unit) {
    private val cm = baglam.applicationContext.getSystemService(ConnectivityManager::class.java)
    @Volatile private var wifi: Boolean? = null

    private val geriCagri = object : ConnectivityManager.NetworkCallback() {
        override fun onCapabilitiesChanged(network: Network, yetenekler: NetworkCapabilities) {
            val yeni = yetenekler.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) &&
                yetenekler.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            val onceki = wifi
            wifi = yeni
            if (HizliEsitlemeKarari.agDondu(onceki, yeni)) runCatching { dondu() }
        }

        override fun onLost(network: Network) {
            wifi = false
        }
    }

    fun baslat() {
        val c = cm ?: return
        // Kayıt anında ağ yoksa "önceden yoktu" bilinir; varsa ilk bildirim yalnız durumu öğrenir.
        if (c.activeNetwork == null) wifi = false
        runCatching { c.registerDefaultNetworkCallback(geriCagri) }
    }
}
