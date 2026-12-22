package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.ISLENEN_KAPANIS_SINIRI
import com.opus.sayac.ui.ana.KAPANIS_SAAT_PAYI_MS
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.kapanisKarari
import com.opus.sayac.ui.ana.surenOturum
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.HaftaOzetiKurali
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PlanliNiyetKurali
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteKapanisGecmisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.File
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Saldırı benzetimi 7 (2026-12-11), telefon tarafı: PC tarafı araclar/saldiri/saldirilar.py'de (planlı saat yazımı,
 * yapılan şişirme, zehirli birleştirme). Burada PC'nin Python benzetiminin ulaşamadığı yüzeyler, saf Kotlin:
 *  - Keşif kaçırma: PC'nin IP'si değişince ağdaki sahte "PC" UDP keşfine cevap verir (aktarıcı, başka yolun mühürlü
 *    cevabı, telefonun kendi mührünün yansıtılması, şifresiz 403/503, yerel olmayan adres, listeyi 8 sahteyle doldurma).
 *  - Sahte zorla durdurma kaydı: saat ileri/geri alınıp uygulama kapatılınca sayaç yanlış durmasın / durmamazlık etmesin.
 *  - Düşmanca bildirim niyeti: dışa açık AnaEtkinlik'e `planli_ders` jetonsuz/tahminli; manifest dışa açıklığı.
 *  - Planlı/yapılan özetini şişirme (PC cevabında yinelenen / aşırı `yapilan`).
 */

private val S7_ESKI = PcAdresi("192.168.1.5", 47815)
private val S7_YENI = PcAdresi("192.168.1.23", 47815)

/** Ev ağı: gerçek PC [pc] adresinde; [sahteler] ağdaki başka cihazlar (gerçek PC'ye aktarabilir: [gercek]). */
private class Ag7(val kok: ByteArray) : HttpTasiyici {
    var saatSn = 1_800_000_000L
    var pc: PcAdresi? = S7_ESKI
    val sahteler = mutableMapOf<PcAdresi, (String, String, Map<String, String>, ByteArray) -> HamCevap>()
    val istekler = mutableListOf<Pair<PcAdresi, String>>()
    val yakalanan = mutableMapOf<String, HamCevap>()
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        istekler += adres to "$metot $yol"
        sahteler[adres]?.let { return it(metot, yol, basliklar, govde) }
        if (adres != pc) throw IOException("bağlantı reddedildi")
        return gercek(metot, yol, basliklar, govde)
    }

    /** Gerçek PC'nin cevabı (mühürlü; isteği K_kok ile açamazsa şifresiz 401). */
    fun gercek(metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray): HamCevap {
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n)) ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val (durum, nesne) = when (yol) {
            Protokol.YOL_DURUM -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2027-01-15T10:00:00+03:00",
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()),
                "dersler" to emptyList<Any>())
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val cz = saatSn.toString()
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
            .also { yakalanan[yol] = it }
    }
}

private class Kesif7(var adaylar: List<PcAdresi> = emptyList()) : PcKesifci {
    override fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = adaylar
}

private class Kurulum7(val ag: Ag7, val kesif: Kesif7, val kasa: BellekKasasi, val ist: WifiEsitleme)

private fun kur7(): Kurulum7 {
    val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
    val ag = Ag7(kok)
    val kesif = Kesif7()
    val kasa = BellekKasasi(EsKaydi(kok, S7_ESKI, "EV-PC", 1_799_999_000_000L))
    val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = ag, kesifci = kesif, saatMs = { ag.saatSn * 1000 }, bekle = {})
    return Kurulum7(ag, kesif, kasa, ist)
}

