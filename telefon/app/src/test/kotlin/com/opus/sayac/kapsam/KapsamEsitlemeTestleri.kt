package com.opus.sayac.kapsam

import com.opus.sayac.ag.BellekKasasi
import com.opus.sayac.ag.DurumEkleri
import com.opus.sayac.ag.EsKaydi
import com.opus.sayac.ag.HamCevap
import com.opus.sayac.ag.HttpTasiyici
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.KriptoV2
import com.opus.sayac.ag.PcKesifci
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolGecmis
import com.opus.sayac.ag.SaatFarki
import com.opus.sayac.ag.Sikistirma
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.ag.jDizi
import com.opus.sayac.ag.jNesne
import com.opus.sayac.ag.mantiksal
import com.opus.sayac.ag.metin
import com.opus.sayac.ag.metinYaDaNull
import com.opus.sayac.ag.tamsayi
import com.opus.sayac.ag.tamsayiYaDa
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.AktifDersDurumu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.GecmisKapsami
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcGecmisi
import com.opus.sayac.veri.kapsamEkle
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.zip.Deflater

/*
 * 20 Aralık bağımsız inceleme: daha önce testi olmayan davranışlar için kapsam testleri.
 *
 * Eşitleme alanı: WifiEsitleme'nin hata / yeniden deneme / kısmi başarı dalları (yalnız sahte taşıma; gerçek ağ ve
 * gerçek UDP keşfi yok), Json kenar durumları, Protokol çözücüleri, Sikistirma, SaatFarki, DurumEkleri.molaKurali
 * sınırları ve PC geçmişi kapsam listesi. Diğer test dosyalarında sınanan davranışlar burada tekrarlanmaz.
 */

private val KOK = ByteArray(KriptoV2.ANAHTAR_BAYT) { (it * 7 + 3).toByte() }
private val ADRES = PcAdresi("192.168.1.5", 47815)
private const val SAAT_SN = 1_800_000_000L

/** PC'ye ulaşan (mührü açılmış) bir istek. */
private class GelenIstek(val metot: String, val yol: String, val nonce: String, val govde: Any?)

/**
 * Programlanabilir sahte PC: istek mührünü gerçek anahtarla açar, cevabı [cevap] üretir. Varsayılan: durum 200,
 * oturumların hepsi alınır, başka her yol mühürlü 404 `bulunamadi` (ucu olmayan eski PC sürümü gibi).
 */
private class KapsamPc : HttpTasiyici {
    var saatSn = SAAT_SN
    val gelen = mutableListOf<GelenIstek>()
    var pcAdi = "EV-PC"
    var cevap: (GelenIstek) -> HamCevap = { varsayilan(it) }
    private val r = SecureRandom()

    fun sayi(metot: String, yol: String) = gelen.count { it.metot == metot && it.yol == yol }

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        check(adres == ADRES) { "beklenmeyen adres $adres" }
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, _) = KriptoV2.yonAnahtarlari(KOK)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duz = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n)) ?: error("istek mührü açılmadı")
        val g = GelenIstek(metot, yol, n, if (duz.isEmpty()) null else Json.oku(String(duz, Charsets.UTF_8)))
        gelen += g
        return cevap(g)
    }

    /** Mühürlü cevap; [ham] verilirse JSON yerine o bayt; [zaman] / [nonce] başlıkları bilerek bozulabilir. */
    fun muhurlu(g: GelenIstek, durum: Int, nesne: Any?, ham: ByteArray? = null, zaman: Long = saatSn,
                nonce: String = g.nonce): HamCevap {
        val bayt = ham ?: if (nesne == null) ByteArray(0) else Json.yaz(nesne).toByteArray(Charsets.UTF_8)
        val (_, p2t) = KriptoV2.yonAnahtarlari(KOK)
        val cz = zaman.toString()
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to nonce),
            KriptoV2.muhurle(p2t, bayt, KriptoV2.cevapAad(g.metot, g.yol, durum, cz, g.nonce), r))
    }

    fun durumNesnesi(): Map<String, Any?> = mapOf("pc_adi" to pcAdi, "simdi" to "2027-01-15T10:00:00+03:00",
        "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()), "dersler" to emptyList<Any>())

    fun varsayilan(g: GelenIstek): HamCevap = when (g.yol) {
        Protokol.YOL_DURUM -> muhurlu(g, 200, durumNesnesi())
        Protokol.YOL_OTURUMLAR -> muhurlu(g, 200, mapOf("alinan" to uuidler(g), "reddedilen" to emptyList<Any>()))
        else -> muhurlu(g, 404, mapOf("hata" to "bulunamadi"))
    }

    fun uuidler(g: GelenIstek): List<String> = g.govde.jNesne()["oturumlar"].jDizi().map { it.jNesne().metin("uuid") }
}

private class Kurulum(val pc: KapsamPc, val kasa: BellekKasasi, val depo: SahteYerelDepo, val ist: WifiEsitleme,
                      val kesif: IntArray, val beklemeler: MutableList<Long>)

private fun kur(eslesmis: Boolean = true, pcAdi: String? = "EV-PC"): Kurulum {
    val pc = KapsamPc()
    val kasa = BellekKasasi(if (eslesmis) EsKaydi(KOK.copyOf(), ADRES, pcAdi, null) else null)
    val depo = SahteYerelDepo()
    val kesif = intArrayOf(0)
    val bek = mutableListOf<Long>()
    val ist = WifiEsitleme(kasa, depo, http = pc, kesifci = PcKesifci { kesif[0]++; emptyList() },
        saatMs = { pc.saatSn * 1000 }, bekle = { bek += it })
    return Kurulum(pc, kasa, depo, ist, kesif, bek)
}

private fun bos(durum: Int) = HamCevap(durum, emptyMap(), ByteArray(0))

