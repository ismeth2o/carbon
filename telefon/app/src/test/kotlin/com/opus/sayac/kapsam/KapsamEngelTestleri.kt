package com.opus.sayac.kapsam

import com.opus.sayac.dogru
import com.opus.sayac.engel.AlanKumesi
import com.opus.sayac.engel.AlanKurallari
import com.opus.sayac.engel.BaglantiKorumasi
import com.opus.sayac.engel.DnsPaketi
import com.opus.sayac.engel.EngelHali
import com.opus.sayac.engel.GuvenliSaat
import com.opus.sayac.engel.IcerikEylemi
import com.opus.sayac.engel.IcerikKurali
import com.opus.sayac.engel.IpPaketi
import com.opus.sayac.engel.KalanSure
import com.opus.sayac.engel.PcKirasi
import com.opus.sayac.engel.PencereDurumu
import com.opus.sayac.engel.SaatTabani
import com.opus.sayac.engel.UygulamaIciKurallar
import com.opus.sayac.engel.YerelNeden
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.engel.CihazHali
import com.opus.sayac.ui.engel.KurulumUyarisi
import com.opus.sayac.ui.engel.bugunDurdurGorunur
import com.opus.sayac.ui.engel.engelAyarMetni
import com.opus.sayac.ui.engel.engelKartMetni
import com.opus.sayac.ui.engel.engelListesi
import com.opus.sayac.ui.engel.kurulumUyarisi
import com.opus.sayac.ui.engel.suresizMetni
import com.opus.sayac.ui.engel.telefonAlanlari
import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.AktifPencere
import com.opus.sayac.veri.BaglantiEngeli
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelGrubu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelSitesi
import com.opus.sayac.veri.SiteHedefi
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSatiri
import com.opus.sayac.veri.TakvimSurumu
import java.time.Duration
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.Locale

/*
 * 20 Aralık bağımsız inceleme: daha önce testi olmayan davranışlar için kapsam testleri.
 * Engel alanı: engel kararı (EngelHali / PcKirasi), alan kuralları, DNS / IP paketleri, bağlantı koruması, güvenli
 * saat, uygulama içi kurallar, saatli engel (takvim) metin ve sürüm kuralları, acil hak görünürlüğü, engel metinleri.
 * engel/, asama3/ ve ui/ altındaki testlerde zaten sınanan davranışlar burada yinelenmez.
 */

/** Açıklamalı eşitlik (koşucunun `esit`i mesaj almaz). */
private fun <T> esit(beklenen: T, gercek: T, mesaj: String) {
    if (beklenen != gercek) throw AssertionError("$mesaj: beklenen <$beklenen>, gelen <$gercek>")
}

private val T0 = OffsetDateTime.parse("2026-12-07T10:00:00+03:00")        // 7 Aralık 2026 Pazartesi
private fun dk(n: Long) = T0.plusMinutes(n)
private const val DK = 60_000L

private fun bilgi(etkin: Boolean, neden: EngelNedeni?, bitis: OffsetDateTime?, surum: String = "s1", vararg alan: String) =
    EngelBilgisi(etkin, neden, bitis, listOf(EngelSitesi("Site", alan.toList(), null)), emptyList(), surum)

