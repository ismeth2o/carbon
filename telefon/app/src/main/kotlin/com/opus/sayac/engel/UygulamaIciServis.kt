package com.opus.sayac.engel

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.os.SystemClock
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Toast
import com.opus.sayac.AnaEtkinlik
import com.opus.sayac.OpusUygulama
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.durtuEtiketi
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Uygulama içi engel: ders sürerken ya da engel açıkken YouTube Shorts, Instagram Reels gibi bölümler açılınca geri
 * çıkar (TikTok'ta Opus öne gelir). Yalnız [UygulamaIciKurallar.PAKETLER] uygulamalarının olaylarını alır
 * (`res/xml/uygulama_ici_engel.xml`); ekran içeriğini saklamaz, göndermez, yalnız görünüm kimliklerine bakar.
 * Tarayıcılarda yalnız adres çubuğunun metnine bakar (Shorts/Reels sayfası mı; [UygulamaIciKurallar.adresEngelli]).
 * Kullanıcı Ayarlar > Erişilebilirlik'ten açar (Engel sekmesindeki kart yol gösterir).
 *
 * Yalnız odaktaki pencereye değil ekrandaki bütün uygulama pencerelerine bakar: küçük pencere (resim içinde resim)
 * kapatılır, bölünmüş ekran / yüzen pencerede o pencereye odaklanıp geri gidilir. Ana ekran tuşu hiç kullanılmaz
 * (YouTube onu "küçült" sayıp Shorts'u küçük pencerede oynatmayı sürdürüyordu). Her eylemden sonra birkaç saniye
 * yeniden taranır; bekleme süresinde gelen olaylar atılmaz, süre bitince bir tarama ertelenir.
 */
class UygulamaIciServis : AccessibilityService() {
    /** Ertelenen taramalarda beklenmedik bir hata süreci (ve servisi) düşürmesin: yazılır, servis sürer. */
    private val kapsam = CoroutineScope(
        SupervisorJob() + Dispatchers.Main.immediate +
            CoroutineExceptionHandler { _, e -> Log.w("OpusEngel", "Uygulama içi engel: ${e.javaClass.simpleName}") },
    )

    /** Süren ders var mı (YerelDepo'dan; en çok [DERS_TAZELEME_MS]'de bir okunur). */
    @Volatile private var dersSuruyor = false
    private var dersOkunduMs = 0L
    private var sonVpnDenemeMs = -VPN_DENEME_MS

    private var sonBakisMs = 0L
    private var sonEylemMs = 0L
    private var sonKural: IcerikKurali? = null
    private var sonEylem: IcerikEylemi? = null
    private var sonUyariMs = 0L
    private var ertelenen: Job? = null
    private var takip: Job? = null

    private var vpnNobeti: Job? = null

    override fun onServiceConnected() {
        super.onServiceConnected()
        dersiTazele(zorla = true)
        // Zorla durdurmadan sonra VPN ve alarmlar gelmez; erişilebilirlik servisi yeniden bağlanınca engel sürüyorsa
        // VPN'i geri getirir ve engel boyunca dakikada bir yoklar (izlenen uygulama açılmasa da).
        vpnNobeti?.cancel()
        vpnNobeti = kapsam.launch {
            while (true) {
                runCatching {
                    if (EngelMerkezi.hali.value.etkin(EngelMerkezi.simdi())) vpnyiDene()
                }
                delay(VPN_DENEME_MS)
            }
        }
    }

    override fun onAccessibilityEvent(olay: AccessibilityEvent?) {
        olay ?: return
        val pencereOlayi = olay.eventType == AccessibilityEvent.TYPE_WINDOWS_CHANGED
        val paket = olay.packageName?.toString()
        if (!pencereOlayi && paket !in UygulamaIciKurallar.PAKETLER) return
        dersiTazele(zorla = olay.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED)
        denetle()
    }

    override fun onInterrupt() {}

    override fun onDestroy() {
        kapsam.cancel()
        super.onDestroy()
    }

    /** Ekranı tarar, engellenecek pencere varsa eylemi uygular. Çok sık çağrılırsa taramayı biraz sonraya erteler. */
    private fun denetle() {
        val simdi = SystemClock.elapsedRealtime()
        val eylemdenBeri = simdi - sonEylemMs
        if (eylemdenBeri < UygulamaIciKurallar.BEKLEME_MS) {
            ertele(UygulamaIciKurallar.BEKLEME_MS - eylemdenBeri + 50)
            return
        }
        if (simdi - sonBakisMs < BAKIS_ARASI_MS) {
            ertele(BAKIS_ARASI_MS - (simdi - sonBakisMs) + 10)
            return
        }
        sonBakisMs = simdi
        if (!aktif()) return

        val (pencere, kural) = tara() ?: return
        val eylem = UygulamaIciKurallar.eylemSec(kural, pencere.durum, sonKural, sonEylemMs, simdi, sonEylem)
        sonKural = kural
        sonEylem = eylem
        sonEylemMs = simdi
        uygula(eylem, pencere.kok)
        durtuyuKaydet(kural, simdi)
        if (simdi - sonUyariMs > UYARI_ARASI_MS) {
            sonUyariMs = simdi
            Toast.makeText(this, UygulamaIciKurallar.uyariMetni(kural.ad, saatliEngelYalniz()), Toast.LENGTH_SHORT).show()
        }
        takibiBaslat()
    }

    /** Bekleyen bir tarama yoksa [ms] sonra bir tarama kurar. */
    private fun ertele(ms: Long) {
        if (ertelenen?.isActive == true) return
        ertelenen = kapsam.launch {
            delay(ms.coerceAtLeast(10))
            denetle()
        }
    }

    /** Eylemden sonra birkaç saniye boyunca yeniden tarar: küçük pencereye kaçış ya da hızlı yeniden açma yakalanır. */
    private fun takibiBaslat() {
        takip?.cancel()
        takip = kapsam.launch {
            var onceki = 0L
            for (ms in UygulamaIciKurallar.TAKIP_MS) {
                delay(ms - onceki)
                onceki = ms
                denetle()
            }
        }
    }

    private class Bulunan(val kok: AccessibilityNodeInfo, val durum: PencereDurumu)

    /** Ekrandaki uygulama pencerelerinden engellenecek olanı bulur (pencere listesi alınamazsa odaktaki pencere). */
    private fun tara(): Pair<Bulunan, IcerikKurali>? {
        val adaylar = runCatching { windows }.getOrNull().orEmpty().mapNotNull { p ->
            val kok = runCatching { p.root }.getOrNull() ?: return@mapNotNull null
            Bulunan(kok, PencereDurumu(etkin = p.isActive || p.isFocused, pip = p.isInPictureInPictureMode))
        }.ifEmpty {
            listOfNotNull(rootInActiveWindow?.let { Bulunan(it, PencereDurumu(etkin = true, pip = false)) })
        }
        return UygulamaIciKurallar.pencereSec(
            adaylar,
            aktif = true,
            paketi = { it.kok.packageName?.toString() },
            durumu = { it.durum },
            eslesir = { b, kimlik ->
                runCatching {
                    b.kok.findAccessibilityNodeInfosByViewId(kimlik).any { b.durum.pip || it.isVisibleToUser }
                }.getOrDefault(false)
            },
            // Yalnız tarayıcının adres çubuğu için: metin bellekte karşılaştırılır, saklanmaz ve günlüğe yazılmaz.
            metinleri = { b, kimlik ->
                runCatching {
                    b.kok.findAccessibilityNodeInfosByViewId(kimlik)
                        .filter { b.durum.pip || it.isVisibleToUser }.mapNotNull { it.text?.toString() }
                }.getOrDefault(emptyList())
            },
        )
    }

    private fun uygula(eylem: IcerikEylemi, kok: AccessibilityNodeInfo) {
        when (eylem) {
            IcerikEylemi.GERI -> performGlobalAction(GLOBAL_ACTION_BACK)
            IcerikEylemi.OPUS_AC -> opusuAc()
            IcerikEylemi.PIP_KAPAT -> {
                // Sistem, küçük pencerenin kökünde "kapat" eylemini sunar; olmazsa Opus öne gelir.
                val kapandi = runCatching {
                    kok.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_DISMISS.id)
                }.getOrDefault(false)
                if (!kapandi) opusuAc()
            }
            IcerikEylemi.ODAKLA_GERI -> {
                runCatching { kok.performAction(AccessibilityNodeInfo.ACTION_FOCUS) }
                kapsam.launch {
                    delay(150)
                    performGlobalAction(GLOBAL_ACTION_BACK)
                }
            }
        }
    }

    /**
     * Aşama 3 (fikir 1): her yakalamada dürtü günlüğüne yazar (aynı uygulamanın 30 sn içindeki yakalamaları günlükte
     * tek dürtü olur) ve dürtü kartı için süreç içi sinyal verir ([DurtuSinyali]; Intent ekstrası kullanılmaz). Eylem
     * zaten uygulanmıştır: kayıt engeli geciktirmez. Dosya yazımı ana iş parçacığında yapılmaz; hata servisi düşürmez.
     */
    private fun durtuyuKaydet(kural: IcerikKurali, anMs: Long) {
        val gunluk = runCatching { (application as? OpusUygulama)?.durtuler }.getOrNull() ?: return
        runCatching {
            kapsam.launch(Dispatchers.IO) {
                runCatching { DurtuSinyali.bildir(gunluk.ekle(durtuEtiketi(kural.kaynakPaketi ?: kural.paket)), anMs) }
            }
        }
    }

    /**
     * Opus'u öne getirir. FLAG_ACTIVITY_NO_USER_ACTION: öndeki uygulama bunu "kullanıcı ayrıldı" saymaz, kendini
     * küçük pencereye almaz. Erişilebilirlik servisi bağlıyken arka plandan açmaya sistem izin verir; olmazsa geri.
     */
    private fun opusuAc() {
        val niyet = Intent(this, AnaEtkinlik::class.java).addFlags(
            Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_USER_ACTION or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT,
        )
        if (runCatching { startActivity(niyet) }.isFailure) performGlobalAction(GLOBAL_ACTION_BACK)
    }

    /**
     * Telefonda ders sürüyor ya da (elle / ders / PC kirası) engel etkin. Engel kararı EngelMerkezi'nin hâlinden
     * okunur (güvenli saatle): durum satırı VPN izni yok / Özel DNS / başka VPN gösterse de engel sürer.
     */
    private fun aktif(): Boolean {
        val kartAcik = ((application as? OpusUygulama)?.engel?.durum?.value as? EngelDurumu.Hazir)?.acik == true
        val etkin = runCatching { EngelMerkezi.hali.value.etkin(EngelMerkezi.simdi()) }.getOrDefault(false)
        if (etkin) vpnyiDene()
        return UygulamaIciKurallar.aktifMi(dersSuruyor, etkin, kartAcik)
    }

    /** Engel yalnız saatli engel yüzünden mi açık (ders yok)? Uyarı metni için. */
    private fun saatliEngelYalniz(): Boolean = !dersSuruyor && runCatching {
        val h = EngelMerkezi.hali.value
        val simdi = EngelMerkezi.simdi()
        h.takvimSuruyor(simdi) && !h.dersSuruyor(simdi)
    }.getOrDefault(false)

    /**
     * Engel etkin (ör. saatli engel penceresi alarmdan önce başladı) ama VPN çalışmıyorsa servisi başlatmayı dener
     * (en çok [VPN_DENEME_MS]'de bir). Sistemin bağladığı erişilebilirlik servisinden başlatmak arka plan kısıtına
     * takılırsa EngelMerkezi hatayı yutar; uygulama öne gelince yeniden denenir.
     */
    private fun vpnyiDene() {
        if (EngelMerkezi.servisCalisiyor.value) return
        val simdi = SystemClock.elapsedRealtime()
        if (simdi - sonVpnDenemeMs < VPN_DENEME_MS) return
        sonVpnDenemeMs = simdi
        runCatching { EngelMerkezi.servisiEsitle() }
    }

    private fun dersiTazele(zorla: Boolean) {
        val simdi = SystemClock.elapsedRealtime()
        if (!zorla && simdi - dersOkunduMs < DERS_TAZELEME_MS) return
        dersOkunduMs = simdi
        val depo = (application as? OpusUygulama)?.depo ?: return
        kapsam.launch { dersSuruyor = runCatching { depo.surenOturum() != null }.getOrDefault(false) }
    }

    companion object {
        private const val DERS_TAZELEME_MS = 5_000L
        private const val BAKIS_ARASI_MS = 250L
        private const val UYARI_ARASI_MS = 3_000L
        private const val VPN_DENEME_MS = 60_000L
    }
}
