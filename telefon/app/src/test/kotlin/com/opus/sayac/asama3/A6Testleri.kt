package com.opus.sayac.asama3

import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.dersSonuOku
import com.opus.sayac.dogru
import com.opus.sayac.engel.BaglantiKorumasi
import com.opus.sayac.engel.EngelHali
import com.opus.sayac.engel.GuvenliSaat
import com.opus.sayac.engel.KalanSure
import com.opus.sayac.engel.SaatTabani
import com.opus.sayac.engel.YerelNeden
import com.opus.sayac.engel.durumHesapla
import com.opus.sayac.engel.saatYonelme
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.engel.BAGLANTI_NOTU
import com.opus.sayac.ui.engel.baglantiSatiri
import com.opus.sayac.ui.engel.dekMetni
import com.opus.sayac.veri.BaglantiEngeli
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelSitesi
import java.time.Duration
import java.time.OffsetDateTime
import java.time.ZoneOffset

/*
 * Aşama 3, A6 işinin birim testleri (TestKosucu bunu çağırır). Bu dosya yalnız A6 işine aittir.
 * Fikir 6 "Bağlantı koptu = engel sürer": engel/BaglantiKorumasi.kt + EngelHali.dersKoruma, ag/DersSonu.kt,
 * ui/engel/BaglantiMetni.kt. EngelMerkezi (Android) burada [Merkez] ile aynı adımlarla taklit edilir.
 */

private val T0 = OffsetDateTime.parse("2026-12-12T18:10:00+03:00")
private fun dk(n: Long) = T0.plusMinutes(n)
private const val DK = 60_000L

private fun pcDers(
    bitis: OffsetDateTime? = dk(3), dersSonu: OffsetDateTime? = null, etkin: Boolean = true,
    neden: EngelNedeni? = EngelNedeni.DERS, surum: String = "s1",
) = EngelBilgisi(etkin, neden, bitis, listOf(EngelSitesi("Shorts", listOf("youtube.com"), null)), emptyList(), surum, dersSonu)

/**
 * EngelMerkezi'nin A6 adımlarının Android'siz taklidi: güvenli saat tabanı (tabanSec / pcTabani), kalıcı kalan süre
 * (pcCevabiAlindi -> tazeCevap, korumaYaz -> guncel), saatEkle -> dersKoruma. [g]: açılıştan geçen süre (ms).
 */
private class Merkez(var acilis: Int = 5) {
    var g = 0L
    var taban: SaatTabani = GuvenliSaat.tabanSec(null, acilis, 0, T0.toInstant().toEpochMilli())
    var kalan: KalanSure? = null
    var hali = EngelHali()

    fun simdi(): OffsetDateTime = GuvenliSaat.zaman(taban.simdiMs(g), T0.offset)

    /** Açılıştan geçen süre ilerler; [duvarMs]: cihaz saatinin gösterdiği (kurcalanmış olabilir). */
    fun ilerle(ms: Long, duvarMs: Long = taban.simdiMs(g + ms)) {
        g += ms
        taban = GuvenliSaat.tabanSec(taban, acilis, g, duvarMs)
        guncelle()
    }

    /** Taze PC cevabı (Esitleyici.tazele -> pcEngeliUygula). */
    fun tazeCevap(b: EngelBilgisi) {
        kalan = BaglantiKorumasi.tazeCevap(b, simdi(), g, acilis)
        hali = hali.tazePcUygula(b, simdi())
        guncelle()
    }

    fun guncelle() {
        kalan = BaglantiKorumasi.guncel(kalan, g, acilis)                       // korumaYaz
        val k = kalan?.simdiKalan(g, acilis) ?: 0L                             // saatEkle
        hali = hali.copy(dersKoruma = if (k > 0) GuvenliSaat.zaman(taban.simdiMs(g) + k, T0.offset) else null)
    }

    /** Telefon yeniden başlatılır: açılış sayacı artar, geçen süre sıfırlanır, taban duvar saatinden kurulur. */
    fun yenidenBaslat(gecenMs: Long, duvarMs: Long) {
        acilis++
        g = gecenMs
        taban = GuvenliSaat.tabanSec(taban, acilis, g, duvarMs)
        hali = EngelHali.kayittan(hali.kayda())                                // kalıcı kayıttan (dersKoruma kayıtta yok)
        guncelle()
    }

    fun etkin() = hali.etkin(simdi())
}

