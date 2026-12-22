package com.opus.sayac.cihaz

import android.app.UiAutomation
import android.os.Bundle
import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo
import com.opus.sayac.OpusUygulama
import com.opus.sayac.veri.SurenOturum
import kotlinx.coroutines.runBlocking

/**
 * Ders akışı gerçek ekranda: ders ekle, başlat, duraklat, ekranı döndür, devam, durdur. Ekran okuyucunun gördüğü
 * ağaçla sürülür; bu yüzden tuşların okunabilir adı kaybolursa da kalır.
 */
internal class DersAkisi(private val o: UiAutomation, private val uygulama: OpusUygulama, private val kabuk: (String) -> String) {
    private fun suren(): SurenOturum? = runBlocking { uygulama.depo.surenOturum() }

    fun dersEkleBaslatDondurDurdur() {
        kabuk("am start -W -n ${uygulama.packageName}/com.opus.sayac.AnaEtkinlik")
        bekle("uygulama açılmadı") { varMi("Ana sayfa") }
        if (tiklanan("Ana sayfa") != null) bas("Ana sayfa")         // seçili sekme tıklanmaz
        if (suren() != null) bas("Durdur")                          // önceki koşudan kalan ders
        if (varMi("Ders ekle")) {                                   // ilk açılış: Başlat yerine Ders ekle
            bas("Ders ekle")
            yaz("Deneme")
            bas("Ekle")
        }
        bas("Başlat")
        bekle("ders başlamadı") { suren() != null }
        val ilk = suren()!!
        SystemClock.sleep(2_500)
        bas("Duraklat")
        bekle("duraklamadı") { varMi("Devam") }
        val duran = suren()!!
        try {
            dondur(1)
            bekle("ekran dönünce sayaç kayboldu") { varMi("Devam") }
        } finally {
            dondur(0)
        }
        check(suren() == duran) { "duraklama sırasında kayıt değişti: $duran -> ${suren()}" }
        bas("Devam")
        bekle("devam etmedi") { varMi("Duraklat") }
        check(suren()!!.uuid == ilk.uuid) { "Devam yeni oturum açtı" }
        bas("Durdur")
        bekle("ders kapanmadı") { suren() == null }
        bekle("Başlat geri gelmedi") { varMi("Başlat") }
    }

    private fun dondur(yon: Int) {
        kabuk("settings put system accelerometer_rotation 0")
        kabuk("settings put system user_rotation $yon")
        SystemClock.sleep(1_500)
    }

    // ---- ekran ağacı
    private fun ara(d: AccessibilityNodeInfo?, kosul: (AccessibilityNodeInfo) -> Boolean): AccessibilityNodeInfo? {
        if (d == null || !d.refresh()) return null                  // önbellekteki eski ağaç değil, şimdiki ekran
        if (kosul(d)) return d
        for (i in 0 until d.childCount) ara(d.getChild(i), kosul)?.let { return it }
        return null
    }

    private fun bul(ad: String) = ara(o.rootInActiveWindow) { it.text?.toString() == ad || it.contentDescription?.toString() == ad }
    /** Hata iletisi için: etkin pencere ve üstündeki yazılar. */
    private fun ekrandakiler(): String {
        val l = mutableListOf<String>()
        val kok = o.rootInActiveWindow
        ara(kok) { d -> (d.text ?: d.contentDescription)?.let { l += it.toString() }; false }
        return "${kok?.packageName} $l"
    }

    private fun varMi(ad: String) = bul(ad) != null

    private fun tiklanan(ad: String) = generateSequence(bul(ad)) { it.parent }.firstOrNull { it.isClickable }

    private fun bas(ad: String) {
        bekle("\"$ad\" ekranda yok") { varMi(ad) }
        val hedef = tiklanan(ad)
        check(hedef != null && hedef.isEnabled && hedef.performAction(AccessibilityNodeInfo.ACTION_CLICK)) { "\"$ad\" basılamadı" }
        SystemClock.sleep(400)
    }

    private fun yaz(metin: String) {
        bekle("yazı alanı yok") { ara(o.rootInActiveWindow) { it.isEditable } != null }
        val b = Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, metin) }
        ara(o.rootInActiveWindow) { it.isEditable }!!.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b)
        SystemClock.sleep(400)
    }

    private fun bekle(mesaj: String, kosul: () -> Boolean) {
        val son = SystemClock.elapsedRealtime() + 8_000
        while (!kosul()) {
            check(SystemClock.elapsedRealtime() < son) { "$mesaj; ekranda: ${ekrandakiler()}" }
            SystemClock.sleep(150)
        }
    }
}
