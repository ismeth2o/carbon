package com.opus.sayac.engel

import android.app.Notification
import com.opus.sayac.veri.OrtakBildirim
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.net.VpnService
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.system.OsConstants
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.OffsetDateTime

/**
 * Yalnız DNS'i süzen yerel VPN. Tünele sanal DNS adresi ([SANAL_DNS]/32) ve bilinen genel DNS çözücülerinin IPv4 ve
 * IPv6 adresleri ([GenelCozuculer], B5 + tur 3 B9: sabit 8.8.8.8 / DoH / DoT kaçışı) yönlendirilir; diğer trafik
 * VPN'e girmez.
 * Uygulamanın kendisi VPN dışında tutulur (iletim soketleri döngüye girmez).
 *
 * Toparlanma: START_STICKY — süreç öldürülürse sistem servisi yeniden başlatır, hâl diskten okunur ve engel hâlâ
 * etkinse tünel yeniden kurulur, değilse servis kendini kapatır. İzin geri alınırsa (onRevoke: başka VPN açıldı ya da
 * kullanıcı kapattı) servis durur, durum satırı "VPN izni gerekli"/"Başka VPN açık" olur. Cihaz açılışı: [AcilisAlicisi].
 */
class OpusVpnServisi : VpnService() {
    private val ana = Handler(Looper.getMainLooper())
    private val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate +
        com.opus.sayac.ui.kapsamHataIsleyici { Log.w(ETIKET, "VPN kapsamında yakalanmamış hata: ${it.javaClass.simpleName}") })
    private var tunel: DnsTuneli? = null
    @Volatile private var anlik: EngelAnligi = EngelAnligi.KAPALI
    private var sonBitis: OffsetDateTime? = null
    private var izleniyor = false
    private var onPlanda = false
    private var bitiyor = false
    private val zamanlayici = Runnable { degerlendir() }

    override fun onCreate() {
        super.onCreate()
        EngelMerkezi.kur(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Uygulamadan, START_STICKY yeniden başlatmasından ya da sistemin "her zaman açık VPN"inden gelebilir:
        // hepsinde aynı davranış — hâle bak.
        bitiyor = false
        onPlanaGec(EngelMerkezi.hali.value.bitis(EngelMerkezi.simdi()))
        if (!izleniyor) {
            izleniyor = true
            kapsam.launch {
                combine(EngelMerkezi.hali, EngelMerkezi.ag, EngelMerkezi.saatOlayi) { h, a, s -> Triple(h, a, s) }
                    .collect { degerlendir() }
            }
        }
        degerlendir()
        return if (tunel != null) START_STICKY else START_NOT_STICKY
    }

    /** Hâle bakar: etkinse tüneli kurar/günceller, değilse servisi kapatır. Ana iş parçacığında çağrılır. */
    private fun degerlendir() {
        if (bitiyor) return
        ana.removeCallbacks(zamanlayici)
        val simdi = EngelMerkezi.simdi()
        val hali = EngelMerkezi.hali.value
        if (!hali.etkin(simdi)) {
            kapat()
            return
        }
        if (tunel == null && !ac()) {
            kapat()
            return
        }
        val sonraki = hali.sonrakiDegisim(simdi)
        anlik = EngelAnligi(
            AlanKumesi.kur(hali.alanlar(simdi)),
            sonraki?.let { EngelMerkezi.gecenSureye(it) } ?: Long.MAX_VALUE,
        )
        val bitis = hali.bitis(simdi)
        if (bitis != sonBitis) onPlanaGec(bitis)
        // Uyku sırasında Handler saati durur; uyanınca ilk DNS sorgusu da elapsedRealtime'a bakar (EngelAnligi).
        sonraki?.let { ana.postDelayed(zamanlayici, Duration.between(simdi, it).toMillis().coerceIn(1000, 3_600_000)) }
        EngelMerkezi.durumTazele()
    }

    private fun ac(): Boolean {
        if (prepare(this) != null) return false
        val pfd = try {
            Builder()
                .setSession("Carbon engel")
                .addAddress(TUN_ADRESI, 32)
                .addDnsServer(SANAL_DNS)
                .addRoute(SANAL_DNS, 32)
                .apply {
                    GenelCozuculer.ROTALAR.filter { (a, o) -> GenelCozuculer.rotaGecerliMi(a, o) }
                        .forEach { (adres, onek) -> addRoute(adres, onek) }
                }
                // Tur 3, B9: IPv6 genel çözücüler de tünele (ULA adres; yalnız bu /128.. rotalar, IPv6'nın geri kalanı
                // VPN'e girmez). Rota eklenemezse (eski çekirdek) IPv4 engeli yine kurulur.
                .apply {
                    try {
                        addAddress(TUN6_ADRESI, 128)
                        GenelCozuculer.ROTALAR6.filter { (a, o) -> GenelCozuculer.rota6GecerliMi(a, o) }
                            .forEach { (adres, onek) -> addRoute(adres, onek) }
                    } catch (e: IllegalArgumentException) {
                        Log.w(ETIKET, "IPv6 çözücü rotaları eklenemedi")
                    }
                }
                .setMtu(MTU)
                .setBlocking(false)
                .setMetered(false)                       // ölçülülük alttaki ağdan gelir
                // IPv6'nın varsayılan rotası VPN'de yok: izin verilmezse sistem VPN tablosuna "::/0 unreachable" koyar ve
                // uygulamaların IPv6 trafiği kesilirdi (öykünücüde görüldü). Yalnız genel çözücü rotaları tünele girer.
                .allowFamily(OsConstants.AF_INET6)
                .apply {
                    try { addDisallowedApplication(packageName) } catch (_: PackageManager.NameNotFoundException) {}
                }
                .establish()
        } catch (e: Exception) {
            Log.w(ETIKET, "VPN kurulamadı: ${e.javaClass.simpleName}")
            null
        } ?: return false
        tunel = try {
            DnsTuneli(
                pfd, this,
                anlik = { anlik },
                ustAg = { EngelMerkezi.ag.value },
                sureDoldu = { ana.post { degerlendir() } },
                bozuldu = { t -> ana.postDelayed({ tuneliYenile(t) }, TUNEL_YENILEME_MS) },
            ).also { it.baslat() }
        } catch (e: Exception) {
            Log.w(ETIKET, "DNS döngüsü başlatılamadı: ${e.javaClass.simpleName}")
            sessiz { pfd.close() }
            return false
        }
        EngelMerkezi.servisDurumu(true)
        return true
    }

    /** Kendiliğinden biten tünel bırakılır ve engel hâlâ etkinse yeniden kurulur (bu arada değiştirildiyse dokunulmaz). */
    private fun tuneliYenile(eski: DnsTuneli) {
        if (bitiyor || tunel !== eski) return
        eski.durdur()
        tunel = null
        EngelMerkezi.servisDurumu(false)
        degerlendir()
    }

    private fun onPlanaGec(bitis: OffsetDateTime?) {
        sonBitis = bitis
        // Ders sürerken görünen içerik dersinkidir (OrtakBildirim); servisin kendi içeriği ders bitince görünür.
        OrtakBildirim.engelYaz(EngelBildirimi.olustur(this, EngelMerkezi.duvaraCevir(bitis)))
        val b: Notification = OrtakBildirim.gosterilecek() ?: return
        if (!onPlanda) {
            val ilk = runCatching { onPlanaAl(b) }.exceptionOrNull()
            // Ş1 (tur 3): Android 14+'da systemExempted türü yalnız etkin bir VPN'e tanınabilir; tünel kurulmadan önceki
            // ilk deneme reddedildiyse tünel kurulup BİR kez daha denenir (engel hâlâ etkinse).
            val hata = if (ilk is RuntimeException && Build.VERSION.SDK_INT >= 34 && tunel == null &&
                EngelMerkezi.hali.value.etkin(EngelMerkezi.simdi()) && ac()) {
                runCatching { onPlanaAl(b) }.exceptionOrNull()
            } else ilk
            if (hata != null) {
                // Sistem ön plan servisini reddetti (ör. arka plandan yeniden başlatma kısıtı): süreç düşmesin,
                // aynı süreçteki Shorts/Reels engeli (erişilebilirlik servisi) çalışmayı sürdürsün. Uygulama öne
                // gelince VPN yeniden denenir.
                Log.w("OpusEngel", "VPN ön plana alınamadı: ${hata.javaClass.simpleName}")
                tunel?.durdur()
                tunel = null
                EngelMerkezi.servisDurumu(false)
                EngelMerkezi.servisBaslatilamadi()                 // bulgu 4: kullanıcıya gösterilir
                bitiyor = true
                stopSelf()
                return
            }
            onPlanda = true
        } else {
            OrtakBildirim.yayinla(this)
        }
    }

    private fun onPlanaAl(b: Notification) {
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(EngelBildirimi.KIMLIK, b, ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED)
        } else {
            startForeground(EngelBildirimi.KIMLIK, b)
        }
    }

    private fun kapat() {
        ana.removeCallbacks(zamanlayici)
        tunel?.durdur()
        tunel = null
        anlik = EngelAnligi.KAPALI
        EngelMerkezi.servisDurumu(false)
        OrtakBildirim.engelYaz(null)
        if (onPlanda) {
            // Ders bildirimi varsa bildirim kaldırılmaz, yalnız servisten ayrılır: REMOVE sistemde geç işlenip
            // hemen ardından yayınlanan ders bildirimini silebilir.
            stopForeground(if (OrtakBildirim.gosterilecek() != null) STOP_FOREGROUND_DETACH else STOP_FOREGROUND_REMOVE)
            onPlanda = false
        }
        // Ders hâlâ sürüyorsa (ör. VPN izni geri alındı) ders bildirimi sıradan bildirim olarak kalır.
        OrtakBildirim.yayinla(this)
        bitiyor = true
        stopSelf()
    }

    override fun onRevoke() {
        // Bulgu 5: engel etkinken VPN kesildi (kullanıcı kapattı ya da başka VPN açıldı): kayda geçer, PC'ye gider.
        EngelMerkezi.olayKaydet(com.opus.sayac.veri.EngelOlayiTuru.VPN_KESILDI)
        kapat()
        super.onRevoke()
    }

    override fun onDestroy() {
        kapsam.cancel()
        ana.removeCallbacks(zamanlayici)
        tunel?.durdur()
        tunel = null
        EngelMerkezi.servisDurumu(false)
        OrtakBildirim.engelYaz(null)
        super.onDestroy()
    }

    companion object {
        private const val ETIKET = "OpusEngel"
        /** Sürekli bozulan tünel sıkı döngüye girmesin. */
        private const val TUNEL_YENILEME_MS = 2_000L
        /** Tünel adresleri: yerel ağlarla çakışması az görülen özel aralık. */
        const val TUN_ADRESI = "10.111.222.1"
        const val SANAL_DNS = "10.111.222.2"
        /** Tur 3, B9: tünelin IPv6 adresi (ULA, fd00::/8; rastgele 40 bitlik küresel kimlik). */
        const val TUN6_ADRESI = "fd6f:7075:73a1::1"
        /** Büyük (EDNS) DNS cevapları parçalanmadan tünele yazılabilsin diye. */
        const val MTU = 4096
    }
}
