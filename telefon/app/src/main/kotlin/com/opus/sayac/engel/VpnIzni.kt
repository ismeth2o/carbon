package com.opus.sayac.engel

import android.app.AppOpsManager
import android.content.Context
import android.os.Process

/**
 * VPN onayı verilmiş mi? Yalnız SORAR. `VpnService.prepare()` sormak için kullanılamaz: onay önceden verildiyse VPN
 * hakkını o anda bu uygulamaya geçirir ve o sırada açık olan başka bir VPN'i kapatır. Durum satırı her ağ değişiminde
 * tazelendiği için Carbon, engel kapalıyken bile kullanıcının açtığı VPN'i düşürüyordu. `prepare()` yalnız tünel
 * gerçekten kurulurken ([OpusVpnServisi]) ve kullanıcı izin tuşuna basınca (izinNiyeti) çağrılır.
 */
internal object VpnIzni {
    /** Sistemin VPN onayını tuttuğu işlem (AppOpsManager'da adı herkese açık değil; okuması serbest). */
    private const val ISLEM = "android:activate_vpn"

    fun verilmis(baglam: Context): Boolean = runCatching {
        val y = baglam.getSystemService(AppOpsManager::class.java)
        y.unsafeCheckOpNoThrow(ISLEM, Process.myUid(), baglam.packageName) == AppOpsManager.MODE_ALLOWED
    }.getOrDefault(false)
}
