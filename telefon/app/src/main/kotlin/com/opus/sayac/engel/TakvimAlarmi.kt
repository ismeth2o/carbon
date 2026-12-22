package com.opus.sayac.engel

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import java.time.Instant
import java.time.OffsetDateTime

/**
 * Saatli engel: pencere başı / sonu ve ertelenen değişiklik anında kararın yeniden verilmesi için alarm. Kesin alarm
 * izni varsa (SCHEDULE_EXACT_ALARM; bulgu 4) ana alarm kesin ve Doze'da da çalışır (`setExactAndAllowWhileIdle`):
 * Android 12+ arka plandan ön plan servisi başlatmayı kısıtlar, kesin alarm anında uygulama bu kısıttan kısa süre
 * muaftır (VPN pencere başında açılabilsin). İzin yoksa pencereli alarm (`setWindow`, 1 dk). Her durumda Doze'da da
 * çalışan yedeği (`setAndAllowWhileIdle`, kesin değil) kurulur. Plan saf: [AlarmKurali]. Zaman açılıştan geçen süreyle
 * (ELAPSED_REALTIME) kurulur: telefon saatini değiştirmek alarmı kaydırmaz. Sınır anı güvenli saatle hesaplanır.
 *
 * [kur] EngelMerkezi.servisiEsitle'den çağrılır (uygulama açılışı, eşitleme, açılış alıcısı, bu alarmın kendisi):
 * cihaz yeniden başlayınca da AcilisAlicisi üzerinden yeniden kurulur. Pencere içindeyken VPN servisi kendi
 * zamanlayıcısıyla da (sonrakiDegisim) pencere sonunda durur.
 */
internal object TakvimAlarmi {
    private const val ETIKET = "OpusEngel"
    const val EYLEM = "com.opus.sayac.engel.TAKVIM_SINIRI"
    private const val PAY_MS = 1_000L

    private fun niyet(b: Context, istek: Int): PendingIntent = PendingIntent.getBroadcast(
        b, istek, Intent(b, TakvimAlicisi::class.java).setAction(EYLEM),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    fun kur(b: Context) {
        try {
            val am = b.getSystemService(AlarmManager::class.java) ?: return
            val simdi = EngelMerkezi.simdi()
            val sinir = EngelMerkezi.hali.value.takvimSiniri(simdi)          // karar ya da kendi saatin erken sınırı
            if (sinir == null) {
                am.cancel(niyet(b, AlarmKurali.ISTEK_ANA)); am.cancel(niyet(b, AlarmKurali.ISTEK_YEDEK))
                return
            }
            val tetik = EngelMerkezi.gecenSureye(OffsetDateTime.ofInstant(Instant.ofEpochSecond(sinir), simdi.offset)) + PAY_MS
            val kesin = runCatching { am.canScheduleExactAlarms() }.getOrDefault(false)
            for (p in AlarmKurali.plan(tetik, kesin)) {
                val n = niyet(b, p.istek)
                when (p.tur) {
                    AlarmTuru.KESIN -> try {
                        if (am.canScheduleExactAlarms()) {
                            am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, p.tetikMs, n)
                        } else {
                            am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, p.tetikMs, AlarmKurali.PENCERE_MS, n)
                        }
                    } catch (e: SecurityException) {
                        // İzin denetimle çağrı arasında geri alındı: pencereli alarma düşülür.
                        am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, p.tetikMs, AlarmKurali.PENCERE_MS, n)
                    }
                    AlarmTuru.PENCERELI -> am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, p.tetikMs, AlarmKurali.PENCERE_MS, n)
                    AlarmTuru.YEDEK -> am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, p.tetikMs, n)
                }
            }
        } catch (e: RuntimeException) {
            Log.w(ETIKET, "Saatli engel alarmı kurulamadı: ${e.javaClass.simpleName}")
        }
    }
}

/** Saatli engel sınırı geldi: hâl güvenli saatle yeniden değerlendirilir, gerekirse VPN başlar, sonraki alarm kurulur. */
class TakvimAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != TakvimAlarmi.EYLEM) return
        EngelMerkezi.kur(context)
        EngelMerkezi.guncelle { it }
        EngelMerkezi.servisiEsitle()
    }
}
