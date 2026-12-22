package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import java.io.File
import java.io.IOException
import java.math.BigInteger
import java.security.SecureRandom
import java.time.OffsetDateTime
import java.util.UUID

/*
 * ag/ birim testleri: tests/vektorler/kripto_v2.json (PC ile ORTAK; kopyası src/test/resources/vektorler/) içindeki
 * TÜM vektörler, olumsuz durumlar ve sahte PC'ye karşı istemci akışı. OPUS_E2E_ADRES verilirse gerçek PC eklentisine
 * (geçici veritabanlı test sunucusu) karşı uçtan uca deneme de koşar (sürücü: araclar/esitleme_kotlin_uctan_uca.py).
 */

private fun h(s: String): ByteArray = KriptoV2.hexCoz(s) ?: error("bozuk hex: ${s.take(20)}")
private fun hx(b: ByteArray) = KriptoV2.hex(b)
private fun Any?.m(): Map<String, Any?> = jNesne()
private fun Map<String, Any?>.s(k: String): String = metin(k)

private fun vektorler(): Map<String, Any?> {
    val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/kripto_v2.json")
    val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
        ?: listOf("src/test/resources/vektorler/kripto_v2.json", "app/src/test/resources/vektorler/kripto_v2.json")
            .map(::File).firstOrNull { it.isFile }?.readText(Charsets.UTF_8)
        ?: error("kripto_v2.json bulunamadı")
    return Json.oku(metin).m()
}

// ---- Testte açık anahtarı d·G ile doğrulamak için düz afin P-384 çarpımı (yalnız test; JCA'dan bağımsız denetim).
private val P = KriptoV2.P384_P
private val GX = BigInteger("aa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7", 16)
private val GY = BigInteger("3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f", 16)

private fun topla(a: Pair<BigInteger, BigInteger>?, b: Pair<BigInteger, BigInteger>?): Pair<BigInteger, BigInteger>? {
    if (a == null) return b
    if (b == null) return a
    val l = if (a.first == b.first) {
        if ((a.second + b.second).mod(P).signum() == 0) return null
        (a.first.pow(2).multiply(BigInteger.valueOf(3)) - BigInteger.valueOf(3)).multiply((a.second.shiftLeft(1)).modInverse(P)).mod(P)
    } else {
        (b.second - a.second).multiply((b.first - a.first).mod(P).modInverse(P)).mod(P)
    }
    val x = (l.pow(2) - a.first - b.first).mod(P)
    return x to (l.multiply(a.first - x) - a.second).mod(P)
}

private fun dG(d: ByteArray): ByteArray {
    var r: Pair<BigInteger, BigInteger>? = null
    var q: Pair<BigInteger, BigInteger>? = GX to GY
    val k = KriptoV2.isaretsiz(d)
    for (i in 0 until k.bitLength()) {
        if (k.testBit(i)) r = topla(r, q)
        q = topla(q, q)
    }
    return byteArrayOf(4) + KriptoV2.sabitUzunluk(r!!.first, 48) + KriptoV2.sabitUzunluk(r.second, 48)
}

internal class BellekKasasi(var kayit: EsKaydi? = null) : AnahtarKasasi {
    override fun ozet() = kayit
    override fun oku() = kayit
    override fun yaz(kayit: EsKaydi) { this.kayit = kayit }
    override fun sil() { kayit = null }
}

