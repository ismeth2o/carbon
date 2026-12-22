package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.program.ProgramModel
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import java.io.File
import java.io.IOException
import java.math.BigInteger
import java.security.SecureRandom
import java.security.interfaces.ECPublicKey

/*
 * 2. tur bağımsız eşitleme incelemesi (tur2/esitleme.md) telefon tarafı: B1 iki adımlı (taahhüt-açma) eşleştirme,
 * B2 kesinleşme teyidi, B4 adres bağlama, B5 şifresiz saat cevabı, B6 büyük cevap. PC tarafının aynı senaryoları:
 * tests/test_telefon_esitleme_taahhut.py, test_telefon_esitleme_teyit.py, test_telefon_esitleme_a3_ag.py.
 */

private fun h(s: String): ByteArray = KriptoV2.hexCoz(s) ?: error("bozuk hex")

private fun vektor(ad: String): Map<String, Any?> {
    val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/kripto_v2.json")
    val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
        ?: listOf("src/test/resources/vektorler/kripto_v2.json", "app/src/test/resources/vektorler/kripto_v2.json")
            .map(::File).first { it.isFile }.readText(Charsets.UTF_8)
    return Json.oku(metin).jNesne()[ad].jNesne()
}

private val KOD = "ABCDEFGHJKLMNPQRSTUV"
private val PC = PcAdresi("192.168.1.5", 47815)

/** Bellekte kasa; [yazilamaz] ise yaz() hata verir (Keystore / disk dolu benzetimi). */
private class KasaA3(var kayit: EsKaydi? = null, var yazilamaz: Boolean = false) : AnahtarKasasi {
    override fun ozet() = kayit
    override fun oku() = kayit
    override fun yaz(kayit: EsKaydi) { if (yazilamaz) throw IllegalStateException("yazılamadı"); this.kayit = kayit }
    override fun sil() { kayit = null }
}

private fun istemci(pc: HttpTasiyici, kasa: AnahtarKasasi = KasaA3(), saatSn: () -> Long = { 1_800_000_000L },
                    kesif: PcKesifci = PcKesifci { emptyList() }, redEsigi: Int = 15) =
    WifiEsitleme(kasa, SahteYerelDepo(), http = pc, kesifci = kesif, saatMs = { saatSn() * 1000 }, bekle = {},
        onayYoklamaMs = 1, onaySuresiMs = 200, redEsigi = redEsigi)

/**
 * Kodu bilen aradaki saldırgan: telefona PC gibi cevap verir. 1. adıma ilk seferde [b1], sonra [b2] (A'yı gördükten
 * sonra öğütülmüş başka B) döner; 2. adımın cevabını ilk [acmaKaybi] kez düşürür.
 */
private class OgutucuPc(var acmaKaybi: Int = 2) : HttpTasiyici {
    val ka = KriptoV2.kodAnahtari(KOD)!!
    private val r = SecureRandom()
    private fun b(): Pair<ByteArray, BigInteger> {
        val ec = KriptoV2.ecCiftUret(r)
        return KriptoV2.ecAcikKodla(ec.public as ECPublicKey) to KriptoV2.dhCift(r).second
    }
    val b1 = b()
    val b2 = b()
    var taahhutSayisi = 0
    val acmalar = mutableListOf<Map<String, Any?>>()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val g = Json.oku(String(govde, Charsets.UTF_8)).jNesne()
        val nesne: Map<String, Any?> = if (g["adim"] == Protokol.ADIM_TAAHHUT) {
            val (bEc, bDh) = if (taahhutSayisi++ == 0) b1 else b2
            mapOf("surum" to 2, "takim" to KriptoV2.TAKIM, "B_ec" to KriptoV2.hex(bEc), "B_dh" to KriptoV2.dhHex(bDh))
        } else {
            acmalar += g
            if (acmaKaybi-- > 0) throw IOException("cevap kayboldu")
            mapOf("surum" to 2, "takim" to KriptoV2.TAKIM, "tamam" to true)
        }
        val veri = Json.yaz(nesne).toByteArray()
        val z = "1800000000"
        val i = KriptoV2.eslestirmeImzasi(ka, KriptoV2.cevapAad("POST", yol, 200, z, n), veri)
        return HamCevap(200, mapOf(Protokol.BASLIK_ZAMAN to z, Protokol.BASLIK_NONCE to n, Protokol.BASLIK_IMZA to i), veri)
    }
}

