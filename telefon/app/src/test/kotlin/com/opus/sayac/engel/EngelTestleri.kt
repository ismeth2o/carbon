package com.opus.sayac.engel

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelSitesi
import java.time.OffsetDateTime

/* engel/ birim testleri: alan eşleme, DNS/IP paketleri, kira ve önbellek mantığı. TestKosucu.main çağırır. */

private val t0 = OffsetDateTime.parse("2026-12-07T10:00:00+03:00")
private fun dk(n: Long) = t0.plusMinutes(n)

/** Tek sorulu DNS sorgusu (RD=1). */
private fun sorgu(ad: String, tur: Int = DnsPaketi.TUR_A, kimlik: Int = 0x1234): ByteArray {
    val govde = ad.split('.').flatMap { e -> listOf(e.length.toByte()) + e.toByteArray().toList() } + 0.toByte()
    return byteArrayOf((kimlik shr 8).toByte(), kimlik.toByte(), 0x01, 0x00, 0, 1, 0, 0, 0, 0, 0, 0) +
        govde.toByteArray() + byteArrayOf((tur shr 8).toByte(), tur.toByte(), 0, 1)
}

/** IPv4/UDP paketine sarar: 10.111.222.1:40000 -> 10.111.222.2:53. */
private fun ipSar(yuk: ByteArray): ByteArray {
    val p = ByteArray(28 + yuk.size)
    p[0] = 0x45; p[2] = (p.size shr 8).toByte(); p[3] = p.size.toByte(); p[8] = 64; p[9] = 17
    byteArrayOf(10, 111, 222.toByte(), 1).copyInto(p, 12)
    byteArrayOf(10, 111, 222.toByte(), 2).copyInto(p, 16)
    p[20] = (40000 shr 8).toByte(); p[21] = 40000.toByte(); p[23] = 53
    p[24] = ((8 + yuk.size) shr 8).toByte(); p[25] = (8 + yuk.size).toByte()
    yuk.copyInto(p, 28)
    return p
}

private fun u16(b: ByteArray, i: Int) = ((b[i].toInt() and 0xFF) shl 8) or (b[i + 1].toInt() and 0xFF)

private fun bilgi(etkin: Boolean, neden: EngelNedeni?, bitis: OffsetDateTime?, surum: String = "s1", vararg alan: String) =
    EngelBilgisi(etkin, neden, bitis, listOf(EngelSitesi("Site", alan.toList(), null)), emptyList(), surum)

