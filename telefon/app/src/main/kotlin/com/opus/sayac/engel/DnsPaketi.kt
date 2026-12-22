package com.opus.sayac.engel

/*
 * DNS ve IPv4/UDP paketleri (Android'siz, birim testli). DNS kısmı PC dns_sunucu.py aynası:
 * - Yalnız tek sorulu standart sorgu ayrıştırılır; bozuk paket istisna fırlatmaz, null döner.
 * - Engel cevabı: A -> 0.0.0.0, AAAA -> ::, diğer türler -> boş cevap (NOERROR/NODATA), TTL kısa. NXDOMAIN değil
 *   (bazı uygulamalar "alan yok" cevabını başka çözücüyle yeniden dener).
 */

/** Ayrıştırılmış DNS sorusu. [soru]: başlıktan sonraki soru baytları (ad + tür + sınıf), cevapta aynen yankılanır. */
class DnsSorusu(val kimlik: Int, val bayrak: Int, val ad: String, val tur: Int, val sinif: Int, val soru: ByteArray)

object DnsPaketi {
    const val TUR_A = 1
    const val TUR_AAAA = 28
    const val SINIF_IN = 1
    const val RCODE_SERVFAIL = 2
    const val RCODE_NXDOMAIN = 3
    const val ENGEL_TTL = 10
    /** EDNS seçenekli sorgular 512'yi aşabilir; DNS Flag Day 2020 önerisi 1232. */
    const val EN_FAZLA_SORGU = 1232

    fun soruAyristir(veri: ByteArray, bas: Int = 0, uzunluk: Int = veri.size - bas): DnsSorusu? {
        if (bas < 0 || uzunluk < 12 || uzunluk > EN_FAZLA_SORGU || bas + uzunluk > veri.size) return null
        val son = bas + uzunluk
        fun u16(i: Int) = ((veri[i].toInt() and 0xFF) shl 8) or (veri[i + 1].toInt() and 0xFF)
        val kimlik = u16(bas)
        val bayrak = u16(bas + 2)
        if (bayrak and 0x8000 != 0 || (bayrak shr 11) and 0xF != 0) return null       // cevap ya da standart dışı
        if (u16(bas + 4) != 1 || u16(bas + 6) != 0 || u16(bas + 8) != 0 || u16(bas + 10) > 1) return null
        var i = bas + 12
        var toplam = 1
        val ad = StringBuilder()
        while (true) {
            if (i >= son) return null
            val n = veri[i].toInt() and 0xFF
            i++
            if (n == 0) break
            if (n > 63 || i + n > son) return null                                    // soruda sıkıştırma olmaz
            toplam += n + 1
            if (toplam > 255) return null
            if (ad.isNotEmpty()) ad.append('.')
            for (j in i until i + n) {
                val c = (veri[j].toInt() and 0xFF).toChar()
                ad.append(if (c in 'A'..'Z') c + 32 else c)
            }
            i += n
        }
        if (i + 4 > son) return null
        val tur = u16(i)
        val sinif = u16(i + 2)
        i += 4
        return DnsSorusu(kimlik, bayrak, ad.toString(), tur, sinif, veri.copyOfRange(bas + 12, i))
    }

    /** Cevap başlığı: QR=1, RD sorgudan, RA=1. */
    private fun baslik(s: DnsSorusu, rcode: Int, an: Int): ByteArray {
        val b = 0x8000 or (s.bayrak and 0x0100) or 0x0080 or (rcode and 0xF)
        return byteArrayOf(
            (s.kimlik shr 8).toByte(), s.kimlik.toByte(), (b shr 8).toByte(), b.toByte(),
            0, 1, (an shr 8).toByte(), an.toByte(), 0, 0, 0, 0,
        )
    }

    fun engelCevabi(s: DnsSorusu): ByteArray {
        if (s.sinif == SINIF_IN && (s.tur == TUR_A || s.tur == TUR_AAAA)) {
            val vu = if (s.tur == TUR_A) 4 else 16
            val kayit = byteArrayOf(
                0xC0.toByte(), 0x0C, (s.tur shr 8).toByte(), s.tur.toByte(), 0, SINIF_IN.toByte(),
                0, 0, 0, ENGEL_TTL.toByte(), 0, vu.toByte(),
            ) + ByteArray(vu)
            return baslik(s, 0, 1) + s.soru + kayit
        }
        return baslik(s, 0, 0) + s.soru
    }

    fun hataCevabi(s: DnsSorusu): ByteArray = baslik(s, RCODE_SERVFAIL, 0) + s.soru

