package com.opus.sayac.asama3

import com.opus.sayac.ag.DurumEkleri
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.Protokol
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.GunOzeti
import com.opus.sayac.ui.bildirim.PC_DERSI_TAZE_MS
import com.opus.sayac.ui.bildirim.PC_DERS_ADI_EN_COK
import com.opus.sayac.ui.bildirim.kisaDersAdi
import com.opus.sayac.ui.bildirim.pcDersGosterimi
import com.opus.sayac.ui.pencere.pencereEki
import com.opus.sayac.veri.AktifDers
import com.opus.sayac.veri.AktifDersDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.GunBlogu
import com.opus.sayac.veri.HizliEsitlemeKarari
import com.opus.sayac.veri.IzlenenMola
import com.opus.sayac.veri.KocCumlesi
import com.opus.sayac.veri.KocDurum
import com.opus.sayac.veri.MolaHatirlatmasi
import com.opus.sayac.veri.MolaUyariTuru
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.PcKoc
import com.opus.sayac.veri.PcMola
import com.opus.sayac.veri.PcSeri
import com.opus.sayac.veri.PlanliBlok
import java.io.File
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.OffsetDateTime

/*
 * Günlük kullanım eklemeleri (sözleşme 12 Aralık, telefon): M mola hatırlatması, 2 hızlı eşitleme, 3 widget ekleri,
 * 5 koç cümlesi (PC ile ORTAK vektörler: tests/vektorler/koc_cumle.json, kopyası src/test/resources/vektorler/),
 * 7 PC dersinin canlı hâli ve `/v2/durum` yeni alanlarının sıkı doğrulaması.
 */

@Suppress("UNCHECKED_CAST")
private fun kocVektorleri(): Map<String, Any?> {
    val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/koc_cumle.json")
    val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
        ?: listOf("src/test/resources/vektorler/koc_cumle.json", "app/src/test/resources/vektorler/koc_cumle.json")
            .map(::File).firstOrNull { it.isFile }?.readText(Charsets.UTF_8)
        ?: error("koc_cumle.json bulunamadı")
    return Json.oku(metin) as Map<String, Any?>
}

private val T = OffsetDateTime.parse("2026-12-12T15:00:00+03:00")

private fun durumJson(ek: String): Map<String, Any?> {
    @Suppress("UNCHECKED_CAST")
    return Json.oku("""{"pc_adi":"PC","simdi":"2026-12-12T15:00:00+03:00","ders_aktif":null,"bugun":{"toplam_sn":0,"hedef_sn":0,"dersler":[]},"dersler":[],"mola_bakiye_sn":0$ek}""") as Map<String, Any?>
}

private fun pc(
    aktif: AktifDers? = null, mola: PcMola? = null, koc: PcKoc? = null, seri: PcSeri? = null,
    simdi: OffsetDateTime = T, alindi: OffsetDateTime? = T, toplam: Long = 0, hedef: Long = 0,
) = PcDurumu("PC", simdi, aktif, BugunOzeti(toplam, hedef, emptyList()), emptyList(), 0, alindi, seri, mola, koc)

