package com.opus.sayac.ag

import java.math.BigInteger
import java.security.AlgorithmParameters
import java.security.KeyFactory
import java.security.KeyPair
import java.security.KeyPairGenerator
import java.security.MessageDigest
import java.security.PrivateKey
import java.security.SecureRandom
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec
import java.security.spec.ECParameterSpec
import java.security.spec.ECPoint
import java.security.spec.ECPrivateKeySpec
import java.security.spec.ECPublicKeySpec
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/*
 * Kripto v2 (docs/sozlesme-esitleme.md §2-3, docs/kripto-v2-tasarim.md). Yalnız JCA yerleşikleri
 * (KeyPairGenerator/KeyAgreement "ECDH" secp384r1, BigInteger.modPow, Mac "HmacSHA384", Cipher "AES/GCM/NoPadding").
 * PC karşılığı: eklentiler/telefon_esitleme/kripto.py + kimlik.py. Android'e bağımlı değil (JVM birim testleri koşar).
 *
 * Not: P-384 + MODP-3072 hibriti kuantum sonrası (PQ) bir yapı DEĞİLDİR; yalnız klasik bir zayıflığa karşı çift sigortadır.
 */
internal object KriptoV2 {
    const val SURUM = 2
    const val TAKIM = "p384+modp3072"
    const val ALFABE = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    const val KOD_UZUNLUK = 20
    const val ANAHTAR_BAYT = 48
    const val CIHAZ_ADI_EN_UZUN = 40
    const val GCM_NONCE = 12
    const val GCM_ETIKET = 16
    const val MUHUR_EN_KISA = GCM_NONCE + GCM_ETIKET
    const val EC_BAYT = 48
    const val EC_ACIK_BAYT = 1 + 2 * EC_BAYT
    const val DH_BAYT = 384
    const val HASH_BAYT = 48

    private val KOD_TUZU = "opus-v2-kod".toByteArray(Charsets.US_ASCII)
    private val T_ONEKI = "opus-v2-eslestir".toByteArray(Charsets.US_ASCII)
    private val TAAHHUT_ONEKI = "opus-v2-taahhut".toByteArray(Charsets.US_ASCII)
    /** Taahhüt sırrı r'nin uzunluğu (PC kimlik.TAAHHUT_SIR_BAYT). */
    const val TAAHHUT_SIR_BAYT = 32
    private val BILGI_KOK = "opus-v2 kok".toByteArray(Charsets.US_ASCII)
    private val BILGI_SAS = "opus-v2 sas".toByteArray(Charsets.US_ASCII)
    private val BILGI_T2P = "opus-v2 tel->pc".toByteArray(Charsets.US_ASCII)
    private val BILGI_P2T = "opus-v2 pc->tel".toByteArray(Charsets.US_ASCII)
    private const val AAD_ONEKI = "opus-v2"

    // ------------------------------------------------------------ P-384 (secp384r1)
    val P384_P = BigInteger("fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000ffffffff", 16)
    val P384_B = BigInteger("b3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef", 16)
    private val UC = BigInteger.valueOf(3)
    private val IKI = BigInteger.valueOf(2)

    // ------------------------------------------------------------ MODP-3072 (RFC 3526 grup 15), g = 2
    val DH_P = BigInteger(
        "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD129024E088A67CC74020BBEA63B139B22514A08798E3404DD" +
            "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED" +
            "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3DC2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F" +
            "83655D23DCA3AD961C62F356208552BB9ED529077096966D670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B" +
            "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9DE2BCBF6955817183995497CEA956AE515D2261898FA0510" +
            "15728E5A8AAAC42DAD33170D04507A33A85521ABDF1CBA64ECFB850458DBEF0A8AEA71575D060C7DB3970F85A6E1E4C7" +
            "ABF5AE8CDB0933D71E8C94E04A25619DCEE3D2261AD2EE6BF12FFA06D98A0864D87602733EC86A64521F2B18177B200C" +
            "BBE117577A615D6C770988C0BAD946E208E24FA074E5AB3143DB5BFCE0FD108E4B82D120A93AD2CAFFFFFFFFFFFFFFFF", 16)
    val DH_G: BigInteger = BigInteger.valueOf(2)
    val DH_Q: BigInteger = DH_P.subtract(BigInteger.ONE).shiftRight(1)
    private val DH_UST: BigInteger = DH_P.subtract(IKI)          // p - 2

