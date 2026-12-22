package com.opus.sayac.engel

import java.net.IDN
import java.util.Locale

/*
 * Alan adı kuralları ve engel eşlemesi (Android'siz, birim testli). PC aynası: eklentiler/site_engeli/alanlar.py
 * (KORUMALI_SONEKLER, PAYLASILAN_ALTYAPI, IZINLI_ALT_ALANLAR birebir) ve dns_sunucu.alanda_mi (alt alanlar dahil).
 * PC listeyi zaten doğrular; burada yeniden süzmek telefonda elle eklenen bir alanın (ör. google.com) telefonu
 * bozmasına karşı güvenlik ağıdır.
 */
internal object AlanKurallari {
    private val ETIKET = Regex("^(?!-)[a-z0-9-]{1,63}(?<!-)$")
    private val TLD = Regex("^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")
    private val SEMA = Regex("^[a-zA-Z][a-zA-Z0-9+.-]*://")
    private val IP_GIBI = Regex("^[0-9.]+$")

    val KORUMALI_SONEKLER = listOf(
        "localhost", "local",
        "microsoft.com", "windows.com", "windows.net", "windowsupdate.com", "msftncsi.com", "msftconnecttest.com",
        "live.com", "microsoftonline.com", "office.com", "office.net", "azure.com", "msecnd.net", "azureedge.net",
        "azurefd.net", "msedge.net", "msauth.net", "msftauth.net", "msocsp.com", "trafficmanager.net", "s-microsoft.com",
        "aka.ms",
        "digicert.com", "verisign.com", "letsencrypt.org", "lencr.org", "globalsign.com", "sectigo.com", "usertrust.com",
        "comodoca.com", "pki.goog", "entrust.net", "identrust.com", "amazontrust.com", "ssl.com", "certum.pl",
        "accounts.google.com", "mozilla.org", "mozilla.net", "mozilla.com",
        "avast.com", "avg.com", "kaspersky.com", "kaspersky-labs.com", "eset.com", "bitdefender.com", "bitdefender.net",
        "norton.com", "symantec.com", "mcafee.com", "malwarebytes.com", "sophos.com", "trendmicro.com",
        "avcdn.net", "e5.sk", "sophosupd.com", "sophosxl.net", "mwbsys.com", "avira.com", "f-secure.com", "drweb.com",
        "webroot.com", "godaddy.com", "starfieldtech.com", "symcd.com", "symcb.com", "kamusm.gov.tr",
        "brave.com", "opera.com", "pool.ntp.org",
    )
    val PAYLASILAN_ALTYAPI = listOf(
        "google.com", "googleapis.com", "gstatic.com", "googlevideo.com", "googleusercontent.com", "ggpht.com",
        "gvt1.com", "gvt2.com",
        "fbcdn.net", "facebook.net", "whatsapp.com", "whatsapp.net",
        "akamaihd.net", "akamaized.net", "akamai.net", "akamaiedge.net", "cloudflare.com", "cloudflare.net",
        "cloudfront.net", "amazonaws.com", "fastly.net", "fastlylb.net", "edgekey.net", "edgesuite.net", "jsdelivr.net",
        "apple.com", "icloud.com", "github.com", "githubusercontent.com",
        "bytedance.com", "byteoversea.com", "ibytedtos.com",
    )
    val IZINLI_ALT_ALANLAR = setOf("youtubei.googleapis.com", "youtube.googleapis.com", "yt3.ggpht.com")

    /**
     * Engel sürerken telefonun DNS'ini atlatan yollar: tarayıcıların kendi şifreli DNS (DoH) sunucuları ve tarayıcı
     * içi VPN'ler. Yalnız engelli alan varken kapatılır (Chrome/Firefox "otomatik" kipte sistem DNS'ine döner).
     * use-application-dns.net: Firefox'un "bu ağda DoH kullanma" işaret alanı; cevap alamazsa DoH'u kendisi kapatır.
     */
    val DNS_KACIS_SONEKLERI = listOf(
        "cloudflare-dns.com", "dns.google", "dns.quad9.net", "doh.opendns.com", "nextdns.io", "adguard-dns.com",
        "doh.cleanbrowsing.org", "dns.mullvad.net", "doh.mullvad.net", "controld.com", "sec-tunnel.com",
        "use-application-dns.net",
    )

    private fun sonekMi(alan: String, sonek: String) = alan == sonek || alan.endsWith(".$sonek")
    fun korumaliMi(alan: String) = KORUMALI_SONEKLER.any { sonekMi(alan, it) }
    fun paylasilanMi(alan: String) = alan !in IZINLI_ALT_ALANLAR && PAYLASILAN_ALTYAPI.any { sonekMi(alan, it) }
    const val FIREFOX_ISARET_ALANI = "use-application-dns.net"
    fun firefoxIsaretiMi(alan: String): Boolean = alan.trimEnd('.').lowercase(Locale.ROOT) == FIREFOX_ISARET_ALANI
    fun dnsKacisiMi(alan: String): Boolean {
        val a = alan.trimEnd('.').lowercase(Locale.ROOT)
        return DNS_KACIS_SONEKLERI.any { sonekMi(a, it) }
    }

