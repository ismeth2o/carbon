package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.MolaBakiyesi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.molaHakkiHesapla
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Bulgu 2 (bağımsız inceleme, 20 Aralık): oturum PC'ye gönderilip "gönderildi" işaretlendikten sonra `/v2/durum`
 * alınamazsa (ağ koptu, 503, imza hatası) önbellekteki mola bakiyesi bayat kalırken oturum hesaptan çıkıyordu: hak
 * şişiyor (kullanılan mola düşülmüyor) ya da düşüyordu (tahmini kazanç eklenmiyor). Artık o ara durumda oturum bayat
 * bakiyeye karşı yerelden sayılmaya devam eder; bakiye o gönderimden SONRA alınınca hesaptan çıkar.
 */

private val t0 = OffsetDateTime.parse("2026-12-20T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private fun ms(n: Long) = sn(n).toInstant().toEpochMilli()
private val MAT = Ders(4, "Matematik", "#5AA0FF", 3600)

private fun pc(bakiye: Long, alindi: OffsetDateTime?) =
    PcDurumu("PC", t0, null, BugunOzeti(0, 0, emptyList()), listOf(MAT), bakiye, alindi = alindi)

/** 2 saat çalışma, 45 dk "Mola kullan" (incelemedeki örnek). */
private val DERS = Oturum("u1", 4, t0, sn(2 * 3600 + 45 * 60), 2 * 3600,
    listOf(Aralik(t0, sn(3600)), Aralik(sn(3600 + 45 * 60), sn(2 * 3600 + 45 * 60))), molaSn = 45 * 60)

private fun hak(d: KaliciYerelDepo, simdi: OffsetDateTime) = runBlocking {
    molaHakkiHesapla(d.molaBakiyesi(), d.molaHesabindakiOturumlar(), simdi)!!.sn
}

fun molaAraDurumTestleri() {
    test("bulgu 2: gönderildi işaretli ama bakiye gelmedi -> hak gönderim öncesiyle aynı (şişmez, düşmez)") { runBlocking {
        var duvar = ms(3 * 3600)
        val d = KaliciYerelDepo(BellekDepolama(), duvarMs = { duvar })
        d.pcDurumOnbellegiYaz(pc(3600, sn(0)))                       // PC bakiyesi 60 dk (dersten önce alındı)
        d.oturumKaydet(DERS)
        val simdi = sn(3 * 3600)
        val once = hak(d, simdi)
        esit(3600L - 45 * 60 + 1200, once)                           // 60 - 45 kullanılan + 20 dk tahmini (2 sa, 60->10)
        d.gonderildiIsaretle(listOf("u1"))                           // POST başarılı...
        esit(once, hak(d, simdi))                                    // ...ama durum gelmedi: aynı hak
        esit(listOf("u1"), d.molaHesabindakiOturumlar().map { it.uuid })
        dogru(d.gonderilmemisOturumlar().isEmpty(), "kuyruk boş (yeniden gönderilmez)")
    } }

    test("bulgu 2: ara durum yeniden açılışta da korunur; bakiye gönderimden sonra gelince oturum hesaptan çıkar") { runBlocking {
        val kv = BellekDepolama()
        val d = KaliciYerelDepo(kv, duvarMs = { ms(3 * 3600) })
        d.pcDurumOnbellegiYaz(pc(3600, sn(0)))
        d.oturumKaydet(DERS)
        d.gonderildiIsaretle(listOf("u1"))
        val kv2 = BellekDepolama(kv.icerik)
        val acilis = KaliciYerelDepo(kv2)
        esit(listOf("u1"), acilis.molaHesabindakiOturumlar().map { it.uuid })
        // Gönderimden ÖNCE alınmış bir cevap (eşzamanlı eski istek) bakiyeyi değiştirir ama oturumu hesaptan çıkarmaz.
        acilis.pcDurumOnbellegiYaz(pc(3600, sn(3 * 3600 - 5)))
        esit(listOf("u1"), acilis.molaHesabindakiOturumlar().map { it.uuid })
        // PC dersi işledi: 60 - 45 + 20 = 35 dk. Gönderimden sonra alınan bakiye esas olur, iki kez sayılmaz.
        acilis.pcDurumOnbellegiYaz(pc(35 * 60, sn(3 * 3600 + 2)))
        esit(emptyList<String>(), acilis.molaHesabindakiOturumlar().map { it.uuid })
        esit(35 * 60L, hak(acilis, sn(3 * 3600 + 2)))
        esit(emptyList<String>(), KaliciYerelDepo(BellekDepolama(kv2.icerik)).molaHesabindakiOturumlar().map { it.uuid })
    } }

    test("bulgu 2: reddedilen oturum ve eşleşmenin kalkması bekletmeyi bırakır; alınma anı bilinmeyen durum hepsini kapatır") { runBlocking {
        val d = KaliciYerelDepo(BellekDepolama(), duvarMs = { ms(100) })
        d.pcDurumOnbellegiYaz(pc(600, sn(0)))
        d.oturumKaydet(DERS)
        d.oturumKaydet(DERS.copy(uuid = "u2"))
        d.reddedildiIsaretle(mapOf("u2" to "sure"))                  // PC'de yok: bakiyeye hiç girmeyecek
        d.gonderildiIsaretle(listOf("u1", "u2"))
        esit(listOf("u1"), d.molaHesabindakiOturumlar().map { it.uuid })
        d.pcDurumOnbellegiYaz(pc(600, null))
        esit(emptyList<String>(), d.molaHesabindakiOturumlar().map { it.uuid })
        d.oturumKaydet(DERS.copy(uuid = "u3"))
        d.gonderildiIsaretle(listOf("u3"))
        d.pcDurumOnbellegiSil()
        esit(emptyList<String>(), d.molaHesabindakiOturumlar().map { it.uuid })
    } }

    test("bulgu 2: zaten gönderilmiş oturumun yeniden işaretlenmesi bekletme açmaz (PC'nin 'tekrar' cevabı)") { runBlocking {
        var duvar = ms(100)
        val d = KaliciYerelDepo(BellekDepolama(), duvarMs = { duvar })
        d.oturumKaydet(DERS)
        d.gonderildiIsaretle(listOf("u1"))
        d.pcDurumOnbellegiYaz(pc(600, sn(200)))
        duvar = ms(300)
        d.gonderildiIsaretle(listOf("u1"))
        esit(emptyList<String>(), d.molaHesabindakiOturumlar().map { it.uuid })
    } }

    test("bulgu 2: AnaModel Mola kartı, gönderim ile durum arasında kopan eşitlemede aynı hakkı gösterir") { runBlocking {
        val d = KaliciYerelDepo(BellekDepolama(), duvarMs = { ms(3 * 3600) })
        d.pcDurumOnbellegiYaz(pc(3600, sn(0)))
        d.oturumKaydet(DERS)
        val b = Bagimliliklar(d, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { sn(3 * 3600) })
        m.geriYukleme.join()
        m.molaHakkiniTazele().join()
        val once = m.kalanMolaHakki()
        d.gonderildiIsaretle(listOf("u1"))
        m.molaHakkiniTazele().join()
        esit(once, m.kalanMolaHakki())
        esit(MolaBakiyesi(3600, sn(0)), d.molaBakiyesi())
    } }
}
