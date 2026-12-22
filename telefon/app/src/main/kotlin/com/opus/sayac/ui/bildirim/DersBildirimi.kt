package com.opus.sayac.ui.bildirim

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import com.opus.sayac.R
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.veri.OrtakBildirim

/**
 * Ders sürerken kilit ekranında ve bildirim panelinde görünen sayaç. Ayrı ön plan servisi YOK (SOZLESME-KOD):
 * süre sistemin kronometresiyle (`setUsesChronometer`) akar; uygulama süreci ölse de bildirim doğru saymayı sürdürür.
 * Tek bildirim kuralı için [OrtakBildirim] yuvasına yazılır (engel servisi açıksa aynı bildirimi paylaşır).
 */
internal object DersBildirimi {
    fun olustur(baglam: Context, g: DersGosterimi, simdiMs: Long): Notification {
        OrtakBildirim.kanaliKur(baglam)
        val b = Notification.Builder(baglam, OrtakBildirim.KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle(if (g.isliyor) g.baslik else "${g.baslik} · ${g.sureMetni}")
            .setContentText(g.metin)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_STOPWATCH)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        if (g.isliyor) {
            val an = kronometreTabani(simdiMs, g)
            b.setShowWhen(true).setWhen(an).setUsesChronometer(true).setChronometerCountDown(g.geriSayim)
        } else {
            b.setShowWhen(false)
        }
        uygulamayiAc(baglam)?.let { b.setContentIntent(it) }
        // B13 (tur 3): Android 14+'da servis dışı "ongoing" bildirim kaydırılıp silinebilir; silinince yeniden yayınlanır.
        b.setDeleteIntent(SayacTazelemeAlicisi.silinmeNiyeti(baglam))
        // Bildirimde en çok üç tuş görünür.
        g.tuslar.take(3).forEach { t ->
            b.addAction(
                Notification.Action.Builder(Icon.createWithResource(baglam, R.drawable.ic_uygulama), t.kisaAd(), tusNiyeti(baglam, t))
                    // Kilit ekranında telefonu eline alan biri dersi bitiremesin (oturum kısalır, engel kalkar).
                    .setAuthenticationRequired(t == SayacTusu.DURDUR)
                    .build(),
            )
        }
        return b.build()
    }

    fun uygulamayiAc(baglam: Context): PendingIntent? =
        baglam.packageManager.getLaunchIntentForPackage(baglam.packageName)?.let {
            PendingIntent.getActivity(baglam, 0, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }

    /** Bildirim ve widget tuşları aynı alıcıya gider ([SayacEylemAlicisi]). */
    fun tusNiyeti(baglam: Context, t: SayacTusu): PendingIntent =
        PendingIntent.getBroadcast(
            baglam, 100 + t.ordinal,
            Intent(baglam, SayacEylemAlicisi::class.java).setAction(SayacEylemAlicisi.EYLEM_ONEKI + t.name),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    /** Evre kalıcı bildirim gerektiriyor mu (yalnız ders sürerken). */
    fun gerekli(g: DersGosterimi?): Boolean = g != null && g.evre != Evre.DURUYOR
}
