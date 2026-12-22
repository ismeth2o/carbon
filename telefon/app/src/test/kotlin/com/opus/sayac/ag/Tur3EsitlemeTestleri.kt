package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import java.io.File
import java.io.IOException
import java.time.OffsetDateTime

/*
 * 3. tur bağımsız eşitleme incelemesi (tur3/esitleme.md) telefon tarafı:
 * B1 telefon "teyit gerekli" bayrağını kasada kalıcı tutar ve teyit PC'ye ulaşana dek her eşitlemede İLK iş olarak
 *    gönderir (teyidi ağda düşüren saldırgan yeni eşleşmeyi askıda bırakamaz; PC tarafı tests/test_telefon_esitleme_tur3_eslesme.py).
 * B6 kasa okuması bir kez hata verirse süreç boyunca "eşleşme yok" sayılmaz (sahte kasa ile geçici hata).
 * B8 eşleşmiş telefonun yeniden keşfi HMAC'li (PC ortak vektörle: tests/test_telefon_esitleme_tur3_kimlik.py).
 */

private fun vektor3(ad: String): Map<String, Any?> {
    val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/kripto_v2.json")
    val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
        ?: listOf("src/test/resources/vektorler/kripto_v2.json", "app/src/test/resources/vektorler/kripto_v2.json")
            .map(::File).first { it.isFile }.readText(Charsets.UTF_8)
    return Json.oku(metin).jNesne()[ad].jNesne()
}

private val PC3 = PcAdresi("192.168.1.5", 47815)
private const val KOD3 = "ABCDEFGHJKLMNPQRSTUV"

/** Bellekte kasa; ilk [okumaHatasi] okuma geçici Keystore hatası gibi istisna verir. */
private class Tur3Kasa(var kayit: EsKaydi? = null, var okumaHatasi: Int = 0) : AnahtarKasasi {
    var okuma = 0
    override fun ozet() = kayit
    override fun oku(): EsKaydi? {
        okuma++
        if (okumaHatasi > 0) { okumaHatasi--; throw java.security.ProviderException("Keystore meşgul") }
        return kayit
    }
    override fun yaz(kayit: EsKaydi) { this.kayit = kayit }
    override fun sil() { kayit = null }
}

/** [dusur] açıkken gerçek PC'ye giden yoklama DIŞI `GET /v2/durum` isteklerini ağda düşürür (saldırgan / Wi-Fi). */
private class TeyitDusurenAg(val pc: SahtePc) : HttpTasiyici {
    var dusur = false
    var dusen = 0
    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (dusur && yol == Protokol.YOL_DURUM) { dusen++; throw IOException("düşürüldü") }
        return pc.gonder(adres, metot, yol, basliklar, govde, zamanAsimiMs)
    }
}

private fun istemci3(http: HttpTasiyici, kasa: AnahtarKasasi, pc: SahtePc, depo: SahteYerelDepo = SahteYerelDepo()) =
    WifiEsitleme(kasa, depo, http = http, kesifci = PcKesifci { emptyList() }, saatMs = { pc.saatSn * 1000 }, bekle = {},
        onayYoklamaMs = 1, onaySuresiMs = 200)