fun agTestleri() {
    val v = vektorler()

    // ------------------------------------------------------------ resmi vektörler
    test("vektör: MODP-3072 p (RFC 3526) ve g") {
        val m = v["modp3072"].m()
        esit(m.s("p"), KriptoV2.hex(KriptoV2.sabitUzunluk(KriptoV2.DH_P, 384)))
        esit(2L, m.tamsayi("g"))
        dogru(KriptoV2.DH_P.isProbablePrime(40) && KriptoV2.DH_Q.isProbablePrime(40), "güvenli asal değil")
    }
    test("vektör: NIST CAVP P-384 ECDH (tümü)") {
        val l = v["ecdh_p384_cavp"].jDizi()
        dogru(l.isNotEmpty())
        for (x in l) {
            val t = x.m()
            val ozel = KriptoV2.ecOzelden(h(t.s("ozel")))
            esit(t.s("ortak"), hx(KriptoV2.ecOrtak(ozel, h(t.s("karsi_acik")))!!))
            esit(t.s("kendi_acik"), hx(dG(h(t.s("ozel")))))
            dogru(KriptoV2.ecNoktaDogru(h(t.s("kendi_acik"))))
        }
    }
    test("vektör: Wycheproof P-384 ECDH (geçerli + geçersiz nokta/kodlama)") {
        val l = v["ecdh_p384_wycheproof"].jDizi()
        dogru(l.size >= 17)
        for (x in l) {
            val t = x.m()
            val karsi = KriptoV2.hexCoz(t.s("karsi_acik")) ?: ByteArray(0)
            val ozel = KriptoV2.ecOzelden(h(t.s("ozel")))
            if (t.s("beklenen") == "gecerli") {
                dogru(KriptoV2.ecCoz(t.s("karsi_acik")) != null, "geçerli nokta reddedildi: ${t["aciklama"]}")
                esit(t.s("ortak"), hx(KriptoV2.ecOrtak(ozel, karsi)!!))
            } else {
                dogru(!KriptoV2.ecNoktaDogru(karsi), "geçersiz nokta kabul edildi: ${t["aciklama"]}")
                dogru(KriptoV2.ecCoz(t.s("karsi_acik")) == null)
                dogru(KriptoV2.ecOrtak(ozel, karsi) == null)
            }
        }
    }
    test("vektör: Wycheproof HKDF-SHA384 (tümü)") {
        val l = v["hkdf_sha384"].jDizi()
        dogru(l.isNotEmpty())
        for (x in l) {
            val t = x.m()
            esit(t.s("okm"), hx(KriptoV2.hkdf(h(t.s("ikm")), h(t.s("salt")), h(t.s("info")), t.tamsayi("uzunluk").toInt())))
        }
    }
    test("vektör: NIST AES-256-GCM (şifrele/çöz, bozuk etiket reddi)") {
        val l = v["aes256_gcm"].jDizi()
        dogru(l.isNotEmpty())
        for (x in l) {
            val t = x.m()
            val k = h(t.s("anahtar")); val n = h(t.s("nonce")); val aad = h(t.s("aad"))
            val se = h(t.s("sifreli") + t.s("etiket"))
            if (t.s("beklenen") == "gecerli") {
                esit(hx(se), hx(KriptoV2.gcmSifrele(k, n, h(t.s("duz")), aad)))
                esit(t.s("duz"), hx(KriptoV2.gcmCoz(k, n, se, aad)!!))
            } else {
                dogru(KriptoV2.gcmCoz(k, n, se, aad) == null, "bozuk etiket kabul edildi")
            }
        }
    }

    // ------------------------------------------------------------ hibrit eşleşme vektörü
    val hv = v["hibrit_eslestirme"].m()
    test("hibrit: kod normalleme ve kod anahtarı") {
        esit(hv.s("kod_normal"), KriptoV2.kodNormalle(hv.s("kod")))
        esit(hv.s("kod_anahtari"), hx(KriptoV2.kodAnahtari(hv.s("kod"))!!))
        esit(hv.s("kod_normal"), KriptoV2.kodNormalle("abcd efgh-jklm npqr-stuv"))
        esit(null, KriptoV2.kodNormalle("ABCD-EFGH-JKLM-NPQR-STU0"))     // 0 alfabede yok
        esit(null, KriptoV2.kodNormalle("ABCD-EFGH-JKLM-NPQR-STU"))
        esit(hv.s("takim"), KriptoV2.TAKIM)
    }
    test("hibrit: A_ec/B_ec = d·G, A_dh/B_dh = 2^x, ortak sırlar") {
        esit(hv.s("A_ec"), hx(dG(h(hv.s("telefon_ec_ozel")))))
        esit(hv.s("B_ec"), hx(dG(h(hv.s("pc_ec_ozel")))))
        val x = BigInteger(hv.s("telefon_dh_ozel"), 16); val y = BigInteger(hv.s("pc_dh_ozel"), 16)
        esit(hv.s("A_dh"), KriptoV2.dhHex(KriptoV2.DH_G.modPow(x, KriptoV2.DH_P)))
        esit(hv.s("B_dh"), KriptoV2.dhHex(KriptoV2.DH_G.modPow(y, KriptoV2.DH_P)))
        val tel = KriptoV2.ecOzelden(h(hv.s("telefon_ec_ozel")))
        val pc = KriptoV2.ecOzelden(h(hv.s("pc_ec_ozel")))
        esit(hv.s("ss_ec"), hx(KriptoV2.ecOrtak(tel, KriptoV2.ecCoz(hv.s("B_ec"))!!)!!))
        esit(hv.s("ss_ec"), hx(KriptoV2.ecOrtak(pc, KriptoV2.ecCoz(hv.s("A_ec"))!!)!!))
        esit(hv.s("ss_dh"), hx(KriptoV2.dhOrtak(x, KriptoV2.dhCoz(hv.s("B_dh"))!!)!!))
        esit(hv.s("ss_dh"), hx(KriptoV2.dhOrtak(y, KriptoV2.dhCoz(hv.s("A_dh"))!!)!!))
    }
    test("hibrit: T, PRK, K_kok, doğrulama kodu, yön anahtarları") {
        val ad = hv.s("cihaz_adi")
        dogru(KriptoV2.cihazAdiGecerli(ad))
        val t = KriptoV2.eslestirmeOzeti(ad, h(hv.s("A_ec")), BigInteger(hv.s("A_dh"), 16), h(hv.s("B_ec")),
            BigInteger(hv.s("B_dh"), 16))
        esit(hv.s("T"), hx(t))
        val ka = h(hv.s("kod_anahtari"))
        esit(hv.s("PRK"), hx(KriptoV2.hkdfExtract(ka, h(hv.s("ss_ec")) + h(hv.s("ss_dh")))))
        val tur = KriptoV2.anahtarTuret(ka, h(hv.s("ss_ec")), h(hv.s("ss_dh")), t)
        esit(hv.s("K_kok"), hx(tur.kok))
        esit(hv.s("dogrulama_kodu"), tur.dogrulamaKodu)
        esit("883 518", KriptoV2.kodGoster(tur.dogrulamaKodu))
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(tur.kok)
        esit(hv.s("K_t2p"), hx(t2p)); esit(hv.s("K_p2t"), hx(p2t))
    }
    test("hibrit: eşleştirme isteği gövdesi (bayt bayt), AAD ve HMAC imzası") {
        val e = hv["eslestirme_istegi"].m()
        // Vektördeki gövde eski tek adımlı biçimde (imza bayt dizisinden bağımsız sınanır; yeni gövdeler A3 testlerinde).
        val govde = e.s("govde_utf8").toByteArray(Charsets.UTF_8)
        esit(e.s("aad"), hx(KriptoV2.istekAad(e.s("metot"), e.s("yol"), e.s("zaman"), e.s("nonce"))))
        val ist = Protokol.eslestirmeIstegi(h(hv.s("kod_anahtari")), govde, e.s("zaman").toLong(), e.s("nonce"))
        esit(e.s("imza"), ist.basliklar[Protokol.BASLIK_IMZA])
    }
    test("hibrit: istek mührü (POST /v2/oturumlar) ve cevap mührü") {
        val kok = h(hv.s("K_kok"))
        val i = hv["istek_muhru"].m()
        esit(i.s("aad"), hx(KriptoV2.istekAad(i.s("metot"), i.s("yol"), i.s("zaman"), i.s("nonce"))))
        val ist = Protokol.istekHazirla(kok, i.s("metot"), i.s("yol"), i.s("duz_utf8").toByteArray(), i.s("zaman").toLong(),
            SecureRandom(), nonce = i.s("nonce"), gcmNonce = h(i.s("gcm_nonce")))
        esit(i.s("govde"), hx(ist.govde))
        esit("application/octet-stream", ist.basliklar["Content-Type"])
        val c = hv["cevap_muhru"].m()
        val durum = c.tamsayi("durum").toInt()
        esit(c.s("aad"), hx(KriptoV2.cevapAad(c.s("metot"), c.s("yol"), durum, c.s("zaman"), c.s("istek_nonce"))))
        val bas = mapOf(Protokol.BASLIK_ZAMAN to c.s("zaman"), Protokol.BASLIK_NONCE to c.s("istek_nonce"))
        val duz = Protokol.cevapAc(kok, c.s("metot"), c.s("yol"), durum, c.s("istek_nonce"), bas, h(c.s("govde")),
            c.s("zaman").toLong())
        esit(c.s("duz_utf8"), String(duz!!, Charsets.UTF_8))
        // PC'nin muhurle'siyle aynı: sabit GCM nonce'uyla bayt bayt
        val (_, p2t) = KriptoV2.yonAnahtarlari(kok)
        esit(c.s("govde"), hx(KriptoV2.muhurle(p2t, c.s("duz_utf8").toByteArray(), h(c.s("aad")), SecureRandom(), h(c.s("gcm_nonce")))))
    }

    // ------------------------------------------------------------ olumsuz durumlar
    test("olumsuz: DH değeri 0, 1, p-1, p, alt grup dışı (p-2 = -2), uzunluk") {
        val p = KriptoV2.DH_P
        for (a in listOf(BigInteger.ZERO, BigInteger.ONE, p.subtract(BigInteger.ONE), p)) dogru(!KriptoV2.dhDogru(a), "kabul: $a")
        dogru(!KriptoV2.dhDogru(p.subtract(BigInteger.valueOf(2))), "alt grup dışı kabul edildi")
        dogru(KriptoV2.dhDogru(BigInteger.valueOf(4)))
        dogru(KriptoV2.dhCoz(KriptoV2.dhHex(BigInteger.ONE)) == null)
        dogru(KriptoV2.dhCoz(hv.s("A_dh").drop(2)) == null)
        dogru(KriptoV2.dhCoz(hv.s("A_dh").uppercase()) == null, "büyük harf hex kabul edildi")
        dogru(KriptoV2.dhOrtak(BigInteger.TEN, BigInteger.ONE) == null)
    }
    test("olumsuz: EC noktası eğri dışı / 02 öneki / x >= p") {
        val a = h(hv.s("A_ec"))
        val bozuk = a.copyOf().also { it[96] = (it[96] + 1).toByte() }
        dogru(!KriptoV2.ecNoktaDogru(bozuk))
        dogru(!KriptoV2.ecNoktaDogru(a.copyOf().also { it[0] = 2 }))
        val buyuk = byteArrayOf(4) + KriptoV2.sabitUzunluk(P, 48) + a.copyOfRange(49, 97)
        dogru(!KriptoV2.ecNoktaDogru(buyuk))
        dogru(KriptoV2.ecCoz(hv.s("A_ec").uppercase()) == null)
    }
    test("olumsuz: değiştirilmiş AAD/yol/durum/zaman, başka isteğe takılan cevap, yanlış yön anahtarı") {
        val kok = h(hv.s("K_kok"))
        val c = hv["cevap_muhru"].m()
        val g = h(c.s("govde")); val z = c.s("zaman"); val n = c.s("istek_nonce"); val sn = z.toLong()
        val bas = mapOf(Protokol.BASLIK_ZAMAN to z, Protokol.BASLIK_NONCE to n)
        fun ac(metot: String = "POST", yol: String = "/v2/oturumlar", durum: Int = 200, b: Map<String, String> = bas,
               nonce: String = n, simdi: Long = sn, govde: ByteArray = g) =
            Protokol.cevapAc(kok, metot, yol, durum, nonce, b, govde, simdi)
        dogru(ac() != null)
        dogru(ac(yol = "/v2/durum") == null, "yol")
        dogru(ac(metot = "GET") == null, "metot")
        dogru(ac(durum = 201) == null, "durum")
        dogru(ac(nonce = "cd".repeat(16), b = bas + (Protokol.BASLIK_NONCE to "cd".repeat(16))) == null, "başka isteğin nonce'u")
        dogru(ac(nonce = "cd".repeat(16)) == null, "nonce eşleşmesi")
        dogru(ac(b = bas + (Protokol.BASLIK_ZAMAN to (sn + 1).toString())) == null, "zaman AAD'de")
        dogru(ac(simdi = sn + 61) == null && ac(simdi = sn - 61) == null, "±60 sn")
        dogru(ac(simdi = sn + 60) != null)
        dogru(ac(govde = g.copyOf().also { it[20] = (it[20].toInt() xor 1).toByte() }) == null, "bozuk şifreli")
        dogru(ac(govde = g.copyOf(27)) == null, "kısa mühür")
        // istek mührü K_t2p ile: PC->telefon yönünde açılmamalı
        val i = hv["istek_muhru"].m()
        dogru(Protokol.cevapAc(kok, "POST", "/v2/oturumlar", 200, i.s("nonce"),
            mapOf(Protokol.BASLIK_ZAMAN to i.s("zaman"), Protokol.BASLIK_NONCE to i.s("nonce")), h(i.s("govde")), sn) == null)
    }
    test("olumsuz: eşleştirme cevap imzası (durum/zaman/nonce/gövde değişirse red)") {
        val ka = h(hv.s("kod_anahtari"))
        val govde = """{"surum":2}""".toByteArray()
        val n = "ab".repeat(16); val z = "1800000000"
        val aad = KriptoV2.cevapAad("POST", Protokol.YOL_ESLESTIR, 200, z, n)
        val bas = mapOf(Protokol.BASLIK_ZAMAN to z, Protokol.BASLIK_NONCE to n,
            Protokol.BASLIK_IMZA to KriptoV2.eslestirmeImzasi(ka, aad, govde))
        dogru(Protokol.eslestirmeCevabiDogru(ka, 200, n, bas, govde, z.toLong()))
        dogru(!Protokol.eslestirmeCevabiDogru(ka, 400, n, bas, govde, z.toLong()))
        dogru(!Protokol.eslestirmeCevabiDogru(ka, 200, "cd".repeat(16), bas, govde, z.toLong()))
        dogru(!Protokol.eslestirmeCevabiDogru(ka, 200, n, bas, """{"surum":1}""".toByteArray(), z.toLong()))
        dogru(!Protokol.eslestirmeCevabiDogru(ka, 200, n, bas, govde, z.toLong() + 100))
        dogru(!Protokol.eslestirmeCevabiDogru(ka, 200, n, bas - Protokol.BASLIK_IMZA, govde, z.toLong()))
    }
    test("cihaz adı: PC kuralı (1-40, yazdırılabilir, kenarda boşluk yok) ve temizleme") {
        dogru(!KriptoV2.cihazAdiGecerli("")); dogru(!KriptoV2.cihazAdiGecerli(" a")); dogru(!KriptoV2.cihazAdiGecerli("a\n"))
        dogru(!KriptoV2.cihazAdiGecerli("a".repeat(41))); dogru(KriptoV2.cihazAdiGecerli("a".repeat(40)))
        dogru(!KriptoV2.cihazAdiGecerli("a​b"), "biçim karakteri")
        esit("Redmi Note", KriptoV2.cihazAdiTemizle("  Redmi\u0000 Note "))
        esit("Telefon", KriptoV2.cihazAdiTemizle("   "))
        esit(40, KriptoV2.cihazAdiTemizle("ş".repeat(60)).length)
    }
    test("rastgele hibrit: iki taraf aynı K_kok ve kodu türetir; nonce'lar her mühürde farklı") {
        val r = SecureRandom()
        val a = KriptoV2.ecCiftUret(r); val b = KriptoV2.ecCiftUret(r)
        val aEc = KriptoV2.ecAcikKodla(a.public as java.security.interfaces.ECPublicKey)
        val bEc = KriptoV2.ecAcikKodla(b.public as java.security.interfaces.ECPublicKey)
        dogru(KriptoV2.ecNoktaDogru(aEc) && KriptoV2.ecNoktaDogru(bEc))
        val (x, ax) = KriptoV2.dhCift(r); val (y, by) = KriptoV2.dhCift(r)
        dogru(KriptoV2.dhDogru(ax) && KriptoV2.dhDogru(by))
        val ka = KriptoV2.kodAnahtari("ABCD-EFGH-JKLM-NPQR-STUV")!!
        val t = KriptoV2.eslestirmeOzeti("Tel", aEc, ax, bEc, by)
        val t1 = KriptoV2.anahtarTuret(ka, KriptoV2.ecOrtak(a.private, bEc)!!, KriptoV2.dhOrtak(x, by)!!, t)
        val t2 = KriptoV2.anahtarTuret(ka, KriptoV2.ecOrtak(b.private, aEc)!!, KriptoV2.dhOrtak(y, ax)!!, t)
        esit(hx(t1.kok), hx(t2.kok)); esit(t1.dogrulamaKodu, t2.dogrulamaKodu)
        val m1 = KriptoV2.muhurle(ByteArray(32), ByteArray(0), ByteArray(0), r)
        val m2 = KriptoV2.muhurle(ByteArray(32), ByteArray(0), ByteArray(0), r)
        esit(28, m1.size); dogru(!m1.contentEquals(m2))
        val get = Protokol.istekHazirla(t1.kok, "GET", "/v2/durum", null, 1, r)
        esit(0, get.govde.size); esit(56, get.basliklar.getValue(Protokol.BASLIK_MUHUR).length)
    }

    // ------------------------------------------------------------ JSON, adres, keşif
    test("JSON: Python json.dumps(ensure_ascii=False) ile aynı, okuma, bozuk girdi") {
        esit("""{"a":[1,true,null,"ş\"\\\n\u0001"],"b":{}}""".replace("\\u0001", "\\u0001"),
            Json.yaz(linkedMapOf("a" to listOf(1, true, null, "ş\"\\\n\u0001"), "b" to emptyMap<String, Any?>())))
        val o = Json.oku("""{"x": [1, -2.5, "aç"], "y": false}""").m()
        esit(listOf(1L, -2.5, "aç"), o["x"]); esit(false, o["y"])
        for (b in listOf("{", "[1,]", "{\"a\" 1}", "tru", "\"a", "1 2", "[".repeat(100) + "]".repeat(100))) {
            dogru(runCatching { Json.oku(b) }.isFailure, "kabul edildi: ${b.take(10)}")
        }
    }
    test("yerel adres: yalnız RFC 1918 / bağlantı yerel IPv4, ad yok") {
        for (a in listOf("192.168.1.5", "10.0.0.2", "172.16.0.1", "172.31.255.254", "169.254.3.4")) dogru(YerelAg.yerelAdresMi(a), a)
        for (a in listOf("8.8.8.8", "172.32.0.1", "127.0.0.1", "0.0.0.0", "192.168.1", "192.168.01.5", "pc.local",
            "192.168.1.256", "::1", "", "192.168.1.5 ")) dogru(!YerelAg.yerelAdresMi(a), a)
        dogru(!YerelAg.gecerliAdres(PcAdresi("192.168.1.5", 80)))
        dogru(runCatching { SoketHttp().gonder(PcAdresi("8.8.8.8", 47815), "GET", "/", emptyMap(), ByteArray(0), 1000) }
            .exceptionOrNull() is IOException, "yerel olmayan adrese bağlanmamalı")
    }
    test("keşif cevabı çözümü") {
        esit(47815, UdpKesif.cevapCoz("OPUS!v2 47815 Opus"))
        esit(47816, UdpKesif.cevapCoz("OPUS!v2 47816 Opus\n"))
        esit(null, UdpKesif.cevapCoz("OPUS!v1 47815 Opus"))
        esit(null, UdpKesif.cevapCoz("OPUS!v2 80 Opus"))
        esit(null, UdpKesif.cevapCoz("OPUS!v2 4x815 Opus"))
    }
    test("oturum JSON'u: saat dilimli ISO (saniyeli), küçük harf uuid, aralık dizisi") {
        val t = OffsetDateTime.parse("2026-12-06T10:00:00+03:00")
        val o = Oturum("0F8FAD5B-D9CB-469F-A165-70867728950E", 3, t, t.plusMinutes(30), 1500,
            listOf(Aralik(t, t.plusMinutes(25))))
        esit("""{"oturumlar":[{"uuid":"0f8fad5b-d9cb-469f-a165-70867728950e","ders_id":3,"basladi":"2026-12-06T10:00:00+03:00","bitti":"2026-12-06T10:30:00+03:00","net_sn":1500,"araliklar":[["2026-12-06T10:00:00+03:00","2026-12-06T10:25:00+03:00"]]}]}""",
            String(Protokol.oturumlarGovdesi(listOf(o)), Charsets.UTF_8))
        esit("""{"islem":"baslat","sure_dk":null}""", String(Protokol.elleEngelGovdesi(ElleEngelIstegi.Baslat(null))))
        esit("""{"islem":"durdur"}""", String(Protokol.elleEngelGovdesi(ElleEngelIstegi.Durdur)))
    }

    // ------------------------------------------------------------ sahte PC'ye karşı istemci akışı
    test("istemci: eşleştir (403 onay bekliyor -> 200), durum, engel, oturumlar, elle engel") { runBlocking {
        val pc = SahtePc()
        val kasa = BellekKasasi()
        val depo = SahteYerelDepo()
        val ist = WifiEsitleme(kasa, depo, http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {}, onayYoklamaMs = 10, onaySuresiMs = 100)
        esit(BaglantiDurumu.Eslesmemis, ist.baglanti.value)
        esit(AgHatasi.ESLESMEMIS, (ist.durumAl() as AgSonucu.Hata).tur)
        val adimlar = ist.eslestir(PcAdresi("192.168.1.5", 47815), "abcd-efgh-jklm-npqr-stuv", "Redmi Note 12 Pro").toList()
        esit(EslestirmeAdimi.Gonderiliyor, adimlar[0])
        esit(EslestirmeAdimi.DogrulamaKodu(KriptoV2.kodGoster(pc.sas!!)), adimlar[1])
        esit(EslestirmeAdimi.OnayBekleniyor, adimlar[2])
        esit(EslestirmeAdimi.Tamam("EV-PC"), adimlar.last())
        // Bulgu 2: PC'nin mühürlü 2xx'i (PC o an kesinleştirdi) gelince anahtar HEMEN yazılır; "Tamam" beklenmez.
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
        dogru(ist.eslesmeyiOnayla(), "yazılmış eşleşmede onay true")
        esit("Redmi Note 12 Pro", pc.cihazAdi)
        dogru(ist.baglanti.value is BaglantiDurumu.Bagli)

        val d = (ist.durumAl() as AgSonucu.Basarili).deger
        esit("EV-PC", d.pcAdi); esit(listOf(7L), d.dersler.map { it.id }); esit(3000L, d.dersler[0].planSn)
        val e = (ist.engelAl() as AgSonucu.Basarili).deger
        dogru(e.etkin); esit(listOf("youtube.com"), e.siteler[0].alanlar); esit("12", e.surum)

        val t = OffsetDateTime.parse("2026-12-06T10:00:00+03:00")
        fun ot(ders: Long, araliklar: List<Aralik> = listOf(Aralik(t, t.plusMinutes(25)))) =
            Oturum(UUID.randomUUID().toString().uppercase(), ders, t, t.plusMinutes(30), araliklar.sumOf { it.sureSn }, araliklar)
        val iyi = ot(7); val yerel = ot(-1); val bozuk = ot(7, emptyList()); val izin = ot(8)
        listOf(iyi, yerel, bozuk, izin).forEach { depo.oturumKaydet(it) }
        val r = (ist.oturumlariGonder(depo.gonderilmemisOturumlar()) as AgSonucu.Basarili).deger
        esit(listOf(iyi.uuid), r.alinan)                       // PC'nin küçük harfli cevabı asıl uuid'e eşlendi
        esit(setOf(izin.uuid to "izin_yok", bozuk.uuid to "zaman"), r.reddedilen.map { it.uuid to it.neden }.toSet())
        // gönderilemeyen (yerel ders, geçici red) kuyrukta kalır
        esit(setOf(yerel.uuid, izin.uuid), depo.gonderilmemisOturumlar().map { it.uuid }.toSet())
        // idempotent yeniden gönderim
        esit(listOf(iyi.uuid), (ist.oturumlariGonder(listOf(iyi)) as AgSonucu.Basarili).deger.alinan)
        esit(1, pc.yazilan.size)

        esit(AgSonucu.Basarili(Unit), ist.elleEngel(ElleEngelIstegi.Baslat(25)))
        esit(listOf("baslat"), pc.elleIslemler)
        val oz = (ist.simdiEsitle() as AgSonucu.Basarili).deger
        esit("EV-PC", oz.durum.pcAdi); esit("12", oz.engel?.surum)
        dogru(depo.pcDurumOnbellegi() != null && depo.engelOnbellegi() != null)
        // dersler önbelleğe hedef süreleriyle (bugünkü özetten) yazılır
        esit(listOf(3000L), depo.dersler.first().map { it.planSn })
        // eşitleme kapalıyken istek yapılmaz
        depo.esitlemeAcikYaz(false)
        esit(WifiEsitleme.ESITLEME_KAPALI, (ist.simdiEsitle() as AgSonucu.Hata).ayrinti)
        depo.esitlemeAcikYaz(true)
        dogru(ist.baglanti.value is BaglantiDurumu.Bagli)
    } }
    test("istemci: bozuk mühür -> IMZA_GECERSIZ (veri kullanılmaz), 401 -> YETKISIZ, ağ yok -> ULASILAMIYOR") { runBlocking {
        val pc = SahtePc()
        val kasa = BellekKasasi()
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {}, onayYoklamaMs = 1, onaySuresiMs = 10)
        ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T").toList()
        dogru(ist.eslesmeyiOnayla())
        pc.cevabiBoz = true
        esit(AgHatasi.IMZA_GECERSIZ, (ist.durumAl() as AgSonucu.Hata).tur)
        pc.cevabiBoz = false
        pc.saatFarki = 120                                      // PC saati 2 dk ileride: cevap ±60 dışı
        esit(AgHatasi.IMZA_GECERSIZ, (ist.durumAl() as AgSonucu.Hata).tur)
        pc.saatFarki = 0
        pc.zorla401 = true
        esit(AgHatasi.YETKISIZ, (ist.durumAl() as AgSonucu.Hata).tur)
        dogru(kasa.kayit != null, "401 eşleşmeyi silmemeli")
        pc.zorla401 = false
        pc.kapali = true
        esit(AgHatasi.ULASILAMIYOR, (ist.durumAl() as AgSonucu.Hata).tur)
        dogru(ist.baglanti.value is BaglantiDurumu.Ulasilamiyor)
        ist.eslesmeyiKaldir()
        esit(BaglantiDurumu.Eslesmemis, ist.baglanti.value); esit(null, kasa.kayit)
    } }
    test("istemci: eşleşme hataları (yanlış kod 401, reddedildi, iptal 409, imza bozuk, yerel olmayan adres)") { runBlocking {
        suspend fun dene(pc: SahtePc, adres: PcAdresi = PcAdresi("10.0.0.9", 47815), kod: String = "ABCDEFGHJKLMNPQRSTUV") =
            WifiEsitleme(BellekKasasi(), SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {},
                onayYoklamaMs = 1, onaySuresiMs = 100).eslestir(adres, kod, "T").toList().last()
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.KOD_GECERSIZ), dene(SahtePc(), kod = "ABCD"))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.KOD_GECERSIZ), dene(SahtePc(), kod = "ABCDEFGHJKLMNPQRSTUW"))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ULASILAMIYOR), dene(SahtePc(), adres = PcAdresi("8.8.8.8", 47815)))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.REDDEDILDI), dene(SahtePc().apply { reddet = true }))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IPTAL), dene(SahtePc().apply { iptal = true }))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IMZA_GECERSIZ), dene(SahtePc().apply { cevabiBoz = true }))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IMZA_GECERSIZ), dene(SahtePc().apply { eskiSurum = true }))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IMZA_GECERSIZ), dene(SahtePc().apply { gecersizNokta = true }))
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ZAMAN_ASIMI), dene(SahtePc().apply { onayGerekenYoklama = 1000 }))
    } }

    test("istemci: telefon onayı PC'den önce; iptal; tek tük şifresiz 401 yoklamayı bitirmez") { runBlocking {
        // telefon "aynı" der (DogrulamaKodu anında), PC sonra onaylar -> kasaya yazılır
        val pc = SahtePc().apply { sifresiz401 = 5; onayGerekenYoklama = 3 }
        val kasa = BellekKasasi()
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {}, onayYoklamaMs = 1, onaySuresiMs = 100)
        val son = ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T")
            .onEach { if (it is EslestirmeAdimi.DogrulamaKodu) dogru(ist.eslesmeyiOnayla()) }.toList().last()
        esit(EslestirmeAdimi.Tamam("EV-PC"), son)
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
        // iptal: kodlar farklı -> akış IPTAL, kasaya yazılmaz, önceki eşleşme durur
        val pc2 = SahtePc().apply { onayGerekenYoklama = 1000 }
        val kasa2 = BellekKasasi()
        val ist2 = WifiEsitleme(kasa2, SahteYerelDepo(), http = pc2, saatMs = { pc2.saatSn * 1000 }, bekle = {}, onayYoklamaMs = 1, onaySuresiMs = 100)
        val son2 = ist2.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T")
            .onEach { if (it is EslestirmeAdimi.OnayBekleniyor) ist2.eslesmeyiIptal() }.toList().last()
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IPTAL), son2)
        esit(null, kasa2.kayit)
        dogru(!ist2.eslesmeyiOnayla())
        dogru(pc2.kok != null)
    } }
    test("istemci (bulgu 2): PC onayı gelince kullanıcı Tamam demeden de yazılır; süre sınırı yok") { runBlocking {
        val pc = SahtePc()
        val eski = EsKaydi(ByteArray(48) { 7 }, PcAdresi("192.168.1.5", 47815), "ESKI-PC", 1L)
        val kasa = BellekKasasi(eski)
        var ek = 0L
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 + ek }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 1_000)
        esit(EslestirmeAdimi.Tamam("EV-PC"), ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T").toList().last())
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
        ek = 10_000_000                                         // saatler sonra da geçerli (bellekte bekleyen aday yok)
        dogru(ist.eslesmeyiOnayla())
        ist.eslesmeyiIptal()                                    // yazılmış eşleşme geri alınmaz (PC de yeni anahtarda)
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
    } }
    test("istemci (bulgu 2): PC onayından ÖNCE vazgeçilirse önceki eşleşme aynen kalır") { runBlocking {
        val pc = SahtePc().apply { onayGerekenYoklama = 1000 }
        val eski = EsKaydi(ByteArray(48) { 7 }, PcAdresi("192.168.1.5", 47815), "ESKI-PC", 1L)
        val kasa = BellekKasasi(eski)
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        val son = ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T")
            .onEach { if (it is EslestirmeAdimi.OnayBekleniyor) ist.eslesmeyiIptal() }.toList().last()
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.IPTAL), son)
        dogru(kasa.kayit === eski, "önceki eşleşme korunmalı")
        dogru(!ist.eslesmeyiOnayla())
    } }
    test("istemci (bulgu 2): PC'ye gitmiş onay yoklamasının 2xx'i, akış iptal edilse de yazılır") { runBlocking {
        val pc = SahtePc().apply { onayGerekenYoklama = 2 }
        val kasa = BellekKasasi()
        lateinit var ist: WifiEsitleme
        lateinit var is_: kotlinx.coroutines.Job
        // 3. yoklama (PC onayladı) PC'de işlenirken kullanıcı Vazgeç'e basar ve akış iptal edilir
        pc.yoklamaKancasi = { n -> if (n == 3) { is_.cancel(); kotlinx.coroutines.runBlocking { ist.eslesmeyiIptal() } } }
        ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        is_ = launch(Dispatchers.IO) { ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T").collect {} }
        is_.join()
        dogru(is_.isCancelled)
        // PC bu 2xx'i vermeden önce kesinleştirdi: telefon da yazmış olmalı (yoksa iki taraf farklı anahtarla kalırdı)
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
    } }
    test("istemci (bulgu 8): saat farkı yalnız doğrulanmış cevaptan ölçülür") { runBlocking {
        val pc = SahtePc()
        val ist = WifiEsitleme(BellekKasasi(), SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T").toList()
        pc.saatFarki = 20                                       // PC 20 sn ileride
        dogru(ist.durumAl() is AgSonucu.Basarili)
        esit(-20L, ist.olculenSaatFarkiSn)
        pc.saatFarki = -7
        pc.cevabiBoz = true                                     // doğrulanmayan cevap ölçümü değiştirmez
        ist.durumAl()
        esit(-20L, ist.olculenSaatFarkiSn)
        pc.cevabiBoz = false
        ist.durumAl()
        esit(7L, ist.olculenSaatFarkiSn)
    } }
    test("istemci (bulgu 11): cevabı kaybolan eşleştirme isteği AYNI anahtarlarla bir kez daha gider") { runBlocking {
        val pc = SahtePc().apply { pcGibiTekrar = true; eslestirmeCevabiKaybolsun = 1 }
        val kasa = BellekKasasi()
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        esit(EslestirmeAdimi.Tamam("EV-PC"), ist.eslestir(PcAdresi("192.168.1.5", 47815), "ABCDEFGHJKLMNPQRSTUV", "T").toList().last())
        esit(2, pc.eslestirmeGovdeleri.size)
        esit(1, pc.eslestirmeGovdeleri.toSet().size)            // ikinci gönderim aynı taahhüt (PC iptal etmez)
        esit(hx(pc.kok!!), hx(kasa.kayit!!.kok))
    } }
    test("istemci (bulgu 11): ulaşılamayınca kullanıcının aynı kodla yeniden denemesi aynı anahtarları kullanır") { runBlocking {
        val pc = SahtePc().apply { pcGibiTekrar = true; eslestirmeCevabiKaybolsun = 2 }
        val kasa = BellekKasasi()
        var ek = 0L
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, saatMs = { pc.saatSn * 1000 + ek }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        val adres = PcAdresi("192.168.1.5", 47815)
        esit(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ULASILAMIYOR), ist.eslestir(adres, "ABCDEFGHJKLMNPQRSTUV", "T").toList().last())
        esit(EslestirmeAdimi.Tamam("EV-PC"), ist.eslestir(adres, "abcd-efgh-jklm-npqr-stuv", "T").toList().last())
        esit(1, pc.eslestirmeGovdeleri.toSet().size)
        // başka kod / süresi geçmiş taslak: yeni anahtarlar (PC'de bu, ikinci cihaz sayılır)
        val pc2 = SahtePc().apply { eslestirmeCevabiKaybolsun = 2 }
        val ist2 = WifiEsitleme(BellekKasasi(), SahteYerelDepo(), http = pc2, saatMs = { pc2.saatSn * 1000 + ek }, bekle = {},
            onayYoklamaMs = 1, onaySuresiMs = 100)
        ist2.eslestir(adres, "ABCDEFGHJKLMNPQRSTUV", "T").toList()
        ek = WifiEsitleme.TASLAK_SURESI_MS
        ist2.eslestir(adres, "ABCDEFGHJKLMNPQRSTUV", "T").toList()
        esit(2, pc2.eslestirmeGovdeleri.toSet().size)
    } }
    test("JSON: kaçış dizisinde yalnız 4 hex") {
        val ters = 92.toChar()                                  // ters eğik çizgi
        esit("A", Json.oku("\"${ters}u0041\""))
        for (b in listOf("u+041", "u-041", "u00g1", "u004")) {
            dogru(runCatching { Json.oku("\"$ters$b\"") }.isFailure, b)
        }
    }

    test("güvenlik 8: telefonda eklenen ders PC'de oluşur, oturumu PC kimliğiyle gider; Geri al penceresindeki oturum gitmez") { runBlocking {
        val pc = SahtePc()
        val kasa = BellekKasasi()
        val depo = SahteYerelDepo()
        val ist = WifiEsitleme(kasa, depo, http = pc, saatMs = { pc.saatSn * 1000 }, bekle = {}, onayYoklamaMs = 10, onaySuresiMs = 100)
        ist.eslestir(PcAdresi("192.168.1.5", 47815), "abcd-efgh-jklm-npqr-stuv", "Pixel").toList()
        dogru(ist.eslesmeyiOnayla())
        val t = OffsetDateTime.parse("2026-12-06T10:00:00+03:00")
        fun ot(uuid: String, ders: Long) = Oturum(uuid, ders, t, t.plusMinutes(30), 25 * 60L, listOf(Aralik(t, t.plusMinutes(25))))
        // Eski PC sürümü (/v2/dersler yok): ders telefonda kalır, oturum kuyrukta bekler, eşitleme bozulmaz
        pc.derslerYok = true
        val bio = depo.dersEkle("Biyoloji", "#35C987", 1800)
        val u1 = UUID.randomUUID().toString()
        depo.oturumKaydet(ot(u1, bio.id))
        dogru(ist.simdiEsitle() is AgSonucu.Basarili, "eşitleme bozulmamalı")
        esit(listOf(u1), depo.gonderilmemisOturumlar().map { it.uuid })
        dogru(depo.dersler.first().any { it.id == bio.id }, "ders telefonda kalmalı")
        // Yeni PC: ders oluşur, oturum PC kimliğiyle gider
        pc.derslerYok = false
        val kim = depo.dersEkle("  KİMYA2 ", "", 600)                 // renk yok: PC paletinden
        val r = (ist.oturumlariGonder(depo.gonderilecekOturumlar()) as AgSonucu.Basarili).deger
        esit(listOf(u1), r.alinan)
        val bioPc = pc.yazilanDers.getValue(u1.lowercase())
        dogru(bioPc > 0, "PC kimliği pozitif olmalı")
        esit(listOf(mapOf<String, Any?>("ad" to "Biyoloji", "renk" to "#35C987"), mapOf<String, Any?>("ad" to "KİMYA2", "renk" to null)),
            pc.dersIstekleri.toList())
        esit(listOf(30L, 10L), pc.dersHedefleri.toList())   // eklendiği günün hedefi de gider
        dogru(depo.dersler.first().none { it.id < 0 }, "geçici ders kalmamalı: ${depo.dersler.first()}")
        dogru(depo.dersler.first().any { it.id == bioPc && it.ad == "Biyoloji" && it.planSn == 1800L })
        dogru(kim.id < 0)
        // İkinci eşitleme dersleri yeniden istemez
        ist.simdiEsitle()
        esit(2, pc.dersIstekleri.size)
        // Aynı adlı ders telefonda (PC'den gelmiş) varsa yenisi açılmaz, o seçilir
        esit(7L, depo.dersEkle("  kimya ", "#35C987", 600).id)
        // Geri al penceresi: bekletilen oturum simdiEsitle ile de, doğrudan gönderimle de gitmez
        val u2 = UUID.randomUUID().toString()
        depo.gonderimiBeklet(u2)
        depo.oturumKaydet(ot(u2, 7))
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        esit(emptyList<String>(), (ist.oturumlariGonder(depo.gonderilmemisOturumlar()) as AgSonucu.Basarili).deger.alinan)
        dogru(u2.lowercase() !in pc.yazilan, "bekletilen oturum gitmemeli")
        depo.gonderimiSerbestBirak(u2)
        ist.simdiEsitle()
        dogru(u2.lowercase() in pc.yazilan, "pencere kapanınca gitmeli")
        esit(emptyList<Oturum>(), depo.gonderilmemisOturumlar())
    } }

    // ------------------------------------------------------------ uçtan uca (isteğe bağlı)
    val e2e = System.getenv("OPUS_E2E_ADRES")
    if (e2e != null) uctanUca(e2e)
}