    // ------------------------------------------------------------ temel yardımcılar
    fun sha384(vararg parcalar: ByteArray): ByteArray {
        val md = MessageDigest.getInstance("SHA-384")
        for (p in parcalar) md.update(p)
        return md.digest()
    }

    fun hmacSha384(anahtar: ByteArray, vararg parcalar: ByteArray): ByteArray {
        val mac = Mac.getInstance("HmacSHA384")
        mac.init(SecretKeySpec(anahtar, "HmacSHA384"))
        for (p in parcalar) mac.update(p)
        return mac.doFinal()
    }

    /** Keşif etiketinin hex uzunluğu (PC kimlik.KESIF_ETIKET_HEX). */
    const val KESIF_ETIKET_HEX = 32

    /**
     * UDP keşif cevabı etiketi = ilk 32 hex(HMAC-SHA384(kod_anahtari, "opus-v2 kesif" || lp(ip) || lp(port))).
     * PC kimlik.kesif_etiketi ile aynı (ortak vektör: kripto_v2.json "kesif_etiketi").
     */
    fun kesifEtiketi(kodAnahtari: ByteArray, ip: String, port: Int): String =
        hex(hmacSha384(kodAnahtari, "opus-v2 kesif".toByteArray(Charsets.US_ASCII), lp(ip), lp(port.toString())))
            .substring(0, KESIF_ETIKET_HEX)

    /**
     * Eşleşmiş telefonun yeniden keşfi (tur 3 B8; PC kimlik.kesif_*; ortak vektör: kripto_v2.json "esli_kesif").
     * K_kesif = HKDF-Expand-SHA384(K_kok, "opus-v2 kesif-esli", 32).
     */
    fun kesifAnahtari(kok: ByteArray): ByteArray = hkdfExpand(kok, "opus-v2 kesif-esli".toByteArray(Charsets.US_ASCII), 32)

    /** "OPUS?v2 <zaman> <nonce> <ilk 32 hex(HMAC(K_kesif, "opus-v2 kesif-istek" || lp(zaman) || lp(nonce)))>". */
    fun esliKesifIstegi(kok: ByteArray, zamanSn: Long, nonce: String): String {
        val e = hex(hmacSha384(kesifAnahtari(kok), "opus-v2 kesif-istek".toByteArray(Charsets.US_ASCII),
            lp(zamanSn.toString()), lp(nonce))).substring(0, KESIF_ETIKET_HEX)
        return "OPUS?v2 $zamanSn $nonce $e"
    }

    /** PC cevabının etiketi: ilk 32 hex(HMAC(K_kesif, "opus-v2 kesif-cevap" || lp(nonce) || lp(ip) || lp(port))). */
    fun esliKesifCevapEtiketi(kok: ByteArray, nonce: String, ip: String, port: Int): String =
        hex(hmacSha384(kesifAnahtari(kok), "opus-v2 kesif-cevap".toByteArray(Charsets.US_ASCII), lp(nonce), lp(ip),
            lp(port.toString()))).substring(0, KESIF_ETIKET_HEX)

    /** Sabit zamanlı karşılaştırma. */
    fun ayni(a: ByteArray?, b: ByteArray?): Boolean = a != null && b != null && MessageDigest.isEqual(a, b)

    /** Uzunluk önekli alan: 4 bayt big-endian uzunluk + veri. */
    fun lp(veri: ByteArray): ByteArray {
        val n = veri.size
        return byteArrayOf((n ushr 24).toByte(), (n ushr 16).toByte(), (n ushr 8).toByte(), n.toByte()) + veri
    }

    fun lp(metin: String): ByteArray = lp(metin.toByteArray(Charsets.UTF_8))

    fun hex(b: ByteArray): String {
        val s = StringBuilder(b.size * 2)
        for (x in b) {
            val v = x.toInt() and 0xff
            s.append(HEX[v ushr 4]).append(HEX[v and 0x0f])
        }
        return s.toString()
    }

    private const val HEX = "0123456789abcdef"

