package com.opus.sayac.asama3

import com.opus.sayac.ag.AcilCozucu
import com.opus.sayac.ag.AnahtarKasasi
import com.opus.sayac.ag.EsKaydi
import com.opus.sayac.ag.HamCevap
import com.opus.sayac.ag.HttpTasiyici
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.KriptoV2
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolTakvim
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.dogru
import com.opus.sayac.engel.EngelHali
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.AcilSecenek
import com.opus.sayac.veri.AcilSonucu
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.DegisiklikTuru
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import com.opus.sayac.veri.sahte.SahteAcilIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Aşama 3, A2 işinin birim testleri (TestKosucu bunu çağırır). Bu dosya yalnız A2 işine aittir.
 * Fikir 2: saatli engelde gevşetme yarından geçerli + günde 1 acil hak (veri/AcilHak.kt, ag/AcilProtokol.kt,
 * WifiEsitleme.takvimAcil, TakvimKurali.aktif / EngelHali koruma istisnası, sahte istemci).
 */

private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun p(g: Int, b: Int, e: Int) = TakvimPenceresi(g, b, e)
private fun tarih(gun: Int) = LocalDate.of(2026, 12, gun)
private const val IMZA = "0123456789abcdef"
private const val SAAT = 3600L

/** Her gün 17:00–19:00 (9 Aralık 2026 Çarşamba). */
private val HER_GUN = (0..6).map { p(it, 1020, 1140) }
private fun cizelge(acil: AcilHak? = null, pencereler: List<TakvimPenceresi> = HER_GUN) =
    TakvimCizelgesi(180, listOf(TakvimSurumu(sn(1, 0), pencereler)), IMZA, true, acil)

/** Çarşamba 17:00–19:00 takvim cevabı; [acil] ham JSON (null: alan yok). */
private fun takvimJson(acil: String?, simdi: Long = sn(9, 12)): String =
    """{"surum":1,"simdi":$simdi,"ofset_dk":180,"surumler":[{"gecerli":5,"pencereler":[[2,1020,1140]]}],""" +
        """"imza":"$IMZA","gevsetme_izni":true,"kurallar":{}""" + (acil?.let { ""","acil":$it""" } ?: "") + "}"

private class A2Kasa(var kayit: EsKaydi?) : AnahtarKasasi {
    override fun ozet() = kayit
    override fun oku() = kayit
    override fun yaz(kayit: EsKaydi) { this.kayit = kayit }
    override fun sil() { kayit = null }
}

/** kimlik.py mühürünü taklit eden sahte PC: takvim GET ve acil POST uçları (B2'nin sözleşmesi). */
private class AcilPc(val kok: ByteArray) : HttpTasiyici {
    var kullanilan: String? = null
    var bugun = "2026-12-09"
    var anaYolYok = false                // PC acil ucunu yedek yolda sunar
    var ucYok = false                    // eski PC: acil ucu yok
    var kapali = false
    var acilAlani: String? = null        // null değilse cevaptaki acil alanını ezer (bozuk alan denemesi)
    val istekler = mutableListOf<Pair<String, String>>()   // gövde, dolgu (sondaki boşluk) atılmış hâliyle
    val hamBoylar = mutableListOf<Int>()                    // mühür açılmış gövdenin dolgulu boyu
    private val r = SecureRandom()