private fun uuid(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

private val T0 = OffsetDateTime.parse("2027-01-15T08:00:00+03:00")

private fun oturum(n: Int, kimlik: String = uuid(n)): Oturum {
    val b = T0.plusMinutes(n * 30L)
    return Oturum(kimlik, 7, b, b.plusMinutes(25), 25 * 60, listOf(Aralik(b, b.plusMinutes(25))))
}

private fun hata(r: AgSonucu<*>): AgSonucu.Hata = r as? AgSonucu.Hata ?: throw AssertionError("hata bekleniyordu: $r")

private fun zlib(b: ByteArray, sozluk: ByteArray? = null): ByteArray {
    val d = Deflater()
    if (sozluk != null) d.setDictionary(sozluk)
    d.setInput(b); d.finish()
    val o = ByteArrayOutputStream()
    val t = ByteArray(4096)
    while (!d.finished()) o.write(t, 0, d.deflate(t))
    d.end()
    return o.toByteArray()
}

private fun basarisiz(blok: () -> Unit): Boolean = runCatching(blok).isFailure

fun kapsamEsitlemeTestleri() {
    wifiEsitlemeTestleri()
    jsonTestleri()
    protokolTestleri()
    yardimciTestleri()
    gecmisKapsamTestleri()
}

// ============================================================================ WifiEsitleme (sahte taşıma)
private fun wifiEsitlemeTestleri() {
    test("eşitleme kapsam: eşleşme yokken hiçbir uç PC'ye gitmez, ESLESMEMIS döner") { runBlocking {
        val k = kur(eslesmis = false)
        esit(BaglantiDurumu.Eslesmemis, k.ist.baglanti.value)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.durumAl()).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.engelAl()).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.oturumlariGonder(listOf(oturum(1)))).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.simdiEsitle()).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.gecmisiCek(null)).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.elleEngel(ElleEngelIstegi.Durdur)).tur)
        esit(0, k.pc.gelen.size); esit(0, k.kesif[0])
        esit(BaglantiDurumu.Eslesmemis, k.ist.baglanti.value)
    } }

    test("eşitleme kapsam: eşitleme kapalıyken eşitleme/takvim/program/dürtü/geçmiş/acil istek atmaz") { runBlocking {
        val k = kur()
        k.depo.esitlemeAcikYaz(false)
        val sonuclar = listOf(k.ist.simdiEsitle(), k.ist.takvimAl(), k.ist.programAl(null), k.ist.durtuleriGonder(emptyList()),
            k.ist.gecmisiCek(null), k.ist.takvimAcil(LocalDate.parse("2027-01-15")))
        for (r in sonuclar) {
            val h = hata(r)
            esit(AgHatasi.GECERSIZ, h.tur); esit(WifiEsitleme.ESITLEME_KAPALI, h.ayrinti)
        }
        esit(0, k.pc.gelen.size)
        dogru(k.ist.baglanti.value is BaglantiDurumu.Bagli, "durum değişmemeli: ${k.ist.baglanti.value}")
    } }

    test("eşitleme kapsam: tek seferlik ağ hatası 1,5 sn beklenip bir kez yeniden denenir ve başarılır") { runBlocking {
        val k = kur()
        var n = 0
        k.pc.cevap = { g -> if (n++ == 0) throw IOException("koptu") else k.pc.varsayilan(g) }
        val r = k.ist.durumAl()
        dogru(r is AgSonucu.Basarili, "$r")
        esit(2, k.pc.sayi("GET", Protokol.YOL_DURUM))
        esit(listOf(WifiEsitleme.TEKRAR_BEKLEME_MS), k.beklemeler)
        esit(0, k.kesif[0])                                          // ikinci deneme tuttu: keşif yok
        dogru(k.ist.baglanti.value is BaglantiDurumu.Bagli)
    } }

    test("eşitleme kapsam: iki deneme de ulaşılamazsa ULASILAMIYOR, rozet Ulaşılamıyor, keşif bir kez") { runBlocking {
        val k = kur()
        k.pc.cevap = { throw IOException("kapalı") }
        val h = hata(k.ist.engelAl())
        esit(AgHatasi.ULASILAMIYOR, h.tur); esit("kapalı", h.ayrinti)
        esit(2, k.pc.sayi("GET", Protokol.YOL_ENGEL))
        esit(1, k.kesif[0])
        esit(BaglantiDurumu.Ulasilamiyor("EV-PC", null), k.ist.baglanti.value)
        // IOException dışı istisna da sızmaz, ULASILAMIYOR olur (ayrıntı: sınıf adı)
        k.pc.cevap = { throw IllegalStateException() }
        esit(AgSonucu.Hata(AgHatasi.ULASILAMIYOR, "IllegalStateException"), k.ist.durumAl())
    } }

    test("eşitleme kapsam: şifresiz boş 400 ve 413 GECERSIZ, yeniden denenmez; 401 YETKISIZ, saat farkı yazılmaz") { runBlocking {
        for (d in listOf(400, 413)) {
            val k = kur()
            k.pc.cevap = { bos(d) }
            esit(AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.SIFRESIZ + d), k.ist.durumAl())
            esit(1, k.pc.gelen.size)
            dogru(k.ist.baglanti.value is BaglantiDurumu.Bagli, "şifresiz cevap rozeti değiştirmez")
        }
        val k = kur()
        k.pc.cevap = { bos(401) }
        esit(AgSonucu.Hata(AgHatasi.YETKISIZ, WifiEsitleme.SIFRESIZ + 401), k.ist.durumAl())
        esit(1, k.pc.gelen.size)
        esit(null, k.ist.saatFarkiSn.value)
        esit(0, k.kesif[0])
    } }

    test("eşitleme kapsam: şifresiz boş 429 MESGUL sayılır, bir kez yeniden denenir; gövdeli şifresiz cevap IMZA_GECERSIZ") { runBlocking {
        val k = kur()
        k.pc.cevap = { bos(429) }
        esit(AgSonucu.Hata(AgHatasi.MESGUL, WifiEsitleme.SIFRESIZ + 429), k.ist.engelAl())
        esit(2, k.pc.gelen.size)
        esit(0, k.kesif[0])
        // şifresiz ama gövdeli 503 (araya giren cihaz) doğrulanamaz: kullanılmaz
        k.pc.cevap = { HamCevap(503, emptyMap(), "{\"hata\":\"mesgul\"}".toByteArray()) }
        esit(AgHatasi.IMZA_GECERSIZ, hata(k.ist.engelAl()).tur)
    } }

    test("eşitleme kapsam: mühürlü 403 onay_bekliyor, 503 mesgul, 503 başka hata ve hatasız 500 ayrı türlere düşer") { runBlocking {
        val k = kur()
        k.pc.cevap = { k.pc.muhurlu(it, 403, mapOf("hata" to "onay_bekliyor")) }
        esit(AgSonucu.Hata(AgHatasi.ONAY_BEKLIYOR, "onay_bekliyor"), k.ist.durumAl())
        esit(1, k.pc.gelen.size)                                      // onay beklerken yeniden denenmez
        k.pc.gelen.clear()
        k.pc.cevap = { k.pc.muhurlu(it, 503, mapOf("hata" to "mesgul")) }
        esit(AgSonucu.Hata(AgHatasi.MESGUL, "mesgul"), k.ist.durumAl())
        esit(2, k.pc.gelen.size)                                      // meşgul: bir kez daha
        k.pc.gelen.clear()
        k.pc.cevap = { k.pc.muhurlu(it, 503, mapOf("hata" to "site_engeli_kapali")) }
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, "site_engeli_kapali"), k.ist.durumAl())
        k.pc.cevap = { k.pc.muhurlu(it, 500, mapOf("x" to 1)) }
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, "http 500"), k.ist.durumAl())
        k.pc.cevap = { k.pc.muhurlu(it, 403, listOf("onay_bekliyor")) }  // nesne değil: hata alanı yok
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, "http 403"), k.ist.durumAl())
    } }

    test("eşitleme kapsam: mühürlü ama JSON olmayan gövde 'bozuk JSON', boş ya da eksik 2xx gövde biçim hatası verir") { runBlocking {
        val k = kur()
        k.pc.cevap = { k.pc.muhurlu(it, 200, null, ham = "{\"pc_adi\":".toByteArray()) }
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, "bozuk JSON"), k.ist.durumAl())
        esit(1, k.pc.gelen.size)                                      // doğrulanmış cevap: yeniden denenmez
        k.pc.cevap = { k.pc.muhurlu(it, 200, null) }
        val h = hata(k.ist.durumAl())
        esit(AgHatasi.GECERSIZ, h.tur); dogru(h.ayrinti!!.startsWith("biçim:"), "${h.ayrinti}")
        // mühürlü 200 ama `simdi` yok: durum kullanılmaz, PC adı değişmez
        k.pc.cevap = { k.pc.muhurlu(it, 200, mapOf("pc_adi" to "X")) }
        dogru(hata(k.ist.durumAl()).ayrinti!!.startsWith("biçim:"))
        esit("EV-PC", k.kasa.kayit!!.pcAdi)
    } }

    test("eşitleme kapsam: cevap zamanı ±60 sn içinde kabul, 61 sn sapınca IMZA_GECERSIZ (iki deneme, keşif yok)") { runBlocking {
        for (sapma in listOf(-60L, 60L)) {
            val k = kur()
            k.pc.cevap = { k.pc.muhurlu(it, 200, k.pc.durumNesnesi(), zaman = k.pc.saatSn + sapma) }
            dogru(k.ist.durumAl() is AgSonucu.Basarili, "sapma $sapma kabul edilmeli")
        }
        for (sapma in listOf(-61L, 61L)) {
            val k = kur()
            k.pc.cevap = { k.pc.muhurlu(it, 200, k.pc.durumNesnesi(), zaman = k.pc.saatSn + sapma) }
            esit(AgSonucu.Hata(AgHatasi.IMZA_GECERSIZ), k.ist.durumAl())
            esit(2, k.pc.gelen.size)
            esit(0, k.kesif[0])
        }
    } }

    test("eşitleme kapsam: başka isteğin nonce'unu taşıyan cevap kullanılmaz; yeniden deneme yeni nonce ile gider") { runBlocking {
        val k = kur()
        var onceki: String? = null
        k.pc.cevap = { g ->
            val n = onceki ?: "0".repeat(32)
            onceki = g.nonce
            k.pc.muhurlu(g, 200, k.pc.durumNesnesi(), nonce = n)
        }
        esit(AgSonucu.Hata(AgHatasi.IMZA_GECERSIZ), k.ist.durumAl())
        esit(2, k.pc.gelen.size)
        dogru(k.pc.gelen[0].nonce != k.pc.gelen[1].nonce, "yeniden deneme yeni nonce ile gitmeli")
    } }

    test("eşitleme kapsam: PC adı değişince kayıt ve rozet yeni adı alır, anahtar ve adres korunur") { runBlocking {
        val k = kur(pcAdi = "ESKI-AD")
        k.pc.pcAdi = "YENI-AD"
        val r = k.ist.durumAl() as AgSonucu.Basarili
        esit("YENI-AD", r.deger.pcAdi)
        esit("YENI-AD", k.kasa.kayit!!.pcAdi)
        dogru(k.kasa.kayit!!.kok.contentEquals(KOK)); esit(ADRES, k.kasa.kayit!!.adres)
        esit(BaglantiDurumu.Bagli("YENI-AD", null), k.ist.baglanti.value)
        esit(SAAT_SN, r.deger.alindi!!.toEpochSecond())                // alınma anı istemci saatinden
        // ad aynıysa kayıt yeniden yazılmaz
        val once = k.kasa.kayit
        k.ist.durumAl()
        dogru(once === k.kasa.kayit, "aynı adla kayıt yeniden yazılmamalı")
    } }

    test("eşitleme kapsam: karışık PC cevabı — alınan ve 'tekrar' gönderildi, izin_yok/gelecek kuyrukta, 'sure' reddedildi kalır") { runBlocking {
        val k = kur()
        val nedenler = mapOf(1 to null, 2 to "tekrar", 3 to "izin_yok", 4 to "gelecek", 5 to "sure")
        nedenler.keys.forEach { k.depo.oturumKaydet(oturum(it)) }
        k.pc.cevap = { g ->
            if (g.yol != Protokol.YOL_OTURUMLAR) k.pc.varsayilan(g) else {
                val al = mutableListOf<String>(); val red = mutableListOf<Map<String, Any?>>()
                for (u in k.pc.uuidler(g)) {
                    val neden = nedenler.entries.first { uuid(it.key) == u }.value
                    if (neden == null) al += u else red += mapOf("uuid" to u, "neden" to neden)
                }
                k.pc.muhurlu(g, 200, mapOf("alinan" to al, "reddedilen" to red))
            }
        }
        val r = k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar()) as AgSonucu.Basarili
        esit(listOf(uuid(1)), r.deger.alinan)
        esit(listOf(2, 3, 4, 5).map { OturumGonderimSonucu.Reddedilen(uuid(it), nedenler.getValue(it)!!) }.toSet(),
            r.deger.reddedilen.toSet())
        esit(setOf(uuid(3), uuid(4)), k.depo.gonderilmemisOturumlar().map { it.uuid }.toSet())
        esit(listOf(uuid(5) to "sure"), k.depo.reddedilenOturumlar().first().map { it.uuid to it.redNedeni })
        // geçici redler sonraki gönderimde yeniden gider ve bu kez alınır
        k.pc.cevap = { k.pc.varsayilan(it) }
        k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar())
        esit(listOf(uuid(3), uuid(4)), k.pc.uuidler(k.pc.gelen.last()).sorted())
        esit(0, k.depo.gonderilmemisOturumlar().size)
    } }

    test("eşitleme kapsam: 50'den çok oturum 50'lik isteklere bölünür; ikinci istek düşerse ilk 50 gönderildi, kalanlar kuyrukta") { runBlocking {
        val k = kur()
        (1..60).forEach { k.depo.oturumKaydet(oturum(it)) }
        var istek = 0
        k.pc.cevap = { g ->
            if (g.yol == Protokol.YOL_OTURUMLAR && istek++ > 0) throw IOException("koptu") else k.pc.varsayilan(g)
        }
        esit(AgHatasi.ULASILAMIYOR, hata(k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar())).tur)
        val ilk = k.pc.uuidler(k.pc.gelen.first())
        esit(Protokol.ISTEK_BASINA_EN_COK_OTURUM, ilk.size)
        esit(3, k.pc.sayi("POST", Protokol.YOL_OTURUMLAR))             // 1 başarılı + 1 deneme + 1 yeniden deneme
        val kalan = k.depo.gonderilmemisOturumlar().map { it.uuid }.toSet()
        esit((1..60).map { uuid(it) }.toSet() - ilk.toSet(), kalan)
        esit(10, kalan.size)
        // ağ dönünce yalnız kalan 10 gider
        k.pc.cevap = { k.pc.varsayilan(it) }
        dogru(k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar()) is AgSonucu.Basarili)
        esit(kalan, k.pc.uuidler(k.pc.gelen.last()).toSet())
        esit(0, k.depo.gonderilmemisOturumlar().size)
    } }

    test("eşitleme kapsam: büyük harfli uuid küçük harfle gider, PC onayı yerel kimliğe eşlenir") { runBlocking {
        val k = kur()
        val buyuk = "0F8FAD5B-D9CB-469F-A165-70867728950E"
        k.depo.oturumKaydet(oturum(1, buyuk))
        val r = k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar()) as AgSonucu.Basarili
        esit(listOf(buyuk.lowercase()), k.pc.uuidler(k.pc.gelen.single()))
        esit(listOf(buyuk), r.deger.alinan)
        esit(0, k.depo.gonderilmemisOturumlar().size)
    } }

    test("eşitleme kapsam: yarıda kesilen eşitleme durumu 'eşitleniyor'da bırakmaz") { runBlocking {
        val k = kur()
        k.pc.cevap = { throw kotlinx.coroutines.CancellationException("ekran kapandı") }
        dogru(basarisiz { runBlocking { k.ist.simdiEsitle() } }, "iptal yutulmaz")
        dogru(k.ist.baglanti.value is BaglantiDurumu.Bagli, "${k.ist.baglanti.value}")
        k.pc.cevap = { throw IOException("ağ yok") }
        k.ist.simdiEsitle()
        dogru(k.ist.baglanti.value is BaglantiDurumu.Ulasilamiyor, "${k.ist.baglanti.value}")
        k.pc.cevap = { throw kotlinx.coroutines.CancellationException("ekran kapandı") }
        basarisiz { runBlocking { k.ist.simdiEsitle() } }
        dogru(k.ist.baglanti.value is BaglantiDurumu.Ulasilamiyor, "iptal 'bağlı' göstermez: ${k.ist.baglanti.value}")
    } }

    test("eşitleme kapsam: elle engel başlat ulaşılamazsa PC'ye sorulur; engel zaten elle açıksa yeniden gönderilmez") { runBlocking {
        val k = kur()
        k.pc.cevap = { g ->
            when (g.yol) {
                Protokol.YOL_ELLE_ENGEL -> throw IOException("cevap kayboldu")
                Protokol.YOL_ENGEL -> k.pc.muhurlu(g, 200, mapOf("etkin" to true, "neden" to "elle", "liste" to emptyList<Any>(), "surum" to 3))
                else -> k.pc.varsayilan(g)
            }
        }
        esit(AgSonucu.Basarili(Unit), k.ist.elleEngel(ElleEngelIstegi.Baslat(25)))
        esit(2, k.pc.sayi("POST", Protokol.YOL_ELLE_ENGEL))           // istek + AYNI isteğin tekrarı (PC işlemi yinelemez)
        esit(1, k.pc.gelen.filter { it.yol == Protokol.YOL_ELLE_ENGEL }.map { it.nonce }.distinct().size)
        esit(1, k.pc.sayi("GET", Protokol.YOL_ENGEL))
        esit(EngelNedeni.ELLE, k.depo.engelOnbellegi()!!.neden)
        esit("3", k.depo.engelOnbellegi()!!.surum)
    } }

    test("eşitleme kapsam: elle engel başlat ulaşılamadı ve PC'de engel yoksa yeni istek tam bir kez gönderilir") { runBlocking {
        val k = kur()
        var post = 0
        k.pc.cevap = { g ->
            when (g.yol) {
                Protokol.YOL_ELLE_ENGEL -> if (post++ < 2) throw IOException("koptu")
                    else k.pc.muhurlu(g, 200, mapOf("tamam" to true, "mesaj" to null, "engel" to null))
                Protokol.YOL_ENGEL -> k.pc.muhurlu(g, 200, mapOf("etkin" to false, "liste" to emptyList<Any>()))
                else -> k.pc.varsayilan(g)
            }
        }
        esit(AgSonucu.Basarili(Unit), k.ist.elleEngel(ElleEngelIstegi.Baslat(null)))
        esit(3, k.pc.sayi("POST", Protokol.YOL_ELLE_ENGEL))
        esit(2, k.pc.gelen.filter { it.yol == Protokol.YOL_ELLE_ENGEL }.map { it.nonce }.distinct().size)
        esit(mapOf("islem" to "baslat", "sure_dk" to null), k.pc.gelen.last().govde)
        esit(null, k.depo.engelOnbellegi())                           // cevapta engel yok: önbellek yazılmaz
    } }

    test("eşitleme kapsam: elle engel başlat — PC'nin durumu da alınamazsa ilk hata döner, istek yinelenmez") { runBlocking {
        val k = kur()
        k.pc.cevap = { throw IOException("ağ yok") }
        esit(AgHatasi.ULASILAMIYOR, hata(k.ist.elleEngel(ElleEngelIstegi.Baslat(50))).tur)
        esit(2, k.pc.sayi("POST", Protokol.YOL_ELLE_ENGEL))          // istek + aynısının tekrarı; yeni istek yok
        esit(2, k.pc.sayi("GET", Protokol.YOL_ENGEL))                 // durum sorusu idempotent: iki deneme
    } }

    test("eşitleme kapsam: elle engel — tamam=false mesajla GECERSIZ, cevaptaki engel önbelleğe; durdur yeniden denenir") { runBlocking {
        val k = kur()
        k.pc.cevap = { g ->
            k.pc.muhurlu(g, 200, mapOf("tamam" to false, "mesaj" to "Ders sürerken kapatılamaz",
                "engel" to mapOf("etkin" to true, "neden" to "ders", "liste" to emptyList<Any>())))
        }
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, "Ders sürerken kapatılamaz"), k.ist.elleEngel(ElleEngelIstegi.Durdur))
        esit(EngelNedeni.DERS, k.depo.engelOnbellegi()!!.neden)
        val k2 = kur()
        var n = 0
        k2.pc.cevap = { g -> if (n++ == 0) throw IOException("koptu") else k2.pc.muhurlu(g, 200, mapOf("tamam" to true)) }
        esit(AgSonucu.Basarili(Unit), k2.ist.elleEngel(ElleEngelIstegi.Durdur))
        esit(2, k2.pc.sayi("POST", Protokol.YOL_ELLE_ENGEL))
        esit(listOf(WifiEsitleme.TEKRAR_BEKLEME_MS), k2.beklemeler)
        // cevap nesne değilse (tamam yok) başarı sayılmaz
        k2.pc.cevap = { g -> k2.pc.muhurlu(g, 200, listOf(true)) }
        esit(AgSonucu.Hata(AgHatasi.GECERSIZ, null), k2.ist.elleEngel(ElleEngelIstegi.Durdur))
    } }

    test("eşitleme kapsam: şimdi eşitle — oturum gönderimi düşerse durum alınmaz, son eşitleme yazılmaz, oturum kuyrukta") { runBlocking {
        val k = kur()
        k.depo.oturumKaydet(oturum(1))
        k.pc.cevap = { g -> if (g.yol == Protokol.YOL_OTURUMLAR) throw IOException("koptu") else k.pc.varsayilan(g) }
        esit(AgHatasi.ULASILAMIYOR, hata(k.ist.simdiEsitle()).tur)
        esit(0, k.pc.sayi("GET", Protokol.YOL_DURUM))
        esit(null, k.kasa.kayit!!.sonEsitlemeMs)
        esit(null, k.depo.sonEsitleme.first())
        esit(BaglantiDurumu.Ulasilamiyor("EV-PC", null), k.ist.baglanti.value)
        esit(listOf(uuid(1)), k.depo.gonderilmemisOturumlar().map { it.uuid })
    } }

    test("eşitleme kapsam: şimdi eşitle başarıda son eşitleme istemci saatiyle yazılır, ders hedefi bugünkü özetten gelir") { runBlocking {
        val k = kur()
        k.pc.cevap = { g ->
            if (g.yol == Protokol.YOL_DURUM) k.pc.muhurlu(g, 200, k.pc.durumNesnesi() + mapOf(
                "dersler" to listOf(mapOf("id" to 7, "ad" to "Kimya", "renk" to "#38bdf8")),
                "bugun" to mapOf("toplam_sn" to 60, "hedef_sn" to 7200,
                    "dersler" to listOf(mapOf("id" to 7, "ad" to "Kimya", "renk" to "#38bdf8", "sn" to 60, "plan_sn" to 3000)))))
            else k.pc.varsayilan(g)
        }
        val r = k.ist.simdiEsitle() as AgSonucu.Basarili
        esit(null, r.deger.engel)                                     // mühürlü 404 engel ucu: site engeli yok sayılır
        esit(null, r.deger.takvim)                                    // takvim ucu yok: eşitleme yine başarılı
        esit(SAAT_SN * 1000, k.kasa.kayit!!.sonEsitlemeMs)
        esit(SAAT_SN, k.depo.sonEsitleme.first()!!.toEpochSecond())
        esit(listOf(Ders(7, "Kimya", "#38bdf8", 3000)), k.depo.dersler.first().filter { it.id > 0 })
        val b = k.ist.baglanti.value as BaglantiDurumu.Bagli
        esit("EV-PC", b.pcAdi); esit(SAAT_SN, b.sonEsitleme!!.toEpochSecond())
        // kuyruk boş: oturum isteği yok; önce durum, sonra engel; ilk eşitleme tüm geçmişi ister
        esit(listOf(Protokol.YOL_DURUM, Protokol.YOL_ENGEL), k.pc.gelen.take(2).map { it.yol })
        esit(0, k.pc.sayi("POST", Protokol.YOL_OTURUMLAR))
        dogru(k.pc.gelen.any { it.yol == ProtokolGecmis.gecmisYolu(null) }, "ilk eşitleme tüm geçmişi ister")
    } }

    test("eşitleme kapsam: eşleşmeyi kaldır kasayı siler, rozet Eşleşmemiş olur, sonraki istek PC'ye gitmez") { runBlocking {
        val k = kur()
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        val once = k.pc.gelen.size
        k.ist.eslesmeyiKaldir()
        esit(null, k.kasa.kayit)
        esit(BaglantiDurumu.Eslesmemis, k.ist.baglanti.value)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.durumAl()).tur)
        esit(AgHatasi.ESLESMEMIS, hata(k.ist.simdiEsitle()).tur)
        esit(once, k.pc.gelen.size)
        esit(0, k.kesif[0])
    } }

    test("eşitleme kapsam: dürtü cevabı sözleşme dışıysa (gun 9 / tamam yok / kesirli gun) biçim hatası, başarı sayılmaz") { runBlocking {
        val k = kur()
        for (kotu in listOf(mapOf("tamam" to true, "gun" to 9), mapOf("gun" to 1), mapOf("tamam" to true, "gun" to 1.0))) {
            k.pc.cevap = { g -> k.pc.muhurlu(g, 200, kotu) }
            val h = hata(k.ist.durtuleriGonder(emptyList()))
            esit(AgHatasi.GECERSIZ, h.tur); dogru(h.ayrinti!!.startsWith("biçim:"), "$kotu -> ${h.ayrinti}")
        }
        k.pc.cevap = { g -> k.pc.muhurlu(g, 200, mapOf("tamam" to true, "gun" to 0)) }
        esit(AgSonucu.Basarili(Unit), k.ist.durtuleriGonder(emptyList()))
        esit(mapOf("gunler" to emptyList<Any>()), k.pc.gelen.last().govde)
    } }
}