    /** KÜÇÜK harf hex -> bayt; biçim bozuksa null. */
    fun hexCoz(s: String?): ByteArray? {
        if (s == null || s.length % 2 != 0) return null
        val out = ByteArray(s.length / 2)
        for (i in out.indices) {
            val h = HEX.indexOf(s[2 * i]); val l = HEX.indexOf(s[2 * i + 1])
            if (h < 0 || l < 0) return null
            out[i] = ((h shl 4) or l).toByte()
        }
        return out
    }

    /** İşaretsiz big-endian, tam [n] bayt (baştan sıfırlı). Sığmazsa IllegalArgumentException. */
    fun sabitUzunluk(x: BigInteger, n: Int): ByteArray {
        require(x.signum() >= 0) { "negatif" }
        val b = x.toByteArray()
        val bas = if (b.size > 1 && b[0] == 0.toByte()) 1 else 0
        val uz = b.size - bas
        require(uz <= n) { "sayı sığmıyor" }
        val out = ByteArray(n)
        System.arraycopy(b, bas, out, n - uz, uz)
        return out
    }

    fun isaretsiz(b: ByteArray): BigInteger = BigInteger(1, b)

    // ------------------------------------------------------------ HKDF-SHA384 (RFC 5869)
    fun hkdfExtract(salt: ByteArray?, ikm: ByteArray): ByteArray =
        hmacSha384(if (salt == null || salt.isEmpty()) ByteArray(HASH_BAYT) else salt, ikm)

    fun hkdfExpand(prk: ByteArray, info: ByteArray, uzunluk: Int): ByteArray {
        require(uzunluk in 1..255 * HASH_BAYT) { "hkdf uzunluk" }
        val cikti = java.io.ByteArrayOutputStream(uzunluk + HASH_BAYT)
        var t = ByteArray(0)
        var i = 0
        while (cikti.size() < uzunluk) {
            i++
            t = hmacSha384(prk, t, info, byteArrayOf(i.toByte()))
            cikti.write(t)
        }
        return cikti.toByteArray().copyOf(uzunluk)
    }

    fun hkdf(ikm: ByteArray, salt: ByteArray?, info: ByteArray, uzunluk: Int): ByteArray =
        hkdfExpand(hkdfExtract(salt, ikm), info, uzunluk)

    // ------------------------------------------------------------ kod
    /** Kullanıcı girdisi -> normal kod (tire/boşluk atılır, BÜYÜK harf; uzunluk + alfabe denetimi) ya da null. */
    fun kodNormalle(metin: String?): String? {
        if (metin == null) return null
        val k = metin.filter { it != '-' && it != ' ' && it != '\t' }.uppercase(java.util.Locale.ROOT)
        return if (k.length == KOD_UZUNLUK && k.all { it in ALFABE }) k else null
    }

    /** HKDF-SHA384(ikm = normal kod (ASCII), salt = "opus-v2-kod", info = "", L = 48). Geçersiz kod: null. */
    fun kodAnahtari(kod: String): ByteArray? {
        val k = kodNormalle(kod) ?: return null
        return hkdf(k.toByteArray(Charsets.US_ASCII), KOD_TUZU, ByteArray(0), ANAHTAR_BAYT)
    }

    /**
     * PC'deki `cihaz_adi_gecerli` aynası: 1-40 karakter (kod noktası), Python `isprintable()` anlamında yazdırılabilir,
     * başta/sonda boşluk yok.
     */
    fun cihazAdiGecerli(ad: String): Boolean {
        val n = ad.codePointCount(0, ad.length)
        if (n == 0 || n > CIHAZ_ADI_EN_UZUN || ad != kirp(ad)) return false
        return ad.codePoints().allMatch { yazdirilabilir(it) }
    }

    private fun yazdirilabilir(cp: Int): Boolean {
        if (cp == 0x20) return true
        return when (Character.getType(cp).toByte()) {
            Character.CONTROL, Character.FORMAT, Character.SURROGATE, Character.PRIVATE_USE, Character.UNASSIGNED,
            Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR, Character.SPACE_SEPARATOR -> false
            else -> true
        }
    }

