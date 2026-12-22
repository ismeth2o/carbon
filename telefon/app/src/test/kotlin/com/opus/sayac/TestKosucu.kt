package com.opus.sayac

import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.oturumlariBol
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime
import kotlin.system.exitProcess

/*
 * JUnit'siz birim test koşucusu (üçüncü taraf test çatısı onaylı değil). `gradlew birimTest` çalıştırır.
 * Yeni test: `test("ad") { ... }` ekle; doğrulama için `esit` / `dogru` kullan.
 */

private var basarisiz = 0
private var gecen = 0

internal fun test(ad: String, govde: () -> Unit) {
    try {
        govde(); gecen++; println("GEÇTİ   $ad")
    } catch (t: Throwable) {
        basarisiz++; println("KALDI   $ad -> ${t.message}")
    }
}

internal fun <T> esit(beklenen: T, gercek: T) {
    if (beklenen != gercek) throw AssertionError("beklenen <$beklenen>, gelen <$gercek>")
}

internal fun dogru(kosul: Boolean, mesaj: String = "koşul yanlış") { if (!kosul) throw AssertionError(mesaj) }

private val t0 = OffsetDateTime.parse("2026-12-06T10:00:00+03:00")
private fun dk(n: Long) = t0.plusMinutes(n)

private fun oturum(uuid: String, araliklar: List<Aralik>, netSn: Long = araliklar.sumOf { it.sureSn }) =
    Oturum(uuid, 1, t0, dk(120), netSn, araliklar)

