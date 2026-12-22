package com.opus.sayac.ui.bildirim

import com.opus.sayac.dogru
import com.opus.sayac.engel.IcerikEylemi
import com.opus.sayac.engel.PencereDurumu
import com.opus.sayac.engel.UygulamaIciKurallar
import com.opus.sayac.esit
import com.opus.sayac.test

/**
 * Gerçek telefonda bulunan açık: Shorts üst üste hızlıca açılınca ikinci yakalamada "ana ekran" tuşu basılıyordu,
 * YouTube bunu "küçült" sayıp Shorts'u küçük pencerede (resim içinde resim) oynatmayı sürdürüyordu.
 */
private data class P(val paket: String?, val durum: PencereDurumu, val kimlikler: Set<String>)

private const val YT = "com.google.android.youtube"
private const val SHORTS = "$YT:id/reel_recycler"
private val TAM = PencereDurumu(etkin = true, pip = false)
private val PIP = PencereDurumu(etkin = false, pip = true)
private val YAN = PencereDurumu(etkin = false, pip = false)

private fun sec(vararg p: P, aktif: Boolean = true) =
    UygulamaIciKurallar.pencereSec(p.toList(), aktif, { it.paket }, { it.durum }, { pp, k -> k in pp.kimlikler })

fun shortsKacisTestleri() {
    val shorts = UygulamaIciKurallar.TUMU.first()

    test("shorts kaçışı: hiçbir eylem ana ekran tuşu değil (YouTube onu küçük pencereye çevirir)") {
        val durumlar = listOf(TAM, PIP, YAN)
        for (k in UygulamaIciKurallar.TUMU) for (d in durumlar) for (onceki in listOf(null, k)) for (fark in listOf(0L, 500L, 5_000L)) {
            val e = UygulamaIciKurallar.eylemSec(k, d, onceki, 10_000, 10_000 + fark)
            dogru(e in IcerikEylemi.entries, "eylem")
        }
        dogru(IcerikEylemi.entries.none { it.name.contains("ANA") }, "ana ekran eylemi kaldırıldı")
    }

    test("shorts kaçışı: üst üste hızlı açma, ikinci yakalamada Opus öne gelir (küçültme yok)") {
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(shorts, TAM, null, 0, 10_000))
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(shorts, TAM, shorts, 10_000, 10_800))
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(shorts, TAM, shorts, 10_000, 11_999))
    }

    test("shorts kaçışı: küçük pencerede (PiP) Shorts bulunur ve kapatılır, görünürlük aranmaz") {
        val r = sec(P(YT, PIP, setOf(SHORTS)))
        esit("YouTube Shorts", r?.second?.ad)
        esit(IcerikEylemi.PIP_KAPAT, UygulamaIciKurallar.eylemSec(r!!.second, r.first.durum, null, 0, 10_000))
        // Hemen ardından yine yakalansa da küçük pencere kapatılır (Opus açmak pencereyi kapatmaz).
        esit(IcerikEylemi.PIP_KAPAT, UygulamaIciKurallar.eylemSec(shorts, PIP, shorts, 10_000, 10_100))
    }

    test("shorts kaçışı: odak başka uygulamadayken (Opus/ana ekran) arkadaki küçük pencere yine yakalanır") {
        val r = sec(P("com.miui.home", TAM, emptySet()), P(YT, PIP, setOf(SHORTS)))
        esit(YT, r?.first?.paket)
    }

    test("shorts kaçışı: bölünmüş ekran / yüzen pencerede odaklanıp geri, tekrarında Opus") {
        val r = sec(P("com.whatsapp", TAM, setOf(SHORTS)), P(YT, YAN, setOf(SHORTS)))
        esit(YT, r?.first?.paket)
        esit(IcerikEylemi.ODAKLA_GERI, UygulamaIciKurallar.eylemSec(shorts, YAN, null, 0, 10_000))
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(shorts, YAN, shorts, 10_000, 10_900))
    }

    test("shorts kaçışı: küçük pencere öncelikli, ders yokken hiçbir pencere seçilmez") {
        val tam = P(YT, TAM, setOf(SHORTS)); val pip = P("com.zhiliaoapp.musically", PIP, emptySet())
        esit(pip, sec(tam, pip)?.first)
        esit(null, sec(tam, pip, aktif = false))
    }

    test("shorts kaçışı: normal YouTube videosu küçük pencerede serbest, liste dışı uygulama serbest") {
        esit(null, sec(P(YT, PIP, setOf("$YT:id/watch_player")), P("com.android.chrome", PIP, setOf(SHORTS))))
        esit(null, sec(P(null, PIP, setOf(SHORTS))))
    }

    test("shorts kaçışı: eylemden sonra birkaç saniye artan aralıklarla yeniden taranır, bekleme bundan kısa") {
        val t = UygulamaIciKurallar.TAKIP_MS
        dogru(t.zipWithNext().all { (a, b) -> a < b }, "artan")
        dogru(t.last() >= 3_000, "en az 3 sn izler")
        dogru(UygulamaIciKurallar.BEKLEME_MS < UygulamaIciKurallar.TEKRAR_MS, "bekleme < tekrar penceresi")
    }

    test("shorts ikinci açılış: Opus öne gelemezse (Xiaomi) sıradaki tekrar geri tuşudur, takılmaz") {
        // Gerçek telefon: Shorts 2 sn içinde yeniden açılınca "Opus'u öne getir" deneniyordu; Xiaomi arka plandan
        // açmayı sessizce engelleyince her takip taraması yine öne getirmeyi seçiyor, Shorts açık kalıyordu.
        var onceki: IcerikEylemi? = null
        var oncekiMs = 0L
        var oncekiKural: com.opus.sayac.engel.IcerikKurali? = null
        val eylemler = mutableListOf<IcerikEylemi>()
        var t = 10_000L
        for (adim in 0 until 6) {                       // Shorts her taramada hâlâ ekranda (hiçbir eylem işe yaramadı)
            val e = UygulamaIciKurallar.eylemSec(shorts, TAM, oncekiKural, oncekiMs, t, onceki)
            eylemler += e; onceki = e; oncekiMs = t; oncekiKural = shorts; t += 400
        }
        esit(IcerikEylemi.GERI, eylemler[0])
        esit(IcerikEylemi.OPUS_AC, eylemler[1])
        esit(IcerikEylemi.GERI, eylemler[2])
        dogru(eylemler.count { it == IcerikEylemi.GERI } >= 3, "geri tuşu düzenli denenir")
        dogru(eylemler.zipWithNext().none { (a, b) -> a == IcerikEylemi.OPUS_AC && b == IcerikEylemi.OPUS_AC }, "üst üste öne getirme yok")
    }

    test("shorts ikinci açılış: TikTok (Opus öne gelir kuralı) da yetmezse geri tuşuna düşer") {
        val tiktok = UygulamaIciKurallar.TUMU.first { it.eylem == IcerikEylemi.OPUS_AC }
        val e1 = UygulamaIciKurallar.eylemSec(tiktok, TAM, null, 0, 10_000, null)
        val e2 = UygulamaIciKurallar.eylemSec(tiktok, TAM, tiktok, 10_000, 10_400, e1)
        esit(IcerikEylemi.OPUS_AC, e1)
        esit(IcerikEylemi.GERI, e2)
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(tiktok, TAM, tiktok, 10_400, 10_800, e2))
    }

    test("shorts ikinci açılış: 2 sn sonra yeniden açılan Shorts yine geri tuşuyla kapanır") {
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(shorts, TAM, shorts, 10_000, 10_000 + UygulamaIciKurallar.TEKRAR_MS + 1, IcerikEylemi.OPUS_AC))
        esit(IcerikEylemi.PIP_KAPAT, UygulamaIciKurallar.eylemSec(shorts, PIP, shorts, 10_000, 10_100, IcerikEylemi.OPUS_AC))
    }
}
