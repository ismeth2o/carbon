package com.opus.sayac.engel

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import com.opus.sayac.R
import com.opus.sayac.veri.OrtakBildirim
import java.time.OffsetDateTime
import java.time.ZoneId

/**
 * VPN servisinin ön plan bildirimi. spec-T1: TEK kalıcı bildirim (ders + engel), kanal "Ders", önem LOW; engellenen
 * site adı/sayısı GÖSTERİLMEZ. Ders ile paylaşım [OrtakBildirim] yuvasıyla: ui ders sürerken aynı kimlikle kendi
 * içeriğini yayınlar (engel satırı dahil), servis yalnız ders yokken bu içeriği gösterir.
 */
internal object EngelBildirimi {
    const val KANAL = OrtakBildirim.KANAL
    const val KIMLIK = OrtakBildirim.KIMLIK

    /** Bulgu 4: "Engel başlatılamadı" bildiriminin kimliği (kalıcı ders/engel bildiriminden ayrı). */
    const val BASLATILAMADI_KIMLIGI = 7601

    /**
     * Bulgu 4: engel etkin ama VPN arka plandan başlatılamadı (Android'in ön plan servisi kısıtı). [goster] true:
     * "Engel başlatılamadı" (dokununca uygulama açılır; açılış VPN'i yeniden dener), false: kaldırılır. Mevcut "Ders"
     * kanalı kullanılır (yeni kanal yok). Bildirim izni yoksa sessizce hiçbir şey olmaz.
     */
    fun baslatilamadi(baglam: Context, goster: Boolean) {
        val nm = baglam.getSystemService(android.app.NotificationManager::class.java) ?: return
        if (!goster) { runCatching { nm.cancel(BASLATILAMADI_KIMLIGI) }; return }
        OrtakBildirim.kanaliKur(baglam)
        val ac = baglam.packageManager.getLaunchIntentForPackage(baglam.packageName)?.let {
            PendingIntent.getActivity(baglam, 1, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
        val n = Notification.Builder(baglam, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle("Engel başlatılamadı")
            .setContentText("Açmak için dokun")
            .setAutoCancel(true)
            .setCategory(Notification.CATEGORY_ERROR)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .apply { ac?.let { setContentIntent(it) } }
            .build()
        runCatching { nm.notify(BASLATILAMADI_KIMLIGI, n) }
    }

    fun olustur(baglam: Context, bitis: OffsetDateTime?): Notification {
        OrtakBildirim.kanaliKur(baglam)
        val ac = baglam.packageManager.getLaunchIntentForPackage(baglam.packageName)?.let {
            PendingIntent.getActivity(baglam, 0, it, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        }
        val alt = if (bitis == null) {
            "Sen kapatana kadar"
        } else {
            val y = bitis.atZoneSameInstant(ZoneId.systemDefault())
            "${saatYonelme(y.hour, y.minute)} kadar"
        }
        return Notification.Builder(baglam, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle("Engel açık")
            .setContentText(alt)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
            .setCategory(Notification.CATEGORY_SERVICE)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            .apply { ac?.let { setContentIntent(it) } }
            .build()
    }
}