// ------------------------------------------------------------ zorla durdurma yardımcıları
private val S7_T0 = OffsetDateTime.parse("2027-01-15T14:00:00+03:00")
private fun s7(n: Long) = S7_T0.plusSeconds(n)
private fun s7ms(z: OffsetDateTime) = z.toInstant().toEpochMilli()
private const val GUN_MS = 86_400_000L
private val S7_DERS = Ders(3, "Kimya", "#B48CFF", 50 * 60)
/** 14:00'te başlayan, 14:20-14:25 duraklatılmış, 14:25'ten (s7(1500)) beri süren ders. */
private fun s7Suren(): Sayac = Sayac().basla(S7_DERS, "u7", S7_T0).duraklat(s7(1200)).devam(s7(1500))
private fun kullanici(ms: Long) = SurecKapanisi(ms, kullaniciDurdurdu = true)

internal fun saldiri7Testleri() {
    // ======================================================== keşif kaçırma (PC adresi yeniden bulunurken)
    test("saldırı 7 · keşif: aktarıcı sahte PC benimsenir ama içeriği değiştiremez, anahtar/ad korunur (KISMEN)") { runBlocking {
        val k = kur7()
        val aktarici = PcAdresi("192.168.1.66", 47815)
        var bozuk = false
        k.ag.sahteler[aktarici] = { m, y, b, g ->
            val c = k.ag.gercek(m, y, b, g)
            if (!bozuk) c else HamCevap(c.durum, c.basliklar, c.govde.copyOf().also { it[it.size - 1] = (it[it.size - 1].toInt() xor 1).toByte() })
        }
        k.ag.pc = S7_YENI                                       // gerçek PC yeni adreste ama keşifte önce aktarıcı
        k.kesif.adaylar = listOf(aktarici, S7_YENI)
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(aktarici, k.kasa.kayit!!.adres)                    // tasarım gereği: mühürlü cevabı geçiren benimsenir
        bozuk = true                                            // aktarıcı artık cevabı kurcalıyor
        val r = k.ist.durumAl()
        dogru(r is AgSonucu.Hata && r.tur == AgHatasi.IMZA_GECERSIZ, "kurcalanmış cevap kullanılmamalı: $r")
        // düz (şifresiz) sahte JSON da kabul edilmez
        k.ag.sahteler[aktarici] = { _, _, b, _ ->
            HamCevap(200, mapOf(Protokol.BASLIK_ZAMAN to k.ag.saatSn.toString(), Protokol.BASLIK_NONCE to b.getValue(Protokol.BASLIK_NONCE)),
                """{"pc_adi":"SAHTE","simdi":"2027-01-15T10:00:00+03:00"}""".toByteArray())
        }
        dogru(k.ist.durumAl() !is AgSonucu.Basarili, "şifresiz cevap reddedilmeli")
        esit("EV-PC", k.kasa.kayit!!.pcAdi)
        dogru(k.kasa.kayit!!.kok.contentEquals(k.ag.kok), "anahtar değişmemeli")
    } }

    test("saldırı 7 · keşif: başka yolun mühürlü cevabı, yansıtılan istek mührü, şifresiz 403/503, aynı IP başka kapı benimsenmez") { runBlocking {
        val k = kur7()
        dogru(k.ist.engelAl() is AgSonucu.Hata)                 // gerçek PC'nin /v2/engel (404) cevabı yakalanır
        val engelCevabi = k.ag.yakalanan.getValue(Protokol.YOL_ENGEL)
        val baskaYol = PcAdresi("192.168.1.70", 47815)
        val yansit = PcAdresi("192.168.1.71", 47815)
        val y403 = PcAdresi("192.168.1.72", 47815)
        val y503 = PcAdresi("192.168.1.73", 47815)
        val ayniIp = PcAdresi(S7_ESKI.ip, 47816)
        k.ag.sahteler[baskaYol] = { _, _, b, _ ->
            HamCevap(200, engelCevabi.basliklar + (Protokol.BASLIK_NONCE to b.getValue(Protokol.BASLIK_NONCE)), engelCevabi.govde)
        }
        k.ag.sahteler[yansit] = { _, _, b, _ ->
            HamCevap(200, mapOf(Protokol.BASLIK_ZAMAN to b.getValue(Protokol.BASLIK_ZAMAN), Protokol.BASLIK_NONCE to b.getValue(Protokol.BASLIK_NONCE)),
                KriptoV2.hexCoz(b[Protokol.BASLIK_MUHUR]) ?: ByteArray(0))
        }
        k.ag.sahteler[y403] = { _, _, _, _ -> HamCevap(403, emptyMap(), """{"hata":"onay_bekliyor"}""".toByteArray()) }
        k.ag.sahteler[y503] = { _, _, _, _ -> HamCevap(503, emptyMap(), """{"hata":"mesgul"}""".toByteArray()) }
        k.ag.sahteler[ayniIp] = { _, _, _, _ -> HamCevap(200, emptyMap(), ByteArray(48)) }
        k.ag.pc = null
        k.kesif.adaylar = listOf(baskaYol, yansit, y403, y503, ayniIp)
        val r = k.ist.durumAl()
        dogru(r is AgSonucu.Hata && r.tur == AgHatasi.ULASILAMIYOR, "ulaşılamıyor kalmalı: $r")
        esit(S7_ESKI, k.kasa.kayit!!.adres)
        for (a in k.kesif.adaylar) esit(1, k.ag.istekler.count { it.first == a })   // her aday yalnız bir kez denendi
    } }

    test("saldırı 7 · keşif: yerel olmayan / geçersiz kapılı adaylara hiç bağlanılmaz") { runBlocking {
        val k = kur7()
        k.ag.pc = null
        val kotu = listOf(PcAdresi("8.8.8.8", 47815), PcAdresi("127.0.0.1", 47815), PcAdresi("0.0.0.0", 47815),
            PcAdresi("224.0.0.1", 47815), PcAdresi("255.255.255.255", 47815), PcAdresi("192.168.1.30", 80),
            PcAdresi("192.168.1.30", 70000), PcAdresi("192.168.001.30", 47815), PcAdresi("192.168.1.30 ", 47815),
            PcAdresi("evpc.local", 47815), PcAdresi("100.64.0.1", 47815), PcAdresi("172.32.0.1", 47815))
        k.kesif.adaylar = kotu
        dogru(k.ist.durumAl() is AgSonucu.Hata)
        esit(emptyList<PcAdresi>(), k.ag.istekler.map { it.first }.filter { it in kotu })
        esit(S7_ESKI, k.kasa.kayit!!.adres)
    } }

    test("saldırı 7 · keşif: düşmanca UDP cevap metni ayrıştırılmaz; önce gelen 8 sahte cevap gerçek PC'yi dışarıda bırakamaz (DÜZELTİLDİ)") { runBlocking {
        for (m in listOf("OPUS!v2 80 PC", "OPUS!v2 70000", "OPUS!v2 ٤٧٨١٥", "OPUS!v2 +4781",
            "OPUS!v2 047815", "OPUS!v1 47815", "opus!v2 47815", "OPUS!v2", "", "OPUS!v2 -1", "OPUS!v2 4781٥",
            "OPUS!v2\t47815", "OPUS!v2 ４７８１５")) {
            esit(null, UdpKesif.cevapCoz(m))
        }
        esit(47815, UdpKesif.cevapCoz("OPUS!v2 47815 EV-PC"))
        val bulunan = LinkedHashMap<String, PcAdresi>()
        for (i in 1..UdpKesif.EN_COK_PC) dogru(UdpKesif.cevapEkle(bulunan, "192.168.1.${100 + i}", "OPUS!v2 47815 X"))
        dogru(UdpKesif.cevapEkle(bulunan, S7_YENI.ip, "OPUS!v2 47815 EV-PC"), "gerçek PC yine listeye girer")
        dogru(!UdpKesif.cevapEkle(bulunan, "192.168.1.101", "OPUS!v2 47816 X"), "aynı IP ikinci kez eklenmez")
        // Yeniden keşif: sahteler (bağlanılamaz) denenir, gerçek PC mühürlü cevapla bulunur ve benimsenir.
        val k = kur7()
        k.ag.pc = S7_YENI
        k.kesif.adaylar = bulunan.values.toList()
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(S7_YENI, k.kasa.kayit!!.adres)
    } }

    // ======================================================== sahte / kurcalanmış zorla durdurma kaydı
    test("saldırı 7 · kapanış: saat ileri alınıp kapatıldı, açmadan düzeltildi -> açık aralık sayılmaz (DÜZELTİLDİ)") {
        // Eskiden kapanış şimdiye çekiliyordu: uygulama (ve engel) ölüyken geçen 50 dk çalışma sayılıyordu.
        val k = kapanisKarari(s7Suren(), listOf(kullanici(s7ms(s7(2100)) + GUN_MS)), emptySet(), s7(5400))
        esit(Evre.DURAKLATILDI, k.sayac!!.evre)
        esit(s7(1500), k.durduAn)
        esit(20L * 60, k.sayac!!.gecenSn(s7(5400)))
    }
    test("saldırı 7 · kapanış: saat geri/ileri alınmış ve açılışta hâlâ öyle -> gerçek kapanış anında durur (DÜZELTİLDİ)") {
        // geri: duvar saati 1 gün geride (güvenli − duvar = +1 gün); eskiden kapanış aralıktan önce görünüp yok sayılıyordu
        val geri = kapanisKarari(s7Suren(), listOf(kullanici(s7ms(s7(2100)) - GUN_MS)), emptySet(), s7(5400), duvarFarkiMs = GUN_MS)
        esit(s7(2100), geri.durduAn)
        esit(30L * 60, geri.sayac!!.gecenSn(s7(5400)))
        val ileri = kapanisKarari(s7Suren(), listOf(kullanici(s7ms(s7(2100)) + GUN_MS)), emptySet(), s7(5400), duvarFarkiMs = -GUN_MS)
        esit(s7(2100), ileri.durduAn)
        // işlenen kayıt ham (duvar saatli) zamanı tutar: ikinci açılışta yine işlenmez
        esit(setOf(s7ms(s7(2100)) - GUN_MS), geri.islenenler)
        esit(null, kapanisKarari(geri.sayac!!.devam(s7(5400)), listOf(kullanici(s7ms(s7(2100)) - GUN_MS)), geri.islenenler,
            s7(6000), duvarFarkiMs = GUN_MS).sayac)
    }
    test("saldırı 7 · kapanış: dürüst saat farkı (güvenli saat PC'ye çekilmiş, 10 dk ileride) kapanışı kaçırmaz") {
        val fark = 10 * 60_000L
        // gerçek kapanış güvenli saatle 14:30; duvar saati 10 dk geride yazdı (14:20 < aralık başı 14:25)
        val k = kapanisKarari(s7Suren(), listOf(kullanici(s7ms(s7(1800)) - fark)), emptySet(), s7(5400), duvarFarkiMs = fark)
        esit(s7(1800), k.durduAn)
        // pay içindeki ileri tarih şimdiye çekilir (cezalandırma yok)
        val p = kapanisKarari(s7Suren(), listOf(kullanici(s7ms(s7(5400)) + KAPANIS_SAAT_PAYI_MS)), emptySet(), s7(5400))
        esit(s7(5400), p.durduAn)
    }
    test("saldırı 7 · kapanış: uç zamanlar (Long.MAX/MIN, 0, -1) taşmaz; çökme/bellek kapanışları hiç durdurmaz") {
        for (fark in listOf(0L, GUN_MS, -GUN_MS, Long.MAX_VALUE, Long.MIN_VALUE)) {
            val k = kapanisKarari(s7Suren(), listOf(kullanici(Long.MAX_VALUE)), emptySet(), s7(5400), fark)
            dogru(k.sayac == null || k.durduAn == s7(1500), "MAX ($fark): ${k.durduAn}")
            for (z in listOf(Long.MIN_VALUE, 0L, -1L)) {
                val r = kapanisKarari(s7Suren(), listOf(kullanici(z)), emptySet(), s7(5400), fark)
                dogru(r.sayac == null || r.durduAn == s7(1500) || r.durduAn == s7(5400), "$z ($fark): ${r.durduAn}")
            }
        }
        val diger = listOf(-GUN_MS, 0L, GUN_MS).map { SurecKapanisi(s7ms(s7(2100)) + it, kullaniciDurdurdu = false) }
        esit(null, kapanisKarari(s7Suren(), diger, emptySet(), s7(5400), GUN_MS).sayac)
    }
    test("saldırı 7 · kapanış: 1000 kapanış seli en erkeninde durdurur, kayıt sınırlı kalır") {
        val sel = (0 until 1000).map { kullanici(s7ms(s7(1600 + it.toLong()))) }
        val k = kapanisKarari(s7Suren(), sel, emptySet(), s7(5400))
        esit(s7(1600), k.durduAn)
        dogru(k.islenenler.size <= ISLENEN_KAPANIS_SINIRI)
    }
    test("saldırı 7 · kapanış/AnaModel: duvar saati farkı geri yüklemede kullanılır") { runBlocking {
        val depo = SahteYerelDepo()
        depo.surenOturumYaz(s7Suren().surenOturum())
        val gecmis = SahteKapanisGecmisi(listOf(kullanici(s7ms(s7(2100)) - GUN_MS)))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), gecmis)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { s7(5400) }, duvarFarkiMs = { GUN_MS })
        m.geriYukleme.join()
        esit(Evre.DURAKLATILDI, m.sayac.value.evre)
        esit(s7(2100), m.kapanisNotu.value)
        // fark okunamazsa (istisna) 0 sayılır, geri yükleme çökmez
        val depo2 = SahteYerelDepo()
        depo2.surenOturumYaz(s7Suren().surenOturum())
        val b2 = Bagimliliklar(depo2, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), SahteKapanisGecmisi(listOf(kullanici(s7ms(s7(2100))))))
        val m2 = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { s7(5400) }, duvarFarkiMs = { error("okunamadı") })
        m2.geriYukleme.join()
        esit(s7(2100), m2.kapanisNotu.value)
    } }

    // ======================================================== düşmanca bildirim niyeti
    test("saldırı 7 · niyet: başka uygulamanın planli_ders ekstrası jetonsuz / tahminle ders seçtiremez") {
        val j = PlanliNiyetKurali.yeniJeton()
        val k = PlanliNiyetKurali
        esit(null, k.ders(7L, j.uppercase(), j, false))                         // büyük harf
        esit(null, k.ders(7L, " " + j.drop(1), j, false))
        esit(null, k.ders(7L, j.dropLast(1) + "\u0000", j, false))
        esit(null, k.ders(7L, "ａ".repeat(32), j, false))                    // tam genişlik harfler (bayt uzunluğu farklı)
        esit(null, k.ders(7L, j, j.dropLast(2), false))                         // bozuk kayıtlı jeton
        esit(null, k.ders(Long.MIN_VALUE, j, j, false))
        val r = SecureRandom()
        var kabul = 0
        repeat(20_000) { if (k.ders(7L, PlanliNiyetKurali.yeniJeton(r), j, false) != null) kabul++ }
        esit(0, kabul)
        esit(7L, k.ders(7L, j, j, false))                                       // kontrol: bildirimin kendisi
    }
    test("saldırı 7 · niyet: manifestte yalnız başlatıcı dışa açık; Başla/sayaç alıcıları dışa kapalı") {
        val f = listOf(File("src/main/AndroidManifest.xml"), File("app/src/main/AndroidManifest.xml"),
            File("telefon/app/src/main/AndroidManifest.xml")).firstOrNull { it.exists() }
        dogru(f != null, "manifest bulunamadı (çalışma dizini telefon/app olmalı)")
        val metin = f!!.readText()
        val bilesenler = Regex("<(activity|service|receiver|provider)\\b[^>]*>", RegexOption.DOT_MATCHES_ALL).findAll(metin).map { it.value }.toList()
        dogru(bilesenler.size >= 7, "bileşenler okunamadı")
        val acik = bilesenler.filter { "android:exported=\"true\"" in it }
        esit(1, acik.size)
        dogru(".AnaEtkinlik" in acik[0], "yalnız AnaEtkinlik: $acik")
        for (ad in listOf("PlanliHatirlatmaAlicisi", "SayacEylemAlicisi", "AcilisAlicisi")) {
            val b = bilesenler.first { ad in it }
            dogru("android:exported=\"false\"" in b, "$ad dışa kapalı olmalı")
        }
        dogru("<provider" !in metin, "dışa veri sağlayıcı yok")
    }

    // ======================================================== planlı / yapılan özeti şişirme
    test("saldırı 7 · özet: yinelenen / aşırı 'yapilan' planlı-yapılan oranını şişiremez") {
        fun hafta(yapilan: String): String {
            val gunler = (0..6).joinToString(",") { i ->
                val t = LocalDate.parse("2026-12-07").plusDays(i.toLong())
                "{\"tarih\":\"$t\",\"gun\":$i,\"ad\":\"G\",\"plan\":[{\"ders_id\":1,\"dk\":60}],\"iptal\":false,\"gecmis\":${i < 2}," +
                    "\"bugun\":${i == 2}" + (if (i == 0) ",\"yapilan\":$yapilan" else "") + "}"
            }
            return "{\"surum\":1,\"hafta\":\"2026-12-07\",\"bugun\":\"2026-12-09\",\"dersler\":[{\"id\":1,\"ad\":\"M\",\"renk\":\"\"}]," +
                "\"gunler\":[$gunler],\"gunluk_azami_dk\":1440,\"imza\":\"00000000ed3cd685\"}"
        }
        val yinelenen = ProtokolProgram.programHaftasiCoz(Json.oku(hafta("[{\"ders_id\":1,\"dk\":1000},{\"ders_id\":1,\"dk\":1000}]")))
        val oz = HaftaOzetiKurali.ozet(yinelenen).single()
        dogru(oz.yapilanDk <= 1000, "yinelenen kayıt toplanmamalı: ${oz.yapilanDk}")
        dogru(oz.oran <= 1f, "oran en çok %100")
        esit(420, oz.planDk)
        for ((ad, y) in listOf("2 günden fazla" to "[{\"ders_id\":1,\"dk\":2881}]", "eksi" to "[{\"ders_id\":1,\"dk\":-5}]",
            "kesirli" to "[{\"ders_id\":1,\"dk\":1.5}]", "metin" to "[{\"ders_id\":1,\"dk\":\"60\"}]",
            "taşan" to "[{\"ders_id\":1,\"dk\":1e400}]", "501 ders" to (0..500).joinToString(",", "[", "]") { "{\"ders_id\":$it,\"dk\":1}" })) {
            val r = runCatching { ProtokolProgram.programHaftasiCoz(Json.oku(hafta(y))) }
            dogru(r.isFailure && r.exceptionOrNull() is Json.Hata, "$ad: ${r.exceptionOrNull()}")
        }
        // listede olmayan dersin yapılanı özete girmez
        val yabanci = ProtokolProgram.programHaftasiCoz(Json.oku(hafta("[{\"ders_id\":99,\"dk\":600}]")))
        esit(listOf(1L), HaftaOzetiKurali.ozet(yabanci).map { it.dersId })
        esit(0, HaftaOzetiKurali.ozet(yabanci).single().yapilanDk)
    }
}
