package com.opus.sayac.engel

/*
 * Tur 2, B5: DNS-yalnız VPN'in kör noktası. Tünele eskiden YALNIZ sanal DNS adresi giriyordu; DNS sunucusunu kendisi
 * seçen uygulama (8.8.8.8:53'e doğrudan sorgu, IP adresiyle DoH 443 / DoT 853, bazı uygulamaların HTTPDNS'i) tüneli hiç
 * görmüyordu. Artık engel etkinken bilinen genel çözücülerin IPv4 adresleri de tünele yönlendirilir:
 *  - Onlara giden UDP 53 sorgusu tünelde süzülür (sanal DNS'e gelmiş gibi) ve cevaplanır: uygulama çalışır, engel geçer.
 *  - Onlara açılan her TCP bağlantısı (53, 443 DoH, 853 DoT) anında RST ile reddedilir: istemci zaman aşımı beklemeden
 *    sistem DNS'ine (yani bu tünele) döner.
 *  - Başka her şey (ör. UDP 443/853: DoH3/DoQ) düşürülür.
 * Ad ile DoH (dns.google, cloudflare-dns.com...) zaten engelliyken çözülmez (AlanKurallari.DNS_KACIS_SONEKLERI).
 *
 * Tur 3, B9: aynı çözücülerin IPv6 adresleri de ([ROTALAR6]) tünele yönlendirilir (VPN'e ULA bir IPv6 adresi verilir);
 * kurallar aynı (UDP 53 süzülür, TCP RST, gerisi düşer). Eskiden IPv6 bağlantılı ağda 2001:4860:4860::8888 gibi
 * adreslere doğrudan DoH/DoT/53 engeli aşıyordu.
 *
 * Kalan sınırlar (bilerek): listede olmayan çözücüler; kendi sunucusuna gömülü adresle HTTPDNS yapan uygulamalar;
 * tarayıcı içindeki sayfalar (Shorts sayfası) erişilebilirlik kurallarının kapsamı dışındadır. Saf: birim testli.
 */
object GenelCozuculer {
    /** (ağ adresi, önek uzunluğu). Hepsi ağ sınırına hizalı ([rotaGecerliMi]; geçersizi VpnService reddederdi). */
    val ROTALAR: List<Pair<String, Int>> = listOf(
        // Google
        "8.8.8.8" to 32, "8.8.4.4" to 32,
        // Cloudflare (1.1.1.1, aile/güvenlik)
        "1.1.1.1" to 32, "1.0.0.1" to 32, "1.1.1.2" to 32, "1.0.0.2" to 32, "1.1.1.3" to 32, "1.0.0.3" to 32,
        // Quad9
        "9.9.9.9" to 32, "149.112.112.112" to 32, "9.9.9.10" to 32, "149.112.112.10" to 32, "9.9.9.11" to 32,
        "149.112.112.11" to 32,
        // OpenDNS
        "208.67.222.222" to 32, "208.67.220.220" to 32, "208.67.222.123" to 32, "208.67.220.123" to 32,
        // AdGuard
        "94.140.14.14" to 32, "94.140.15.15" to 32, "94.140.14.15" to 32, "94.140.15.16" to 32,
        "94.140.14.140" to 32, "94.140.14.141" to 32,
        // NextDNS (anycast), Control D, Mullvad, CleanBrowsing
        "45.90.28.0" to 24, "45.90.30.0" to 24, "76.76.2.0" to 24, "76.76.10.0" to 24, "194.242.2.0" to 28,
        "185.228.168.0" to 24, "185.228.169.0" to 24,
        // Yandex, Comodo, Level3, Verisign, DNS.WATCH
        "77.88.8.8" to 32, "77.88.8.1" to 32, "77.88.8.88" to 32, "77.88.8.2" to 32,
        "8.26.56.26" to 32, "8.20.247.20" to 32, "4.2.2.0" to 29, "64.6.64.6" to 32, "64.6.65.6" to 32,
        "84.200.69.80" to 32, "84.200.70.40" to 32,
        // HTTPDNS/DoH sağlayan büyük çözücüler (Alibaba, Tencent DNSPod, 114DNS, Baidu)
        "223.5.5.5" to 32, "223.6.6.6" to 32, "119.29.29.29" to 32, "119.28.28.28" to 32,
        "114.114.114.114" to 32, "114.114.115.115" to 32, "180.76.76.76" to 32,
    )