    /** Yapıştırılan adresten küçük harfli ana makine adı (şema, yol, port, sondaki nokta atılır); bozuksa null. */
    fun normalize(metin: String): String? {
        var m = metin.trim()
        if (m.isEmpty() || m.length > 300 || m.any { it.isWhitespace() }) return null
        m = m.replace(SEMA, "")
        m = m.split('/', '?', '#', limit = 2)[0]
        if ('@' in m || '*' in m || '\\' in m || m.startsWith("[")) return null
        if (m.count { it == ':' } == 1) {
            val (ad, port) = m.split(':')
            if (port.isEmpty() || !port.all { it.isDigit() }) return null
            m = ad
        }
        m = m.replace("İ", "i").trimEnd('.').lowercase(Locale.ROOT)
        if (m.isEmpty()) return null
        if (!m.all { it.code < 128 }) {
            m = try { IDN.toASCII(m, IDN.ALLOW_UNASSIGNED).lowercase(Locale.ROOT) } catch (_: IllegalArgumentException) { return null }
        }
        return m
    }

    /** Engellenebilir, normal biçimli alan; değilse null (geçersiz, IP, korumalı ya da paylaşılan altyapı). */
    fun engellenebilir(metin: String): String? {
        val ad = normalize(metin) ?: return null
        if (IP_GIBI.matches(ad) || ':' in ad || ad.length > 253) return null
        val etiketler = ad.split('.')
        if (etiketler.size < 2 || !etiketler.all { ETIKET.matches(it) } || !TLD.matches(etiketler.last())) return null
        if (korumaliMi(ad) || paylasilanMi(ad)) return null
        return ad
    }
}

/** Engelli alan kümesi: bir ad kümedeki bir alan ya da onun alt alanıysa engellidir. Değişmez; iş parçacığı güvenli. */
class AlanKumesi private constructor(private val kume: Set<String>) {
    val boyut: Int get() = kume.size
    val alanlar: Set<String> get() = kume

    fun engelliMi(sorgu: String): Boolean {
        if (kume.isEmpty()) return false
        var a = sorgu.trimEnd('.').lowercase(Locale.ROOT)
        val ilk = a
        while (a.isNotEmpty()) {
            if (a in kume) return !AlanKurallari.korumaliMi(ilk)
            val i = a.indexOf('.')
            if (i < 0) return false
            a = a.substring(i + 1)
        }
        return false
    }

    /** Engelli alan VAR iken DNS'i atlatan şifreli DNS / tarayıcı VPN adları da engellenir; küme boşsa hiçbiri. */
    fun engelliYaDaKacisMi(sorgu: String): Boolean =
        kume.isNotEmpty() && (engelliMi(sorgu) || AlanKurallari.dnsKacisiMi(sorgu))

    companion object {
        /** Telefonda tutulacak en çok alan (eşleme sonek ile; genişletme yok). */
        const val EN_FAZLA = 5000
        val BOS = AlanKumesi(emptySet())

        fun kur(alanlar: Iterable<String>): AlanKumesi {
            val k = LinkedHashSet<String>()
            for (a in alanlar) {
                if (k.size >= EN_FAZLA) break
                AlanKurallari.engellenebilir(a)?.let { k.add(it) }
            }
            return if (k.isEmpty()) BOS else AlanKumesi(k)
        }
    }
}

/** Bir DNS sorgusunun kararı: [engelle] engel cevabı verilir; [yenile] anlığın süresi doldu, karar yenilenmeli. */
internal data class SorguKarari(val engelle: Boolean, val yenile: Boolean)

/**
 * Tünelin o anki engel bilgisi: [gecerlilikSonuMs] (SystemClock.elapsedRealtime; kullanıcı saatinden bağımsız)
 * geçince karar yeniden verilmelidir.
 */
internal class EngelAnligi(val kume: AlanKumesi, val gecerlilikSonuMs: Long) {
    /**
     * [ad] sorgusunun kararı, [simdiMs] açılıştan geçen süre. Bulgu 14: süre dolmuşsa da ESKİ kümeyle karar verilir
     * ("şüphede engelle") ve yenileme istenir; eskiden süre dolduğu an sorgu süzülmeden iletiliyordu (ana iş parçacığı
     * kararı yenileyene dek engelli alanlar da çözülebiliyordu).
     */
    fun karar(ad: String, simdiMs: Long): SorguKarari = SorguKarari(kume.engelliYaDaKacisMi(ad), simdiMs >= gecerlilikSonuMs)

    companion object { val KAPALI = EngelAnligi(AlanKumesi.BOS, Long.MAX_VALUE) }
}