    /** "Böyle bir alan yok" (NXDOMAIN): Firefox'un DoH işaret alanı (use-application-dns.net) için; Firefox bu cevapla
     *  kendi şifreli DNS'ini kapatır (0.0.0.0 cevabı onu kapatmayabilir). */
    fun yokCevabi(s: DnsSorusu): ByteArray = baslik(s, RCODE_NXDOMAIN, 0) + s.soru

    /** Kesik cevap: TC=1, kayıt yok (asıl cevap tünele sığmadı). */
    fun kesikCevap(s: DnsSorusu): ByteArray = baslik(s, 0, 0).also { it[2] = (it[2].toInt() or 0x02).toByte() } + s.soru

    /** Üst DNS cevabı bu sorunun cevabı mı (kimlik + QR biti). */
    fun cevapUyarMi(s: DnsSorusu, cevap: ByteArray, uzunluk: Int): Boolean =
        uzunluk >= 12 && ((cevap[0].toInt() and 0xFF) shl 8 or (cevap[1].toInt() and 0xFF)) == s.kimlik &&
            cevap[2].toInt() and 0x80 != 0
}

/** tun'dan okunan IPv4 ya da IPv6 (tur 3, B9) UDP paketi; [veri] paketin kendi kopyasıdır. */
class UdpPaketi(
    val veri: ByteArray,
    val ipBaslik: Int,
    val kaynakPort: Int,
    val hedefPort: Int,
    val yukBas: Int,
    val yukUzunluk: Int,
)

/** tun'dan okunan TCP SYN (yalnız RST üretmek için gereken alanlar). IP adresleri 4 (IPv4) ya da 16 (IPv6) bayt. */
class TcpSyn(val kaynakIp: ByteArray, val hedefIp: ByteArray, val kaynakPort: Int, val hedefPort: Int, val sira: Long)

object IpPaketi {
    const val UDP = 17
    const val TCP = 6

    /** IPv6 başlığı (uzantı başlığı desteklenmez: sonraki başlık doğrudan TCP/UDP olmalı). */
    private const val IP6 = 40

    private fun surum(veri: ByteArray) = (veri[0].toInt() shr 4) and 0xF

    /** TCP SYN (ACK'sız; IPv4 ya da IPv6) ise ayrıştırır; değilse null. */
    fun tcpSynAyristir(veri: ByteArray, uzunluk: Int): TcpSyn? {
        if (uzunluk < 40 || uzunluk > veri.size) return null
        if (surum(veri) == 6) return tcpSyn6(veri, uzunluk)
        if ((veri[0].toInt() shr 4) and 0xF != 4 || veri[9].toInt() and 0xFF != TCP) return null
        val ihl = (veri[0].toInt() and 0xF) * 4
        val toplam = u16(veri, 2)
        if (ihl < 20 || toplam > uzunluk || toplam < ihl + 20) return null
        if (u16(veri, 6) and 0x3FFF != 0) return null
        val bayrak = veri[ihl + 13].toInt() and 0xFF
        if (bayrak and 0x02 == 0 || bayrak and 0x10 != 0) return null       // SYN var, ACK yok
        val sira = ((u16(veri, ihl + 4).toLong()) shl 16) or u16(veri, ihl + 6).toLong()
        return TcpSyn(veri.copyOfRange(12, 16), veri.copyOfRange(16, 20), u16(veri, ihl), u16(veri, ihl + 2), sira)
    }

    private fun tcpSyn6(veri: ByteArray, uzunluk: Int): TcpSyn? {
        if (uzunluk < IP6 + 20 || veri[6].toInt() and 0xFF != TCP) return null
        val yuk = u16(veri, 4)
        if (yuk < 20 || IP6 + yuk > uzunluk) return null
        val bayrak = veri[IP6 + 13].toInt() and 0xFF
        if (bayrak and 0x02 == 0 || bayrak and 0x10 != 0) return null
        val sira = ((u16(veri, IP6 + 4).toLong()) shl 16) or u16(veri, IP6 + 6).toLong()
        return TcpSyn(veri.copyOfRange(8, 24), veri.copyOfRange(24, 40), u16(veri, IP6), u16(veri, IP6 + 2), sira)
    }

    /** IPv6 sahte başlığının toplamı (RFC 8200 §8.1): kaynak + hedef + üst katman uzunluğu + sonraki başlık. */
    private fun sahte6(p: ByteArray, uz: Int, protokol: Int): Int {
        var t = 0
        for (i in 8 until 40 step 2) t += u16(p, i)
        return t + (uz shr 16) + (uz and 0xFFFF) + protokol
    }

