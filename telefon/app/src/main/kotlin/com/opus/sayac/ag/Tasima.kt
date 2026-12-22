package com.opus.sayac.ag

import com.opus.sayac.veri.PcAdresi
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.Proxy
import java.net.Socket
import java.net.SocketTimeoutException
import java.security.SecureRandom
import java.util.TreeMap

/*
 * Taşıma: yerel ağ adres denetimi, en küçük HTTP/1.1 istemcisi (ham soket) ve UDP keşif.
 *
 * Neden HttpURLConnection değil: targetSdk 28+ ağ güvenlik politikası düz HTTP'yi (cleartext) HttpURLConnection'da
 * engeller; açmak manifest/network_security_config değişikliği ister (ag/ sahibinin dışında). İçerik zaten AES-256-GCM
 * ile mühürlü; ham soket ayrıca vekil (proxy) kullanmaz, yönlendirme izlemez, DNS'e gitmez, boyut ve süre sınırlarını
 * kendimiz koyarız.
 */

/** Yalnız yerel ağ (RFC 1918 + bağlantı yerel) IPv4 adresleri. Ad (DNS) kabul edilmez. */
internal object YerelAg {
    /** "a.b.c.d" sayısal biçimi -> 4 bayt | null (ad çözümlemesi YAPILMAZ). */
    fun ipv4(metin: String?): ByteArray? {
        if (metin == null) return null
        val p = metin.split('.')
        if (p.size != 4) return null
        val b = ByteArray(4)
        for (i in 0 until 4) {
            val s = p[i]
            if (s.isEmpty() || s.length > 3 || !s.all { it in '0'..'9' } || (s.length > 1 && s[0] == '0')) return null
            val v = s.toInt()
            if (v > 255) return null
            b[i] = v.toByte()
        }
        return b
    }

    fun yerelMi(b: ByteArray): Boolean {
        if (b.size != 4) return false
        val a0 = b[0].toInt() and 0xff
        val a1 = b[1].toInt() and 0xff
        val ozel = a0 == 10 || (a0 == 172 && a1 in 16..31) || (a0 == 192 && a1 == 168) || (a0 == 169 && a1 == 254)
        return ozel
    }

    fun yerelAdresMi(ip: String?): Boolean = ipv4(ip)?.let { yerelMi(it) } ?: false

    fun gecerliAdres(a: PcAdresi): Boolean = yerelAdresMi(a.ip) && a.port in 1024..65535
}

internal class HamCevap(val durum: Int, val basliklar: Map<String, String>, val govde: ByteArray)

/** Cevap gövdesi okuma sınırını ([SoketHttp.GOVDE_SINIRI]) aşıyor: PC'ye ulaşıldı ama cevap okunmadı. */
internal class GovdeBuyuk(mesaj: String) : IOException(mesaj)

/**
 * Soketleri yerel ağ arayüzüne (Wi-Fi / Ethernet) bağlar. Android'de `Network.bindSocket` (bkz. AndroidAgBaglayici);
 * telefon mobil veride ve 10.x gibi özel adres operatör ağına gitmesin diye. Uygun ağ yoksa IOException.
 * JVM testinde null verilir (bağlama yok).
 */
internal interface AgBaglayici {
    fun bagla(s: Socket)
    fun bagla(s: DatagramSocket)
    /** Bağlanılan ağın arayüz adı (keşif yayın adresleri yalnız ondan); bilinmiyorsa null. */
    fun arayuzAdi(): String?
}

/** HTTP taşıyıcısı (testte sahtesi verilebilir). Ağ hatası IOException. */
internal fun interface HttpTasiyici {
    fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
               zamanAsimiMs: Int): HamCevap
}

/**
 * Ham soketle HTTP/1.1 (Connection: close). Bağlanma en çok 3 sn; toplam süre [zamanAsimiMs]; cevap başlıkları en çok
 * 16 KB, gövde en çok 64 KB + mühür payı. Adres yerel değilse IOException (bağlanmaz).
 */
