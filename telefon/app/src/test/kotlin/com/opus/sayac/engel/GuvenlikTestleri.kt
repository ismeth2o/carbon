package com.opus.sayac.engel

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.MonotonSaat
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import java.io.File
import java.time.OffsetDateTime

/*
 * Güvenlik incelemesi (2026-12-11, "kendi engelini atlatmaya çalışan öğrenci" gözüyle) bulgularının testleri.
 * TestKosucu.main çağırır.
 */

private val g0 = OffsetDateTime.parse("2026-12-11T10:00:00+03:00")
private fun gdk(n: Long) = g0.plusMinutes(n)
private val DERS = Ders(3, "Kimya", "#4DC8C0", 3000)

/** Uygulama içi engelin kararı, servisteki gibi: ders + engel hâli + Engel kartının durum satırı. */
private fun icerikAktif(h: EngelHali, d: EngelDurumu, simdi: OffsetDateTime, ders: Boolean = false) =
    UygulamaIciKurallar.aktifMi(ders, h.etkin(simdi), (d as? EngelDurumu.Hazir)?.acik == true)

/** `res/xml/uygulama_ici_engel.xml` (görev `app/` klasöründen ya da depo kökünden koşabilir). */
private fun engelXml(): String? = listOf(
    "src/main/res/xml/uygulama_ici_engel.xml",
    "app/src/main/res/xml/uygulama_ici_engel.xml",
    "telefon/app/src/main/res/xml/uygulama_ici_engel.xml",
).map(::File).firstOrNull { it.isFile }?.readText()