/** [hedef]'e giden istekleri gerçek PC'ye ([pc], kendi adresiyle) aktaran ağ: [aktarici] adresi gerçek PC'ye köprüler. */
private class AktariciliAg(val pc: SahtePc, var pcAdresi: PcAdresi, val aktarici: PcAdresi) : HttpTasiyici {
    val baglantilar = mutableListOf<PcAdresi>()
    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        baglantilar += adres
        return when (adres) {
            pcAdresi -> pc.gonder(adres, metot, yol, basliklar, govde, zamanAsimiMs)
            aktarici -> pc.gonder(pcAdresi, metot, yol, basliklar, govde, zamanAsimiMs)   // PC kendi adresini bağlar
            else -> throw IOException("bağlantı reddedildi")
        }
    }
}

internal fun a3EsitlemeTestleri() {
    // ------------------------------------------------------------ B1: iki adımlı eşleştirme
    test("A3 B1: taahhüt ve iki adımın gövdeleri PC ile ortak vektörde bayt bayt aynı") {
        val v = vektor("taahhut_eslestirme")
        val aEc = h(v.metin("A_ec")); val aDh = BigInteger(v.metin("A_dh"), 16); val r = h(v.metin("r"))
        val c = KriptoV2.taahhut(v.metin("cihaz_adi"), aEc, aDh, r)
        esit(v.metin("C"), KriptoV2.hex(c))
        esit(v.metin("taahhut_govdesi_utf8"), String(Protokol.taahhutGovdesi(v.metin("cihaz_adi"), c), Charsets.UTF_8))
        esit(v.metin("acma_govdesi_utf8"), String(Protokol.acmaGovdesi(v.metin("cihaz_adi"), aEc, aDh, r), Charsets.UTF_8))
        dogru(!KriptoV2.taahhut(v.metin("cihaz_adi") + "x", aEc, aDh, r).contentEquals(c))
        dogru(runCatching { KriptoV2.taahhut("x", aEc, aDh, ByteArray(31)) }.isFailure, "r 32 bayt olmalı")
    }
    test("A3 B1: telefon A'yı yalnız PC'nin B'si sabitlendikten sonra açar; eşleşme iki adımda tamamlanır") { runBlocking {
        val pc = SahtePc()
        val kasa = KasaA3()
        val ist = istemci(pc, kasa, { pc.saatSn })
        esit(EslestirmeAdimi.Tamam("EV-PC"), ist.eslestir(PC, KOD, "Pixel").toList().last())
        esit(1, pc.eslestirmeGovdeleri.size)                   // 1. adımda yalnız C (SahtePc A_ec görürse düşer)
        esit(1, pc.acmaGovdeleri.size)
        esit(KriptoV2.hex(pc.kok!!), KriptoV2.hex(kasa.kayit!!.kok))
    } }
    test("A3 B1: A açıldıktan sonra başka B ile gelen cevap reddedilir (öğütülmüş B teslim edilemez)") { runBlocking {
        val pc = OgutucuPc(acmaKaybi = 2)
        val kasa = KasaA3()
        val ist = istemci(pc, kasa)
        // 1. deneme: B1 sabitlenir, A açılır ama 2. adımın cevabı (iki kez) kaybolur
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ULASILAMIYOR), ist.eslestir(PC, KOD, "Pixel").toList().last())
        esit(2, pc.acmalar.size)
        // Saldırgan artık A'yı biliyor; kullanıcı aynı kodla yeniden dener, saldırgan öğütülmüş B2'yi verir
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IMZA_GECERSIZ), ist.eslestir(PC, KOD, "Pixel").toList().last())
        esit(2, pc.acmalar.size)                               // B2 ile hiçbir şey açılmadı, kod gösterilmedi
        esit(null, kasa.kayit)
        // taslak bırakıldı: sonraki deneme yeni A ile başlar (eski A bir daha kullanılmaz)
        pc.acmaKaybi = 0
        ist.eslestir(PC, KOD, "Pixel").toList()
        dogru(pc.acmalar.last()["A_ec"] != pc.acmalar.first()["A_ec"], "yeni geçici anahtar beklenirdi")
    } }
    test("A3 B1: iki adımı bilmeyen eski PC'de açık neden (SURUM_UYUMSUZ), metin bilgisayarı güncellemeyi söyler") { runBlocking {
        val pc = SahtePc().apply { eskiPc = true }
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.SURUM_UYUMSUZ), istemci(pc, saatSn = { pc.saatSn }).eslestir(PC, KOD, "T").toList().last())
        dogru("güncelle" in com.opus.sayac.ui.esle.hataMetni(EslestirmeHatasi.SURUM_UYUMSUZ))
    } }

    // ------------------------------------------------------------ B2: kesinleşme teyidi
    test("A3 B2: onay yoklaması ayrı yoldan; anahtar yazılınca yoklama DIŞI teyit isteği gider") { runBlocking {
        val pc = SahtePc().apply { onayGerekenYoklama = 2 }
        val ist = istemci(pc, saatSn = { pc.saatSn })
        esit(EslestirmeAdimi.Tamam("EV-PC"), ist.eslestir(PC, KOD, "T").toList().last())
        esit(listOf(Protokol.YOL_ESLESME_YOKLAMA, Protokol.YOL_ESLESME_YOKLAMA, Protokol.YOL_ESLESME_YOKLAMA,
            Protokol.YOL_DURUM), pc.muhurluYollar)
    } }
    test("A3 B2: kasa yazılamazsa teyit gönderilmez, önceki eşleşme kasada kalır (PC eski anahtarı kabul etmeyi sürdürür)") { runBlocking {
        val pc = SahtePc()
        val eski = EsKaydi(ByteArray(48) { 7 }, PC, "ESKI-PC", 1L)
        val kasa = KasaA3(eski, yazilamaz = true)
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.REDDEDILDI), istemci(pc, kasa, { pc.saatSn }).eslestir(PC, KOD, "T").toList().last())
        dogru(pc.muhurluYollar.isNotEmpty() && pc.muhurluYollar.all { it == Protokol.YOL_ESLESME_YOKLAMA }, "${pc.muhurluYollar}")
        dogru(kasa.kayit === eski)
    } }

    // ------------------------------------------------------------ B5: şifresiz saat cevabı
    test("A3 B5: tek şifresiz 'saat' 401'i eşleştirmeyi bitirmez; art arda eşik kadar gelirse SAAT_FARKI") { runBlocking {
        val pc = SahtePc().apply { saat401 = 1 }
        esit(EslestirmeAdimi.Tamam("EV-PC"), istemci(pc, saatSn = { pc.saatSn }).eslestir(PC, KOD, "T").toList().last())
        val pc2 = SahtePc().apply { saat401 = 1000 }
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.SAAT_FARKI),
            istemci(pc2, saatSn = { pc2.saatSn }, redEsigi = 3).eslestir(PC, KOD, "T").toList().last())
    } }
    test("A3 B5: yoklama hata kararı (saf): şifresiz sayılır, mühürlü red hemen, ulaşılamama sıfırlar") {
        val s = SifresizRedSayaci(3)
        val saat = AgSonucu.Hata(AgHatasi.YETKISIZ, SaatFarki.ONEK + 600)
        val bos401 = AgSonucu.Hata(AgHatasi.YETKISIZ, MuhurluTasima.SIFRESIZ + 401)
        esit(null, s.isle(saat)); esit(null, s.isle(bos401))
        esit(EslestirmeHatasi.SAAT_FARKI, s.isle(saat))                       // 3. şifresiz, sonuncusu saat
        val s2 = SifresizRedSayaci(2)
        esit(null, s2.isle(saat)); esit(null, s2.isle(AgSonucu.Hata(AgHatasi.ULASILAMIYOR, "x")))
        esit(null, s2.isle(bos401)); esit(EslestirmeHatasi.REDDEDILDI, s2.isle(bos401))
        esit(null, SifresizRedSayaci(1).isle(AgSonucu.Hata(AgHatasi.MESGUL, MuhurluTasima.SIFRESIZ + 429)))
        esit(EslestirmeHatasi.REDDEDILDI, SifresizRedSayaci(9).isle(AgSonucu.Hata(AgHatasi.GECERSIZ, "gecersiz")))
        esit(null, SifresizRedSayaci(9).isle(AgSonucu.Hata(AgHatasi.GECERSIZ, MuhurluTasima.SIFRESIZ_BUYUK)))
    }

    // ------------------------------------------------------------ B4: adres bağlama
    test("A3 B4: cevap AAD'si adrese bağlı (ortak vektör); bağsız ve başka adres açılmaz") {
        val v = vektor("adres_bagli_cevap")
        val kok = h(vektor("hibrit_eslestirme").metin("K_kok"))
        esit(v.metin("aad"), KriptoV2.hex(KriptoV2.cevapAad(v.metin("metot"), v.metin("yol"), v.tamsayi("durum").toInt(),
            v.metin("zaman"), v.metin("istek_nonce"), v.metin("adres"))))
        val bas = mapOf(Protokol.BASLIK_ZAMAN to v.metin("zaman"), Protokol.BASLIK_NONCE to v.metin("istek_nonce"))
        fun ac(adres: String?) = Protokol.cevapAc(kok, v.metin("metot"), v.metin("yol"), v.tamsayi("durum").toInt(),
            v.metin("istek_nonce"), bas, h(v.metin("govde")), v.metin("zaman").toLong(), adres)
        esit(v.metin("duz_utf8"), String(ac(v.metin("adres"))!!, Charsets.UTF_8))
        esit(null, ac(null)); esit(null, ac("192.168.1.66:47815"))
    }
    test("A3 B4: yeni eşleşme adres bağlı kaydedilir; eski eşleşme ilk bağlı cevapta öğrenir; sonra bağsız cevap reddedilir") { runBlocking {
        val pc = SahtePc()
        val kasa = KasaA3()
        val ist = istemci(pc, kasa, { pc.saatSn })
        ist.eslestir(PC, KOD, "T").toList()
        dogru(kasa.kayit!!.adresBagli, "iki adımlı eşleşme bağlı olmalı")
        // eski (bağsız) kayıt: bağlamayan eski PC ile çalışır, bağlayan PC'yi görünce öğrenir
        val kasa2 = KasaA3(kasa.kayit!!.ile(adresBagli = false))
        val ist2 = istemci(pc, kasa2, { pc.saatSn })
        pc.adresBagla = false
        dogru(ist2.durumAl() is AgSonucu.Basarili)
        dogru(!kasa2.kayit!!.adresBagli)
        pc.adresBagla = true
        dogru(ist2.durumAl() is AgSonucu.Basarili)
        dogru(kasa2.kayit!!.adresBagli, "bağlı cevap görülünce öğrenilmeli")
        pc.adresBagla = false                                   // sürüm düşürme: bağsız cevap artık kabul edilmez
        esit(AgHatasi.IMZA_GECERSIZ, (ist2.durumAl() as AgSonucu.Hata).tur)
    } }
    test("A3 B4: adres yeniden bulmada gerçek PC'ye aktaran cihaz benimsenmez (cevap aktarıcının adresine bağlı değil)") { runBlocking {
        val pc = SahtePc()
        val kasa = KasaA3()
        istemci(pc, kasa, { pc.saatSn }).eslestir(PC, KOD, "T").toList()
        val yeniAdres = PcAdresi("192.168.1.23", 47815)
        val aktarici = PcAdresi("192.168.1.66", 47815)
        val ag = AktariciliAg(pc, yeniAdres, aktarici)            // PC'nin IP'si değişti; keşifte önce aktarıcı
        val ist = istemci(ag, kasa, { pc.saatSn }, kesif = PcKesifci { listOf(aktarici, yeniAdres) })
        dogru(ist.durumAl() is AgSonucu.Basarili)
        esit(yeniAdres, kasa.kayit!!.adres)
        dogru(aktarici in ag.baglantilar, "aktarıcı denendi ama benimsenmedi")
    } }

    // ------------------------------------------------------------ B6: büyük cevap
    test("A3 B6: okuma sınırını aşan cevap 'ulaşılamıyor' sayılmaz, yeniden keşif yapılmaz; metni ayrı") { runBlocking {
        val pc = SahtePc()
        val kasa = KasaA3()
        istemci(pc, kasa, { pc.saatSn }).eslestir(PC, KOD, "T").toList()
        var kesif = 0
        var buyuk = true
        val ag = HttpTasiyici { a, m, y, b, g, z -> if (buyuk) throw GovdeBuyuk("gövde çok büyük") else pc.gonder(a, m, y, b, g, z) }
        val ist = istemci(ag, kasa, { pc.saatSn }, kesif = PcKesifci { kesif++; emptyList() })
        val r = ist.durumAl() as AgSonucu.Hata
        esit(AgHatasi.GECERSIZ, r.tur); esit(MuhurluTasima.SIFRESIZ_BUYUK, r.ayrinti)
        esit(0, kesif)
        dogru(ist.baglanti.value !is BaglantiDurumu.Ulasilamiyor)
        dogru("büyük" in ProgramModel.hataMetni(r, false))
        dogru("büyük" in ProgramModel.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, Protokol.HATA_CEVAP_BUYUK), true))
        buyuk = false
        dogru(ist.durumAl() is AgSonucu.Basarili)
    } }
}