// ============================================================================ Json
private fun jsonTestleri() {
    test("eşitleme kapsam: JSON unicode kaçışı ve vekil çift okunur; yazıcı ASCII dışını ve '/'yi kaçışsız yazar") {
        esit("ç\uD83D\uDE00", Json.oku("\"\\u00e7\\ud83d\\ude00\""))
        esit("ÇÖ", Json.oku("\"\\u00C7\\u00d6\""))                  // büyük / küçük hex
        esit("\"ç\uD83D\uDE00\"", Json.yaz("ç\uD83D\uDE00"))
        esit("\"/\"", Json.yaz("/"))                                  // Python json.dumps da kaçışlamaz
        esit("/", Json.oku("\"\\/\""))
    }

    test("eşitleme kapsam: JSON denetim karakterleri kaçışla yazılır, ham hâli okunmaz; gidiş-dönüş bozulmaz") {
        esit("\"\\u0000\\u001f\\b\\f\\t\\r\\n\"", Json.yaz("\u0000\u001f\b\u000c\t\r\n"))
        val hepsi = (0 until 32).map { it.toChar() }.joinToString("") + "\"\\ş\uD83D\uDE00\u007f"
        esit(hepsi, Json.oku(Json.yaz(hepsi)))
        for (c in listOf('\u0000', '\t', '\n', '\u001f')) dogru(basarisiz { Json.oku("\"a${c}b\"") }, "ham ${c.code}")
        dogru(basarisiz { Json.oku("\"\\x41\"") }, "bilinmeyen kaçış")
        dogru(basarisiz { Json.oku("\"abc\\") }, "kaçışta biten metin")
        dogru(basarisiz { Json.oku("\"\\u12\"") }, "kısa \\u")
    }

    test("eşitleme kapsam: JSON sayıları — tamsayı Long, kesir/üs Double, taşan tamsayı Double, bozuk/sonsuz/uzun red") {
        esit(0L, Json.oku("0")); esit(0L, Json.oku("-0"))
        esit(Long.MAX_VALUE, Json.oku("9223372036854775807")); esit(Long.MIN_VALUE, Json.oku("-9223372036854775808"))
        esit(9.223372036854775808e18, Json.oku("9223372036854775808"))
        esit(100.0, Json.oku("1e2")); esit(0.01, Json.oku("1E-2")); esit(-1500.0, Json.oku("-1.5e+3"))
        for (b in listOf("-", "1.2.3", "--1", "1e999", "-1e999", "4".repeat(41), "+1", ".5", "1e")) {
            dogru(basarisiz { Json.oku(b) }, "kabul edildi: $b")
        }
        esit("[1,-2,1.5,9223372036854775807]", Json.yaz(listOf(1, -2L, 1.5, Long.MAX_VALUE)))
        dogru(basarisiz { Json.yaz(Double.NaN) }); dogru(basarisiz { Json.yaz(Double.POSITIVE_INFINITY) })
    }

    test("eşitleme kapsam: JSON derinlik sınırı 32 — kök 0'dan 32'ye dek kabul, 33. düzey red (yığın taşmaz)") {
        dogru(Json.oku("[".repeat(33) + "]".repeat(33)) is List<*>)            // en içteki boş dizi 32. düzey
        dogru(basarisiz { Json.oku("[".repeat(34) + "]".repeat(34)) })
        dogru(Json.oku("{\"a\":".repeat(32) + "1" + "}".repeat(32)) is Map<*, *>)   // değer 32. düzey
        dogru(basarisiz { Json.oku("{\"a\":".repeat(33) + "1" + "}".repeat(33)) })
        dogru(runCatching { Json.oku("[".repeat(100_000)) }.exceptionOrNull() is Json.Hata, "çok derin girdi Json.Hata")
    }

    test("eşitleme kapsam: JSON boşluk her yerde kabul; boş girdi, sondaki fazla veri, sondaki virgül red") {
        esit(mapOf("a" to listOf(1L, 2L)), Json.oku(" \t\n{ \"a\" :\r\n[ 1 , 2 ] } \n"))
        esit(emptyList<Any?>(), Json.oku("[ ]")); esit(emptyMap<String, Any?>(), Json.oku("{ }"))
        for (b in listOf("", "   ", "{} x", "nulll", "{,}", "[,1]", "{\"a\":1,}", "[1,]", "{'a':1}", "True", "{\"a\"}", "{1:2}")) {
            dogru(runCatching { Json.oku(b) }.exceptionOrNull() is Json.Hata, "Json.Hata bekleniyordu: '$b'")
        }
    }

    test("eşitleme kapsam: JSON anahtar sırası okunurken korunur, aynen yazılır; desteklenmeyen tür yazılamaz") {
        val m = Json.oku("{\"z\":1,\"a\":{\"y\":null,\"b\":[]},\"m\":\"x\"}")
        esit(listOf("z", "a", "m"), (m as Map<*, *>).keys.toList())
        esit("{\"z\":1,\"a\":{\"y\":null,\"b\":[]},\"m\":\"x\"}", Json.yaz(m))
        dogru(basarisiz { Json.yaz(setOf(1)) }, "küme")
        dogru(basarisiz { Json.yaz(1.5f) }, "Float")
        dogru(basarisiz { Json.yaz(mapOf(1 to 2)) }, "metin olmayan anahtar")
    }

    test("eşitleme kapsam: JSON tür yardımcıları yanlış türde yalnız Json.Hata verir") {
        val m = Json.oku("{\"t\":3.0,\"k\":3.5,\"b\":1e16,\"s\":\"3\",\"n\":null,\"m\":true}").jNesne()
        esit(3L, m.tamsayi("t"))
        for (a in listOf("k", "b", "s", "n", "m", "yok")) dogru(runCatching { m.tamsayi(a) }.exceptionOrNull() is Json.Hata, a)
        esit(7L, m.tamsayiYaDa("yok", 7)); esit(7L, m.tamsayiYaDa("n", 7))
        dogru(runCatching { m.tamsayiYaDa("s", 7) }.exceptionOrNull() is Json.Hata, "var olan bozuk alan varsayılana düşmez")
        esit(true, m.mantiksal("m"))
        dogru(runCatching { m.mantiksal("s") }.exceptionOrNull() is Json.Hata)
        dogru(runCatching { m.metin("t") }.exceptionOrNull() is Json.Hata)
        esit(null, m.metinYaDaNull("t")); esit("3", m.metinYaDaNull("s"))
        dogru(runCatching { listOf(1).jNesne() }.exceptionOrNull() is Json.Hata)
        dogru(runCatching { m.jDizi() }.exceptionOrNull() is Json.Hata)
    }
}