fun guvenlikTestleri() {
    test("güvenlik: VPN kapatılsa / Özel DNS açılsa da elle ya da PC engeli sürerken Shorts engeli açık kalır") {
        val elle = EngelHali().baslat(EngelNedeni.ELLE, gdk(50))
        val pcDers = EngelHali().tazePcUygula(EngelBilgisi(true, EngelNedeni.DERS, null, emptyList(), emptyList(), "1"), g0)
        for (h in listOf(elle, pcDers)) {
            // Kullanıcı VPN'i kapatınca / Özel DNS açınca durum satırı artık "Hazir(acik)" değildir...
            for (d in listOf(
                durumHesapla(false, false, false, h, gdk(5)),
                durumHesapla(false, true, false, h, gdk(5)),
                durumHesapla(true, false, true, h, gdk(5)),
            )) {
                dogru(d !is EngelDurumu.Hazir, "durum satırı uyarı göstermeli")
                // ...ama uygulama içi engel engelin kendisine bakar.
                dogru(icerikAktif(h, d, gdk(5)), "VPN kapatmak Shorts engelini düşürmemeli ($d)")
            }
        }
        // Engel bitince ya da hiç yokken serbest; telefonda ders sürerken her durumda açık.
        val bitmis = EngelHali().baslat(EngelNedeni.ELLE, gdk(10))
        dogru(!icerikAktif(bitmis, durumHesapla(true, false, false, bitmis, gdk(11)), gdk(11)))
        dogru(!icerikAktif(EngelHali(), EngelDurumu.VpnIzniYok, g0))
        dogru(icerikAktif(EngelHali(), EngelDurumu.VpnIzniYok, g0, ders = true))
    }

    test("güvenlik: uygulama içi engel paket listesi XML packageNames ile birebir aynı") {
        val xml = engelXml() ?: throw AssertionError("uygulama_ici_engel.xml bulunamadı")
        val paketler = Regex("android:packageNames=\"([^\"]*)\"").find(xml)?.groupValues?.get(1)
            ?.split(',')?.map { it.trim() }?.filter { it.isNotEmpty() }
            ?: throw AssertionError("packageNames yok")
        esit(paketler.size, paketler.toSet().size)
        esit(UygulamaIciKurallar.PAKETLER, paketler.toSet())
    }

    test("güvenlik: YouTube'un yeniden paketlenmiş istemcilerinde (ReVanced/Vanced) Shorts iki önekle de yakalanır") {
        for (p in UygulamaIciKurallar.YOUTUBE_ISTEMCILERI) {
            dogru(p in UygulamaIciKurallar.PAKETLER, p)
            val ozgun = "com.google.android.youtube:id/reel_recycler"
            val kendi = "$p:id/reel_recycler"
            esit("YouTube Shorts", UygulamaIciKurallar.karar(p, true) { it == ozgun }?.ad)
            esit("YouTube Shorts", UygulamaIciKurallar.karar(p, true) { it == kendi }?.ad)
            esit(IcerikEylemi.GERI, UygulamaIciKurallar.karar(p, true) { it == ozgun }?.eylem)
            // Normal video ve ders yokken serbest (uygulama bütünüyle kapanmaz).
            esit(null, UygulamaIciKurallar.karar(p, true) { it == "$p:id/watch_player" })
            esit(null, UygulamaIciKurallar.karar(p, false) { true })
        }
        // Özgün YouTube yalnız kendi önekiyle aranır (önek kopyası eklenmez).
        val yt = UygulamaIciKurallar.TUMU.first { it.paket == "com.google.android.youtube" }
        dogru(yt.tamKimlikler().all { it.startsWith("com.google.android.youtube:id/") })
        esit("YouTube Shorts, Instagram Reels, TikTok, Tarayıcıda Shorts/Reels", UygulamaIciKurallar.ADLAR)
    }

    test("güvenlik: tarayıcıda Shorts/Reels sayfası adres çubuğundan yakalanır; site ve başka sayfalar serbest") {
        val chrome = "com.android.chrome"
        val cubuk = "$chrome:id/url_bar"
        fun karar(adres: String, aktif: Boolean = true) =
            UygulamaIciKurallar.karar(chrome, aktif, metinleri = { if (it == cubuk) listOf(adres) else emptyList() }) { false }
        for (a in listOf(
            "youtube.com/shorts/abc123", "https://www.youtube.com/shorts/abc", "m.youtube.com/shorts/x",
            "HTTPS://M.YOUTUBE.COM/SHORTS/X", "instagram.com/reels/xyz", "https://www.instagram.com/reel/Cabc/",
            "m.facebook.com/reel/123", "facebook.com/reels/", "  youtube.com/shorts  ",
        )) {
            val k = karar(a)
            esit("Tarayıcıda Shorts/Reels", k?.ad)
            esit(IcerikEylemi.GERI, k?.eylem)
        }
        for (a in listOf(
            "youtube.com/watch?v=abc", "youtube.com", "instagram.com/p/abc", "google.com/search?q=youtube.com/shorts",
            "notyoutube.com/shorts/x", "youtube.com.ornek.net/shorts", "facebook.com/groups/x", "", "shorts",
        )) esit(null, karar(a))
        esit(null, karar("youtube.com/shorts/x", aktif = false))              // ders/engel yokken serbest
        // Adres çubuğu dışındaki bir düğümün metni sayılmaz (sayfa içeriği, arama kutusu).
        esit(null, UygulamaIciKurallar.karar(chrome, true, metinleri = { listOf("youtube.com/shorts/x").takeIf { _ -> it != cubuk }.orEmpty() }) { false })
        // Görünüm kimliği eşleşmesi tek başına yetmez (adres kuralı: tarayıcı bütünüyle kapanmaz).
        esit(null, UygulamaIciKurallar.karar(chrome, true) { true })
    }

    test("güvenlik: her tarayıcı kuralı adres çubuğunu kendi önekiyle arar; pencere seçimi adres metnini kullanır") {
        for ((paket, kimlikler) in UygulamaIciKurallar.TARAYICILAR) {
            dogru(paket in UygulamaIciKurallar.PAKETLER, paket)
            val k = UygulamaIciKurallar.TUMU.single { it.paket == paket }
            esit(kimlikler.map { "$paket:id/$it" }, k.tamKimlikler())
        }
        data class P(val paket: String, val adres: String)
        val secilen = UygulamaIciKurallar.pencereSec(
            listOf(P("com.sec.android.app.sbrowser", "https://www.youtube.com/shorts/q")), aktif = true,
            paketi = { it.paket }, durumu = { PencereDurumu(etkin = true, pip = false) }, eslesir = { _, _ -> false },
            metinleri = { p, kimlik -> if (kimlik.endsWith(":id/location_bar_edit_text")) listOf(p.adres) else emptyList() },
        )
        esit("Tarayıcıda Shorts/Reels", secilen?.second?.ad)
    }

    test("güvenlik: TikTok Lite da TikTok gibi bütünüyle kapalı (ders/engel sürerken)") {
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.karar("com.zhiliaoapp.musically.go", true) { false }?.eylem)
        esit(null, UygulamaIciKurallar.karar("com.zhiliaoapp.musically.go", false) { false })
    }

    test("güvenlik: saat geri alınıp ders başlatılsa ve zorla durdurulup saat düzeltilse de süre şişmez") {
        // Gerçek an R; açılışta güvenli saat tabanı duvar saatinden (R) alındı, açılış sayacı 7.
        val r = g0.toInstant().toEpochMilli()
        var gecen = 1_000_000L
        val taban = GuvenliSaat.tabanSec(null, 7, gecen, r)
        fun zaman(ms: Long) = GuvenliSaat.zaman(ms, g0.offset)
        val geriAlinmis = r - 3 * 3_600_000L                    // öğrenci duvar saatini 3 saat geri aldı
        // Ders sayacı çapayı güvenli saatten alır: geri alınan duvar saati oturumu etiketlemez.
        val saat1 = MonotonSaat({ zaman(taban.simdiMs(gecen)) }, { gecen })
        saat1.capala()
        val s = Sayac().basla(DERS, "u", saat1.simdi())
        esit(g0, s.basladi)
        gecen += 10 * 60_000L                                   // 10 dk çalıştı
        // Uygulamayı zorla durdurur, saati düzeltir, açar (süreç yeni; AnaModel.geriYukleme yeniden çapalar).
        val duzeltilmis = r + 10 * 60_000L
        val yeniTaban = GuvenliSaat.tabanSec(taban, 7, gecen, duzeltilmis)
        esit(taban, yeniTaban)                                  // aynı açılış: kayıtlı taban korunur
        val saat2 = MonotonSaat({ zaman(yeniTaban.simdiMs(gecen)) }, { gecen })
        saat2.capala()
        esit(600L, s.gecenSn(saat2.simdi()))
        val (_, o) = s.bitir(saat2.simdi())
        esit(600L, o!!.netSn)
        esit(gdk(10), o.bitti)
        // Eski davranış (çapa duvar saatinden): aynı adımlar 3 saat 10 dk sayardı.
        val eskiBas = Sayac().basla(DERS, "e", zaman(geriAlinmis))
        esit(3 * 3600L + 600L, eskiBas.gecenSn(MonotonSaat({ zaman(duzeltilmis) }, { gecen }).simdi()))
    }
}
