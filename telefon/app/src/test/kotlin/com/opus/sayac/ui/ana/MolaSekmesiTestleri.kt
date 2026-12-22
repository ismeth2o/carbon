package com.opus.sayac.ui.ana

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.MolaBakiyesi
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.VARSAYILAN_MOLA_KURALI
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.tahminiKazanc
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.molaHakkiHesapla
import com.opus.sayac.veri.molaHakkiMetni
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * 20 Aralık: telefonda Mola kartı. Kalan mola hakkı görünür (PC'den uzakta ve yeniden açılışta da), "Mola kullan"
 * sayacı haktan geriye saydırır, kullanılan süre derste `mola_sn` olarak PC'ye gider (PC bakiyeden bir kez düşer).
 * Hak yoksa / bilinmiyorsa eski kısa mola (5 dk) aynen sürer.
 */

private val t0 = OffsetDateTime.parse("2026-12-20T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private val MAT = Ders(4, "Matematik", "#5AA0FF", 60 * 60)

private fun pc(bakiye: Long, alindi: OffsetDateTime?) =
    PcDurumu("PC", t0, null, BugunOzeti(0, 0, emptyList()), listOf(MAT), bakiye, alindi = alindi)

fun molaSekmesiTestleri() {
    // ---------------------------------------------------------------- Sayaç
    test("mola sekmesi: hak yoksa eski kısa mola (5 dk), harcanan 0") {
        for (hak in listOf(null, 0L, 59L, -600L)) {
            val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), hak)
            esit(null, s.bakiyeMolaSn)
            esit(MOLA_SN, s.molaKalanSn(sn(600)))
            val (_, o) = s.molayiBitir(sn(700)).bitir(sn(1200))
            esit(0L, o!!.molaSn)
        }
    }

    test("mola sekmesi: Mola kullan haktan geriye sayar, erken bitince yalnız kullanılan düşer") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(1200), 37 * 60L)
        esit(37 * 60L, s.bakiyeMolaSn)
        esit(37 * 60L, s.molaKalanSn(sn(1200)))
        esit(30 * 60L, s.molaKalanSn(sn(1200 + 7 * 60)))
        esit(7 * 60L, s.kullanilanMolaSn(sn(1200 + 7 * 60)))
        dogru(s.gorunum(sn(1200)).sureAlt!!.contains("37 dk"), "geri sayım hak kadar")
        val devam = s.molayiBitir(sn(1200 + 10 * 60))
        esit(Evre.CALISIYOR, devam.evre)
        esit(null, devam.bakiyeMolaSn)
        esit(10 * 60L, devam.harcananMolaSn)
        // ikinci mola kalan haktan, toplam harcanan birikir
        val (_, o) = devam.molaVer(sn(3000), 27 * 60L).molayiBitir(sn(3300)).bitir(sn(3600))
        esit(15 * 60L, o!!.molaSn)
        esit(null, oturumHatasi(o))
        esit(1200L + 1200L + 300L, o.netSn)                       // mola çalışma sayılmaz
    }

    test("mola sekmesi: hak dolunca sayaç duraklar, hakkın tamamı düşer; dolmadan çalışma sayılmaz") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), 300L)
        esit(null, s.molaBitisi(sn(899)))
        esit(sn(900), s.molaBitisi(sn(2000)))
        val d = s.molaSuresiDoldu()
        esit(Evre.DURAKLATILDI, d.evre)
        esit(true, d.molaBitti)
        esit(300L, d.harcananMolaSn)
        esit(600L, d.gecenSn(sn(5000)))
    }

    test("mola sekmesi: ders molada biterse süren molanın kullanılanı sayılır (hakkın üstüne çıkmaz)") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), 1800L)
        esit(300L, s.bitir(sn(900)).second!!.molaSn)
        esit(1800L, s.bitir(sn(9000)).second!!.molaSn)
        // saat geri giderse eksi olmaz
        esit(0L, s.kullanilanMolaSn(sn(100)))
    }

    test("mola sekmesi: hiç çalışılmadan hak kullanılmaz (kayıtsız derste mola düşülemezdi)") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(t0, 1800L)
        esit(Evre.MOLA, s.evre)
        esit(null, s.bakiyeMolaSn)
    }

    test("mola sekmesi: hak molası 6 saatle sınırlı") {
        esit(EN_COK_BAKIYE_MOLASI_SN, Sayac().basla(MAT, "m", t0).molaVer(sn(60), 100_000L).bakiyeMolaSn)
    }

    test("mola sekmesi: zorla kapanışta molanın kullanılanı harcanana eklenir") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), 1800L).kapanistaDuraklat(sn(1000))
        esit(Evre.DURAKLATILDI, s.evre)
        esit(400L, s.harcananMolaSn)
        esit(null, s.bakiyeMolaSn)
    }

    test("mola sekmesi: hak molası kapanış kararında kendi uzunluğuyla (5 dk sonra 'bitmişti' sayılmaz)") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), 1800L)
        esit(1800L, s.molaUzunluguSn())
        esit(MOLA_SN, Sayac().basla(MAT, "m", t0).molaVer(sn(600)).molaUzunluguSn())
    }

    test("mola sekmesi: süren oturum kaydı hak molasını ve harcananı korur (yeniden açılışta aynı geri sayım)") {
        val s = Sayac().basla(MAT, "m", t0).molaVer(sn(600), 1800L).molayiBitir(sn(900)).molaVer(sn(1200), 1500L)
        val geri = s.surenOturum()!!.sayaca()
        esit(1500L, geri.bakiyeMolaSn)
        esit(300L, geri.harcananMolaSn)
        esit(s.molaKalanSn(sn(1300)), geri.molaKalanSn(sn(1300)))
        val kod = KaliciYerelDepo.surenKodla(s.surenOturum()!!)
        esit(s.surenOturum(), KaliciYerelDepo.surenCoz(kod))
    }

    test("sayaç çapası: açılış sayacı okunamazsa eski çapa sürdürülmez (yeniden başlatma sonrası yanlış saat yok)") {
        esit(false, com.opus.sayac.ui.CapaKaydi(0, 1000, -1).ayniAcilis(-1, 5000))
        esit(true, com.opus.sayac.ui.CapaKaydi(0, 1000, 3).ayniAcilis(3, 5000))
        esit(false, com.opus.sayac.ui.CapaKaydi(0, 1000, 3).ayniAcilis(4, 5000))
    }

    // ---------------------------------------------------------------- Kayıt ve gönderim
    test("mola sekmesi: eski kayıtlar (mola alanı yok) aynen okunur") {
        val eskiSuren = KaliciYerelDepo.surenKodla(Sayac().basla(MAT, "m", t0).molaVer(sn(60)).surenOturum()!!)
            .split(",").take(7).joinToString(",")
        val geri = KaliciYerelDepo.surenCoz(eskiSuren)
        esit(null, geri.bakiyeMolaSn)
        esit(0L, geri.harcananMolaSn)
        val o = Sayac().basla(MAT, "m", t0).bitir(sn(600)).second!!
        val eskiOturum = KaliciYerelDepo.kayitliOturumKodla(o to false).split(",").take(7)
        val geriO = KaliciYerelDepo.kayitliOturumCoz(eskiOturum.map { java.net.URLDecoder.decode(it, "UTF-8") })
        esit(o, geriO.first)
        val yeni = o.copy(molaSn = 420)
        val k = KaliciYerelDepo.kayitliOturumKodla(yeni to false).split(",").map { java.net.URLDecoder.decode(it, "UTF-8") }
        esit(420L, KaliciYerelDepo.kayitliOturumCoz(k).first.molaSn)
    }

    test("mola sekmesi: mola_sn yalnız > 0 iken gider (eski PC ve eski biçim aynen)") {
        val o = Sayac().basla(MAT, "m", t0).bitir(sn(600)).second!!
        esit(false, Protokol.oturumNesnesi(o).containsKey("mola_sn"))
        esit(420L, Protokol.oturumNesnesi(o.copy(molaSn = 420))["mola_sn"])
    }

    test("mola sekmesi: mola hakkı kalıcı; eşleşme kalkınca silinir") { runBlocking {
        val kv = BellekDepolama()
        val d = KaliciYerelDepo(kv)
        esit(null, d.molaBakiyesi())
        d.pcDurumOnbellegiYaz(pc(2700, sn(0)))
        esit(MolaBakiyesi(2700, sn(0)), KaliciYerelDepo(BellekDepolama(kv.icerik)).molaBakiyesi())   // yeniden açılış
        d.pcDurumOnbellegiSil()
        esit(null, KaliciYerelDepo(BellekDepolama(kv.icerik)).molaBakiyesi())
    } }

    // ---------------------------------------------------------------- Hak hesabı ve kart
    test("mola sekmesi: hak = PC bakiyesi - gönderilmemiş derslerin kullandığı") {
        val o = Oturum("a", 4, t0, sn(3600), 1800, emptyList(), molaSn = 600)
        val h = molaHakkiHesapla(MolaBakiyesi(2700, sn(0)), listOf(o, o.copy(uuid = "b", molaSn = 300)), sn(3600))!!
        esit(1800L, h.sn)
        esit(900L, h.bekleyenSn)
        esit(true, molaHakkiHesapla(null, listOf(o), sn(3600))!!.pcBilinmiyor)
        esit("37 dk", molaHakkiMetni(37 * 60 + 20))
        esit("1 sa 05 dk", molaHakkiMetni(3900))
        esit("45 sn", molaHakkiMetni(45))
        esit("0 dk", molaHakkiMetni(-500))
    }

    test("mola sekmesi: kart metinleri") {
        val h = molaHakkiHesapla(MolaBakiyesi(2700, sn(-3600)), emptyList(), t0)
        esit(null, molaKarti(null, null, Sayac(), t0).dugme)
        val bos = molaKarti(h, 2700, Sayac(), t0)
        esit("Mola hakkın · 45 dk", bos.baslik)
        esit(null, bos.dugme)
        dogru(bos.metin.contains("bugün 13:00"), bos.metin)
        val ders = Sayac().basla(MAT, "m", t0)
        esit(null, molaKarti(h, 2700, ders, t0).dugme)                       // daha hiç çalışılmadı
        esit("Mola kullan", molaKarti(h, 2700, ders, sn(60)).dugme)
        esit(null, molaKarti(h, 30, ders, sn(60)).dugme)                     // hak bitti
        esit(null, molaKarti(h, 2700, ders.molaVer(sn(60), 2700), sn(90)).dugme)
        esit("Sayaç haktan geriye sayar · telefondan +2 dk (tahmini)", molaKarti(h, 2700, ders, sn(60), telefonSn = 120).metin)
        val pcsiz = molaHakkiHesapla(null, emptyList(), t0)
        esit(null, molaKarti(pcsiz, 300, ders, sn(60), telefonSn = 300).dugme)
        dogru(molaKarti(pcsiz, 300, ders, sn(60)).metin.contains("tahmini"))
    }

    test("mola sekmesi: AnaModel Mola kullan haktan sayar, Durdur'da kuyruğa mola_sn yazılır, hak düşer") { runBlocking {
        var saat = t0
        // Depo "gönderildi" anını PC durumunun alınma anıyla karşılaştırır: ikisi de aynı (sahte) saatten.
        val depo = KaliciYerelDepo(BellekDepolama(), duvarMs = { saat.toInstant().toEpochMilli() })
        depo.pcDurumOnbellegiYaz(pc(2700, sn(0)))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, uuidUret = { "u1" }, geriAlMs = 10)
        m.geriYukleme.join()
        m.molaHakkiniTazele().join()
        esit(2700L, m.molaHakki.value!!.sn)
        m.dersSec(MAT); m.basla()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        // Telefonda 20 dk çalışma, PC kuralı gelmedi: varsayılan 60 dk -> 10 dk, +200 sn tahmini.
        saat = sn(1200)
        esit(200L, m.telefonKazanci())
        m.molaVer()
        esit(2900L, m.sayac.value.bakiyeMolaSn)
        saat = sn(1800)
        esit(2300L, m.kalanMolaHakki())
        m.molayiBitir()
        saat = sn(2400)
        esit(2400L, m.kalanMolaHakki())                                         // 10 dk daha çalıştı: +100 sn
        m.durdur()
        repeat(20) { kotlinx.coroutines.yield() }                                 // Durdur yazımları (gerçek bekleme yok)
        m.molaHakkiniTazele().join()
        val o = depo.gonderilmemisOturumlar().single()
        esit(600L, o.molaSn)
        // PC'ye gidene dek yerelde: 2700 - 600 kullanılan + 300 tahmini (süren ders artık kuyrukta, iki kez sayılmaz)
        esit(2400L, m.molaHakki.value!!.sn)
        esit(300L, m.molaHakki.value!!.tahminiSn)
        esit(2400L, m.kalanMolaHakki())
        // Eşitleme: PC dersi aldı (gönderildi) ve yeni bakiyeyi verdi -> tahmin PC bakiyesiyle yer değiştirir.
        saat = sn(2450)
        depo.gonderildiIsaretle(listOf("u1"))
        saat = sn(2500)
        depo.pcDurumOnbellegiYaz(pc(2400, sn(2500)))
        m.molaHakkiniTazele().join()
        esit(2400L, m.kalanMolaHakki())
        esit(0L, m.telefonKazanci())
    } }

    test("mola sekmesi: PC bakiyesi hiç gelmediyse kart telefonun tahminini gösterir, Mola eskisi gibi kısa mola") { runBlocking {
        val depo = SahteYerelDepo()
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        var saat = t0
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, uuidUret = { "u2" }, geriAlMs = 10)
        m.geriYukleme.join()
        m.molaHakkiniTazele().join()
        esit(true, m.molaHakki.value!!.pcBilinmiyor)
        esit(0L, m.kalanMolaHakki())
        m.dersSec(MAT); m.basla()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        saat = sn(1500)                                                         // 25 dk -> 250 sn tahmini
        esit(250L, m.kalanMolaHakki())
        esit(250L, m.telefonKazanci())
        m.molaVer()
        esit(null, m.sayac.value.bakiyeMolaSn)                                  // eski davranış: kısa mola
        esit(MOLA_SN, m.sayac.value.molaKalanSn(saat))
        m.durdur()
    } }

    // ---------------------------------------------------------------- Telefonda kazanılan tahmini mola
    test("mola tahmini: PC ile aynı formül ve yuvarlama (aralık başına, yarımda çifte)") {
        val k = MolaKurali(50.0, 10.0, 1.5)
        esit(1800L, k.kazanc(100 * 60))                                         // 100 dk * 10/50 * 1.5 = 30 dk
        esit(0L, k.kazanc(0))
        esit(0L, MolaKurali(60.0, 0.0, 1.0).kazanc(3600))
        esit(2L, MolaKurali(60.0, 10.0, 1.0).kazanc(15))                       // 2.5 -> 2 (Python round)
        esit(4L, MolaKurali(60.0, 10.0, 1.0).kazanc(21))                       // 3.5 -> 4
        val a = listOf(Aralik(sn(0), sn(15)), Aralik(sn(100), sn(115)))
        esit(4L, tahminiKazanc(a, VARSAYILAN_MOLA_KURALI, sn(200)))             // aralık başına 2 + 2 (toplu 5 olurdu)
    }

    test("mola tahmini: PC'nin reddedeceği ders sayılmaz (saat oynatma ile şişirilemez)") {
        val k = VARSAYILAN_MOLA_KURALI
        val bir = listOf(Aralik(sn(0), sn(3600)))
        esit(600L, tahminiKazanc(bir, k, sn(3600)))
        esit(0L, tahminiKazanc(bir, k, sn(-3600)))                              // bitiş "gelecekte" (saat geri)
        esit(0L, tahminiKazanc(bir, k, sn(31L * 86_400)))                       // 30 günden eski
        esit(0L, tahminiKazanc(listOf(Aralik(sn(0), sn(17L * 3600))), k, sn(17L * 3600)))   // 16 sa net üstü
        esit(0L, tahminiKazanc(emptyList(), k, sn(0)))
    }

    test("mola tahmini: yalnız gönderilmemiş dersler, kendi dersinin kuralıyla; aynı ders iki kez sayılmaz") {
        val kurallar = mapOf(4L to MolaKurali(30.0, 10.0, 1.0))
        val o = Oturum("a", 4, t0, sn(3600), 1800, listOf(Aralik(t0, sn(1800))))
        val digerDers = o.copy(uuid = "b", dersId = 9)                         // kural yok -> varsayılan
        val h = molaHakkiHesapla(MolaBakiyesi(-600, sn(0), kurallar), listOf(o, o, digerDers), sn(3600))!!
        esit(600L + 300L, h.tahminiSn)
        esit(-600L + 900L, h.sn)                                               // borç önce kapanır (toplamda)
    }

    test("mola tahmini: PC mola kuralı sıkı çözülür, kalıcı saklanır") { runBlocking {
        val k = com.opus.sayac.ag.DurumEkleri.molaKurali(mapOf(
            "4" to listOf(50L, 10L, 1.5), "5" to listOf(60.0, 10.0, 1.0), "6" to listOf(0L, 10L, 1L),
            "7" to listOf(60L, 10L, 99L), "x" to listOf(60L, 10L, 1L), "8" to listOf(60L, 10L), "9" to "60,10,1",
            "10" to listOf(60L, true, 1L)))!!
        esit(mapOf(4L to MolaKurali(50.0, 10.0, 1.5), 5L to MolaKurali(60.0, 10.0, 1.0)), k)
        esit(null, com.opus.sayac.ag.DurumEkleri.molaKurali(listOf(1)))
        val kv = BellekDepolama()
        val d = KaliciYerelDepo(kv)
        d.pcDurumOnbellegiYaz(pc(1200, sn(0)).copy(molaKurali = k))
        esit(k, KaliciYerelDepo(BellekDepolama(kv.icerik)).molaBakiyesi()!!.kurallar)
        d.pcDurumOnbellegiYaz(pc(900, sn(60)))                                // kural gelmezse son bilinen kalır
        esit(MolaBakiyesi(900, sn(60), k), KaliciYerelDepo(BellekDepolama(kv.icerik)).molaBakiyesi())
    } }
}
