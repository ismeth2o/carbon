package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.yerelProgramiGonder
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.YerelProgram
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.time.LocalDate

/*
 * Düzeltme aşaması 2 (eşitleme) telefon testleri: PC ile sözleşme gereği aynı olması gereken saf kurallar.
 */

fun a2EsitlemeTestleri() {
    test("oturum reddi (bulgu 3): yalnız oturumun kendisinden kaynaklanan nedenler kalıcı; ic_hata ve bilinmeyen geçici") {
        for (n in listOf("gecersiz", "ders", "ders_yok", "zaman", "sure", "eski", "tekrar")) dogru(Protokol.kaliciRed(n), n)
        for (n in listOf("izin_yok", "gelecek", "ic_hata", "yeni_bir_neden", "")) dogru(!Protokol.kaliciRed(n), n)
        dogru(Protokol.pcdeVar("tekrar") && !Protokol.pcdeVar("ic_hata"))
    }
    test("dolgu (bulgu 6): POST gövdesi 512'nin katına boşlukla tamamlanır, JSON aynı okunur, sınır aşılmaz") {
        for (metin in listOf("{\"a\":1}", "{\"oturumlar\":[]}", "{\"ş\":\"ğ\"}")) {
            val ham = metin.toByteArray(Charsets.UTF_8)
            val d = Protokol.dolgu(ham)
            esit(0, d.size % Protokol.DOLGU_KOVA)
            esit(Json.oku(metin), Json.oku(String(d, Charsets.UTF_8)))
        }
        val tam = ByteArray(1024) { 'x'.code.toByte() }
        dogru(Protokol.dolgu(tam).contentEquals(tam), "zaten katı")
        esit(0, Protokol.dolgu(ByteArray(0)).size)
        val sinirda = ByteArray(64 * 1024 - KriptoV2.MUHUR_EN_KISA - 10) { ' '.code.toByte() }
        esit(sinirda.size, Protokol.dolgu(sinirda).size)       // dolgu PC'nin 64 KiB sınırını aşmaz
        // iki farklı oturum sayısı aynı kovada aynı boyda gider
        esit(Protokol.dolgu(Protokol.oturumlarGovdesi(emptyList())).size, Protokol.dolgu("{\"oturumlar\":[{}]}".toByteArray()).size)
    }
    test("saat çerçevesi (bulgu 8): fark ±60 ile sınırlı; damga PC saatine çevrilir, fark yoksa aynen") {
        esit(5L, Protokol.saatFarki(1_000_005, 1_000_000))
        esit(-60L, Protokol.saatFarki(1_000_000, 1_000_500))
        esit(1_000L, Protokol.pcZamanina(1_000, null))
        esit(970L, Protokol.pcZamanina(1_000, 30))            // telefon 30 sn ileride: PC saatinde 30 sn önce
        esit(1_060L, Protokol.pcZamanina(1_000, -500))         // sınır dışı fark kırpılır
    }
    test("saat çerçevesi (bulgu 8): bağlantısız program değişikliği ölçülen farkla PC saatinde gider") { runBlocking {
        val depo = SahteYerelDepo()
        val a = ProgramIstegi.Bugun(LocalDate.parse("2026-12-16"), mapOf(1L to 90), "eski1")
        depo.programKuyruguDegistir { YerelProgram.ekle(it, 1, a, 10_000) }
        val giden = mutableListOf<ProgramIstegi>()
        val ist = object : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
            override val olculenSaatFarkiSn: Long? = 42
            override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> {
                giden += istek
                return AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
            }
        }
        dogru(!yerelProgramiGonder(ist, depo))
        esit(listOf<ProgramIstegi>(a.copy(zaman = 10_000 - 42)), giden)
    } }
    test("keşif etiketi (bulgu 9): PC ile ortak vektör") {
        val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/kripto_v2.json")
        val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
            ?: listOf("src/test/resources/vektorler/kripto_v2.json", "app/src/test/resources/vektorler/kripto_v2.json")
                .map { java.io.File(it) }.first { it.isFile }.readText(Charsets.UTF_8)
        val v = Json.oku(metin).jNesne()["kesif_etiketi"].jNesne()
        val ka = KriptoV2.kodAnahtari(v.metin("kod"))!!
        esit(v.metin("etiket"), KriptoV2.kesifEtiketi(ka, v.metin("ip"), v.tamsayi("port").toInt()))
    }
    test("keşif etiketi (bulgu 9): cevaptan çözülür; doğrulanan PC kalır, sahteler düşer; etiketsiz eski PC aynen") {
        val ka = KriptoV2.kodAnahtari("ABCDEFGHJKLMNPQRSTUV")!!
        val gercek = PcAdresi("192.168.1.20", 47815)
        val etiket = KriptoV2.kesifEtiketi(ka, gercek.ip, gercek.port)
        esit(etiket, UdpKesif.etiketCoz("OPUS!v2 47815 $etiket"))
        esit(null, UdpKesif.etiketCoz("OPUS!v2 47815 Opus"))
        esit(null, UdpKesif.etiketCoz("OPUS!v2 47815 ${etiket.uppercase()}"))
        esit(47815, UdpKesif.cevapCoz("OPUS!v2 47815 $etiket"))        // eski çözümleyici de okur
        val sahte = PcAdresi("192.168.1.66", 47815)
        val baskaKapi = PcAdresi("192.168.1.20", 47816)
        esit(listOf(gercek), UdpKesif.etiketleSuz(listOf(sahte to null, gercek to etiket,
            baskaKapi to etiket, PcAdresi("192.168.1.67", 47815) to "0".repeat(32)), ka))
        esit(listOf(sahte, gercek), UdpKesif.etiketleSuz(listOf(sahte to null, gercek to null), ka))   // eski PC
    }
    test("keşif etiketi (bulgu 9): eşleştirme keşfi yalnız doğrulanan PC'yi döner") { runBlocking {
        val ka = KriptoV2.kodAnahtari("ABCDEFGHJKLMNPQRSTUV")!!
        val gercek = PcAdresi("192.168.1.20", 47815)
        val sahte = PcAdresi("192.168.1.66", 47815)
        val kesifci = object : PcKesifci {
            override fun kesfet(zamanAsimiMs: Long) = listOf(sahte, gercek)
            override fun kesfetEtiketli(zamanAsimiMs: Long) =
                listOf(sahte to null, gercek to KriptoV2.kesifEtiketi(ka, gercek.ip, gercek.port))
        }
        val ist = WifiEsitleme(BellekKasasi(), SahteYerelDepo(), kesifci = kesifci, bekle = {})
        esit(listOf(gercek), ist.eslestirmeIcinKesfet("abcd-efgh-jklm-npqr-stuv"))
        esit(listOf(sahte, gercek), ist.kesfet(1000))
        esit(listOf(sahte, gercek), ist.eslestirmeIcinKesfet("ZZZZZZZZZZZZZZZZZZZZ"))  // başka kod: hiçbiri doğrulanmaz
    } }
}