internal class SoketHttp(private val baglayici: AgBaglayici? = null, private val baglanmaMs: Int = 3000) : HttpTasiyici {
    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        val ip = YerelAg.ipv4(adres.ip)
        if (ip == null || !YerelAg.yerelMi(ip) || adres.port !in 1..65535) throw IOException("yerel olmayan adres")
        require(metot == "GET" || metot == "POST")
        require(yol.startsWith("/") && yol.none { it <= ' ' || it.code >= 127 })
        val son = System.nanoTime() + zamanAsimiMs * 1_000_000L
        Socket(Proxy.NO_PROXY).use { s ->
            baglayici?.bagla(s)                      // bağlanmadan ÖNCE: yalnız Wi-Fi / Ethernet
            s.tcpNoDelay = true
            s.connect(InetSocketAddress(InetAddress.getByAddress(ip), adres.port), minOf(baglanmaMs, zamanAsimiMs))
            s.soTimeout = kalan(son)
            val bas = StringBuilder()
            bas.append(metot).append(' ').append(yol).append(" HTTP/1.1\r\n")
            bas.append("Host: ").append(adres.ip).append(':').append(adres.port).append("\r\n")
            bas.append("Connection: close\r\n")
            for ((k, v) in basliklar) {
                require(k.none { it <= ' ' || it == ':' || it.code >= 127 } && v.none { it < ' ' || it.code >= 127 })
                bas.append(k).append(": ").append(v).append("\r\n")
            }
            if (metot == "POST") bas.append("Content-Length: ").append(govde.size).append("\r\n")
            bas.append("\r\n")
            val o = s.getOutputStream()
            o.write(bas.toString().toByteArray(Charsets.US_ASCII))
            if (metot == "POST") o.write(govde)
            o.flush()
            return cevapOku(s, java.io.BufferedInputStream(s.getInputStream(), 8192), son)
        }
    }

    private fun kalan(son: Long): Int {
        val ms = (son - System.nanoTime()) / 1_000_000L
        if (ms <= 0) throw SocketTimeoutException("zaman aşımı")
        return ms.toInt()
    }

    private fun satirOku(s: Socket, g: InputStream, son: Long, sayac: IntArray): String {
        val b = ByteArrayOutputStream()
        while (true) {
            s.soTimeout = kalan(son)
            val c = g.read()
            if (c < 0) throw IOException("bağlantı erken kapandı")
            if (++sayac[0] > BASLIK_SINIRI) throw IOException("başlık çok büyük")
            if (c == '\n'.code) break
            b.write(c)
        }
        val t = b.toString(Charsets.ISO_8859_1.name())
        return if (t.endsWith("\r")) t.dropLast(1) else t
    }

    private fun cevapOku(s: Socket, g: InputStream, son: Long): HamCevap {
        val sayac = intArrayOf(0)
        val ilk = satirOku(s, g, son, sayac).split(' ', limit = 3)
        if (ilk.size < 2 || !ilk[0].startsWith("HTTP/1.")) throw IOException("bozuk durum satırı")
        val durum = ilk[1].toIntOrNull()?.takeIf { it in 200..599 }
            ?: throw IOException("bozuk ya da desteklenmeyen durum kodu")       // 1xx (100-continue vb.) kabul edilmez
        val basliklar = TreeMap<String, String>(String.CASE_INSENSITIVE_ORDER)
        while (true) {
            val satir = satirOku(s, g, son, sayac)
            if (satir.isEmpty()) break
            val i = satir.indexOf(':')
            if (i <= 0) throw IOException("bozuk başlık")
            basliklar[satir.substring(0, i).trim()] = satir.substring(i + 1).trim()
        }
        if (basliklar.containsKey("Transfer-Encoding")) throw IOException("Transfer-Encoding desteklenmez")
        val uzunluk = basliklar["Content-Length"]?.let {
            if (it.isEmpty() || it.length > 9 || !it.all { c -> c in '0'..'9' }) throw IOException("bozuk uzunluk")
            it.toInt()
        }
        if (uzunluk != null && (uzunluk < 0 || uzunluk > GOVDE_SINIRI)) throw GovdeBuyuk("gövde çok büyük")
        val govde = ByteArrayOutputStream()
        val tampon = ByteArray(8192)
        while (uzunluk == null || govde.size() < uzunluk) {
            s.soTimeout = kalan(son)
            val ist = if (uzunluk == null) tampon.size else minOf(tampon.size, uzunluk - govde.size())
            val n = g.read(tampon, 0, ist)
            if (n < 0) {
                if (uzunluk == null) break
                throw IOException("gövde eksik")
            }
            govde.write(tampon, 0, n)
            if (govde.size() > GOVDE_SINIRI) throw GovdeBuyuk("gövde çok büyük")
        }
        return HamCevap(durum, basliklar, govde.toByteArray())
    }

    companion object {
        const val BASLIK_SINIRI = 16 * 1024
        const val GOVDE_SINIRI = 64 * 1024 + KriptoV2.MUHUR_EN_KISA
    }
}

