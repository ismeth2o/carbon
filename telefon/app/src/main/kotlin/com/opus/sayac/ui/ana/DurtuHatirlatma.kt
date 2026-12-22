package com.opus.sayac.ui.ana

import com.opus.sayac.ui.kapsamHataIsleyici
import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import com.opus.sayac.AnaEtkinlik
import com.opus.sayac.OpusUygulama
import com.opus.sayac.R
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/*
 * Aşama 3 (fikir 1): dürtü kartında "10 dk sonra tekrar sor" seçilince tek seferlik nazik bildirim. Planlı saat
 * hatırlatmasının deseni (ui/bildirim/PlanliHatirlatma.kt): YENİ İZİN YOK, tam zamanlı alarm yok; `setWindow`
 * (tekdüze saat, 2 dk pencere) + Doze yedeği `setAndAllowWhileIdle` aynı dışa kapalı alıcıya. Hedef an
 * `opus_durtu` tercihinde; ilk gelen alarm gösterir ve siler, ikincisi bir şey göstermez. Ders o arada başladıysa
 * gösterilmez. Tekdüze saat kullanıldığından telefon saati değişse de 10 dk sürer; cihaz yeniden açılırsa hatırlatma
 * düşer (alarm ve tekdüze saat sıfırlanır; engel bundan etkilenmez).
 */
internal object DurtuHatirlatma {
    const val EYLEM = "com.opus.sayac.DURTU.HATIRLAT"
    private const val KANAL = "durtu"
    /** OrtakBildirim (1), planlı saat (2) ile çakışmaz. */
    private const val KIMLIK = 7101
    private const val ISTEK_PENCERE = 7111
    private const val ISTEK_YEDEK = 7112
    private const val ISTEK_AC = 7113
    private const val TERCIH = "opus_durtu"
    private const val BEKLEYEN = "bekleyen_ms"
    private const val PENCERE_MS = 2 * 60_000L

    private fun niyet(b: Context, istek: Int): PendingIntent = PendingIntent.getBroadcast(
        b, istek, Intent(b, DurtuHatirlatmaAlicisi::class.java).setAction(EYLEM),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** [DurtuKartKurali.ERTELE_MS] sonra tek bildirim kurar (öncekinin yerine geçer). */
    fun kur(b: Context) {
        val uyg = b.applicationContext
        val am = uyg.getSystemService(AlarmManager::class.java) ?: return
        val hedef = SystemClock.elapsedRealtime() + DurtuKartKurali.ERTELE_MS
        uyg.getSharedPreferences(TERCIH, Context.MODE_PRIVATE).edit().putLong(BEKLEYEN, hedef).apply()
        am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, hedef, PENCERE_MS, niyet(uyg, ISTEK_PENCERE))
        am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, hedef + 60_000L, niyet(uyg, ISTEK_YEDEK))
    }

    /** Alarm geldi: bekleyen varsa siler; ders sürmüyorsa ve zamanı geldiyse gösterir. */
    suspend fun alarmGeldi(app: OpusUygulama) {
        val t = app.getSharedPreferences(TERCIH, Context.MODE_PRIVATE)
        val simdi = SystemClock.elapsedRealtime()
        // Oku + sil tek adımda: pencere ve yedek alarm aynı anda gelirse yalnız biri gösterir.
        val bekleyen = synchronized(this) {
            val b = t.getLong(BEKLEYEN, -1L).takeIf { it > 0L } ?: return
            // Erken gelen alarm (olmamalı) bekleyeni silmez: yedek alarm sonra gösterir.
            if (simdi < b - 60_000L) return
            t.edit().remove(BEKLEYEN).apply()
            b
        }
        val dersSuruyor = runCatching { app.depo.surenOturum() != null }.getOrDefault(false)
        if (DurtuKartKurali.hatirlatmaGosterilsin(bekleyen, simdi, dersSuruyor)) goster(app)
    }

    private fun goster(b: Context) {
        val nm = b.getSystemService(NotificationManager::class.java) ?: return
        if (nm.getNotificationChannel(KANAL) == null) {
            nm.createNotificationChannel(
                NotificationChannel(KANAL, "Dürtü hatırlatması", NotificationManager.IMPORTANCE_DEFAULT).apply {
                    description = "Dürtü kartında \"10 dk sonra tekrar sor\" dediğinde bir kez hatırlatır."
                    setShowBadge(false)
                },
            )
        }
        val ac = PendingIntent.getActivity(
            b, ISTEK_AC, Intent(b, AnaEtkinlik::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val n = Notification.Builder(b, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle("Carbon")
            .setContentText(DurtuKartKurali.HATIRLATMA_METNI)
            .setCategory(Notification.CATEGORY_REMINDER)
            .setAutoCancel(true)
            .setShowWhen(false)
            .setTimeoutAfter(30 * 60_000L)
            .setContentIntent(ac)
            .build()
        runCatching { nm.notify(KIMLIK, n) }
    }
}

/** "10 dk sonra tekrar sor" alarmı. Dışa kapalı (exported=false, intent-filter yok): yalnız uygulamanın kendi niyeti. */
class DurtuHatirlatmaAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != DurtuHatirlatma.EYLEM) return
        val app = context.applicationContext as? OpusUygulama ?: return
        val bekle = goAsync()
        CoroutineScope(Dispatchers.Default + kapsamHataIsleyici {}).launch {
            try {
                withTimeoutOrNull(8_000) { DurtuHatirlatma.alarmGeldi(app) }
            } catch (_: Exception) {
            } finally {
                bekle.finish()
            }
        }
    }
}