/** Takvim yardımcıları: 2026-12-09 Çarşamba (gün 2), ofset +03:00. */
private const val CRS = 2
private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format(Locale.ROOT, "2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun p(g: Int, b: Int, e: Int) = TakvimPenceresi(g, b, e)
private fun cizelge(vararg s: TakvimSurumu, acil: AcilHak? = null, izin: Boolean = false) =
    TakvimCizelgesi(180, s.toList(), "0123456789abcdef", izin, acil)

/** Tek sorulu DNS sorgusu; [bayrak] 0x0100: RD=1. Boş ad: kök (tek sıfır bayt). */
private fun sorgu(ad: String, tur: Int = DnsPaketi.TUR_A, kimlik: Int = 0x1234, bayrak: Int = 0x0100): ByteArray {
    val govde = if (ad.isEmpty()) listOf(0.toByte())
    else ad.split('.').flatMap { e -> listOf(e.length.toByte()) + e.toByteArray().toList() } + 0.toByte()
    return byteArrayOf((kimlik shr 8).toByte(), kimlik.toByte(), (bayrak shr 8).toByte(), bayrak.toByte(), 0, 1, 0, 0, 0, 0, 0, 0) +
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

fun kapsamEngelTestleri() {
    engelKarariTestleri()
    alanTestleri()
    paketTestleri()
    sureTestleri()
    uygulamaIciTestleri()
    takvimTestleri()
    metinTestleri()
}

// ==================================================================== engel kararı (EngelHali / PcKirasi)
private fun engelKarariTestleri() {
    test("engel kapsam: etkin olmayan PC kirasının bitişi yok; telefondan yalnız ELLE kirası kapanır") {
        val kapali = PcKirasi(false, EngelNedeni.DERS, dk(10), emptySet(), "s", T0)
        esit(null, kapali.kiraBitisi()); dogru(!kapali.suruyor(T0))
        val bitissiz = PcKirasi(true, EngelNedeni.ELLE, null, emptySet(), "s", T0)
        esit(Duration.ofMinutes(30), PcKirasi.VARSAYILAN_KIRA)
        esit(T0.plusMinutes(30), bitissiz.kiraBitisi())
        dogru(bitissiz.telefondanKapanir)
        for (n in listOf(EngelNedeni.DERS, EngelNedeni.TAKVIM, null)) dogru(!bitissiz.copy(neden = n).telefondanKapanir, "$n kapanmamalı")
        // PC bitiş verirse varsayılan 30 dk kullanılmaz: 2 saatlik kira 2 saat sürer
        val uzun = bitissiz.copy(bitis = dk(120))
        dogru(uzun.suruyor(dk(119))); dogru(!uzun.suruyor(dk(120)))
    }
    test("engel kapsam: elle + ders birlikte: neden DERS, bitiş en geç olan; ders durunca elle kalır") {
        val h = EngelHali().baslat(EngelNedeni.ELLE, dk(25)).baslat(EngelNedeni.DERS, dk(60))
        esit(EngelNedeni.DERS, h.gosterilenNeden(dk(1))); esit(dk(60), h.bitis(dk(1)))
        esit(dk(60), h.bitis(dk(30)), "elle bitti, ders sürüyor")
        val d = h.durdur(EngelNedeni.DERS)
        esit(EngelNedeni.ELLE, d.gosterilenNeden(dk(1))); esit(dk(25), d.bitis(dk(1)))
        esit(null, d.gosterilenNeden(dk(25)))
    }
    test("engel kapsam: gösterilen neden önceliği DERS > TAKVIM > ELLE; bitiş pencere ile elle bitişinin geçi") {
        val pzt9_12 = cizelge(TakvimSurumu(T0.minusDays(7).toEpochSecond(), listOf(p(0, 540, 720))))
        val t = EngelHali(takvim = pzt9_12)
        esit(EngelNedeni.TAKVIM, t.gosterilenNeden(T0))
        esit(EngelNedeni.TAKVIM, t.baslat(EngelNedeni.ELLE, null).gosterilenNeden(T0), "takvim elleden önce")
        esit(EngelNedeni.DERS, t.baslat(EngelNedeni.DERS, null).gosterilenNeden(T0), "ders takvimden önce")
        esit(null, t.baslat(EngelNedeni.ELLE, null).bitis(T0), "süresiz elle: bitiş yok")
        esit(T0.withHour(13), t.baslat(EngelNedeni.ELLE, T0.withHour(13)).bitis(T0))
        esit(T0.withHour(12), t.baslat(EngelNedeni.ELLE, dk(30)).bitis(T0), "pencere sonu daha geç")
        esit(EngelNedeni.ELLE, t.baslat(EngelNedeni.ELLE, T0.withHour(13)).gosterilenNeden(T0.withHour(12)), "pencere bitince elle")
    }
    test("engel kapsam: nedensiz PC kirası (oturum bekleyen siteler) ders sayılır, PC elle kirası sayılmaz") {
        val nedensiz = EngelHali().pcUygula(bilgi(true, null, dk(10)), T0)
        dogru(nedensiz.dersSuruyor(dk(1))); esit(EngelNedeni.DERS, nedensiz.gosterilenNeden(dk(1)))
        dogru(!nedensiz.dersSuruyor(dk(10)))
        val elle = EngelHali().pcUygula(bilgi(true, EngelNedeni.ELLE, dk(10)), T0)
        dogru(!elle.dersSuruyor(dk(1))); esit(EngelNedeni.ELLE, elle.gosterilenNeden(dk(1)))
    }
    test("engel kapsam: sonraki değişim en yakın gelecek bitiştir, geçmiş bitişler atlanır") {
        val h = EngelHali().baslat(EngelNedeni.ELLE, dk(25)).baslat(EngelNedeni.DERS, dk(10))
            .pcUygula(bilgi(true, EngelNedeni.ELLE, dk(40)), T0)
        esit(dk(10), h.sonrakiDegisim(T0))
        esit(dk(25), h.sonrakiDegisim(dk(10)))
        esit(dk(40), h.sonrakiDegisim(dk(30)))
        esit(null, h.sonrakiDegisim(dk(40)))
        esit(null, EngelHali().baslat(EngelNedeni.ELLE, null).sonrakiDegisim(T0), "süresiz engelde zamanlayıcı yok")
    }
    test("engel kapsam: temizle yalnız süresi dolan yerel nedeni atar; süresiz ders, PC kirası ve liste kalır") {
        val h = EngelHali(elle = YerelNeden(dk(5)), ders = YerelNeden(null), yerelListe = setOf("a.com"))
            .pcUygula(bilgi(true, EngelNedeni.DERS, dk(3), "s1", "pc.com"), T0)
        val t = h.temizle(dk(10))
        esit(null, t.elle); esit(YerelNeden(null), t.ders); esit(h.pc, t.pc); esit(setOf("a.com"), t.yerelListe)
        esit(setOf("a.com"), t.alanlar(dk(10)))
    }
    test("engel kapsam: PC listesi siteler boyunca sırayla tekilleşir; yerel liste dışarıdan değiştirilemez") {
        val b = EngelBilgisi(true, EngelNedeni.DERS, dk(10), listOf(EngelSitesi("A", listOf("a.com", "b.com"), null),
            EngelSitesi("B", listOf("b.com", "c.com"), "g")), emptyList(), "s")
        esit(listOf("a.com", "b.com", "c.com"), EngelHali().pcUygula(b, T0).pc!!.alanlar.toList())
        val m = mutableSetOf("x.com")
        val h = EngelHali().listeUygula(m)
        m.add("y.com")
        esit(setOf("x.com"), h.yerelListe)
    }
    test("engel kapsam: kayıt: boş yerel liste boş kalır (PC listesine düşmez); nedensiz bitişsiz kira ve ders sonu gidip gelir") {
        val b = EngelBilgisi(true, null, null, listOf(EngelSitesi("S", listOf("pc.com"), null)), emptyList(), "s3", dersSonu = dk(45))
        val h = EngelHali(yerelListe = emptySet()).pcUygula(b, T0)
        val geri = EngelHali.kayittan(h.kayda())
        esit(h, geri)
        esit(emptySet<String>(), geri.yerelListe)
        esit(setOf("pc.com"), geri.alanlar(dk(1)), "kira sürerken PC listesi eklenir")
        esit(emptySet<String>(), geri.alanlar(dk(31)), "kira bitince boş yerel liste esas")
        esit(null, EngelHali.kayittan(h.kayda() + ("pc_neden" to "BILINMEYEN")).pc!!.neden)
        val bozukSon = EngelHali.kayittan(h.kayda() + ("pc_ders_sonu" to "dün")).pc!!
        esit(null, bozukSon.dersSonu); esit("s3", bozukSon.surum)
    }
    test("engel kapsam: bağlantı koruması kira bitince PC listesini tutar, telefondan kapanmaz; görünümü yalnız sürerken") {
        val b = EngelBilgisi(true, EngelNedeni.DERS, dk(3), listOf(EngelSitesi("S", listOf("pc.com"), null)), emptyList(), "1",
            dersSonu = dk(60))
        val h = EngelHali(yerelListe = setOf("yerel.com"), dersKoruma = dk(60)).pcUygula(b, T0)
        dogru(h.etkin(dk(10))); dogru(h.dersSuruyor(dk(10)))
        esit(setOf("yerel.com", "pc.com"), h.alanlar(dk(10)))
        dogru(h.durdur().etkin(dk(10)), "anahtar bağlantı korumasını kapatmamalı")
        esit(BaglantiEngeli(dk(60), dk(3), dk(60)), h.baglantiGorunumu(dk(10)))
        esit(null, h.baglantiGorunumu(dk(60)))
        dogru(!h.etkin(dk(60))); esit(setOf("yerel.com"), h.alanlar(dk(60)))
        val elle = EngelHali(dersKoruma = dk(60)).pcUygula(bilgi(true, EngelNedeni.ELLE, dk(3)), T0)
        esit(BaglantiEngeli(dk(60), null, null), elle.baglantiGorunumu(dk(1)), "PC kirası ders değilse kira/ders sonu yok")
    }
}

// ==================================================================== alan kuralları
private fun alanTestleri() {
    test("engel kapsam: adres normalleştirme şema, yol, sorgu, parça, port, sondaki nokta ve büyük İ'yi temizler") {
        esit("ornek.com", AlanKurallari.normalize("  HTTPS://Ornek.COM./yol?q=1#x "))
        esit("ornek.com", AlanKurallari.normalize("ftp://ornek.com:21"))
        esit("ornek.com", AlanKurallari.normalize("ornek.com?x=1"))
        esit("ornek.com", AlanKurallari.normalize("ornek.com#parca"))
        esit("instagram.com", AlanKurallari.normalize("İNSTAGRAM.com"))
        val idn = AlanKurallari.normalize("ÇİÇEK.com") ?: error("IDN reddedildi")
        dogru(idn.startsWith("xn--") && idn.endsWith(".com"), idn)
    }
    test("engel kapsam: bozuk adres normalleşmez (boş, boşluk, uzun, @, *, \\, IPv6, boş/harfli port, geçersiz punycode)") {
        for (m in listOf("", "   ", "...", "a .com", "x".repeat(301), "kisi@ornek.com", "*.ornek.com", "a\\b.com", "[::1]",
            "ornek.com:", "ornek.com:8o", "ç".repeat(70) + ".com")) {
            esit(null, AlanKurallari.normalize(m), "'${m.take(20)}' reddedilmeli")
        }
    }
    test("engel kapsam: engellenebilir ad: etiket/TLD/uzunluk sınırları") {
        esit(null, AlanKurallari.engellenebilir("ornek"), "tek etiket")
        esit(null, AlanKurallari.engellenebilir("10.0.0.1")); esit(null, AlanKurallari.engellenebilir("1.2.3"))
        esit(null, AlanKurallari.engellenebilir("-ornek.com")); esit(null, AlanKurallari.engellenebilir("ornek-.com"))
        esit("or-nek.com", AlanKurallari.engellenebilir("or-nek.com"))
        esit("a".repeat(63) + ".com", AlanKurallari.engellenebilir("a".repeat(63) + ".com"))
        esit(null, AlanKurallari.engellenebilir("a".repeat(64) + ".com"))
        esit(null, AlanKurallari.engellenebilir("ornek.c")); esit(null, AlanKurallari.engellenebilir("ornek.123"))
        esit("ornek.xn--p1ai", AlanKurallari.engellenebilir("ornek.xn--p1ai"))
        esit(null, AlanKurallari.engellenebilir("alt_cizgi.com")); esit(null, AlanKurallari.engellenebilir("a:b:c"))
        val ad253 = listOf("a".repeat(63), "b".repeat(63), "c".repeat(63), "d".repeat(61)).joinToString(".")
        esit(253, ad253.length); esit(ad253, AlanKurallari.engellenebilir(ad253))
        esit(null, AlanKurallari.engellenebilir(ad253 + "d"), "254 karakter")
    }
    test("engel kapsam: korumalı ve paylaşılan sonekler alt alanlarıyla korunur, benzer ad ve izinli alt alan engellenebilir") {
        dogru(AlanKurallari.korumaliMi("login.microsoftonline.com"))
        esit(null, AlanKurallari.engellenebilir("login.microsoftonline.com"))
        esit("notmicrosoft.com", AlanKurallari.engellenebilir("notmicrosoft.com"))
        esit(null, AlanKurallari.engellenebilir("tr.pool.ntp.org"))
        esit(null, AlanKurallari.engellenebilir("accounts.google.com"))
        esit(null, AlanKurallari.engellenebilir("ggpht.com")); esit(null, AlanKurallari.engellenebilir("x.ggpht.com"))
        esit("yt3.ggpht.com", AlanKurallari.engellenebilir("yt3.ggpht.com"))
        esit("youtube.googleapis.com", AlanKurallari.engellenebilir("youtube.googleapis.com"))
        dogru(!AlanKurallari.paylasilanMi("youtubei.googleapis.com")); dogru(AlanKurallari.paylasilanMi("cdn.fbcdn.net"))
    }
    test("engel kapsam: Firefox işaret alanı yalnız kendisi; DNS kaçış sonekleri alt alanlarıyla, büyük harf ve sondaki noktayla") {
        dogru(AlanKurallari.firefoxIsaretiMi("USE-APPLICATION-DNS.NET."))
        dogru(!AlanKurallari.firefoxIsaretiMi("x.use-application-dns.net"))
        dogru(AlanKurallari.dnsKacisiMi("chrome.cloudflare-dns.com")); dogru(AlanKurallari.dnsKacisiMi("DNS.GOOGLE."))
        dogru(AlanKurallari.dnsKacisiMi("abc123.nextdns.io"))
        dogru(!AlanKurallari.dnsKacisiMi("notdns.google")); dogru(!AlanKurallari.dnsKacisiMi("dns.google.com"))
    }
    test("engel kapsam: alan kümesi 5000 alanla sınırlı, aynı ad tek kez, geçerli ad yoksa boş küme") {
        val cok = AlanKumesi.kur((0 until 5100).map { "site$it.com" })
        esit(AlanKumesi.EN_FAZLA, cok.boyut)
        dogru(cok.engelliMi("site4999.com")); dogru(!cok.engelliMi("site5000.com"), "sınır dışı alan eklenmez")
        dogru(AlanKumesi.kur(listOf("google.com", "1.2.3.4", "")) === AlanKumesi.BOS)
        esit(1, AlanKumesi.kur(listOf("A.com", "a.com.", "https://a.com/x")).boyut)
        dogru(!AlanKumesi.BOS.engelliMi("a.com"))
        dogru(AlanKumesi.kur(listOf("tiktok.com")).engelliMi("www.tiktok.com.."), "sondaki noktalar atılır")
    }
}

// ==================================================================== DNS / IP paketleri
private fun paketTestleri() {
    test("engel kapsam: dns yok cevabı (NXDOMAIN) kimlik ve soruyu yankılar, kayıt taşımaz") {
        val s = DnsPaketi.soruAyristir(sorgu("use-application-dns.net"))!!
        val y = DnsPaketi.yokCevabi(s)
        esit(0x1234, u16(y, 0)); esit(0x8183, u16(y, 2))
        esit(1, u16(y, 4)); esit(0, u16(y, 6)); esit(0, u16(y, 8)); esit(0, u16(y, 10))
        esit(12 + s.soru.size, y.size)
        dogru(y.copyOfRange(12, y.size).contentEquals(s.soru))
    }
    test("engel kapsam: dns cevabı RD bitini sorgudan alır (RD=0 sorguya RD=0 cevap), RA hep açık") {
        val s0 = DnsPaketi.soruAyristir(sorgu("ornek.com", bayrak = 0))!!
        esit(0x8080, u16(DnsPaketi.engelCevabi(s0), 2))
        esit(0x8082, u16(DnsPaketi.hataCevabi(s0), 2))
        esit(0x8280, u16(DnsPaketi.kesikCevap(s0), 2))
        esit(0x8083, u16(DnsPaketi.yokCevabi(s0), 2))
        val s1 = DnsPaketi.soruAyristir(sorgu("ornek.com"))!!
        esit(0x8180, u16(DnsPaketi.engelCevabi(s1), 2))
    }
    test("engel kapsam: dns soru tamponun ortasından ayrıştırılır; sınır dışı aralık, kök ad ve 63 baytlık etiket") {
        val q = sorgu("ornek.com")
        val tampon = ByteArray(7) + q + ByteArray(5)
        val s = DnsPaketi.soruAyristir(tampon, 7, q.size) ?: error("ofsetli ayrıştırılamadı")
        esit("ornek.com", s.ad); esit(q.size - 12, s.soru.size)
        dogru(DnsPaketi.soruAyristir(tampon, 7, q.size + 5) != null, "sondaki fazlalık sorun değil")
        esit(null, DnsPaketi.soruAyristir(tampon, -1, q.size))
        esit(null, DnsPaketi.soruAyristir(tampon, 7, tampon.size), "tampon dışına taşan uzunluk")
        esit(null, DnsPaketi.soruAyristir(tampon, 7, 11))
        esit("", DnsPaketi.soruAyristir(sorgu(""))!!.ad)
        esit("a".repeat(63) + ".com", DnsPaketi.soruAyristir(sorgu("a".repeat(63) + ".com"))!!.ad)
    }
    test("engel kapsam: internet sağlama toplamı RFC 1071 örneği, tek bayt, ofset ve ek toplam") {
        val v = byteArrayOf(0x00, 0x01, 0xF2.toByte(), 0x03, 0xF4.toByte(), 0xF5.toByte(), 0xF6.toByte(), 0xF7.toByte())
        esit(0x220D, IpPaketi.saglama(v, 0, 8))
        esit(0, IpPaketi.saglama(v + byteArrayOf(0x22, 0x0D), 0, 10), "toplamı eklenmiş veri sıfır verir")
        esit(0x220D, IpPaketi.saglama(ByteArray(3) + v, 3, 8))
        esit(0x220C, IpPaketi.saglama(v, 0, 8, 1))
        esit(0x54FF, IpPaketi.saglama(byteArrayOf(0xAB.toByte()), 0, 1))
        esit(0xFFFF, IpPaketi.saglama(ByteArray(4), 0, 4))
    }
    test("engel kapsam: udp ayrıştırma sondaki dolguyu atar; kısa UDP / IP uzunluğu ve kısa IHL reddedilir") {
        val q = sorgu("ornek.com")
        val p = ipSar(q)
        val dolgulu = p + ByteArray(6)
        val u = IpPaketi.udpAyristir(dolgulu, dolgulu.size) ?: error("dolgulu paket ayrıştırılamadı")
        esit(p.size, u.veri.size); esit(q.size, u.yukUzunluk); esit(28, u.yukBas); esit(20, u.ipBaslik)
        esit(28 + 5, IpPaketi.udpCevabi(u, ByteArray(5)).size)
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[24] = 0; it[25] = 7 }, p.size), "UDP uzunluğu < 8")
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[2] = 0; it[3] = 27 }, p.size), "IP toplamı < başlık + 8")
        esit(null, IpPaketi.udpAyristir(p.copyOf().also { it[0] = 0x44 }, p.size), "IHL < 5")
        esit(null, IpPaketi.udpAyristir(p, p.size + 1), "uzunluk tampondan büyük")
    }
    test("engel kapsam: tcp SYN IP seçenekli (IHL=6) ayrıştırılır, RST portları ve ack doğru; parça / kısa paket reddedilir") {
        val p = ByteArray(44)
        p[0] = 0x46; p[3] = 44; p[8] = 64; p[9] = 6
        byteArrayOf(10, 111, 222.toByte(), 1).copyInto(p, 12); byteArrayOf(8, 8, 8, 8).copyInto(p, 16)
        p[24] = 0x9C.toByte(); p[25] = 0x40; p[26] = 0x01; p[27] = 0xBB.toByte()           // 40000 -> 443
        byteArrayOf(0x01, 0x02, 0x03, 0x04).copyInto(p, 28)
        p[36] = 0x50; p[37] = 0x02                                                         // SYN
        val syn = IpPaketi.tcpSynAyristir(p, 44) ?: error("IHL=6 SYN ayrıştırılamadı")
        esit(40000, syn.kaynakPort); esit(443, syn.hedefPort); esit(0x01020304L, syn.sira)
        val r = IpPaketi.tcpRst(syn)
        esit(443, u16(r, 20)); esit(40000, u16(r, 22)); esit(0x0102, u16(r, 28)); esit(0x0305, u16(r, 30))
        esit(listOf<Byte>(8, 8, 8, 8), r.copyOfRange(12, 16).toList())
        esit(0, IpPaketi.saglama(r, 0, 20))
        esit(null, IpPaketi.tcpSynAyristir(p.copyOf().also { it[7] = 1 }, 44), "parça kayması")
        esit(null, IpPaketi.tcpSynAyristir(p, 39))
        esit(null, IpPaketi.tcpSynAyristir(p.copyOf().also { it[3] = 50 }, 44), "IP toplamı paketten uzun")
        esit(null, IpPaketi.tcpSynAyristir(p.copyOf().also { it[0] = 0x66 }, 44), "IPv6")
    }
}

