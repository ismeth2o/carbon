package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.kapsamHataIsleyici
import com.opus.sayac.ui.IZIN_SORU_ARASI_MS
import com.opus.sayac.ui.IzinAdimi
import com.opus.sayac.ui.izinAdimi
import com.opus.sayac.engel.GenelCozuculer
import com.opus.sayac.engel.IpPaketi
import com.opus.sayac.engel.TunelPaketi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.GunOzeti
import com.opus.sayac.ui.ana.gorunum
import com.opus.sayac.ui.ana.sonrakiGunBaslangici
import com.opus.sayac.ui.ana.toplamGunu
import com.opus.sayac.ui.pencere.pencereEki
import com.opus.sayac.veri.PcSeri
import com.opus.sayac.ui.ana.sayaca
import com.opus.sayac.ui.ana.surenOturum
import com.opus.sayac.veri.AnahtarDeger
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.KapanisGecmisi
import com.opus.sayac.veri.MetinDosyasi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.oturumuBol
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.isActive
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import java.net.URLEncoder
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.concurrent.Executors

/*
 * Tur 2 telefon incelemesi (B1, B2, B3, B7, B12): açılış yarışı, diskteki yazım sırası, oturum kuyruğunun dosyaya
 * taşınması, 500+ aralıklı ders ve mola bilgilerinin kalıcılığı. Davranış sınanır: süreç ölümü, diske inmiş durumdan
 * yeni bir depo + model kurularak benzetilir.
 */

private val T = OffsetDateTime.parse("2026-12-21T10:00:00+03:00")
private fun dk(n: Long) = T.plusMinutes(n)
private val KIM = Ders(3, "Kimya", "#B48CFF", 3000)
private val FIZ = Ders(4, "Fizik", "#AA66FF", 3000)

/** Kapanış geçmişi okuması kapı açılana dek askıda (soğuk açılışta Android'in bağlayıcı çağrısı gibi). */
private class AskidaKapanis : KapanisGecmisi {
    val kapi = CompletableDeferred<Unit>()
    override suspend fun sonKapanislar(): List<SurecKapanisi> { kapi.await(); return emptyList() }
    override suspend fun islenenler(): Set<Long>? = emptySet()
    override suspend fun islenenleriYaz(zamanlar: Set<Long>) {}
}

private fun model(depo: KaliciYerelDepo, kapsam: CoroutineScope, saat: () -> OffsetDateTime,
                  kapanis: KapanisGecmisi = KapanisGecmisi.Yok, uuid: () -> String = { "yeni" }): AnaModel {
    val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici(), kapanis)
    return AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, saat, uuid, geriAlMs = 60_000)
}

private suspend fun bekle(n: Int = 20) = repeat(n) { yield() }

// --------------------------------------------------------------------- B2: disk benzetimi
/**
 * Diske inmiş durum: her "dosya"nın kalıcı içeriği. `apply` ile yazılan anahtar belleğe gider ama DİSKE İNMEZ (en
 * kötü durum: süreç QueuedWork boşalmadan ölür); `commit`/[AnahtarDeger.yazHemen] ve dosya yazımı hemen iner. Her
 * kalıcı yazımdan sonra bütün diskin anlık görüntüsü alınır: süreç her yazım noktasında ölebilir.
 */
private class Disk {
    val kalici = HashMap<String, Map<String, String>>()
    val anliklar = mutableListOf<Map<String, Map<String, String>>>()
    fun indir(dosya: String, icerik: Map<String, String>) {
        kalici[dosya] = HashMap(icerik)
        anliklar += kalici.mapValues { HashMap(it.value) }
    }
}

private class DiskDepo(val disk: Disk, val ad: String, val hemen: Boolean, baslangic: Map<String, String>) : AnahtarDeger {
    val bellek = LinkedHashMap(baslangic)
    override fun hepsi(): Map<String, String> = HashMap(bellek)
    override fun yaz(anahtar: String, deger: String?) {
        if (deger == null) bellek.remove(anahtar) else bellek[anahtar] = deger
        if (hemen) disk.indir(ad, bellek)
    }
    override fun yazHemen(anahtar: String, deger: String?) {
        if (deger == null) bellek.remove(anahtar) else bellek[anahtar] = deger
        disk.indir(ad, bellek)                     // commit: bellekteki her şey (bekleyen apply'lar dahil) iner
    }
}

