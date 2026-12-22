package com.opus.sayac.ui.ana

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.SurenEvre
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteKapanisGecmisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Ders sürerken uygulama zorla durdurulursa (REASON_USER_REQUESTED) sayaç o anda duraklar; arada geçen süre çalışma
 * sayılmaz. Diğer kapanış nedenleri kullanıcıyı cezalandırmaz. Karar saf (kapanisKarari) + AnaModel geri yüklemesi.
 */

private val t0 = OffsetDateTime.parse("2027-01-15T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private fun ms(z: OffsetDateTime) = z.toInstant().toEpochMilli()
private val KIMYA = Ders(3, "Kimya", "#B48CFF", 50 * 60)

private fun kul(z: OffsetDateTime, ekMs: Long = 0) = SurecKapanisi(ms(z) + ekMs, kullaniciDurdurdu = true)
private fun diger(z: OffsetDateTime) = SurecKapanisi(ms(z), kullaniciDurdurdu = false)

/** 14:00'te başlayan, 14:20-14:25 duraklatılmış, 14:25'ten beri süren ders (kapalı 20 dk). */
private fun suren(): Sayac = Sayac().basla(KIMYA, "u1", t0).duraklat(sn(1200)).devam(sn(1500))

fun kapanisTestleri() {
    test("kapanış: ders başlamadan önceki zorla durdurma sayaca dokunmaz (yalnız işlendi sayılır)") {
        val k = kapanisKarari(suren(), listOf(kul(sn(1400))), emptySet(), sn(3600))
        esit(null, k.sayac)
        esit(setOf(ms(sn(1400))), k.islenenler)
    }
    test("kapanış: açık aralıkta zorla durdurma -> o anda duraklar, sonrası sayılmaz") {
        val k = kapanisKarari(suren(), listOf(kul(sn(2100), ekMs = 750)), emptySet(), sn(5400))
        val s = k.sayac!!
        esit(Evre.DURAKLATILDI, s.evre)
        esit(sn(2100), k.durduAn)                              // saniyeye kesilir (PC kesirli saniye almaz)
        esit(listOf(Aralik(t0, sn(1200)), Aralik(sn(1500), sn(2100))), s.araliklar)
        esit(30L * 60, s.gecenSn(sn(5400)))                    // 20 + 10 dk; 14:35'ten 15:30'a kadarki boşluk yok
        esit(null, s.acikBasi)
    }
    test("kapanış: duraklatılmışken zorla durdurma -> değişiklik yok") {
        val s = suren().duraklat(sn(1800))
        esit(null, kapanisKarari(s, listOf(kul(sn(2000))), emptySet(), sn(4000)).sayac)
        esit(null, kapanisKarari(Sayac(ders = KIMYA), listOf(kul(sn(2000))), emptySet(), sn(4000)).sayac)
    }
    test("kapanış: molada zorla durdurma -> mola orada biter, sayaç duraklatılmış bekler, çalışma sayılmaz") {
        val mola = suren().molaVer(sn(1800))                    // 25 dk çalışma, 14:30'da mola
        val k = kapanisKarari(mola, listOf(kul(sn(1920))), emptySet(), sn(7200))
        val s = k.sayac!!
        esit(Evre.DURAKLATILDI, s.evre)
        esit(null, s.molaBasi); esit(false, s.molaBitti)
        esit(25L * 60, s.gecenSn(sn(7200)))
        esit(sn(1920), k.durduAn)
    }
    test("kapanış: mola kendiliğinden bittikten sonraki kapanış: burada iş yok (molaDenetle 'Mola bitti' der)") {
        val mola = suren().molaVer(sn(1800))
        esit(null, kapanisKarari(mola, listOf(kul(sn(1800 + MOLA_SN + 60))), emptySet(), sn(7200)).sayac)
    }
    test("kapanış: bellek / çökme / pil yöneticisi kapanışları cezalandırmaz") {
        val k = kapanisKarari(suren(), listOf(diger(sn(2100)), diger(sn(2200))), emptySet(), sn(5400))
        esit(null, k.sayac)
        esit(emptySet<Long>(), k.islenenler)                    // yalnız kullanıcı kapanışları kaydedilir
    }
    test("kapanış: ileri tarihli kapanış (saat ileri alınıp kapatıldı) açık aralığı saymaz, süre şişmez") {
        // Saldırı benzetimi 7: eskiden şimdiye (yeniden açılışa) çekiliyordu; uygulama ölüyken geçen süre sayılıyordu.
        val k = kapanisKarari(suren(), listOf(kul(sn(86_400))), emptySet(), sn(2400))
        esit(sn(1500), k.durduAn)                              // açık aralığın başı (14:25)
        esit(20L * 60, k.sayac!!.gecenSn(sn(99_999)))          // yalnız kapalı aralık
        // saat eşitleme kayması kadar (≤ 5 dk) ileri: şimdiye çekilir (dürüst kullanıcı cezalandırılmaz)
        val k2 = kapanisKarari(suren(), listOf(kul(sn(2400 + 240))), emptySet(), sn(2400))
        esit(sn(2400), k2.durduAn)
    }
    test("kapanış: aynı kapanış ikinci kez işlenmez (tekrar okumalar etkisiz)") {
        val liste = listOf(kul(sn(2100)))
        val k1 = kapanisKarari(suren(), liste, emptySet(), sn(5400))
        dogru(k1.sayac != null)
        // kullanıcı Devam'a bastı, süreç bu kez bellekten öldü; yeniden açılış aynı listeyi görür
        val devam = k1.sayac!!.devam(sn(5400))
        val k2 = kapanisKarari(devam, liste, k1.islenenler, sn(6000))
        esit(null, k2.sayac)
        esit(k1.islenenler, k2.islenenler)
        // kayıt sınırlı kalır
        val cok = (1..200).map { kul(sn(-it * 60L)) }
        esit(ISLENEN_KAPANIS_SINIRI, kapanisKarari(Sayac(), cok, emptySet(), sn(0)).islenenler.size)
    }
    test("kapanış: ilk açılış (kayıt hiç yok) eski kapanışları yalnız işlendi sayar") {
        val k = kapanisKarari(suren(), listOf(kul(sn(2100))), null, sn(5400))
        esit(null, k.sayac)
        esit(setOf(ms(sn(2100))), k.islenenler)
    }
    test("kapanış: birden çok yeni kapanış -> açık aralıktan sonraki en erkeni") {
        val k = kapanisKarari(suren(), listOf(kul(sn(3000)), kul(sn(1000)), kul(sn(2000))), setOf(ms(sn(1000))), sn(5400))
        esit(sn(2000), k.durduAn)
    }
    test("kapanış notu: bulunma eki saatin okunuşuna göre") {
        esit("Carbon kapatıldığında sayaç 14:05'te durdu. Devam etmek için Devam'a dokun.", kapanisNotuMetni(sn(300)))
        esit("Carbon kapatıldığında sayaç 14:30'da durdu. Devam etmek için Devam'a dokun.", kapanisNotuMetni(sn(1800)))
    }

    // ---------------------------------------------------------------- AnaModel geri yüklemesi
    test("kapanış/AnaModel: zorla durdurulan ders açılışta duraklatılmış gelir, kayda yazılır, not çıkar; Devam notu kapatır") { runBlocking {
        val depo = SahteYerelDepo()
        depo.surenOturumYaz(suren().surenOturum())
        val gecmis = SahteKapanisGecmisi(listOf(diger(sn(600)), kul(sn(2100))))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), gecmis)
        var saat = sn(5400)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat })
        m.geriYukleme.join()
        esit(Evre.DURAKLATILDI, m.sayac.value.evre)
        esit(30L * 60, m.sayac.value.gecenSn(saat))
        esit(sn(2100), m.kapanisNotu.value)
        esit(SurenEvre.DURAKLATILDI, depo.surenOturum()!!.evre)
        esit(setOf(ms(sn(2100))), gecmis.kayit)
        m.devam()
        esit(null, m.kapanisNotu.value)
        saat = sn(5460)
        esit(31L * 60, m.sayac.value.gecenSn(saat))
        // aynı geçmişle yeniden açılış: ikinci kez duraklatmaz
        val m2 = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat })
        m2.geriYukleme.join()
        esit(Evre.CALISIYOR, m2.sayac.value.evre)
        esit(null, m2.kapanisNotu.value)
    } }
    test("kapanış/AnaModel: bellek yüzünden kapanışta ders sürer (süre kaybolmaz)") { runBlocking {
        val depo = SahteYerelDepo()
        depo.surenOturumYaz(suren().surenOturum())
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), SahteKapanisGecmisi(listOf(diger(sn(2100)))))
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { sn(5400) })
        m.geriYukleme.join()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        esit(null, m.kapanisNotu.value)
    } }
    test("kapanış/AnaModel: molada zorla durdurma -> duraklatılmış, mola şeritte, çalışma eklenmez") { runBlocking {
        val depo = SahteYerelDepo()
        depo.surenOturumYaz(suren().molaVer(sn(1800)).surenOturum())
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), SahteKapanisGecmisi(listOf(kul(sn(1920)))))
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { sn(7200) })
        m.geriYukleme.join()
        esit(Evre.DURAKLATILDI, m.sayac.value.evre)
        esit(false, m.sayac.value.molaBitti)
        esit(25L * 60, m.sayac.value.gecenSn(sn(7200)))
        esit(listOf(Aralik(sn(1800), sn(1920))), m.molalar.value)
    } }
    test("kapanış/AnaModel: süren ders yokken kapanışlar yalnız işlendi sayılır; varsayılan bağımlılıkta hiçbir şey olmaz") { runBlocking {
        val depo = SahteYerelDepo()
        val gecmis = SahteKapanisGecmisi(listOf(kul(sn(100))), kayit = null)
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), gecmis)
        AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { sn(200) }).geriYukleme.join()
        esit(setOf(ms(sn(100))), gecmis.kayit)
        val depo2 = SahteYerelDepo()
        depo2.surenOturumYaz(suren().surenOturum())
        val b2 = Bagimliliklar(depo2, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { sn(5400) })
        m.geriYukleme.join()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
    } }
}
