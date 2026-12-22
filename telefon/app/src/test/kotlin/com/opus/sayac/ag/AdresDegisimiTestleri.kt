package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate

/*
 * PC'nin IP'si (ya da kapısı) değişince eşleşme bozulmasın (2026-12-11): kayıtlı adrese ulaşılamazsa kısa keşif, aday
 * adres YALNIZ eşleşme anahtarıyla mühürlü cevap verebilirse benimsenir. Ağdaki sahte cihaz (çöp cevap, başka anahtar,
 * eski cevabın tekrarı, şifresiz 401) benimsenmez; idempotent olmayan istek yeniden gönderilmez; keşif sınırlıdır.
 */

private val ESKI = PcAdresi("192.168.1.5", 47815)
private val YENI = PcAdresi("192.168.1.23", 47815)
private val SAHTE = PcAdresi("192.168.1.66", 47815)

/** Ev ağı: gerçek PC [pc] adresinde; [sahteler] ağdaki başka cihazlar; diğer adreslere bağlanılamaz. */
private class EvAgi(val kok: ByteArray) : HttpTasiyici {
    var saatSn = 1_800_000_000L
    var pc: PcAdresi? = ESKI
    val sahteler = mutableMapOf<PcAdresi, (String, String, Map<String, String>) -> HamCevap>()
    /** Her bağlantı denemesi: (adres, "METOT yol"). */
    val istekler = mutableListOf<Pair<PcAdresi, String>>()
    /** PC'nin son mühürlü durum cevabı (tekrar saldırısı için kaydedilir). */
    var sonDurumCevabi: HamCevap? = null
    private val r = SecureRandom()

    fun pcIstekleri(yol: String) = istekler.count { it.second.endsWith(" $yol") && it.first == pc }

    /** Yazma PC'ye ulaşınca: istisna = cevap yolda kayboldu, cevap = PC bunu döndü, null = olağan işleme. */
    var yazmaOnce: (Map<String, String>) -> HamCevap? = { null }

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        istekler += adres to "$metot $yol"
        sahteler[adres]?.let { return it(metot, yol, basliklar) }
        if (adres != pc) throw IOException("bağlantı reddedildi")
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n)) ?: return HamCevap(401, emptyMap(), ByteArray(0))
        if (metot == "POST") yazmaOnce(basliklar)?.let { return it }
        val (durum, nesne) = when (yol) {
            Protokol.YOL_DURUM -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2027-01-15T10:00:00+03:00",
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()),
                "dersler" to emptyList<Any>())
            Protokol.YOL_PROGRAM -> 200 to mapOf("tamam" to true, "kod" to null, "mesaj" to null, "hafta" to null)
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val cz = saatSn.toString()
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
            .also { if (yol == Protokol.YOL_DURUM) sonDurumCevabi = it }
    }
}

/** Sahte keşif: her çağrıda [adaylar] döner (doğrulanmamış; ağdaki herkes cevap verebilir). */
private class SahteKesif(var adaylar: List<PcAdresi> = emptyList()) : PcKesifci {
    var sayi = 0
    override fun kesfet(zamanAsimiMs: Long): List<PcAdresi> { sayi++; return adaylar }
}

private class Kurulum(val ag: EvAgi, val kesif: SahteKesif, val kasa: BellekKasasi, val ist: WifiEsitleme, val saat: LongArray)

private fun kur(): Kurulum {
    val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
    val ag = EvAgi(kok)
    val kesif = SahteKesif()
    val kasa = BellekKasasi(EsKaydi(kok, ESKI, "EV-PC", 1_799_999_000_000L))
    val ek = longArrayOf(0L)                                    // istemci saatine eklenen ms (sınır testleri için)
    val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = ag, kesifci = kesif, saatMs = { ag.saatSn * 1000 + ek[0] },
        bekle = {})
    return Kurulum(ag, kesif, kasa, ist, ek)
}