    /** Python `str.strip()` karşılığı (Unicode boşlukları baştan/sondan atar). */
    fun kirp(s: String): String {
        var b = 0
        var e = s.length
        while (b < e && bosluk(s[b])) b++
        while (e > b && bosluk(s[e - 1])) e--
        return s.substring(b, e)
    }

    private fun bosluk(c: Char): Boolean = Character.isWhitespace(c) || Character.isSpaceChar(c) || c == '' ||
        c == '' || c == '' || c == '' || c == ''

    /** Kullanıcının verdiği adı PC'nin kabul edeceği biçime getirir (T'ye bu biçimiyle girer). */
    fun cihazAdiTemizle(ad: String): String {
        val sb = StringBuilder()
        var n = 0
        kirp(ad).codePoints().forEach { cp ->
            if (n < CIHAZ_ADI_EN_UZUN && yazdirilabilir(cp)) { sb.appendCodePoint(cp); n++ }
        }
        val s = kirp(sb.toString())
        return if (cihazAdiGecerli(s)) s else "Telefon"
    }

    // ------------------------------------------------------------ P-384 ECDH
    val p384Parametreleri: ECParameterSpec by lazy {
        AlgorithmParameters.getInstance("EC").run {
            init(ECGenParameterSpec("secp384r1"))
            getParameterSpec(ECParameterSpec::class.java)
        }
    }

    /** SEC1 sıkıştırılmamış nokta (97 bayt): ilk bayt 04, 0 <= x, y < p, y² ≡ x³ − 3x + b (mod p). */
    fun ecNoktaDogru(acik: ByteArray?): Boolean {
        if (acik == null || acik.size != EC_ACIK_BAYT || acik[0] != 4.toByte()) return false
        val x = isaretsiz(acik.copyOfRange(1, 1 + EC_BAYT))
        val y = isaretsiz(acik.copyOfRange(1 + EC_BAYT, EC_ACIK_BAYT))
        if (x >= P384_P || y >= P384_P) return false
        val sol = y.multiply(y).mod(P384_P)
        val sag = x.multiply(x).multiply(x).subtract(UC.multiply(x)).add(P384_B).mod(P384_P)
        return sol == sag
    }

    /** 194 karakter küçük hex (04||X||Y) -> 97 bayt (eğri denetimli) | null. */
    fun ecCoz(metin: Any?): ByteArray? {
        if (metin !is String || metin.length != 2 * EC_ACIK_BAYT || !metin.startsWith("04")) return null
        val b = hexCoz(metin) ?: return null
        return if (ecNoktaDogru(b)) b else null
    }

    fun ecCiftUret(rastgele: SecureRandom): KeyPair =
        KeyPairGenerator.getInstance("EC").run {
            initialize(ECGenParameterSpec("secp384r1"), rastgele)
            generateKeyPair()
        }

    fun ecAcikKodla(acik: ECPublicKey): ByteArray =
        byteArrayOf(4) + sabitUzunluk(acik.w.affineX, EC_BAYT) + sabitUzunluk(acik.w.affineY, EC_BAYT)

    /** YALNIZ test vektörleri: sabit gizli d'den özel anahtar. */
    fun ecOzelden(d: ByteArray): PrivateKey =
        KeyFactory.getInstance("EC").generatePrivate(ECPrivateKeySpec(isaretsiz(d), p384Parametreleri))

    /** Ortak sır (x koordinatı), 48 bayt big-endian. Nokta, JCA'ya verilmeden ÖNCE denetlenir (geçersizse null). */
    fun ecOrtak(ozel: PrivateKey, karsiAcik: ByteArray): ByteArray? {
        if (!ecNoktaDogru(karsiAcik)) return null
        val x = isaretsiz(karsiAcik.copyOfRange(1, 1 + EC_BAYT))
        val y = isaretsiz(karsiAcik.copyOfRange(1 + EC_BAYT, EC_ACIK_BAYT))
        val acik = KeyFactory.getInstance("EC").generatePublic(ECPublicKeySpec(ECPoint(x, y), p384Parametreleri))
        val ka = KeyAgreement.getInstance("ECDH")
        ka.init(ozel)
        ka.doPhase(acik, true)
        val sir = ka.generateSecret()
        return if (sir.size == EC_BAYT) sir else sabitUzunluk(isaretsiz(sir), EC_BAYT)
    }

