package com.opus.sayac.ui

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.istatistik.Donem
import com.opus.sayac.ui.istatistik.istatistikOzeti
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Kalite kontrolü (2026-12-07) ek testleri: ana model uç durumları, gün dönümü, gönderim sonrası toplam, istatistikte
 * çift sayım yokluğu, kalıcı süren oturum biçimi. TestKosucu.main'den `kaliteTestleri()` ile çağrılır.
 */

private val k0 = OffsetDateTime.parse("2026-12-06T14:00:00+03:00")
private fun ks(n: Long) = k0.plusSeconds(n)
private val FIZIK = Ders(1, "Fizik", "#4DC8C0", 50 * 60)
private val KIM = Ders(3, "Kimya", "#B48CFF", 50 * 60)

/** Gönderilenleri "gönderildi" işaretleyen, durum cevabı sabit sahte istemci. */
private class BasitEsitleme(val depo: YerelDepo?, var pc: PcDurumu? = null) : EsitlemeIstemcisi {
    override val baglanti: StateFlow<BaglantiDurumu> = MutableStateFlow(BaglantiDurumu.Bagli("PC", null))
    val gonderilen = mutableListOf<Oturum>()
    override suspend fun kesfet(zamanAsimiMs: Long) = emptyList<PcAdresi>()
    override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> = emptyFlow()
    override suspend fun eslesmeyiOnayla() = true
    override suspend fun eslesmeyiIptal() {}
    override suspend fun eslesmeyiKaldir() {}
    override suspend fun durumAl(): AgSonucu<PcDurumu> = pc?.let { AgSonucu.Basarili(it) } ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun engelAl(): AgSonucu<EngelBilgisi> = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> {
        gonderilen += oturumlar
        depo?.gonderildiIsaretle(oturumlar.map { it.uuid })
        return AgSonucu.Basarili(OturumGonderimSonucu(oturumlar.map { it.uuid }, emptyList()))
    }
    override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> = AgSonucu.Basarili(Unit)
    override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> =
        pc?.let { AgSonucu.Basarili(EsitlemeOzeti(it, null)) } ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
}

private fun pcBugun(simdi: OffsetDateTime, toplamSn: Long, kimyaSn: Long = toplamSn) = PcDurumu(
    "PC", simdi, null, BugunOzeti(toplamSn, 0, listOf(DersGunluk(3, "Kimya", "#B48CFF", kimyaSn, 0))),
    listOf(KIM), 0,
)

