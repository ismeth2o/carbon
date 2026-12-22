package com.opus.sayac.kapsam

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.HalkaTuru
import com.opus.sayac.ui.ana.MOLA_SN
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.araliklariOnar
import com.opus.sayac.ui.ana.gorunum
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.YerelProgram
import com.opus.sayac.veri.oturumHatasi
import java.time.OffsetDateTime

/*
 * 20 Aralık bağımsız inceleme: daha önce testi olmayan davranışlar için kapsam testleri.
 * Sayaç (20 Aralık): sayaç durum makinesinin önceki testlerde sınanmayan davranışları. Yalnız davranışı sınar,
 * görünüm/tasarım kararlarını değiştirmez: saat geri giderken kayıtlı son andan geriye gidilmez, mola sınırları,
 * görünüm oranlarının kırpılması, kapanışta duraklatma.
 */

private val t0 = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private val FIZIK = Ders(11, "Fizik", "#FF8A3D", 30 * 60)

fun kapsamSayacTestleri() {
    test("sayaç kapsam: çalışma aralıkları süren aralığı kapsar, duraklatılmışta yalnız kapalılar") {
        val c = Sayac().basla(FIZIK, "f", t0)
        esit(listOf(Aralik(sn(0), sn(300))), c.calismaAraliklari(sn(300)))
        val d = c.duraklat(sn(300))
        esit(listOf(Aralik(sn(0), sn(300))), d.calismaAraliklari(sn(900)))
        // Saat açık aralığın başından gerideyse boş/eksi aralık eklenmez.
        val c2 = d.devam(sn(600))
        esit(listOf(Aralik(sn(0), sn(300))), c2.calismaAraliklari(sn(500)))
        esit(listOf(Aralik(sn(0), sn(300)), Aralik(sn(600), sn(700))), c2.calismaAraliklari(sn(700)))
    }

    test("sayaç kapsam: saat açık aralıktan geriyse geçen süre eksiye düşmez, görünüm 00:00") {
        val c = Sayac().basla(FIZIK, "f", sn(600))
        esit(0L, c.gecenSn(sn(0)))
        val g = c.gorunum(sn(0))
        esit("00:00", g.sure); esit(0f, g.oran); esit(0f, g.asimOrani)
    }

    test("sayaç kapsam: saat geri giderken Duraklat sıfır/eksi aralık üretmez") {
        val s = Sayac().basla(FIZIK, "f", sn(600)).duraklat(sn(100))
        esit(Evre.DURAKLATILDI, s.evre)
        esit(emptyList<Aralik>(), s.araliklar)
        esit(null, s.acikBasi)
    }

    test("sayaç kapsam: saat geri giderken Bitir kayıtlı son anı bitiş alır, çalışılan süre korunur") {
        val (yeni, o) = Sayac().basla(FIZIK, "f", t0).duraklat(sn(900)).bitir(sn(100))
        dogru(o != null, "oturum atıldı")
        esit(sn(900), o!!.bitti)
        esit(900L, o.netSn)
        esit(null, oturumHatasi(o))
        esit(Evre.DURUYOR, yeni.evre); esit(FIZIK, yeni.ders)
    }

    test("sayaç kapsam: saat geri giderken Mola ve Molayı bitir aralıkları sıralı ve ayrık tutar") {
        val s = Sayac().basla(FIZIK, "f", t0).molaVer(sn(600)).molayiBitir(sn(300)).duraklat(sn(1200))
        esit(listOf(Aralik(sn(0), sn(600)), Aralik(sn(600), sn(1200))), s.araliklar)
        val (_, o) = s.bitir(sn(1200))
        esit(null, oturumHatasi(o!!))
        esit(1200L, o.netSn)
    }

    test("sayaç kapsam: mola süresi saat geri alınınca molanın uzunluğunu aşmaz") {
        val m = Sayac().basla(FIZIK, "f", t0).molaVer(sn(600))
        esit(MOLA_SN, m.molaKalanSn(sn(0)))
        val b = Sayac().basla(FIZIK, "f", t0).molaVer(sn(600), 1200L)
        esit(1200L, b.molaKalanSn(sn(0)))
        esit(0L, b.kullanilanMolaSn(sn(0)))
    }

    test("sayaç kapsam: DURUYOR ve MOLA dışında mola bitişi yok; kısa mola başı + 5 dk") {
        esit(null, Sayac().molaBitisi(sn(10_000)))
        esit(null, Sayac().basla(FIZIK, "f", t0).molaBitisi(sn(10_000)))
        val m = Sayac().basla(FIZIK, "f", t0).molaVer(sn(60))
        esit(null, m.molaBitisi(sn(60 + MOLA_SN - 1)))
        esit(sn(60 + MOLA_SN), m.molaBitisi(sn(60 + MOLA_SN)))
    }

    test("sayaç kapsam: kısa mola süresi dolunca harcanan mola artmaz, Mola bitti sorulur, Devam kapatır") {
        val d = Sayac().basla(FIZIK, "f", t0).molaVer(sn(60)).molaSuresiDoldu()
        esit(Evre.DURAKLATILDI, d.evre); esit(true, d.molaBitti); esit(0L, d.harcananMolaSn)
        esit(null, d.molaBasi)
        val g = d.gorunum(sn(1000))
        esit("Mola bitti", g.durumAd); esit(HalkaTuru.DONUK, g.halka)
        esit(false, d.devam(sn(1000)).molaBitti)
        // Mola dışında süre dolması anlamsız: durum aynen.
        val c = Sayac().basla(FIZIK, "f", t0)
        esit(c, c.molaSuresiDoldu())
    }

    test("sayaç kapsam: mola hakkından molada alt yazı dakikayı yukarı yuvarlar, kısa molada 'mola · 5 dk'") {
        esit("mola hakkından · 2 dk", Sayac().basla(FIZIK, "f", t0).molaVer(sn(60), 61L).gorunum(sn(60)).sureAlt)
        esit("mola hakkından · 37 dk", Sayac().basla(FIZIK, "f", t0).molaVer(sn(60), 37 * 60L).gorunum(sn(60)).sureAlt)
        esit("mola · 5 dk", Sayac().basla(FIZIK, "f", t0).molaVer(sn(60)).gorunum(sn(60)).sureAlt)
    }

    test("sayaç kapsam: mola halkası kalan / uzunluk oranıyla boşalır") {
        val m = Sayac().basla(FIZIK, "f", t0).molaVer(sn(60), 600L)
        dogru(kotlin.math.abs(m.gorunum(sn(60 + 150)).oran - 0.75f) < 1e-4f)
        esit(0f, m.gorunum(sn(60 + 10_000)).oran)
    }

    test("sayaç kapsam: hedefin iki katını aşınca ikinci tur dolu kalır (1'i aşmaz)") {
        val c = Sayac().basla(FIZIK, "f", t0)
        val g = c.gorunum(sn(3 * 30 * 60L))
        esit(1f, g.oran); esit(1f, g.asimOrani)
        esit("/ 30 dk", g.sureAlt)
    }

    test("sayaç kapsam: kapanışta duraklatma — çalışırken o anda kapanır, duraklatılmış/duruyor aynen") {
        val c = Sayac().basla(FIZIK, "f", t0)
        val k = c.kapanistaDuraklat(sn(500))
        esit(Evre.DURAKLATILDI, k.evre); esit(listOf(Aralik(sn(0), sn(500))), k.araliklar)
        val d = c.duraklat(sn(100))
        esit(d, d.kapanistaDuraklat(sn(900)))
        esit(Sayac(), Sayac().kapanistaDuraklat(sn(900)))
    }

    test("sayaç kapsam: kısa molada kapanış harcanan molayı değiştirmez, molaBitti sorulmaz") {
        val k = Sayac().basla(FIZIK, "f", t0).molaVer(sn(60)).kapanistaDuraklat(sn(200))
        esit(Evre.DURAKLATILDI, k.evre); esit(0L, k.harcananMolaSn); esit(false, k.molaBitti); esit(null, k.bakiyeMolaSn)
    }

    test("sayaç kapsam: DURUYOR'da Bitir oturum üretmez; kimliksiz sayaç kaydedilmez") {
        val bos = Sayac(ders = FIZIK)
        esit(bos to null, bos.bitir(sn(100)))
        val kimliksiz = Sayac(Evre.CALISIYOR, FIZIK, null, t0, emptyList(), acikBasi = t0)
        val (yeni, o) = kimliksiz.bitir(sn(600))
        esit(null, o); esit(Evre.DURUYOR, yeni.evre)
    }

    test("sayaç kapsam: süren hak molasında biten ders yalnız kullanılan kısmı mola_sn yazar") {
        val (_, o) = Sayac().basla(FIZIK, "f", t0).molaVer(sn(600), 1800L).bitir(sn(600 + 420))
        esit(420L, o!!.molaSn)
        esit(600L, o.netSn)
    }

    test("sayaç kapsam: son an başlangıç, aralık sonları ve açık başlardan en geçidir") {
        esit(null, Sayac().sonAn())
        val s = Sayac().basla(FIZIK, "f", t0).duraklat(sn(300)).devam(sn(400))
        esit(sn(400), s.sonAn())
        esit(sn(500), s.duraklat(sn(500)).sonAn())
        esit(sn(700), s.molaVer(sn(700)).sonAn())
    }

    // --- Gün kuralları (kasıtlı davranış; değiştirilmez, yalnız korunur)
    test("sayaç kapsam: gün sınırı — 04:00'ten önceki an önceki mantıksal güne, 04:00 o güne sayılır") {
        fun an(s: String) = OffsetDateTime.parse("2026-12-21T$s+03:00")
        esit(java.time.LocalDate.parse("2026-12-20"), YerelProgram.mantiksalGun(an("00:00:00")))
        esit(java.time.LocalDate.parse("2026-12-20"), YerelProgram.mantiksalGun(an("03:59:59")))
        esit(java.time.LocalDate.parse("2026-12-21"), YerelProgram.mantiksalGun(an("04:00:00")))
        esit(java.time.LocalDate.parse("2026-12-21"), YerelProgram.mantiksalGun(an("00:30:00"), -5))   // 0'a kırpılır
    }

    test("sayaç kapsam: gece yarısından önce başlayan ders PC'ye giden parçalarda başlangıcını korur") {
        // 23:30'da başlayan, net 17 sa (PC sınırı 16 sa) ders bölünür; ilk parça kendi başlangıcını (önceki gün) korur,
        // böylece PC onu başladığı güne yazar.
        val bas = OffsetDateTime.parse("2026-12-19T23:30:00+03:00")
        val a = listOf(Aralik(bas, bas.plusHours(9)), Aralik(bas.plusHours(10), bas.plusHours(18)))
        val o = com.opus.sayac.veri.Oturum("gece", 11, bas, bas.plusHours(18), 17L * 3600, a)
        val b = com.opus.sayac.veri.oturumuBol(o)!!
        esit(bas, b.parcalar.first().basladi)
        esit(o.bitti, b.parcalar.last().bitti)
        esit(17L * 3600, b.parcalar.sumOf { it.netSn })
        dogru(b.parcalar.all { oturumHatasi(it) == null })
        esit(null, b.kirpilan)
    }

    test("sayaç kapsam: telefonun günlük toplamında ders PC gibi başladığı mantıksal güne yazılır (04:00 sınırı)") {
        val bas = OffsetDateTime.parse("2026-12-19T23:30:00+03:00")
        val o = com.opus.sayac.veri.Oturum("g", 11, bas, bas.plusHours(1), 3600, listOf(Aralik(bas, bas.plusHours(1))))
        esit(java.time.LocalDate.parse("2026-12-19"), com.opus.sayac.veri.oturumGunu(o))
    }

    test("sayaç kapsam: aralık onarımı içerilen aralığı yutar, toplam hiç artmaz") {
        val girdi = listOf(Aralik(sn(0), sn(600)), Aralik(sn(100), sn(200)), Aralik(sn(550), sn(700)), Aralik(sn(50), sn(50)))
        val o = araliklariOnar(girdi, sn(0), sn(1000))
        esit(listOf(Aralik(sn(0), sn(700))), o)
        dogru(o.sumOf { it.sureSn } <= girdi.sumOf { it.sureSn })
        esit(emptyList<Aralik>(), araliklariOnar(listOf(Aralik(sn(2000), sn(3000))), sn(0), sn(1000)))
    }
}