    private fun ip6Baslik(p: ByteArray, yuk: Int, protokol: Int, kaynak: ByteArray, kOfs: Int, hedef: ByteArray, hOfs: Int) {
        p[0] = 0x60
        yaz16(p, 4, yuk)
        p[6] = protokol.toByte()
        p[7] = 64
        System.arraycopy(kaynak, kOfs, p, 8, 16)
        System.arraycopy(hedef, hOfs, p, 24, 16)
    }

    /** SYN'e RST|ACK (IPv4 ya da IPv6 + 20 bayt TCP, sağlama toplamları dolu). */
    fun tcpRst(syn: TcpSyn): ByteArray {
        if (syn.kaynakIp.size == 16) {
            val p = ByteArray(IP6 + 20)
            ip6Baslik(p, 20, TCP, syn.hedefIp, 0, syn.kaynakIp, 0)
            yaz16(p, IP6, syn.hedefPort)
            yaz16(p, IP6 + 2, syn.kaynakPort)
            val ack = (syn.sira + 1) and 0xFFFFFFFFL
            yaz16(p, IP6 + 8, (ack shr 16).toInt())
            yaz16(p, IP6 + 10, (ack and 0xFFFF).toInt())
            p[IP6 + 12] = 0x50
            p[IP6 + 13] = 0x14
            yaz16(p, IP6 + 16, saglama(p, IP6, 20, sahte6(p, 20, TCP)))
            return p
        }
        val p = ByteArray(40)
        p[0] = 0x45
        yaz16(p, 2, 40)
        yaz16(p, 6, 0x4000)
        p[8] = 64
        p[9] = TCP.toByte()
        System.arraycopy(syn.hedefIp, 0, p, 12, 4)
        System.arraycopy(syn.kaynakIp, 0, p, 16, 4)
        yaz16(p, 10, saglama(p, 0, 20))
        yaz16(p, 20, syn.hedefPort)
        yaz16(p, 22, syn.kaynakPort)
        val ack = (syn.sira + 1) and 0xFFFFFFFFL
        yaz16(p, 28, (ack shr 16).toInt())
        yaz16(p, 30, (ack and 0xFFFF).toInt())
        p[32] = 0x50                                                        // başlık 20 bayt
        p[33] = 0x14                                                        // RST | ACK
        var sahte = 0
        for (i in 12 until 20 step 2) sahte += u16(p, i)
        yaz16(p, 36, saglama(p, 20, 20, sahte + TCP + 20))
        return p
    }

    /** TCP sağlama toplamı doğru mu (testler için; IPv4 ve IPv6). */
    fun tcpSaglamaDogruMu(p: ByteArray): Boolean {
        if (surum(p) == 6) {
            val uz = u16(p, 4)
            return saglama(p, IP6, uz, sahte6(p, uz, TCP)) == 0
        }
        val ihl = (p[0].toInt() and 0xF) * 4
        val uz = u16(p, 2) - ihl
        var t = 0
        for (i in 12 until 20 step 2) t += u16(p, i)
        return saglama(p, ihl, uz, t + TCP + uz) == 0
    }

    private fun u16(b: ByteArray, i: Int) = ((b[i].toInt() and 0xFF) shl 8) or (b[i + 1].toInt() and 0xFF)
    private fun yaz16(b: ByteArray, i: Int, v: Int) { b[i] = (v shr 8).toByte(); b[i + 1] = v.toByte() }

    /**
     * IPv4 ya da IPv6 (tur 3, B9; uzantı başlıksız) UDP paketini ayrıştırır (parçalı paketler ve bozuklar null). Dönüş
     * [veri]'nin kopyasını taşır.
     */
    fun udpAyristir(veri: ByteArray, uzunluk: Int): UdpPaketi? {
        if (uzunluk < 28 || uzunluk > veri.size) return null
        if (surum(veri) == 6) return udp6Ayristir(veri, uzunluk)
        if (surum(veri) != 4) return null
        val ihl = (veri[0].toInt() and 0xF) * 4
        if (ihl < 20 || uzunluk < ihl + 8) return null
        val toplam = u16(veri, 2)
        if (toplam > uzunluk || toplam < ihl + 8) return null
        if (u16(veri, 6) and 0x3FFF != 0) return null                    // MF ya da parça kayması
        if (veri[9].toInt() and 0xFF != UDP) return null
        val udpUz = u16(veri, ihl + 4)
        if (udpUz < 8 || ihl + udpUz > toplam) return null
        val kopya = veri.copyOf(ihl + udpUz)
        return UdpPaketi(kopya, ihl, u16(veri, ihl), u16(veri, ihl + 2), ihl + 8, udpUz - 8)
    }