// ============================================================================ Protokol
private fun protokolTestleri() {
    test("eşitleme kapsam: gönderim sonucu — eksik listeler boş, metin olmayan uuid atlanır, nedensiz red 'gecersiz'") {
        esit(OturumGonderimSonucu(emptyList(), emptyList()), Protokol.gonderimSonucuCoz(Json.oku("{}")))
        val s = Protokol.gonderimSonucuCoz(Json.oku("""{"alinan":["a",5,null],"reddedilen":[{"neden":"sure"},{"uuid":"x"}]}"""))
        esit(listOf("a"), s.alinan)
        esit(listOf(OturumGonderimSonucu.Reddedilen("", "sure"), OturumGonderimSonucu.Reddedilen("x", "gecersiz")), s.reddedilen)
        dogru(basarisiz { Protokol.gonderimSonucuCoz(Json.oku("""{"alinan":"a"}""")) })
        dogru(basarisiz { Protokol.gonderimSonucuCoz(Json.oku("""{"reddedilen":["x"]}""")) })
        dogru(basarisiz { Protokol.gonderimSonucuCoz(Json.oku("[]")) })
    }

    test("eşitleme kapsam: red nedenleri — yalnız oturuma bağlı nedenler kalıcı; izin_yok, gelecek, ic_hata ve bilinmeyen geçici") {
        for (n in listOf("izin_yok", "gelecek", "ic_hata", "", "bilinmeyen")) dogru(!Protokol.kaliciRed(n), n)
        for (n in listOf("sure", "zaman", "ders_yok", "tekrar", "gecersiz", "eski")) dogru(Protokol.kaliciRed(n), n)
        dogru(Protokol.pcdeVar("tekrar"))
        for (n in listOf("sure", "izin_yok", "Tekrar")) dogru(!Protokol.pcdeVar(n), n)
    }

    test("eşitleme kapsam: zaman — dilimsiz ISO PC dilimi (+03:00) sayılır, yazım saniyeye kesilir, bozuk zaman Json.Hata") {
        esit(OffsetDateTime.parse("2026-12-06T10:00:00+03:00"), Protokol.isoOku("2026-12-06T10:00:00"))
        esit(OffsetDateTime.parse("2026-12-06T10:00:00Z"), Protokol.isoOku("2026-12-06T10:00:00Z"))
        for (b in listOf("2026-12-06", "dün", "", "2026-12-06 10:00:00")) {
            dogru(runCatching { Protokol.isoOku(b) }.exceptionOrNull() is Json.Hata, b)
        }
        esit("2026-12-06T10:00:00+03:00", Protokol.isoYaz(OffsetDateTime.parse("2026-12-06T10:00:00.987+03:00")))
        esit("2026-12-06T07:00:00+00:00", Protokol.isoYaz(OffsetDateTime.parse("2026-12-06T07:00:00Z")))
    }

    test("eşitleme kapsam: PC durumu — eksik alanlar varsayılan, bozuk renk boş, bilinmeyen ders durumu red, simdi zorunlu") {
        val d = Protokol.pcDurumuCoz(Json.oku("""{"simdi":"2026-12-06T10:00:00"}"""))
        esit("PC", d.pcAdi); esit(null, d.dersAktif); esit(0L, d.bugun.toplamSn); esit(0L, d.molaBakiyeSn)
        esit(emptyList<Ders>(), d.dersler); esit(null, d.seri); esit(null, d.mola); esit(null, d.koc); esit(null, d.molaKurali)
        esit(OffsetDateTime.parse("2026-12-06T10:00:00+03:00"), d.simdi)
        dogru(basarisiz { Protokol.pcDurumuCoz(Json.oku("""{"pc_adi":"PC"}""")) }, "simdi yok")
        val dolu = Protokol.pcDurumuCoz(Json.oku("""{"simdi":"2026-12-06T10:00:00+03:00","dersler":[{"id":3,"ad":"Fizik","renk":"kırmızı"},{"id":4}],
            "bugun":{"dersler":[{"id":3,"plan_sn":1800}]},"ders_aktif":{"ders_id":3,"basladi":"2026-12-06T09:00:00","durum":"duraklatildi"}}"""))
        esit(listOf(Ders(3, "Fizik", "", 1800), Ders(4, "", "", 0)), dolu.dersler)
        esit(AktifDersDurumu.DURAKLATILDI, dolu.dersAktif!!.durum); esit("", dolu.dersAktif!!.dersAdi)
        esit(null, Protokol.pcDurumuCoz(Json.oku("""{"simdi":"2026-12-06T10:00:00","ders_aktif":{"ders_id":3,"durum":"calisiyor"}}""")).dersAktif)
        dogru(basarisiz {
            Protokol.pcDurumuCoz(Json.oku("""{"simdi":"2026-12-06T10:00:00","ders_aktif":{"ders_id":3,"basladi":"2026-12-06T09:00:00","durum":"uyuyor"}}"""))
        }, "bilinmeyen ders durumu")
    }

    test("eşitleme kapsam: engel bilgisi — sürüm her türden metne çevrilir, bilinmeyen neden null, metin olmayan alan atlanır") {
        fun surum(s: String) = Protokol.engelBilgisiCoz(Json.oku("""{"liste":[],"surum":$s}""")).surum
        esit("12", surum("12")); esit("12", surum("12.0")); esit("12.5", surum("12.5")); esit("ab", surum("\"ab\""))
        esit("[1,2]", surum("[1,2]")); esit("", Protokol.engelBilgisiCoz(Json.oku("{}")).surum)
        val e = Protokol.engelBilgisiCoz(Json.oku(
            """{"neden":"baska","liste":[{"ad":"Video","alanlar":["a.com",3,null,"b.com"]},{}],"gruplar":[{"kimlik":"g1"}]}"""))
        esit(false, e.etkin); esit(null, e.neden); esit(null, e.bitis)
        esit(listOf("a.com", "b.com"), e.siteler[0].alanlar); esit("", e.siteler[1].ad); esit(emptyList<String>(), e.siteler[1].alanlar)
        esit("", e.gruplar.single().ad)
        dogru(basarisiz { Protokol.engelBilgisiCoz(Json.oku("""{"gruplar":[{"ad":"x"}]}""")) }, "kimliksiz grup")
    }

    test("eşitleme kapsam: ders cevabı — tamam=false, kimlik ≤ 0 ya da Int sınırı, boş ad reddedilir; bozuk renk boş") {
        esit(Ders(40, "Biyoloji", "#A78BFA"), Protokol.dersCevabiCoz(Json.oku("""{"tamam":true,"ders":{"id":40,"ad":"Biyoloji","renk":"#A78BFA"}}""")))
        esit(Ders(41, "Tarih", ""), Protokol.dersCevabiCoz(Json.oku("""{"tamam":true,"ders":{"id":41,"ad":"Tarih","renk":null}}""")))
        for (kotu in listOf(
            """{"tamam":false,"ders":{"id":40,"ad":"B"}}""", """{"tamam":true,"ders":{"id":0,"ad":"B"}}""",
            """{"tamam":true,"ders":{"id":-3,"ad":"B"}}""", """{"tamam":true,"ders":{"id":2147483647,"ad":"B"}}""",
            """{"tamam":true,"ders":{"id":40,"ad":"  "}}""", """{"tamam":true}""", """{"ders":{"id":40,"ad":"B"}}""",
        )) dogru(runCatching { Protokol.dersCevabiCoz(Json.oku(kotu)) }.exceptionOrNull() is Json.Hata, kotu)
    }

    test("eşitleme kapsam: istek mührü — GET gövdesiz başlıkta, POST gövdede; cevap yalnız doğru nonce/yol/durum/zamanla açılır") {
        val r = SecureRandom()
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(KOK)
        val get = Protokol.istekHazirla(KOK, "GET", Protokol.YOL_DURUM, null, SAAT_SN, r)
        esit(0, get.govde.size); esit(SAAT_SN.toString(), get.basliklar[Protokol.BASLIK_ZAMAN])
        esit(0, KriptoV2.muhurAc(t2p, KriptoV2.hexCoz(get.basliklar[Protokol.BASLIK_MUHUR]),
            KriptoV2.istekAad("GET", Protokol.YOL_DURUM, SAAT_SN.toString(), get.nonce))!!.size)
        val post = Protokol.istekHazirla(KOK, "POST", Protokol.YOL_OTURUMLAR, "{}".toByteArray(), SAAT_SN, r)
        esit("application/octet-stream", post.basliklar["Content-Type"]); esit(null, post.basliklar[Protokol.BASLIK_MUHUR])
        esit("{}", String(KriptoV2.muhurAc(t2p, post.govde,
            KriptoV2.istekAad("POST", Protokol.YOL_OTURUMLAR, SAAT_SN.toString(), post.nonce))!!))
        dogru(get.nonce != post.nonce, "her istekte yeni nonce")
        val n = get.nonce
        fun cevap(z: String, durum: Int = 200, yol: String = Protokol.YOL_DURUM) =
            KriptoV2.muhurle(p2t, "ok".toByteArray(), KriptoV2.cevapAad("GET", yol, durum, z, n), r)
        fun ac(z: String, govde: ByteArray, nonce: String = n) = Protokol.cevapAc(KOK, "GET", Protokol.YOL_DURUM,
            200, n, mapOf(Protokol.BASLIK_ZAMAN to z, Protokol.BASLIK_NONCE to nonce), govde, SAAT_SN)
        val z = SAAT_SN.toString()
        esit("ok", String(ac(z, cevap(z))!!))
        esit(null, ac(z, cevap(z), nonce = "f".repeat(32)))
        esit(null, ac(z, cevap(z, yol = Protokol.YOL_ENGEL)))
        esit(null, ac(z, cevap(z, durum = 404)))                     // durum AAD'de: 404 mührü 200 diye kullanılamaz
        val z61 = (SAAT_SN + 61).toString()
        esit(null, ac(z61, cevap(z61)))
        esit(null, ac("1e9", cevap("1e9")))
        val z13 = "1" + "0".repeat(12)                                // 13 hane: biçim dışı
        esit(null, ac(z13, cevap(z13)))
        esit(null, Protokol.cevapAc(KOK, "GET", Protokol.YOL_DURUM, 200, n, mapOf(Protokol.BASLIK_NONCE to n), cevap(z), SAAT_SN))
    }
}

