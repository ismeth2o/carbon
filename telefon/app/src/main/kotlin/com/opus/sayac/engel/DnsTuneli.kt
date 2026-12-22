package com.opus.sayac.engel

import android.net.VpnService
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import android.util.Log
import java.io.FileDescriptor
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetSocketAddress
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * tun arayüzünden DNS sorgularını okuyup cevaplayan döngü. Pil: tun bloklamasız açılır ve `poll(-1)` ile beklenir
 * (boşta CPU harcamaz); durdurmak için bir boruya yazılır. İletim küçük, boşta kendini kapatan bir iş havuzunda.
 * Her iletim yeni (rastgele kaynak portlu) ve `protect` edilmiş bir soketle yapılır.
 */
internal class DnsTuneli(
    private val pfd: ParcelFileDescriptor,
    private val servis: VpnService,
    private val anlik: () -> EngelAnligi,
    private val ustAg: () -> AgBilgisi,
    private val sureDoldu: () -> Unit,
    /** Döngü [durdur] çağrılmadan bitti (tun hatası): DNS cevapsız kalır, servis tüneli yeniden kurmalı. */
    private val bozuldu: (DnsTuneli) -> Unit,
) {
    private val tun: FileDescriptor = pfd.fileDescriptor
    private val boru: Array<FileDescriptor> = Os.pipe()
    private val yazmaKilidi = Any()
    @Volatile private var duruyor = false
    private val kapandi = AtomicBoolean(false)
    private val havuz = ThreadPoolExecutor(
        EN_FAZLA_ILETIM, EN_FAZLA_ILETIM, 30, TimeUnit.SECONDS, ArrayBlockingQueue(256),
        ThreadPoolExecutor.DiscardOldestPolicy(),
    ).apply { allowCoreThreadTimeOut(true) }                 // boşta iş parçacığı kalmaz
    private val is_ = Thread(::dongu, "opus-dns").apply { isDaemon = true }

    fun baslat() = is_.start()

    /**
     * Ana iş parçacığını BEKLETMEZ (join yok): döngüye boruyla haber verir; tanımlayıcıları döngü çıkarken kendisi
     * kapatır. Döngü hiç başlamadıysa ya da bittiyse burada kapatılır.
     */
    fun durdur() {
        if (duruyor) return
        duruyor = true
        havuz.shutdownNow()
        sessiz { Os.write(boru[1], byteArrayOf(1), 0, 1) }
        if (!is_.isAlive) kaynaklariKapat()
    }

    private fun kaynaklariKapat() {
        if (!kapandi.compareAndSet(false, true)) return
        sessiz { Os.close(boru[0]) }
        sessiz { Os.close(boru[1]) }
        sessiz { pfd.close() }
    }

    private fun dongu() {
        val tampon = ByteArray(OpusVpnServisi.MTU)
        val bekle = arrayOf(
            StructPollfd().apply { fd = tun; events = OsConstants.POLLIN.toShort() },
            StructPollfd().apply { fd = boru[0]; events = OsConstants.POLLIN.toShort() },
        )
        try {
            while (!duruyor) {
                bekle.forEach { it.revents = 0 }
                try {
                    Os.poll(bekle, -1)
                } catch (e: ErrnoException) {
                    if (e.errno == OsConstants.EINTR) continue else throw e
                }
                if (bekle[1].revents.toInt() != 0) break
                val r = bekle[0].revents.toInt()
                if (r and (OsConstants.POLLERR or OsConstants.POLLHUP or OsConstants.POLLNVAL) != 0) break
                if (r and OsConstants.POLLIN == 0) continue
                while (!duruyor) {
                    val n = try {
                        Os.read(tun, tampon, 0, tampon.size)
                    } catch (e: ErrnoException) {
                        if (e.errno == OsConstants.EAGAIN || e.errno == OsConstants.EINTR) break else throw e
                    }
                    if (n <= 0) break
                    try { isle(tampon, n) } catch (e: RuntimeException) { /* bozuk paket döngüyü düşürmez */ }
                }
            }
        } catch (e: Exception) {
            if (!duruyor) Log.w("OpusEngel", "DNS döngüsü bitti: ${e.javaClass.simpleName}")
        } finally {
            if (duruyor) kaynaklariKapat() else bozuldu(this)
        }
    }

    private fun isle(tampon: ByteArray, n: Int) {
        // TCP (DNS kesik cevaptan sonra, ya da genel çözücüye DoH/DoT; B5) desteklenmez: SYN'e hemen RST, istemci
        // zaman aşımı beklemez. UDP 53 dışındaki her şey düşer (GenelCozuculer).
        val p = when (val t = TunelPaketi.ayir(tampon, n)) {
            is TunelPaketi.Rst -> { yaz(IpPaketi.tcpRst(t.syn)); return }
            TunelPaketi.Dusur -> return
            is TunelPaketi.Dns -> t.udp
        }
        val s = DnsPaketi.soruAyristir(p.veri, p.yukBas, p.yukUzunluk) ?: return
        val k = anlik().karar(s.ad, SystemClock.elapsedRealtime())
        if (k.yenile) sureDoldu()                           // kira/süre bitti: karar ana iş parçacığında yenilenir
        if (k.engelle) {
            val cevap = if (AlanKurallari.firefoxIsaretiMi(s.ad)) DnsPaketi.yokCevabi(s) else DnsPaketi.engelCevabi(s)
            yaz(IpPaketi.udpCevabi(p, cevap))
            return
        }
        havuz.execute { ilet(p, s) }
    }

    private fun ilet(p: UdpPaketi, s: DnsSorusu) {
        val ag = ustAg()
        val sunucular = ag.ustDns.take(3)
        val cevap = ByteArray(65_535)                       // kesilmeyi anlamak için tünelden büyük
        for (sunucu in sunucular) {
            if (duruyor) return
            try {
                DatagramSocket().use { soket ->
                    if (!servis.protect(soket)) return@use
                    ag.ag?.let { a -> sessiz { a.bindSocket(soket) } }   // ağ değişirken bağlanamazsa protect yeter
                    soket.soTimeout = UST_ZAMAN_ASIMI_MS
                    val hedef = InetSocketAddress(sunucu, 53)
                    soket.send(DatagramPacket(p.veri, p.yukBas, p.yukUzunluk, hedef))
                    val sonBekleme = SystemClock.elapsedRealtime() + UST_ZAMAN_ASIMI_MS
                    while (SystemClock.elapsedRealtime() < sonBekleme) {
                        val paket = DatagramPacket(cevap, cevap.size)
                        soket.receive(paket)
                        if (paket.address == sunucu && paket.port == 53 && DnsPaketi.cevapUyarMi(s, cevap, paket.length)) {
                            // Tünele sığmayan cevap: sessizce kesmek yerine TC (kesik) bitli boş cevap.
                            val yuk = if (paket.length > EN_BUYUK_YUK) DnsPaketi.kesikCevap(s) else cevap.copyOf(paket.length)
                            yaz(IpPaketi.udpCevabi(p, yuk))
                            return
                        }
                    }
                }
            } catch (_: Exception) {
                // zaman aşımı / ağ yok: sıradaki sunucu
            }
        }
        if (!duruyor) yaz(IpPaketi.udpCevabi(p, DnsPaketi.hataCevabi(s)))
    }

    private fun yaz(paket: ByteArray) {
        if (duruyor) return
        synchronized(yazmaKilidi) {
            try { Os.write(tun, paket, 0, paket.size) } catch (_: Exception) { /* dolu/kapalı: istemci yeniden sorar */ }
        }
    }

    companion object {
        private const val EN_FAZLA_ILETIM = 4
        private const val UST_ZAMAN_ASIMI_MS = 2000
        /** Tünele yazılabilecek en büyük DNS yükü (IPv4 20 + UDP 8 başlık). */
        /** IPv6 (40) + UDP (8) başlığı sığsın (tur 3, B9: IPv6 genel çözücü sorguları da tünelde cevaplanır). */
        const val EN_BUYUK_YUK = OpusVpnServisi.MTU - 48
    }
}

/** Kapatma yollarında hatayı yutar (kaynak zaten kapalı olabilir). */
internal inline fun sessiz(blok: () -> Unit) {
    try { blok() } catch (_: Exception) { }
}
