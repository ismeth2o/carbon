package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Durtu
import com.opus.sayac.veri.DurtuAyna
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.DurtuSonucu
import com.opus.sayac.veri.durtuEtiketi
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime

/* Aşama 3 ortak sözleşmesi: veri/Durtu.kt (dürtü günlüğü + haftalık ayna hesapları). */
private val IST: ZoneId = ZoneId.of("Europe/Istanbul")
private fun ms(t: String): Long = ZonedDateTime.of(java.time.LocalDateTime.parse(t), IST).toInstant().toEpochMilli()

internal fun durtuTestleri() {
    test("dürtü: etiket yalnız bilinen dört değer") {
        esit("youtube", durtuEtiketi("com.google.android.youtube"))
        esit("tiktok", durtuEtiketi("com.zhiliaoapp.musically"))
        esit("diger", durtuEtiketi("com.ornek.oyun"))
        esit("diger", durtuEtiketi(null))
    }
    test("dürtü: 30 sn içinde aynı uygulama birleşir, kalıcı yazılır") {
        var t = ms("2026-12-12T22:10:00")
        val dosya = BellekMetinDosyasi()
        val g = DurtuGunlugu(dosya) { t }
        val a = g.ekle("youtube")
        t += 10_000
        esit(a, g.ekle("youtube"))
        t += 25_000
        g.ekle("youtube")
        esit(2, g.hepsi().size)
        g.sonuclandir(a.zamanMs, DurtuSonucu.DERSE_DONDU)
        g.sonuclandir(a.zamanMs, DurtuSonucu.ERTELEDI)              // derse dönüş geri alınmaz
        val yeni = DurtuGunlugu(dosya) { t }
        esit(listOf(DurtuSonucu.DERSE_DONDU, DurtuSonucu.ENGELDE), yeni.hepsi().map { it.sonuc })
    }
    test("dürtü: bozuk dosya boş başlar, bilinmeyen etiket diger olur") {
        esit(0, DurtuGunlugu(BellekMetinDosyasi("{bozuk")).hepsi().size)
        esit(listOf("diger"), DurtuGunlugu(BellekMetinDosyasi("[[5,\"x\",\"engelde\"]]")).hepsi().map { it.uygulama })
    }
    test("dürtü: 35 günden eski kayıt budanır") {
        var t = ms("2026-11-01T10:00:00")
        val g = DurtuGunlugu(BellekMetinDosyasi()) { t }
        g.ekle("youtube")
        t = ms("2026-12-12T10:00:00")
        g.ekle("tiktok")
        esit(listOf("tiktok"), g.hepsi().map { it.uygulama })
    }
    test("ayna: 7×24 ısı, en zor saat ve cümle") {
        val k = listOf(
            Durtu(ms("2026-12-12T22:05:00"), "youtube"),
            Durtu(ms("2026-12-12T22:40:00"), "youtube", DurtuSonucu.DERSE_DONDU),
            Durtu(ms("2026-12-10T22:15:00"), "tiktok"),
            Durtu(ms("2026-12-06T09:00:00"), "youtube"),          // 6 gün önce: içeride
            Durtu(ms("2026-12-05T09:00:00"), "youtube"),          // 7 gün önce: dışarıda
        )
        val bugun = LocalDate.parse("2026-12-12")
        val isi = DurtuAyna.isi(k, bugun, IST)
        esit(7, isi.size)
        esit(2, isi[6][22]); esit(1, isi[4][22]); esit(1, isi[0][9])
        esit(22, DurtuAyna.enZorSaat(isi))
        val o = DurtuAyna.ozet(k, bugun, IST)
        esit(4, o.toplam); esit(1, o.derseDonen); esit(3, o.engelde)
        dogru(DurtuAyna.cumle(o).contains("22–23"), DurtuAyna.cumle(o))
        esit(null, DurtuAyna.enZorSaat(Array(7) { IntArray(24) }))
    }
}