fun engelTestleri() {
    // ------------------------------------------------------------ alan eşleme
    test("engel: alan ve alt alanları engelli, benzer ad değil") {
        val k = AlanKumesi.kur(listOf("instagram.com", "https://www.YouTube.com/watch?v=1", "x.com"))
        dogru(k.engelliMi("instagram.com"))
        dogru(k.engelliMi("scontent.cdn.instagram.com."))
        dogru(k.engelliMi("WWW.YOUTUBE.COM"))
        dogru(!k.engelliMi("youtube.com"), "www.youtube.com eklendi; çıplak alan engelli olmamalı")
        dogru(!k.engelliMi("notinstagram.com"))
        dogru(!k.engelliMi("instagram.com.evil.net"))
        dogru(!k.engelliMi("com"))
        dogru(!k.engelliMi(""))
    }
    test("engel: korumalı / paylaşılan / geçersiz alanlar listeye girmez") {
        val k = AlanKumesi.kur(listOf("google.com", "gstatic.com", "microsoft.com", "1.2.3.4", "*.tiktok.com",
            "localhost", "a@b.com", "youtubei.googleapis.com", "tiktok.com"))
        esit(setOf("youtubei.googleapis.com", "tiktok.com"), k.alanlar)
        dogru(k.engelliMi("x.youtubei.googleapis.com"))
        dogru(!k.engelliMi("googleapis.com"))
    }
    test("engel: Türkçe/IDN alan xn-- biçimine çevrilir, port atılır") {
        val idn = AlanKurallari.engellenebilir("kitapçı.com") ?: error("IDN reddedildi")
        dogru(idn.startsWith("xn--") && idn.endsWith(".com"), idn)
        esit("ornek.com", AlanKurallari.engellenebilir("ORNEK.com:8080/x"))
        esit(null, AlanKurallari.engellenebilir("ornek.com:abc"))
    }

    // ------------------------------------------------------------ DNS paketleri
    test("dns: sorgu ayrıştırma (ad küçük harf, tür, soru baytları)") {
        val q = sorgu("WwW.Ornek.COM", DnsPaketi.TUR_AAAA)
        val s = DnsPaketi.soruAyristir(q) ?: error("ayrıştırılamadı")
        esit("www.ornek.com", s.ad); esit(28, s.tur); esit(1, s.sinif); esit(0x1234, s.kimlik)
        esit(q.size - 12, s.soru.size)
    }
    test("dns: bozuk/cevap/çok sorulu paketler null, istisna yok") {
        val q = sorgu("ornek.com")
        esit(null, DnsPaketi.soruAyristir(q.copyOf(15)))
        esit(null, DnsPaketi.soruAyristir(q.copyOf(5)))
        esit(null, DnsPaketi.soruAyristir(q.copyOf().also { it[2] = 0x81.toByte() }))      // QR=1
        esit(null, DnsPaketi.soruAyristir(q.copyOf().also { it[5] = 2 }))                  // 2 soru
        esit(null, DnsPaketi.soruAyristir(q.copyOf().also { it[12] = 0xC0.toByte() }))     // sıkıştırma
        esit(null, DnsPaketi.soruAyristir(q.copyOf().also { it[12] = 60 }))               // etiket taşıyor
        repeat(2000) { i ->
            val r = java.util.Random(i.toLong()); val b = ByteArray(r.nextInt(64)); r.nextBytes(b)
            DnsPaketi.soruAyristir(b)
        }
    }
    test("dns: engel cevabı A -> 0.0.0.0, AAAA -> ::, diğer -> NODATA") {
        val a = DnsPaketi.engelCevabi(DnsPaketi.soruAyristir(sorgu("ornek.com"))!!)
        esit(0x1234, u16(a, 0)); esit(0x8180, u16(a, 2)); esit(1, u16(a, 4)); esit(1, u16(a, 6))
        val q = sorgu("ornek.com")
        val kayit = q.size                                  // cevap = başlık + soru + kayıt
        esit(0xC00C, u16(a, kayit)); esit(1, u16(a, kayit + 2)); esit(DnsPaketi.ENGEL_TTL, u16(a, kayit + 8))
        esit(4, u16(a, kayit + 10)); esit(kayit + 16, a.size)
        dogru(a.copyOfRange(kayit + 12, a.size).all { it == 0.toByte() })
        val aaaa = DnsPaketi.engelCevabi(DnsPaketi.soruAyristir(sorgu("ornek.com", DnsPaketi.TUR_AAAA))!!)
        esit(16, u16(aaaa, kayit + 10)); esit(kayit + 28, aaaa.size)
        val mx = DnsPaketi.engelCevabi(DnsPaketi.soruAyristir(sorgu("ornek.com", 15))!!)
        esit(0, u16(mx, 6)); esit(q.size, mx.size); esit(0, u16(mx, 2) and 0xF)
        val hata = DnsPaketi.hataCevabi(DnsPaketi.soruAyristir(sorgu("ornek.com"))!!)
        esit(DnsPaketi.RCODE_SERVFAIL, u16(hata, 2) and 0xF)
    }
    test("dns: üst cevap eşleşmesi kimlik + QR ile") {
        val s = DnsPaketi.soruAyristir(sorgu("ornek.com"))!!
        val c = DnsPaketi.engelCevabi(s)
        dogru(DnsPaketi.cevapUyarMi(s, c, c.size))
        dogru(!DnsPaketi.cevapUyarMi(s, c.copyOf().also { it[1] = 0 }, c.size))
        dogru(!DnsPaketi.cevapUyarMi(s, sorgu("ornek.com"), 30))
    }

    // ------------------------------------------------------------ IPv4/UDP
    test("ip: UDP ayrıştırma ve ters yönlü cevap, sağlama toplamları doğru") {
        val q = sorgu("ornek.com")
        val p = ipSar(q)
        val u = IpPaketi.udpAyristir(p, p.size) ?: error("ayrıştırılamadı")
        esit(40000, u.kaynakPort); esit(53, u.hedefPort); esit(q.size, u.yukUzunluk)
        dogru(DnsPaketi.soruAyristir(u.veri, u.yukBas, u.yukUzunluk) != null)
        val cevap = DnsPaketi.engelCevabi(DnsPaketi.soruAyristir(u.veri, u.yukBas, u.yukUzunluk)!!)
        val r = IpPaketi.udpCevabi(u, cevap)
        esit(28 + cevap.size, r.size); esit(r.size, u16(r, 2))
        esit(listOf<Byte>(10, 111, 222.toByte(), 2), r.copyOfRange(12, 16).toList())
        esit(listOf<Byte>(10, 111, 222.toByte(), 1), r.copyOfRange(16, 20).toList())
        esit(53, u16(r, 20)); esit(40000, u16(r, 22))
        esit(0, IpPaketi.saglama(r, 0, 20))                 // IP başlık toplamı doğru
        dogru(IpPaketi.udpSaglamaDogruMu(r), "UDP sağlama toplamı")
        dogru(r.copyOfRange(28, r.size).contentEquals(cevap))
    }
    test("ip: IPv6, TCP, parçalı ve kısa paketler reddedilir") {
        val p = ipSar(sorgu("ornek.com"))
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[0] = 0x60 }, p.size))
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[9] = 6 }, p.size))
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[6] = 0x20 }, p.size))            // MF
        esit(null, IpPaketi.udpAyristir(p, 20))
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[25] = 0xFF.toByte() }, p.size))  // UDP uzunluğu taşıyor
    }

    // ------------------------------------------------------------ kira / önbellek
    test("kira: PC etkin + bitiş geçmedi -> etkin; bitince kapanır, liste önbellekte kalır") {
        val h = EngelHali().pcUygula(bilgi(true, EngelNedeni.DERS, dk(10), "s1", "instagram.com"), t0)
        dogru(h.etkin(dk(5))); esit(dk(10), h.bitis(dk(5)))
        esit(setOf("instagram.com"), h.alanlar(dk(5)))
        dogru(!h.etkin(dk(10)), "bitiş anında kira biter")
        esit(setOf("instagram.com"), h.alanlar(dk(20)))      // önbellek liste: yerel liste yokken kullanılır
        esit(dk(10), h.sonrakiDegisim(t0))
    }
    test("kira: PC bitis vermezse varsayılan kira alınma anından sayılır") {
        val h = EngelHali().pcUygula(bilgi(true, EngelNedeni.ELLE, null), t0)
        dogru(h.etkin(dk(29))); dogru(!h.etkin(dk(30)))
    }
    test("kira: ders kirası telefondan kapatılamaz, PC elle kirası kapanır") {
        val ders = EngelHali().pcUygula(bilgi(true, EngelNedeni.DERS, dk(10)), t0).baslat(EngelNedeni.ELLE, null)
        dogru(ders.durdur().etkin(dk(1)), "PC ders kirası sürmeli")
        val elle = EngelHali().pcUygula(bilgi(true, EngelNedeni.ELLE, dk(10)), t0).baslat(EngelNedeni.ELLE, null)
        dogru(!elle.durdur().etkin(dk(1)))
        val nedensiz = EngelHali().pcUygula(bilgi(true, null, dk(10)), t0)
        dogru(nedensiz.durdur().etkin(dk(1)), "oturum bekleyen siteleri (neden yok) sürmeli")
    }
    test("kira: durdurulan PC elle kirası aynı önbellekten yeniden açılmaz, yeni cevap uygulanır") {
        val b = bilgi(true, EngelNedeni.ELLE, dk(10))
        val h = EngelHali().pcUygula(b, t0).durdur()
        dogru(h.ayniPcCevabiMi(b))
        dogru(!h.ayniPcCevabiMi(bilgi(true, EngelNedeni.ELLE, dk(12))))
    }
    test("yerel: elle süreli/süresiz, ders; bitiş ve süresiz önceliği") {
        val h = EngelHali().baslat(EngelNedeni.ELLE, dk(25))
        dogru(h.etkin(dk(24))); dogru(!h.etkin(dk(25))); esit(dk(25), h.bitis(t0))
        val s = h.baslat(EngelNedeni.DERS, null)
        esit(null, s.bitis(t0)); dogru(s.etkin(dk(500)))
        esit(null, s.temizle(dk(30)).elle)
        dogru(!s.durdur().etkin(t0))
        esit(null, EngelHali().bitis(t0))
    }
    test("liste: yerel liste esas; PC kirası sürerken PC listesi eklenir") {
        val h = EngelHali().pcUygula(bilgi(true, EngelNedeni.DERS, dk(10), "s1", "pc.com"), t0)
            .listeUygula(setOf("yerel.com"))
        esit(setOf("yerel.com", "pc.com"), h.alanlar(dk(1)))
        esit(setOf("yerel.com"), h.alanlar(dk(11)))
        esit(emptySet<String>(), EngelHali().listeUygula(emptySet()).alanlar(t0))
    }
    test("kayıt: hâl kalıcı kayda yazılıp aynen okunur; bozuk alanlar atılır") {
        val h = EngelHali(elle = YerelNeden(null), ders = YerelNeden(dk(50)))
            .pcUygula(bilgi(true, EngelNedeni.DERS, dk(10), "s9", "a.com", "b.com"), t0)
            .listeUygula(setOf("c.com"))
        esit(h, EngelHali.kayittan(h.kayda()))
        esit(EngelHali(), EngelHali.kayittan(emptyMap()))
        val bozuk = EngelHali.kayittan(mapOf("elle" to "dün", "ders" to "", "pc_alindi" to t0.toString(), "pc_bitis" to "x"))
        esit(null, bozuk.elle); esit(YerelNeden(null), bozuk.ders); esit(null, bozuk.pc)
        esit(EngelHali(), EngelHali.kayittan(EngelHali().kayda()))
    }
    test("durum: öncelik izin > başka VPN > özel DNS > hazır") {
        val h = EngelHali().baslat(EngelNedeni.ELLE, dk(25))
        esit(EngelDurumu.VpnIzniYok, durumHesapla(false, false, true, h, t0))
        esit(EngelDurumu.BaskaVpnAcik(engelBekliyor = true), durumHesapla(false, true, false, h, t0))
        esit(EngelDurumu.BaskaVpnAcik(), durumHesapla(false, true, false, EngelHali(), t0))
        esit(EngelDurumu.OzelDnsAcik, durumHesapla(true, false, true, h, t0))
        esit(EngelDurumu.BaskaVpnAcik(engelBekliyor = true), durumHesapla(true, true, false, h.baslat(EngelNedeni.ELLE, null), t0))
        esit(EngelDurumu.Hazir(false, null, baskaVpn = true), durumHesapla(true, true, false, EngelHali(), t0))
        esit(EngelDurumu.Hazir(true, dk(25), EngelNedeni.ELLE), durumHesapla(true, false, false, h, t0))
        esit(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), durumHesapla(true, false, false, h.baslat(EngelNedeni.DERS, null), t0))
        esit(EngelDurumu.Hazir(false, null), durumHesapla(true, false, false, h, dk(26)))
    }
    test("taze PC cevabı kirayı yeniler; telefonda kapatılan elle kira aynı cevapla açılmaz; ders kirası neden=DERS") {
        val bitissiz = EngelBilgisi(true, EngelNedeni.DERS, null, emptyList(), emptyList(), "5")
        val h = EngelHali().tazePcUygula(bitissiz, t0)
        dogru(!h.etkin(dk(31)), "30 dk kira")
        val yenilenen = h.tazePcUygula(bitissiz, dk(20))
        dogru(yenilenen.etkin(dk(31)), "taze cevap kirayı uzatmalı")
        dogru(yenilenen.dersSuruyor(dk(31)))
        esit(EngelNedeni.DERS, (durumHesapla(true, false, false, yenilenen, dk(31)) as EngelDurumu.Hazir).neden)
        val elle = EngelBilgisi(true, EngelNedeni.ELLE, dk(50), emptyList(), emptyList(), "6")
        val kapali = EngelHali().tazePcUygula(elle, t0).durdur(EngelNedeni.ELLE)
        dogru(!kapali.tazePcUygula(elle, dk(1)).etkin(dk(2)), "kapatılan elle kira aynı cevapla açılmamalı")
        dogru(kapali.tazePcUygula(elle.copy(surum = "7"), dk(1)).etkin(dk(2)), "yeni cevap uygulanmalı")
        dogru(!EngelHali().tazePcUygula(elle, t0).dersSuruyor(t0))
    }
    test("bildirim: saat yönelme eki") {
        esit("18:30'a", saatYonelme(18, 30)); esit("18:00'e", saatYonelme(18, 0))
        esit("12:00'ye", saatYonelme(12, 0)); esit("09:06'ya", saatYonelme(9, 6))
        esit("00:00'a", saatYonelme(0, 0)); esit("10:50'ye", saatYonelme(10, 50)); esit("21:40'a", saatYonelme(21, 40))
    }

    // ------------------------------------------------------------ güvenlik düzeltmeleri
    test("saat: aynı açılışta kayıtlı taban korunur, duvar saati değişse de şimdi değişmez") {
        val taban = GuvenliSaat.tabanSec(null, 5, 1_000, 1_700_000_000_000)
        val sonra = GuvenliSaat.tabanSec(taban, 5, 61_000, 1_700_000_000_000 + 7_200_000)   // saat 2 sa ileri
        esit(taban, sonra)
        esit(1_700_000_060_000, sonra.simdiMs(61_000))
    }
    test("saat: yeniden açılışta (sayaç ya da geçen süre geri) taban yenilenir") {
        val taban = SaatTabani(1_000_000, 50_000, 5)
        esit(SaatTabani(9_000_000, 1_000, 6), GuvenliSaat.tabanSec(taban, 6, 1_000, 9_000_000))
        esit(SaatTabani(9_000_000, 1_000, -1), GuvenliSaat.tabanSec(taban.copy(acilis = -1), -1, 1_000, 9_000_000))
    }
    test("saat: duvar saatli bitiş güvenli çerçeveye kaydırılır") {
        esit(dk(25 - 60), GuvenliSaat.cerceveyeCevir(dk(25), t0, dk(-60)))
        esit(null, GuvenliSaat.cerceveyeCevir(null, t0, t0))
    }
    test("kira: saat ileri alınsa da güvenli saatle kira sürer") {
        val taban = GuvenliSaat.tabanSec(null, 1, 0, t0.toInstant().toEpochMilli())
        val h = EngelHali().pcUygula(bilgi(true, EngelNedeni.DERS, dk(10)), t0)
        val guvenli = GuvenliSaat.zaman(taban.simdiMs(5 * 60_000L), t0.offset)   // gerçekte 5 dk geçti
        dogru(h.etkin(guvenli)); dogru(!h.etkin(dk(120)), "duvar saati kullanılsaydı biterdi")
        esit(h, h.temizle(guvenli))
    }
    test("durdur(neden): ders bitince elle ve PC elle kirası kalır") {
        val h = EngelHali().pcUygula(bilgi(true, EngelNedeni.ELLE, dk(10)), t0)
            .baslat(EngelNedeni.ELLE, dk(25)).baslat(EngelNedeni.DERS, null)
        val d = h.durdur(EngelNedeni.DERS)
        esit(null, d.ders); esit(YerelNeden(dk(25)), d.elle); dogru(d.pc!!.etkin)
        val e = h.durdur(EngelNedeni.ELLE)
        esit(null, e.elle); esit(YerelNeden(null), e.ders); dogru(!e.pc!!.etkin)
        val dersKirasi = EngelHali().pcUygula(bilgi(true, EngelNedeni.DERS, dk(10)), t0)
        dogru(dersKirasi.durdur(EngelNedeni.ELLE).etkin(t0)); dogru(dersKirasi.durdur(EngelNedeni.DERS).etkin(t0))
    }
    test("dns: kesik cevap TC=1, kayıt yok; 1232 bayta dek sorgu kabul") {
        val s = DnsPaketi.soruAyristir(sorgu("ornek.com"))!!
        val k = DnsPaketi.kesikCevap(s)
        esit(0x8380, u16(k, 2)); esit(0, u16(k, 6)); esit(sorgu("ornek.com").size, k.size)
        val edns = sorgu("ornek.com").also { it[11] = 1 } + ByteArray(1000).also { it[2] = 41 }   // ar=1, uzun OPT
        dogru(DnsPaketi.soruAyristir(edns) != null, "${edns.size} bayt reddedildi")
        esit(null, DnsPaketi.soruAyristir(ByteArray(1233).also { System.arraycopy(sorgu("a.com"), 0, it, 0, 23) }))
    }
    test("tcp: SYN -> RST|ACK, ters yön, ack = sıra+1, sağlama toplamları doğru") {
        val p = ByteArray(40)
        p[0] = 0x45; p[3] = 40; p[8] = 64; p[9] = 6
        byteArrayOf(10, 111, 222.toByte(), 1).copyInto(p, 12); byteArrayOf(10, 111, 222.toByte(), 2).copyInto(p, 16)
        p[20] = 0x9C.toByte(); p[21] = 0x40; p[23] = 53
        byteArrayOf(0xFF.toByte(), 0xFF.toByte(), 0xFF.toByte(), 0xFF.toByte()).copyInto(p, 24)   // sıra taşar
        p[32] = 0x50; p[33] = 0x02
        val syn = IpPaketi.tcpSynAyristir(p, 40) ?: error("SYN ayrıştırılamadı")
        esit(53, syn.hedefPort); esit(40000, syn.kaynakPort)
        val r = IpPaketi.tcpRst(syn)
        esit(0, IpPaketi.saglama(r, 0, 20)); esit(53, u16(r, 20)); esit(40000, u16(r, 22))
        esit(0, u16(r, 28)); esit(0, u16(r, 30)); esit(0x14, r[33].toInt())
        var t = 0; for (i in 12 until 20 step 2) t += u16(r, i)
        esit(0, IpPaketi.saglama(r, 20, 20, t + 6 + 20))
        esit(null, IpPaketi.tcpSynAyristir(p.copyOf().also { it[33] = 0x12 }, 40))          // SYN+ACK
        esit(null, IpPaketi.tcpSynAyristir(ipSar(sorgu("a.com")), 51))                     // UDP
    }
    test("fuzz (sabit tohum): ayrıştırıcılar rastgele ve bozulmuş paketlerde istisna atmaz, sınır aşmaz") {
        val r = java.util.Random(20261207L)
        val tohumlar = listOf(sorgu("www.ornek.com"), sorgu("a.b.c.d.e", DnsPaketi.TUR_AAAA), ipSar(sorgu("x.com")))
        repeat(20_000) { n ->
            val b = if (n % 2 == 0) ByteArray(r.nextInt(1400)).also { r.nextBytes(it) } else {
                tohumlar[r.nextInt(tohumlar.size)].copyOf().also { c ->
                    repeat(1 + r.nextInt(6)) { c[r.nextInt(c.size)] = r.nextInt(256).toByte() }
                }.let { c -> if (r.nextBoolean()) c.copyOf(r.nextInt(c.size + 1)) else c }
            }
            val uz = if (b.isEmpty()) 0 else r.nextInt(b.size + 1)
            DnsPaketi.soruAyristir(b)?.let { s ->
                dogru(s.ad.length <= 253, "ad uzun"); DnsPaketi.engelCevabi(s); DnsPaketi.kesikCevap(s)
            }
            IpPaketi.udpAyristir(b, uz)?.let { u ->
                dogru(u.yukBas + u.yukUzunluk <= u.veri.size, "yük sınırı")
                DnsPaketi.soruAyristir(u.veri, u.yukBas, u.yukUzunluk)
                dogru(IpPaketi.udpSaglamaDogruMu(IpPaketi.udpCevabi(u, ByteArray(r.nextInt(64)))))
            }
            IpPaketi.tcpSynAyristir(b, uz)?.let { IpPaketi.tcpRst(it) }
            AlanKumesi.kur(listOf(String(b, Charsets.ISO_8859_1)))
        }
    }
}
