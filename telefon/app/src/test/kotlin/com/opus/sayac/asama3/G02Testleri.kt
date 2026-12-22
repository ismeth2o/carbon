package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.engel.EngelHali
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Aşama 3 güvenlik taraması G02: telefon acil hak ve saatli engel kararı (veri/AcilHak.kt, veri/TakvimEngel.kt,
 * engel/EngelKarari.kt). Saldırgan kullanıcının kendi dürtüsü: PC / telefon saatini ileri-geri almak, yeniden
 * başlatmak, Wi-Fi'ı kapatmak.
 */

private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun tarih(gun: Int) = LocalDate.of(2026, 12, gun)
private const val SAAT = 3600L

/** Her gün 17:00–19:00. */
private fun cizelge(acil: AcilHak?, gecti: Long? = null) = TakvimCizelgesi(
    180, listOf(TakvimSurumu(sn(1, 0), (0..6).map { TakvimPenceresi(it, 1020, 1140) })), "0123456789abcdef", true, acil, gecti,
)

internal fun g02Testleri() {
    test("G02: PC saati ileri alınıp verilen yarının acil hakkı telefonda önbelleğe girmez (yarın çevrimdışı kalkmaz)") {
        // 9 Aralık 20:00. PC saati 10 Aralık'a alınmış; karar saati PC'ye çekildi, telefonun kendi saati 9 Aralık.
        val h = EngelHali(takvim = cizelge(AcilHak(1, null)), kaymaSn = -24 * SAAT)
            .takvimUygula(cizelge(AcilHak(0, tarih(10))), an(10, 20))
        esit(AcilHak(1, null), h.takvim?.acil)
        // ertesi gün (10 Aralık) PC'ye ulaşılamıyor: saatli engel sürer
        dogru(EngelHali(takvim = h.takvim).etkin(an(10, 17, 30)), "yarının hakkı önceden alınmamalı")
        // telefon saati de 10 Aralık'a alınıp yeniden başlatılsa (iki saat 10 Aralık) yine sürer, koruma da susmaz
        dogru(EngelHali(takvim = h.takvim, takvimKoruma = an(10, 19)).etkin(an(10, 17, 30)))
        // telefonun iki saati de ilerideyken gelen alan da alınmaz (erken saat esas)
        val h2 = EngelHali(takvim = cizelge(null), kaymaSn = 24 * SAAT).takvimUygula(cizelge(AcilHak(0, tarih(10))), an(9, 20))
        esit(null, h2.takvim?.acil)
    }
    test("G02: dünkü acil hak, PC + telefon saati birlikte geri alınıp yeniden başlatılınca bugünü kaldırmaz") {
        var h = EngelHali(takvim = cizelge(AcilHak(0, tarih(9))))
        dogru(!h.etkin(an(9, 17, 30)), "bugün kalkar (meşru kullanım)")
        h = h.temizle(an(9, 23, 59))
        esit(null, h.takvim?.acilGectiGun)                                   // gün bitmeden işaretlenmez
        h = h.temizle(an(10, 0, 0))                                         // gece yarısı alarmı: kendi saat 10 Aralık
        esit(tarih(9).toEpochDay(), h.takvim?.acilGectiGun)
        // kalıcı kayıttan geri gelir (yeniden başlatma)
        val geri = EngelHali.kayittan(h.kayda())
        esit(h.takvim, geri.takvim)
        // 10 Aralık'ta iki saat de 9 Aralık'a çekildi: pencere ve kalıcı koruma sürer
        dogru(EngelHali(takvim = geri.takvim).etkin(an(9, 17, 30)), "dünkü hak tekrar kullanılmamalı")
        dogru(EngelHali(takvim = geri.takvim, takvimKoruma = an(9, 19)).etkin(an(9, 17, 30)))
        dogru(!AcilKurali.bugunKalkti(geri.takvim, sn(9, 17, 30)))
        // PC'nin sonraki cevabı yine 9 Aralık'ı bildirse de işaret kalır (yalnız büyür)
        val pc = geri.takvimUygula(cizelge(AcilHak(0, tarih(9))), an(9, 17, 30))
        esit(tarih(9).toEpochDay(), pc.takvim?.acilGectiGun)
        dogru(pc.etkin(an(9, 17, 31)))
        // kendi saat geride (karar saati gece yarısını geçmiş, kendi geçmemiş): işaretlenmez, meşru gün kısalmaz
        esit(null, EngelHali(takvim = cizelge(AcilHak(0, tarih(9))), kaymaSn = -2 * SAAT).temizle(an(10, 1)).takvim?.acilGectiGun)
    }
    test("G02: yeni günün acil hakkı yine çalışır; gece yarısı payı; kayıt biçimi") {
        val dun = cizelge(AcilHak(0, tarih(9)), gecti = tarih(9).toEpochDay())
        val h = EngelHali(takvim = dun).takvimUygula(cizelge(AcilHak(0, tarih(10))), an(10, 17, 30))
        dogru(!h.etkin(an(10, 17, 31)), "10 Aralık'ın hakkı kalkmalı")
        dogru(h.etkin(an(11, 17, 30)), "ertesi gün döner")
        // PC gece yarısını 1 dk geçmiş, telefon 1 dk geride: hak alınır (en çok 2 dk pay)
        esit(AcilHak(0, tarih(10)), TakvimKurali.birlestir(cizelge(null), cizelge(AcilHak(0, tarih(10))), sn(9, 23, 59)).acil)
        esit(null, TakvimKurali.birlestir(cizelge(null), cizelge(AcilHak(0, tarih(10))), sn(9, 23, 50)).acil)
        // gün yoksa (hak hiç kullanılmamış) ve geçmiş gün her zaman alınır
        esit(AcilHak(1, null), TakvimKurali.birlestir(null, cizelge(AcilHak(1, null)), sn(9, 12)).acil)
        esit(AcilHak(1, tarih(3)), TakvimKurali.birlestir(null, cizelge(AcilHak(1, tarih(3))), sn(9, 12)).acil)
        // kayıt: işaret gidip gelir; eski iki parçalı biçim okunur; bozuk işaret acili düşürür (engel daha sıkı)
        esit(dun, TakvimKurali.kayittan(TakvimKurali.kayda(dun)))
        val k = TakvimKurali.kayda(dun)
        dogru(k.contains("|0,2026-12-09,${tarih(9).toEpochDay()}|"), k)
        esit(cizelge(AcilHak(0, tarih(9))), TakvimKurali.kayittan(k.replace(",${tarih(9).toEpochDay()}|", "|")))
        esit(cizelge(null), TakvimKurali.kayittan(k.replace(",${tarih(9).toEpochDay()}|", ",-5|")))
        esit(cizelge(null), TakvimKurali.kayittan(k.replace(",${tarih(9).toEpochDay()}|", ",99999999|")))
    }
}
