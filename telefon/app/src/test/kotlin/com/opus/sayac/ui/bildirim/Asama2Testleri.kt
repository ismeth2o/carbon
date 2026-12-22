package com.opus.sayac.ui.bildirim

import com.opus.sayac.dogru
import com.opus.sayac.engel.IcerikEylemi
import com.opus.sayac.engel.UygulamaIciKurallar
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.MOLA_SN
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.veri.Ders
import java.time.OffsetDateTime

/* Aşama 2 birim testleri: bildirim/widget görünümü, tuş eylem adları, uygulama içi engel kararları. */

private val t0 = OffsetDateTime.parse("2026-12-11T10:00:00+03:00")
private val mat = Ders(3, "Matematik", "#35C987", 50L * 60)

fun asama2Testleri() {
    test("gösterim: duruyorken ders seçiliyse yalnız Başla, bildirim yok") {
        val g = dersGosterimi(Sayac(ders = mat), t0, engelAcik = false)
        esit(listOf(SayacTusu.BASLAT), g.tuslar)
        esit("Matematik", g.baslik)
        dogru(!g.bildirimde, "duruyorken bildirim olmamalı")
        dogru(!g.isliyor)
    }
    test("gösterim: ders seçilmemişse tuş yok") {
        esit(emptyList<SayacTusu>(), dersGosterimi(Sayac(), t0, false).tuslar)
    }
    test("gösterim: çalışırken süre ilerler, engel satırı eklenir") {
        val s = Sayac().basla(mat, "u", t0)
        val g = dersGosterimi(s, t0.plusMinutes(12).plusSeconds(5), engelAcik = true)
        esit(Evre.CALISIYOR, g.evre)
        esit(12L * 60 + 5, g.sureSn)
        dogru(g.isliyor && !g.geriSayim)
        dogru(g.bildirimde)
        esit("Çalışılıyor · hedef 50 dk · Engel açık", g.metin)
        esit(listOf(SayacTusu.DURAKLAT, SayacTusu.MOLA, SayacTusu.DURDUR), g.tuslar)
        esit("12:05", g.sureMetni)
    }
    test("gösterim: hedef aşılınca destekleyici metin") {
        val g = dersGosterimi(Sayac().basla(mat, "u", t0), t0.plusMinutes(51), engelAcik = false)
        esit("Hedef aşıldı, harika gidiyorsun", g.metin)
    }
    test("gösterim: duraklatılınca süre donar, Devam tuşu") {
        val s = Sayac().basla(mat, "u", t0).duraklat(t0.plusMinutes(10))
        val g = dersGosterimi(s, t0.plusMinutes(30), false)
        esit(10L * 60, g.sureSn)
        dogru(!g.isliyor)
        esit(SayacTusu.DEVAM, g.tuslar.first())
        esit("Duraklatıldı", g.metin)
    }
    test("gösterim: mola geri sayar, mola bitince 'devam edelim mi'") {
        val s = Sayac().basla(mat, "u", t0).molaVer(t0.plusMinutes(20))
        val g = dersGosterimi(s, t0.plusMinutes(22), false)
        esit(Evre.MOLA, g.evre)
        dogru(g.geriSayim && g.isliyor)
        esit(MOLA_SN - 120, g.sureSn)
        esit("Sonra: Matematik", g.metin)
        esit(listOf(SayacTusu.MOLAYI_BITIR, SayacTusu.DURDUR), g.tuslar)
        val bitti = dersGosterimi(s.molaSuresiDoldu(), t0.plusMinutes(30), false)
        esit("Mola bitti · devam edelim mi?", bitti.metin)
        esit(20L * 60, bitti.sureSn)
    }
    test("tuş eylemi: ad gidip gelir, yabancı eylem reddedilir") {
        SayacTusu.entries.forEach { t -> esit(t, SayacEylemAlicisi.tusCoz(SayacEylemAlicisi.EYLEM_ONEKI + t.name)) }
        esit(null, SayacEylemAlicisi.tusCoz("DURDUR"))
        esit(null, SayacEylemAlicisi.tusCoz(SayacEylemAlicisi.EYLEM_ONEKI + "SIL"))
        esit(null, SayacEylemAlicisi.tusCoz(null))
    }

    val shorts = "com.google.android.youtube:id/reel_recycler"
    test("uygulama içi: ders/engel yokken hiçbir şey engellenmez") {
        esit(null, UygulamaIciKurallar.karar("com.google.android.youtube", aktif = false) { true })
        esit(null, UygulamaIciKurallar.karar("com.zhiliaoapp.musically", aktif = false) { true })
    }
    test("uygulama içi: Shorts görününce geri, normal YouTube serbest") {
        val k = UygulamaIciKurallar.karar("com.google.android.youtube", aktif = true) { it == shorts }
        esit("YouTube Shorts", k?.ad)
        esit(IcerikEylemi.GERI, k?.eylem)
        esit(null, UygulamaIciKurallar.karar("com.google.android.youtube", aktif = true) { false })
    }
    test("uygulama içi: TikTok tümüyle kapalı (Opus öne gelir), liste dışı uygulama serbest") {
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.karar("com.zhiliaoapp.musically", true) { false }?.eylem)
        esit(null, UygulamaIciKurallar.karar("com.whatsapp", true) { true })
        esit(null, UygulamaIciKurallar.karar(null, true) { true })
    }
    test("uygulama içi: geri yetmezse ikinci yakalamada Opus öne gelir") {
        val k = UygulamaIciKurallar.TUMU.first()
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(k, null, 0, 10_000))
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(k, k, 10_000, 11_000))
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(k, k, 10_000, 10_000 + UygulamaIciKurallar.TEKRAR_MS + 1))
    }
    test("uygulama içi: tam kimlik biçimi paket:id/ad") {
        dogru(shorts in UygulamaIciKurallar.TUMU.first().tamKimlikler())
        esit("YouTube Shorts, Instagram Reels, TikTok, Tarayıcıda Shorts/Reels", UygulamaIciKurallar.ADLAR)
    }
}
