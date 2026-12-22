package com.opus.sayac.engel

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolTakvim
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import java.time.OffsetDateTime

/*
 * Saatli engel güvenlik incelemesi (2026-12-12) gerileme testleri. TestKosucu.main çağırır.
 *  1. PC saati ileri / geri alınıp eşitlenince (karar saati PC'ye çekilir) pencere telefonun KENDİ saatine göre sürer,
 *     ertelenen azaltma öne gelmez (EngelHali.kaymaSn, TakvimKurali.birlestir iki saat).
 *  2. Birleşim sürümü (günde 6'dan fazla pencere) kalıcı kayıttan ve PC cevabından düşmez (yoksa önbellek atılırdı).
 *  3. Düşmanca cevap: 2100'den sonraki sürüm anı reddedilir (metin hesapları çökmesin).
 *  4. (tur 7, 03-B1 / 05-B5 / 05-B6) Telefon ve PC saati aynı açılışta birlikte ileri alınsa da kendi saat ileri
 *     kaymaz, PC saati ilk tabandan uzaklaşamaz; saat değiştirilip telefon yeniden başlatılsa da süren pencere
 *     açılıştan geçen süreyle ölçülen kalan süresince sürer; geri alınan saat kendi tabanı son görülen andan geri
 *     götürmez.
 */