// ==================================================================== bağlantı koruması ve güvenli saat
private fun sureTestleri() {
    test("engel kapsam: bağlantı koruması süresi: ders sonu yakınsa o, yoksa / uzaksa 90 dk, geçmişse ya da ders değilse yok") {
        fun b(etkin: Boolean, neden: EngelNedeni?, son: OffsetDateTime?) =
            EngelBilgisi(etkin, neden, dk(3), emptyList(), emptyList(), "1", dersSonu = son)
        esit(Duration.ofMinutes(90), BaglantiKorumasi.EN_COK)
        esit(BaglantiKorumasi.EN_COK_MS, BaglantiKorumasi.kalanMs(b(true, EngelNedeni.DERS, null), T0))
        esit(40 * DK, BaglantiKorumasi.kalanMs(b(true, EngelNedeni.DERS, dk(40)), T0))
        esit(BaglantiKorumasi.EN_COK_MS, BaglantiKorumasi.kalanMs(b(true, EngelNedeni.DERS, dk(200)), T0))
        esit(0L, BaglantiKorumasi.kalanMs(b(true, EngelNedeni.DERS, dk(-5)), T0))
        esit(0L, BaglantiKorumasi.kalanMs(b(false, EngelNedeni.DERS, null), T0))
        for (n in listOf(EngelNedeni.ELLE, EngelNedeni.TAKVIM, null)) esit(0L, BaglantiKorumasi.kalanMs(b(true, n, null), T0), "$n")
    }
    test("engel kapsam: bağlantı koruması kaydı bu ana çekilir, uzamaz, 90 dk tavanlı, bitince silinir") {
        esit(null, BaglantiKorumasi.guncel(null, 0, 1))
        val k = KalanSure(30 * DK, 1_000, 5)
        esit(KalanSure(20 * DK, 1_000 + 10 * DK, 5), BaglantiKorumasi.guncel(k, 1_000 + 10 * DK, 5))
        esit(null, BaglantiKorumasi.guncel(k, 1_000 + 30 * DK, 5))
        esit(KalanSure(BaglantiKorumasi.EN_COK_MS, 2_000, 5), BaglantiKorumasi.guncel(KalanSure(200 * DK, 2_000, 5), 2_000, 5))
        // yeni açılış (geçen süre geri gitti): yalnız bu açılışta geçen süre düşülür
        esit(KalanSure(25 * DK, 5 * DK, 6), BaglantiKorumasi.guncel(KalanSure(30 * DK, 50 * DK, 5), 5 * DK, 6))
    }
    test("engel kapsam: yeni açılışta taban en az son görülen an + geçen süre; duvar ilerideyse duvar; aynı açılışta kayıtlı taban") {
        val eski = SaatTabani(900_000, 100_000, 1)
        esit(SaatTabani(1_005_000, 5_000, 2), GuvenliSaat.tabanSec(eski, 2, 5_000, 500_000, sonAnMs = 1_000_000))
        esit(SaatTabani(9_000_000, 5_000, 2), GuvenliSaat.tabanSec(null, 2, 5_000, 9_000_000, sonAnMs = 1_000_000))
        esit(SaatTabani(500_000, 5_000, 2), GuvenliSaat.tabanSec(null, 2, 5_000, 500_000))
        esit(eski, GuvenliSaat.tabanSec(eski, 1, 150_000, 1, sonAnMs = 99_999_999))
        dogru(!GuvenliSaat.ayniAcilis(null, 1, 0))
        esit(SaatTabani(7, 8, 9), GuvenliSaat.pcTabani(7, 8, 9))
    }
    test("engel kapsam: kendi-karar saat kayması saniyeye aşağı yuvarlanır (negatifte de)") {
        esit(-2L, GuvenliSaat.kaymaSn(SaatTabani(10_000, 0, 1), SaatTabani(11_500, 0, 1)))
        esit(1L, GuvenliSaat.kaymaSn(SaatTabani(11_500, 0, 1), SaatTabani(10_000, 0, 1)))
        esit(-2L, GuvenliSaat.kaymaSn(SaatTabani(10_000, 2_000, 1), SaatTabani(10_000, 0, 1)), "geçen süre farkı da sayılır")
        esit(0L, GuvenliSaat.kaymaSn(SaatTabani(10_000, 0, 1), null))
        esit(dk(5), GuvenliSaat.cerceveyeCevir(T0, dk(-5), T0), "güvenli saat ilerideyse bitiş ileri kayar")
    }
}

