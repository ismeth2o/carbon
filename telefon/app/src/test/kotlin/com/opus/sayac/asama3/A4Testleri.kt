package com.opus.sayac.asama3

import com.opus.sayac.ag.BellekKasasi
import com.opus.sayac.ag.DurtuGonderimi
import com.opus.sayac.ag.EsKaydi
import com.opus.sayac.ag.HamCevap
import com.opus.sayac.ag.HttpTasiyici
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.KriptoV2
import com.opus.sayac.ag.PcKesifci
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.ag.jNesne
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.istatistik.ISI_DUZEY_SAYISI
import com.opus.sayac.ui.istatistik.IsiIzgarasi
import com.opus.sayac.ui.istatistik.durtuHaritaVerisi
import com.opus.sayac.ui.istatistik.isiGunKisa
import com.opus.sayac.ui.istatistik.haritaAciklamasi
import com.opus.sayac.ui.istatistik.isiDuzeyi
import com.opus.sayac.ui.istatistik.isiHucreMetni
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.AynaOzeti
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Durtu
import com.opus.sayac.veri.DurtuAyna
import com.opus.sayac.veri.DurtuGunOzeti
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.DurtuSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZonedDateTime

/* Aşama 3, A4 işinin birim testleri (TestKosucu bunu çağırır). Bu dosya yalnız A4 işine aittir. */

private val A4_IST: ZoneId = ZoneId.of("Europe/Istanbul")
private fun a4ms(t: String): Long = ZonedDateTime.of(LocalDateTime.parse(t), A4_IST).toInstant().toEpochMilli()
private fun gun(t: String): LocalDate = LocalDate.parse(t)
private fun saatler(vararg ciftler: Pair<Int, Int>): IntArray = IntArray(24).also { a -> ciftler.forEach { (h, n) -> a[h] = n } }
private fun govdeMetni(g: List<DurtuGunOzeti>): String = String(Protokol.durtulerGovdesi(g), Charsets.UTF_8)

/** PC benzetimi: /v2/durum gerçek, /v2/durtuler [durtuDurumu] (200 ya da eski PC 404 / 400), diğer uçlar 404. */
private class A4Pc(val kok: ByteArray) : HttpTasiyici {
    var saatSn = 1_800_000_000L
    var durtuDurumu = 200
    val istekler = mutableListOf<String>()
    val durtuGovdeleri = mutableListOf<String>()
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (adres.ip != "192.168.1.5") throw IOException("bağlantı reddedildi")
        istekler += "$metot $yol"
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN)
        val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duz = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val (durum, nesne) = when (yol) {
            Protokol.YOL_DURUM -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2027-01-15T10:00:00+03:00",
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()),
                "dersler" to emptyList<Any>())
            Protokol.YOL_DURTULER -> {
                durtuGovdeleri += String(duz, Charsets.UTF_8)
                if (durtuDurumu == 200) 200 to mapOf("tamam" to true, "gun" to 7)
                else durtuDurumu to mapOf("hata" to if (durtuDurumu == 404) "bulunamadi" else "gecersiz")
            }
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val cz = saatSn.toString()
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private class A4Kurulum(val pc: A4Pc, val gunluk: DurtuGunlugu, val ist: WifiEsitleme, val zaman: LongArray)

private fun a4Kur(durtuluKurulum: Boolean = true, kurulumMs: Long? = null): A4Kurulum {
    val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
    val pc = A4Pc(kok)
    val zaman = longArrayOf(pc.saatSn * 1000)
    val gunluk = DurtuGunlugu(BellekMetinDosyasi()) { zaman[0] }
    val kasa = BellekKasasi(EsKaydi(kok, PcAdresi("192.168.1.5", 47815), "EV-PC", 1_799_999_000_000L))
    val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, kesifci = PcKesifci { emptyList() },
        saatMs = { pc.saatSn * 1000 }, bekle = {}, durtuler = if (durtuluKurulum) gunluk else null, kurulumMs = { kurulumMs })
    return A4Kurulum(pc, gunluk, ist, zaman)
}

private fun Any?.gunListesi(): List<*> = jNesne()["gunler"] as List<*>

