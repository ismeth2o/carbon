package com.opus.sayac.ui.bildirim

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import com.opus.sayac.OpusUygulama
import com.opus.sayac.ui.UiKapsami
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Tur 3, B4/B12/B13: sayacın kendiliğinden yenilenme alarmı ([SayacTazeleme]) ve kalıcı ders bildirimi kaydırılıp
 * silinince yeniden yayınlama. Dışa kapalı, intent-filter yok: yalnız uygulamanın kendi açık, değişmez PendingIntent'i
 * ulaşır. Süreç ölmüş ya da dondurulmuşsa alarm onu uyandırır: mola süresi dolduysa sayaç duraklar, bildirim ve widget
 * yeniden çizilir (gün dönümü, hedef aşıldı).
 */
class SayacTazelemeAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val eylem = intent.action
        if (eylem != EYLEM_TAZELE && eylem != EYLEM_SILINDI) return
        val app = context.applicationContext as? OpusUygulama ?: return
        val k = UiKapsami.gercek(app)
        val bekle = goAsync()
        k.kapsam.launch {
            try {
                withTimeoutOrNull(8_000) {
                    k.ana.geriYukleme.join()
                    if (eylem == EYLEM_TAZELE) {
                        k.ana.kararBekliyorsaCoz(zorla = false)
                        k.ana.molaDenetle()
                        k.yansitici?.tazele()
                    } else {
                        // B13: Android 14+'da ön plan servisine bağlı olmayan "ongoing" bildirim kaydırılabilir; ders
                        // sürüyorsa hemen yeniden yayınlanır (sürmüyorsa ciz bildirimi zaten kaldırır).
                        k.yansitici?.yenidenCiz()
                    }
                }
            } finally {
                bekle.finish()
            }
        }
    }

    companion object {
        const val EYLEM_TAZELE = "com.opus.sayac.SAYAC_TAZELE"
        const val EYLEM_SILINDI = "com.opus.sayac.SAYAC_BILDIRIMI_SILINDI"
        private const val ISTEK_TAZELE = 7_700
        private const val ISTEK_SILINDI = 7_701

        private fun niyet(b: Context, eylem: String, istek: Int): PendingIntent = PendingIntent.getBroadcast(
            b, istek, Intent(b, SayacTazelemeAlicisi::class.java).setAction(eylem),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        /** Kalıcı ders bildiriminin `deleteIntent`'i (B13). */
        fun silinmeNiyeti(b: Context): PendingIntent = niyet(b, EYLEM_SILINDI, ISTEK_SILINDI)

        /**
         * Tek tazeleme alarmını [p]'ye göre kurar (öncekinin yerine); null: iptal. Kesin plan (mola bitişi) izin
         * varsa kesin ve Doze'da da, yoksa uykuda izinli; pencereli plan uyandırmayan ELAPSED_REALTIME (cihaz zaten
         * uyanınca teslim edilir: widget ancak ekran açıkken görülür).
         */
        fun kur(b: Context, p: TazelemePlani?) {
            val am = b.getSystemService(AlarmManager::class.java) ?: return
            val n = niyet(b, EYLEM_TAZELE, ISTEK_TAZELE)
            if (p == null) { am.cancel(n); return }
            val an = SystemClock.elapsedRealtime() + p.gecikmeMs
            runCatching {
                when {
                    p.kesin && runCatching { am.canScheduleExactAlarms() }.getOrDefault(false) ->
                        am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, an, n)
                    p.kesin -> am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, an, n)
                    else -> am.setWindow(AlarmManager.ELAPSED_REALTIME, an, TAZELEME_PENCERESI_MS, n)
                }
            }
        }
    }
}