    private fun udp6Ayristir(veri: ByteArray, uzunluk: Int): UdpPaketi? {
        if (uzunluk < IP6 + 8 || veri[6].toInt() and 0xFF != UDP) return null
        val yukUz = u16(veri, 4)
        if (IP6 + yukUz > uzunluk) return null
        val udpUz = u16(veri, IP6 + 4)
        if (udpUz < 8 || udpUz > yukUz) return null
        val kopya = veri.copyOf(IP6 + udpUz)
        return UdpPaketi(kopya, IP6, u16(veri, IP6), u16(veri, IP6 + 2), IP6 + 8, udpUz - 8)
    }

    /** İsteğin adres/portları ters çevrilerek [yuk] taşıyan cevap paketi (IPv4/IPv6 + UDP, sağlama toplamları dolu). */
    fun udpCevabi(istek: UdpPaketi, yuk: ByteArray): ByteArray {
        if (surum(istek.veri) == 6) {
            val udpUz = 8 + yuk.size
            val p = ByteArray(IP6 + udpUz)
            ip6Baslik(p, udpUz, UDP, istek.veri, 24, istek.veri, 8)             // kaynak = isteğin hedefi
            yaz16(p, IP6, istek.hedefPort)
            yaz16(p, IP6 + 2, istek.kaynakPort)
            yaz16(p, IP6 + 4, udpUz)
            System.arraycopy(yuk, 0, p, IP6 + 8, yuk.size)
            var u = saglama(p, IP6, udpUz, sahte6(p, udpUz, UDP))
            if (u == 0) u = 0xFFFF                                              // IPv6'da UDP sağlaması zorunlu
            yaz16(p, IP6 + 6, u)
            return p
        }
        val udpUz = 8 + yuk.size
        val toplam = 20 + udpUz
        val p = ByteArray(toplam)
        p[0] = 0x45
        yaz16(p, 2, toplam)
        yaz16(p, 6, 0x4000)                                               // DF
        p[8] = 64
        p[9] = UDP.toByte()
        System.arraycopy(istek.veri, 16, p, 12, 4)                         // kaynak = isteğin hedefi
        System.arraycopy(istek.veri, 12, p, 16, 4)
        yaz16(p, 10, saglama(p, 0, 20))
        yaz16(p, 20, istek.hedefPort)
        yaz16(p, 22, istek.kaynakPort)
        yaz16(p, 24, udpUz)
        System.arraycopy(yuk, 0, p, 28, yuk.size)
        val sahte = (sahteBaslikToplami(p, udpUz))
        var u = saglama(p, 20, udpUz, sahte)
        if (u == 0) u = 0xFFFF
        yaz16(p, 26, u)
        return p
    }

    private fun sahteBaslikToplami(p: ByteArray, udpUz: Int): Int {
        var t = 0
        for (i in 12 until 20 step 2) t += u16(p, i)
        return t + UDP + udpUz
    }

    /** İnternet sağlama toplamı (RFC 1071): birler tümleyeni. [ek]: önceden toplanmış 16 bitlik sözcükler. */
    fun saglama(b: ByteArray, bas: Int, uz: Int, ek: Int = 0): Int {
        var t = ek.toLong()
        var i = bas
        while (i + 1 < bas + uz) { t += u16(b, i); i += 2 }
        if (i < bas + uz) t += (b[i].toInt() and 0xFF) shl 8
        while (t shr 16 != 0L) t = (t and 0xFFFF) + (t shr 16)
        return (t.inv() and 0xFFFF).toInt()
    }

    /** UDP sağlama toplamı doğru mu (testler için). */
    fun udpSaglamaDogruMu(p: ByteArray): Boolean {
        if (surum(p) == 6) {
            val udpUz = u16(p, IP6 + 4)
            return saglama(p, IP6, udpUz, sahte6(p, udpUz, UDP)) == 0
        }
        val ihl = (p[0].toInt() and 0xF) * 4
        val udpUz = u16(p, ihl + 4)
        var t = 0
        for (i in 12 until 20 step 2) t += u16(p, i)
        return saglama(p, ihl, udpUz, t + UDP + udpUz) == 0
    }
}
