package com.opus.sayac.ag

import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.PcAdresi
import kotlinx.coroutines.CancellationException
import java.math.BigInteger
import java.security.KeyPair
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.interfaces.ECPublicKey

/**
 * Eşleştirmenin kodla imzalı iki isteği (docs/sozlesme-esitleme.md §3): 1) taahhüt C gönderilir, PC'nin B_ec /
 * B_dh'si alınır ve SABİTLENİR; 2) A_ec, A_dh ve r açılır. Sonra T, K_kok ve 6 haneli kod türetilir. Onay yoklaması ve
 * anahtarın kasaya yazılması [WifiEsitleme.eslestir]'in işidir.
 *
 * Neden iki adım: telefon A'yı, B kendisine sabitlenmeden göstermez. Kodu bilen aradaki kişi telefona vereceği B'yi
 * telefonun A'sını görmeden seçmek zorundadır; A açıldıktan sonra B'yi değiştiremez (farklı B gelirse eşleştirme
 * bırakılır). 6 haneyi tutturma olasılığı 10^-6, PC'de tek deneme.
 *
 * Taslak: bu kod + PC + cihaz adı için geçici anahtarlar, r ve sabitlenen B yalnız bellekte, en çok [TASLAK_SURESI_MS].
 * Cevabı kaybolan istek (PC işledi, telefona ulaşmadı) AYNI gövdeyle yeniden gider; PC aynı cihazı tanır, aynı cevabı
 * yeniden imzalar. Kullanıcı aynı kodla yeniden denerse de aynı taslak kullanılır.
 */