fun kaliteTestleri() {
    // ---------------------------------------------------------------- Bulgu adayları (beklenen davranış)

    test("kalite: Geri al penceresinde yeni ders başlatılırsa eski bitiş kaydı yeni dersin engelini kapatmamalı") { runBlocking {
        var saat = k0
        val depo = SahteYerelDepo()
        val engel = SahteEngelDenetleyici()
        val b = Bagimliliklar(depo, BasitEsitleme(depo), engel)
        var n = 0
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "u${++n}" })
        m.dersSec(KIM); m.basla()
        saat = ks(600)
        val bb = m.durdur()!!                    // snackbar 3 sn açık
        saat = ks(601)
        m.dersSec(FIZIK); m.basla()              // kullanıcı hemen yeni ders başlattı
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        m.bitisiKaydet(bb).join()                // 3 sn doldu, eski oturum kaydedilir
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        esit(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), engel.durum.value)
    } }

    test("kalite: durdur sonrası bitiş kaydı hiç çalışmazsa (ekran döndü / sekme değişti) ders seçimi oturumu yok etmemeli") { runBlocking {
        var saat = k0
        val saklama = BellekDepolama()
        val depo = KaliciYerelDepo(saklama)
        val b = Bagimliliklar(depo, BasitEsitleme(depo), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "kayip" })
        m.dersSec(KIM); m.basla()
        saat = ks(1500)
        m.durdur()!!                             // rememberCoroutineScope iptal oldu: geriAl/bitisiKaydet yok
        m.dersSec(FIZIK)                         // kullanıcı başka ders seçti
        yield()
        val depo2 = KaliciYerelDepo(BellekDepolama(saklama.icerik))   // süreç yeniden açıldı
        val kuyrukta = depo2.gonderilmemisOturumlar().any { it.uuid == "kayip" }
        val suruyor = depo2.surenOturum()?.uuid == "kayip"
        dogru(kuyrukta || suruyor, "25 dk'lık oturum ne kuyrukta ne süren kayıtta: kayboldu")
    } }

    test("kalite: saat geri alınınca (NTP/elle) durdurulan oturumun çalışılan süresi kaybolmamalı") {
        val s0 = com.opus.sayac.ui.ana.Sayac().basla(KIM, "geri", k0)
        val s1 = s0.duraklat(ks(1500))
        val (_, o) = s1.bitir(ks(-600))          // telefon saati 35 dk geri gitti
        dogru(o != null, "25 dk çalışma kaydedilmedi (oturum null)")
    }

    test("kalite: gece yarısını aşan süren ders, bittiğinde bugünün toplamı geriye düşmemeli") {
        val bas = OffsetDateTime.parse("2026-12-06T23:50:00+03:00")
        val simdi = OffsetDateTime.parse("2026-12-07T00:10:00+03:00")
        // Bulgu 9: "bugün" PC'nin mantıksal günü (00:10 hâlâ 6 Aralık); süren ve biten ders aynı güne sayılır.
        val bugun = com.opus.sayac.ui.ana.toplamGunu(simdi)
        esit(bas.toLocalDate(), bugun)
        val s = com.opus.sayac.ui.ana.Sayac().basla(KIM, "gece", bas)
        val surerken = gunOzeti(bugun, null, emptyList(), emptySet(), s.gecenSn(simdi), s.basladi).toplamSn
        val (_, o) = s.bitir(simdi)
        val bittikten = gunOzeti(bugun, null, listOfNotNull(o), setOf("gece"), 0).toplamSn
        esit(1200L, surerken)
        esit(surerken, bittikten)
    }

    test("kalite: ders bitip PC'ye gönderilince 'Bugün' toplamı (bir sonraki eşitlemeye dek) düşmemeli") { runBlocking {
        var saat = k0
        val depo = SahteYerelDepo()
        val pc = pcBugun(k0, 20 * 60)            // PC önbelleği: ders başlamadan önceki durum
        depo.pcDurumOnbellegiYaz(pc)
        val es = BasitEsitleme(depo, pc)
        val b = Bagimliliklar(depo, es, SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(true)), this, { saat }, { "g1" })
        m.dersSec(KIM); m.basla()
        saat = ks(25 * 60)
        val bugun = k0.toLocalDate()
        val surerken = gunOzeti(bugun, depo.pcDurumOnbellegi(), depo.gununOturumlari(bugun).first(),
            depo.gonderilmemisOturumlar().map { it.uuid }.toSet(), m.sayac.value.gecenSn(saat)).toplamSn
        m.bitisiKaydet(m.durdur()!!).join()
        esit(1, es.gonderilen.size)
        val sonra = gunOzeti(bugun, depo.pcDurumOnbellegi(), depo.gununOturumlari(bugun).first(),
            depo.gonderilmemisOturumlar().map { it.uuid }.toSet(), 0).toplamSn
        esit(45 * 60L, surerken)
        esit(surerken, sonra)
    } }

    // ---------------------------------------------------------------- Doğrulamalar (beklenen: geçer)

    test("kalite: aynı uuid iki kez kaydedilince kuyrukta tek oturum (idempotent)") { runBlocking {
        val depo = SahteYerelDepo()
        val o = Oturum("ayni", 3, k0, ks(600), 600, listOf(Aralik(k0, ks(600))))
        depo.oturumKaydet(o); depo.oturumKaydet(o)
        esit(1, depo.gonderilmemisOturumlar().size)
        depo.gonderildiIsaretle(listOf("ayni"))
        depo.gonderildiIsaretle(listOf("ayni", "yok"))
        esit(0, depo.gonderilmemisOturumlar().size)
        esit(1, depo.gununOturumlari(k0.toLocalDate()).first().size)
    } }

    test("kalite: süren oturum MOLA ve DURAKLATILDI evrelerinde de kalıcı kayıttan aynen döner") { runBlocking {
        for (adim in listOf("mola", "durakla")) {
            var saat = k0
            val saklama = BellekDepolama()
            val depo = KaliciYerelDepo(saklama)
            val b = Bagimliliklar(depo, BasitEsitleme(depo), SahteEngelDenetleyici())
            val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "k-$adim" })
            m.dersSec(Ders(5, "Ad, virgüllü\nsatır %20", "#112233", 1200)); m.basla()
            saat = ks(300); if (adim == "mola") m.molaVer() else m.duraklat()
            yield()
            val onceki = m.sayac.value
            val depo2 = KaliciYerelDepo(BellekDepolama(saklama.icerik))
            val b2 = Bagimliliklar(depo2, BasitEsitleme(depo2), SahteEngelDenetleyici())
            val m2 = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { saat })
            yield()
            esit(onceki, m2.sayac.value)
            saat = ks(900)
            esit(300L, m2.sayac.value.gecenSn(saat))        // mola/duraklama süresi sayılmaz
        }
    } }

    test("kalite: mola sonrası bitirilen oturumda mola aralığı yok, net süre yalnız çalışma") { runBlocking {
        var saat = k0
        val depo = SahteYerelDepo()
        val b = Bagimliliklar(depo, BasitEsitleme(depo), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "m1" })
        m.dersSec(KIM); m.basla()
        saat = ks(600); m.molaVer()
        saat = ks(900); m.molayiBitir()
        saat = ks(1200); m.duraklat()
        saat = ks(1300); m.molaVer()             // duraklatılmışken mola
        saat = ks(1400); m.molayiBitir()
        saat = ks(1500)
        m.bitisiKaydet(m.durdur()!!).join()
        val o = depo.gonderilmemisOturumlar().single()
        esit(listOf(Aralik(k0, ks(600)), Aralik(ks(900), ks(1200)), Aralik(ks(1400), ks(1500))), o.araliklar)
        esit(1000L, o.netSn)
        esit(null, com.opus.sayac.veri.oturumHatasi(o))
        esit(2, m.molalar.value.size)
    } }

    test("kalite: istatistik Bugün — PC'ye ulaşmış telefon oturumu bir kez sayılır, ulaşmamış eklenir") {
        val bugun = k0.toLocalDate()
        val gitmis = Oturum("gitti", 3, k0, ks(1800), 1800, listOf(Aralik(k0, ks(1800))))
        val gitmemis = Oturum("bekliyor", 3, ks(3600), ks(4200), 600, listOf(Aralik(ks(3600), ks(4200))))
        // PC toplamı telefonun 30 dk'sını zaten içerir (ör. 30 dk telefon + 15 dk yalnız PC = 45 dk).
        val pc = pcBugun(ks(5000), 45 * 60)
        val oz = istatistikOzeti(Donem.BUGUN, bugun, pc, listOf(KIM), listOf(gitmis, gitmemis), setOf("bekliyor"), null)
        esit(55 * 60L, oz.toplamSn)
        esit(40 * 60L, oz.telefonSn)
        esit(15 * 60L, oz.pcSn)
        val hafta = istatistikOzeti(Donem.YEDI, bugun, pc, listOf(KIM), listOf(gitmis, gitmemis), setOf("bekliyor"), null)
        esit(55 * 60L, hafta.toplamSn)
    }

    test("kalite: gün özeti — dünkü oturum ve dünkü PC önbelleği bugüne girmez") {
        val bugun = LocalDate.of(2026, 12, 7)
        val dun = Oturum("dun", 3, k0, ks(600), 600, listOf(Aralik(k0, ks(600))))
        val oz = gunOzeti(bugun, pcBugun(k0, 3600), listOf(dun), setOf("dun"), 0)
        esit(0L, oz.toplamSn); esit(false, oz.pcVar)
    }

    // ---------------------------------------------------------------- 2. tur (kodcu düzeltmesi sonrası)

    test("kalite 2: molada uygulama kapanıp saatler sonra açılınca görülmeyen süre çalışma sayılmamalı") { runBlocking {
        var saat = k0
        val saklama = BellekDepolama()
        val depo = KaliciYerelDepo(saklama)
        val b = Bagimliliklar(depo, BasitEsitleme(depo), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "mola-uzun" })
        m.dersSec(KIM); m.basla()
        saat = ks(1500); m.molaVer()             // 25 dk çalıştı, molaya çıktı, telefonu bıraktı
        yield()
        saat = ks(1500 + 3 * 3600)               // 3 saat sonra açtı (süreç ölmüştü)
        val depo2 = KaliciYerelDepo(BellekDepolama(saklama.icerik))
        val b2 = Bagimliliklar(depo2, BasitEsitleme(depo2), SahteEngelDenetleyici())
        val m2 = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { saat })
        yield()
        val g = m2.sayac.value.gecenSn(saat)
        dogru(g <= 1500 + 60, "molada geçen 3 saatin ${(g - 1500) / 60} dk'sı çalışma sayıldı (gecen=$g sn)")
    } }

    test("kalite 2: telefon saati PC'den ileriyse, gönderilip PC özetine girmiş oturum iki kez sayılmamalı") {
        val bugun = k0.toLocalDate()
        // Telefon saati PC'den 20 sn ileri: oturum telefona göre 14:25:00'te bitti, PC özeti PC saatine göre 14:24:50.
        val o = Oturum("ileri", 3, k0, ks(1500), 1500, listOf(Aralik(k0, ks(1500))))
        val pc = pcBugun(ks(1490), 1500)          // PC özeti oturumu (25 dk) zaten içeriyor
        val oz = gunOzeti(bugun, pc, listOf(o), emptySet(), 0)
        esit(1500L, oz.toplamSn)
    }

    test("kalite 2: Durdur → Geri al → Durdur: kuyrukta tek oturum, süren kayıt yok, engel kapalı") { runBlocking {
        var saat = k0
        val depo = SahteYerelDepo()
        val engel = SahteEngelDenetleyici()
        val b = Bagimliliklar(depo, BasitEsitleme(depo), engel)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "gg" }, geriAlMs = 10_000)
        m.dersSec(KIM); m.basla()
        saat = ks(600)
        val bb = m.durdur()!!
        yield()
        dogru(m.geriAl(bb), "geri alınamadı")
        yield(); yield()
        esit(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), engel.durum.value)
        esit(0, depo.gonderilmemisOturumlar().size)
        saat = ks(900)
        val bb2 = m.durdur()!!
        yield()
        m.bitisiKaydet(bb2).join()
        esit(listOf(900L), depo.gonderilmemisOturumlar().map { it.netSn })
        esit(null, depo.surenOturum())
        esit(EngelDurumu.Hazir(false, null, null), engel.durum.value)
    } }
}
