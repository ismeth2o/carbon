package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.zip.Deflater

/* `GET /v2/gecmis` (docs/sozlesme-esitleme.md §9): zlib açma ve sınırları, sayfa çözme, sahte PC'ye karşı sayfalama. */

private fun zlib(b: ByteArray, nowrap: Boolean = false): ByteArray {
    val d = Deflater(Deflater.BEST_COMPRESSION, nowrap)
    d.setInput(b); d.finish()
    val o = ByteArrayOutputStream(); val t = ByteArray(8192)
    while (!d.finished()) o.write(t, 0, d.deflate(t))
    d.end()
    return o.toByteArray()
}

private fun gunJson(g: String, vararg d: Pair<Long, Long>, t: Long = 0): Map<String, Any?> = linkedMapOf(
    "g" to g, "d" to d.associate { it.first.toString() to it.second },
    "s" to List(24) { if (it == 10) d.sumOf { p -> p.second } / 60 else 0L }, "k" to d.map { it.second }, "t" to t,
)

/**
 * kimlik.py / gecmis ucu davranışını taklit eden sahte PC: GET mührünü TAM yolla (sorgu dahil) açar, sayfa başına
 * [sayfaBoyu] VERİLİ gün verir, `sonraki` = sonraki verili gün; gövde = mühür(zlib(JSON)).
 */