// ==================================================================== uygulama içi kurallar
private fun uygulamaIciTestleri() {
    val tam = PencereDurumu(etkin = true, pip = false)
    val yan = PencereDurumu(etkin = false, pip = false)
    test("engel kapsam: Instagram yalnız Reels görünümü görünürken engellenir, ana akış serbest; TikTok (trill) tümüyle") {
        val reels = UygulamaIciKurallar.karar("com.instagram.android", true) { it == "com.instagram.android:id/clips_viewer_view_pager" }
        esit("Instagram Reels", reels?.ad); esit(IcerikEylemi.GERI, reels?.eylem)
        esit(null, UygulamaIciKurallar.karar("com.instagram.android", true) { false })
        val trill = UygulamaIciKurallar.karar("com.ss.android.ugc.trill", true) { false }
        esit(IcerikEylemi.OPUS_AC, trill?.eylem); dogru(trill!!.tumUygulama); esit(emptyList<String>(), trill.tamKimlikler())
        esit(null, UygulamaIciKurallar.karar(null, true) { true })
        esit("Ders sürüyor: Instagram Reels şimdilik kapalı", UygulamaIciKurallar.uyariMetni("Instagram Reels", false))
        dogru(!UygulamaIciKurallar.aktifMi(false, false, false)); dogru(UygulamaIciKurallar.aktifMi(false, false, true))
    }
    test("engel kapsam: kaynak paketi kendisiyse kimlik iki kez yazılmaz") {
        esit(listOf("p:id/a", "p:id/b"), IcerikKurali("x", "p", listOf("a", "b"), IcerikEylemi.GERI, kaynakPaketi = "p").tamKimlikler())
        esit(listOf("p:id/a", "q:id/a"), IcerikKurali("x", "p", listOf("a"), IcerikEylemi.GERI, kaynakPaketi = "q").tamKimlikler())
    }
    test("engel kapsam: odak dışı TikTok penceresinde de Opus öne gelir; başka kuralın yakalanması tekrar sayılmaz") {
        val tiktok = UygulamaIciKurallar.TUMU.first { it.paket == "com.zhiliaoapp.musically" }
        val shorts = UygulamaIciKurallar.TUMU.first()
        esit(IcerikEylemi.OPUS_AC, UygulamaIciKurallar.eylemSec(tiktok, yan, null, 0, 10_000))
        esit(IcerikEylemi.PIP_KAPAT, UygulamaIciKurallar.eylemSec(tiktok, PencereDurumu(etkin = false, pip = true), tiktok, 9_999, 10_000))
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(shorts, tam, tiktok, 9_900, 10_000), "önceki kural farklı")
        esit(IcerikEylemi.GERI, UygulamaIciKurallar.eylemSec(shorts, tam, shorts, 8_000, 8_000 + UygulamaIciKurallar.TEKRAR_MS),
            "tam TEKRAR_MS sonra tekrar sayılmaz")
    }
    test("engel kapsam: pencere seçimi odaktakini odak dışından önce alır, eşleşmeyeni atlar, boş listede null") {
        data class P(val ad: String, val paket: String, val durum: PencereDurumu, val shorts: Boolean)
        fun sec(l: List<P>) = UygulamaIciKurallar.pencereSec(l, true, { it.paket }, { it.durum }, { x, _ -> x.shorts })
        val yt = "com.google.android.youtube"
        esit("odak", sec(listOf(P("yan", yt, yan, true), P("odak", yt, tam, true)))?.first?.ad)
        esit("yan", sec(listOf(P("odak", yt, tam, false), P("yan", yt, yan, true)))?.first?.ad)
        esit(null, sec(emptyList()))
        esit(null, sec(listOf(P("baska", "com.example", tam, true))))
    }
}