private class DiskDosyasi(val disk: Disk, val ad: String, var icerik: String?) : MetinDosyasi {
    override fun oku(): String? = icerik
    override fun yaz(metin: String?) {
        icerik = metin
        disk.indir(ad, if (metin == null) emptyMap() else mapOf("_" to metin))
    }
}

private fun diskDeposu(disk: Disk, anlik: Map<String, Map<String, String>> = emptyMap()) = KaliciYerelDepo(
    DiskDepo(disk, "ana", hemen = false, anlik["ana"].orEmpty()),
    BellekMetinDosyasi(),
    surenDepo = DiskDepo(disk, "suren", hemen = true, anlik["suren"].orEmpty()),
    oturumDosyasi = DiskDosyasi(disk, "kuyruk", anlik["kuyruk"]?.get("_")),
)

/** Anlık diskten açılış: u1'in çalışması ya kuyrukta ya da geri yüklenen süren derste olmalı. */
private fun u1Kayboldu(anlik: Map<String, Map<String, String>>, simdi: OffsetDateTime): Boolean = runBlocking {
    val depo = diskDeposu(Disk(), anlik)
    val m = model(depo, this, { simdi })
    m.geriYukleme.join()
    val kuyrukta = depo.gonderilmemisOturumlar().any { it.uuid == "u1" && it.netSn > 0 }
    val suruyor = m.sayac.value.uuid == "u1" && m.sayac.value.gecenSn(simdi) > 0
    !kuyrukta && !suruyor
}