fun gunlukTestleri() {
    // ------------------------------------------------------------ 5: koç cümlesi (ortak vektörler)
    test("koç: tablo PC ile ortak vektördekiyle aynı") {
        @Suppress("UNCHECKED_CAST")
        val c = kocVektorleri()["cumleler"] as Map<String, List<String>>
        esit(KocDurum.entries.map { it.kod }.toSet(), c.keys)
        KocDurum.entries.forEach { esit(c.getValue(it.kod), KocCumlesi.CUMLELER.getValue(it)) }
    }
    test("koç: ortak vakalar aynen") {
        @Suppress("UNCHECKED_CAST")
        val vakalar = kocVektorleri()["vakalar"] as List<Map<String, Any?>>
        dogru(vakalar.size >= 20, "vaka sayısı az")
        vakalar.forEach { v ->
            val d = KocDurum.koddan(v["durum"] as String) ?: error("durum ${v["durum"]}")
            val gercek = KocCumlesi.cumle(d, v["dk"] as Long, v["ders"] as String, v["gun_sirasi"] as Long,
                (v["gunluk_sira"] as Long).toInt())
            esit(v["beklenen"], gercek)
        }
    }
    test("koç: gün sırası Python toordinal ile aynı") {
        esit(719_163L, KocCumlesi.gunSirasi(LocalDate.of(1970, 1, 1)))
        esit(1L, KocCumlesi.gunSirasi(LocalDate.of(1, 1, 1)))
        esit(739_962L, KocCumlesi.gunSirasi(LocalDate.of(2026, 12, 12)))
    }
    test("koç: aynı gün art arda tekrar etmez, 4'te döner") {
        val g = LocalDate.of(2026, 12, 12)
        val l = (0 until 4).map { KocCumlesi.cumle(KocDurum.KISA_OTURUM, 0, null, g, it) }
        esit(4, l.toSet().size)
        esit(l[0], KocCumlesi.cumle(KocDurum.KISA_OTURUM, 0, null, g, 4))
    }
    test("koç: oturum sonu durumu") {
        esit(KocDurum.KISA_OTURUM to 0L, KocCumlesi.oturumSonu(9 * 60 + 59, 50 * 60))
        esit(KocDurum.ERKEN_BIRAKTI to 17L, KocCumlesi.oturumSonu(33 * 60, 50 * 60))
        esit(KocDurum.ERKEN_BIRAKTI to 1L, KocCumlesi.oturumSonu(50 * 60 - 1, 50 * 60))
        esit(KocDurum.DERS_BITTI to 0L, KocCumlesi.oturumSonu(50 * 60, 50 * 60))
        esit(KocDurum.DERS_BITTI to 0L, KocCumlesi.oturumSonu(70 * 60, 50 * 60))
    }
    test("koç: gün durumu ve boş ders adı") {
        esit(null, KocCumlesi.gunDurumu(100, 0))
        esit(KocDurum.HEDEF_TAMAM to 0L, KocCumlesi.gunDurumu(3600, 3600))
        esit(KocDurum.GERIDE to 30L, KocCumlesi.gunDurumu(3600, 5400))
        esit(KocDurum.GERIDE to 1440L, KocCumlesi.gunDurumu(0, 30L * 3600))
        dogru(KocCumlesi.cumle(KocDurum.DERS_BITTI, 0, " ", 0L, 0).startsWith("Ders bitti."))
    }

    // ------------------------------------------------------------ /v2/durum yeni alanlar: sıkı doğrulama
    test("durum ekleri: geçerli alanlar çözülür") {
        val d = Protokol.pcDurumuCoz(durumJson(""","seri":{"gun":5,"bugun_tuttu":true},"mola":{"bitis":"2026-12-12T15:10:00+03:00","sure_sn":900},"koc":{"durum":"geride","eksik_dk":40}"""))
        esit(PcSeri(5, true), d.seri)
        esit(PcMola(OffsetDateTime.parse("2026-12-12T15:10:00+03:00"), 900), d.mola)
        esit(PcKoc(KocDurum.GERIDE, 40), d.koc)
    }
    test("durum ekleri: yoksa ya da null ise eski davranış") {
        val d = Protokol.pcDurumuCoz(durumJson(""))
        esit(null, d.seri); esit(null, d.mola); esit(null, d.koc)
        esit(null, Protokol.pcDurumuCoz(durumJson(""","mola":null""")).mola)
    }
    test("durum ekleri: geçersiz alan yok sayılır, durumun geri kalanı bozulmaz") {
        val d = Protokol.pcDurumuCoz(durumJson(""","seri":{"gun":"5","bugun_tuttu":true},"mola":{"bitis":"2026-12-12T15:10:00","sure_sn":900},"koc":{"durum":"tembel","eksik_dk":4}"""))
        esit(null, d.seri); esit(null, d.mola); esit(null, d.koc)
        esit("PC", d.pcAdi)
    }
    test("durum ekleri: seri aralık ve tip") {
        esit(PcSeri(0, false), DurumEkleri.seri(mapOf("gun" to 0L, "bugun_tuttu" to false)))
        esit(PcSeri(3650, true), DurumEkleri.seri(mapOf("gun" to 3650L, "bugun_tuttu" to true)))
        esit(null, DurumEkleri.seri(mapOf("gun" to 3651L, "bugun_tuttu" to true)))
        esit(null, DurumEkleri.seri(mapOf("gun" to -1L, "bugun_tuttu" to true)))
        esit(null, DurumEkleri.seri(mapOf("gun" to 5.0, "bugun_tuttu" to true)))
        esit(null, DurumEkleri.seri(mapOf("gun" to 5L, "bugun_tuttu" to "true")))
        esit(null, DurumEkleri.seri(mapOf("gun" to 5L)))
        esit(null, DurumEkleri.seri(listOf(5L)))
    }
    test("durum ekleri: mola aralık, dilim ve gelecek sınırı") {
        fun m(bitis: Any?, sure: Any?) = DurumEkleri.mola(mapOf("bitis" to bitis, "sure_sn" to sure), T)
        dogru(m("2026-12-12T21:00:00+03:00", 6L * 3600) != null, "tam 6 saat kabul")
        esit(null, m("2026-12-12T21:00:01+03:00", 6L * 3600))           // 6 saatten ileri
        esit(null, m("2026-12-12T15:10:00+03:00", 6L * 3600 + 1))       // süre > 6 sa
        esit(null, m("2026-12-12T15:10:00+03:00", 0L))
        esit(null, m("2026-12-12T15:10:00+03:00", 600.5))
        esit(null, m("2026-12-12T15:10:00", 900L))                       // dilimsiz
        esit(null, m("dün", 900L))
        esit(null, m(1765540000L, 900L))
        esit(null, m("2026-12-12T15:30:00+03:00", 600L))                 // başlangıcı gelecekte
        dogru(m("2026-12-12T14:50:00+03:00", 600L) != null, "geçmiş bitiş kabul (hatırlatılmaz)")
        dogru(m("2026-12-12T12:10:00Z", 900L) != null, "başka dilim kabul")
    }
    test("durum ekleri: koç kodu ve eksik_dk aralığı") {
        // K-TEL-7: gün durumu yalnız `geride` / `hedef_tamam`; oturum sonu kodları ağdan kabul edilmez.
        KocDurum.entries.forEach {
            val beklenen = if (it == KocDurum.GERIDE || it == KocDurum.HEDEF_TAMAM) PcKoc(it, 0) else null
            esit(beklenen, DurumEkleri.koc(mapOf("durum" to it.kod, "eksik_dk" to 0L)))
        }
        esit(PcKoc(KocDurum.GERIDE, 1440), DurumEkleri.koc(mapOf("durum" to "geride", "eksik_dk" to 1440L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to "geride", "eksik_dk" to 1441L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to "geride", "eksik_dk" to -1L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to "GERIDE", "eksik_dk" to 1L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to null, "eksik_dk" to 1L)))
    }

    // ------------------------------------------------------------ M: mola hatırlatması
    val dk = 60_000L
    test("mola: kısa molada yalnız bitti, 10 dk ve üzerinde 1 dk kala da") {
        esit(listOf(MolaUyariTuru.BITTI), MolaHatirlatmasi.uyarilar(IzlenenMola("a", 300_000, 300, false)).map { it.tur })
        esit(listOf(MolaUyariTuru.BITTI), MolaHatirlatmasi.uyarilar(IzlenenMola("a", 300_000, 599, false)).map { it.tur })
        val uzun = MolaHatirlatmasi.uyarilar(IzlenenMola("a", 20 * dk, 600, true))
        esit(listOf(MolaUyariTuru.BIR_DK_KALDI to 19 * dk, MolaUyariTuru.BITTI to 20 * dk), uzun.map { it.tur to it.anMs })
    }
    test("mola: gösterilen tekrar çıkmaz; geç kalan atlanır") {
        val m = IzlenenMola("a", 20 * dk, 900, false)
        esit(null, MolaHatirlatmasi.simdiGosterilecek(m, 18 * dk, emptySet()))
        val bir = MolaHatirlatmasi.simdiGosterilecek(m, 19 * dk, emptySet())
        esit(MolaUyariTuru.BIR_DK_KALDI, bir?.tur)
        esit(null, MolaHatirlatmasi.simdiGosterilecek(m, 19 * dk + 5_000, setOf(bir!!.anahtar)))
        // Bitiş geldiyse 1 dk uyarısı atlanır, yalnız "bitti".
        esit(listOf(MolaUyariTuru.BITTI), MolaHatirlatmasi.bekleyenler(m, 20 * dk, emptySet()).map { it.tur })
        esit(MolaUyariTuru.BITTI, MolaHatirlatmasi.simdiGosterilecek(m, 25 * dk, emptySet())?.tur)
        // Tur 3, B4: Doze'da 11 dk geciken "bitti" artık atlanmaz (bir kez gösterilir); 2 saatten eskisi atlanır.
        esit(MolaUyariTuru.BITTI, MolaHatirlatmasi.simdiGosterilecek(m, 31 * dk, emptySet())?.tur)
        esit(null, MolaHatirlatmasi.simdiGosterilecek(m, 20 * dk + MolaHatirlatmasi.GEC_KALMA_BITTI_MS + 1, emptySet()))
        // "1 dk kaldı" ise 10 dk'dan geç gösterilmez (bitiş gelmeden önce bile).
        val uzunMola = IzlenenMola("b", 200 * dk, 7200, false)
        esit(null, MolaHatirlatmasi.bekleyenler(uzunMola, 199 * dk + MolaHatirlatmasi.GEC_KALMA_MS + 1, emptySet())
            .firstOrNull { it.tur == MolaUyariTuru.BIR_DK_KALDI })
    }
    test("mola: telefonun molası öncelikli; PC molası tekdüze saate çevrilir") {
        val tel = IzlenenMola("t", 1, 300, false)
        val pcm = IzlenenMola("p", 2, 900, true)
        esit(tel, MolaHatirlatmasi.izlenecek(tel, pcm))
        esit(pcm, MolaHatirlatmasi.izlenecek(null, pcm))
        val p = MolaHatirlatmasi.pcMolasi(PcMola(T.plusMinutes(10), 900), T, 1_000_000L)
        esit(1_000_000L + 10 * dk, p.bitisMs)
        dogru(p.pc)
        dogru(MolaHatirlatmasi.uyarilar(tel).first().anahtar != MolaHatirlatmasi.uyarilar(pcm).first().anahtar)
    }

    // ------------------------------------------------------------ 2: hızlı eşitleme
    val gun = LocalDate.of(2026, 12, 12)
    val bloklar = listOf(GunBlogu(gun, PlanliBlok(1, LocalTime.of(16, 0), LocalTime.of(17, 0))))
    fun an(s: Int, d: Int) = LocalDateTime.of(gun, LocalTime.of(s, d))
    test("hızlı eşitleme: blok ±15 dk içinde hızlı") {
        esit(HizliEsitlemeKarari.HIZLI_MS, HizliEsitlemeKarari.gecikme(an(15, 45), bloklar, false, false))
        esit(HizliEsitlemeKarari.HIZLI_MS, HizliEsitlemeKarari.gecikme(an(16, 30), bloklar, false, false))
        esit(HizliEsitlemeKarari.HIZLI_MS, HizliEsitlemeKarari.gecikme(an(17, 15), bloklar, false, false))
    }
    test("hızlı eşitleme: pencere dışında eski hız, yaklaşırken açılışına kurulur") {
        esit(null, HizliEsitlemeKarari.gecikme(an(17, 16), bloklar, false, false))
        esit(null, HizliEsitlemeKarari.gecikme(an(12, 0), bloklar, false, false))
        esit(null, HizliEsitlemeKarari.gecikme(an(15, 29), bloklar, false, false))
        esit(5 * 60_000L, HizliEsitlemeKarari.gecikme(an(15, 40), bloklar, false, false))
        esit(15 * 60_000L, HizliEsitlemeKarari.gecikme(an(15, 30), bloklar, false, false))
        esit(null, HizliEsitlemeKarari.gecikme(an(15, 0), emptyList(), false, false))
    }
    test("hızlı eşitleme: PC dersi ve ağa dönüş") {
        esit(HizliEsitlemeKarari.HIZLI_MS, HizliEsitlemeKarari.gecikme(an(12, 0), emptyList(), true, false))
        esit(HizliEsitlemeKarari.AG_DONUS_MS, HizliEsitlemeKarari.gecikme(an(12, 0), emptyList(), false, true))
        dogru(HizliEsitlemeKarari.agDondu(false, true))
        dogru(!HizliEsitlemeKarari.agDondu(null, true), "kayıt anı dönüş sayılmaz")
        dogru(!HizliEsitlemeKarari.agDondu(true, true))
        dogru(!HizliEsitlemeKarari.agDondu(false, false))
    }
    test("hızlı eşitleme: PC dersi bilgisi tazeyse") {
        val a = AktifDers(1, "Fizik", T.minusMinutes(20), AktifDersDurumu.CALISIYOR)
        dogru(HizliEsitlemeKarari.pcDersiSuruyor(pc(aktif = a), T.plusMinutes(9)))
        dogru(!HizliEsitlemeKarari.pcDersiSuruyor(pc(aktif = a), T.plusMinutes(11)), "eski bilgi")
        dogru(!HizliEsitlemeKarari.pcDersiSuruyor(pc(aktif = a, alindi = null), T))
        dogru(!HizliEsitlemeKarari.pcDersiSuruyor(pc(), T))
    }

    // ------------------------------------------------------------ 7: PC dersinin canlı hâli
    val simdiMs = T.toInstant().toEpochMilli()
    test("PC dersi: ayar kapalı / ders yok / bilgi eski ise gösterilmez") {
        val a = AktifDers(1, "Fizik", T.minusMinutes(20), AktifDersDurumu.CALISIYOR)
        dogru(pcDersGosterimi(pc(aktif = a), simdiMs, true) != null)
        esit(null, pcDersGosterimi(pc(aktif = a), simdiMs, false))
        esit(null, pcDersGosterimi(pc(), simdiMs, true))
        esit(null, pcDersGosterimi(null, simdiMs, true))
        esit(null, pcDersGosterimi(pc(aktif = a), simdiMs + PC_DERSI_TAZE_MS + 1, true))
    }
    test("PC dersi: kronometre PC saat farkıyla telefon saatine çevrilir") {
        val a = AktifDers(1, "Fizik", T.minusMinutes(20), AktifDersDurumu.CALISIYOR)
        // PC saati telefondan 2 dk geri: alındı = PC simdi + 2 dk.
        val g = pcDersGosterimi(pc(aktif = a, alindi = T.plusMinutes(2)), simdiMs + 2 * dk, true)!!
        esit("PC'de: Fizik", g.baslik)
        esit(T.minusMinutes(18).toInstant().toEpochMilli(), g.kronometreMs)
        dogru(!g.geriSayim)
        val dur = pcDersGosterimi(pc(aktif = a.copy(durum = AktifDersDurumu.DURAKLATILDI)), simdiMs, true)!!
        esit(null, dur.kronometreMs)
        val mola = pcDersGosterimi(pc(aktif = a.copy(durum = AktifDersDurumu.MOLA), mola = PcMola(T.plusMinutes(5), 600)), simdiMs, true)!!
        esit(T.plusMinutes(5).toInstant().toEpochMilli(), mola.kronometreMs)
        dogru(mola.geriSayim)
    }

    test("mola: yedek alarm alıcısı dışa kapalı, intent-filter yok") {
        val f = listOf(File("src/main/AndroidManifest.xml"), File("app/src/main/AndroidManifest.xml"),
            File("telefon/app/src/main/AndroidManifest.xml")).firstOrNull { it.exists() }
        dogru(f != null, "manifest bulunamadı")
        val metin = f!!.readText()
        val b = Regex("<receiver\\b[^>]*MolaAlicisi[^>]*/>", RegexOption.DOT_MATCHES_ALL).find(metin)?.value
        dogru(b != null, "MolaAlicisi kendi kendine kapanan receiver olmalı (intent-filter yok)")
        dogru("android:exported=\"false\"" in b!!, "MolaAlicisi dışa kapalı olmalı")
    }

    // ------------------------------------------------------------ 3: widget ekleri
    test("widget: hedef çubuğu, seri ve koç satırı (özetten; PC koç yalnız özet yokken)") {
        val oz = GunOzeti(toplamSn = 3600, pcSn = 3600, telefonSn = 0, hedefSn = 7200, pcVar = true)
        val e = pencereEki(oz, pc(seri = PcSeri(5, true), koc = PcKoc(KocDurum.GERIDE, 42)), Evre.DURUYOR, gun) { 0 }
        esit(50, e.hedefYuzde)
        esit("60/120 dk", e.hedefMetni)
        esit("Seri 5 gün", e.seriMetni)
        // K-TEL-4: çubukla aynı sayı (özet), bayat PC `koc`u değil.
        esit(KocCumlesi.cumle(KocDurum.GERIDE, 60, null, gun, 0), e.kocSatiri)
        val yedek = pencereEki(null, pc(koc = PcKoc(KocDurum.GERIDE, 42)), Evre.DURUYOR, gun) { 0 }
        esit(KocCumlesi.cumle(KocDurum.GERIDE, 42, null, gun, 0), yedek.kocSatiri)
    }
    test("widget: PC koç yoksa yerel gün durumu; ders sürerken koç yok; dünkü PC verisi kullanılmaz") {
        val oz = GunOzeti(toplamSn = 7200, pcSn = 0, telefonSn = 7200, hedefSn = 7200, pcVar = false)
        esit(KocCumlesi.cumle(KocDurum.HEDEF_TAMAM, 0, null, gun, 2), pencereEki(oz, null, Evre.DURUYOR, gun) { 2 }.kocSatiri)
        esit(100, pencereEki(oz.copy(toplamSn = 9000), null, Evre.DURUYOR, gun) { 0 }.hedefYuzde)
        esit(null, pencereEki(oz, null, Evre.CALISIYOR, gun) { 0 }.kocSatiri)
        val dun = pc(simdi = T.minusDays(1), seri = PcSeri(9, true), koc = PcKoc(KocDurum.GERIDE, 5))
        val e = pencereEki(oz, dun, Evre.DURUYOR, gun) { 0 }
        esit(null, e.seriMetni)
        esit(KocCumlesi.cumle(KocDurum.HEDEF_TAMAM, 0, null, gun, 0), e.kocSatiri)
        val bos = pencereEki(oz.copy(hedefSn = 0), null, Evre.DURUYOR, gun) { 0 }
        esit(null, bos.hedefYuzde); esit(null, bos.kocSatiri)
    }

    // ------------------------------------------------------------ güvenlik incelemesi (12 Aralık): uç değerler
    test("güvenlik: uç mola bitişi ve uç PC saati durumu düşürmez, istisna atmaz") {
        fun m(bitis: String) = DurumEkleri.mola(mapOf("bitis" to bitis, "sure_sn" to 900L), T)
        esit(null, m("-999999999-01-01T00:00:00+18:00"))
        esit(null, m("+999999999-12-31T23:59:59-18:00"))
        esit(null, m("2026-12-12T08:59:59+03:00"))                         // 6 saatten eski
        dogru(m("2026-12-12T09:00:00+03:00") != null, "tam 6 saat önce kabul")
        esit(null, DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:10:00+03:00", "sure_sn" to 900L), OffsetDateTime.MAX))
        esit(null, DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:10:00+03:00", "sure_sn" to 900L), OffsetDateTime.MIN))
        @Suppress("UNCHECKED_CAST")
        val uc = Json.oku("""{"pc_adi":"PC","simdi":"+999999999-12-31T23:59:59-18:00","ders_aktif":null,"bugun":{"toplam_sn":0,"hedef_sn":0,"dersler":[]},"dersler":[],"mola_bakiye_sn":0,"seri":{"gun":2,"bugun_tuttu":false},"mola":{"bitis":"2026-12-12T15:10:00+03:00","sure_sn":900}}""") as Map<String, Any?>
        val d = Protokol.pcDurumuCoz(uc)
        esit(null, d.mola); esit(PcSeri(2, false), d.seri); esit("PC", d.pcAdi)
    }
    test("güvenlik: PC dersi bildirimi uç zamanlarda çökmez (null)") {
        val a = AktifDers(1, "Fizik", T.minusMinutes(20), AktifDersDurumu.MOLA)
        val uc = PcMola(OffsetDateTime.MIN, 600)
        esit(null, pcDersGosterimi(pc(aktif = a, mola = uc), simdiMs, true))
        esit(null, pcDersGosterimi(pc(aktif = a.copy(basladi = OffsetDateTime.MAX, durum = AktifDersDurumu.CALISIYOR)), simdiMs, true))
        esit(null, pcDersGosterimi(pc(aktif = a.copy(durum = AktifDersDurumu.CALISIYOR), simdi = OffsetDateTime.MIN), simdiMs, true))
        esit(null, pcDersGosterimi(pc(aktif = a, alindi = OffsetDateTime.MAX), simdiMs, true))
        esit(null, pcDersGosterimi(pc(aktif = a), Long.MIN_VALUE, true))
        dogru(pcDersGosterimi(pc(aktif = a), Long.MAX_VALUE, true) == null)
    }
    test("güvenlik: kilit ekranındaki PC ders adı kısaltılır, denetim karakteri yok") {
        val uzun = "M".repeat(5000)
        val k = kisaDersAdi(uzun)
        dogru(k.length <= PC_DERS_ADI_EN_COK, "uzunluk ${k.length}")
        dogru(k.endsWith("…"))
        esit("FizikTYT", kisaDersAdi(" Fizik\n\u0000TYT\u0007 "))
        val emoji = "a".repeat(PC_DERS_ADI_EN_COK - 2) + "😀😀😀"
        val e = kisaDersAdi(emoji)
        dogru(e.length <= PC_DERS_ADI_EN_COK && !e.dropLast(1).last().isHighSurrogate(), "vekil çift bölünmez")
        val a = AktifDers(1, uzun, T.minusMinutes(20), AktifDersDurumu.CALISIYOR)
        dogru(pcDersGosterimi(pc(aktif = a), simdiMs, true)!!.baslik.length <= "PC'de: ".length + PC_DERS_ADI_EN_COK)
        esit("Kısa", kisaDersAdi("Kısa"))
    }
    test("güvenlik: bitişi birkaç sn oynayan aynı PC molası ikinci bildirim çıkarmaz") {
        val ilk = MolaHatirlatmasi.pcMolasi(PcMola(T.plusMinutes(10), 900), T, 1_000_000L)
        // Sonraki eşitleme: PC bitişi 1 sn farklı yuvarladı (eski PC), ağ gecikmesi de var.
        val ikinci = MolaHatirlatmasi.pcMolasi(PcMola(T.plusMinutes(10).plusSeconds(1), 900), T.plusSeconds(90), 1_090_400L)
        dogru(ilk.kimlik != ikinci.kimlik)
        val korunan = MolaHatirlatmasi.pcKimligiKoru(ilk, ikinci)!!
        esit(ilk.kimlik, korunan.kimlik)
        esit(ikinci.bitisMs, korunan.bitisMs)
        val bir = MolaHatirlatmasi.simdiGosterilecek(ilk, ilk.bitisMs - 30_000, emptySet())!!
        esit(MolaUyariTuru.BIR_DK_KALDI, bir.tur)
        esit(null, MolaHatirlatmasi.simdiGosterilecek(korunan, ilk.bitisMs - 20_000, setOf(bir.anahtar)))
        // Gerçekten yeni (uzatılmış / sonraki) mola ve telefon molası korunmaz.
        val yeni = MolaHatirlatmasi.pcMolasi(PcMola(T.plusMinutes(30), 900), T, 1_000_000L)
        esit(yeni, MolaHatirlatmasi.pcKimligiKoru(ilk, yeni))
        val tel = IzlenenMola("t", ilk.bitisMs, 900, false)
        esit(tel, MolaHatirlatmasi.pcKimligiKoru(ilk, tel))
        esit(null, MolaHatirlatmasi.pcKimligiKoru(ilk, null))
        esit(ikinci, MolaHatirlatmasi.pcKimligiKoru(null, ikinci))
    }
}