/** Sunucu tarafını kimlik.py / ag.py / denetleyici.py'ye göre taklit eden sahte PC (yalnız testte). */
internal class SahtePc : HttpTasiyici {
    var saatSn = 1_800_000_000L
    var saatFarki = 0L
    val kodAnahtari = KriptoV2.kodAnahtari("ABCDEFGHJKLMNPQRSTUV")!!
    var kok: ByteArray? = null
    var sas: String? = null
    var cihazAdi: String? = null
    var yoklama = 0
    var onayGerekenYoklama = 1
    var reddet = false; var iptal = false; var cevabiBoz = false; var eskiSurum = false; var gecersizNokta = false
    var zorla401 = false; var kapali = false
    var sifresiz401 = 0                                         // onay yoklamasında ilk N istek: şifresiz 401 (sahte)
    var saat401 = 0                                             // ilk N mühürlü istek: şifresiz "saat" 401 (sahte)
    /** Bulgu 11: ilk N eşleştirme isteği PC'de İŞLENİR ama cevabı kaybolur (IOException). */
    var eslestirmeCevabiKaybolsun = 0
    /** PC gibi: taahhüt varken AYNI (ad, C) aynı B'yi alır, başka taahhüt 409 iptal. */
    var pcGibiTekrar = false
    /** İki adımı bilmeyen eski PC: 1. adıma imzalı 400 gecersiz_eslestirme. */
    var eskiPc = false
    /** Cevap AAD'sine adres bağlanır mı (istek X-Opus-Adres: 1 taşıyorsa); false: eski PC. */
    var adresBagla = true
    /** 1. adım kimlikleri ("ad|C"), gönderim sırasıyla. */
    val eslestirmeGovdeleri = mutableListOf<String>()
    /** 2. adım gövdeleri. */
    val acmaGovdeleri = mutableListOf<String>()
    /** Mühürlü isteklerin yolları (sırayla). */
    val muhurluYollar = mutableListOf<String>()
    private var taahhutIzi: String? = null
    private var taahhutCevabi: Map<String, Any?>? = null
    private var taahhut: ByteArray? = null
    private var pcAnahtari: Triple<java.security.KeyPair, BigInteger, Pair<ByteArray, BigInteger>>? = null
    /** Her mühürlü istekte (1'den sayılır) cevaptan ÖNCE çağrılır (ör. tam o an iptal). */
    var yoklamaKancasi: ((Int) -> Unit)? = null
    private var istekSayisi = 0
    val yazilan = mutableSetOf<String>()
    /** uuid -> gelen ders_id (telefonda eklenen dersin PC kimliğiyle gittiği denetlenir). */
    val yazilanDers = mutableMapOf<String, Long>()
    /** POST /v2/dersler gövdeleri; [derslerYok]: eski PC sürümü (404). */
    val dersIstekleri = mutableListOf<Map<String, Any?>>()
    /** POST /v2/dersler gövdelerindeki hedef_dk değerleri (dakika). */
    val dersHedefleri = mutableListOf<Long>()
    var derslerYok = false
    val elleIslemler = mutableListOf<String>()
    private val r = SecureRandom()

