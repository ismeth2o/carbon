package com.opus.sayac.ui.ana

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.CapaDeposu
import com.opus.sayac.ui.CapaKaydi
import com.opus.sayac.ui.MonotonSaat
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.oturumHatasi
import java.time.OffsetDateTime

/*
 * 20 Aralık: sayaç uzun derste (matematik) 6:59'da takıldı, geometri dersi Durdur'da "Geri al" çıkıp hiç sayılmadı.
 * Kök neden: süreç ders sürerken ölüp açılınca sayaç yeni çapa alıyordu; yeni çapa eskisinden geride kalınca açık
 * aralığın başı "gelecekte" kalıyor (süre donuyor), Duraklat/Devam üst üste binen aralık üretiyor ve Durdur'da
 * oturumun tamamı atılıyordu (oturumHatasi "zaman" -> kayıt yok, kullanıcıya yalnız "Sayaç durdu · Geri al").
 */

private val t0 = OffsetDateTime.parse("2026-12-19T09:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private val GEOMETRI = Ders(7, "Geometri", "#5AA0FF", 60 * 60)

private class SahteCapaDeposu(var acilisNo: Int = 3) : CapaDeposu {
    var kayit: CapaKaydi? = null
    override fun acilis() = acilisNo
    override fun oku() = kayit
    override fun yaz(k: CapaKaydi) { kayit = k }
}

fun donmaTestleri() {
    test("donma: saat geri giderse Devam üst üste aralık açmaz, Durdur oturumu atmaz") {
        // 09:00 başladı, 10:00 duraklattı. Süreç ölüp açıldı, saat 30 dk geride okuyor: Devam 09:30'da.
        val s = Sayac().basla(GEOMETRI, "g", t0).duraklat(sn(3600)).devam(sn(1800))
        esit(sn(3600), s.acikBasi)                                   // kayıtlı son andan geriye gitmez
        val s2 = s.duraklat(sn(5400)).devam(sn(5400))
        val (_, o) = s2.bitir(sn(6000))
        dogru(o != null, "oturum atıldı")
        esit(null, oturumHatasi(o!!))
        esit(3600L + 1800L + 600L, o.netSn)
    }

    test("donma: eski sürümün bıraktığı üst üste aralıklar Durdur'da onarılır (oturum atılmaz, çift sayılmaz)") {
        val bozuk = Sayac(Evre.DURAKLATILDI, GEOMETRI, "g", t0, listOf(Aralik(sn(0), sn(3600)), Aralik(sn(1800), sn(5400))))
        val (_, o) = bozuk.bitir(sn(6000))
        dogru(o != null, "oturum atıldı")
        esit(null, oturumHatasi(o!!))
        esit(5400L, o.netSn)
        esit(listOf(Aralik(sn(0), sn(5400))), o.araliklar)
    }

    test("donma: aralık onarımı geçerli listeye dokunmaz, sınır dışını kırpar") {
        val gecerli = listOf(Aralik(sn(0), sn(60)), Aralik(sn(60), sn(120)), Aralik(sn(200), sn(300)))
        esit(gecerli, araliklariOnar(gecerli, sn(0), sn(300)))
        esit(listOf(Aralik(sn(10), sn(50)), Aralik(sn(100), sn(150))),
            araliklariOnar(listOf(Aralik(sn(100), sn(200)), Aralik(sn(-50), sn(50)), Aralik(sn(400), sn(500))), sn(10), sn(150)))
    }

    test("donma: süreç yeniden açılınca aynı açılışta başlangıç çapası sürer (süre donmaz, eksik sayılmaz)") {
        val depo = SahteCapaDeposu()
        var duvar = t0
        var gecen = 1_000_000L
        val saat1 = MonotonSaat({ duvar }, { gecen }, depo)
        saat1.capala(); saat1.sabitle()
        val s = Sayac().basla(GEOMETRI, "g", saat1.simdi())
        gecen += 7 * 3_600_000L                                      // 7 saat çalıştı
        // Süreç öldü; bu arada güvenli saat PC'ye çekildi ve 1 saat geride okuyor.
        duvar = t0.plusHours(6)
        val eski = MonotonSaat({ duvar }, { gecen })                // eski davranış: yeniden çapala
        eski.capala()
        esit(6 * 3600L, s.gecenSn(eski.simdi()))                    // 1 saat eksik ("6:59"da takılma)
        val saat2 = MonotonSaat({ duvar }, { gecen }, depo)
        dogru(saat2.surdur(), "aynı açılış sürdürülmedi")
        esit(7 * 3600L, s.gecenSn(saat2.simdi()))
        gecen += 60_000L
        esit(7 * 3600L + 60L, s.gecenSn(saat2.simdi()))            // saymayı sürdürür
    }

    test("donma: geride kalan saat açık aralığın başını geçemiyorsa süre donardı; sürdürülen çapada donmaz") {
        val depo = SahteCapaDeposu()
        var duvar = t0
        var gecen = 5_000L
        val saat1 = MonotonSaat({ duvar }, { gecen }, depo)
        saat1.capala(); saat1.sabitle()
        val s = Sayac().basla(GEOMETRI, "g", t0).duraklat(sn(3000)).devam(sn(3600))   // 10:00'dan beri sürüyor
        gecen += 4000 * 1000L
        duvar = t0.plusSeconds(2000)                                 // yeni çapa açık aralığın başından geride
        val eski = MonotonSaat({ duvar }, { gecen }); eski.capala()
        val a = s.gecenSn(eski.simdi()); gecen += 600_000L
        esit(a, s.gecenSn(eski.simdi()))                            // 10 dk geçti, ekran aynı: DONUK
        val saat2 = MonotonSaat({ duvar }, { gecen }, depo)
        saat2.surdur()
        esit(3000L + 1000L, s.gecenSn(saat2.simdi()))               // 4600 sn geçti: 3000 kapalı + 1000 açık
    }

    test("donma: telefon yeniden başladıysa çapa sürdürülmez, yeniden alınıp yazılır") {
        val depo = SahteCapaDeposu(acilisNo = 3)
        var gecen = 9_000_000L
        val saat1 = MonotonSaat({ t0 }, { gecen }, depo)
        saat1.capala(); saat1.sabitle()
        depo.acilisNo = 4
        gecen = 20_000L
        val saat2 = MonotonSaat({ sn(100) }, { gecen }, depo)
        dogru(!saat2.surdur(), "yeni açılışta eski çapa kullanıldı")
        esit(sn(100), saat2.simdi())
        esit(CapaKaydi(sn(100).toInstant().toEpochMilli(), 20_000L, 4), depo.kayit)
    }

    test("donma: enAz saati kayıtlı son andan geride bırakmaz, ilerideyse dokunmaz") {
        val saat = MonotonSaat({ t0 }, { 0L })
        saat.capala()
        saat.enAz(sn(50)); esit(sn(50), saat.simdi())
        saat.enAz(sn(10)); esit(sn(50), saat.simdi())
    }
}
