package com.opus.sayac.asama3

import com.opus.sayac.ag.DurumEkleri
import com.opus.sayac.ag.Json
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.GunOzeti
import com.opus.sayac.ui.bildirim.kisaDersAdi
import com.opus.sayac.ui.bildirim.pcDersGosterimi
import com.opus.sayac.ui.pencere.pencereEki
import com.opus.sayac.veri.AktifDers
import com.opus.sayac.veri.AktifDersDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.HizliEsitlemeKarari
import com.opus.sayac.veri.IzlenenMola
import com.opus.sayac.veri.KocCumlesi
import com.opus.sayac.veri.KocDurum
import com.opus.sayac.veri.MolaHatirlatmasi
import com.opus.sayac.veri.MolaUyariTuru
import com.opus.sayac.veri.MolaUyarisi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.PcKoc
import com.opus.sayac.veri.PcMola
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.File
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Günlük eklemeler güvenlik turu (12 Aralık) telefon düzeltmeleri K-TEL-1 … K-TEL-11 gerileme testleri
 * (/home/claude/wt/a4g/DUZELTILECEK.md). Saf Kotlin; Android'e bağlı kısımlar (JobScheduler, NetworkRequest, akış
 * bağlantısı) Cihazda denenir. TestKosucu.main çağırır.
 */

private val T0 = OffsetDateTime.parse("2026-12-12T15:00:00+03:00")
private const val DK = 60_000L

private fun pcd(
    mola: PcMola? = null, koc: PcKoc? = null, simdi: OffsetDateTime = T0, alindi: OffsetDateTime? = T0,
    alindiMono: Long? = null, aktif: AktifDers? = null,
) = PcDurumu("PC", simdi, aktif, BugunOzeti(0, 0, emptyList()), emptyList(), 0, alindi, null, mola, koc, alindiMono)

@Suppress("UNCHECKED_CAST")
private fun secimVakalari(): List<Map<String, Any?>> {
    val akis = Thread.currentThread().contextClassLoader?.getResourceAsStream("vektorler/koc_cumle.json")
    val metin = akis?.use { String(it.readBytes(), Charsets.UTF_8) }
        ?: listOf("src/test/resources/vektorler/koc_cumle.json", "app/src/test/resources/vektorler/koc_cumle.json")
            .map(::File).firstOrNull { it.isFile }?.readText(Charsets.UTF_8)
        ?: error("koc_cumle.json bulunamadı")
    return (Json.oku(metin) as Map<String, Any?>)["secim"] as? List<Map<String, Any?>> ?: error("secim bölümü yok")
}