private const val CRS = 2                                       // 2026-12-09 Çarşamba
private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun p(g: Int, b: Int, e: Int) = TakvimPenceresi(g, b, e)
private fun cizelge(vararg s: TakvimSurumu) = TakvimCizelgesi(180, s.toList(), "0123456789abcdef", false)
private val CARSAMBA_17_19 = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1020, 1140))))
private const val SAAT = 3600L
private fun ms(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toInstant().toEpochMilli()

fun takvimGuvenlikTestleri() {
    test("takvim güvenlik: PC saati 2 saat ileri alınıp eşitlense de pencere kendi saate göre sürer") {
        // Gerçek (kendi) saat 17:30; karar saati PC'ye çekildi: 19:30. kaymaSn = kendi - karar = -2 saat.
        val h = EngelHali(takvim = CARSAMBA_17_19, kaymaSn = -2 * SAAT)
        dogru(h.etkin(an(9, 19, 30)), "PC saati ileri: pencere bitmemeli")
        esit(an(9, 21), h.bitis(an(9, 19, 30)))                           // kendi 19:00 = karar 21:00
        esit(an(9, 21), h.sonrakiDegisim(an(9, 19, 30)))
        esit(sn(9, 21), h.takvimSiniri(an(9, 19, 30)))                    // alarm kendi saatin sınırına
        dogru(!h.etkin(an(9, 21)))
        // Kayma yokken (eski davranış) aynı karar saatinde pencere bitmiş olurdu
        dogru(!EngelHali(takvim = CARSAMBA_17_19).etkin(an(9, 19, 30)))
    }
    test("takvim güvenlik: PC saati geri alınsa da pencere kendi saate göre başlar") {
        val h = EngelHali(takvim = CARSAMBA_17_19, kaymaSn = 2 * SAAT)   // kendi 17:00, karar 15:00
        esit(sn(9, 15), h.takvimSiniri(an(9, 14, 30)))
        dogru(h.etkin(an(9, 15)), "PC saati geri: pencere kendi 17:00'de açılmalı")
        esit(an(9, 17), h.bitis(an(9, 15, 30)))                           // kendi 19:00 = karar 17:00
    }
    test("takvim güvenlik: PC saati 1 gün ileri + gevşek takvim: azaltma kendi saatin gece yarısından önce işlemez") {
        val kayma = -24 * SAAT                                           // kendi Çar 17:30, karar Per 17:30
        var h = EngelHali(takvim = CARSAMBA_17_19, kaymaSn = kayma)
        val gevsek = TakvimCizelgesi(180, listOf(TakvimSurumu(sn(10, 0), emptyList())), "fedcba9876543210", true)
        h = h.takvimUygula(gevsek, an(10, 17, 30)).temizle(an(10, 17, 30))
        dogru(h.etkin(an(10, 17, 30)), "kendi saat Çarşamba 17:30: pencere sürmeli")
        dogru(h.etkin(an(10, 18, 59)))
        // Kapı: iki saatin gevşetme anlarının geçi (karar Cuma 00:00); ondan sonra gevşek takvim
        esit(sn(11, 0), TakvimKurali.bekleyenAni(h.takvim, sn(10, 17, 30)))
        dogru(!h.copy(kaymaSn = 0).etkin(an(16, 17, 30)), "gelecek hafta gevşek takvim geçerli")
    }
    test("takvim güvenlik: PC saati 1 gün geri + geçmiş tarihli azaltma kendi saate göre hemen işlemez") {
        val kayma = 24 * SAAT                                            // kendi Çar 17:30, karar Sal 17:30
        var h = EngelHali(takvim = CARSAMBA_17_19, kaymaSn = kayma)
        // PC (saati geri) "Çarşamba 00:00'dan itibaren boş" diyor: kendi saatte geçmiş
        val gevsek = TakvimCizelgesi(180, listOf(TakvimSurumu(sn(8, 17, 30), listOf(p(CRS, 1020, 1140))),
            TakvimSurumu(sn(9, 0), emptyList())), "fedcba9876543210", true)
        h = h.takvimUygula(gevsek, an(8, 17, 30)).temizle(an(8, 17, 30))
        dogru(h.etkin(an(8, 17, 30)), "kendi saat Çarşamba 17:30: pencere sürmeli")
        // Kapı kendi saatin gece yarısı (Per 00:00); tek saatle (karar) Çar 00:00 olurdu ve pencere hemen biterdi
        esit(sn(10, 0), TakvimKurali.bekleyenAni(h.takvim, sn(8, 17, 30)))
    }
    test("takvim güvenlik: kendi taban yalnız duvar + PC saati uyuşunca düzelir") {
        val kendi = SaatTabani(an(9, 17).toInstant().toEpochMilli(), 1_000_000L, 5)
        val gecen = 1_060_000L
        val dogruMs = an(9, 17, 1).toInstant().toEpochMilli()
        val ileri = an(9, 19, 1).toInstant().toEpochMilli()
        esit(kendi, GuvenliSaat.kendiTabanGuncelle(kendi, dogruMs, ileri, gecen, 5))     // yalnız PC ileri
        esit(kendi, GuvenliSaat.kendiTabanGuncelle(kendi, ileri, dogruMs, gecen, 5))     // yalnız telefon ileri
        esit(kendi, GuvenliSaat.kendiTabanGuncelle(kendi, dogruMs, dogruMs, gecen, 5))   // zaten doğru
        // Aynı açılışta kendi saat İLERİ çekilmez (geride kalan kendi saat sıkı yöndedir; yeni açılışta düzelir)
        val geride = SaatTabani(an(1, 0).toInstant().toEpochMilli(), 1_000_000L, 5)      // açılışta saat yanlıştı
        esit(geride, GuvenliSaat.kendiTabanGuncelle(geride, dogruMs, dogruMs + 30_000, gecen, 5))
        esit(dogruMs, GuvenliSaat.kendiTabanGuncelle(geride, dogruMs, dogruMs + 30_000, gecen, 6).simdiMs(gecen))
        // İleride kalan kendi saat (ör. son görülen an yüzünden) PC'den alınmış karar saatiyle uyuşan duvara geri çekilir
        val ileride = SaatTabani(an(10, 17).toInstant().toEpochMilli(), 1_000_000L, 5)
        esit(dogruMs, GuvenliSaat.kendiTabanGuncelle(ileride, dogruMs, dogruMs + 30_000, gecen, 5).simdiMs(gecen))
        // Karar saati bu açılışta PC'den alınmadıysa (ikisi de duvar saatinden) geri çekme de yok
        esit(ileride, GuvenliSaat.kendiTabanGuncelle(ileride, dogruMs, dogruMs, gecen, 5, kararPcden = false))
        val karar = GuvenliSaat.pcTabani(ileri, gecen, 5)
        esit(-2 * SAAT, GuvenliSaat.kaymaSn(SaatTabani(dogruMs, gecen, 5), karar))
        esit(0L, GuvenliSaat.kaymaSn(null, karar))
    }
    test("takvim güvenlik: günde 6'dan fazla pencereli birleşim sürümü kayıttan düşmez") {
        val a = (0 until 6).map { p(CRS, 480 + it * 120, 510 + it * 120) }          // 08:00, 10:00, ... 30 dk
        val b = (0 until 6).map { p(CRS, 540 + it * 120, 570 + it * 120) }          // 09:00, 11:00, ...
        val eski = cizelge(TakvimSurumu(sn(1, 0), a))
        // PC sabah azalttı (A yerine B; Perşembe 00:00'dan); telefon ilk kez 23:30'da eşitledi -> kapı Cuma 00:00
        val yeni = cizelge(TakvimSurumu(sn(1, 0), a), TakvimSurumu(sn(10, 0), b))
        val h = EngelHali(takvim = eski).takvimUygula(yeni, an(9, 23, 30))
        dogru(h.takvim!!.surumler.any { s -> s.pencereler.count { it.gun == CRS } > 6 }, "birleşim sürümü oluşmalı")
        esit(h.takvim, TakvimKurali.kayittan(TakvimKurali.kayda(h.takvim!!)))
        esit(h.takvim, EngelHali.kayittan(h.kayda()).takvim)
        // Yeniden açılışta önbellek atılmaz: PC'siz de gelecek Çarşamba B pencereleri uygulanır
        dogru(EngelHali.kayittan(h.kayda()).etkin(an(16, 9, 10)), "önbellek düşmemeli")
        // Kullanıcı girdisi kuralı (günde en çok 6) değişmedi
        dogru(TakvimKurali.dogrula(a + b) != null)
    }
    test("takvim güvenlik: PC'nin günde 6'dan fazla pencereli 'hemen' sürümü cevapta kabul edilir") {
        val pencereler = (0 until 12).joinToString(",") { "[2,${480 + it * 60},${510 + it * 60}]" }
        val c = ProtokolTakvim.takvimCoz(Json.oku("""{"surum":1,"simdi":1,"ofset_dk":180,"surumler":[{"gecerli":5,
            "pencereler":[$pencereler]}],"imza":"0123456789abcdef","gevsetme_izni":false,"kurallar":{}}"""))
        esit(12, c.surumler.single().pencereler.size)
        // Yapıca geçersiz olan yine reddedilir: 15 dk'dan kısa, gün dışı, çok fazla pencere
        val cok = (0 until TakvimKurali.EN_FAZLA_KAYIT_PENCERE + 1).joinToString(",") { "[2,0,60]" }
        for (pp in listOf("[2,1020,1025]", "[7,0,60]", cok)) {
            dogru(runCatching {
                ProtokolTakvim.takvimCoz(Json.oku("""{"surum":1,"ofset_dk":180,"surumler":[{"gecerli":5,"pencereler":[$pp]}],
                    "imza":"0123456789abcdef"}"""))
            }.isFailure, pp.take(40))
        }
    }
    test("takvim güvenlik: düşmanca cevap: 2100 sonrası sürüm anı reddedilir, kayıttan da okunmaz") {
        for (g in listOf("9223372036854775807", "${TakvimKurali.EN_GEC_GECERLI + 1}")) {
            dogru(runCatching {
                ProtokolTakvim.takvimCoz(Json.oku("""{"surum":1,"ofset_dk":180,"surumler":[{"gecerli":$g,"pencereler":[]}],
                    "imza":"0123456789abcdef"}"""))
            }.isFailure, g)
        }
        esit(null, TakvimKurali.kayittan("v1|180|0|0123456789abcdef|9223372036854775807:2-0-60"))
        dogru(TakvimKurali.kayittan("v1|180|0|0123456789abcdef|${TakvimKurali.EN_GEC_GECERLI}:2-0-60") != null)
    }
    test("takvim güvenlik: kenarlar: 24:00'te biten pencere, gece yarısını aşan çift, sınırda biten pencere") {
        val c = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1380, 1440), p(3, 0, 60))))
        dogru(TakvimKurali.aktif(c, sn(9, 23, 59) + 59) != null)
        dogru(TakvimKurali.aktif(c, sn(10, 0)) != null, "Perşembe 00:00 boşluksuz devam")
        dogru(TakvimKurali.aktif(c, sn(10, 1)) == null, "01:00'de biter")
        // 23:30'da Perşembe 00:00–01:00 kaldırılırsa kapı Cuma 00:00: Perşembe penceresi yine geçerli
        val gevsek = cizelge(TakvimSurumu(sn(9, 23, 30), listOf(p(CRS, 1380, 1440))))
        val h = EngelHali(takvim = c).takvimUygula(gevsek, an(9, 23, 30))
        dogru(h.etkin(an(10, 0, 30)))
        dogru(!h.etkin(an(17, 0, 30)))
    }
    test("takvim güvenlik: telefon ve PC saati aynı açılışta birlikte ileri alınıp eşitlense de pencere sürer") {
        // Gerçek saat Çar 17:30, pencere 17:00–19:00; bu açılışta ilk PC tabanı 17:30'da alındı (açılış 7).
        val g0 = 5_000_000L
        val kendi = SaatTabani(ms(9, 17, 30), g0, 7)
        val ilk = GuvenliSaat.pcTabani(ms(9, 17, 30), g0, 7)
        val g1 = g0 + 60_000L                                              // gerçekte 17:31
        val hileli = ms(9, 19, 31)                                          // telefon ve PC 2 saat ileri
        dogru(!GuvenliSaat.pcSaatiKabul(ilk, hileli, g1, 7), "PC saati ilk tabandan 2 saat uzaklaşamaz")
        // PC saati yine de alınsa bile (ör. açılıştaki ilk PC cevabı) kendi saat aynı açılışta ileri çekilmez
        val karar = GuvenliSaat.pcTabani(hileli, g1, 7)
        val kendi2 = GuvenliSaat.kendiTabanGuncelle(kendi, hileli, hileli, g1, 7)
        esit(kendi, kendi2)
        val kayma = GuvenliSaat.kaymaSn(kendi2, karar)
        esit(-2 * SAAT, kayma)
        dogru(EngelHali(takvim = CARSAMBA_17_19, kaymaSn = kayma).etkin(an(9, 19, 31)), "pencere sürmeli")
        // Eski kural (duvar ve karar uyuşunca kendi taban duvara çekilir) kaymayı 0 yapıp pencereyi bitirirdi
        dogru(!EngelHali(takvim = CARSAMBA_17_19).etkin(an(9, 19, 31)))
        // Küçük düzeltme kabul; küçük adımlarla kaydırma birikmez (hep ilk tabana göre)
        dogru(GuvenliSaat.pcSaatiKabul(ilk, ms(9, 17, 31) + 90_000L, g1, 7))
        dogru(!GuvenliSaat.pcSaatiKabul(ilk, ms(9, 17, 32) + 180_000L, g1 + 60_000L, 7))
        dogru(GuvenliSaat.pcSaatiKabul(ilk, ms(9, 17, 30), g1, 7), "PC saati biraz geride: kabul")
        // PC saati geri gitse de kabul (karar saati geride: sıkı yön); kendi saat ilk PC tabanı dışında geri çekilmez
        val geri = ms(9, 14, 31)
        dogru(GuvenliSaat.pcSaatiKabul(ilk, geri, g1, 7))
        esit(kendi, GuvenliSaat.kendiTabanGuncelle(kendi, geri, geri, g1, 7, kararPcden = false))
        dogru(EngelHali(takvim = CARSAMBA_17_19, kaymaSn = 3 * SAAT).etkin(an(9, 14, 31)), "geri: pencere kendi saate göre sürer")
        // Yeni açılışta (ya da ilk taban yokken) ilk PC cevabı serbest
        dogru(GuvenliSaat.pcSaatiKabul(ilk, hileli, 30_000L, 8))
        dogru(GuvenliSaat.pcSaatiKabul(null, hileli, g1, 7))
    }
    test("takvim güvenlik: saat ileri alınıp telefon yeniden başlatılsa da süren pencere kalan süresince sürer") {
        // Çar 17:30, pencere 19:00'a dek: kalan 90 dk, açılış 7'de geçen süre 5_000_000 ms iken kaydedildi.
        val g0 = 5_000_000L
        val pencere = EngelHali(takvim = CARSAMBA_17_19).takvimPenceresi(an(9, 17, 30))!!
        val kalanMs = (pencere.bitSn - sn(9, 17, 30)) * 1000L
        esit(5_400_000L, kalanMs)
        val k0 = GuvenliSaat.kalanUzat(null, kalanMs, g0, 7)!!
        // Saat ileri alındı (10 sn sonra): güncel pencere yok görünür ama kayıt kısalmaz
        val k1 = GuvenliSaat.kalanUzat(k0, 0L, g0 + 10_000L, 7)
        esit(KalanSure(5_390_000L, g0 + 10_000L, 7), k1)
        // Yeniden başlatma (açılış 8, 40 sn geçti), saat 19:05, PC yok: iki taban da 19:05'ten kurulur
        val g = 40_000L
        val taban = GuvenliSaat.tabanSec(SaatTabani(ms(9, 17, 30), g0, 7), 8, g, ms(9, 19, 5))
        val kendi = GuvenliSaat.tabanSec(SaatTabani(ms(9, 17, 30), g0, 7), 8, g, ms(9, 19, 5), ms(9, 17, 30))
        esit(0L, GuvenliSaat.kaymaSn(kendi, taban))
        val simdi = GuvenliSaat.zaman(taban.simdiMs(g), an(9, 0).offset)
        esit(an(9, 19, 5), simdi)
        dogru(!EngelHali(takvim = CARSAMBA_17_19).etkin(simdi), "koruma olmadan pencere biterdi")
        // Kalan süre açılıştan geçen süreyle düşülür (kapalı kalınan süre bilinmez: sıkı yön)
        val kalan = k1!!.simdiKalan(g, 8)
        esit(5_350_000L, kalan)
        val koruma = simdi.plusSeconds(kalan / 1000L)                       // 20:34:10
        val h = EngelHali(takvim = CARSAMBA_17_19, takvimKoruma = koruma)
        dogru(h.etkin(simdi), "saat ileri + yeniden başlatma: pencere sürmeli")
        esit(EngelNedeni.TAKVIM, h.gosterilenNeden(simdi))
        esit(koruma, h.bitis(simdi))
        esit(koruma.toEpochSecond(), h.takvimSiniri(simdi))                 // alarm koruma sonuna
        esit(koruma, h.sonrakiDegisim(simdi))
        dogru(h.etkin(koruma.minusSeconds(1)))
        dogru(!h.etkin(koruma), "kalan süre dolunca biter")
        // Üst sınır: kalan süre en çok 1 gün; kayıt kendini uzatmaz, dolunca silinir
        esit(GuvenliSaat.EN_COK_KALAN_MS, GuvenliSaat.kalanUzat(null, 3 * 86_400_000L, 0L, 1)!!.kalanMs)
        esit(null, GuvenliSaat.kalanUzat(null, 0L, 0L, 1))
        esit(null, GuvenliSaat.kalanUzat(KalanSure(60_000L, 1_000L, 1), 0L, 61_000L, 1))
        esit(40_000L, KalanSure(60_000L, 9_999_999L, 1).simdiKalan(20_000L, 2))
        esit(0L, KalanSure(60_000L, 9_999_999L, 1).simdiKalan(80_000L, 2))
    }
    test("takvim güvenlik: saat geri alınıp telefon yeniden başlatılsa kendi saat son görülen andan geri gitmez") {
        val eski = SaatTabani(ms(9, 17, 30), 5_000_000L, 7)
        val g = 40_000L
        // Çar 17:30'da son görüldü; saat 14:30'a alınıp yeniden başlatıldı (açılış 8)
        val kendi = GuvenliSaat.tabanSec(eski, 8, g, ms(9, 14, 30), ms(9, 17, 30))
        esit(ms(9, 17, 30) + g, kendi.simdiMs(g))
        val karar = GuvenliSaat.tabanSec(eski, 8, g, ms(9, 14, 30))
        val kayma = GuvenliSaat.kaymaSn(kendi, karar)
        esit(3 * SAAT + 40, kayma)
        dogru(EngelHali(takvim = CARSAMBA_17_19, kaymaSn = kayma).etkin(an(9, 14, 30)), "kendi saat 17:30: pencere sürmeli")
        dogru(!EngelHali(takvim = CARSAMBA_17_19).etkin(an(9, 14, 30)))
        // Duvar saati ileride ise duvar; aynı açılışta kayıtlı taban korunur (son an yok sayılır)
        esit(SaatTabani(ms(9, 18), g, 8), GuvenliSaat.tabanSec(null, 8, g, ms(9, 18), ms(9, 17, 30)))
        esit(eski, GuvenliSaat.tabanSec(eski, 7, 5_100_000L, ms(9, 14, 30), ms(9, 20)))
    }
}
