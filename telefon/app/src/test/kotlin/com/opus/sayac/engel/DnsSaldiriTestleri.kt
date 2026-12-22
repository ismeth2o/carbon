package com.opus.sayac.engel

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test

/*
 * 5. güvenlik turu (2026-12-11): VPN'in DNS süzgecine telefondaki bir uygulamanın (ya da engeli atlatmaya çalışan
 * kullanıcının) gönderebileceği tuhaf sorgular. Kural: ayrıştırılamayan sorgu İLETİLMEZ (null), engelli ad hangi
 * biçimde sorulursa sorulsun engel cevabı alır ve engel cevabı hiçbir zaman gerçek bir adres taşımaz.
 * TestKosucu.main çağırır.
 */

/** Tek sorulu DNS sorgusu; [etiketler] ham bayt etiketleri (nokta içeren etiket denemesi için). */
private fun hamSorgu(
    etiketler: List<ByteArray>, tur: Int = DnsPaketi.TUR_A, sinif: Int = DnsPaketi.SINIF_IN,
    bayrak: Int = 0x0100, qd: Int = 1, an: Int = 0, ns: Int = 0, ar: Int = 0, kimlik: Int = 0x4242,
): ByteArray {
    val ad = etiketler.flatMap { e -> listOf(e.size.toByte()) + e.toList() } + 0.toByte()
    return byteArrayOf(
        (kimlik shr 8).toByte(), kimlik.toByte(), (bayrak shr 8).toByte(), bayrak.toByte(),
        (qd shr 8).toByte(), qd.toByte(), (an shr 8).toByte(), an.toByte(), (ns shr 8).toByte(), ns.toByte(),
        (ar shr 8).toByte(), ar.toByte(),
    ) + ad.toByteArray() + byteArrayOf((tur shr 8).toByte(), tur.toByte(), (sinif shr 8).toByte(), sinif.toByte())
}

private fun sorguAd(ad: String, tur: Int = DnsPaketi.TUR_A, sinif: Int = DnsPaketi.SINIF_IN, bayrak: Int = 0x0100,
                    an: Int = 0, ns: Int = 0, ar: Int = 0) =
    hamSorgu(ad.split('.').map { it.toByteArray(Charsets.ISO_8859_1) }, tur, sinif, bayrak, an = an, ns = ns, ar = ar)

private fun u16(b: ByteArray, i: Int) = ((b[i].toInt() and 0xFF) shl 8) or (b[i + 1].toInt() and 0xFF)

/** Engel cevabındaki tüm A/AAAA kayıtlarının verisi sıfır mı (gerçek adres sızmaz). */
private fun hepSifir(cevap: ByteArray, soruUz: Int): Boolean {
    var i = 12 + soruUz
    repeat(u16(cevap, 6)) {
        val vu = u16(cevap, i + 10)
        if ((i + 12 until i + 12 + vu).any { cevap[it].toInt() != 0 }) return false
        i += 12 + vu
    }
    return i == cevap.size
}