/** PC keşfi (gerçeği [UdpKesif]; testte sahtesi verilir). Hata IOException; sonuç doğrulanmamış adaylardır. */
internal fun interface PcKesifci {
    fun kesfet(zamanAsimiMs: Long): List<PcAdresi>

    /** Adaylar ve cevaplarındaki keşif etiketi (yoksa null; bkz. [UdpKesif.etiketleSuz]). */
    fun kesfetEtiketli(zamanAsimiMs: Long): List<Pair<PcAdresi, String?>> = kesfet(zamanAsimiMs).map { it to null }

    /**
     * Eşleşmiş telefonun yeniden keşfi (tur 3 B8): K_kok'tan türeyen anahtarla HMAC'li istek; cevabı etiketi bu isteğe
     * ve adaya bağlı olan adaylar (yoksa eski PC'lerin etiketsiz adayları). Sonuç yine doğrulanmamış sayılır: adres
     * yalnız mühürlü cevapla benimsenir ([AdresYenidenBulucu]).
     */
    fun kesfetEsli(kok: ByteArray, zamanSn: Long, zamanAsimiMs: Long): List<PcAdresi> = kesfet(zamanAsimiMs)
}

/**
 * UDP keşif: "OPUS?v2" yayını -> "OPUS!v2 <port> <ad|etiket>". Yalnız yerel kaynak adreslerinden gelen cevaplar alınır;
 * zaman aşımına dek (en çok [TOPLAMA_SINIRI] IP) toplanır. Telefonun KENDİ arayüz adreslerinden gelen cevap atlanır
 * ([kendiAdresleri]): telefondaki başka bir uygulama (yalnız INTERNET izni) yayını dinleyip cevap verebilir. PC hiçbir
 * zaman telefonun kendi adresinde değildir (telefon erişim noktası olsa da PC başka IP alır).
 */