    // ------------------------------------------------------------ MODP-3072
    fun dhDogru(a: BigInteger?): Boolean =
        a != null && a >= IKI && a <= DH_UST && a.modPow(DH_Q, DH_P) == BigInteger.ONE

    /** 768 karakter küçük hex -> grup elemanı (2 <= A <= p-2, A^q = 1) | null. */
    fun dhCoz(metin: Any?): BigInteger? {
        if (metin !is String || metin.length != 2 * DH_BAYT) return null
        val b = hexCoz(metin) ?: return null
        val a = isaretsiz(b)
        return if (dhDogru(a)) a else null
    }

    fun dhHex(a: BigInteger): String = hex(sabitUzunluk(a, DH_BAYT))

    /** (gizli üs [2, p-2], açık değer g^x mod p). */
    fun dhCift(rastgele: SecureRandom): Pair<BigInteger, BigInteger> {
        val aralik = DH_P.subtract(UC)                                    // p - 3 farklı değer: [0, p-4] + 2
        var x: BigInteger
        do {
            x = BigInteger(DH_P.bitLength() + 64, rastgele).mod(aralik).add(IKI)
        } while (x < IKI || x > DH_UST)
        return x to DH_G.modPow(x, DH_P)
    }

    /** Ortak sır, 384 bayt big-endian. [karsi] geçersizse null. */
    fun dhOrtak(gizli: BigInteger, karsi: BigInteger): ByteArray? {
        if (!dhDogru(karsi)) return null
        return sabitUzunluk(karsi.modPow(gizli, DH_P), DH_BAYT)
    }

    // ------------------------------------------------------------ eşleşme türetimi
    /** T = SHA-384("opus-v2-eslestir" || takım || lp(cihaz_adi) || A_ec || A_dh || B_ec || B_dh). */
    fun eslestirmeOzeti(cihazAdi: String, aEc: ByteArray, aDh: BigInteger, bEc: ByteArray, bDh: BigInteger): ByteArray =
        sha384(T_ONEKI, TAKIM.toByteArray(Charsets.US_ASCII), lp(cihazAdi), aEc, sabitUzunluk(aDh, DH_BAYT), bEc,
            sabitUzunluk(bDh, DH_BAYT))

    /**
     * Eşleştirmenin ilk adımında gönderilen taahhüt: C = SHA-384("opus-v2-taahhut" || takım || lp(cihaz_adi) || A_ec ||
     * A_dh(384) || r(32)). A_ec/A_dh/r ancak PC'nin B'si alındıktan SONRA açılır: aradaki kimse 6 haneyi öğütemez.
     * PC karşılığı: kimlik.taahhut (ortak vektör: kripto_v2.json "taahhut_eslestirme").
     */
    fun taahhut(cihazAdi: String, aEc: ByteArray, aDh: BigInteger, r: ByteArray): ByteArray {
        require(r.size == TAAHHUT_SIR_BAYT) { "taahhüt sırrı 32 bayt" }
        return sha384(TAAHHUT_ONEKI, TAKIM.toByteArray(Charsets.US_ASCII), lp(cihazAdi), aEc, sabitUzunluk(aDh, DH_BAYT), r)
    }

    class Turetim(val kok: ByteArray, val dogrulamaKodu: String)

    /** -> K_kok (48 bayt) ve 6 haneli doğrulama kodu ("012345"). */
    fun anahtarTuret(kodAnahtari: ByteArray, ssEc: ByteArray, ssDh: ByteArray, ozet: ByteArray): Turetim {
        require(ssEc.size == EC_BAYT && ssDh.size == DH_BAYT) { "ortak sır uzunluğu" }
        val ikm = ssEc + ssDh
        val prk = hkdfExtract(kodAnahtari, ikm)
        ikm.fill(0)
        val kok = hkdfExpand(prk, BILGI_KOK + ozet, ANAHTAR_BAYT)
        val s = hkdfExpand(prk, BILGI_SAS + ozet, 4)
        prk.fill(0)
        val sayi = ((s[0].toLong() and 0xff) shl 24) or ((s[1].toLong() and 0xff) shl 16) or
            ((s[2].toLong() and 0xff) shl 8) or (s[3].toLong() and 0xff)
        return Turetim(kok, String.format(java.util.Locale.ROOT, "%06d", sayi % 1_000_000L))
    }