internal fun a6Testleri() {
    test("A6: PC ders engeli bağlantı kopunca kısa izin bitse de sürer (Wi-Fi kapatmak kaldırmaz)") {
        val m = Merkez()
        m.tazeCevap(pcDers(bitis = dk(3)))
        m.ilerle(5 * DK)                                                        // Wi-Fi kapalı: PC izni (3 dk) geçti
        dogru(m.etkin(), "bağlantı kopunca engel sürmeli")
        dogru(m.hali.dersSuruyor(m.simdi()))
        esit(EngelNedeni.DERS, m.hali.gosterilenNeden(m.simdi()))
        esit(setOf("youtube.com"), m.hali.alanlar(m.simdi()))                   // PC listesi süzgeçte kalır
        esit(dk(90), m.hali.bitis(m.simdi()))
        esit(EngelDurumu.Hazir(true, dk(90), EngelNedeni.DERS), durumHesapla(true, false, false, m.hali, m.simdi()))
        // Telefondan kapatılamaz (Engel kartındaki anahtar yalnız elle payı kaldırır)
        dogru(m.hali.durdur().etkin(m.simdi())); dogru(m.hali.durdur(EngelNedeni.DERS).etkin(m.simdi()))
        dogru(m.hali.durdur(EngelNedeni.ELLE).etkin(m.simdi()))
        // Korumasız (eski davranış) kısa izin bitince kalkardı
        dogru(!m.hali.copy(dersKoruma = null).etkin(m.simdi()), "korumasız kısa izin bitmiş olmalı")
    }
    test("A6: 90 dk tavanı kesin; sonra kendiliğinden kalkar") {
        esit(90 * DK, BaglantiKorumasi.EN_COK_MS)
        esit(90 * DK, BaglantiKorumasi.kalanMs(pcDers(dersSonu = null), T0))
        esit(90 * DK, BaglantiKorumasi.kalanMs(pcDers(dersSonu = dk(300)), T0))      // ders sonu uzaksa da 90 dk
        esit(90 * DK, BaglantiKorumasi.guncel(KalanSure(5 * 60 * DK, 0, 5), 0, 5)!!.kalanMs)  // büyük kayıt kırpılır
        val m = Merkez()
        m.tazeCevap(pcDers())
        m.ilerle(89 * DK); dogru(m.etkin(), "89. dk sürmeli")
        esit(dk(90), m.hali.sonrakiDegisim(m.simdi()))                         // zamanlayıcı koruma sonuna kurulur
        m.ilerle(1 * DK); dogru(!m.etkin(), "90. dk kalkmalı")
        esit(null, m.kalan)
        m.ilerle(600 * DK); dogru(!m.etkin(), "kullanıcı kalıcı kilitlenmez")
    }
    test("A6: PC ders sonu daha erkense o; üst bitiş (kısa izin) korumayı kısaltmaz") {
        esit(40 * DK, BaglantiKorumasi.kalanMs(pcDers(bitis = dk(3), dersSonu = dk(40)), T0))
        esit(0L, BaglantiKorumasi.kalanMs(pcDers(dersSonu = dk(-1)), T0))
        esit(null, BaglantiKorumasi.tazeCevap(pcDers(dersSonu = T0), T0, 0, 5))
        esit(90 * DK, BaglantiKorumasi.kalanMs(pcDers(bitis = dk(1)), T0))
        val m = Merkez()
        m.tazeCevap(pcDers(dersSonu = dk(40)))
        m.ilerle(39 * DK); dogru(m.etkin())
        m.ilerle(1 * DK); dogru(!m.etkin(), "ders sonunda kalkmalı")
    }
    test("A6: yeniden bağlanınca PC'nin sözü geçerli (ders bitti: hemen kalkar; sürüyor: 90 dk yeniden)") {
        val m = Merkez()
        m.tazeCevap(pcDers())
        m.ilerle(30 * DK); dogru(m.etkin())
        m.tazeCevap(pcDers(etkin = false, neden = null, bitis = null, surum = "s2"))      // PC: ders bitti
        dogru(!m.etkin(), "PC ders bitti derse hemen kalkmalı"); esit(null, m.kalan); esit(null, m.hali.dersKoruma)
        val y = Merkez()
        y.tazeCevap(pcDers())
        y.ilerle(80 * DK)
        y.tazeCevap(pcDers(bitis = dk(83)))                                   // yeniden ulaşıldı, ders sürüyor
        y.ilerle(80 * DK); dogru(y.etkin(), "son temastan 90 dk sürmeli")
        y.ilerle(10 * DK); dogru(!y.etkin())
        // Ders yerine elle / saatli engel bildirilirse koruma silinir (yalnız ders nedeni korunur)
        for (n in listOf(EngelNedeni.ELLE, EngelNedeni.TAKVIM, null)) esit(0L, BaglantiKorumasi.kalanMs(pcDers(neden = n), T0))
        // Önbellekten (taze olmayan) okunan cevap korumayı yenilemez: koruma yalnız taze cevapla kurulur
        val o = Merkez()
        o.tazeCevap(pcDers())
        o.ilerle(60 * DK)
        o.hali = o.hali.pcUygula(pcDers(surum = "s3"), o.simdi()); o.guncelle()
        o.ilerle(30 * DK); dogru(!o.etkin(), "önbellek korumayı uzatmamalı")
    }
    test("A6: saat ileri / geri alınsa da süre değişmez (açılıştan geçen süre)") {
        val t0Ms = T0.toInstant().toEpochMilli()
        for (kayma in listOf(+3 * 60 * DK, -3 * 60 * DK, +24 * 60 * DK)) {
            val m = Merkez()
            m.tazeCevap(pcDers())
            m.ilerle(10 * DK, duvarMs = t0Ms + 10 * DK + kayma)                // saat oynatıldı
            esit(dk(10), m.simdi()); esit(dk(90), m.hali.dersKoruma)
            m.ilerle(79 * DK, duvarMs = t0Ms + 89 * DK + kayma); dogru(m.etkin(), "kayma $kayma: 89. dk sürmeli")
            m.ilerle(1 * DK, duvarMs = t0Ms + 90 * DK + kayma); dogru(!m.etkin(), "kayma $kayma: 90. dk kalkmalı")
        }
        // Karar tabanı PC saatine çekilip sıçrasa da kalan süre aynı (koruma tabanla birlikte kayar)
        val p = Merkez()
        p.tazeCevap(pcDers())
        p.ilerle(10 * DK)
        p.taban = GuvenliSaat.pcTabani(p.taban.simdiMs(p.g) + 120 * DK, p.g, p.acilis); p.guncelle()
        esit(80 * DK, Duration.between(p.simdi(), p.hali.dersKoruma).toMillis())
    }
    test("A6: telefon yeniden başlatılırsa kalan süre sürer (saat ileri alınsa da), en çok 90 dk") {
        val t0Ms = T0.toInstant().toEpochMilli()
        val m = Merkez()
        m.tazeCevap(pcDers())
        m.ilerle(30 * DK)                                                       // kayıt: 60 dk kaldı
        esit(KalanSure(60 * DK, 30 * DK, 5), m.kalan)
        m.yenidenBaslat(gecenMs = 1 * DK, duvarMs = t0Ms + 30 * DK + 5 * 60 * DK)  // saat 5 sa ileri + yeniden başlatma
        dogru(m.etkin(), "yeniden başlatma + saat ileri engeli kaldırmamalı")
        esit(59 * DK, Duration.between(m.simdi(), m.hali.dersKoruma).toMillis())
        m.ilerle(58 * DK); dogru(m.etkin())
        m.ilerle(1 * DK); dogru(!m.etkin(), "kalan bitince kalkmalı")
        // Kayıt normalleşmeden kalsa bile (ör. pil çıktı) yeni açılışta en çok 90 dk
        val eski = KalanSure(90 * DK, 10 * DK, 5)
        esit(88 * DK, BaglantiKorumasi.guncel(eski, 2 * DK, 6)!!.kalanMs)
        // Aynı açılışta kayıt uzamaz
        esit(KalanSure(80 * DK, 20 * DK, 5), BaglantiKorumasi.guncel(eski, 20 * DK, 5))
    }
    test("A6 kontrol: biten korumanın kaydı silinir; bayat kayıt yeniden başlatmada engeli geri açmaz") {
        val t0Ms = T0.toInstant().toEpochMilli()
        // Gerçekte koruma sürerken guncelle çağrılmayabilir (Wi-Fi kapalı, eşitleme yok): kayıt kurulduğu gibi kalır
        val m = Merkez()
        m.tazeCevap(pcDers())
        m.g += 91 * DK                                                          // guncelle'siz geçen süre
        dogru(!m.hali.etkin(GuvenliSaat.zaman(m.taban.simdiMs(m.g), T0.offset)), "90 dk sonra kalkmalı")
        esit(KalanSure(90 * DK, 0, 5), m.kalan)                                 // kayıt hâlâ bayat
        // Budanmasaydı: temiz kapanmayan yeniden başlatma engeli yeniden açardı
        val bayat = Merkez().also { it.kalan = m.kalan; it.hali = m.hali }
        bayat.yenidenBaslat(gecenMs = 1 * DK, duvarMs = t0Ms + 12 * 60 * DK)
        dogru(bayat.etkin(), "budamasız bayat kayıt engeli açıyor (düzeltilen hata)")
        // EngelMerkezi.durumTazele -> dersKalaniBuda: guncel null ise kayıt silinir
        if (BaglantiKorumasi.guncel(m.kalan, m.g, m.acilis) == null) m.kalan = null
        esit(null, m.kalan)
        m.yenidenBaslat(gecenMs = 1 * DK, duvarMs = t0Ms + 12 * 60 * DK)
        dogru(!m.etkin(), "biten koruma yeniden başlatmada geri gelmemeli")
        // Süren koruma budanmaz
        val s = Merkez(); s.tazeCevap(pcDers()); s.g += 89 * DK
        dogru(BaglantiKorumasi.guncel(s.kalan, s.g, s.acilis) != null)
    }
    test("A6: saatli ve elle engel etkilenmez") {
        val elle = EngelHali().baslat(EngelNedeni.ELLE, dk(25))
        dogru(elle.etkin(dk(24))); dogru(!elle.etkin(dk(25))); esit(dk(25), elle.bitis(T0))
        esit(EngelNedeni.ELLE, elle.gosterilenNeden(T0))
        // PC'nin elle kirası: telefondan kapanır, bitişsiz kira 30 dk (değişmedi), koruma kurmaz
        val pcElle = EngelHali().tazePcUygula(pcDers(neden = EngelNedeni.ELLE, bitis = null), T0)
        dogru(pcElle.etkin(dk(29))); dogru(!pcElle.etkin(dk(30))); dogru(!pcElle.durdur().etkin(T0))
        esit(null, BaglantiKorumasi.tazeCevap(pcDers(neden = EngelNedeni.ELLE), T0, 0, 1))
        esit(null, BaglantiKorumasi.tazeCevap(pcDers(neden = EngelNedeni.TAKVIM), T0, 0, 1))
        // Koruma sürerken elle engel ayrı kalır: durdur(ELLE) yalnız elle payını kaldırır
        val ikisi = EngelHali(elle = YerelNeden(dk(25)), dersKoruma = dk(90))
        esit(null, ikisi.durdur(EngelNedeni.ELLE).elle); dogru(ikisi.durdur(EngelNedeni.ELLE).etkin(dk(30)))
        esit(dk(90), ikisi.bitis(dk(30)))
        // Telefondaki ders (yerel) süresiz kalır
        esit(null, EngelHali(dersKoruma = dk(90)).baslat(EngelNedeni.DERS, null).bitis(T0))
    }
    test("A6: bağlıyken bitiş PC ders sonu (yoksa ders bitene kadar); kopukken koruma sonu") {
        val m = Merkez()
        m.tazeCevap(pcDers(bitis = dk(3)))
        esit(null, m.hali.bitis(dk(1)))                                         // "Ders bitene kadar"
        esit(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), durumHesapla(true, false, false, m.hali, dk(1)))
        val s = Merkez()
        s.tazeCevap(pcDers(bitis = dk(3), dersSonu = dk(40)))
        esit(dk(40), s.hali.bitis(dk(1)))
        esit(BaglantiEngeli(dk(40), dk(3), dk(40)), s.hali.baglantiGorunumu(dk(1)))
        esit(BaglantiEngeli(dk(90), dk(3), null), m.hali.baglantiGorunumu(dk(5)))
        esit(null, m.hali.baglantiGorunumu(dk(90)))
        esit(null, EngelHali().baglantiGorunumu(T0))
    }
    test("A6: PC ders sonu kalıcı kayıtta; bozuksa null (90 dk tavanı)") {
        val h = EngelHali().pcUygula(pcDers(dersSonu = dk(40)), T0)
        esit(h, EngelHali.kayittan(h.kayda()))
        esit(dk(40), EngelHali.kayittan(h.kayda()).pc!!.dersSonu)
        val bozuk = EngelHali.kayittan(h.kayda() + ("pc_ders_sonu" to "dün"))
        esit(null, bozuk.pc!!.dersSonu); dogru(bozuk.pc!!.etkin)
        dogru("pc_ders_sonu" !in EngelHali().pcUygula(pcDers(), T0).kayda(), "ders sonu yoksa kayıt eskisiyle aynı")
    }
    test("A6: ağ: nedenler içindeki ders sonu sıkı okunur") {
        val utc = ZoneOffset.UTC
        val sn = dk(40).toEpochSecond()
        esit(dk(40).toInstant(), dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to sn)), utc)!!.toInstant())
        esit(dk(40).toInstant(), dersSonuOku(listOf(mapOf("kaynak" to "takvim", "bitis" to 1L),
            mapOf("kaynak" to "ders", "bitis" to sn.toDouble())), utc)!!.toInstant())
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to null))))         // PC bugün böyle gönderir
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "elle", "bitis" to sn))))
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to "2026-12-12T19:00:00+03:00"))))
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to 12L))))            // aralık dışı
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to 1.5e9 + 0.5))))
        esit(null, dersSonuOku(listOf(mapOf("kaynak" to "ders", "bitis" to true))))
        esit(null, dersSonuOku("ders")); esit(null, dersSonuOku(null)); esit(null, dersSonuOku(listOf("x", 3L)))
        esit(null, dersSonuOku(List(65) { mapOf("kaynak" to "ders", "bitis" to sn) }))
        val b = Protokol.engelBilgisiCoz(Json.oku(
            """{"etkin":true,"neden":"ders","bitis":"2026-12-12T18:13:00+03:00","liste":[],"nedenler":[{"kaynak":"ders","bitis":$sn}]}"""))
        esit(dk(40).toInstant(), b.dersSonu!!.toInstant()); esit(dk(3).toInstant(), b.bitis!!.toInstant())
        val bugun = Protokol.engelBilgisiCoz(Json.oku("""{"etkin":true,"neden":"ders","liste":[],"nedenler":[{"kaynak":"ders","bitis":null}]}"""))
        esit(null, bugun.dersSonu); esit(EngelNedeni.DERS, bugun.neden)
        esit(null, Protokol.engelBilgisiCoz(Json.oku("""{"etkin":false,"liste":[]}""")).dersSonu)
    }
    test("A6: arayüz satırı: bağlı yeşil, ulaşılamıyor amber + 90 dk notu") {
        val b = BaglantiEngeli(korumaBitisi = OffsetDateTime.parse("2026-12-12T19:40:00+03:00"), kiraBitisi = dk(3))
        esit(null, baglantiSatiri(null, false, T0))
        esit(null, baglantiSatiri(b, true, dk(90)))                              // koruma bitti: satır yok
        val bagli = baglantiSatiri(b, false, dk(1))!!
        esit("Bilgisayara bağlı · ders engeli açık", bagli.baslik); esit(null, bagli.alt); dogru(!bagli.kopuk)
        esit("Bilgisayara bağlı · ders engeli açık, 19:40'a dek", baglantiSatiri(b.copy(dersSonu = dk(90)), false, dk(1))!!.baslik)
        for (s in listOf(baglantiSatiri(b, false, dk(5))!!, baglantiSatiri(b, true, dk(1))!!)) {   // izin geçti / rozet
            esit("Bilgisayara ulaşılamıyor · ders engeli 19:40'a dek sürüyor", s.baslik)
            esit("Bağlantı kopunca engel en çok 90 dk sürer, sonra kendiliğinden kalkar.", s.alt); esit(BAGLANTI_NOTU, s.alt)
            dogru(s.kopuk)
        }
        val yirmi = b.copy(korumaBitisi = OffsetDateTime.parse("2026-12-12T20:00:00+03:00"))
        esit("Bilgisayara ulaşılamıyor · ders engeli 20:00'ye dek sürüyor", baglantiSatiri(yirmi, true, T0)!!.baslik)
    }
    test("A6: saat yönelme eki (19:40'a, 20:00'ye ...) ve engel/ ile aynı kural") {
        fun z(h: Int, m: Int) = OffsetDateTime.of(2026, 12, 12, h, m, 0, 0, ZoneOffset.ofHours(3))
        esit("19:40'a", dekMetni(z(19, 40))); esit("20:00'ye", dekMetni(z(20, 0))); esit("16:00'ya", dekMetni(z(16, 0)))
        esit("18:30'a", dekMetni(z(18, 30))); esit("12:00'ye", dekMetni(z(12, 0))); esit("09:06'ya", dekMetni(z(9, 6)))
        esit("10:50'ye", dekMetni(z(10, 50))); esit("00:00'a", dekMetni(z(0, 0))); esit("21:15'e", dekMetni(z(21, 15)))
        esit("13:03'e", dekMetni(z(13, 3))); esit("17:07'ye", dekMetni(z(17, 7))); esit("08:09'a", dekMetni(z(8, 9)))
        for (h in 0..23) for (m in 0..59) esit(saatYonelme(h, m), dekMetni(z(h, m)))
    }
}