fun tur2TelefonTestleri() {
    // ------------------------------------------------------------------ B1
    test("B1: geri yükleme askıdayken ders listesi ve ders seçimi süren dersin kalıcı kaydını SİLMEZ") { runBlocking {
        val saklama = BellekDepolama()
        val kayitli = Sayac().basla(KIM, "u1", dk(0)).duraklat(dk(20)).devam(dk(25))
        KaliciYerelDepo(saklama).surenOturumYaz(kayitli.surenOturum())
        val kapanis = AskidaKapanis()
        val depo = KaliciYerelDepo(saklama)
        val m = model(depo, this, { dk(40) }, kapanis)
        bekle()                                              // geri yükleme kapanış girdisinde askıda
        dogru(!m.geriYukleme.isCompleted, "geri yükleme askıda olmalı")
        m.dersleriGordu(listOf(FIZ, KIM), null)              // AnaSayfa LaunchedEffect(dersler)
        m.dersSec(FIZ)                                       // kullanıcı tekere dokundu
        bekle()
        // Süreç şimdi ölse: yeni açılışta kayıt hâlâ yerinde.
        esit(kayitli.surenOturum(), KaliciYerelDepo(BellekDepolama(saklama.icerik)).surenOturum())
        kapanis.kapi.complete(Unit)
        m.geriYukleme.join(); bekle()
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        esit("u1", m.sayac.value.uuid)
        esit(35L * 60, m.sayac.value.gecenSn(dk(40)))
        esit(kayitli.surenOturum(), KaliciYerelDepo(BellekDepolama(saklama.icerik)).surenOturum())
    } }

    test("B1: pencerede kayıt yine de silindiyse geri yükleme sayacı ekrana koyarken yeniden yazar") { runBlocking {
        val saklama = BellekDepolama()
        val kayitli = Sayac().basla(KIM, "u1", dk(0))
        KaliciYerelDepo(saklama).surenOturumYaz(kayitli.surenOturum())
        val kapanis = AskidaKapanis()
        val depo = KaliciYerelDepo(saklama)
        val m = model(depo, this, { dk(30) }, kapanis)
        bekle()
        depo.surenOturumYaz(null)                            // eski sürümdeki yarışın sonucu
        kapanis.kapi.complete(Unit)
        m.geriYukleme.join(); bekle()
        esit("u1", m.sayac.value.uuid)
        esit(kayitli.surenOturum(), KaliciYerelDepo(BellekDepolama(saklama.icerik)).surenOturum())
    } }

    test("B1: geri yükleme sürerken Başla ertelenir; bitince süren ders gösterilir, yeni oturum açılmaz") { runBlocking {
        val saklama = BellekDepolama()
        val kayitli = Sayac().basla(KIM, "u1", dk(0))
        KaliciYerelDepo(saklama).surenOturumYaz(kayitli.surenOturum())
        val kapanis = AskidaKapanis()
        val depo = KaliciYerelDepo(saklama)
        val m = model(depo, this, { dk(30) }, kapanis)
        bekle()
        m.dersleriGordu(listOf(KIM), null)
        m.basla()
        bekle()
        esit(Evre.DURUYOR, m.sayac.value.evre)               // dokunuş bekletildi
        esit("u1", depo.surenOturum()?.uuid)
        kapanis.kapi.complete(Unit)
        m.geriYukleme.join(); bekle()
        esit("u1", m.sayac.value.uuid)
        esit(30L * 60, m.sayac.value.gecenSn(dk(30)))
        esit(emptyList<Oturum>(), depo.gonderilmemisOturumlar())
    } }

    test("B1: geri yüklemeden önce yeni ders başladıysa eski süren oturum atılmaz, yeni dersin başında biter") { runBlocking {
        val saklama = BellekDepolama()
        KaliciYerelDepo(saklama).surenOturumYaz(Sayac().basla(KIM, "u1", dk(0)).surenOturum())
        val kapanis = AskidaKapanis()
        val depo = KaliciYerelDepo(saklama)
        var saat = dk(30)
        val m = model(depo, this, { saat }, kapanis, uuid = { "u2" })
        m.dersSec(FIZ); m.basla()                            // geri yükleme daha başlamadan (kayıt okunmadan)
        bekle()
        kapanis.kapi.complete(Unit)
        saat = dk(31)
        m.geriYukleme.join(); bekle()
        esit("u2", m.sayac.value.uuid)
        val eski = depo.gonderilmemisOturumlar().single()
        esit("u1", eski.uuid)
        esit(dk(30), eski.bitti)
        esit(30L * 60, eski.netSn)
        esit("u2", depo.surenOturum()?.uuid)
    } }

    // ------------------------------------------------------------------ B2
    test("B2: Durdur'un her kalıcı yazım noktasında süreç ölse de oturum kaybolmaz (apply diske hiç inmese bile)") { runBlocking {
        val disk = Disk()
        val depo = diskDeposu(disk)
        var saat = dk(0)
        val m = model(depo, this, { saat }, uuid = { "u1" })
        m.geriYukleme.join()
        m.dersSec(KIM); m.basla(); bekle()
        saat = dk(25); m.duraklat(); bekle()
        saat = dk(30); m.devam(); bekle()
        saat = dk(50)
        val ilk = disk.anliklar.size
        val bb = m.durdur()!!; bekle()
        dogru(disk.anliklar.size > ilk, "Durdur kalıcı yazım yapmalı")
        for ((i, a) in disk.anliklar.withIndex()) {
            if (i < 1) continue                              // ilk yazım Başla'nın kendisi
            dogru(!u1Kayboldu(a, dk(51)), "anlık $i: oturum kayboldu")
        }
        // Son durum: ders kuyrukta, süren kayıt yok.
        val son = diskDeposu(Disk(), disk.anliklar.last())
        esit(45L * 60, son.gonderilmemisOturumlar().single().netSn)
        esit(null, son.surenOturum())
        m.bitisiKaydet(bb).join()
    } }

    test("B2: Geri al'ın her yazım noktasında süreç ölse de çalışma kaybolmaz") { runBlocking {
        val disk = Disk()
        val depo = diskDeposu(disk)
        var saat = dk(0)
        val m = model(depo, this, { saat }, uuid = { "u1" })
        m.geriYukleme.join()
        m.dersSec(KIM); m.basla(); bekle()
        saat = dk(20)
        val bb = m.durdur()!!; bekle()
        val ilk = disk.anliklar.size
        saat = dk(20).plusSeconds(2)
        dogru(m.geriAl(bb)); bekle()
        dogru(disk.anliklar.size > ilk)
        for (a in disk.anliklar.drop(ilk)) dogru(!u1Kayboldu(a, dk(21)), "Geri al sırasında oturum kayboldu")
        val son = diskDeposu(Disk(), disk.anliklar.last())
        esit("u1", son.surenOturum()?.uuid)
        esit(emptyList<Oturum>(), son.gonderilmemisOturumlar())
    } }

    test("B2: kuyruk diske yazılamazsa Durdur süren kaydı silmez (sonraki açılışta ders geri gelir)") { runBlocking {
        val saklama = BellekDepolama()
        val bozukDosya = object : MetinDosyasi {
            var yazilabilir = true
            override fun oku(): String? = null
            override fun yaz(metin: String?) { if (!yazilabilir) throw java.io.IOException("disk dolu") }
        }
        val depo = KaliciYerelDepo(saklama, BellekMetinDosyasi(), oturumDosyasi = bozukDosya)
        var saat = dk(0)
        val m = model(depo, this, { saat }, uuid = { "u1" })
        m.geriYukleme.join()
        m.dersSec(KIM); m.basla(); bekle()
        bozukDosya.yazilabilir = false
        saat = dk(30); val bb = m.durdur()!!; bekle()
        esit("u1", KaliciYerelDepo(BellekDepolama(saklama.icerik)).surenOturum()?.uuid)
        m.bitisiKaydet(bb).join()
    } }

    test("B2: gönderildi işaretinde mola bekletmesi kuyruktan ÖNCE diske iner (apply değil)") { runBlocking {
        val disk = Disk()
        val depo = diskDeposu(disk)
        depo.oturumKaydet(Oturum("g1", 3, dk(0), dk(30), 1800, listOf(Aralik(dk(0), dk(30)))))
        val ilk = disk.anliklar.size
        depo.gonderildiIsaretle(listOf("g1"))
        val yeni = disk.anliklar.drop(ilk)
        esit(2, yeni.size)
        dogru(yeni[0]["ana"].orEmpty().containsKey(KaliciYerelDepo.MOLA_BEKLEYEN), "önce mola bekletmesi")
        dogru(yeni[0]["kuyruk"].orEmpty()["_"].orEmpty().lines().any { it.contains("g1") && it.split(',')[6] == "0" },
            "kuyruk henüz gönderilmemiş")
        dogru(yeni[1]["kuyruk"].orEmpty()["_"].orEmpty().lines().any { it.contains("g1") && it.split(',')[6] == "1" })
    } }

    // ------------------------------------------------------------------ B3
    test("B3: eski sürümün çift kodlu tek dizge kuyruğu dosyaya taşınır; anahtar ancak dosya yazılınca silinir") { runBlocking {
        val o1 = Oturum("a,1", 3, dk(0), dk(30), 1800, listOf(Aralik(dk(0), dk(30))))
        val o2 = Oturum("a2", 4, dk(40), dk(60), 1200, listOf(Aralik(dk(40), dk(60))), molaSn = 60)
        fun e(s: String) = URLEncoder.encode(s, "UTF-8")
        val eski = listOf(o1 to false, o2 to true).joinToString("\n") { e(KaliciYerelDepo.kayitliOturumKodla(it)) }
        // Dosya yazılamıyor: kuyruk okunur, eski anahtar KALIR.
        val saklama = BellekDepolama(mapOf(KaliciYerelDepo.OTURUMLAR to eski))
        val yazilamaz = object : MetinDosyasi {
            override fun oku(): String? = null
            override fun yaz(metin: String?) { throw java.io.IOException("yok") }
        }
        esit(listOf(o1), KaliciYerelDepo(saklama, oturumDosyasi = yazilamaz).gonderilmemisOturumlar())
        esit(eski, saklama.icerik[KaliciYerelDepo.OTURUMLAR])
        // Dosya yazılabiliyor: taşınır, anahtar silinir, yeni açılış dosyadan okur.
        val dosya = BellekMetinDosyasi()
        val d = KaliciYerelDepo(saklama, oturumDosyasi = dosya)
        esit(listOf(o1), d.gonderilmemisOturumlar())
        esit(null, saklama.icerik[KaliciYerelDepo.OTURUMLAR])
        dogru(dosya.icerik!!.startsWith(KaliciYerelDepo.KUYRUK_BASLIGI))
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.icerik), oturumDosyasi = BellekMetinDosyasi(dosya.icerik))
        esit(listOf(o1), d2.gonderilmemisOturumlar())
        esit(listOf(o1, o2), d2.donemOturumlari(dk(0).toLocalDate(), dk(0).toLocalDate()).first())
        // Yeni biçim tek kodlu: aynı kuyruk eskisinden kısa.
        dogru(dosya.icerik!!.length < eski.length + KaliciYerelDepo.KUYRUK_BASLIGI.length, "tek kodlama daha kısa")
    } }

    test("B3: kuyruk kurulurken okunmaz; okuma, kodlama ve yazım verilen IO bağlamında") { runBlocking {
        val havuz = Executors.newSingleThreadExecutor { r -> Thread(r, "depo-io") }
        val io = havuz.asCoroutineDispatcher()
        try {
            val izler = mutableListOf<String>()
            val dosya = object : MetinDosyasi {
                var icerik: String? = null
                override fun oku(): String? { izler += "oku@" + Thread.currentThread().name; return icerik }
                override fun yaz(metin: String?) { izler += "yaz@" + Thread.currentThread().name; icerik = metin }
            }
            val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = dosya, io = io)
            esit(emptyList<String>(), izler)                 // açılışta (Application.onCreate) dosyaya dokunulmaz
            d.oturumKaydet(Oturum("x", 3, dk(0), dk(10), 600, listOf(Aralik(dk(0), dk(10)))))
            esit(listOf("oku@depo-io", "yaz@depo-io"), izler)
            esit(1, d.gununOturumlari(dk(0).toLocalDate()).first().size)
        } finally { io.close() }
    } }

    test("B3: bozuk satır kuyruğun geri kalanını düşürmez") { runBlocking {
        val o = Oturum("ok", 3, dk(0), dk(10), 600, listOf(Aralik(dk(0), dk(10))))
        val metin = KaliciYerelDepo.KUYRUK_BASLIGI + "\n%%bozuk\n" + KaliciYerelDepo.kayitliOturumKodla(o to false) + "\n"
        esit(listOf(o), KaliciYerelDepo(BellekDepolama(), oturumDosyasi = BellekMetinDosyasi(metin)).gonderilmemisOturumlar())
    } }

    // ------------------------------------------------------------------ B7
    test("B7: 500'den çok aralıklı ders Durdur'da atılmaz; gönderimde PC sınırına sığan parçalara bölünür") {
        var s = Sayac().basla(KIM, "cok", T)
        for (i in 0 until 600) {
            s = s.duraklat(T.plusSeconds(i * 10L + 5)).devam(T.plusSeconds(i * 10L + 10))
        }
        val (_, o) = s.bitir(T.plusSeconds(6010))
        dogru(o != null, "oturum atıldı")
        esit(601, o!!.araliklar.size)
        esit("zaman", oturumHatasi(o))                       // tek istekte gidemez...
        val bolum = oturumuBol(o)!!                          // ...ama bölünür
        dogru(bolum.parcalar.all { oturumHatasi(it) == null && it.araliklar.size <= 500 })
        esit(o.netSn, bolum.parcalar.sumOf { it.netSn })
    }

    // ------------------------------------------------------------------ B12
    test("B12: 'Mola bitti · devam edelim mi?' süreç ölse de kalır") { runBlocking {
        val s = Sayac().basla(KIM, "m1", T).molaVer(dk(10)).molaSuresiDoldu()
        dogru(s.molaBitti)
        val geri = KaliciYerelDepo.surenCoz(KaliciYerelDepo.surenKodla(s.surenOturum()!!)).sayaca()
        dogru(geri.molaBitti)
        esit("devam edelim mi?", geri.gorunum(dk(30)).durumEk)
        // Devam edince bilgi düşer (kayıtta da).
        dogru(!s.devam(dk(31)).surenOturum()!!.molaBitti)
        // Eski kayıt (10. alan yok) okunur: false.
        val eski = KaliciYerelDepo.surenKodla(s.surenOturum()!!).substringBeforeLast(',')
        dogru(!KaliciYerelDepo.surenCoz(eski).molaBitti)
    } }

    test("B12: günün mola şeridi süreç ölse de geri gelir; eski günler atılır") { runBlocking {
        val saklama = BellekDepolama()
        var saat = dk(0)
        val gun = { dk(0).toLocalDate() }
        val m = model(KaliciYerelDepo(saklama, bugun = gun), this, { saat }, uuid = { "u1" })
        m.geriYukleme.join()
        m.dersSec(KIM); m.basla()
        saat = dk(20); m.molaVer()
        saat = dk(25); m.molayiBitir(); bekle()
        esit(listOf(Aralik(dk(20), dk(25))), m.molalar.value)
        val m2 = model(KaliciYerelDepo(BellekDepolama(saklama.icerik), bugun = gun), this, { saat })
        m2.geriYukleme.join()
        esit(listOf(Aralik(dk(20), dk(25))), m2.molalar.value)
        val eski = Aralik(dk(0).minusDays(3), dk(0).minusDays(3).plusMinutes(5))
        esit(listOf(Aralik(dk(20), dk(25))),
            KaliciYerelDepo.gunMolasiSakla(listOf(eski, Aralik(dk(20), dk(25))), LocalDate.from(dk(0))))
    } }

    // ------------------------------------------------------------------ B6
    test("B6: uygulama kapsamında yakalanmamış istisna süreci çökertmez, kaydedilir; kapsam sürer") { runBlocking {
        val kayit = mutableListOf<String>()
        val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined + kapsamHataIsleyici { kayit += it.message ?: "" })
        kapsam.launch { throw IllegalStateException("bozuk PC verisi") }
        var sonra = false
        kapsam.launch { sonra = true }
        esit(listOf("bozuk PC verisi"), kayit)
        dogru(kapsam.isActive && sonra, "kapsam sürmeli")
        // Kaydedici de patlasa işleyici istisna sızdırmaz.
        val k2 = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined + kapsamHataIsleyici { throw RuntimeException("x") })
        k2.launch { throw IllegalStateException("y") }
        dogru(k2.isActive)
    } }

    test("B6: eşitlemede bir uygulama adımı istisna atarsa diğer adımlar yine uygulanır, tazele başarılı döner") { runBlocking {
        val engelBilgisi = EngelBilgisi(true, null, null, emptyList(), emptyList(), "s1")
        val istemci = object : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
            override val baglanti: kotlinx.coroutines.flow.StateFlow<BaglantiDurumu> =
                kotlinx.coroutines.flow.MutableStateFlow(BaglantiDurumu.Bagli("PC", null))
            override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> = AgSonucu.Basarili(
                EsitlemeOzeti(PcDurumu("PC", T, null, BugunOzeti(0, 0, emptyList()), emptyList(), 0), engelBilgisi))
        }
        val sahte = SahteEngelDenetleyici()
        val engel = object : EngelDenetleyici by sahte {
            override fun pcSaati(pcSimdi: OffsetDateTime) { throw IllegalArgumentException("saat taşması") }
        }
        val depo = KaliciYerelDepo(BellekDepolama())
        val b = Bagimliliklar(depo, istemci, engel)
        dogru(Esitleyici(b, BellekTercihleri(true)).tazele(), "tazele başarılı olmalı")
        esit(listOf(engelBilgisi), sahte.pcCevaplari)        // sonraki adım uygulandı
    } }

    // ------------------------------------------------------------------ B9
    test("B9: bildirim izni ilk öne gelişte istenir; reddedilince en çok haftada bir, kalıcı retten sonra ayar sayfası") {
        val sorular = HashMap<String, Long>()
        var an = 1_000_000_000_000L
        fun adim(izin: Boolean = false, acik: Boolean = izin, sorulabilir: Boolean = false, sdk: Int = 33,
                 kesin: Boolean = true, saatli: Boolean = false): IzinAdimi? =
            izinAdimi(acik, izin, sorulabilir, sdk, kesin, saatli, { sorular[it] }, an)
            ?.also { sorular[it.anahtar] = an }                  // AnaEtkinlik gibi: sormadan önce yazılır
        esit(IzinAdimi.BILDIRIM_ISTE, adim())                    // hiç sorulmadı: sistem penceresi
        esit(null, adim(sorulabilir = true))                     // pencereden hemen dönüş: yeniden sorulmaz
        an += IZIN_SORU_ARASI_MS - 1
        esit(null, adim(sorulabilir = true))
        an += 1
        esit(IzinAdimi.BILDIRIM_ISTE, adim(sorulabilir = true))  // bir hafta sonra yeniden (sistem gösterebiliyor)
        esit(null, adim(sorulabilir = false))                    // kalıcı ret: hemen ardından ayar sayfası AÇILMAZ
        an += IZIN_SORU_ARASI_MS
        esit(IzinAdimi.BILDIRIM_AYARI, adim(sorulabilir = false))
        an += IZIN_SORU_ARASI_MS
        esit(IzinAdimi.BILDIRIM_AYARI, adim(izin = true, acik = false))   // izin var, bildirimler uygulamada kapalı
        esit(null, adim(izin = true))                            // hepsi açık
    }

    test("B9: kesin alarm izni yalnız Android 14+ ve saatli engel varken, haftada en çok bir kez") {
        val sorular = HashMap<String, Long>()
        val an = 2_000_000_000_000L
        fun adim(sdk: Int, kesin: Boolean, saatli: Boolean) =
            izinAdimi(true, true, false, sdk, kesin, saatli, { sorular[it] }, an)?.also { sorular[it.anahtar] = an }
        esit(null, adim(33, kesin = false, saatli = true))       // Android 13: kurulumda verili
        esit(null, adim(34, kesin = false, saatli = false))      // saatli engel yok: gerek yok
        esit(null, adim(34, kesin = true, saatli = true))
        esit(IzinAdimi.KESIN_ALARM_AYARI, adim(34, kesin = false, saatli = true))
        esit(null, adim(35, kesin = false, saatli = true))       // aynı hafta: yeniden açılmaz
        // Saat geri alındıysa (son soru gelecekte) da sorulabilir: aralık dışı.
        esit(IzinAdimi.KESIN_ALARM_AYARI,
            izinAdimi(true, true, false, 34, false, true, { an + 5_000 }, an))
    }

    // ------------------------------------------------------------------ B11
    test("B11: gün dönümü anı mantıksal günle (04:00) aynı; widget gün dönünce yeniden hesap için bunu bekler") {
        fun z(s: String) = OffsetDateTime.parse(s)
        esit(z("2026-12-22T04:00+03:00"), sonrakiGunBaslangici(z("2026-12-21T10:00+03:00")))
        esit(z("2026-12-21T04:00+03:00"), sonrakiGunBaslangici(z("2026-12-21T01:30+03:00")))   // gece: aynı takvim günü
        esit(z("2026-12-22T04:00+03:00"), sonrakiGunBaslangici(z("2026-12-21T04:00+03:00")))   // tam sınırda: sonraki
        esit(z("2026-12-22T06:00+03:00"), sonrakiGunBaslangici(z("2026-12-21T06:00+03:00"), 6))
        val an = z("2026-12-21T03:59:59+03:00")
        dogru(toplamGunu(sonrakiGunBaslangici(an)) != toplamGunu(an), "o anda mantıksal gün değişmeli")
    }

    test("B11: 00:00-04:00 arası widget'ta seri/koç ile toplam aynı (önceki) mantıksal güne bakar") {
        val gece = OffsetDateTime.parse("2026-12-22T01:00+03:00")
        val gun = toplamGunu(gece)                                         // 21 Aralık
        val pc = PcDurumu("PC", OffsetDateTime.parse("2026-12-21T23:30+03:00"), null, BugunOzeti(3600, 0, emptyList()),
            emptyList(), 0, seri = PcSeri(7, true))
        val oz = GunOzeti(toplamSn = 3600, pcSn = 3600, telefonSn = 0, hedefSn = 7200, pcVar = true)
        esit("Seri 7 gün", pencereEki(oz, pc, Evre.DURUYOR, gun) { 0 }.seriMetni)
        // Saat 04:00'ü geçince dünkü PC özeti artık bugünün değil.
        esit(null, pencereEki(oz, pc, Evre.DURUYOR, toplamGunu(gece.plusHours(4))) { 0 }.seriMetni)
    }

    // ------------------------------------------------------------------ B5
    test("B5: genel çözücü rotaları geçerli IPv4 ağları; bilinen adresler içeride, sıradan adres dışarıda") {
        dogru(GenelCozuculer.ROTALAR.all { (a, o) -> GenelCozuculer.rotaGecerliMi(a, o) }, "addRoute reddederdi")
        dogru(!GenelCozuculer.rotaGecerliMi("45.90.28.1", 24) && !GenelCozuculer.rotaGecerliMi("1.1.1.256", 32))
        for (ip in listOf("8.8.8.8", "1.1.1.1", "9.9.9.9", "94.140.14.14", "45.90.28.77", "194.242.2.4", "4.2.2.2"))
            dogru(rotada(ipBayt(ip)), "$ip tünele girmeli")
        for (ip in listOf("142.250.1.1", "192.168.1.1", "8.8.8.9", "4.2.2.8"))
            dogru(!rotada(ipBayt(ip)), "$ip girmemeli")
    }

    test("B5: tünele gelen TCP her portta RST (DoH 443, DoT 853, TCP 53), UDP 53 süzülür, UDP 443/853 düşer") {
        for (port in listOf(53, 443, 853)) {
            val t = TunelPaketi.ayir(tcpSyn("10.0.0.5", "8.8.8.8", port), 40)
            dogru(t is TunelPaketi.Rst, "TCP $port RST almalı")
            val rst = IpPaketi.tcpRst((t as TunelPaketi.Rst).syn)
            esit(0x14, rst[33].toInt() and 0xFF)                       // RST|ACK
            esit("8.8.8.8", (12 until 16).joinToString(".") { (rst[it].toInt() and 0xFF).toString() })
        }
        val dns = udp("10.0.0.5", "1.1.1.1", 53, byteArrayOf(0x12, 0x34, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1, 'a'.code.toByte(), 0, 0, 1, 0, 1))
        dogru(TunelPaketi.ayir(dns, dns.size) is TunelPaketi.Dns)
        for (port in listOf(443, 853)) {
            val u = udp("10.0.0.5", "1.1.1.1", port, ByteArray(20))
            esit(TunelPaketi.Dusur, TunelPaketi.ayir(u, u.size))
        }
    }
}