internal class Eslestirici(
    private val tasima: MuhurluTasima,
    private val saatMs: () -> Long,
    private val rastgele: SecureRandom,
    private val bekle: suspend (Long) -> Unit,
    private val saatFarkiBildir: (Long?) -> Unit,
) {
    sealed interface Sonuc {
        class Tamam(val turetim: KriptoV2.Turetim) : Sonuc
        class Hata(val neden: EslestirmeHatasi) : Sonuc
    }

    private class Taslak(
        val kodOzeti: ByteArray, val adres: PcAdresi, val cihazAdi: String, val ec: KeyPair, val x: BigInteger,
        val aDh: BigInteger, val aEc: ByteArray, val r: ByteArray, val c: ByteArray, val zamanMs: Long,
    ) {
        /** PC'nin ilk doğrulanan 1. adım cevabındaki (B_ec, B_dh); sonra değişemez. */
        var b: Pair<ByteArray, BigInteger>? = null
    }

    private val kilit = Any()
    private var taslak: Taslak? = null                                       // kilit altında

    private fun simdiSn(): Long = Math.floorDiv(saatMs(), 1000L)

    fun birak() = synchronized(kilit) { taslak = null }

    private fun taslakAl(adres: PcAdresi, kodAnahtari: ByteArray, cihazAdi: String): Taslak {
        val ozet = MessageDigest.getInstance("SHA-256").digest(kodAnahtari)
        val simdi = saatMs()
        synchronized(kilit) {
            taslak?.let { t ->
                if (t.kodOzeti.contentEquals(ozet) && t.adres == adres && t.cihazAdi == cihazAdi &&
                    simdi - t.zamanMs in 0 until TASLAK_SURESI_MS) return t
            }
        }
        val ec = KriptoV2.ecCiftUret(rastgele)                                 // geçici, bu eşleşmeye özel
        val (x, aDh) = KriptoV2.dhCift(rastgele)
        val aEc = KriptoV2.ecAcikKodla(ec.public as ECPublicKey)
        val r = ByteArray(KriptoV2.TAAHHUT_SIR_BAYT).also { rastgele.nextBytes(it) }
        val t = Taslak(ozet, adres, cihazAdi, ec, x, aDh, aEc, r, KriptoV2.taahhut(cihazAdi, aEc, aDh, r), simdi)
        synchronized(kilit) { taslak = t }
        return t
    }

    /** İki adım + türetim. Hata nedenleri kullanıcıya gösterilir ([EslestirmeHatasi]). */
    suspend fun istek(adres: PcAdresi, kodAnahtari: ByteArray, cihazAdi: String): Sonuc {
        val t = taslakAl(adres, kodAnahtari, cihazAdi)
        // 1. adım: her denemede gider (PC aynı C'ye aynı B'yi verir; kaybolan cevap da böyle telafi edilir).
        val c1 = when (val r = adim(adres, kodAnahtari, Protokol.taahhutGovdesi(cihazAdi, t.c), ilk = true)) {
            is Adim.Hata -> return Sonuc.Hata(r.neden)
            is Adim.Tamam -> r.nesne
        }
        val surum = c1["surum"]
        if (surum !is Long || surum != KriptoV2.SURUM.toLong() || c1["takim"] != KriptoV2.TAKIM) {
            return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        }
        val bEc = KriptoV2.ecCoz(c1["B_ec"])                                  // nokta denetimi
        val bDh = KriptoV2.dhCoz(c1["B_dh"])                                  // aralık + alt grup denetimi
        if (bEc == null || bDh == null) return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        val sabit = synchronized(kilit) {
            val b = t.b
            if (b == null) { t.b = bEc to bDh; true } else b.first.contentEquals(bEc) && b.second == bDh
        }
        if (!sabit) {
            // A açıldıktan sonra başka B: aradaki biri 6 haneyi öğütmeye çalışıyor olabilir. Bu taslak bir daha kullanılmaz.
            birak()
            return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        }
        // 2. adım: A_ec, A_dh, r açılır (B artık sabit).
        val c2 = when (val r = adim(adres, kodAnahtari, Protokol.acmaGovdesi(cihazAdi, t.aEc, t.aDh, t.r), ilk = false)) {
            is Adim.Hata -> return Sonuc.Hata(r.neden)
            is Adim.Tamam -> r.nesne
        }
        if (c2["tamam"] != true) return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        val ssEc = KriptoV2.ecOrtak(t.ec.private, bEc) ?: return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        val ssDh = KriptoV2.dhOrtak(t.x, bDh) ?: return Sonuc.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        val ozet = KriptoV2.eslestirmeOzeti(cihazAdi, t.aEc, t.aDh, bEc, bDh)
        return try {
            Sonuc.Tamam(KriptoV2.anahtarTuret(kodAnahtari, ssEc, ssDh, ozet))
        } finally {
            ssEc.fill(0)
            ssDh.fill(0)
        }
    }

    private sealed interface Adim {
        class Tamam(val nesne: Map<*, *>) : Adim
        class Hata(val neden: EslestirmeHatasi) : Adim
    }

    /**
     * Tek imzalı POST /v2/eslestir. Ağ hatasında ya da tek bir şifresiz "saat" cevabında aynı gövde (yeni zaman, nonce,
     * imza) BİR kez daha gider. [ilk]: 1. adım (eski PC'nin "gecersiz_eslestirme"si sürüm uyumsuzluğudur).
     */
    private suspend fun adim(adres: PcAdresi, kodAnahtari: ByteArray, govde: ByteArray, ilk: Boolean): Adim {
        var istek = Protokol.eslestirmeIstegi(kodAnahtari, govde, simdiSn(), Protokol.nonceUret(rastgele))
        var ham: HamCevap? = null
        var saat: Long? = null
        for (deneme in 0 until 2) {
            if (deneme > 0) {
                bekle(WifiEsitleme.TEKRAR_BEKLEME_MS)
                istek = Protokol.eslestirmeIstegi(kodAnahtari, govde, simdiSn(), Protokol.nonceUret(rastgele))
            }
            ham = try {
                tasima.gonder(adres, "POST", Protokol.YOL_ESLESTIR, istek, WifiEsitleme.ESLESTIRME_ZAMAN_ASIMI_MS)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                null
            }
            // Saat farkı (PC kodu doğruladı ama telefonun saati ±60 sn dışında): şifresiz, tek başına sonuç sayılmaz.
            saat = ham?.let { SaatFarki.coz(it.durum, it.govde, simdiSn()) }
            if (ham != null && saat == null) break
        }
        if (saat != null) {
            saatFarkiBildir(saat)
            return Adim.Hata(EslestirmeHatasi.SAAT_FARKI)
        }
        // Ulaşılamadı: taslak kalır (kullanıcı aynı kodla yeniden denerse aynı anahtarlar gider).
        val h = ham ?: return Adim.Hata(EslestirmeHatasi.ULASILAMIYOR)
        if (h.govde.isEmpty() && h.durum in MuhurluTasima.SIFRESIZ_DURUMLAR) {
            // 401: kod yanlış / süresi doldu / PC eşleştirme kipinde değil. 429: çok hatalı deneme (IP kilitli).
            birak()
            return Adim.Hata(if (h.durum == 401) EslestirmeHatasi.KOD_GECERSIZ else EslestirmeHatasi.REDDEDILDI)
        }
        if (!Protokol.eslestirmeCevabiDogru(kodAnahtari, h.durum, istek.nonce, h.basliklar, h.govde, simdiSn())) {
            return Adim.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        }
        val c = try { Json.oku(String(h.govde, Charsets.UTF_8)) as? Map<*, *> } catch (e: Exception) { null }
            ?: return Adim.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        if (h.durum == 200) return Adim.Tamam(c)
        birak()                                                               // PC'nin imzalı reddi: bu kodla aday kalmadı
        return Adim.Hata(
            when (c["hata"]) {
                "iptal" -> EslestirmeHatasi.IPTAL
                "zaten_esli" -> EslestirmeHatasi.ZATEN_ESLI
                "sira" -> EslestirmeHatasi.IPTAL                              // PC taahhüdü unuttu (kod bitti / yeniden açıldı)
                "gecersiz_eslestirme" -> if (ilk) EslestirmeHatasi.SURUM_UYUMSUZ else EslestirmeHatasi.REDDEDILDI
                else -> EslestirmeHatasi.REDDEDILDI
            },
        )
    }

    companion object {
        /** Eşleştirme taslağının (aynı kodla yeniden gönderilecek geçici anahtarlar) ömrü: PC kodunun ömrü. */
        const val TASLAK_SURESI_MS = 300_000L
    }
}