fun main() {
    test("geçerli oturum kabul") {
        esit(null, oturumHatasi(oturum("a", listOf(Aralik(dk(0), dk(25)), Aralik(dk(30), dk(55))))))
    }
    test("aralıksız oturum: zaman") { esit("zaman", oturumHatasi(oturum("a", emptyList()))) }
    test("üst üste aralık: zaman") {
        esit("zaman", oturumHatasi(oturum("a", listOf(Aralik(dk(0), dk(25)), Aralik(dk(20), dk(40))))))
    }
    test("oturum dışına taşan aralık: zaman") {
        esit("zaman", oturumHatasi(oturum("a", listOf(Aralik(dk(100), dk(130))))))
    }
    test("net_sn tutarsız: sure") {
        esit("sure", oturumHatasi(oturum("a", listOf(Aralik(dk(0), dk(25))), netSn = 25 * 60 + 5)))
    }
    test("aralık başına 1 sn yuvarlama payı") {
        esit(null, oturumHatasi(oturum("a", listOf(Aralik(dk(0), dk(25)), Aralik(dk(30), dk(40))), netSn = 35 * 60 + 2)))
    }
    test("bölme: 500 sınırı aşılmaz, sıra korunur") {
        val a = List(300) { Aralik(dk(0), dk(0).plusSeconds(1)) }
        val parcalar = oturumlariBol(listOf(oturum("1", a), oturum("2", a), oturum("3", a.take(200))))
        esit(listOf(listOf("1"), listOf("2", "3")), parcalar.map { p -> p.map { it.uuid } })
        dogru(parcalar.all { p -> p.sumOf { it.araliklar.size } <= 500 })
    }
    test("bölme: boş liste") { esit(0, oturumlariBol(emptyList()).size) }
    test("elle engel süresi yalnız null|25|50") {
        ElleEngelIstegi.Baslat(null); ElleEngelIstegi.Baslat(25); ElleEngelIstegi.Baslat(50)
        dogru(runCatching { ElleEngelIstegi.Baslat(30) }.isFailure, "30 dk kabul edilmemeli")
    }
    test("sahte depo: PC listesi yerel dersi korur, gönderildi işareti") { runBlocking {
        val d = SahteYerelDepo()
        val yerel = d.dersEkle("Yeni", "#35C987", 3000)
        d.dersleriYaz(listOf(Ders(7, "Kimya", "#4DC8C0", 3000)))
        esit(listOf(7L, yerel.id), d.dersler.first().map { it.id })
        d.oturumKaydet(oturum("u1", listOf(Aralik(dk(0), dk(10)))))
        d.oturumKaydet(oturum("u2", listOf(Aralik(dk(0), dk(10)))))
        d.gonderildiIsaretle(listOf("u1"))
        esit(listOf("u2"), d.gonderilmemisOturumlar().map { it.uuid })
    } }
    com.opus.sayac.engel.engelTestleri()
    com.opus.sayac.ag.agTestleri()
    com.opus.sayac.ui.uiTestleri()
    com.opus.sayac.ui.istatistik.istatistikTestleri()
    com.opus.sayac.ui.istatistik.gecmisTestleri()
    com.opus.sayac.ag.gecmisAgTestleri()
    com.opus.sayac.ui.kaliteTestleri()
    com.opus.sayac.ui.duzeltmeTestleri()
    com.opus.sayac.ui.geriAlEsitlemeTestleri()
    com.opus.sayac.ui.bildirim.asama2Testleri()
    com.opus.sayac.ui.bildirim.zorlamaTestleri()
    com.opus.sayac.ui.bildirim.shortsKacisTestleri()
    com.opus.sayac.veri.programTestleri()
    com.opus.sayac.veri.planliSaatTestleri()
    com.opus.sayac.veri.guvenlik6Testleri()
    com.opus.sayac.engel.guvenlikTestleri()
    com.opus.sayac.ag.saldiriTestleri()
    com.opus.sayac.ag.adresDegisimiTestleri()
    com.opus.sayac.ui.ana.kapanisTestleri()
    com.opus.sayac.ui.ana.donmaTestleri()
    com.opus.sayac.ui.ana.uyariTestleri()
    com.opus.sayac.engel.dnsSaldiriTestleri()
    com.opus.sayac.ag.saldiri7Testleri()
    com.opus.sayac.engel.takvimEngelTestleri()
    com.opus.sayac.engel.takvimGuvenlikTestleri()
    com.opus.sayac.engel.yerelTakvimTestleri()
    com.opus.sayac.ui.ayarlar.bilgiTestleri()
    // Aşama 3: her iş kendi dosyasına yazar (çakışmasın diye satırlar önceden konuldu).
    com.opus.sayac.asama3.durtuTestleri()
    com.opus.sayac.asama3.a1Testleri()
    com.opus.sayac.asama3.a2Testleri()
    com.opus.sayac.asama3.a3Testleri()
    com.opus.sayac.asama3.a4Testleri()
    com.opus.sayac.asama3.a6Testleri()
    com.opus.sayac.asama3.g02Testleri()
    com.opus.sayac.asama3.g05Testleri()
    com.opus.sayac.asama3.fTelTestleri()
    com.opus.sayac.asama3.g15Testleri()
    // Günlük kullanım eklemeleri (12 Aralık sözleşmesi, telefon).
    com.opus.sayac.asama3.gunlukTestleri()
    // Günlük eklemeler güvenlik turu (12 Aralık): K-TEL-1 … K-TEL-11 gerileme testleri.
    com.opus.sayac.asama3.gunlukGuvenlikTestleri()

    // Telefonu bağımsızlaştırma (16 Aralık): bağlantısız program düzenleme, ders hedefi.
    com.opus.sayac.veri.yerelProgramTestleri()
    com.opus.sayac.ui.ana.molaSekmesiTestleri()
    com.opus.sayac.ui.ana.onerilerTestleri()
    com.opus.sayac.inceleme.gunSiniriTestleri()
    // 20 Aralık: uzun oturum bölme, kalıcı redde silmeme, saat farkı teşhisi.
    com.opus.sayac.ag.uzunOturumTestleri()
    // 20 Aralık düzeltme aşaması 2 (eşitleme): oturum reddi, saat çerçevesi, keşif etiketi.
    com.opus.sayac.ag.a2EsitlemeTestleri()
    com.opus.sayac.ag.a3EsitlemeTestleri()
    com.opus.sayac.ag.tur3EsitlemeTestleri()
    // 20 Aralık bağımsız inceleme (telefon, ağ hariç): bulgu başına davranış testleri.
    com.opus.sayac.inceleme.molaAraDurumTestleri()
    com.opus.sayac.inceleme.gunKuraliTestleri()
    com.opus.sayac.inceleme.yenidenBaslatmaTestleri()
    com.opus.sayac.inceleme.engelBaslatmaTestleri()
    com.opus.sayac.inceleme.engelOlayTestleri()
    com.opus.sayac.inceleme.depoYazimTestleri()
    com.opus.sayac.inceleme.dnsKararTestleri()
    com.opus.sayac.inceleme.ekranSaatiTestleri()
    com.opus.sayac.inceleme.gozdenGecirmeTestleri()
    com.opus.sayac.inceleme.tur2TelefonTestleri()
    com.opus.sayac.inceleme.tur3EszamanlilikTestleri()
    com.opus.sayac.inceleme.tur3TelefonTestleri()
    // Aşama 3 birleştirme: engel kırılmaları PC'ye (POST /v2/engel-olaylari).
    com.opus.sayac.ag.engelOlayAgTestleri()
    // 20 Aralık bağımsız inceleme: kapsam testleri (her alan kendi dosyasında).
    com.opus.sayac.kapsam.kapsamSayacTestleri()
    com.opus.sayac.kapsam.kapsamMolaTestleri()
    com.opus.sayac.kapsam.kapsamEsitlemeTestleri()
    com.opus.sayac.kapsam.kapsamEngelTestleri()
    // Depo hata yolları (okuma hatası, karantina) ve tutarlılık testleri.
    com.opus.sayac.veri.depoHataYoluTestleri()
    com.opus.sayac.veri.tutarlilikTestleri()
    com.opus.sayac.ui.ana.molaTazelemeTestleri()
    com.opus.sayac.ui.periyodikIsTestleri()

    println("\nToplam: ${gecen + basarisiz}, geçen: $gecen, kalan: $basarisiz")
    if (basarisiz > 0) exitProcess(1)
}