    private fun takvim(): String {
        val acil = acilAlani ?: """{"kalan":${if (kullanilan == bugun) 0 else 1},"gun":${kullanilan?.let { "\"$it\"" } ?: "null"}}"""
        return takvimJson(acil, simdi = OffsetDateTime.parse("${bugun}T12:00:00+03:00").toEpochSecond())
    }

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (kapali) throw IOException("kapalı")
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duzIstek = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        istekler += yol to String(duzIstek).trimEnd()   // PC JSON'u sondaki dolguyu yok sayar
        hamBoylar += duzIstek.size
        val acilYolu = if (anaYolYok) Protokol.YOL_TAKVIM_ACIL_YEDEK else Protokol.YOL_TAKVIM_ACIL
        val (durum, cevap) = when {
            metot == "GET" && yol == Protokol.YOL_TAKVIM -> 200 to takvim()
            metot == "POST" && yol == acilYolu && !ucYok -> {
                val gun = (Json.oku(String(duzIstek)) as Map<*, *>)["gun"] as String
                when {
                    gun != bugun -> 400 to """{"hata":"gecersiz"}"""
                    kullanilan == gun -> 409 to """{"hata":"hak_yok"}"""
                    else -> { kullanilan = gun; 200 to takvim() }
                }
            }
            else -> 404 to """{"hata":"bulunamadi"}"""
        }
        val cz = (System.currentTimeMillis() / 1000).toString()
        val veri = KriptoV2.muhurle(p2t, cevap.toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private fun istemci(pc: AcilPc) =
    WifiEsitleme(A2Kasa(EsKaydi(pc.kok, PcAdresi("192.168.1.5", 47815), "PC", null)), SahteYerelDepo(), http = pc, bekle = {})

internal fun a2Testleri() {
    // ------------------------------------------------------------ protokol
    test("A2 protokol: geçerli acil alanı çözülür (kalan 1 / gun null, kalan 0 / gun bugün)") {
        esit(AcilHak(1, null), ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"kalan":1,"gun":null}"""))).acil)
        esit(AcilHak(0, tarih(9)), ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"kalan":0,"gun":"2026-12-09"}"""))).acil)
        esit(AcilHak(1, tarih(8)), ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"kalan":1,"gun":"2026-12-08"}"""))).acil)
    }
    test("A2 protokol: bozuk acil alanı yalnız kendisi yok sayılır, takvim yine kullanılır") {
        for (kotu in listOf(
            """{"kalan":2,"gun":null}""", """{"kalan":-1,"gun":null}""", """{"kalan":"1","gun":null}""",
            """{"kalan":1.5,"gun":null}""", """{"kalan":true,"gun":null}""", """{"kalan":0,"gun":"2026-02-30"}""",
            """{"kalan":0,"gun":"2026-12-9"}""", """{"kalan":0,"gun":"09.12.2026"}""", """{"kalan":0,"gun":5}""",
            """{"kalan":0,"gun":"+2026-12-09"}""", """{"kalan":0,"gun":"2026-12-10"}""",   // PC'nin bugününden sonra
            "[1]", "\"bugun\"", "7",
        )) {
            val c = ProtokolTakvim.takvimCoz(Json.oku(takvimJson(kotu)))
            esit(null, c.acil)
            esit(listOf(p(2, 1020, 1140)), c.surumler.single().pencereler)
        }
    }
    test("A2 protokol: eksik alan (eski PC) null; alan içinde eksik anahtar null") {
        esit(null, ProtokolTakvim.takvimCoz(Json.oku(takvimJson(null))).acil)
        esit(null, ProtokolTakvim.takvimCoz(Json.oku(takvimJson("null"))).acil)
        esit(null, ProtokolTakvim.takvimCoz(Json.oku(takvimJson("{}"))).acil)
        esit(null, ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"kalan":1}"""))).acil)
        esit(null, ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"gun":null}"""))).acil)
        // simdi yoksa gelecek denetimi yapılamaz ama biçim yine katı
        esit(AcilHak(0, tarih(9)), AcilCozucu.coz(Json.oku("""{"kalan":0,"gun":"2026-12-09"}"""), null, 180))
    }
    test("A2 protokol: POST takvim cevabı (iç ya da üst acil), acil cevabı iki biçim, gövde yalnız gun") {
        val ic = takvimJson("""{"kalan":0,"gun":"2026-12-09"}""")
        val s1 = ProtokolTakvim.takvimSonucuCoz(Json.oku("""{"tamam":true,"kod":"hemen","mesaj":null,"gecerli":null,"takvim":$ic}"""))
        esit(AcilHak(0, tarih(9)), s1.takvim!!.acil)
        val s2 = ProtokolTakvim.takvimSonucuCoz(Json.oku("""{"tamam":true,"kod":"hemen","takvim":${takvimJson(null)},""" +
            """"acil":{"kalan":0,"gun":"2026-12-09"}}"""))
        esit(AcilHak(0, tarih(9)), s2.takvim!!.acil)
        esit(AcilHak(0, tarih(9)), ProtokolTakvim.acilCevabiCoz(Json.oku(ic)).acil)
        esit(AcilHak(0, tarih(9)), ProtokolTakvim.acilCevabiCoz(Json.oku("""{"tamam":true,"takvim":$ic}""")).acil)
        dogru(runCatching { ProtokolTakvim.acilCevabiCoz(Json.oku("""{"tamam":true}""")) }.isFailure)
        esit("""{"gun":"2026-12-09"}""", String(ProtokolTakvim.acilGovdesi(tarih(9))))
    }

    // ------------------------------------------------------------ engel kararı
    test("A2 karar: acil günü bugünün kalan pencereleri kalkar, yarın 00:00'da geri gelir") {
        val c = cizelge(AcilHak(0, tarih(9)))
        esit(null, TakvimKurali.aktif(c, sn(9, 17, 30)))
        dogru(TakvimKurali.aktif(c, sn(10, 17, 30)) != null, "ertesi gün pencere dönmeli")
        dogru(TakvimKurali.aktif(c, sn(8, 17, 30)) != null, "önceki gün etkilenmez")
        val h = EngelHali(takvim = c)
        dogru(!h.etkin(an(9, 17, 30)))
        dogru(h.etkin(an(10, 17, 0)))
        esit(sn(10, 0), AcilKurali.bitisi(c, sn(9, 17, 30)))
        esit(null, AcilKurali.bitisi(c, sn(10, 1)))
        esit(sn(10, 0), TakvimKurali.sonrakiSinir(c, sn(9, 20)))                     // alarm gece yarısında
        esit("Saatli engel yarın 17:00'de açılacak", TakvimKurali.durumMetni(c, sn(9, 17, 30)))
        // acil hak kullanılmadı / PC bilgisi yok: engel sürer
        dogru(EngelHali(takvim = cizelge(AcilHak(1, null))).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = cizelge(null)).etkin(an(9, 17, 30)))
    }
    test("A2 karar: saat ileri / geri alınırsa başka gün kalkmaz (iki saat)") {
        val c = cizelge(AcilHak(0, tarih(9)))
        dogru(EngelHali(takvim = c).etkin(an(10, 17, 30)), "saat ileri: 10 Aralık kalkmaz")
        dogru(EngelHali(takvim = c).etkin(an(8, 17, 30)), "saat geri: 8 Aralık kalkmaz")
        // karar saati 9 Aralık (PC'ye çekildi) ama kendi saat başka gün: kendi saatte pencere sürer
        dogru(EngelHali(takvim = c, kaymaSn = 24 * SAAT).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = c, kaymaSn = -24 * SAAT).etkin(an(9, 17, 30)))
        // iki saat aynı gün: kalkar
        dogru(!EngelHali(takvim = c, kaymaSn = 60).etkin(an(9, 17, 30)))
        // başka bir gün için gelmiş acil bugünü kaldırmaz
        dogru(EngelHali(takvim = cizelge(AcilHak(0, tarih(10)))).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = cizelge(AcilHak(0, tarih(8)))).etkin(an(9, 17, 30)))
    }
    test("A2 karar: kalıcı koruma acil günü durur, saat başka güne alınınca yine işler") {
        val c = cizelge(AcilHak(0, tarih(9)))
        dogru(!EngelHali(takvim = c, takvimKoruma = an(9, 19)).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = cizelge(null), takvimKoruma = an(9, 19)).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = c, takvimKoruma = an(10, 2)).etkin(an(10, 1)), "ertesi gün koruma sürer")
        dogru(EngelHali(takvim = c, takvimKoruma = an(9, 19), kaymaSn = 24 * SAAT).etkin(an(9, 17, 30)))
    }
    test("A2 karar: acil hak yalnız saatli engeli kaldırır (elle / ders engeli sürer)") {
        val c = cizelge(AcilHak(0, tarih(9)))
        dogru(EngelHali(takvim = c).baslat(EngelNedeni.ELLE, null).etkin(an(9, 17, 30)))
        dogru(EngelHali(takvim = c).baslat(EngelNedeni.DERS, an(9, 18)).etkin(an(9, 17, 30)))
    }
    test("A2 kayıt: acil alanı kalıcı kayıtta gidip gelir, v1 okunur, bozuk acil yalnız kendisi düşer") {
        val c = cizelge(AcilHak(0, tarih(9)))
        esit(c, TakvimKurali.kayittan(TakvimKurali.kayda(c)))
        val n = cizelge(AcilHak(1, null))
        esit(n, TakvimKurali.kayittan(TakvimKurali.kayda(n)))
        dogru(TakvimKurali.kayda(cizelge(null)).startsWith("v1|"), "acilsiz kayıt eski biçimde kalmalı")
        esit(cizelge(null), TakvimKurali.kayittan(TakvimKurali.kayda(cizelge(null))))
        esit(cizelge(null), TakvimKurali.kayittan(TakvimKurali.kayda(c).replace("|0,2026-12-09|", "|1,2026-13-40|")))
        esit(cizelge(null), TakvimKurali.kayittan(TakvimKurali.kayda(c).replace("|0,2026-12-09|", "|5,|")))
        esit(null, TakvimKurali.kayittan("v2|180|0|$IMZA"))
        val h = EngelHali(takvim = c)
        esit(h, EngelHali.kayittan(h.kayda()))
    }
    test("A2 birleştirme: alanı göndermeyen cevap önbellekteki acili silmez; yeni acil eskisini ezer") {
        val eski = cizelge(AcilHak(0, tarih(9)))
        esit(AcilHak(0, tarih(9)), TakvimKurali.birlestir(eski, cizelge(null), sn(9, 18)).acil)
        esit(AcilHak(1, tarih(8)), TakvimKurali.birlestir(eski, cizelge(AcilHak(1, tarih(8))), sn(9, 18)).acil)
        esit(AcilHak(0, tarih(9)), TakvimKurali.birlestir(null, cizelge(AcilHak(0, tarih(9))), sn(9, 18)).acil)
        val h = EngelHali(takvim = cizelge(null)).takvimUygula(cizelge(AcilHak(0, tarih(9))), an(9, 17, 30))
        dogru(!h.etkin(an(9, 17, 31)))
    }

    // ------------------------------------------------------------ rozet ve seçenekler
    test("A2 rozet: bugün kalan hak ve metin") {
        esit(null, AcilKurali.kalanBugun(cizelge(null), sn(9, 12)))
        esit(null, AcilKurali.rozetMetni(cizelge(null), sn(9, 12)))
        esit(1, AcilKurali.kalanBugun(cizelge(AcilHak(1, null)), sn(9, 12)))
        esit(0, AcilKurali.kalanBugun(cizelge(AcilHak(0, tarih(9))), sn(9, 12)))
        esit(1, AcilKurali.kalanBugun(cizelge(AcilHak(0, tarih(8))), sn(9, 12)))        // gece yarısı yenilendi
        esit("Acil hak: bugün 1/1", AcilKurali.rozetMetni(cizelge(AcilHak(1, null)), sn(9, 12)))
        esit("Acil hak: bugün 0/1", AcilKurali.rozetMetni(cizelge(AcilHak(0, tarih(9))), sn(9, 23, 59)))
        esit("Acil hak: bugün 1/1", AcilKurali.rozetMetni(cizelge(AcilHak(0, tarih(9))), sn(10, 0)))
        esit(tarih(9), AcilKurali.bugun(cizelge(null), sn(9, 23, 59)))
        esit(tarih(10), AcilKurali.bugun(cizelge(null), sn(10, 0)))
        dogru(runCatching { AcilHak(2, null) }.isFailure)
    }
    test("A2 seçenek: kullanılabilir / kullanıldı / bağlantı yok / bugün engel yok") {
        esit(AcilSecenek.KULLANILABILIR, AcilKurali.secenek(cizelge(AcilHak(1, null)), sn(9, 12), bagli = true))
        esit(AcilSecenek.KULLANILABILIR, AcilKurali.secenek(cizelge(AcilHak(1, null)), sn(9, 17, 30), bagli = true))
        esit(AcilSecenek.KULLANILDI, AcilKurali.secenek(cizelge(AcilHak(0, tarih(9))), sn(9, 12), bagli = true))
        esit(AcilSecenek.BAGLANTI_YOK, AcilKurali.secenek(cizelge(AcilHak(1, null)), sn(9, 12), bagli = false))
        esit(AcilSecenek.BAGLANTI_YOK, AcilKurali.secenek(cizelge(null), sn(9, 12), bagli = true))
        esit(AcilSecenek.BUGUN_ENGEL_YOK, AcilKurali.secenek(cizelge(AcilHak(1, null)), sn(9, 19, 30), bagli = true))
        esit(AcilSecenek.BUGUN_ENGEL_YOK,
            AcilKurali.secenek(cizelge(AcilHak(1, null), listOf(p(0, 1020, 1140))), sn(9, 12), bagli = true))
        dogru(AcilKurali.bugunEngelKaldi(cizelge(AcilHak(0, tarih(9))), sn(9, 17, 30)), "acilden bağımsız bakılır")
    }

    // ------------------------------------------------------------ gevşetme sınıflandırması
    test("A2 gevşetme: kısaltma / silme ertelenir, ekleme ve vazgeç hemen; rozet metni") {
        val c = cizelge(null, listOf(p(2, 1020, 1140)))
        esit(DegisiklikTuru.ERTELENIR, AcilKurali.degisiklikTuru(c, emptyList(), sn(9, 12)))
        esit(DegisiklikTuru.ERTELENIR, AcilKurali.degisiklikTuru(c, listOf(p(2, 1020, 1080)), sn(9, 12)))
        esit(DegisiklikTuru.HEMEN, AcilKurali.degisiklikTuru(c, listOf(p(2, 1020, 1140), p(3, 600, 700)), sn(9, 12)))
        esit(DegisiklikTuru.HEMEN, AcilKurali.degisiklikTuru(c, listOf(p(2, 960, 1200)), sn(9, 12)))
        // Bekleyen gevşetme: PC'den gelen silme birleştirilir; Vazgeç = yürürlükteki (eski ∪ yeni) takvim
        val bekleyen = TakvimKurali.birlestir(c, cizelge(null, emptyList()), sn(9, 15))
        esit(sn(10, 0), TakvimKurali.bekleyenAni(bekleyen, sn(9, 15)))
        val vazgec = AcilKurali.vazgecTakvimi(bekleyen, sn(9, 15))!!
        esit(listOf(p(2, 1020, 1140)), vazgec)
        esit(DegisiklikTuru.HEMEN, AcilKurali.degisiklikTuru(bekleyen, vazgec, sn(9, 15)))
        esit(null, AcilKurali.vazgecTakvimi(c, sn(9, 15)))
        esit("Yarın 00:00'da geçerli", AcilKurali.bekleyenRozetMetni(sn(10, 0), sn(9, 15), 180))
        esit("Öbür gün 00:00'da geçerli", AcilKurali.bekleyenRozetMetni(sn(11, 0), sn(9, 23, 30), 180))
        esit("14 Aralık 00:00'da geçerli", AcilKurali.bekleyenRozetMetni(sn(14, 0), sn(9, 12), 180))
    }

    // ------------------------------------------------------------ 30 sn bekleme
    test("A2 bekleme: 30 sn, yukarı yuvarlı; onay yalnız sonunda; saat geri giderse baştan") {
        esit(30, AcilKurali.beklemeKalanSn(1_000, 1_000))
        esit(30, AcilKurali.beklemeKalanSn(1_000, 1_999))
        esit(29, AcilKurali.beklemeKalanSn(1_000, 2_000))
        esit(1, AcilKurali.beklemeKalanSn(1_000, 30_999))
        esit(0, AcilKurali.beklemeKalanSn(1_000, 31_000))
        esit(0, AcilKurali.beklemeKalanSn(1_000, 1_000_000))
        esit(30, AcilKurali.beklemeKalanSn(5_000, 1_000))
        dogru(!AcilKurali.onayAcik(1)); dogru(AcilKurali.onayAcik(0))
        esit("Engeli bugün kaldır (12 sn)", AcilKurali.onayMetni(12))
        esit("Engeli bugün kaldır", AcilKurali.onayMetni(0))
    }
    test("A2 hata metinleri: çevrimdışı, eski PC, ret") {
        esit("Bilgisayara bağlanınca kullanılabilir.", AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.ULASILAMIYOR)))
        esit("Bilgisayara bağlanınca kullanılabilir.", AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.ESLESMEMIS)))
        esit("Bilgisayara bağlanınca kullanılabilir.", AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "esitleme_kapali")))
        dogru(AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "bulunamadi")).contains("güncellenince"))
        dogru(AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")).contains("güncellenince"))
        dogru(AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "gecersiz")).contains("kabul etmedi"))
    }

    // ------------------------------------------------------------ akış (sahte istemci)
    test("A2 akış (sahte): hak kullanılır, ikinci kez hak_yok, engel bugün kalkar, ertesi gün yenilenir") { runBlocking {
        var bugun = tarih(9)
        val s = SahteAcilIstemcisi(cizelge(null), pcBugun = { bugun })
        val ilk = (s.takvimAl() as AgSonucu.Basarili).deger
        esit(AcilSecenek.KULLANILABILIR, AcilKurali.secenek(ilk, sn(9, 17, 30), bagli = true))
        var h = EngelHali().takvimUygula(ilk, an(9, 17, 30))
        dogru(h.etkin(an(9, 17, 30)))
        val r = s.takvimAcil(AcilKurali.bugun(h.takvim, sn(9, 17, 30)))
        val verilen = ((r as AgSonucu.Basarili).deger as AcilSonucu.Verildi).takvim
        h = h.takvimUygula(verilen, an(9, 17, 30))
        dogru(!h.etkin(an(9, 17, 31)), "acil hakla bugün kalkmalı")
        esit(0, AcilKurali.kalanBugun(h.takvim, sn(9, 17, 31)))
        esit(AcilSonucu.HakYok, (s.takvimAcil(tarih(9)) as AgSonucu.Basarili).deger)
        dogru(h.etkin(an(10, 17, 0)), "ertesi gün engel döner")
        bugun = tarih(10)
        esit(1, AcilKurali.kalanBugun(h.takvim, sn(10, 12)))
        dogru(s.takvimAcil(tarih(9)) is AgSonucu.Hata, "PC'nin bugünü değil: red")
        dogru(s.takvimAcil(tarih(10)) is AgSonucu.Basarili)
    } }
    test("A2 akış (sahte): çevrimdışı ve eski PC'de hak yok, telefon kendine veremez") { runBlocking {
        val s = SahteAcilIstemcisi(cizelge(null), pcBugun = { tarih(9) }).apply { bagli = false }
        val r = s.takvimAcil(tarih(9))
        esit(AgHatasi.ULASILAMIYOR, (r as AgSonucu.Hata).tur)
        esit("Bilgisayara bağlanınca kullanılabilir.", AcilKurali.hataMetni(r))
        s.bagli = true; s.eskiPc = true
        val eski = (s.takvimAl() as AgSonucu.Basarili).deger
        esit(null, eski.acil)
        esit(AcilSecenek.BAGLANTI_YOK, AcilKurali.secenek(eski, sn(9, 12), bagli = true))
        dogru(EngelHali(takvim = eski).etkin(an(9, 17, 30)))
        esit(null, s.kullanilan)
    } }

    // ------------------------------------------------------------ gerçek istemci (sahte PC, mühürlü kanal)
    val kok = ByteArray(48).also { SecureRandom().nextBytes(it) }
    test("A2 ağ: takvimAcil gövdesi, başarı, 409 hak_yok ayrı sonuç, yeniden gönderilmez") { runBlocking {
        val pc = AcilPc(kok)
        val ist = istemci(pc)
        esit(AcilHak(1, null), (ist.takvimAl() as AgSonucu.Basarili).deger.acil)
        val r = ist.takvimAcil(tarih(9))
        esit(AcilHak(0, tarih(9)), ((r as AgSonucu.Basarili).deger as AcilSonucu.Verildi).takvim.acil)
        esit(Protokol.YOL_TAKVIM_ACIL to """{"gun":"2026-12-09"}""", pc.istekler.last())
        esit(0, pc.hamBoylar.last() % Protokol.DOLGU_KOVA)   // POST gövdesi kovaya doldurulmuş
        esit(AcilSonucu.HakYok, (ist.takvimAcil(tarih(9)) as AgSonucu.Basarili).deger)
        val y = ist.takvimAcil(tarih(10))
        dogru(y is AgSonucu.Hata && y.tur == AgHatasi.GECERSIZ, "PC'nin bugünü değil")
        val once = pc.istekler.size
        pc.kapali = true
        esit(AgHatasi.ULASILAMIYOR, (ist.takvimAcil(tarih(9)) as AgSonucu.Hata).tur)
        esit(once, pc.istekler.size)
    } }
    test("A2 ağ: ana yol 404 ise yedek yol bir kez; eski PC'de desteklenmiyor; bozuk acil kaldırmaz") { runBlocking {
        val pc = AcilPc(kok).apply { anaYolYok = true }
        dogru(istemci(pc).takvimAcil(tarih(9)) is AgSonucu.Basarili, "yedek yol")
        esit(listOf(Protokol.YOL_TAKVIM_ACIL, Protokol.YOL_TAKVIM_ACIL_YEDEK), pc.istekler.map { it.first })
        val eski = AcilPc(kok).apply { ucYok = true }
        val e = istemci(eski).takvimAcil(tarih(9))
        dogru(e is AgSonucu.Hata && AcilKurali.hataMetni(e).contains("güncellenince"), "eski PC: $e")
        esit(2, eski.istekler.size)
        val bozuk = AcilPc(kok).apply { acilAlani = """{"kalan":0,"gun":"2026-12-99"}""" }
        val b = (istemci(bozuk).takvimAcil(tarih(9)) as AgSonucu.Basarili).deger as AcilSonucu.Verildi
        esit(null, b.takvim.acil)
        dogru(EngelHali(takvim = b.takvim).etkin(an(9, 17, 30)), "bozuk alan engeli kaldırmamalı")
    } }
    // ------------------------------------------------------------ kontrol eklemeleri
    test("A2 kontrol: izin yoksa acil seçeneği kapalı ve açıklamalı; 403 / gün uyuşmazlığı metinleri") {
        val izinsiz = cizelge(AcilHak(1, null)).copy(gevsetmeIzni = false)
        esit(AcilSecenek.IZIN_YOK, AcilKurali.secenek(izinsiz, sn(9, 12), bagli = true))
        esit(AcilSecenek.KULLANILDI, AcilKurali.secenek(izinsiz.copy(acil = AcilHak(0, tarih(9))), sn(9, 12), bagli = true))
        esit(AcilSecenek.BAGLANTI_YOK, AcilKurali.secenek(izinsiz, sn(9, 12), bagli = false))
        esit(AcilKurali.IZIN_YOK_METNI, AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "izin_yok")))
        dogru(AcilKurali.hataMetni(AgSonucu.Hata(AgHatasi.GECERSIZ, "gun_uyusmuyor")).contains("tarihi uyuşmuyor"))
    }
    test("A2 kontrol: acil alanında fazladan anahtar alanı düşürür, takvim kalır") {
        val c = ProtokolTakvim.takvimCoz(Json.oku(takvimJson("""{"kalan":1,"gun":"2026-12-09","bugun":"2026-12-09"}""")))
        esit(null, c.acil)
        esit(listOf(p(2, 1020, 1140)), c.surumler.single().pencereler)
    }
}
