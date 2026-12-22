package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.engel.DurtuOlayi
import com.opus.sayac.engel.DurtuSinyali
import com.opus.sayac.engel.UygulamaIciKurallar
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.DurtuKartKurali
import com.opus.sayac.ui.ana.DurtuSayacEylemi
import com.opus.sayac.ui.ana.DurtuSecimi
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.Durtu
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.DurtuSonucu
import com.opus.sayac.veri.durtuEtiketi
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId

/* Aşama 3, A1 işinin birim testleri (TestKosucu bunu çağırır). Bu dosya yalnız A1 işine aittir. */
private val K = DurtuKartKurali
private fun olay(zaman: Long, an: Long, sonuc: DurtuSonucu = DurtuSonucu.ENGELDE, uyg: String = "youtube") =
    DurtuOlayi(Durtu(zaman, uyg, sonuc), an)

internal fun a1Testleri() {
    test("A1 kart: yalnız görünürken, son 20 sn içindeki ve kapatılmamış dürtüde açılır") {
        val o = olay(zaman = 1_000, an = 50_000)
        esit(false, K.acilsin(null, null, 50_000, gorunur = true))
        esit(true, K.acilsin(o, null, 50_000, gorunur = true))
        esit(true, K.acilsin(o, null, 69_999, gorunur = true))
        esit(false, K.acilsin(o, null, 70_000, gorunur = true))           // 20 sn geçti
        esit(false, K.acilsin(o, null, 55_000, gorunur = false))          // Opus önde değil
        esit(false, K.acilsin(o, 1_000L, 55_000, gorunur = true))         // bu dürtünün kartı kapatıldı
        esit(true, K.acilsin(o, 999L, 55_000, gorunur = true))            // başka dürtü kapatılmıştı
        esit(false, K.acilsin(o, null, 49_000, gorunur = true))           // ileri tarihli an açtırmaz
        esit(false, K.acilsin(olay(1_000, 50_000, DurtuSonucu.DERSE_DONDU), null, 51_000, gorunur = true))
        esit(false, K.acilsin(olay(1_000, 50_000, DurtuSonucu.ERTELEDI), null, 51_000, gorunur = true))
    }
    test("A1 kart: 20 sn zaman aşımı ve geri sayım") {
        esit(false, K.zamanAsimi(10_000, 10_000))
        esit(false, K.zamanAsimi(10_000, 29_999))
        esit(true, K.zamanAsimi(10_000, 30_000))
        esit(true, K.zamanAsimi(10_000, 9_000))                           // tekdüze saat geri: kapanır
        esit(20, K.kalanSn(10_000, 10_000))
        esit(20, K.kalanSn(10_000, 10_001))
        esit(1, K.kalanSn(10_000, 29_500))
        esit(0, K.kalanSn(10_000, 31_000))
        esit(20, K.kalanSn(10_000, 5_000))
    }
    test("A1 kart: günün 3. dürtüsünden sonra kısalır") {
        esit(false, K.kisa(1))
        esit(false, K.kisa(3))
        esit(true, K.kisa(4))
        esit("Bugün 4. deneme", K.denemeMetni(4))
        esit("Bugün 1. deneme", K.denemeMetni(0))
    }
    test("A1 kart: başlık uygulama etiketinden") {
        esit("Shorts şimdilik kapalı.", K.baslik("youtube"))
        esit("Reels şimdilik kapalı.", K.baslik("instagram"))
        esit("TikTok şimdilik kapalı.", K.baslik("tiktok"))
        esit("Bu uygulama şimdilik kapalı.", K.baslik("diger"))
        esit("Bu uygulama şimdilik kapalı.", K.baslik("bilinmeyen"))
    }
    test("A1 servis: engellenen her paket bilinen etikete düşer (ReVanced özgün paketle)") {
        for (k in UygulamaIciKurallar.TUMU) {
            val e = durtuEtiketi(k.kaynakPaketi ?: k.paket)
            // Tarayıcı kuralı birden çok siteyi kapsar: dürtü "diger" etiketiyle ("Bu uygulama") yazılır.
            if (k.adresKurali) { esit("diger", e); continue }
            dogru(e != "diger", "${k.paket} -> $e")
            val ad = when {
                k.ad.startsWith("YouTube") -> "Shorts"
                k.ad.startsWith("Instagram") -> "Reels"
                else -> "TikTok"
            }
            esit(ad, K.uygulamaAdi(e))
        }
    }
    test("A1 kart: bugün kalan hedef") {
        esit(null, K.kalanHedefSn(0, 1200))
        esit(5100L, K.kalanHedefSn(7200, 2100))
        esit(0L, K.kalanHedefSn(3600, 4000))
    }
    test("A1 kart: ders sayaçtaki, yoksa son seçilen, yoksa ilk") {
        val mat = Ders(1, "Matematik", "#35C987")
        val fiz = Ders(2, "Fizik", "#35C987")
        val l = listOf(mat, fiz)
        esit(fiz, K.ders(l, fiz, 1))
        esit(fiz, K.ders(l, null, 2))
        esit(mat, K.ders(l, null, 99))
        esit(mat, K.ders(l, null, null))
        esit(null, K.ders(emptyList(), null, 1))
        esit("5 dk başla · Fizik", K.birincilEtiket(duruyor = true, dersAdi = "Fizik"))
        esit("Derse dön · Fizik", K.birincilEtiket(duruyor = false, dersAdi = "Fizik"))
        esit("5 dk başla", K.birincilEtiket(duruyor = true, dersAdi = null))
    }
    test("A1 kart: sayaç eylemi ve sonuçlandırma") {
        esit(DurtuSayacEylemi.BASLAT, K.sayacEylemi(duruyor = true, duraklatildi = false, dersVar = true))
        esit(DurtuSayacEylemi.DERS_YOK, K.sayacEylemi(duruyor = true, duraklatildi = false, dersVar = false))
        esit(DurtuSayacEylemi.DEVAM, K.sayacEylemi(duruyor = false, duraklatildi = true, dersVar = true))
        esit(DurtuSayacEylemi.YALNIZ_KAPAT, K.sayacEylemi(duruyor = false, duraklatildi = false, dersVar = true))
        for (e in DurtuSayacEylemi.entries) {
            val beklenen = if (e == DurtuSayacEylemi.DERS_YOK) null else DurtuSonucu.DERSE_DONDU
            esit(beklenen, K.sonuc(DurtuSecimi.BES_DK, e))
            esit(beklenen, K.sonuc(DurtuSecimi.IKI_DK, e))
            esit(DurtuSonucu.ERTELEDI, K.sonuc(DurtuSecimi.ERTELE, e))
            esit(null, K.sonuc(DurtuSecimi.KAPAT, e))
        }
        esit(null, K.notMetni(DurtuSecimi.KAPAT, DurtuSayacEylemi.BASLAT, "youtube"))
        esit("Kart kapandı. Shorts kapalı kalıyor.", K.notMetni(DurtuSecimi.SURE_DOLDU, DurtuSayacEylemi.BASLAT, "youtube"))
        esit("Tamam, 10 dk sonra yeniden soracağım. Reels bu arada kapalı.",
            K.notMetni(DurtuSecimi.ERTELE, DurtuSayacEylemi.BASLAT, "instagram"))
    }
    test("A1 kart (kontrol): molada \"Derse dön\" molayı bitirir; süre dolması sonucu değiştirmez") {
        esit(DurtuSayacEylemi.MOLAYI_BITIR, K.sayacEylemi(duruyor = false, duraklatildi = false, dersVar = true, molada = true))
        esit(DurtuSayacEylemi.YALNIZ_KAPAT, K.sayacEylemi(duruyor = false, duraklatildi = false, dersVar = true, molada = false))
        esit(DurtuSayacEylemi.BASLAT, K.sayacEylemi(duruyor = true, duraklatildi = false, dersVar = true, molada = true))
        esit(DurtuSonucu.DERSE_DONDU, K.sonuc(DurtuSecimi.BES_DK, DurtuSayacEylemi.MOLAYI_BITIR))
        for (e in DurtuSayacEylemi.entries) esit(null, K.sonuc(DurtuSecimi.SURE_DOLDU, e))
    }
    test("A1 direnç: bugün derse dönenler sayılır, sıfırda satır yok") {
        val bolge = ZoneId.systemDefault()
        var t = LocalDateTime.of(2026, 12, 12, 21, 0).atZone(bolge).toInstant().toEpochMilli()
        val g = DurtuGunlugu(BellekMetinDosyasi()) { t }
        val bugun = LocalDate.of(2026, 12, 12)
        esit(null, K.direncMetni(K.bugunDerseDonen(g.gunun(bugun, bolge))))
        val a = g.ekle("youtube")
        t += 60_000
        val b = g.ekle("tiktok")
        t += 60_000
        g.ekle("youtube")
        val s0 = g.surum.value
        g.sonuclandir(a.zamanMs, K.sonuc(DurtuSecimi.BES_DK, DurtuSayacEylemi.BASLAT)!!)
        g.sonuclandir(b.zamanMs, K.sonuc(DurtuSecimi.ERTELE, DurtuSayacEylemi.BASLAT)!!)
        dogru(g.surum.value > s0, "sürüm artmalı")
        val n = K.bugunDerseDonen(g.gunun(bugun, bolge))
        esit(1, n)
        esit("Bugün 1 direnç: dürtüyü derse çevirdin.", K.direncMetni(n))
        esit(0, K.bugunDerseDonen(g.gunun(bugun.plusDays(1), bolge)))
    }
    test("A1 sinyal: kapatılan dürtü yinelenen yakalamada yeniden açılmaz") {
        val d = Durtu(123_456, "youtube")
        DurtuSinyali.bildir(d, 1_000)
        esit(true, K.acilsin(DurtuSinyali.son.value, DurtuSinyali.kapatilan, 2_000, gorunur = true))
        DurtuSinyali.kapandi(d.zamanMs)
        DurtuSinyali.bildir(d, 3_000)                                     // aynı dürtü, servis yine yakaladı
        esit(false, K.acilsin(DurtuSinyali.son.value, DurtuSinyali.kapatilan, 3_500, gorunur = true))
        DurtuSinyali.bildir(Durtu(200_000, "youtube"), 4_000)              // yeni dürtü
        esit(true, K.acilsin(DurtuSinyali.son.value, DurtuSinyali.kapatilan, 4_500, gorunur = true))
    }
    test("A1 hatırlatma: 10 dk sonra yalnız ders yoksa, bir kez") {
        val h = 600_000L
        esit(false, K.hatirlatmaGosterilsin(null, h, dersSuruyor = false))  // zaten gösterildi / kurulmadı
        esit(true, K.hatirlatmaGosterilsin(h, h, dersSuruyor = false))
        esit(true, K.hatirlatmaGosterilsin(h, h + 120_000, dersSuruyor = false))
        esit(false, K.hatirlatmaGosterilsin(h, h, dersSuruyor = true))      // ders o arada başladı
        esit(false, K.hatirlatmaGosterilsin(h, h - 120_000, dersSuruyor = false))
        esit(false, K.hatirlatmaGosterilsin(h, h + 61 * 60_000L, dersSuruyor = false))
        esit(10 * 60_000L, K.ERTELE_MS)
    }
}