// ==================================================================== saatli engel (takvim)
private fun takvimTestleri() {
    test("engel kapsam: takvim gün metni: her gün, hafta sonu, ardışık 3+ gün aralık, 2 gün ayrı, tekrar/sırasız") {
        esit("Her gün", TakvimKurali.gunMetni((0..6).toList()))
        esit("Hafta sonu", TakvimKurali.gunMetni(listOf(6, 5)))
        esit("Pzt–Çar", TakvimKurali.gunMetni(listOf(0, 1, 2)))
        esit("Pzt, Sal", TakvimKurali.gunMetni(listOf(1, 0)))
        esit("Pzt, Çar, Cum", TakvimKurali.gunMetni(listOf(4, 0, 4, 2)))
        esit("Pzt–Çar, Cum–Paz", TakvimKurali.gunMetni(listOf(0, 1, 2, 4, 5, 6)))
    }
    test("engel kapsam: takvim saat bulunma eki tüm okunuş sonları; 24:00 yazımı") {
        esit("00:00'da", TakvimKurali.saatte(0)); esit("10:00'da", TakvimKurali.saatte(600))
        esit("20:00'de", TakvimKurali.saatte(1200)); esit("12:30'da", TakvimKurali.saatte(750))
        esit("14:40'ta", TakvimKurali.saatte(880)); esit("15:50'de", TakvimKurali.saatte(950))
        esit("03:03'te", TakvimKurali.saatte(183)); esit("09:09'da", TakvimKurali.saatte(549))
        esit("17:00'de", TakvimKurali.saatte(1020)); esit("08:06'da", TakvimKurali.saatte(486))
        esit("24:00", TakvimKurali.saatYaz(1440))
    }
    test("engel kapsam: ertelenen değişiklik metni: aynı gün/yarın, öbür gün, ayın ayrılma ekiyle tarih") {
        esit("yarından itibaren", TakvimKurali.zamanMetni(sn(9, 23), sn(9, 15), 180))
        esit("öbür günden itibaren", TakvimKurali.zamanMetni(sn(11, 0), sn(9, 15), 180))
        esit("14 Aralık'tan itibaren", TakvimKurali.zamanMetni(sn(14, 0), sn(9, 15), 180))
        fun t(m: String) = OffsetDateTime.parse("${m}T00:00:00+03:00").toEpochSecond()
        esit("1 Eylül'den itibaren", TakvimKurali.zamanMetni(t("2027-09-01"), sn(9, 15), 180))
        esit("3 Kasım'dan itibaren", TakvimKurali.zamanMetni(t("2027-11-03"), sn(9, 15), 180))
        esit("5 Haziran'dan itibaren", TakvimKurali.zamanMetni(t("2027-06-05"), sn(9, 15), 180))
    }
    test("engel kapsam: sıradaki pencere metni: bugün, yarın, 24 saat içinde durum satırı") {
        val c = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1020, 1140), p(3, 540, 600))))
        esit("Saatli engel yarın 09:00'da açılacak", TakvimKurali.siradakiMetni(c, sn(9, 20)))
        esit("Saatli engel yarın 09:00'da açılacak", TakvimKurali.durumMetni(c, sn(9, 20)))
        esit("Saatli engel 17:00'de açılacak", TakvimKurali.siradakiMetni(c, sn(9, 8)))
        esit(AktifPencere(p(CRS, 1020, 1140), sn(9, 17), sn(9, 19)), TakvimKurali.aktif(c, sn(9, 18)))
        esit(null, TakvimKurali.siradakiMetni(null, sn(9, 8)))
        esit(null, TakvimKurali.durumMetni(null, sn(9, 8)))
    }
    test("engel kapsam: takvim satırları saate göre sıralı, aynı saatli günler tek satırda; ekleme çakışanı birleştirir") {
        val s = TakvimKurali.satirlar(listOf(p(CRS, 1020, 1140), p(0, 600, 660), p(1, 600, 660)))
        esit(listOf(TakvimSatiri(listOf(0, 1), 600, 660, "Pzt, Sal · 10:00–11:00"),
            TakvimSatiri(listOf(CRS), 1020, 1140, "Çar · 17:00–19:00")), s)
        esit(listOf(p(0, 600, 720), p(1, 630, 720)), TakvimKurali.ekle(listOf(p(0, 600, 660)), listOf(0, 0, 1), 630, 720))
    }
    test("engel kapsam: sürüm normalleştirme aynı anı sonuncuyla ezer, ardışık aynı sürümü atar; etkin sürüm ve budama") {
        val a = listOf(p(0, 600, 660)); val b = listOf(p(1, 600, 700))
        esit(listOf(TakvimSurumu(100, a)), TakvimKurali.surumleriNormallestir(
            listOf(TakvimSurumu(300, b), TakvimSurumu(100, a), TakvimSurumu(200, a), TakvimSurumu(300, a))))
        val s = listOf(TakvimSurumu(100, a), TakvimSurumu(200, b))
        esit(a, TakvimKurali.etkin(s, 50)); esit(a, TakvimKurali.etkin(s, 199)); esit(b, TakvimKurali.etkin(s, 200))
        esit(emptyList<TakvimPenceresi>(), TakvimKurali.etkin(emptyList(), 5))
        val c = cizelge(TakvimSurumu(100, a), TakvimSurumu(200, b), TakvimSurumu(300, a))
        esit(listOf(200L, 300L), TakvimKurali.budanmis(c, 250).surumler.map { it.gecerli })
        esit(listOf(100L, 200L, 300L), TakvimKurali.budanmis(c, 50).surumler.map { it.gecerli }, "ilk sürümden önce budanmaz")
        esit(a, TakvimKurali.istenen(c)); esit(300L, TakvimKurali.bekleyenAni(c, 250)); esit(null, TakvimKurali.bekleyenAni(c, 300))
        esit(emptyList<TakvimPenceresi>(), TakvimKurali.istenen(null))
    }
    test("engel kapsam: yeni sürümün geçerli olduğu an karar sınırıdır; o andan önce pencere yok") {
        val c = cizelge(TakvimSurumu(sn(1, 0), emptyList()), TakvimSurumu(sn(9, 12), listOf(p(CRS, 600, 1140))))
        esit(null, TakvimKurali.aktif(c, sn(9, 11)))
        esit(sn(9, 12), TakvimKurali.sonrakiSinir(c, sn(9, 11)))
        esit(sn(9, 19), TakvimKurali.aktif(c, sn(9, 12))?.bitSn)
    }
    test("engel kapsam: takvim kapsama ve doğrulama sınırları (60 girdi, geçersiz saat, ters aralık, yapı denetimi)") {
        dogru(TakvimKurali.kapsar(listOf(p(0, 600, 720)), listOf(p(0, 630, 700))))
        dogru(!TakvimKurali.kapsar(listOf(p(0, 600, 720)), listOf(p(0, 550, 700))))
        dogru(!TakvimKurali.kapsar(listOf(p(0, 600, 720)), listOf(p(1, 630, 700))), "başka gün")
        esit("En çok 60 saat aralığı eklenebilir.", TakvimKurali.dogrula((0 until 61).map { p(it % 7, 0, 60) }))
        esit("Saat aralığı geçersiz.", TakvimKurali.dogrula(listOf(p(0, 1440, 1440))))
        esit("Saat aralığı geçersiz.", TakvimKurali.dogrula(listOf(p(0, 0, 1441))))
        esit("17:00–16:00: bitiş saati başlangıçtan sonra olmalı.", TakvimKurali.dogrula(listOf(p(0, 1020, 960))))
        dogru(TakvimKurali.yapiGecerli((0 until 7).map { p(0, it * 60, it * 60 + 15) }), "yapı denetiminde günlük 6 sınırı yok")
        dogru(!TakvimKurali.yapiGecerli(listOf(p(0, 0, 14))))
    }
    test("engel kapsam: 'Engeli bugün durdur' yalnız PC acil bilgisi varken, bugün kalkmamışken ve bugün pencere kalmışken") {
        val pencere = TakvimSurumu(sn(1, 0), listOf(p(CRS, 1020, 1140)))
        val c = cizelge(pencere, acil = AcilHak(1, null), izin = true)
        dogru(bugunDurdurGorunur(c, sn(9, 10)), "pencere öncesi")
        dogru(bugunDurdurGorunur(c, sn(9, 18)), "pencere içinde")
        dogru(!bugunDurdurGorunur(c, sn(9, 20)), "bugün pencere kalmadı")
        dogru(!bugunDurdurGorunur(cizelge(pencere), sn(9, 10)), "PC acil bilgisi yok")
        dogru(!bugunDurdurGorunur(null, sn(9, 10)))
        val kullanildi = cizelge(pencere, acil = AcilHak(0, LocalDate.of(2026, 12, 9)), izin = true)
        dogru(!bugunDurdurGorunur(kullanildi, sn(9, 10)), "bugün zaten kalktı")
        dogru(bugunDurdurGorunur(kullanildi, sn(16, 10)), "gelecek hafta yine görünür")
    }
}

