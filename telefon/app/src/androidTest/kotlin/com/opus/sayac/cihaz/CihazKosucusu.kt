package com.opus.sayac.cihaz

import android.app.Activity
import android.app.Instrumentation
import android.os.Build
import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import com.opus.sayac.OpusUygulama
import com.opus.sayac.engel.OpusVpnServisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayiTuru
import java.net.NetworkInterface

/**
 * VPN süzgecinin ve ders akışının ([DersAkisi]) gerçek Android üzerindeki testi (JUnit'siz, ek kütüphanesiz): `gradlew vpnCihazTesti`. Yalnız
 * ÖYKÜNÜCÜDE koşar; engeli açıp kapattığı ve VPN onayını kendisi verdiği için gerçek telefonda hiçbir şey yapmadan çıkar.
 */
class CihazKosucusu : Instrumentation() {
    private val satirlar = ArrayList<String>()
    private var kalan = 0

    override fun onCreate(arguments: Bundle?) {
        super.onCreate(arguments)
        start()
    }

    override fun onStart() {
        super.onStart()
        if (Build.HARDWARE !in setOf("ranchu", "goldfish")) {
            bitir("ATLANDI: yalnız öykünücüde koşar", true)
            return
        }
        val paket = targetContext.packageName
        kabuk("appops set $paket ACTIVATE_VPN allow")
        kabuk("appops set ${context.packageName} ACTIVATE_VPN allow")
        kabuk("pm grant $paket android.permission.POST_NOTIFICATIONS")
        kabuk("am start -W -n $paket/com.opus.sayac.AnaEtkinlik")
        try {
            testler()
        } finally {
            engel.durdur(EngelNedeni.ELLE)
        }
        bitir(if (kalan == 0) "TAMAM" else "KALDI: $kalan", kalan == 0)
    }

    private val engel get() = (targetContext.applicationContext as OpusUygulama).engel

    private fun testler() {
        test("ders eklenir, başlar, duraklar, ekran dönünce kaybolmaz, devam eder ve kapanır") {
            DersAkisi(uiAutomation, targetContext.applicationContext as OpusUygulama, ::kabuk).dersEkleBaslatDondurDurdur()
        }
        test("izin okunur ve engel kapalıyken tünel yok") {
            engel.durdur(EngelNedeni.ELLE)                      // önceki koşudan kalan engel
            dogru(engel.izinVar(), "izinVar")
            dogru(bekle { !adresVar(CARBON) }, "tünel açık")
        }
        test("engel kapalıyken başka VPN ağ değişiminde ve durum tazelenince açık kalır") {
            baskaVpnAc()
            repeat(3) { engel.durumuYenile(); engel.izinVar() }
            kabuk("svc data disable"); SystemClock.sleep(1500)
            kabuk("svc data enable"); SystemClock.sleep(3000)
            dogru(adresVar(BASKA), "Carbon başka VPN'i düşürdü")
            dogru(engel.durum.value == EngelDurumu.Hazir(false, null, baskaVpn = true), "durum ${engel.durum.value}")
        }
        test("engel açılınca tünel kurulur, listedeki alan çözülmez, diğerleri çözülür") {
            engel.listeGuncelle(setOf(ENGELLI))
            engel.baslat(EngelNedeni.ELLE, null)
            dogru(bekle { adresVar(CARBON) }, "tünel kurulmadı")
            dogru(!adresVar(BASKA), "başka VPN hâlâ açık")
            dogru(bekle { (engel.durum.value as? EngelDurumu.Hazir)?.acik == true }, "durum ${engel.durum.value}")
            dogru(bekle { engel.listeGuncelle(setOf(ENGELLI)); !cozulur(ENGELLI) }   /* eşitleme listeyi ezebilir */, "$ENGELLI çözüldü")
            dogru(cozulur(SERBEST), "$SERBEST çözülmedi (öykünücünün internet erişimi var mı?)")
        }
        test("engel etkinken başka VPN açılırsa olay yazılır, durum söyler, tazelenince engel geri gelir") {
            engel.engelOlaylariGonderildi(engel.engelOlaylari().map { it.kimlik })
            kabuk("input keyevent KEYCODE_HOME")                // öndeki Carbon VPN'i hemen geri alırdı
            SystemClock.sleep(800)
            baskaVpnAc()
            dogru(bekle { engel.engelOlaylari().any { it.tur == EngelOlayiTuru.VPN_KESILDI } }, "olay yazılmadı")
            kabuk("am start -W -n ${targetContext.packageName}/com.opus.sayac.AnaEtkinlik")
            dogru(bekle { adresVar(CARBON) && !adresVar(BASKA) }, "engel geri gelmedi")
        }
        test("engel etkinken başka VPN açılıp kapanırsa tünel kendiliğinden geri kurulur") {
            kabuk("input keyevent KEYCODE_HOME")
            SystemClock.sleep(800)
            baskaVpnAc()
            kabuk("am start -n ${context.packageName}/com.opus.sayac.cihaz.BaskaVpnEkrani -a kapat")
            dogru(bekle { adresVar(CARBON) }, "tünel geri kurulmadı")
        }
        test("engel kapatılınca tünel kapanır ve alan yeniden çözülür") {
            engel.durdur(EngelNedeni.ELLE)
            dogru(bekle { !adresVar(CARBON) }, "tünel açık kaldı")
            dogru(bekle { cozulur(ENGELLI) }, "$ENGELLI hâlâ çözülmüyor")
        }
        test("süreli engel süresi dolunca kendiliğinden kapanır") {
            engel.baslat(EngelNedeni.ELLE, java.time.OffsetDateTime.now().plusSeconds(6))
            dogru(bekle { adresVar(CARBON) }, "tünel kurulmadı")
            dogru(bekle(15_000) { !adresVar(CARBON) }, "süre doldu, tünel açık")
        }
    }