    /** "123456" -> "123 456". */
    fun kodGoster(sas: String): String = sas.substring(0, 3) + " " + sas.substring(3)

    // ------------------------------------------------------------ içerik mührü (AES-256-GCM)
    /** K_t2p (telefon -> PC) ve K_p2t (PC -> telefon), 32'şer bayt. */
    fun yonAnahtarlari(kok: ByteArray): Pair<ByteArray, ByteArray> =
        hkdfExpand(kok, BILGI_T2P, 32) to hkdfExpand(kok, BILGI_P2T, 32)

    fun istekAad(metot: String, yol: String, zaman: String, nonce: String): ByteArray =
        listOf(AAD_ONEKI, TAKIM, "istek", metot, yol, zaman, nonce).fold(ByteArray(0)) { a, x -> a + lp(x) }

    /** [adres] ("ip:port"): istek X-Opus-Adres ile gittiyse PC'nin dinlediği adres son alan olarak eklenir. */
    fun cevapAad(metot: String, yol: String, durum: Int, zaman: String, istekNonce: String, adres: String? = null): ByteArray =
        (listOf(AAD_ONEKI, TAKIM, "cevap", metot, yol, durum.toString(), zaman, istekNonce) + listOfNotNull(adres))
            .fold(ByteArray(0)) { a, x -> a + lp(x) }

    /** şifreli || etiket(16). */
    fun gcmSifrele(anahtar: ByteArray, nonce: ByteArray, duz: ByteArray, aad: ByteArray): ByteArray {
        require(anahtar.size == 32 && nonce.size == GCM_NONCE) { "gcm parametre" }
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, SecretKeySpec(anahtar, "AES"), GCMParameterSpec(GCM_ETIKET * 8, nonce))
        if (aad.isNotEmpty()) c.updateAAD(aad)
        return c.doFinal(duz)
    }

    /** Düz metin | null (etiket tutmadı / kısa). */
    fun gcmCoz(anahtar: ByteArray, nonce: ByteArray, sifreliEtiket: ByteArray, aad: ByteArray): ByteArray? {
        if (anahtar.size != 32 || nonce.size != GCM_NONCE || sifreliEtiket.size < GCM_ETIKET) return null
        return try {
            val c = Cipher.getInstance("AES/GCM/NoPadding")
            c.init(Cipher.DECRYPT_MODE, SecretKeySpec(anahtar, "AES"), GCMParameterSpec(GCM_ETIKET * 8, nonce))
            if (aad.isNotEmpty()) c.updateAAD(aad)
            c.doFinal(sifreliEtiket)
        } catch (e: javax.crypto.AEADBadTagException) {
            null
        } catch (e: java.security.GeneralSecurityException) {
            null
        }
    }

    /** nonce(12, HER mesajda rastgele) || şifreli || etiket(16). [nonce] yalnız test vektörleri için verilir. */
    fun muhurle(anahtar: ByteArray, duz: ByteArray, aad: ByteArray, rastgele: SecureRandom, nonce: ByteArray? = null): ByteArray {
        val n = nonce ?: ByteArray(GCM_NONCE).also { rastgele.nextBytes(it) }
        return n + gcmSifrele(anahtar, n, duz, aad)
    }

    fun muhurAc(anahtar: ByteArray, muhur: ByteArray?, aad: ByteArray): ByteArray? {
        if (muhur == null || muhur.size < MUHUR_EN_KISA) return null
        return gcmCoz(anahtar, muhur.copyOfRange(0, GCM_NONCE), muhur.copyOfRange(GCM_NONCE, muhur.size), aad)
    }

    /** hex(HMAC-SHA384(kod_anahtari, aad || lp(SHA-384(gövde)))) — yalnız /v2/eslestir isteği ve cevabı. */
    fun eslestirmeImzasi(kodAnahtari: ByteArray, aad: ByteArray, govde: ByteArray): String =
        hex(hmacSha384(kodAnahtari, aad, lp(sha384(govde))))
}
