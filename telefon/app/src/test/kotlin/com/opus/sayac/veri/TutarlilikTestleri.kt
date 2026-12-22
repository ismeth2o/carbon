package com.opus.sayac.veri

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import java.time.OffsetDateTime

/*
 * Aynı kavramı iki yerde kullanan kodun tutarlılığı: süreç kapanışının "kullanıcı durdurdu" sayılması hem ders sayacında
 * hem engel kırılma defterinde tek kuraldan ([kapanislariSinifla]) gelir.
 */

private val T0 = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")

fun tutarlilikTestleri() {
    val guncellemeMs = T0.toInstant().toEpochMilli()
    val ham = listOf(
        HamKapanis(guncellemeMs - 10_000, kullaniciIstedi = true, paketGuncellendi = false, aciklama = "from pid 12"),
        HamKapanis(guncellemeMs + 3_600_000, kullaniciIstedi = true, paketGuncellendi = false, aciklama = "MIUI SecurityCenter clean"),
        HamKapanis(guncellemeMs + 7_200_000, kullaniciIstedi = true, paketGuncellendi = false, aciklama = "from pid 4321"),
        HamKapanis(guncellemeMs + 8_000_000, kullaniciIstedi = false, paketGuncellendi = true, aciklama = null),
        HamKapanis(guncellemeMs + 9_000_000, kullaniciIstedi = false, paketGuncellendi = false, aciklama = "low memory"),
    )

    test("kapanış sınıflandırması: güncelleme anı, üretici temizleyicisi ve bellek kapanışı kullanıcı durdurması değil") {
        val s = kapanislariSinifla(ham, guncellemeMs)
        esit(listOf(false, false, true, false, false), s.map { it.kullaniciDurdurdu })
        esit(ham.map { it.zamanMs }, s.map { it.zamanMs })
        // Tek tek karar ile toplu sınıflandırma aynı.
        esit(ham.map { kullaniciKapanisiMi(it.kullaniciIstedi, it.paketGuncellendi, it.aciklama, it.zamanMs, guncellemeMs) },
            s.map { it.kullaniciDurdurdu })
    }

    test("engel defteri yalnız sayacın da kullanıcı durdurması saydığı kapanışı ZORLA_DURDURMA yazar") {
        // Önceki açılışta işlenmiş son kapanış: bütün örnekler ondan sonra.
        val defter = EngelOlayDefteri(BellekDepolama(mapOf(EngelOlayDefteri.SON_ZORLA to (guncellemeMs - 100_000).toString())))
        val kapanislar = kapanislariSinifla(ham, guncellemeMs)
        val n = defter.zorlaDurdurmalariIsle(kapanislar, { true }, { ms ->
            OffsetDateTime.ofInstant(java.time.Instant.ofEpochMilli(ms), T0.offset) to EngelNedeni.ELLE })
        esit(1, n)
        val olaylar = defter.olaylar()
        esit(listOf(EngelOlayiTuru.ZORLA_DURDURMA), olaylar.map { it.tur })
        esit(guncellemeMs + 7_200_000, olaylar.single().an.toInstant().toEpochMilli())
        // Sayacın kullandığı küme ile defterin yazdığı an aynı.
        esit(kapanislar.filter { it.kullaniciDurdurdu }.map { it.zamanMs }, olaylar.map { it.an.toInstant().toEpochMilli() })
    }

    test("güncelleme anı bilinmiyorsa yalnız açıklama izleri ayıklanır") {
        val s = kapanislariSinifla(ham, null)
        esit(listOf(true, false, true, false, false), s.map { it.kullaniciDurdurdu })
        dogru(s.none { it.kullaniciDurdurdu && "MIUI" in (ham.first { h -> h.zamanMs == it.zamanMs }.aciklama ?: "") })
    }
}