// ============================================================================ Sikistirma, SaatFarki, DurumEkleri
private fun yardimciTestleri() {
    test("eşitleme kapsam: zlib — boş gövde açılır, boş girdi eksik akış; özel sınır tam sınırda geçer; çok baytlı metin bozulmaz") {
        esit(0, Sikistirma.zlibAc(zlib(ByteArray(0))).size)
        val e = runCatching { Sikistirma.zlibAc(ByteArray(0)) }.exceptionOrNull()
        dogru(e is Sikistirma.Hata && e.message == "eksik akış", "$e")
        val yuz = ByteArray(100) { it.toByte() }
        esit(yuz.toList(), Sikistirma.zlibAc(zlib(yuz), sinir = 100).toList())
        dogru(runCatching { Sikistirma.zlibAc(zlib(yuz), sinir = 99) }.exceptionOrNull() is Sikistirma.Hata, "sınır aşımı")
        val metin = "ğüşıöç\uD83D\uDE00".repeat(5000).toByteArray()
        esit(String(metin), String(Sikistirma.zlibAc(zlib(metin))))
    }

    test("eşitleme kapsam: zlib — bozuk Adler-32 ve sözlük isteyen akış reddedilir") {
        val z = zlib("{\"a\":1}".toByteArray())
        val bozuk = z.copyOf().also { it[it.size - 1] = (it[it.size - 1].toInt() xor 1).toByte() }
        dogru(runCatching { Sikistirma.zlibAc(bozuk) }.exceptionOrNull() is Sikistirma.Hata, "Adler-32")
        val s = runCatching { Sikistirma.zlibAc(zlib("abcabc".toByteArray(), sozluk = "abc".toByteArray())) }.exceptionOrNull()
        dogru(s is Sikistirma.Hata && s.message == "sözlük istendi", "$s")
    }

    test("eşitleme kapsam: saat farkı — pc_zaman sınırları dahil, tamsayı olmayan değer, 256 bayttan büyük gövde") {
        val t = SAAT_SN
        fun g(pc: String) = "{\"hata\":\"saat\",\"pc_zaman\":$pc}".toByteArray()
        esit(t - 946_684_800L, SaatFarki.coz(401, g("946684800"), t))
        esit(null, SaatFarki.coz(401, g("946684799"), t))
        esit(t - 4_102_444_800L, SaatFarki.coz(401, g("4102444800"), t))
        esit(null, SaatFarki.coz(401, g("4102444801"), t))
        esit(null, SaatFarki.coz(401, g("\"1800000000\""), t)); esit(null, SaatFarki.coz(401, g("1.8e9"), t))
        esit(null, SaatFarki.coz(401, "[\"saat\"]".toByteArray(), t))
        val tam = g("$t")
        esit(0L, SaatFarki.coz(401, tam + ByteArray(256 - tam.size) { ' '.code.toByte() }, t))     // tam 256 bayt
        esit(null, SaatFarki.coz(401, tam + ByteArray(257 - tam.size) { ' '.code.toByte() }, t))
        esit(-5L, SaatFarki.ayrintidan("saat:-5")); esit(null, SaatFarki.ayrintidan("saat:abc")); esit(null, SaatFarki.ayrintidan(null))
    }

    test("eşitleme kapsam: saat farkı metinleri — en az 1 dakika, gün varken dakika yazılmaz, sıfır fark 'geride'") {
        esit("1 dakika", SaatFarki.sureYazisi(0)); esit("1 dakika", SaatFarki.sureYazisi(-59))
        esit("1 saat", SaatFarki.sureYazisi(3600)); esit("1 gün", SaatFarki.sureYazisi(86_400))
        esit("1 gün", SaatFarki.sureYazisi(86_400 + 59 * 60)); esit("1 gün 1 saat", SaatFarki.sureYazisi(-90_000))
        esit("Telefon saati birkaç saniye geride · birazdan düzelir", SaatFarki.kisaMetin(0))
        esit("Telefon saati birkaç saniye ileride · birazdan düzelir", SaatFarki.kisaMetin(59))
        esit("Telefon saati 1 dakika geride · otomatik saati aç", SaatFarki.kisaMetin(-60))
        dogru("1 gün 1 saat ileride" in SaatFarki.metin(90_000) && "yeniden eşleştirmen gerekmez" in SaatFarki.metin(90_000))
    }

    test("eşitleme kapsam: PC mola kuralı — kimlik ve değer sınırları kapalı aralık, 200 öğe sınırı") {
        val k = DurumEkleri.molaKurali(mapOf(
            "1" to listOf(1L, 0L, 0L), "2147483647" to listOf(1440L, 1440L, 10L), "2147483648" to listOf(60L, 10L, 1L),
            "0" to listOf(60L, 10L, 1L), "-5" to listOf(60L, 10L, 1L), "3" to listOf(1441L, 10L, 1L),
            "4" to listOf(60L, -1L, 1L), "5" to listOf(60L, 10L, 10.5), "6" to listOf(0.5, 10L, 1L), "7" to listOf(60L, 10L, 1L, 1L),
        ))!!
        esit(mapOf(1L to MolaKurali(1.0, 0.0, 0.0), 2147483647L to MolaKurali(1440.0, 1440.0, 10.0)), k)
        val iki = (1..200).associate { it.toString() to listOf(60L, 10L, 1L) }
        esit(200, DurumEkleri.molaKurali(iki)!!.size)
        esit(null, DurumEkleri.molaKurali(iki + ("201" to listOf(60L, 10L, 1L))))
        esit(emptyMap<Long, MolaKurali>(), DurumEkleri.molaKurali(emptyMap<String, Any?>()))
        esit(null, DurumEkleri.molaKurali(null))
    }
}

