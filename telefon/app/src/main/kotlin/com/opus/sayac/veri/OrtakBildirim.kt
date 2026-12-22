package com.opus.sayac.veri

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context

/**
 * TEK kalıcı bildirimin (spec-T1: ders + engel) paylaşılan yuvası. Sahibi: iskelet / yönetici.
 * İki yazan var: ui ders sürerken ders içeriğini ([dersYaz]), engel/ VPN servisi ön plandayken kendi içeriğini
 * ([engelYaz]) bırakır. Görünen içerik: ders varsa ders (engel satırı içinde), yoksa engel. İkisi de yoksa bildirim
 * kalkar. VPN servisi ön plandayken bildirimi servis tutar; ui yalnız aynı kimlikle içeriği günceller, silmez.
 */
object OrtakBildirim {
    const val KANAL = "ders"
    const val KIMLIK = 1

    private val kilit = Any()
    private var ders: Notification? = null
    private var engel: Notification? = null

    fun kanaliKur(baglam: Context) {
        val nm = baglam.getSystemService(NotificationManager::class.java) ?: return
        if (nm.getNotificationChannel(KANAL) == null) {
            nm.createNotificationChannel(
                NotificationChannel(KANAL, "Ders", NotificationManager.IMPORTANCE_LOW).apply {
                    setShowBadge(false)
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                },
            )
        }
    }

    /** ui: süren dersin bildirimi (null: ders yok). Hemen yayınlanır. */
    fun dersYaz(baglam: Context, bildirim: Notification?) {
        synchronized(kilit) { ders = bildirim }
        yayinla(baglam)
    }

    /** engel/: servis ön plandayken kendi içeriği, kapanırken null. Yayınlamaz (servis startForeground/yayinla çağırır). */
    fun engelYaz(bildirim: Notification?) {
        synchronized(kilit) { engel = bildirim }
    }

    /** Şu an gösterilmesi gereken içerik (ders önce). */
    fun gosterilecek(): Notification? = synchronized(kilit) { ders ?: engel }

    /** Görünen bildirimi yuvaya göre tazeler: içerik varsa yayınlar, yoksa kaldırır. */
    fun yayinla(baglam: Context) {
        val nm = baglam.getSystemService(NotificationManager::class.java) ?: return
        val n = gosterilecek()
        runCatching { if (n != null) nm.notify(KIMLIK, n) else nm.cancel(KIMLIK) }
    }
}
