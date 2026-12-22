package com.opus.sayac.ui

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.DERS_ADI_EN_COK
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.SurenEvre
import com.opus.sayac.veri.SurenOturum
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.dersAdiTemizle
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.emptyFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.time.OffsetDateTime

/*
 * Güvenlik 8 (2026-12-16):
 *  1) "Geri al" ile arka plan eşitlemesi yarışınca çalışma süresi kaybolmaz: Geri al penceresindeki oturum hiçbir
 *     eşitlemeyle gitmez (YerelDepo.gonderimiBeklet), pencere kapanınca gider.
 *  2) Telefonda eklenen ders PC'de oluşur: eşleme sonrası ders listesi, kuyruk, süren oturum, son seçim PC kimliğine
 *     geçer; geçici kimlik yeniden kullanılmaz; ad PC kuralıyla temizlenir.
 */

private val g0 = OffsetDateTime.parse("2026-12-16T10:00:00+03:00")
private fun gs(n: Long) = g0.plusSeconds(n)
private val FIZIK = Ders(5, "Fizik", "#4DC8C0", 50 * 60)

/** PC gibi davranan sahte istemci: aynı uuid'i İLK gelen hâliyle tutar, sonrakini "zaten alındı" diye atlar. */
private class DedupPc(val depo: YerelDepo) : EsitlemeIstemcisi {
    override val baglanti: StateFlow<BaglantiDurumu> = MutableStateFlow(BaglantiDurumu.Bagli("PC", null))
    /** uuid -> PC'ye yazılan net süre (ilk gelen). */
    val pcdeki = LinkedHashMap<String, Long>()
    val gelenler = mutableListOf<List<String>>()
    override suspend fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = emptyList()
    override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> = emptyFlow()
    override suspend fun eslesmeyiOnayla(): Boolean = true
    override suspend fun eslesmeyiIptal() {}
    override suspend fun eslesmeyiKaldir() {}
    override suspend fun durumAl(): AgSonucu<PcDurumu> = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun engelAl(): AgSonucu<EngelBilgisi> = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> {
        gelenler += oturumlar.map { it.uuid }
        for (o in oturumlar) if (o.uuid !in pcdeki) pcdeki[o.uuid] = o.netSn
        depo.gonderildiIsaretle(oturumlar.map { it.uuid })
        return AgSonucu.Basarili(OturumGonderimSonucu(oturumlar.map { it.uuid }, emptyList()))
    }
    override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> = AgSonucu.Basarili(Unit)
    override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
}