// ============================================================================ PC geçmişi kapsamları
private fun gecmisKapsamTestleri() {
    val t = OffsetDateTime.parse("2026-12-10T12:00:00+03:00")
    fun g(s: String) = LocalDate.parse(s)
    fun k(bas: String?, bit: String?, dk: Long = 0) = GecmisKapsami(bas?.let(::g), bit?.let(::g), t.plusMinutes(dk))

    test("eşitleme kapsam: geçmiş kapsamı — sınırlar dahil, null sınırsız; kapsar yalnız tümüyle içerdiğinde") {
        val a = k("2026-12-01", "2026-12-07")
        dogru(a.icerir(g("2026-12-01")) && a.icerir(g("2026-12-07")))
        dogru(!a.icerir(g("2026-11-30")) && !a.icerir(g("2026-12-08")))
        dogru(k(null, null).icerir(g("1990-01-01")))
        dogru(k(null, "2026-12-07").icerir(g("2000-01-01"))); dogru(!k("2026-12-01", null).icerir(g("2026-11-30")))
        dogru(a.kapsar(k("2026-12-02", "2026-12-07"))); dogru(a.kapsar(a))
        dogru(!a.kapsar(k("2026-11-30", "2026-12-07"))); dogru(!a.kapsar(k("2026-12-02", null)), "sınırsız uç kapsanmaz")
        dogru(k(null, null).kapsar(k(null, null))); dogru(!a.kapsar(k(null, "2026-12-05")))
    }

    test("eşitleme kapsam: geçmiş kapsamı — daha yeni alınmış dar kapsam, sonradan eklenen eski geniş kapsamla silinmez") {
        val yeniDar = k("2026-12-05", "2026-12-06", dk = 60)
        val l = kapsamEkle(listOf(yeniDar), k(null, null, dk = 0))
        esit(listOf(k(null, null, 0), yeniDar), l)                   // alınma anına göre sıralı
        val p = PcGecmisi(kapsamlar = l)
        esit(t.plusMinutes(60), p.alindi(g("2026-12-05")))            // o gün için en taze çekiş
        esit(t, p.alindi(g("2026-01-01")))
        esit(t.plusMinutes(60), p.sonAlindi)
        // aynı ya da daha yeni anlı, tümüyle kapsayan kayıt eskisini atar
        esit(listOf(k(null, null, 60)), kapsamEkle(listOf(yeniDar), k(null, null, 60)))
    }

    test("eşitleme kapsam: geçmiş kapsamı — aynı çekişin bitişik/üst üste sayfaları birleşir, gün boşluğu ya da başka an birleşmez") {
        esit(listOf(k("2026-12-01", "2026-12-06")), kapsamEkle(listOf(k("2026-12-01", "2026-12-03")), k("2026-12-04", "2026-12-06")))
        esit(listOf(k("2026-12-01", "2026-12-06")), kapsamEkle(listOf(k("2026-12-04", "2026-12-06")), k("2026-12-01", "2026-12-03")))
        esit(listOf(k("2026-12-01", "2026-12-08")), kapsamEkle(listOf(k("2026-12-01", "2026-12-05")), k("2026-12-03", "2026-12-08")))
        esit(2, kapsamEkle(listOf(k("2026-12-01", "2026-12-03")), k("2026-12-05", "2026-12-06")).size)
        esit(2, kapsamEkle(listOf(k("2026-12-01", "2026-12-03")), k("2026-12-04", "2026-12-06", dk = 1)).size)
        esit(listOf(k(null, "2026-12-06")), kapsamEkle(listOf(k(null, "2026-12-03")), k("2026-12-04", "2026-12-06")))
    }

    test("eşitleme kapsam: geçmiş kapsamı en çok 32 kayıt tutar, en eskiler atılır ve günleri çekilmemiş sayılır") {
        var l = emptyList<GecmisKapsami>()
        for (i in 0 until 40) {
            val gun = g("2026-01-01").plusDays(i * 3L).toString()
            l = kapsamEkle(l, k(gun, gun, dk = i.toLong()))
        }
        esit(PcGecmisi.EN_COK_KAPSAM, l.size)
        esit(t.plusMinutes(8), l.first().alindi); esit(t.plusMinutes(39), l.last().alindi)
        val p = PcGecmisi(kapsamlar = l)
        esit(null, p.alindi(g("2026-01-01")))
        dogru(!p.bos); dogru(PcGecmisi().bos); esit(null, PcGecmisi().sonAlindi)
    }

    test("eşitleme kapsam: PC günü gün başlangıç saatinde döner — 03:59 önceki güne sayılır (kasıtlı)") {
        val p = PcGecmisi(gunBaslangicSaati = 4)
        esit(g("2026-12-06"), p.pcGunu(OffsetDateTime.parse("2026-12-07T03:59:59+03:00")))
        esit(g("2026-12-07"), p.pcGunu(OffsetDateTime.parse("2026-12-07T04:00:00+03:00")))
        esit(g("2026-12-06"), p.pcGunu(OffsetDateTime.parse("2026-12-07T00:30:00+03:00")))
        esit(g("2026-12-07"), PcGecmisi(gunBaslangicSaati = 0).pcGunu(OffsetDateTime.parse("2026-12-07T00:00:00+03:00")))
        esit(g("2026-12-06"), PcGecmisi(gunBaslangicSaati = 23).pcGunu(OffsetDateTime.parse("2026-12-07T22:59:00+03:00")))
    }
}