internal fun adresDegisimiTestleri() {
    test("adres değişimi: eski IP ölü, PC keşifte yeni IP'de -> adres güncellenir, istek başarılı") { runBlocking {
        val k = kur()
        esit("EV-PC", (k.ist.durumAl() as AgSonucu.Basarili).deger.pcAdi)       // eski adreste çalışıyor
        k.ag.pc = YENI                                                           // yönlendirici yeni IP verdi
        k.kesif.adaylar = listOf(YENI)
        val r = k.ist.durumAl()
        dogru(r is AgSonucu.Basarili, "yeni adreste başarılı olmalı: $r")
        esit(YENI, k.kasa.kayit!!.adres)
        esit("EV-PC", k.kasa.kayit!!.pcAdi)                                    // ad, anahtar, son eşitleme korunur
        esit(1_799_999_000_000L, k.kasa.kayit!!.sonEsitlemeMs)
        esit(1, k.kesif.sayi)
        dogru(k.ist.baglanti.value is BaglantiDurumu.Bagli, "bağlı görünmeli: ${k.ist.baglanti.value}")
        // sonraki istek doğrudan yeni adrese, keşifsiz
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(1, k.kesif.sayi)
        esit(YENI, k.ag.istekler.last().first)
    } }
    test("adres değişimi: yalnız kapı değişti (aynı IP, 47816) -> benimsenir") { runBlocking {
        val k = kur()
        val yeniKapi = PcAdresi(ESKI.ip, 47816)
        k.ag.pc = yeniKapi
        k.kesif.adaylar = listOf(yeniKapi)
        dogru(k.ist.engelAl().let { it is AgSonucu.Hata && it.tur == AgHatasi.GECERSIZ }, "PC cevabı (404) doğrulanmış gelmeli")
        esit(yeniKapi, k.kasa.kayit!!.adres)
    } }
    test("adres değişimi: sahte cihazlar (çöp, başka anahtar, eski cevap tekrarı, şifresiz 401) benimsenmez") { runBlocking {
        val k = kur()
        dogru(k.ist.durumAl() is AgSonucu.Basarili)                            // tekrar saldırısı için gerçek cevap kaydı
        val kayitli = k.ag.sonDurumCevabi!!
        val baskaKok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
        val r = SecureRandom()
        val cop = PcAdresi("192.168.1.66", 47815)
        val baska = PcAdresi("192.168.1.67", 47815)
        val tekrar = PcAdresi("192.168.1.68", 47815)
        val y401 = PcAdresi("192.168.1.69", 47815)
        k.ag.sahteler[cop] = { _, _, _ -> HamCevap(200, emptyMap(), ByteArray(64).also { r.nextBytes(it) }) }
        k.ag.sahteler[baska] = { metot, yol, b ->
            val n = b.getValue(Protokol.BASLIK_NONCE); val cz = k.ag.saatSn.toString()
            val (_, p2t) = KriptoV2.yonAnahtarlari(baskaKok)
            HamCevap(200, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n),
                KriptoV2.muhurle(p2t, """{"pc_adi":"SAHTE"}""".toByteArray(), KriptoV2.cevapAad(metot, yol, 200, cz, n), r))
        }
        // Eski cevap, yeni isteğin nonce'unu taşıyormuş gibi başlıkla da gönderilir: AAD nonce'a bağlı, açılmaz.
        k.ag.sahteler[tekrar] = { _, _, b ->
            HamCevap(200, kayitli.basliklar + (Protokol.BASLIK_NONCE to b.getValue(Protokol.BASLIK_NONCE)), kayitli.govde)
        }
        k.ag.sahteler[y401] = { _, _, _ -> HamCevap(401, emptyMap(), ByteArray(0)) }
        k.ag.pc = null                                                          // gerçek PC ağda yok
        k.kesif.adaylar = listOf(cop, baska, tekrar, y401)
        val sonuc = k.ist.durumAl()
        dogru(sonuc is AgSonucu.Hata && sonuc.tur == AgHatasi.ULASILAMIYOR, "ulaşılamıyor kalmalı: $sonuc")
        esit(ESKI, k.kasa.kayit!!.adres)
        dogru(k.ist.baglanti.value is BaglantiDurumu.Ulasilamiyor)
        // her aday denendi (mühürlü GET /v2/durum), hiçbirine başka istek gitmedi
        for (a in listOf(cop, baska, tekrar, y401)) esit(listOf("GET ${Protokol.YOL_DURUM}"), k.ag.istekler.filter { it.first == a }.map { it.second })
    } }
    test("adres değişimi: sahte cihaz listede önde olsa da gerçek PC bulunur") { runBlocking {
        val k = kur()
        k.ag.sahteler[SAHTE] = { _, _, _ -> HamCevap(200, emptyMap(), ByteArray(40)) }
        k.ag.pc = YENI
        k.kesif.adaylar = listOf(SAHTE, ESKI, YENI)                             // kayıtlı adres yeniden denenmez
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(YENI, k.kasa.kayit!!.adres)
        esit(2, k.ag.istekler.count { it.first == ESKI })                       // yalnız ilk deneme + tekrarı
    } }
    test("adres değişimi: idempotent olmayan POST /v2/program yeni adrese gönderilmez (adres yine güncellenir)") { runBlocking {
        val k = kur()
        k.ag.pc = YENI
        k.kesif.adaylar = listOf(YENI)
        val r = k.ist.programDuzenle(ProgramIstegi.Iptal(LocalDate.of(2027, 1, 15), "hasta", "imza"))
        dogru(r is AgSonucu.Hata && r.tur == AgHatasi.ULASILAMIYOR, "hata olarak dönmeli: $r")
        esit(0, k.ag.pcIstekleri(Protokol.YOL_PROGRAM))                         // yeni adrese POST gitmedi
        esit(2, k.ag.istekler.count { it.second == "POST ${Protokol.YOL_PROGRAM}" })   // eski adrese: istek + aynısının tekrarı
        esit(YENI, k.kasa.kayit!!.adres)
        // kullanıcı yeniden dener: bu kez yeni adrese, bir kez
        dogru(k.ist.programDuzenle(ProgramIstegi.Iptal(LocalDate.of(2027, 1, 15), "hasta", "imza")) is AgSonucu.Basarili)
        esit(1, k.ag.pcIstekleri(Protokol.YOL_PROGRAM))
    } }
    test("cevabı kaybolan program yazması AYNI baytlarla bir kez tekrarlanır; saklanan cevap başarı sayılır") { runBlocking {
        val k = kur()
        val gelen = mutableListOf<Map<String, String>>()
        k.ag.yazmaOnce = { b -> gelen += b; if (gelen.size == 1) throw IOException("cevap yolda kayboldu") else null }
        dogru(k.ist.programDuzenle(ProgramIstegi.Iptal(LocalDate.of(2027, 1, 15), "hasta", "imza")) is AgSonucu.Basarili)
        esit(2, gelen.size)
        esit(gelen[0], gelen[1])                                                // aynı zaman ve nonce: PC işlemi tekrarlamaz
        esit(0, k.kesif.sayi)
    } }
    test("tekrar şifresiz 401/429 alırsa ilk hata döner (sonuç bilinmiyor), üçüncü deneme yok") { runBlocking {
        for (kod in listOf(401, 429)) {
            val k = kur()
            var sayi = 0
            k.ag.yazmaOnce = { sayi++; if (sayi == 1) throw IOException("cevap kayboldu") else HamCevap(kod, emptyMap(), ByteArray(0)) }
            val r = k.ist.programDuzenle(ProgramIstegi.Iptal(LocalDate.of(2027, 1, 15), "hasta", "imza"))
            dogru(r is AgSonucu.Hata && r.tur == AgHatasi.ULASILAMIYOR, "$kod: $r")
            esit(2, sayi)
        }
    } }
    test("adres değişimi: keşif en çok 60 sn'de bir; PC kapalıyken her istek keşif yapmaz") { runBlocking {
        val k = kur()
        k.ag.pc = null
        k.kesif.adaylar = emptyList()
        repeat(5) { dogru((k.ist.durumAl() as AgSonucu.Hata).tur == AgHatasi.ULASILAMIYOR) }
        esit(1, k.kesif.sayi)
        k.saat[0] = WifiEsitleme.YENIDEN_KESIF_ARALIGI_MS - 1
        k.ist.durumAl()
        esit(1, k.kesif.sayi)
        k.saat[0] = WifiEsitleme.YENIDEN_KESIF_ARALIGI_MS
        k.ist.durumAl()
        esit(2, k.kesif.sayi)
        // saat geri alınırsa (negatif fark) keşif kilitlenmez
        k.saat[0] = -3_600_000
        k.ist.durumAl()
        esit(3, k.kesif.sayi)
        // PC sonra yeni adreste açılır: sınır dolunca bulunur (iki saat de ilerler; mühür ±60 sn ister)
        k.ag.pc = YENI
        k.kesif.adaylar = listOf(YENI)
        k.saat[0] = 0
        k.ag.saatSn += 60
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(YENI, k.kasa.kayit!!.adres)
    } }
    test("adres değişimi: eşleşme kaldırılınca keşif yapılmaz, kayıt dirilmez") { runBlocking {
        val k = kur()
        k.ist.eslesmeyiKaldir()
        k.ag.pc = YENI
        k.kesif.adaylar = listOf(YENI)
        esit(AgHatasi.ESLESMEMIS, (k.ist.durumAl() as AgSonucu.Hata).tur)
        esit(0, k.kesif.sayi)
        esit(null, k.kasa.kayit)
    } }
    test("adres değişimi: şimdi eşitle (kuyruk + durum) yeni adresle tamamlanır, son eşitleme yeni adresle yazılır") { runBlocking {
        val k = kur()
        k.ag.pc = YENI
        k.kesif.adaylar = listOf(YENI)
        val r = k.ist.simdiEsitle()
        // EvAgi /v2/engel'e 404 verir: doğrulanmış GECERSIZ; eşitleme bunu "site engeli kapalı" sayıp sürer.
        dogru(r is AgSonucu.Basarili, "eşitleme başarılı olmalı: $r")
        esit(YENI, k.kasa.kayit!!.adres)
        esit(k.ag.saatSn * 1000, k.kasa.kayit!!.sonEsitlemeMs)
        esit(1, k.kesif.sayi)
    } }
}
