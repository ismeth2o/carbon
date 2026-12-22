package com.opus.sayac.engel

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolTakvim
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.engel.engelKartMetni
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import java.time.OffsetDateTime

/*
 * Saatli engel (takvim): saf kurallar (PC services/takvim_engel_servisi.py ile aynı aritmetik), engel hâli, kesinlik
 * (azaltma ertelenir, saat geri/ileri alınsa da engel sürer, telefon çevrimdışıyken de çalışır, telefon yazımı hemen
 * gevşetemez), kalıcı kayıt ve protokol. TestKosucu.main çağırır.
 */

private const val CRS = 2                                       // 2026-12-09 Çarşamba
private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun p(g: Int, b: Int, e: Int) = TakvimPenceresi(g, b, e)
private fun cizelge(vararg s: TakvimSurumu) = TakvimCizelgesi(180, s.toList(), "0123456789abcdef", false)
private val CARSAMBA_17_19 = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1020, 1140))))

fun takvimEngelTestleri() {
    test("takvim: gün aritmetiği ve gevşetme anı PC ile aynı") {
        val o = 180 * 60L
        esit(0, TakvimKurali.haftaGunu(TakvimKurali.gunIndeksi(sn(7, 12), o)))           // 7 Aralık Pazartesi
        esit(CRS, TakvimKurali.haftaGunu(TakvimKurali.gunIndeksi(sn(9, 0), o)))
        esit(6, TakvimKurali.haftaGunu(TakvimKurali.gunIndeksi(sn(13, 23, 59), o)))
        esit(sn(10, 0), TakvimKurali.gevsetmeAni(sn(9, 15), o))
        esit(sn(11, 0), TakvimKurali.gevsetmeAni(sn(9, 23, 30), o))                       // en az 1 saat sonra
        esit(sn(10, 0), TakvimKurali.gevsetmeAni(sn(9, 23, 0), o))
    }
    test("takvim: normalleştirme birleştirir, doğrulama kuralları") {
        esit(listOf(p(0, 600, 660), p(CRS, 1020, 1140)),
            TakvimKurali.normallestir(listOf(p(CRS, 1080, 1140), p(CRS, 1020, 1080), p(0, 600, 660))))
        esit(null, TakvimKurali.dogrula(listOf(p(1, 1320, 1440))))
        dogru(TakvimKurali.dogrula(listOf(p(CRS, 1020, 1030)))!!.contains("15 dakika"))
        dogru(TakvimKurali.dogrula(listOf(p(CRS, 1020, 1000))) != null)
        dogru(TakvimKurali.dogrula((0 until 7).map { p(CRS, it * 60, it * 60 + 30) })!!.contains("en çok 6"))
        dogru(TakvimKurali.dogrula(listOf(p(7, 0, 60))) != null)
    }
    test("takvim: süren pencere, sınırlar ve Türkçe metinler") {
        val c = CARSAMBA_17_19
        esit(null, TakvimKurali.aktif(c, sn(9, 16, 59)))
        esit(sn(9, 19), TakvimKurali.aktif(c, sn(9, 17, 30))!!.bitSn)
        esit(null, TakvimKurali.aktif(c, sn(9, 19)))
        esit(sn(9, 17), TakvimKurali.sonrakiSinir(c, sn(9, 10)))
        esit(sn(9, 19), TakvimKurali.sonrakiSinir(c, sn(9, 17, 30)))
        esit(sn(16, 17), TakvimKurali.sonrakiSinir(c, sn(9, 19)))
        esit("Saatli engel: 17:00–19:00 arası açık", TakvimKurali.durumMetni(c, sn(9, 17, 5)))
        esit("Saatli engel 17:00'de açılacak", TakvimKurali.durumMetni(c, sn(9, 10)))
        esit(null, TakvimKurali.durumMetni(c, sn(9, 20)))                                // 24 saatten uzak
        esit("Saatli engel Çarşamba 17:00'de açılacak", TakvimKurali.siradakiMetni(c, sn(9, 20)))
        esit("16:30'da", TakvimKurali.saatte(990)); esit("13:00'te", TakvimKurali.saatte(780))
        esit("Hafta içi · 17:00–19:00", TakvimKurali.satirlar((0..4).map { p(it, 1020, 1140) }).single().metin)
        esit("Sal–Per, Cmt", TakvimKurali.gunMetni(listOf(1, 2, 3, 5)))
        esit("yarından itibaren", TakvimKurali.zamanMetni(sn(10, 0), sn(9, 15), 180))
    }
    test("takvim: düzenleyici ekle / kaldır") {
        val e = TakvimKurali.ekle(emptyList(), listOf(0, 1), 1020, 0)                    // bitiş 00:00 = 24:00
        esit(listOf(p(0, 1020, 1440), p(1, 1020, 1440)), e)
        val s = TakvimKurali.satirlar(e).single()
        esit(emptyList<TakvimPenceresi>(), TakvimKurali.kaldir(e, s))
        dogru(TakvimKurali.gevsetirMi(cizelge(TakvimSurumu(sn(1, 0), e)), emptyList(), sn(9, 10)))
        dogru(!TakvimKurali.gevsetirMi(cizelge(TakvimSurumu(sn(1, 0), e)), e + p(2, 600, 700), sn(9, 10)))
    }
    test("takvim: PC'siz (çevrimdışı) pencere gelince engel kendiliğinden açılır, telefondan kapatılamaz") {
        val h = EngelHali(takvim = CARSAMBA_17_19)                                       // PC kirası yok
        dogru(!h.etkin(an(9, 16, 59)))
        esit(an(9, 17), h.sonrakiDegisim(an(9, 10)))
        dogru(h.etkin(an(9, 17, 0)))
        esit(an(9, 19), h.bitis(an(9, 17, 30)))
        esit(EngelNedeni.TAKVIM, h.gosterilenNeden(an(9, 17, 30)))
        dogru(!h.dersSuruyor(an(9, 17, 30)))
        dogru(h.durdur().etkin(an(9, 17, 30)), "anahtar saatli engeli kapatmamalı")
        dogru(h.durdur(EngelNedeni.TAKVIM).etkin(an(9, 17, 30)))
        dogru(h.durdur(EngelNedeni.ELLE).etkin(an(9, 17, 30)))
        esit(h, h.baslat(EngelNedeni.TAKVIM, null))
        esit(an(9, 19), h.sonrakiDegisim(an(9, 17, 30)))
        dogru(!h.etkin(an(9, 19)))
        val d = durumHesapla(true, false, false, h, an(9, 17, 30))
        esit(EngelDurumu.Hazir(true, an(9, 19), EngelNedeni.TAKVIM), d)
        esit("Saatli engel açık", engelKartMetni(d, an(9, 18)).first)
        // Shorts / Reels engeli de açık (VPN izni yok / Özel DNS olsa da)
        dogru(UygulamaIciKurallar.aktifMi(false, h.etkin(an(9, 17, 30)), false))
        esit("Saatli engel açık: YouTube Shorts şimdilik kapalı", UygulamaIciKurallar.uyariMetni("YouTube Shorts", true))
    }
    test("takvim: alanlar = liste + son PC listesi (kira bitmiş olsa da) pencere içinde") {
        val pc = EngelBilgisi(false, null, null, listOf(com.opus.sayac.veri.EngelSitesi("reddit", listOf("reddit.com"), null)),
            emptyList(), "1")
        val h = EngelHali(yerelListe = setOf("x.com"), takvim = CARSAMBA_17_19).pcUygula(pc, an(9, 10))
        esit(setOf("x.com"), h.alanlar(an(9, 10)))
        esit(setOf("x.com", "reddit.com"), h.alanlar(an(9, 17, 30)))
    }
    test("takvim kesinlik: saat geri alınsa (ilk sürümden önce) da en eski takvim uygulanır") {
        val h = EngelHali(takvim = CARSAMBA_17_19)
        dogru(h.etkin(an(2, 17, 30)), "saat bir hafta geri: yine engelli")
        dogru(h.etkin(an(9, 17, 30).minusWeeks(52)))
    }
    test("takvim kesinlik: telefon saati ileri / geri alınsa da güvenli saat pencereyi kaçırmaz") {
        // Taban pencere içinde alındı; duvar saati sonra değişse de (aynı açılış) kayıtlı taban korunur.
        val taban = SaatTabani(an(9, 17, 30).toInstant().toEpochMilli(), 1_000_000L, 5)
        val ileri = GuvenliSaat.tabanSec(taban, 5, 1_060_000L, an(9, 23).toInstant().toEpochMilli())
        val geri = GuvenliSaat.tabanSec(taban, 5, 1_060_000L, an(9, 9).toInstant().toEpochMilli())
        val h = EngelHali(takvim = CARSAMBA_17_19)
        for (t in listOf(ileri, geri)) {
            val simdi = GuvenliSaat.zaman(t.simdiMs(1_060_000L), java.time.ZoneOffset.ofHours(3))
            esit(an(9, 17, 31), simdi)
            dogru(h.etkin(simdi))
        }
    }
    test("takvim kesinlik: PC'den gelen azaltma telefonda en erken gece yarısında geçerli olur") {
        val h = EngelHali(takvim = CARSAMBA_17_19)
        // PC saati ileri alınmış: azaltma "şimdi"den geçerli görünüyor (gecerli = telefonun 17:30'u).
        val gevsek = TakvimCizelgesi(180, listOf(TakvimSurumu(sn(9, 17, 30), emptyList())), "fedcba9876543210", true)
        val y = h.takvimUygula(gevsek, an(9, 17, 30))
        dogru(y.etkin(an(9, 18, 59)), "bugünkü pencere sürmeli")
        dogru(!y.etkin(an(16, 17, 30)), "gelecek hafta kalkmalı")
        esit(sn(10, 0), TakvimKurali.bekleyenAni(y.takvim, sn(9, 17, 30)))
        // 23:30'da gelen azaltma: kapı bir sonraki gece yarısı değil, ondan sonraki (en az 1 saat)
        val per = EngelHali(takvim = cizelge(TakvimSurumu(sn(1, 0), listOf(p(3, 0, 120)))))
        val y2 = per.takvimUygula(TakvimCizelgesi(180, emptyList(), "", false), an(9, 23, 30))
        dogru(y2.etkin(an(10, 1)), "Perşembe 00:00–02:00 hâlâ engelli")
        dogru(!y2.etkin(an(17, 1)))
    }
    test("takvim kesinlik: artırma hemen geçerli, telefon yazımının cevabı hemen gevşetemez") {
        val h = EngelHali(takvim = CARSAMBA_17_19)
        val uzun = TakvimCizelgesi(180, listOf(TakvimSurumu(sn(9, 17, 30), listOf(p(CRS, 1020, 1260)))), "", false)
        dogru(h.takvimUygula(uzun, an(9, 17, 30)).etkin(an(9, 20)), "uzatma hemen")
        // Telefon yazdı, PC "ertelendi" dedi: şimdi = birleşim, yarın = boş.
        val cevap = ProtokolTakvim.takvimSonucuCoz(Json.oku("""{"tamam":true,"kod":"ertelendi","mesaj":"m","gecerli":${sn(10, 0)},
            "takvim":{"surum":1,"simdi":${sn(9, 17, 30)},"ofset_dk":180,"surumler":[{"gecerli":${sn(9, 17, 30)},
            "pencereler":[[2,1020,1140]]},{"gecerli":${sn(10, 0)},"pencereler":[]}],"imza":"0123456789abcdef",
            "gevsetme_izni":true,"kurallar":{"en_kisa_dk":15,"gunluk_en_fazla":6,"bekleme_dk":60}}}"""))
        esit("ertelendi", cevap.kod)
        val y = h.takvimUygula(cevap.takvim!!, an(9, 17, 30))
        dogru(y.etkin(an(9, 18, 30)))
        dogru(!y.etkin(an(16, 17, 30)))
        // Kötü niyetli / bozuk cevap (gecerli = şimdi, boş) da hemen gevşetemez
        val kotu = TakvimCizelgesi(180, listOf(TakvimSurumu(0, emptyList())), "", true)
        dogru(h.takvimUygula(kotu, an(9, 17, 30)).etkin(an(9, 18, 30)))
    }
    test("takvim: art arda eşitleme kapıyı ötelemez (azaltma bir kez gecikir, sonra geçerli)") {
        var h = EngelHali(takvim = CARSAMBA_17_19)
        val bos = TakvimCizelgesi(180, listOf(TakvimSurumu(sn(9, 10), emptyList())), "", true)
        h = h.takvimUygula(bos, an(9, 10)).temizle(an(9, 10))
        h = h.takvimUygula(bos, an(9, 22)).temizle(an(9, 22))
        esit(sn(10, 0), TakvimKurali.bekleyenAni(h.takvim, sn(9, 22)))      // kapı 22:00'de ötelenmedi
        h = h.takvimUygula(bos, an(10, 9)).temizle(an(10, 9))
        dogru(!h.etkin(an(16, 17, 30)))
        dogru(h.takvim!!.surumler.size <= 2)
    }
    test("takvim: kalıcı kayıt gidip gelir; bozuk kayıt yok sayılır") {
        val c = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1020, 1140))), TakvimSurumu(sn(10, 0), emptyList()))
        esit(c, TakvimKurali.kayittan(TakvimKurali.kayda(c)))
        val h = EngelHali(takvim = c)
        esit(h, EngelHali.kayittan(h.kayda()))
        esit(null, TakvimKurali.kayittan("v1|180|0|x|5:9-0-60"))
        esit(null, TakvimKurali.kayittan("bozuk"))
        esit(null, EngelHali.kayittan(mapOf("takvim" to "v2|")).takvim)
    }
    test("takvim protokolü: GET çözülür, kurala uymayan reddedilir, gövde yalnız iki anahtar") {
        val c = ProtokolTakvim.takvimCoz(Json.oku("""{"surum":1,"simdi":1,"ofset_dk":180,"surumler":[{"gecerli":5,
            "pencereler":[[2,1080,1140],[2,1020,1080]]}],"imza":"0123456789abcdef","gevsetme_izni":false,"kurallar":{}}"""))
        esit(listOf(p(CRS, 1020, 1140)), c.surumler.single().pencereler)
        for (kotu in listOf(
            """{"surum":2,"ofset_dk":180,"surumler":[],"imza":"0123456789abcdef"}""",
            """{"surum":1,"ofset_dk":180,"surumler":[{"gecerli":5,"pencereler":[[2,1020,1025]]}],"imza":"0123456789abcdef"}""",
            """{"surum":1,"ofset_dk":180,"surumler":[{"gecerli":5,"pencereler":[[9,0,60]]}],"imza":"0123456789abcdef"}""",
            """{"surum":1,"ofset_dk":180,"surumler":[],"imza":"XYZ"}""",
            """{"surum":1,"ofset_dk":9999,"surumler":[],"imza":"0123456789abcdef"}""",
        )) {
            dogru(runCatching { ProtokolTakvim.takvimCoz(Json.oku(kotu)) }.isFailure, kotu)
        }
        esit("""{"pencereler":[[2,1020,1140]],"imza":"0123456789abcdef"}""",
            String(ProtokolTakvim.takvimGovdesi(listOf(p(CRS, 1080, 1140), p(CRS, 1020, 1080)), "0123456789abcdef")))
        esit(EngelNedeni.TAKVIM, Protokol.engelBilgisiCoz(Json.oku("""{"etkin":true,"neden":"takvim","liste":[]}""")).neden)
    }
    test("takvim: PC takvim kirası (neden takvim) telefondan kapanmaz, ders sayılmaz") {
        val b = EngelBilgisi(true, EngelNedeni.TAKVIM, an(9, 17, 33), emptyList(), emptyList(), "1")
        val h = EngelHali().tazePcUygula(b, an(9, 17, 30))
        dogru(h.durdur().etkin(an(9, 17, 31)))
        dogru(!h.dersSuruyor(an(9, 17, 31)))
        esit(EngelNedeni.TAKVIM, h.gosterilenNeden(an(9, 17, 31)))
    }
}