fun dnsSaldiriTestleri() {
    val kume = AlanKumesi.kur(listOf("youtube.com", "instagram.com"))

    test("dns saldırı: engel sürerken tarayıcının şifreli DNS'i ve Firefox işaret alanı kapanır, engel yokken açık") {
        for (ad in listOf("chrome.cloudflare-dns.com", "mozilla.cloudflare-dns.com", "dns.google", "dns.google.",
                "DNS.Quad9.net", "abc123.dns.nextdns.io", "use-application-dns.net", "eu.sec-tunnel.com")) {
            dogru(kume.engelliYaDaKacisMi(ad), "kaçış yolu engellenmeli: $ad")
            dogru(!AlanKumesi.BOS.engelliYaDaKacisMi(ad), "engel yokken dokunulmamalı: $ad")
        }
        for (ad in listOf("google.com", "www.cloudflare.com", "cloudflare.net", "wikipedia.org")) {
            dogru(!kume.engelliYaDaKacisMi(ad), "olağan alan açık kalmalı: $ad")
        }
        dogru(kume.engelliYaDaKacisMi("m.youtube.com"), "engelli alan yine engelli")
    }

    test("dns saldırı: standart dışı işlem kodları (IQUERY/STATUS/NOTIFY/UPDATE) iletilmez") {
        for (opcode in listOf(1, 2, 4, 5, 15)) {
            esit(null, DnsPaketi.soruAyristir(sorguAd("youtube.com", bayrak = 0x0100 or (opcode shl 11))))
        }
    }
    test("dns saldırı: cevap kılığında sorgu (QR=1) ve fazladan kayıt bölümleri iletilmez") {
        esit(null, DnsPaketi.soruAyristir(sorguAd("example.org", bayrak = 0x8180)))
        esit(null, DnsPaketi.soruAyristir(sorguAd("example.org", an = 1)))
        esit(null, DnsPaketi.soruAyristir(sorguAd("example.org", ns = 1)))
        esit(null, DnsPaketi.soruAyristir(sorguAd("example.org", ar = 2)))
        dogru(DnsPaketi.soruAyristir(sorguAd("example.org", ar = 1)) != null, "EDNS (ARCOUNT=1) kabul edilmeli")
    }
    test("dns saldırı: soruda sıkıştırma göstericisi / kendine dönen gösterici iletilmez, döngü yok") {
        val q = sorguAd("youtube.com")
        // "youtube" etiketinin yerine kendini gösteren C0 0C (12. bayt): sonsuz döngü denemesi
        val dongu = q.copyOf().also { it[12] = 0xC0.toByte(); it[13] = 0x0C }
        esit(null, DnsPaketi.soruAyristir(dongu))
        val ikinci = hamSorgu(listOf("www".toByteArray())).let { b ->
            b.copyOfRange(0, 16) + byteArrayOf(0xC0.toByte(), 0x0C, 0, 1, 0, 1)
        }
        esit(null, DnsPaketi.soruAyristir(ikinci))
    }
    test("dns saldırı: noktalı tek etiket ve büyük harf engeli atlatamaz") {
        val tek = DnsPaketi.soruAyristir(hamSorgu(listOf("youtube.com".toByteArray()))) ?: error("ayrıştırılamadı")
        dogru(kume.engelliMi(tek.ad), "noktalı tek etiket '${tek.ad}' engelden kaçtı")
        val buyuk = DnsPaketi.soruAyristir(sorguAd("WwW.YouTube.COM")) ?: error("ayrıştırılamadı")
        dogru(kume.engelliMi(buyuk.ad), buyuk.ad)
        val m = DnsPaketi.soruAyristir(sorguAd("m.youtube.com")) ?: error("ayrıştırılamadı")
        dogru(kume.engelliMi(m.ad))
    }
    test("dns saldırı: 255 baytı aşan ad ve EN_FAZLA_SORGU'yu aşan paket iletilmez") {
        val uzun = List(5) { "a".repeat(60) }.joinToString(".") + ".com"
        esit(null, DnsPaketi.soruAyristir(sorguAd(uzun)))
        val q = sorguAd("example.org")
        esit(null, DnsPaketi.soruAyristir(q + ByteArray(DnsPaketi.EN_FAZLA_SORGU - q.size + 1)))
    }
    test("dns saldırı: sondaki çöp bayt adı değiştirmez, engel cevabına taşınmaz") {
        val q = sorguAd("youtube.com") + "x.evil.example".toByteArray()
        val s = DnsPaketi.soruAyristir(q) ?: error("ayrıştırılamadı")
        esit("youtube.com", s.ad)
        dogru(kume.engelliMi(s.ad))
        val c = DnsPaketi.engelCevabi(s)
        dogru(!String(c, Charsets.ISO_8859_1).contains("evil"), "çöp bayt cevaba yansıdı")
    }
    test("dns saldırı: engelli adın her türü/sınıfı için cevap gerçek adres taşımaz") {
        for (tur in listOf(DnsPaketi.TUR_A, DnsPaketi.TUR_AAAA, 5, 15, 16, 33, 64, 65, 255)) {
            for (sinif in listOf(DnsPaketi.SINIF_IN, 3, 255)) {
                val s = DnsPaketi.soruAyristir(sorguAd("youtube.com", tur, sinif)) ?: error("ayrıştırılamadı $tur/$sinif")
                val c = DnsPaketi.engelCevabi(s)
                dogru(c[3].toInt() and 0x0F == 0, "rcode")
                dogru(hepSifir(c, s.soru.size), "tür $tur sınıf $sinif cevabında sıfır olmayan veri")
                val beklenenKayit = if (sinif == DnsPaketi.SINIF_IN && (tur == DnsPaketi.TUR_A || tur == DnsPaketi.TUR_AAAA)) 1 else 0
                esit(beklenenKayit, u16(c, 6))
            }
        }
    }
    test("dns saldırı: üst DNS cevabı yalnız aynı kimlik ve QR=1 ile kabul") {
        val s = DnsPaketi.soruAyristir(sorguAd("example.org")) ?: error("ayrıştırılamadı")
        val dogruCevap = sorguAd("example.org", bayrak = 0x8180)
        dogru(DnsPaketi.cevapUyarMi(s, dogruCevap, dogruCevap.size))
        dogru(!DnsPaketi.cevapUyarMi(s, sorguAd("example.org"), dogruCevap.size), "QR=0 kabul edildi")
        val baskaKimlik = dogruCevap.copyOf().also { it[1] = 0x43 }
        dogru(!DnsPaketi.cevapUyarMi(s, baskaKimlik, baskaKimlik.size), "başka kimlik kabul edildi")
        dogru(!DnsPaketi.cevapUyarMi(s, dogruCevap, 11), "kısa cevap kabul edildi")
    }
    test("dns saldırı: IP seçenekli (IHL>5) paketin cevabı adresleri doğru çevirir, IPv6 yok sayılır") {
        val yuk = sorguAd("youtube.com")
        val ihl = 24
        val p = ByteArray(ihl + 8 + yuk.size)
        p[0] = (0x40 or (ihl / 4)).toByte(); p[2] = (p.size shr 8).toByte(); p[3] = p.size.toByte(); p[8] = 64; p[9] = 17
        byteArrayOf(10, 111, 222.toByte(), 1).copyInto(p, 12)
        byteArrayOf(10, 111, 222.toByte(), 2).copyInto(p, 16)
        p[ihl] = (40000 shr 8).toByte(); p[ihl + 1] = 40000.toByte(); p[ihl + 3] = 53
        p[ihl + 4] = ((8 + yuk.size) shr 8).toByte(); p[ihl + 5] = (8 + yuk.size).toByte()
        yuk.copyInto(p, ihl + 8)
        val u = IpPaketi.udpAyristir(p, p.size) ?: error("ayrıştırılamadı")
        val s = DnsPaketi.soruAyristir(u.veri, u.yukBas, u.yukUzunluk) ?: error("soru yok")
        val c = IpPaketi.udpCevabi(u, DnsPaketi.engelCevabi(s))
        esit(listOf<Byte>(10, 111, 222.toByte(), 2), c.copyOfRange(12, 16).toList())
        esit(listOf<Byte>(10, 111, 222.toByte(), 1), c.copyOfRange(16, 20).toList())
        esit(40000, u16(c, 22))
        dogru(IpPaketi.udpSaglamaDogruMu(c))
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[0] = 0x60 }, p.size))
    }
}