    /** Donmuş (freezer) deneme süreci eski kapanmayı geç işleyebilir: birkaç kez istenir. */
    private fun baskaVpnAc() {
        val acildi = (1..3).any {
            kabuk("am start -n ${context.packageName}/com.opus.sayac.cihaz.BaskaVpnEkrani")
            bekle(3_000) { adresVar(BASKA) }
        }
        dogru(acildi, "deneme VPN'i açılmadı")
    }

    private fun adresVar(adres: String): Boolean = runCatching {
        NetworkInterface.getNetworkInterfaces().asSequence().filter { it.isUp }
            .any { a -> a.inetAddresses.asSequence().any { it.hostAddress == adres } }
    }.getOrDefault(false)

    /** Kabuk kullanıcısından (uygulamanın kendisi VPN dışında tutulur) ad çözümü. Engel cevabı 0.0.0.0'dır (ping: 127.0.0.1). */
    private fun cozulur(ad: String): Boolean =
        kabuk("ping -c 1 -W 1 $ad").let { it.contains("PING $ad (") && !it.contains("PING $ad (127.0.0.1)") }

    private fun bekle(ms: Long = 8_000, kosul: () -> Boolean): Boolean {
        val son = SystemClock.elapsedRealtime() + ms
        while (SystemClock.elapsedRealtime() < son) { if (kosul()) return true; SystemClock.sleep(150) }
        return kosul()
    }

    private fun kabuk(komut: String): String =
        ParcelFileDescriptor.AutoCloseInputStream(uiAutomation.executeShellCommand(komut)).use { String(it.readBytes()) }

    private fun dogru(b: Boolean, mesaj: String) { if (!b) throw AssertionError(mesaj) }

    private fun test(ad: String, govde: () -> Unit) {
        val hata = runCatching(govde).exceptionOrNull()
        if (hata != null) kalan++
        satirlar += if (hata == null) "GECTI   $ad" else "KALDI   $ad: ${hata.message}"
    }

    private fun bitir(sonuc: String, iyi: Boolean) {
        val b = Bundle().apply { putString(REPORT_KEY_STREAMRESULT, "\n" + (satirlar + "CIHAZ-TESTI $sonuc").joinToString("\n") + "\n") }
        finish(if (iyi) Activity.RESULT_OK else Activity.RESULT_CANCELED, b)
    }

    private companion object {
        const val CARBON = OpusVpnServisi.TUN_ADRESI
        const val BASKA = "10.9.9.1"
        const val ENGELLI = "example.org"
        const val SERBEST = "example.com"
    }
}