internal fun tur3EsitlemeTestleri() {
    test("Tur3 B1: teyit ağda düşerse bayrak kasada kalır; eşleşme sonunda en çok 3 deneme") { runBlocking {
        val pc = SahtePc()
        val ag = TeyitDusurenAg(pc).apply { dusur = true }
        val kasa = Tur3Kasa()
        esit(EslestirmeAdimi.Tamam("EV-PC"), istemci3(ag, kasa, pc).eslestir(PC3, KOD3, "T").toList().last())
        dogru(kasa.kayit!!.teyitGerek, "teyit gitmedi: bayrak kalıcı olmalı")
        esit(EslestirmeAkisi.TEYIT_DENEME, ag.dusen)
    } }
    test("Tur3 B1: süreç yeniden başlasa da bir sonraki eşitlemenin İLK isteği teyittir, sonra bayrak silinir") { runBlocking {
        val pc = SahtePc()
        val ag = TeyitDusurenAg(pc).apply { dusur = true }
        val kasa = Tur3Kasa()
        istemci3(ag, kasa, pc).eslestir(PC3, KOD3, "T").toList()
        ag.dusur = false
        val depo = SahteYerelDepo()
        val t = OffsetDateTime.parse("2026-12-06T10:00:00+03:00")
        depo.oturumKaydet(Oturum("0f8fad5b-d9cb-469f-a165-70867728950e", 7, t, t.plusMinutes(30), 25 * 60L,
            listOf(Aralik(t, t.plusMinutes(25)))))
        val yeni = istemci3(ag, kasa, pc, depo)                 // uygulama kapanıp açıldı (aynı kasa)
        pc.muhurluYollar.clear()
        dogru(yeni.simdiEsitle() is AgSonucu.Basarili)
        esit(Protokol.YOL_DURUM, pc.muhurluYollar.first())      // oturumlardan ÖNCE teyit
        esit(Protokol.YOL_OTURUMLAR, pc.muhurluYollar[1])
        dogru(!kasa.kayit!!.teyitGerek, "teyit ulaştı: bayrak silinmeli")
    } }
    test("Tur3 B1: teyit zamanında giderse bayrak hemen silinir; sonraki eşitlemede ayrıca teyit gitmez") { runBlocking {
        val pc = SahtePc()
        val kasa = Tur3Kasa()
        val ist = istemci3(pc, kasa, pc)
        ist.eslestir(PC3, KOD3, "T").toList()
        dogru(!kasa.kayit!!.teyitGerek)
        pc.muhurluYollar.clear()
        dogru(ist.durumAl() is AgSonucu.Basarili)
        esit(listOf(Protokol.YOL_DURUM), pc.muhurluYollar)
    } }
    test("Tur3 B1: herhangi bir doğrulanmış cevap da teyittir (bayrak silinir)") { runBlocking {
        val pc = SahtePc()
        val ag = TeyitDusurenAg(pc).apply { dusur = true }
        val kasa = Tur3Kasa()
        istemci3(ag, kasa, pc).eslestir(PC3, KOD3, "T").toList()
        ag.dusur = false
        dogru(istemci3(ag, kasa, pc).engelAl() is AgSonucu.Basarili)
        dogru(!kasa.kayit!!.teyitGerek)
    } }
    test("Tur3 B6: kasa okuması bir kez hata verirse 'eşleşme yok' önbelleğe alınmaz, sonraki çağrı yeniden okur") { runBlocking {
        val pc = SahtePc()
        val kasa0 = Tur3Kasa()
        istemci3(pc, kasa0, pc).eslestir(PC3, KOD3, "T").toList()
        val kasa = Tur3Kasa(kasa0.kayit, okumaHatasi = 1)
        val ist = istemci3(pc, kasa, pc)
        esit(AgHatasi.ESLESMEMIS, (ist.durumAl() as AgSonucu.Hata).tur)   // geçici hata: bu istek eşleşmesiz
        dogru(ist.durumAl() is AgSonucu.Basarili, "ikinci çağrı kasayı yeniden okumalı")
        esit(2, kasa.okuma)
        dogru(ist.durumAl() is AgSonucu.Basarili)
        esit(2, kasa.okuma)                                     // başarılı okuma önbellekte (her istekte Keystore yok)
    } }
    test("Tur3 B6: gerçekten kayıt yoksa (null) önbelleğe alınır, kasa her istekte okunmaz") { runBlocking {
        val pc = SahtePc()
        val kasa = Tur3Kasa()
        val ist = istemci3(pc, kasa, pc)
        esit(AgHatasi.ESLESMEMIS, (ist.durumAl() as AgSonucu.Hata).tur)
        esit(AgHatasi.ESLESMEMIS, (ist.durumAl() as AgSonucu.Hata).tur)
        esit(1, kasa.okuma)
    } }
    test("Tur3 B8: eşli keşif isteği ve cevap etiketi PC ile ortak vektörde aynı") {
        val e = vektor3("esli_kesif")
        val kok = KriptoV2.hexCoz(vektor3("hibrit_eslestirme").metin("K_kok"))!!
        esit(e.metin("K_kesif"), KriptoV2.hex(KriptoV2.kesifAnahtari(kok)))
        esit(e.metin("istek"), KriptoV2.esliKesifIstegi(kok, e.tamsayi("zaman"), e.metin("nonce")))
        esit(e.metin("cevap_etiketi"), KriptoV2.esliKesifCevapEtiketi(kok, e.metin("nonce"), e.metin("ip"),
            e.tamsayi("port").toInt()))
    }
    test("Tur3 B8: eşli keşif süzgeci etiketi doğrulananları alır; başka isteğe/IP'ye taşınan etiket geçmez") {
        val kok = ByteArray(48) { 3 }
        val n = "0123456789abcdef0123456789abcdef"
        val gercek = PcAdresi("192.168.1.20", 47816)
        val sahte = PcAdresi("192.168.1.66", 47816)
        val e = KriptoV2.esliKesifCevapEtiketi(kok, n, gercek.ip, gercek.port)
        esit(listOf(gercek), UdpKesif.esliSuz(listOf(sahte to e, gercek to e), kok, n))     // etiket IP'ye bağlı
        // başka isteğin (nonce) etiketi doğrulanmaz: hiçbiri doğrulanmadığından eski PC yolu (hepsi, mühürle sınanacak)
        esit(listOf(gercek, sahte), UdpKesif.esliSuz(listOf(gercek to e, sahte to null), kok, "f".repeat(32)))
        esit(listOf(sahte), UdpKesif.esliSuz(listOf(sahte to null), kok, n))                  // eski PC: etiketsiz aday
    }
    test("Tur3 B8: adres yeniden bulma eşli (HMAC'li) keşfi kayıttaki anahtarla yapar") { runBlocking {
        val pc = SahtePc()
        val kasa = Tur3Kasa()
        istemci3(pc, kasa, pc).eslestir(PC3, KOD3, "T").toList()
        val yeniAdres = PcAdresi("192.168.1.23", 47815)
        var esliCagri: ByteArray? = null
        val kesif = object : PcKesifci {
            override fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = error("etiketsiz keşif kullanılmamalı")
            override fun kesfetEsli(kok: ByteArray, zamanSn: Long, zamanAsimiMs: Long): List<PcAdresi> {
                esliCagri = kok; return listOf(yeniAdres)
            }
        }
        val ag = HttpTasiyici { a, m, y, b, g, z ->
            if (a == PC3) throw IOException("eski adres yok") else pc.gonder(a, m, y, b, g, z) }
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = ag, kesifci = kesif, saatMs = { pc.saatSn * 1000 }, bekle = {})
        dogru(ist.durumAl() is AgSonucu.Basarili)
        dogru(esliCagri?.contentEquals(kasa.kayit!!.kok) == true, "eşli keşif kayıttaki K_kok ile yapılmalı")
        esit(yeniAdres, kasa.kayit!!.adres)
    } }
}