fun geriAlEsitlemeTestleri() {
    test("güvenlik 8: Geri al penceresinde arka plan eşitlemesi oturumu göndermez; Geri al sonrası süre kaybolmaz") { runBlocking {
        var saat = g0
        val depo = KaliciYerelDepo(BellekDepolama())
        val pc = DedupPc(depo)
        val b = Bagimliliklar(depo, pc, SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(true)), this, { saat }, { "r1" }, geriAlMs = 10_000)
        val arkaPlan = Esitleyici(b, BellekTercihleri(true))     // düzenli / hızlı eşitleme (ayrı nesne, aynı depo)
        m.dersSec(FIZIK); m.basla()
        saat = gs(600)
        val bb = m.durdur()!!
        yield()
        esit(listOf("r1"), depo.gonderilmemisOturumlar().map { it.uuid })
        esit(emptyList<String>(), depo.gonderilecekOturumlar().map { it.uuid })
        // Pencere açıkken arka plan eşitlemesi: oturum PC'ye GİTMEZ (eskiden 600 sn'lik hâli gidiyordu)
        dogru(arkaPlan.oturumlariGonder(), "eşitleme hatasız bitmeli")
        esit(0, pc.pcdeki.size)
        // Geri al: sayaç sürer, kuyruk boş
        saat = gs(601)
        dogru(m.geriAl(bb), "geri alınabilmeli")
        yield(); yield()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        esit(emptyList<String>(), depo.gonderilmemisOturumlar().map { it.uuid })
        arkaPlan.oturumlariGonder()
        esit(0, pc.pcdeki.size)
        // Yeniden durdur ve kaydet: PC tam süreyi (900 sn) alır, hiçbir saniye kaybolmaz
        saat = gs(900)
        val bb2 = m.durdur()!!
        yield()
        m.bitisiKaydet(bb2).join()
        esit(mapOf("r1" to 900L), pc.pcdeki.toMap())
        esit(emptyList<String>(), depo.gonderilmemisOturumlar().map { it.uuid })
    } }

    test("güvenlik 8: Geri al penceresi kendiliğinden kapanınca oturum gider; yeni Durdur önceki pencereyi serbest bırakır") { runBlocking {
        var saat = g0
        val depo = KaliciYerelDepo(BellekDepolama())
        val pc = DedupPc(depo)
        val b = Bagimliliklar(depo, pc, SahteEngelDenetleyici())
        var n = 0
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(true)), this, { saat }, { "p${++n}" }, geriAlMs = 10_000)
        m.dersSec(FIZIK); m.basla()
        saat = gs(300)
        m.durdur()!!
        yield()
        esit(emptyList<String>(), depo.gonderilecekOturumlar().map { it.uuid })
        // pencere içinde yeni ders başlatılıp durdurulur: önceki pencere kapanır, p1 artık gönderilebilir
        m.basla()
        saat = gs(400)
        val bb2 = m.durdur()!!
        yield()
        esit(listOf("p1"), depo.gonderilecekOturumlar().map { it.uuid })
        m.bitisiKaydet(bb2).join()
        esit(mapOf("p1" to 300L, "p2" to 100L), pc.pcdeki.toMap())
    } }

    test("güvenlik 8: bekletme güvenlik süresi dolunca (kapsam iptal olsa da) oturum yine gönderilir") { runBlocking {
        var ns = 0L
        val depo = KaliciYerelDepo(BellekDepolama(), tekduzeNs = { ns })
        val o = Oturum("b1", 5, g0, gs(60), 60, listOf(Aralik(g0, gs(60))))
        depo.gonderimiBeklet("b1")
        depo.oturumKaydet(o)
        esit(emptyList<Oturum>(), depo.gonderilecekOturumlar())
        ns = KaliciYerelDepo.BEKLETME_EN_COK_NS - 1
        esit(emptyList<Oturum>(), depo.gonderilecekOturumlar())
        ns = KaliciYerelDepo.BEKLETME_EN_COK_NS
        esit(listOf(o), depo.gonderilecekOturumlar())
        depo.gonderimiBeklet("b1"); depo.gonderimiSerbestBirak("b1")
        esit(listOf(o), depo.gonderilecekOturumlar())
        esit(listOf(o), depo.gonderilmemisOturumlar())            // ekranlar bekleyeni yine "gönderilmedi" görür
    } }

    test("güvenlik 8: ders adı PC kuralıyla temizlenir") {
        esit("Tarih Bölüm 2", dersAdiTemizle("  Tarih   Bölüm\t2 "))
        esit("bFizik/b", dersAdiTemizle("<b>Fizik</b>"))
        esit("Kimya", dersAdiTemizle("Ki‮mya​\u0000"))
        esit("Mat Geo", dersAdiTemizle("Mat\nGeo"))
        for (kotu in listOf("", "   ", "<>", "‮", "x".repeat(DERS_ADI_EN_COK + 1))) esit(null, dersAdiTemizle(kotu))
        esit("ğ".repeat(DERS_ADI_EN_COK), dersAdiTemizle("ğ".repeat(DERS_ADI_EN_COK)))
        esit("😀".repeat(DERS_ADI_EN_COK), dersAdiTemizle("😀".repeat(DERS_ADI_EN_COK)))   // karakter = kod noktası
    }

    test("güvenlik 8: telefonda eklenen ders PC kimliğine geçer (liste, kuyruk, süren, son seçim; kalıcı)") { runBlocking {
        val saklama = BellekDepolama()
        val depo = KaliciYerelDepo(saklama)
        depo.dersleriYaz(listOf(FIZIK))
        val bio = depo.dersEkle("  Biyoloji ", "#35C987", 1800)
        esit("Biyoloji", bio.ad); dogru(bio.id < 0, "geçici kimlik negatif")
        esit(FIZIK, depo.dersEkle("fizik", "#35C987", 600))          // aynı adlı ders zaten var: o seçilir
        depo.sonSecilenDersiYaz(bio.id)
        val o = Oturum("t1", bio.id, g0, gs(600), 600, listOf(Aralik(g0, gs(600))))
        depo.oturumKaydet(o)
        depo.surenOturumYaz(SurenOturum(SurenEvre.CALISIYOR, bio, "t2", gs(700), emptyList(), gs(700), null))
        depo.dersKimligiDegistir(bio.id, Ders(41, "Biyoloji", "#35C987"))
        esit(listOf(5L, 41L), depo.dersler.first().map { it.id })
        esit(1800L, depo.dersler.first().last().planSn)               // telefonda verilen hedef korunur
        esit(listOf(41L), depo.gonderilmemisOturumlar().map { it.dersId })
        esit(41L, depo.surenOturum()?.ders?.id)
        esit(41L, depo.sonSecilenDers())
        // bellekteki sayaç eski kimliği taşısa da kayıtlar PC kimliğiyle tutulur
        depo.oturumKaydet(o.copy(uuid = "t3"))
        esit(41L, depo.gonderilmemisOturumlar().first { it.uuid == "t3" }.dersId)
        depo.surenOturumYaz(SurenOturum(SurenEvre.DURAKLATILDI, bio, "t2", gs(700), emptyList(), null, null))
        esit(41L, depo.surenOturum()?.ders?.id)
        // PC listesi gelince çift ders yok
        depo.dersleriYaz(listOf(FIZIK, Ders(41, "Biyoloji", "#35C987")))
        esit(listOf(5L, 41L), depo.dersler.first().map { it.id })
        // yeniden açılış: eşleme kalıcı, geçici kimlik yeniden verilmez
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.icerik))
        d2.oturumKaydet(o.copy(uuid = "t4"))
        esit(41L, d2.gonderilmemisOturumlar().first { it.uuid == "t4" }.dersId)
        val yeni = d2.dersEkle("Tarih", "#35C987", 600)
        dogru(yeni.id < bio.id, "eşlenmiş geçici kimlik (${bio.id}) yeniden verilmemeli: ${yeni.id}")
        // aynı PC dersine eşlenen ikinci yerel ders: listede tek kalır
        d2.dersKimligiDegistir(yeni.id, Ders(41, "Biyoloji", "#35C987"))
        esit(listOf(5L, 41L), d2.dersler.first().map { it.id })
        // geçersiz eşleme yok sayılır
        d2.dersKimligiDegistir(5, Ders(99, "x", "")); d2.dersKimligiDegistir(-50, Ders(0, "x", ""))
        esit(listOf(5L, 41L), d2.dersler.first().map { it.id })
    } }
}