/**
 * Onay yoklamasındaki hata kararları (saf). Şifresiz (doğrulanamayan) 400/401/413, büyük gövde ve şifresiz "saat" 401'ini
 * ağdaki herkes gönderebilir: tek başına akışı bitirmez; art arda [esik] kez gelirse biter (son gelen saat teşhisiyse
 * SAAT_FARKI, değilse REDDEDILDI). Mühürlü (doğrulanmış) GECERSIZ red PC'nin kendi cevabıdır: hemen REDDEDILDI.
 * Ulaşılamama, meşgul (429 dahil), 403 onay bekliyor ve doğrulanamayan mühür sayacı sıfırlar, yoklama sürer.
 */
internal class SifresizRedSayaci(private val esik: Int) {
    private var ardisik = 0

    /** null: yoklamaya devam; değilse akış bu hatayla biter. */
    fun isle(h: com.opus.sayac.veri.AgSonucu.Hata): EslestirmeHatasi? {
        val saat = SaatFarki.ayrintidan(h.ayrinti) != null
        val sifresiz = saat || h.ayrinti?.startsWith(MuhurluTasima.SIFRESIZ) == true
        if (sifresiz && h.tur != com.opus.sayac.veri.AgHatasi.MESGUL) {
            if (++ardisik >= esik) return if (saat) EslestirmeHatasi.SAAT_FARKI else EslestirmeHatasi.REDDEDILDI
            return null
        }
        ardisik = 0
        return if (h.tur == com.opus.sayac.veri.AgHatasi.GECERSIZ) EslestirmeHatasi.REDDEDILDI else null
    }
}