// ==================================================================== engel metinleri (saf ui fonksiyonları)
private fun metinTestleri() {
    test("engel kapsam: Ayarlar engel satırı: kapalı, bitişli, süresiz, kurulum gerekli") {
        esit("Kapalı", engelAyarMetni(EngelDurumu.Hazir(false, null)))
        esit("Kapalı", engelAyarMetni(EngelDurumu.Hazir(false, an(6, 18, 30))), "kapalıyken bitiş gösterilmez")
        esit("Açık · 18:30'a kadar", engelAyarMetni(EngelDurumu.Hazir(true, an(6, 18, 30))))
        esit("Açık", engelAyarMetni(EngelDurumu.Hazir(true, null, EngelNedeni.DERS)))
        for (d in listOf(EngelDurumu.VpnIzniYok, EngelDurumu.OzelDnsAcik, EngelDurumu.BaskaVpnAcik())) {
            esit("Kurulum gerekli", engelAyarMetni(d))
        }
    }
    test("engel kapsam: süresiz engel alt satırı nedene göre; saatli engel kartı; geçmiş bitişte kalan sıfır") {
        esit("Ders bitene kadar", suresizMetni(EngelDurumu.Hazir(true, null, EngelNedeni.DERS)))
        esit("Saatli engel bitene kadar", suresizMetni(EngelDurumu.Hazir(true, null, EngelNedeni.TAKVIM)))
        esit("Sen kapatana kadar", suresizMetni(EngelDurumu.Hazir(true, null, EngelNedeni.ELLE)))
        esit("Sen kapatana kadar", suresizMetni(EngelDurumu.Hazir(true, null)))
        esit("Saatli engel açık" to "Saatli engel bitene kadar", engelKartMetni(EngelDurumu.Hazir(true, null, EngelNedeni.TAKVIM), T0))
        esit("Engel açık" to "00:00 kaldı · 21:23'te kapanır",
            engelKartMetni(EngelDurumu.Hazir(true, an(6, 21, 23)), an(6, 21, 30)))
        esit(KurulumUyarisi.BASKA_VPN, kurulumUyarisi(EngelDurumu.BaskaVpnAcik()))
        esit("Ayarlar", KurulumUyarisi.BASKA_VPN.tus); esit("İzin ver", KurulumUyarisi.VPN_IZNI.tus)
    }
    test("engel kapsam: engel listesi: tanımsız grup sonda kimliğiyle, ad ilk alan; hedef büyük/küçük harf duyarsız") {
        val bilgi = EngelBilgisi(true, null, null, listOf(
            EngelSitesi("Steam", listOf("store.steampowered.com", "steamcommunity.com"), "oyun"),
            EngelSitesi("Instagram", listOf("Instagram.com"), "sosyal"),
            EngelSitesi("Adsız", emptyList(), null),
        ), listOf(EngelGrubu("sosyal", "Sosyal medya")), "1")
        val hedef = listOf(SiteHedefi("SteamCommunity.com", "oyun", false, true))
        val l = engelListesi(bilgi, hedef)
        esit(listOf("Sosyal medya", "oyun"), l.gruplar.map { it.ad })
        val steam = l.gruplar[1].siteler.single()
        esit("store.steampowered.com", steam.alan); esit(CihazHali.KAPALI, steam.telefon); esit(CihazHali.ACIK, steam.bilgisayar)
        esit("Adsız", l.kendi.single().alan)
        esit(setOf("instagram.com"), telefonAlanlari(bilgi, hedef), "telefonda kapalı sitenin hiçbir alanı girmez")
    }
}