    /** (IPv6 ağ adresi, önek uzunluğu): [ROTALAR]'daki sağlayıcıların IPv6 çözücüleri ([rota6GecerliMi]). */
    val ROTALAR6: List<Pair<String, Int>> = listOf(
        // Google
        "2001:4860:4860::8888" to 128, "2001:4860:4860::8844" to 128,
        // Cloudflare (1.1.1.1, aile/güvenlik)
        "2606:4700:4700::1111" to 128, "2606:4700:4700::1001" to 128, "2606:4700:4700::1112" to 128,
        "2606:4700:4700::1002" to 128, "2606:4700:4700::1113" to 128, "2606:4700:4700::1003" to 128,
        // Quad9
        "2620:fe::fe" to 128, "2620:fe::9" to 128, "2620:fe::10" to 128, "2620:fe::fe:10" to 128, "2620:fe::11" to 128,
        "2620:fe::fe:11" to 128,
        // OpenDNS
        "2620:119:35::35" to 128, "2620:119:53::53" to 128, "2620:0:ccc::2" to 128, "2620:0:ccd::2" to 128,
        // AdGuard
        "2a10:50c0::ad1:ff" to 128, "2a10:50c0::ad2:ff" to 128, "2a10:50c0::bad1:ff" to 128, "2a10:50c0::bad2:ff" to 128,
        "2a10:50c0::1:ff" to 128, "2a10:50c0::2:ff" to 128,
        // NextDNS (anycast önekleri), Control D, Mullvad, CleanBrowsing
        "2a07:a8c0::" to 32, "2a07:a8c1::" to 32, "2606:1a40::" to 48, "2606:1a40:1::" to 48, "2a07:e340::" to 120,
        "2a0d:2a00:1::" to 64, "2a0d:2a00:2::" to 64,
        // Yandex, Verisign, DNS.WATCH
        "2a02:6b8::feed:ff" to 128, "2a02:6b8:0:1::feed:ff" to 128, "2a02:6b8::feed:bad" to 128,
        "2a02:6b8:0:1::feed:bad" to 128, "2620:74:1b::1:1" to 128, "2620:74:1c::2:2" to 128,
        "2001:1608:10:25::1c04:b12f" to 128, "2001:1608:10:25::9249:d69b" to 128,
        // HTTPDNS/DoH sağlayan büyük çözücüler (Alibaba, Tencent DNSPod, Baidu)
        "2400:3200::1" to 128, "2400:3200:baba::1" to 128, "2402:4e00::" to 128, "2400:da00::6666" to 128,
    )

    /**
     * IPv6 adres (":: kısaltmalı, küçük/büyük harf; gömülü IPv4 yok) + önek: önek 16..128, önekten sonraki bitler sıfır.
     * Çözülemezse false (VpnService geçersiz rotayı reddederdi).
     */
    fun rota6GecerliMi(adres: String, onek: Int): Boolean {
        if (onek !in 16..128) return false
        val b = ipv6Coz(adres) ?: return false
        for (bit in onek until 128) if ((b[bit / 8].toInt() shr (7 - bit % 8)) and 1 != 0) return false
        return true
    }

    /** IPv6 metnini 16 bayta çevirir; geçersizse null. */
    fun ipv6Coz(a: String): ByteArray? {
        if (a.isEmpty() || a.count { it == ':' } > 7 || a.indexOf("::") != a.lastIndexOf("::")) return null
        val iki = a.indexOf("::")
        fun grup(s: String): List<Int>? = if (s.isEmpty()) emptyList() else s.split(':').map { g ->
            if (g.length !in 1..4) return null
            g.toIntOrNull(16) ?: return null
        }
        val gruplar: List<Int> = if (iki < 0) {
            grup(a)?.takeIf { it.size == 8 } ?: return null
        } else {
            val bas = grup(a.substring(0, iki)) ?: return null
            val son = grup(a.substring(iki + 2)) ?: return null
            if (bas.size + son.size > 7) return null
            bas + List(8 - bas.size - son.size) { 0 } + son
        }
        return ByteArray(16).also { r -> gruplar.forEachIndexed { i, g -> r[2 * i] = (g shr 8).toByte(); r[2 * i + 1] = g.toByte() } }
    }

    /** IPv4 noktalı adres + önek: dört sekizli 0..255, önek 8..32, önekten sonraki bitler sıfır. */
    fun rotaGecerliMi(adres: String, onek: Int): Boolean {
        val p = adres.split('.')
        if (p.size != 4 || onek !in 8..32) return false
        val s = p.map { it.toIntOrNull()?.takeIf { v -> v in 0..255 && it == v.toString() } ?: return false }
        val deger = s.fold(0L) { a, b -> (a shl 8) or b.toLong() }
        val maske = if (onek == 32) 0L else (1L shl (32 - onek)) - 1
        return deger and maske == 0L
    }
}

/** Tünelden okunan bir paketle ne yapılacağı (DnsTuneli). */
sealed interface TunelPaketi {
    /** UDP 53: DNS sorusu olarak süzülür ve cevaplanır. */
    class Dns(val udp: UdpPaketi) : TunelPaketi
    /** TCP SYN (hangi port olursa): hemen RST (TCP DNS desteklenmez; DoH/DoT genel çözücüye gidemez). */
    class Rst(val syn: TcpSyn) : TunelPaketi
    /** Diğer her şey (ör. UDP 443/853, IPv6 uzantı başlıklı, parça, bozuk). */
    data object Dusur : TunelPaketi

    companion object {
        fun ayir(veri: ByteArray, uzunluk: Int): TunelPaketi {
            IpPaketi.tcpSynAyristir(veri, uzunluk)?.let { return Rst(it) }
            val p = IpPaketi.udpAyristir(veri, uzunluk) ?: return Dusur
            return if (p.hedefPort == 53) Dns(p) else Dusur
        }
    }
}
