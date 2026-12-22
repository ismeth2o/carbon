package com.opus.sayac.ui.bildirim

import android.app.KeyguardManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.opus.sayac.OpusUygulama
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.SayacTusu
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Bildirim ve ana ekran widget'ı tuşları. Dışa kapalı (exported=false): yalnız uygulamanın kendi PendingIntent'leri
 * ulaşır. Uygulama süreci ölmüşse burada yeniden kurulur; tuş, süren oturum kayıttan geri yüklendikten sonra uygulanır.
 */
class SayacEylemAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val tus = tusCoz(intent.action) ?: return
        // Güvenlik G15 K14: kilitliyken "Bitir" yok sayılır. Kilit ekranındaki kimlik doğrulaması yalnız SystemUI'de;
        // bildirim erişimi olan başka bir uygulama aynı PendingIntent'i doğrudan ateşleyip dersi bitirebiliyordu.
        // SystemUI niyeti kilit açılırken gönderir; Ş2: kilit bir an daha "kilitli" okunabildiği için en çok
        // KILIT_BEKLEME_MS beklenir (kilitAcilirsa), açılmazsa yok sayılır.
        val km = runCatching { context.getSystemService(KeyguardManager::class.java) }.getOrNull()
        val kilitli = { runCatching { km?.isDeviceLocked ?: true }.getOrDefault(true) }   // okunamazsa kilitli sayılır
        val hemen = tusKabul(tus, kilitli())                    // yalnız kilitliyken gelen "Bitir" için false
        val app = context.applicationContext as? OpusUygulama ?: return
        val k = UiKapsami.gercek(app)
        val bekle = goAsync()
        k.kapsam.launch {
            try {
                withTimeoutOrNull(8_000) {
                    if (!hemen && !kilitAcilirsa(kilitli)) return@withTimeoutOrNull
                    k.ana.geriYukleme.join()
                    uygula(k, tus)
                }
            } finally {
                bekle.finish()
            }
        }
    }

    private suspend fun uygula(k: UiKapsami, t: SayacTusu) {
        val a = k.ana
        when (t) {
            SayacTusu.BASLAT -> {
                // Uygulama hiç açılmadıysa ders seçimi boştur: son seçilen (yoksa ilk) ders alınır.
                if (a.sayac.value.ders == null) a.dersleriGordu(k.bag.depo.dersler.first(), k.bag.depo.sonSecilenDers())
                a.basla()
            }
            SayacTusu.DURAKLAT -> a.duraklat()
            SayacTusu.DEVAM -> a.devam()
            SayacTusu.MOLA -> a.molaVerTazeHakla()     // ekran kapalıyken gelen PC bakiyesiyle
            SayacTusu.MOLAYI_BITIR -> a.molayiBitir()
            // Oturum hemen kalıcı kayda yazılır; PC'ye gönderim her zamanki gibi kısa "Geri al" penceresinden sonra.
            SayacTusu.DURDUR -> a.durdur()
        }
    }

    companion object {
        const val EYLEM_ONEKI = "com.opus.sayac.SAYAC."

        fun tusCoz(eylem: String?): SayacTusu? {
            val ad = eylem?.removePrefix(EYLEM_ONEKI)?.takeIf { it != eylem } ?: return null
            return SayacTusu.entries.firstOrNull { it.name == ad }
        }
    }
}