private class GecmisPc(val kok: ByteArray) : HttpTasiyici {
    val gunler = sortedMapOf<String, Map<String, Any?>>()
    var sayfaBoyu = 2
    val yollar = mutableListOf<String>()
    var govdeyiBoz: ((ByteArray) -> ByteArray)? = null
    var sonrakiSabit: String? = null
    var kapali = false
    var ucYok = false                                           // eski PC sürümü: /v2/gecmis yok (404)
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (kapali) throw IOException("kapalı")
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val cz = (System.currentTimeMillis() / 1000).toString()
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val istekGovdesi = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val (durum, duz) = when {
            yol.startsWith(Protokol.YOL_GECMIS) && !ucYok -> {
                yollar += yol
                val sorgu = yol.substringAfter('?').split('&').associate { it.substringBefore('=') to it.substringAfter('=') }
                val bas = sorgu["bas"]
                val uygun = gunler.filterKeys { bas == null || it >= bas }.values.toList()
                val sayfa = uygun.take(minOf(sayfaBoyu, sorgu.getValue("adet").toInt()))
                val sonraki = sonrakiSabit ?: uygun.getOrNull(sayfa.size)?.get("g")
                val json = Json.yaz(linkedMapOf("surum" to 1, "uretim" to 1796664251, "gun_baslangic_saati" to 4,
                    "gunluk_hedef_sn" to 14400, "dersler" to listOf(mapOf("id" to 3, "ad" to "Matematik", "renk" to "#4F7DF3", "arsiv" to false)),
                    "gunler" to sayfa, "sonraki" to sonraki)).toByteArray()
                200 to (govdeyiBoz ?: { b: ByteArray -> zlib(b) })(json)
            }
            yol == Protokol.YOL_DURUM -> 200 to Json.yaz(mapOf("pc_adi" to "PC", "simdi" to OffsetDateTime.now().toString(),
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 14400, "dersler" to emptyList<Any>()), "dersler" to emptyList<Any>())).toByteArray()
            yol == Protokol.YOL_OTURUMLAR -> 200 to Json.yaz(mapOf("alinan" to
                Json.oku(String(istekGovdesi)).jNesne()["oturumlar"].jDizi().map { it.jNesne().metin("uuid") },
                "reddedilen" to emptyList<Any>())).toByteArray()
            yol == Protokol.YOL_ENGEL -> 503 to Json.yaz(mapOf("hata" to "site_engeli_kapali")).toByteArray()
            else -> 404 to Json.yaz(mapOf("hata" to "bulunamadi")).toByteArray()
        }
        val veri = KriptoV2.muhurle(p2t, duz, KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private fun kur(pc: GecmisPc, depo: SahteYerelDepo = SahteYerelDepo()): Pair<WifiEsitleme, SahteYerelDepo> {
    val kasa = BellekKasasi(EsKaydi(pc.kok, PcAdresi("192.168.1.5", 47815), "PC", null))
    return WifiEsitleme(kasa, depo, http = pc, bekle = {}) to depo
}

fun gecmisAgTestleri() {
    val kok = ByteArray(32).also { SecureRandom().nextBytes(it) }

    test("zlib: açılır; 4 MiB sınırı, eksik akış, ham deflate ve artık bayt reddedilir") {
        val metin = "{\"a\":1}".toByteArray()
        esit(String(metin), String(Sikistirma.zlibAc(zlib(metin))))
        val bomba = zlib(ByteArray(Sikistirma.EN_COK_ACIK + 1))
        dogru(bomba.size < 60 * 1024, "bomba küçük sıkışmalı")
        dogru(runCatching { Sikistirma.zlibAc(bomba) }.exceptionOrNull() is Sikistirma.Hata, "4 MiB aşımı hata olmalı")
        esit(Sikistirma.EN_COK_ACIK, Sikistirma.zlibAc(zlib(ByteArray(Sikistirma.EN_COK_ACIK))).size)   // tam sınır geçer
        val z = zlib(metin)
        dogru(runCatching { Sikistirma.zlibAc(z.copyOf(z.size - 3)) }.isFailure, "eksik akış")
        dogru(runCatching { Sikistirma.zlibAc(zlib(metin, nowrap = true)) }.isFailure, "zlib başlığı yok")
        dogru(runCatching { Sikistirma.zlibAc(z + byteArrayOf(1, 2)) }.isFailure, "artık bayt")
        dogru(runCatching { Sikistirma.zlibAc(metin) }.isFailure, "sıkıştırılmamış")
    }
    test("geçmiş: sayfa çözme ve doğrulama") {
        val iyi = linkedMapOf("surum" to 1L, "gun_baslangic_saati" to 4L, "gunluk_hedef_sn" to 14400L, "dersler" to emptyList<Any>(),
            "gunler" to listOf(gunJson("2026-12-06", 3L to 5400, 7L to 1200, t = 600)), "sonraki" to null)
        val s = ProtokolGecmis.gecmisSayfasiCoz(Json.oku(Json.yaz(iyi)))
        esit(mapOf(3L to 5400L, 7L to 1200L), s.gunler[0].dersSn); esit(600L, s.gunler[0].telefonSn)
        esit(6600L, s.gunler[0].saatSn[10]); esit(null, s.sonraki); esit(14400L, s.gunlukHedefSn)
        fun bozuk(f: (MutableMap<String, Any?>) -> Unit) =
            runCatching { ProtokolGecmis.gecmisSayfasiCoz(Json.oku(Json.yaz(LinkedHashMap(iyi).also(f)))) }.isFailure
        dogru(bozuk { it["surum"] = 2L }, "sürüm")
        dogru(bozuk { it["gunler"] = listOf(gunJson("2026-12-06", 3L to 60).toMutableMap().also { g -> g["s"] = listOf(1L) }) }, "s 24 değil")
        dogru(bozuk { it["gunler"] = listOf(gunJson("2026-12-06", 3L to -5)) }, "negatif süre")
        dogru(bozuk { it["gunler"] = listOf(gunJson("2026-13-06", 3L to 5)) }, "bozuk tarih")
        dogru(bozuk { it["sonraki"] = "yarın" }, "bozuk sonraki")
        // İsteğe bağlı "sd": ders -> 24 saatlik dakika; yoksa boş, bozuksa sayfa reddedilir
        esit(emptyMap<Long, List<Long>>(), s.gunler[0].dersSaatSn)
        val sdli = gunJson("2026-12-06", 3L to 5400, 7L to 1200).toMutableMap().also { g ->
            g["sd"] = mapOf("3" to List(24) { if (it == 10) 90L else 0L }, "7" to List(24) { if (it == 10) 20L else 0L })
        }
        val s2 = ProtokolGecmis.gecmisSayfasiCoz(Json.oku(Json.yaz(LinkedHashMap(iyi).also { it["gunler"] = listOf(sdli) })))
        esit(5400L, s2.gunler[0].dersSaatSn.getValue(3L)[10]); esit(1200L, s2.gunler[0].dersSaatSn.getValue(7L)[10])
        dogru(bozuk { it["gunler"] = listOf(sdli.toMutableMap().also { g -> g["sd"] = mapOf("3" to listOf(1L)) }) }, "sd 24 değil")
        dogru(bozuk { it["gunler"] = listOf(sdli.toMutableMap().also { g -> g["sd"] = mapOf("x" to List(24) { 0L }) }) }, "sd kimlik")
        dogru(bozuk { it["gunler"] = listOf(sdli.toMutableMap().also { g -> g["sd"] = mapOf("3" to List(24) { -1L }) }) }, "sd negatif")
        esit("/v2/gecmis?adet=120", ProtokolGecmis.gecmisYolu(null))
        esit("/v2/gecmis?bas=2026-12-01&adet=120", ProtokolGecmis.gecmisYolu(LocalDate.parse("2026-12-01")))
    }
    test("geçmiş: tüm sayfalar çekilir, sonraki bas olarak gider, yol mühre dahil") { runBlocking {
        val pc = GecmisPc(kok)
        listOf("2026-01-03", "2026-02-10", "2026-06-01", "2026-11-30", "2026-12-06").forEach { pc.gunler[it] = gunJson(it, 3L to 600) }
        val (ist, depo) = kur(pc)
        esit(AgSonucu.Basarili(5), ist.gecmisiCek(null))
        esit(listOf("/v2/gecmis?adet=120", "/v2/gecmis?bas=2026-06-01&adet=120", "/v2/gecmis?bas=2026-12-06&adet=120"), pc.yollar)
        esit(5, depo.pcGecmisi.value.gunler.size)
        esit(14400L, depo.pcGecmisi.value.gunlukHedefSn)
        esit(1, depo.pcGecmisi.value.kapsamlar.size)
        // PC'de silinen gün telefonda da kalkar
        pc.gunler.remove("2026-02-10"); pc.yollar.clear()
        esit(AgSonucu.Basarili(4), ist.gecmisiCek(null))
        dogru(LocalDate.parse("2026-02-10") !in depo.pcGecmisi.value.gunler)
    } }
    test("geçmiş: bozuk/bomba gövde ve ilerlemeyen sayfa veriyi değiştirmez") { runBlocking {
        val pc = GecmisPc(kok)
        pc.gunler["2026-12-01"] = gunJson("2026-12-01", 3L to 600)
        val (ist, depo) = kur(pc)
        esit(AgSonucu.Basarili(1), ist.gecmisiCek(null))
        val once = depo.pcGecmisi.value
        pc.gunler["2026-12-02"] = gunJson("2026-12-02", 3L to 600)
        pc.govdeyiBoz = { zlib(ByteArray(Sikistirma.EN_COK_ACIK + 10)) }
        val r = ist.gecmisiCek(null)
        dogru(r is AgSonucu.Hata && r.tur == AgHatasi.GECERSIZ && r.ayrinti?.startsWith("sıkıştırma") == true, "$r")
        esit(once, depo.pcGecmisi.value)
        pc.govdeyiBoz = { it }                                    // sıkıştırılmamış JSON
        dogru(ist.gecmisiCek(null) is AgSonucu.Hata); esit(once, depo.pcGecmisi.value)
        pc.govdeyiBoz = null; pc.sayfaBoyu = 1; pc.sonrakiSabit = "2026-11-01"   // geriye giden sonraki
        val r2 = ist.gecmisiCek(LocalDate.parse("2026-12-01"))
        dogru(r2 is AgSonucu.Hata && r2.ayrinti == "sayfa ilerlemiyor", "$r2")
    } }
    test("geçmiş: düzenli eşitleme ilk kez tümünü, sonra son 7 günü (+ gönderilen eski gün) çeker; hata eşitlemeyi bozmaz") { runBlocking {
        val pc = GecmisPc(kok)
        pc.gunler["2026-01-03"] = gunJson("2026-01-03", 3L to 600)
        val (ist, depo) = kur(pc)
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        esit(listOf("/v2/gecmis?adet=120"), pc.yollar)
        pc.yollar.clear()
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        val g = depo.pcGecmisi.value
        val yedi = g.pcGunu(OffsetDateTime.now()).minusDays(7)
        esit(listOf("/v2/gecmis?bas=$yedi&adet=120"), pc.yollar)
        // Çevrimdışı biriken 20 gün önceki oturum gönderilince o günden itibaren tazelenir.
        val b = OffsetDateTime.now().minusDays(20).withNano(0)
        depo.oturumKaydet(Oturum("eski", 3, b, b.plusMinutes(10), 600, listOf(Aralik(b, b.plusMinutes(10)))))
        pc.yollar.clear()
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        esit(listOf("/v2/gecmis?bas=${g.pcGunu(b)}&adet=120"), pc.yollar)
        esit(0, depo.gonderilmemisOturumlar().size)
        // Uç yoksa (eski PC: 404) eşitleme yine başarılı, geçmiş bozulmaz.
        val once = depo.pcGecmisi.value
        pc.ucYok = true
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        esit(once, depo.pcGecmisi.value)
    } }
    test("geçmiş: eşleşme kaldırılınca geçmiş silinir") { runBlocking {
        val pc = GecmisPc(kok)
        pc.gunler["2026-12-01"] = gunJson("2026-12-01", 3L to 600)
        val (ist, depo) = kur(pc)
        ist.gecmisiCek(null)
        dogru(!depo.pcGecmisi.value.bos)
        ist.eslesmeyiKaldir()
        dogru(depo.pcGecmisi.value.bos && depo.pcGecmisi.value.gunler.isEmpty())
    } }
    test("güvenlik (K-TEL-3/9): durum tekdüze saatle alınır; eşleşme kaldırılınca PC durum önbelleği silinir") { runBlocking {
        val pc = GecmisPc(kok)
        val depo = SahteYerelDepo()
        val kasa = BellekKasasi(EsKaydi(pc.kok, PcAdresi("192.168.1.5", 47815), "PC", null))
        val ist = WifiEsitleme(kasa, depo, http = pc, bekle = {}, tekduzeMs = { 123_456L })
        dogru(ist.simdiEsitle() is AgSonucu.Basarili)
        esit(123_456L, depo.pcDurumOnbellegi()?.alindiMono)
        dogru(depo.pcDurumOnbellegi()?.alindi != null)
        ist.eslesmeyiKaldir()
        esit(null, depo.pcDurumOnbellegi())
        // Tekdüze saat okunamazsa (taklit android.jar) durum yine alınır, alindiMono yok (eski duvar saati yolu).
        val (ist2, depo2) = kur(GecmisPc(kok))
        dogru(ist2.simdiEsitle() is AgSonucu.Basarili)
        dogru(depo2.pcDurumOnbellegi() != null)
        val r = WifiEsitleme(BellekKasasi(EsKaydi(kok, PcAdresi("192.168.1.5", 47815), "PC", null)), SahteYerelDepo(),
            http = GecmisPc(kok), bekle = {}, tekduzeMs = { throw IllegalStateException("yok") }).durumAl()
        esit(null, (r as AgSonucu.Basarili).deger.alindiMono)
    } }
}