internal class UdpKesif(
    private val kesifPortu: Int = KESIF_PORTU,
    private val baglayici: AgBaglayici? = null,
    private val hedefler: () -> List<InetAddress> = { yayinAdresleri(baglayici?.arayuzAdi()) },
    private val kendiAdresleri: () -> Set<String> = { kendiIpv4Adresleri() },
) : PcKesifci {
    override fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = kesfetEtiketli(zamanAsimiMs).map { it.first }

    override fun kesfetEtiketli(zamanAsimiMs: Long): List<Pair<PcAdresi, String?>> =
        topla(listOf(ISTEK.toByteArray(Charsets.US_ASCII)), zamanAsimiMs)

    /**
     * HMAC'li eşli istek + (eski PC'ler yalnız onu tanıdığı için) etiketsiz istek. Yeni PC etiketsiz isteğe, kod açık
     * değilse, cevap vermez (B8).
     */
    override fun kesfetEsli(kok: ByteArray, zamanSn: Long, zamanAsimiMs: Long): List<PcAdresi> {
        val nonce = KriptoV2.hex(ByteArray(16).also { SecureRandom().nextBytes(it) })
        val istekler = listOf(KriptoV2.esliKesifIstegi(kok, zamanSn, nonce).toByteArray(Charsets.US_ASCII),
            ISTEK.toByteArray(Charsets.US_ASCII))
        return esliSuz(topla(istekler, zamanAsimiMs), kok, nonce)
    }

    private fun topla(istekler: List<ByteArray>, zamanAsimiMs: Long): List<Pair<PcAdresi, String?>> {
        val bulunan = LinkedHashMap<String, PcAdresi>()           // IP başına tek kayıt
        val etiketler = HashMap<String, String?>()
        val kendi = try { kendiAdresleri() } catch (e: Exception) { emptySet() }
        DatagramSocket().use { s ->
            baglayici?.bagla(s)
            s.broadcast = true
            for (istek in istekler) for (h in hedefler()) {
                try {
                    s.send(DatagramPacket(istek, istek.size, h, kesifPortu))
                } catch (e: IOException) {
                    // bu arayüzden gönderilemedi; diğerleri denenir
                }
            }
            val son = System.nanoTime() + zamanAsimiMs * 1_000_000L
            val tampon = ByteArray(256)
            while (true) {
                val kalan = (son - System.nanoTime()) / 1_000_000L
                if (kalan <= 0 || bulunan.size >= TOPLAMA_SINIRI) break
                s.soTimeout = kalan.toInt().coerceAtLeast(1)
                val p = DatagramPacket(tampon, tampon.size)
                try {
                    s.receive(p)
                } catch (e: SocketTimeoutException) {
                    break
                }
                val kaynak = p.address as? Inet4Address ?: continue
                if (!YerelAg.yerelMi(kaynak.address)) continue
                val ip = kaynak.hostAddress ?: continue
                val metin = String(p.data, p.offset, p.length, Charsets.UTF_8)
                if (cevapEkle(bulunan, ip, metin, kendi)) etiketler[ip] = etiketCoz(metin)
            }
        }
        return bulunan.values.map { it to etiketler[it.ip] }
    }

    companion object {
        const val KESIF_PORTU = 47815
        const val ISTEK = "OPUS?v2"
        /** Kullanıcıya gösterilen eşleştirme listesi en çok bu kadar PC (etiketi doğrulananlar önce). */
        const val EN_COK_PC = 8
        /**
         * Zaman aşımına dek toplanan en çok cevap (IP başına bir). Liste [EN_COK_PC]'ye ancak etiket süzgecinden SONRA
         * kesilir: ağdaki biri kaynak IP'sini taklit ederek 8 sahte cevapla gerçek PC'yi listeden atamaz.
         */
        const val TOPLAMA_SINIRI = 64

        /**
         * Geçerli cevabı listeye ekler: IP başına tek kayıt (ilk gelen; aynı cihaz farklı kapılarla listeyi dolduramaz),
         * liste en çok [sinir]. Telefonun kendi arayüz adresleri ([kendi]) atlanır. Eklendiyse true.
         */
        fun cevapEkle(
            bulunan: MutableMap<String, PcAdresi>, ip: String, metin: String, kendi: Set<String> = emptySet(),
            sinir: Int = TOPLAMA_SINIRI,
        ): Boolean {
            if (ip in kendi) return false                         // telefondaki başka bir uygulama
            if (ip in bulunan || bulunan.size >= sinir) return false
            val port = cevapCoz(metin) ?: return false
            bulunan[ip] = PcAdresi(ip, port)
            return true
        }

        /** "OPUS!v2 <port> <etiket>" -> etiket (32 küçük harf hex) | null (ad ya da etiketsiz eski PC). */
        fun etiketCoz(metin: String): String? {
            val p = metin.trim().split(' ', limit = 3)
            return p.getOrNull(2)?.takeIf { e -> e.length == KriptoV2.KESIF_ETIKET_HEX && e.all { it in '0'..'9' || it in 'a'..'f' } }
        }

        /**
         * Etiketi kod anahtarıyla (bu IP + kapı için) doğrulanan adaylar; hiçbiri doğrulanmıyorsa (PC eski, etiket
         * göndermiyor) gelen sırayla adaylar. Sonuç en çok [EN_COK_PC]; kesme süzgeçten SONRA. Sahte cevap gerçek PC'nin
         * etiketini başka IP/kapıya taşıyamaz.
         */
        fun etiketleSuz(adaylar: List<Pair<PcAdresi, String?>>, kodAnahtari: ByteArray): List<PcAdresi> {
            val dogru = adaylar.filter { (a, e) ->
                e != null && KriptoV2.ayni(e.toByteArray(Charsets.US_ASCII),
                    KriptoV2.kesifEtiketi(kodAnahtari, a.ip, a.port).toByteArray(Charsets.US_ASCII))
            }.map { it.first }
            return dogru.ifEmpty { adaylar.map { it.first } }.take(EN_COK_PC)
        }

        /**
         * Eşli keşif adayları: etiketi bu isteğin nonce'u ve adayın IP + kapısı için K_kok ile doğrulananlar; hiçbiri
         * doğrulanmıyorsa (PC eski, etiketsiz "Opus" cevabı) gelen sırayla adaylar. Sahte cevap gerçek PC'nin etiketini
         * başka IP/kapıya ya da başka isteğe taşıyamaz.
         */
        fun esliSuz(adaylar: List<Pair<PcAdresi, String?>>, kok: ByteArray, nonce: String): List<PcAdresi> {
            val dogru = adaylar.filter { (a, e) ->
                e != null && KriptoV2.ayni(e.toByteArray(Charsets.US_ASCII),
                    KriptoV2.esliKesifCevapEtiketi(kok, nonce, a.ip, a.port).toByteArray(Charsets.US_ASCII))
            }.map { it.first }
            return dogru.ifEmpty { adaylar.map { it.first } }
        }

        /** "OPUS!v2 <port> <ad>" -> port | null. */
        fun cevapCoz(metin: String): Int? {
            val p = metin.trim().split(' ', limit = 3)
            if (p.size < 2 || p[0] != "OPUS!v2" || p[1].isEmpty() || p[1].length > 5 || !p[1].all { it in '0'..'9' }) return null   // "OPUS!v2  1234": boş alan çökertmez
            return p[1].toInt().takeIf { it in 1024..65535 }
        }

        /**
         * Telefonun açık (geri döngü dışı) TÜM arayüzlerinin IPv4 adresleri (Wi-Fi, mobil veri, VPN tüneli,
         * erişim noktası): telefondaki bir uygulama cevabını bunlardan herhangi birinden gönderebilir. Okunamazsa boş
         * küme (süzgeç yok; keşif eskisi gibi çalışır, eşitleme bozulmaz).
         */
        fun kendiIpv4Adresleri(): Set<String> {
            val l = mutableSetOf<String>()
            try {
                for (ni in NetworkInterface.getNetworkInterfaces()?.toList() ?: emptyList()) {
                    if (!ni.isUp || ni.isLoopback) continue
                    for (a in ni.inetAddresses.toList()) {
                        if (a is Inet4Address) a.hostAddress?.let { l += it }
                    }
                }
            } catch (e: Exception) {
                // arayüzler okunamadı
            }
            return l
        }

        /** 255.255.255.255 + yerel IPv4 arayüzlerinin ([arayuz] verilirse yalnız onun) alt ağ yayın adresleri. */
        fun yayinAdresleri(arayuz: String? = null): List<InetAddress> {
            val l = mutableListOf<InetAddress>(InetAddress.getByAddress(byteArrayOf(-1, -1, -1, -1)))
            try {
                for (ni in NetworkInterface.getNetworkInterfaces()?.toList() ?: emptyList()) {
                    if (!ni.isUp || ni.isLoopback || (arayuz != null && ni.name != arayuz)) continue
                    for (ia in ni.interfaceAddresses) {
                        val a = ia.address as? Inet4Address ?: continue
                        if (!YerelAg.yerelMi(a.address)) continue
                        ia.broadcast?.let { if (it !in l) l += it }
                    }
                }
            } catch (e: Exception) {
                // arayüzler okunamadı: yalnız genel yayın
            }
            return l
        }
    }
}