    private fun bos(d: Int) = HamCevap(d, emptyMap(), ByteArray(0))

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (kapali) throw IOException("bağlantı reddedildi")
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val cz = (saatSn + saatFarki).toString()
        if (yol == Protokol.YOL_ESLESTIR) {
            val imza = KriptoV2.eslestirmeImzasi(kodAnahtari, KriptoV2.istekAad(metot, yol, z, n), govde)
            if (imza != basliklar[Protokol.BASLIK_IMZA]) return bos(401)
            val g = Json.oku(String(govde, Charsets.UTF_8)).jNesne()
            val (durum, nesne) = if (eskiPc) {
                400 to mapOf("hata" to "gecersiz_eslestirme")            // iki adımı bilmeyen eski PC
            } else if (g["adim"] == Protokol.ADIM_TAAHHUT) {
                check(g.keys == setOf("surum", "takim", "adim", "cihaz_adi", "C") && g["surum"] == 2L)
                check(g["A_ec"] == null && g["A_dh"] == null)            // A, B alınmadan gösterilmez
                val iz = "${g["cihaz_adi"]}|${g["C"]}"
                eslestirmeGovdeleri += iz
                val tekrar = pcGibiTekrar && taahhutIzi != null
                if (iptal || (tekrar && taahhutIzi != iz)) 409 to mapOf("hata" to "iptal")
                else if (tekrar) 200 to taahhutCevabi!!
                else {
                    cihazAdi = g.metin("cihaz_adi")
                    taahhut = KriptoV2.hexCoz(g.metin("C"))
                    val ec = KriptoV2.ecCiftUret(r); val (y, bDh) = KriptoV2.dhCift(r)
                    val bEc = KriptoV2.ecAcikKodla(ec.public as java.security.interfaces.ECPublicKey)
                    pcAnahtari = Triple(ec, y, bEc to bDh)
                    val cevap = linkedMapOf<String, Any?>("surum" to (if (eskiSurum) 1 else 2), "takim" to KriptoV2.TAKIM,
                        "B_ec" to (if (gecersizNokta) KriptoV2.hex(bEc.copyOf().also { it[96] = (it[96] + 1).toByte() }) else KriptoV2.hex(bEc)),
                        "B_dh" to KriptoV2.dhHex(bDh))
                    taahhutIzi = iz; taahhutCevabi = cevap
                    200 to cevap
                }
            } else {
                check(g["adim"] == Protokol.ADIM_AC && g.keys == setOf("surum", "takim", "adim", "cihaz_adi", "A_ec", "A_dh", "r"))
                val aEc = KriptoV2.ecCoz(g["A_ec"])!!; val aDh = KriptoV2.dhCoz(g["A_dh"])!!
                val rr = KriptoV2.hexCoz(g.metin("r"))!!
                acmaGovdeleri += String(govde, Charsets.UTF_8)
                val (ec, y, b) = pcAnahtari!!
                if (!KriptoV2.taahhut(g.metin("cihaz_adi"), aEc, aDh, rr).contentEquals(taahhut)) {
                    409 to mapOf("hata" to "iptal")                         // A, taahhüt edilen değil
                } else {
                    val t = KriptoV2.anahtarTuret(kodAnahtari, KriptoV2.ecOrtak(ec.private, aEc)!!, KriptoV2.dhOrtak(y, aDh)!!,
                        KriptoV2.eslestirmeOzeti(cihazAdi!!, aEc, aDh, b.first, b.second))
                    kok = t.kok; sas = t.dogrulamaKodu
                    200 to mapOf("surum" to 2, "takim" to KriptoV2.TAKIM, "tamam" to true)
                }
            }
            if (eslestirmeCevabiKaybolsun > 0) { eslestirmeCevabiKaybolsun--; throw IOException("cevap kayboldu") }
            val veri = Json.yaz(nesne).toByteArray()
            var i = KriptoV2.eslestirmeImzasi(kodAnahtari, KriptoV2.cevapAad("POST", yol, durum, cz, n), veri)
            if (cevabiBoz) i = i.replaceRange(0, 1, if (i[0] == 'a') "b" else "a")
            return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n, Protokol.BASLIK_IMZA to i), veri)
        }
        val k = kok ?: return bos(401)
        if (zorla401) return bos(401)
        if (sifresiz401 > 0) { sifresiz401--; return bos(401) }
        if (saat401 > 0) {                                      // şifresiz saat teşhisi (ağdaki biri de gönderebilir)
            saat401--
            return HamCevap(401, emptyMap(), """{"hata":"saat","pc_zaman":${saatSn - 600}}""".toByteArray())
        }
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(k)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duz = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n)) ?: return bos(401)
        muhurluYollar += yol
        yoklamaKancasi?.invoke(++istekSayisi)
        val (durum, nesne) = when {
            reddet -> return bos(401)
            yoklama++ < onayGerekenYoklama -> 403 to mapOf("hata" to "onay_bekliyor")
            yol == Protokol.YOL_DURUM || yol == Protokol.YOL_ESLESME_YOKLAMA -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2026-12-06T12:00:00+03:00",
                "ders_aktif" to mapOf("ders_id" to 7, "ders_adi" to "Kimya", "basladi" to "2026-12-06T11:00:00+03:00", "durum" to "mola"),
                "bugun" to mapOf("toplam_sn" to 60, "hedef_sn" to 7200,
                    "dersler" to listOf(mapOf("id" to 7, "ad" to "Kimya", "renk" to "#38bdf8", "sn" to 60, "plan_sn" to 3000))),
                "dersler" to listOf(mapOf("id" to 7, "ad" to "Kimya", "renk" to "#38bdf8")), "mola_bakiye_sn" to -120)
            yol == Protokol.YOL_ENGEL -> 200 to mapOf("aktif" to true, "etkin" to true, "neden" to "elle", "bitis" to null,
                "liste" to listOf(mapOf("ad" to "YouTube", "alanlar" to listOf("youtube.com"), "grup" to null)),
                "gruplar" to listOf(mapOf("kimlik" to "g1", "ad" to "Video")), "surum" to 12)
            yol == Protokol.YOL_OTURUMLAR -> {
                val l = Json.oku(String(duz, Charsets.UTF_8)).jNesne()["oturumlar"].jDizi().map { it.jNesne() }
                val alinan = mutableListOf<String>(); val red = mutableListOf<Map<String, Any?>>()
                for (o in l) {
                    val u = o.metin("uuid")
                    check(u == u.lowercase())
                    if (o.tamsayi("ders_id") == 8L) red += mapOf("uuid" to u, "neden" to "izin_yok")
                    else { yazilan += u; alinan += u; yazilanDers[u] = o.tamsayi("ders_id") }
                }
                200 to mapOf("alinan" to alinan, "reddedilen" to red)
            }
            yol == Protokol.YOL_DERSLER && !derslerYok -> {
                val g = Json.oku(String(duz, Charsets.UTF_8)).jNesne()
                // hedef_dk + tarih isteğe bağlı ve birlikte (telefonda eklendiği günün hedefi)
                check(g.keys == setOf("ad", "renk") || g.keys == setOf("ad", "renk", "hedef_dk", "tarih"))
                dersIstekleri += g.filterKeys { it == "ad" || it == "renk" }
                if ("hedef_dk" in g) dersHedefleri += (g["hedef_dk"] as Number).toLong()
                val ad = g.metin("ad")
                // PC'de "Kimya" (7) zaten var: aynı ad o derse; başka ad yeni ders (kimlik ada bağlı: idempotent)
                val id = if (ad.equals("kimya", ignoreCase = true)) 7L else 40L + (ad.hashCode().toLong() and 0xff)
                200 to mapOf("tamam" to true, "yeni" to (id != 7L),
                    "ders" to mapOf("id" to id, "ad" to (if (id == 7L) "Kimya" else ad), "renk" to (g["renk"] ?: "#A78BFA")))
            }
            yol == Protokol.YOL_ELLE_ENGEL -> {
                elleIslemler += Json.oku(String(duz, Charsets.UTF_8)).jNesne().metin("islem")
                200 to mapOf("tamam" to true, "mesaj" to null, "engel" to null)
            }
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val bagli = if (adresBagla && basliklar[Protokol.BASLIK_ADRES] == "1") "${adres.ip}:${adres.port}" else null
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n, bagli), r)
        if (cevabiBoz) veri[veri.size - 1] = (veri[veri.size - 1].toInt() xor 1).toByte()
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

/** Uçtan uca (OPUS_E2E_ADRES verilirse): gerçek PC sunucusuna karşı; ayrıntı PcUctanUca.kt. */
private fun uctanUca(adresMetni: String) {
    test("E2E: gerçek PC sunucusuna karşı keşif, iki adımlı eşleşme, durum, oturum, tam eşitleme") {
        val hatalar = pcUctanUca(adresMetni)
        dogru(hatalar.isEmpty(), hatalar.joinToString("; "))
    }
}