/** [ip] bir genel çözücü rotasının içinde mi (tünele girer mi). */
private fun rotada(ip: ByteArray): Boolean {
    val d = ip.fold(0L) { a, b -> (a shl 8) or (b.toLong() and 0xFF) }
    return GenelCozuculer.ROTALAR.any { (adres, onek) ->
        val r = adres.split('.').fold(0L) { a, b -> (a shl 8) or b.toLong() }
        val maske = (0xFFFFFFFFL shl (32 - onek)) and 0xFFFFFFFFL
        d and maske == r and maske
    }
}

private fun ipBayt(s: String) = s.split('.').map { it.toInt().toByte() }.toByteArray()

/** En küçük IPv4 + TCP SYN paketi (sağlama toplamları önemsiz: ayrıştırıcı denetlemez). */
private fun tcpSyn(kaynak: String, hedef: String, port: Int): ByteArray {
    val p = ByteArray(40)
    p[0] = 0x45; p[2] = 0; p[3] = 40; p[6] = 0x40; p[8] = 64; p[9] = 6
    ipBayt(kaynak).copyInto(p, 12); ipBayt(hedef).copyInto(p, 16)
    p[20] = 0x9C.toByte(); p[21] = 0x40; p[22] = (port shr 8).toByte(); p[23] = port.toByte()
    p[27] = 1; p[32] = 0x50; p[33] = 0x02
    return p
}

private fun udp(kaynak: String, hedef: String, port: Int, yuk: ByteArray): ByteArray {
    val toplam = 28 + yuk.size
    val p = ByteArray(toplam)
    p[0] = 0x45; p[2] = (toplam shr 8).toByte(); p[3] = toplam.toByte(); p[6] = 0x40; p[8] = 64; p[9] = 17
    ipBayt(kaynak).copyInto(p, 12); ipBayt(hedef).copyInto(p, 16)
    p[20] = 0x9C.toByte(); p[21] = 0x41; p[22] = (port shr 8).toByte(); p[23] = port.toByte()
    p[24] = ((8 + yuk.size) shr 8).toByte(); p[25] = (8 + yuk.size).toByte()
    yuk.copyInto(p, 28)
    return p
}