internal fun a4Testleri() {
    // ------------------------------------------------------------ gövde (POST /v2/durtuler)
    test("A4 · gövde: Python json.dumps(separators=(',',':')) ile aynı baytlar") {
        val g = listOf(
            DurtuGunOzeti(gun("2026-12-11"), IntArray(24), 0),
            DurtuGunOzeti(gun("2026-12-12"), saatler(9 to 2, 22 to 3, 23 to 1), 1),
        )
        esit(
            "{\"gunler\":[{\"tarih\":\"2026-12-11\",\"saatler\":[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0],\"derse_donen\":0}," +
                "{\"tarih\":\"2026-12-12\",\"saatler\":[0,0,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,0,0,0,0,0,3,1],\"derse_donen\":1}]}",
            govdeMetni(g),
        )
    }
    test("A4 · gövde: saatler 0..500'e kırpılır, eksik saat 0, derse_donen 0..toplam") {
        val kisa = IntArray(3).also { it[0] = 900; it[1] = -4; it[2] = 7 }
        val d = Json.oku(govdeMetni(listOf(DurtuGunOzeti(gun("2026-12-12"), kisa, 9999)))).gunListesi().single().jNesne()
        val s = d["saatler"] as List<*>
        esit(24, s.size)
        esit(500L, s[0]); esit(0L, s[1]); esit(7L, s[2]); esit(0L, s[23])
        esit(507L, d["derse_donen"])
        val eksi = Json.oku(govdeMetni(listOf(DurtuGunOzeti(gun("2026-12-12"), saatler(1 to 2), -3)))).gunListesi()
        esit(0L, eksi.single().jNesne()["derse_donen"])
    }
    test("A4 · gövde: en çok 8 gün, tarih sıralı ve tekil") {
        val bugun = gun("2026-12-12")
        val gunler = (0L until 10L).map { DurtuGunOzeti(bugun.minusDays(it), saatler(5 to it.toInt()), 0) } +
            DurtuGunOzeti(bugun, saatler(5 to 99), 0)                       // aynı tarih ikinci kez: ilki kalır
        val l = Json.oku(govdeMetni(gunler)).gunListesi()
        esit(8, l.size)
        esit((7L downTo 0L).map { bugun.minusDays(it).toString() }, l.map { it.jNesne()["tarih"] })
        esit(0L, (l.last().jNesne()["saatler"] as List<*>)[5])
    }
    test("A4 · gövde: boş hafta 7 sıfır gün; uygulama adı ve an gitmez") {
        val bugun = gun("2026-12-12")
        val l = Json.oku(govdeMetni(DurtuAyna.gunluk(emptyList(), bugun, A4_IST))).gunListesi()
        esit(7, l.size)
        dogru(l.all { e -> (e.jNesne()["saatler"] as List<*>).all { it == 0L } && e.jNesne()["derse_donen"] == 0L })
        val dolu = govdeMetni(DurtuAyna.gunluk(listOf(Durtu(a4ms("2026-12-12T22:05:00"), "youtube")), bugun, A4_IST))
        dogru("youtube" !in dolu && "zaman" !in dolu, "yalnız sayı gitmeli: $dolu")
        esit(listOf("gunler"), Json.oku(dolu).jNesne().keys.toList())
        esit(listOf("tarih", "saatler", "derse_donen"), Json.oku(dolu).gunListesi().first().jNesne().keys.toList())
    }
    test("A4 · cevap: {tamam:true, gun:n} okunur; başka biçim hata") {
        esit(7, Protokol.durtulerCevabiCoz(Json.oku("{\"tamam\":true,\"gun\":7}")))
        for (bozuk in listOf("{\"tamam\":false,\"gun\":7}", "{\"tamam\":true,\"gun\":9}", "{\"tamam\":true,\"gun\":\"7\"}",
            "{\"tamam\":true}", "[]", "{\"gun\":1}")) {
            dogru(runCatching { Protokol.durtulerCevabiCoz(Json.oku(bozuk)) }.isFailure, "kabul edilmemeli: $bozuk")
        }
    }
    test("A4 · yeniden gönderim kararı: başarı ve kalıcı ret hatırlanır, geçici hata hatırlanmaz") {
        dogru(DurtuGonderimi.hatirlanir(AgSonucu.Basarili(Unit)))
        dogru(DurtuGonderimi.hatirlanir(AgSonucu.Hata(AgHatasi.GECERSIZ, "bulunamadi")))
        dogru(!DurtuGonderimi.hatirlanir(AgSonucu.Hata(AgHatasi.GECERSIZ, "gecersiz")), "PC 400 (tarih penceresi) geçici")
        dogru(!DurtuGonderimi.hatirlanir(AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.SIFRESIZ + 400)), "şifresiz 400 geçici")
        dogru(DurtuGonderimi.hatirlanir(AgSonucu.Hata(AgHatasi.GECERSIZ, "biçim: gun: aralık dışı")))
        dogru(!DurtuGonderimi.hatirlanir(AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)))
        for (t in listOf(AgHatasi.ULASILAMIYOR, AgHatasi.MESGUL, AgHatasi.IMZA_GECERSIZ, AgHatasi.YETKISIZ)) {
            dogru(!DurtuGonderimi.hatirlanir(AgSonucu.Hata(t)), "$t geçici olmalı")
        }
        val g = "x".toByteArray()
        esit(DurtuGonderimi.ozet(ByteArray(4), g), DurtuGonderimi.ozet(ByteArray(4), g))
        dogru(DurtuGonderimi.ozet(ByteArray(4), g) != DurtuGonderimi.ozet(byteArrayOf(1, 0, 0, 0), g), "başka eşleşme: yeniden")
    }

    // ------------------------------------------------------------ kart hesapları
    test("A4 · ısı hücresi metni ve gün etiketi") {
        esit("Sal 22:00–23:00 · 3 dürtü", isiHucreMetni(gun("2026-12-08"), 22, 3))
        esit("Cmt 23:00–00:00 · 0 dürtü", isiHucreMetni(gun("2026-12-12"), 23, 0))
        esit("Pzt 09:00–10:00 · 1 dürtü", isiHucreMetni(gun("2026-12-07"), 9, 1))
        esit("Paz", isiGunKisa(gun("2026-12-13")))
    }
    test("A4 · ısı düzeyi: 0 boş, 4 ve üstü en koyu") {
        esit(5, ISI_DUZEY_SAYISI)
        esit(listOf(0, 0, 1, 3, 4, 4), listOf(-2, 0, 1, 3, 4, 120).map { isiDuzeyi(it) })
    }
    test("A4 · dokunma → (gün, saat); etiket sütunu ve ızgara dışı null") {
        val iz = IsiIzgarasi(solPx = 34f, genislikPx = 274f, satirPx = 16f)  // hücre 10 px
        esit(0 to 0, iz.hucre(34f, 0f))
        esit(6 to 23, iz.hucre(273.9f, 111.9f))
        esit(3 to 5, iz.hucre(34f + 55f, 16f * 3 + 1f))
        esit(null, iz.hucre(33.9f, 5f))
        esit(null, iz.hucre(100f, 112f))
        esit(null, iz.hucre(274f, 5f))
        esit(null, iz.hucre(100f, -1f))
        esit(null, IsiIzgarasi(34f, 20f, 16f).hucre(30f, 5f))                // dar ölçüde çökmez
    }
    test("A4 · harita verisi: sıra (en alt bugün), cümle ve yazılı özet") {
        val bugun = gun("2026-12-12")
        val k = listOf(
            Durtu(a4ms("2026-12-12T22:05:00"), "youtube"),
            Durtu(a4ms("2026-12-12T22:40:00"), "youtube", DurtuSonucu.DERSE_DONDU),
            Durtu(a4ms("2026-12-06T09:00:00"), "tiktok"),
        )
        val v = durtuHaritaVerisi(k, bugun, A4_IST)
        esit(bugun, v.gunler.last())
        esit(gun("2026-12-06"), v.gunler.first())
        esit(2, v.sayi(6, 22)); esit(1, v.sayi(0, 9)); esit(0, v.sayi(9, 99))
        dogru(!v.bos)
        esit("Son 7 gün dürtü haritası, 3 dürtü, en zor saat 22–23", v.aciklama)
        esit(DurtuAyna.cumle(DurtuAyna.ozet(k, bugun, A4_IST)), v.cumle)
        val bos = durtuHaritaVerisi(emptyList(), bugun, A4_IST)
        dogru(bos.bos)
        esit("Son 7 günde yakalanan dürtü yok.", bos.cumle)
        esit("Son 7 gün dürtü haritası, yakalanan dürtü yok", bos.aciklama)
        esit("Son 7 gün dürtü haritası, 4 dürtü, en zor saat 23–00", haritaAciklamasi(AynaOzeti(4, 4, 0, 23)))
    }

    // ------------------------------------------------------------ eşitleme
    test("A4 · sahte istemci gönderilen özetleri kaydeder") { runBlocking {
        val s = SahteEsitlemeIstemcisi()
        val g = DurtuAyna.gunluk(emptyList(), gun("2026-12-12"), A4_IST)
        dogru(s.durtuleriGonder(g) is AgSonucu.Basarili)
        esit(listOf(g), s.gonderilenDurtuler.toList())
    } }
    test("A4 · eşitleme: durumdan sonra gönderir, değişmezse yeniden göndermez, yeni dürtüde gönderir") { runBlocking {
        val k = a4Kur()
        k.zaman[0] = k.pc.saatSn * 1000 - 3_600_000
        k.gunluk.ekle("youtube")
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        val i = k.pc.istekler
        dogru(i.indexOf("POST ${Protokol.YOL_DURTULER}") > i.indexOf("GET ${Protokol.YOL_DURUM}"), "sıra: $i")
        esit(1, k.pc.durtuGovdeleri.size)
        val l = Json.oku(k.pc.durtuGovdeleri[0]).gunListesi()
        esit(7, l.size)
        esit(1L, l.sumOf { e -> (e.jNesne()["saatler"] as List<*>).sumOf { it as Long } })
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(1, k.pc.durtuGovdeleri.size)                                    // aynı özet: gönderilmez
        k.zaman[0] += 120_000
        k.gunluk.ekle("tiktok")
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(2, k.pc.durtuGovdeleri.size)
    } }
    test("A4 · eşitleme: eski PC (404) ve 400 eşitlemeyi bozmaz; 404 yeniden denenmez, 400 denenir") { runBlocking {
        val k = a4Kur()
        k.pc.durtuDurumu = 404
        k.zaman[0] = k.pc.saatSn * 1000 - 60_000
        k.gunluk.ekle("instagram")
        val r = k.ist.simdiEsitle()
        dogru(r is AgSonucu.Basarili, "eşitleme başarılı kalmalı: $r")
        esit(1, k.pc.durtuGovdeleri.size)
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(1, k.pc.durtuGovdeleri.size)
        k.pc.durtuDurumu = 400
        k.zaman[0] += 30_000
        k.gunluk.ekle("youtube")
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(2, k.pc.durtuGovdeleri.size)
        // 400 (gece yarısı PC'nin günü geride): aynı gövde sonraki eşitlemede yeniden gider; PC kabul edince bir daha gitmez.
        k.pc.durtuDurumu = 200
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(3, k.pc.durtuGovdeleri.size)
        esit(k.pc.durtuGovdeleri[1], k.pc.durtuGovdeleri[2])
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(3, k.pc.durtuGovdeleri.size)
    } }
    test("A4 · eşitleme: uygulamanın kurulduğu günden önceki günler gönderilmez (PC'deki eski günler sıfırlanmasın)") { runBlocking {
        val k = a4Kur(kurulumMs = 0L)
        val bugunMs = k.pc.saatSn * 1000
        val k2 = a4Kur(kurulumMs = bugunMs - 86_400_000L)                  // dün kuruldu
        k2.zaman[0] = bugunMs - 60_000
        k2.gunluk.ekle("youtube")
        dogru(k2.ist.simdiEsitle() is AgSonucu.Basarili)
        val l = Json.oku(k2.pc.durtuGovdeleri.single()).gunListesi()
        esit(1, l.size)                                                      // kurulum günü de gitmez, yalnız bugün
        // bugün kurulduysa hiçbir gün gönderilmez: eski uygulamanın bugünkü tam sayısı ezilmesin
        val k3 = a4Kur(kurulumMs = bugunMs - 1_000L)
        k3.zaman[0] = bugunMs - 500
        k3.gunluk.ekle("youtube")
        dogru(k3.ist.simdiEsitle() is AgSonucu.Basarili)
        dogru("POST ${Protokol.YOL_DURTULER}" !in k3.pc.istekler, "istekler: ${k3.pc.istekler}")
        // kurulum anı çok eskiyse 7 günün tamamı gider
        k.zaman[0] = bugunMs - 60_000
        k.gunluk.ekle("youtube")
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        esit(7, Json.oku(k.pc.durtuGovdeleri.single()).gunListesi().size)
    } }
    test("A4 · eşitleme: dürtü günlüğü verilmezse uç hiç çağrılmaz") { runBlocking {
        val k = a4Kur(durtuluKurulum = false)
        k.gunluk.ekle("youtube")
        dogru(k.ist.simdiEsitle() is AgSonucu.Basarili)
        dogru("POST ${Protokol.YOL_DURTULER}" !in k.pc.istekler, "istekler: ${k.pc.istekler}")
    } }
}