fun gunlukGuvenlikTestleri() {
    // ------------------------------------------------------------ K-TEL-1: PC molası bilinmiyor / süresi doldu
    test("K-TEL-1: süresi dolmuş PC molası `mola: null` gelince korunur, \"bitti\" gösterilir") {
        val simdi = 10_000_000L
        val onceki = IzlenenMola("2026-12-12T15:00:00+03:00", simdi - 2_000, 900, pc = true)
        val m = MolaHatirlatmasi.pcSurdur(onceki, null, simdi)
        esit(onceki, m)
        esit(MolaUyariTuru.BITTI, MolaHatirlatmasi.simdiGosterilecek(m, simdi, emptySet())?.tur)
        // Bitişe birkaç sn kala (PC saati önde) de korunur: alarm kurulu kalır.
        val yakin = onceki.copy(bitisMs = simdi + 3_000)
        esit(yakin, MolaHatirlatmasi.pcSurdur(yakin, null, simdi))
        // Korunan mola GEC_KALMA_BITTI_MS sonra kendiliğinden düşer (tur 3, B4: geç gelen "bitti" bir kez gösterilir).
        esit(MolaUyariTuru.BITTI, MolaHatirlatmasi.simdiGosterilecek(m, onceki.bitisMs + MolaHatirlatmasi.GEC_KALMA_MS + 1, emptySet())?.tur)
        esit(null, MolaHatirlatmasi.simdiGosterilecek(m, onceki.bitisMs + MolaHatirlatmasi.GEC_KALMA_BITTI_MS + 1, emptySet()))
    }
    test("K-TEL-1: erken Devam (bitiş ileride) iptal; boş/boş boş; yeni doluysa kimlik koruma aynı") {
        val simdi = 10_000_000L
        esit(null, MolaHatirlatmasi.pcSurdur(IzlenenMola("k", simdi + 5 * DK, 900, true), null, simdi))
        esit(null, MolaHatirlatmasi.pcSurdur(null, null, simdi))
        // Telefon molası PC gibi korunmaz.
        esit(null, MolaHatirlatmasi.pcSurdur(IzlenenMola("t", simdi - 1_000, 300, false), null, simdi))
        val a = MolaHatirlatmasi.pcMolasi(PcMola(T0.plusMinutes(10), 900), T0, 1_000_000L)
        val b = MolaHatirlatmasi.pcMolasi(PcMola(T0.plusMinutes(10).plusSeconds(1), 900), T0, 1_000_000L)
        esit(MolaHatirlatmasi.pcKimligiKoru(a, b), MolaHatirlatmasi.pcSurdur(a, b, 0L))
        esit(b, MolaHatirlatmasi.pcSurdur(null, b, 0L))
    }
    test("K-TEL-1: süreç yeni açıldı, PC durumu bilinmiyor: kurulu alarmlara dokunulmaz") {
        val m = IzlenenMola("k", 1, 300, true)
        dogru(MolaHatirlatmasi.pcBilinmiyor(true, null, null, null, onbellekVar = false))
        dogru(!MolaHatirlatmasi.pcBilinmiyor(true, null, null, null, onbellekVar = true), "önbellek varsa bilinir")
        dogru(!MolaHatirlatmasi.pcBilinmiyor(true, m, null, null, false), "telefon molası sürüyor")
        dogru(!MolaHatirlatmasi.pcBilinmiyor(true, null, m, null, false), "telefon molası az önce bitti")
        dogru(!MolaHatirlatmasi.pcBilinmiyor(true, null, null, m, false), "PC molası izleniyordu")
        dogru(!MolaHatirlatmasi.pcBilinmiyor(false, null, null, null, false), "eşleşme yok: kesin yok, iptal")
    }

    // ------------------------------------------------------------ K-TEL-2: erken bıraktın hedefi
    test("K-TEL-2: günlük planı dolduran oturuma \"erken bıraktın\" denmez; önceki çalışma düşülür") {
        val v = 50L * 60
        val h = KocCumlesi.kocHedefSn(120L * 60, 80L * 60, v)
        esit(40L * 60, h)
        esit(KocDurum.DERS_BITTI to 0L, KocCumlesi.oturumSonu(45L * 60, h))
        esit(KocDurum.ERKEN_BIRAKTI to 75L, KocCumlesi.oturumSonu(45L * 60, KocCumlesi.kocHedefSn(120L * 60, 0, v)))
        esit(v, KocCumlesi.kocHedefSn(0, 80L * 60, v))                       // plan yok: bugünkü davranış
        esit(0L, KocCumlesi.kocHedefSn(120L * 60, 130L * 60, v))             // plan önceden doldu
        esit(KocDurum.DERS_BITTI to 0L, KocCumlesi.oturumSonu(45L * 60, 0))
        esit(120L * 60, KocCumlesi.kocHedefSn(120L * 60, -5, v))             // negatif önceki yok sayılır
    }

    // ------------------------------------------------------------ K-TEL-3: eşleşme kaldırılınca
    test("K-TEL-3: eşleşme yoksa PC molası izlenmez, PC dersi gösterilmez; önbellek silinebilir") {
        val pcm = IzlenenMola("k", 5 * DK, 900, true)
        esit(null, MolaHatirlatmasi.izlenecekPc(false, pcm, pcm, 0L))
        esit(pcm, MolaHatirlatmasi.izlenecekPc(true, null, pcm, 0L))
        val a = AktifDers(1, "Fizik", T0.minusMinutes(20), AktifDersDurumu.CALISIYOR)
        esit(null, pcDersGosterimi(pcd(aktif = a), T0.toInstant().toEpochMilli(), false))
        runBlocking {
            val d = SahteYerelDepo()
            d.pcDurumOnbellegiYaz(pcd(aktif = a))
            dogru(d.pcDurumOnbellegi() != null)
            d.pcDurumOnbellegiSil()
            esit(null, d.pcDurumOnbellegi())
        }
    }

    // ------------------------------------------------------------ K-TEL-4: widget koç satırı yerel özetten
    test("K-TEL-4: widget koç satırı çubukla aynı özetten; hedef yoksa gizli; PC koç yalnız yedek") {
        val g = LocalDate.of(2026, 12, 12)
        val oz = GunOzeti(toplamSn = 7200, pcSn = 7200, telefonSn = 0, hedefSn = 7200, pcVar = true)
        val bayat = pcd(koc = PcKoc(KocDurum.GERIDE, 60))
        esit(KocCumlesi.cumle(KocDurum.HEDEF_TAMAM, 0, null, g, 0), pencereEki(oz, bayat, Evre.DURUYOR, g) { 0 }.kocSatiri)
        val hedefsiz = pencereEki(oz.copy(hedefSn = 0), pcd(koc = PcKoc(KocDurum.HEDEF_TAMAM, 0)), Evre.DURUYOR, g) { 0 }
        esit(null, hedefsiz.kocSatiri)
        // Çift taban yuvarlama farkı yok: 3570 + 30 sn = 60 dk → hedef tamam (PC eski `koc` "1 dk eksik" dese de).
        val yuvarlama = pencereEki(oz.copy(toplamSn = 3600, hedefSn = 3600), pcd(koc = PcKoc(KocDurum.GERIDE, 1)), Evre.DURUYOR, g) { 1 }
        esit(KocCumlesi.cumle(KocDurum.HEDEF_TAMAM, 0, null, g, 1), yuvarlama.kocSatiri)
        // Özet yokken PC `koc` (yeni PC hedef 0'da `koc: null` gönderir: satır yok).
        esit(KocCumlesi.cumle(KocDurum.GERIDE, 60, null, g, 0), pencereEki(null, bayat, Evre.DURUYOR, g) { 0 }.kocSatiri)
        esit(null, pencereEki(null, pcd(koc = null), Evre.DURUYOR, g) { 0 }.kocSatiri)
    }

    // ------------------------------------------------------------ K-TEL-6: gösterildi denetimi ±5 sn
    test("K-TEL-6: bitişi 1 sn oynayan PC molası ikinci uyarı vermez; 30 sn fark yeni mola; telefon etkilenmez") {
        val gosterilen = setOf("pc|2026-12-12T10:00:00+03:00|BITTI")
        fun m(kimlik: String, pc: Boolean = true) = IzlenenMola(kimlik, 20 * DK, 900, pc)
        val bir = m("2026-12-12T10:00:01+03:00")
        dogru(MolaHatirlatmasi.gosterildiMi(MolaUyarisi(bir, MolaUyariTuru.BITTI, 0), gosterilen))
        dogru(MolaHatirlatmasi.bekleyenler(bir, 20 * DK, gosterilen).none { it.tur == MolaUyariTuru.BITTI })
        // Aynı an başka dilimde yazılmış: yine aynı mola.
        dogru(MolaHatirlatmasi.gosterildiMi(MolaUyarisi(m("2026-12-12T07:00:00Z"), MolaUyariTuru.BITTI, 0), gosterilen))
        val otuz = m("2026-12-12T10:00:30+03:00")
        dogru(MolaHatirlatmasi.bekleyenler(otuz, 20 * DK, gosterilen).any { it.tur == MolaUyariTuru.BITTI })
        // Tür ayrı: "1 dk kaldı" gösterildi diye "bitti" atlanmaz.
        val birDk = setOf("pc|2026-12-12T10:00:00+03:00|BIR_DK_KALDI")
        dogru(!MolaHatirlatmasi.gosterildiMi(MolaUyarisi(bir, MolaUyariTuru.BITTI, 0), birDk))
        // Telefon anahtarına tolerans yok; bozuk kayıtlar çökertmez.
        val tel = m("2026-12-12T10:00:01+03:00", pc = false)
        dogru(!MolaHatirlatmasi.gosterildiMi(MolaUyarisi(tel, MolaUyariTuru.BITTI, 0),
            setOf("tel|2026-12-12T10:00:00+03:00|BITTI")))
        val bozuk = setOf("pc|BITTI", "pc||BITTI", "pc|dün|BITTI", "pc|+999999999-12-31T23:59:59-18:00|BITTI")
        dogru(!MolaHatirlatmasi.gosterildiMi(MolaUyarisi(bir, MolaUyariTuru.BITTI, 0), bozuk))
        dogru(!MolaHatirlatmasi.gosterildiMi(MolaUyarisi(m("bozuk"), MolaUyariTuru.BITTI, 0), gosterilen))
    }

    // ------------------------------------------------------------ K-TEL-7: ağdan gelen ad ve kod
    test("K-TEL-7: kilit ekranı adında yön/biçim/ayırıcı karakterleri yok") {
        esit("Matik", kisaDersAdi("Mat‮ik "))
        esit("Fizik", kisaDersAdi("⁦Fi​zik⁩"))
        esit("AB", kisaDersAdi("A B "))
        esit("Kimya", kisaDersAdi("​ Kimya ﻿"))
        esit("Türkçe 😀", kisaDersAdi("Türkçe 😀"))                          // vekil çift (Cs) kalır
        esit("", kisaDersAdi("‮⁦"))
    }
    test("K-TEL-7: koç kodu yalnız geride / hedef_tamam") {
        esit(null, DurumEkleri.koc(mapOf("durum" to "erken_birakti", "eksik_dk" to 3L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to "ders_bitti", "eksik_dk" to 0L)))
        esit(null, DurumEkleri.koc(mapOf("durum" to "kisa_oturum", "eksik_dk" to 0L)))
        esit(PcKoc(KocDurum.GERIDE, 3), DurumEkleri.koc(mapOf("durum" to "geride", "eksik_dk" to 3L)))
        esit(PcKoc(KocDurum.HEDEF_TAMAM, 0), DurumEkleri.koc(mapOf("durum" to "hedef_tamam", "eksik_dk" to 0L)))
        esit(null, DurumEkleri.koc(null))                                    // K-PC-3: hedef 0 → `koc: null`
    }

    // ------------------------------------------------------------ K-TEL-8 / K-TEL-11: hızlı eşitleme
    test("K-TEL-8: art arda 2 ulaşılamama sonrası hızlı eşitleme bırakılır; ağa dönüş / başarı sıfırlar") {
        dogru(HizliEsitlemeKarari.hizliKalsinMi(0, false))
        dogru(HizliEsitlemeKarari.hizliKalsinMi(1, false))
        dogru(!HizliEsitlemeKarari.hizliKalsinMi(2, false))
        dogru(HizliEsitlemeKarari.hizliKalsinMi(2, true))
        var n = 0
        n = HizliEsitlemeKarari.ardisikUlasilamadi(n, false, false); esit(1, n)
        n = HizliEsitlemeKarari.ardisikUlasilamadi(n, null, false); esit(1, n)
        n = HizliEsitlemeKarari.ardisikUlasilamadi(n, false, false); esit(2, n)
        dogru(!HizliEsitlemeKarari.hizliKalsinMi(n, false))
        esit(0, HizliEsitlemeKarari.ardisikUlasilamadi(n, true, false))
        esit(0, HizliEsitlemeKarari.ardisikUlasilamadi(n, false, true))
        esit(1_001, HizliEsitlemeKarari.ardisikUlasilamadi(Int.MAX_VALUE, false, false))   // taşma yok
    }
    test("K-TEL-8: hızlı ve periyodik iş Wi-Fi taşıyıcısına bağlı (ölçülü Wi-Fi de)") {
        val kok = listOf(File("src/main/kotlin"), File("app/src/main/kotlin"), File("telefon/app/src/main/kotlin"))
            .firstOrNull { it.isDirectory }
        dogru(kok != null, "kaynak bulunamadı")
        val hizli = File(kok, "com/opus/sayac/arkaplan/HizliEsitleme.kt").readText()
        dogru("TRANSPORT_WIFI" in hizli && "setRequiredNetwork(" in hizli, "Wi-Fi taşıyıcısı şartı")
        dogru("NETWORK_TYPE_UNMETERED" !in hizli && "NET_CAPABILITY_NOT_METERED" !in hizli, "ölçülmeyen ağ şartı kalmamalı")
        // Periyodik iş de aynı şartla kurulur (ölçülü işaretli Wi-Fi'de hiç koşmuyordu); kurulu eski iş sürüm farkıyla
        // yenilenir (PeriyodikIsTestleri).
        val periyodik = File(kok, "com/opus/sayac/arkaplan/EsitlemeIsi.kt").readText()
        dogru("NETWORK_TYPE_UNMETERED" !in periyodik && "wifiAgi()" in periyodik, "periyodik iş de Wi-Fi taşıyıcısı")
    }
    test("K-TEL-11: çalışan hızlı işin kimliği yeniden kurulmaz / iptal edilmez") {
        val a = 4202; val b = 4203
        esit(a, HizliEsitlemeKarari.hedefKimlik(emptySet(), a, b))
        esit(b, HizliEsitlemeKarari.hedefKimlik(setOf(a), a, b))
        esit(a, HizliEsitlemeKarari.hedefKimlik(setOf(b), a, b))
        esit(null, HizliEsitlemeKarari.hedefKimlik(setOf(a, b), a, b))
    }

    // ------------------------------------------------------------ K-TEL-9: PC molası tekdüze saatle
    test("K-TEL-9: alindiMono varsa PC molası duvar saatinden bağımsız") {
        val mola = PcMola(T0.plusMinutes(10), 900)
        val p = pcd(mola = mola, alindiMono = 5_000_000L)
        val x = MolaHatirlatmasi.pcMolasiDurumdan(p, duvarMs = T0.toInstant().toEpochMilli(), monoMs = 5_000_000L)!!
        val y = MolaHatirlatmasi.pcMolasiDurumdan(p, duvarMs = T0.toInstant().toEpochMilli() + 3_600_000L, monoMs = 5_000_000L)!!
        esit(5_000_000L + 10 * DK, x.bitisMs)
        esit(x, y)                                                           // saat 1 sa ileri alındı: kayma yok
        // alindiMono yoksa eski yol (duvar saatiyle geçen süre).
        val eski = pcd(mola = mola)
        esit(5_000_000L + 10 * DK - 60_000L,
            MolaHatirlatmasi.pcMolasiDurumdan(eski, T0.toInstant().toEpochMilli() + 60_000L, 5_000_000L)!!.bitisMs)
        esit(null, MolaHatirlatmasi.pcMolasiDurumdan(pcd(mola = mola, alindi = null), 0L, 0L))
        esit(null, MolaHatirlatmasi.pcMolasiDurumdan(pcd(), 0L, 0L))
        esit(null, MolaHatirlatmasi.pcMolasiDurumdan(null, 0L, 0L))
    }

    // ------------------------------------------------------------ K-TEL-10: oturum sonu seçimi PC ile hizalı
    test("K-TEL-10: oturum sonu seçimi ortak vektörle (PC oturum_durumu ile) aynı") {
        val vakalar = secimVakalari()
        dogru(vakalar.size >= 8, "seçim vakası az")
        vakalar.forEach { v ->
            val beklenen = (KocDurum.koddan(v["durum"] as String) ?: error("durum ${v["durum"]}")) to (v["dk"] as Long)
            esit(beklenen, KocCumlesi.oturumSonu(v["net_sn"] as Long, v["hedef_sn"] as Long, v["gun_tamam"] as Boolean))
        }
    }
    test("K-TEL-10: 1 dk'dan kısa oturumda cümle yok; öncelik kısa > erken > hedef tamam > ders bitti") {
        esit(null, KocCumlesi.oturumSonuSecimi(5, 3000, true))
        esit(null, KocCumlesi.oturumSonuSecimi(59, 0))
        esit(KocDurum.KISA_OTURUM to 0L, KocCumlesi.oturumSonuSecimi(60, 3000))
        esit(KocDurum.ERKEN_BIRAKTI to 10L, KocCumlesi.oturumSonu(40 * 60, 50 * 60, gunTamam = true))
        esit(KocDurum.HEDEF_TAMAM to 0L, KocCumlesi.oturumSonu(50 * 60, 50 * 60, gunTamam = true))
        esit(KocDurum.DERS_BITTI to 0L, KocCumlesi.oturumSonu(50 * 60, 50 * 60))
    }
    test("K-TEL-10: iki vektör kopyası (PC tests/ ve telefon) aynıysa denetlenir") {
        val tel = listOf(File("src/test/resources/vektorler/koc_cumle.json"), File("app/src/test/resources/vektorler/koc_cumle.json"))
            .firstOrNull { it.isFile }
        val pc = listOf(File("../../tests/vektorler/koc_cumle.json"), File("../tests/vektorler/koc_cumle.json"),
            File("tests/vektorler/koc_cumle.json")).firstOrNull { it.isFile }
        // Yalnız depo kökü erişilebilirse (yerel/CI tam çekim) karşılaştırılır; PC kopyasında `secim` yoksa uyarı.
        if (tel != null && pc != null && "\"secim\"" in pc.readText()) esit(pc.readText(), tel.readText())
    }
}
