package com.opus.sayac.veri

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.io.File
import java.time.OffsetDateTime

/*
 * Depo hata yolları: okuma hatası, bozuk satır, karantina, dürtü günlüğü okunamazken yazım. Süreç ölümü, diske inmiş
 * içerikten (BellekDepolama + dosya içeriği) yeni depo kurularak benzetilir.
 */

private val T = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")

private fun otr(uuid: String, saat: Long, dk: Long = 30) =
    Oturum(uuid, 1, T.plusHours(saat), T.plusHours(saat).plusMinutes(dk), dk * 60,
        listOf(Aralik(T.plusHours(saat), T.plusHours(saat).plusMinutes(dk))))

/** [kalanHata] sayısı kadar okumada G/Ç hatası (EIO) atan, sonra içteki dosyayı okuyan dosya. */
private class OkumasiBozulan(var kalanHata: Int, val ic: BellekMetinDosyasi) : MetinDosyasi {
    var okumaSayisi = 0
    override fun oku(): String? {
        okumaSayisi++
        if (kalanHata > 0) { kalanHata--; throw java.io.IOException("EIO") }
        return ic.oku()
    }
    override fun yaz(metin: String?) = ic.yaz(metin)
}

private class YazilamayanDosya(var icerik: String? = null) : MetinDosyasi {
    override fun oku(): String? = icerik
    override fun yaz(metin: String?) { throw java.io.IOException("disk dolu") }
}

private fun <T> hataVerir(govde: suspend () -> T): Boolean =
    runCatching { runBlocking { govde() } }.isFailure

fun depoHataYoluTestleri() {
    test("kuyruk okunamazken kaydedilen oturum gönderilmemiş 3 oturumu SİLMEZ (yazım reddedilir, sonra yeniden denenir)") { runBlocking {
        val saklama = BellekDepolama()
        val disk = BellekMetinDosyasi()
        val d1 = KaliciYerelDepo(saklama, oturumDosyasi = disk) { T.toLocalDate() }
        for (i in 1..3) d1.oturumKaydet(otr("u$i", i.toLong()))
        esit(listOf("u1", "u2", "u3"), d1.gonderilmemisOturumlar().map { it.uuid })

        // Süreç yeniden açıldı; kuyruk dosyasının ilk okuması geçici G/Ç hatası veriyor.
        val bozulan = OkumasiBozulan(1, disk)
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.hepsi()), oturumDosyasi = bozulan) { T.toLocalDate() }
        dogru(hataVerir { d2.oturumKaydet(otr("u4", 5, 10)) }, "okunamayan kuyruğa yazım reddedilmeli")
        esit(listOf("u1", "u2", "u3"), KaliciYerelDepo(BellekDepolama(saklama.hepsi()), oturumDosyasi = disk) { T.toLocalDate() }
            .gonderilmemisOturumlar().map { it.uuid })
        // Hata geçti: aynı depo yeniden okur, yeni oturum eskilerin yanına eklenir.
        d2.oturumKaydet(otr("u4", 5, 10))
        val d3 = KaliciYerelDepo(BellekDepolama(saklama.hepsi()), oturumDosyasi = disk) { T.toLocalDate() }
        esit(listOf("u1", "u2", "u3", "u4"), d3.gonderilmemisOturumlar().map { it.uuid })
    } }

    test("kuyruk okunamazken okumalar boş döner ama kuyruk hazır sayılmaz: hata geçince gerçek liste gelir") { runBlocking {
        val disk = BellekMetinDosyasi(KaliciYerelDepo.kuyrukKodla(listOf(otr("a", 1) to false, otr("b", 2) to true)))
        val bozulan = OkumasiBozulan(2, disk)
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = bozulan) { T.toLocalDate() }
        esit(emptyList<Oturum>(), d.gonderilmemisOturumlar())
        esit(emptyList<Oturum>(), d.molaHesabindakiOturumlar())
        esit(listOf("a"), d.gonderilmemisOturumlar().map { it.uuid })
        esit(3, bozulan.okumaSayisi)
        // Hazır olduktan sonra dosya bir daha okunmaz.
        d.gonderilmemisOturumlar()
        esit(3, bozulan.okumaSayisi)
        esit(listOf("a", "b"), d.gununOturumlari(T.toLocalDate()).first().map { it.uuid })
    } }

    test("kuyruk okunamazken gönderildi işareti / Geri al silmesi de reddedilir, dosya değişmez") { runBlocking {
        val metin = KaliciYerelDepo.kuyrukKodla(listOf(otr("a", 1) to false))
        val disk = BellekMetinDosyasi(metin)
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = OkumasiBozulan(10, disk)) { T.toLocalDate() }
        dogru(hataVerir { d.gonderildiIsaretle(listOf("a")) })
        dogru(hataVerir { d.oturumSil("a") })
        dogru(hataVerir { d.reddedildiIsaretle(mapOf("a" to "gecersiz")) })
        esit(metin, disk.icerik)
    } }

    test("okuma hatası akışı çökertmez; dosya okunabilince akış gerçek listeyi yayar") { runBlocking {
        val disk = BellekMetinDosyasi(KaliciYerelDepo.kuyrukKodla(listOf(otr("a", 1) to false)))
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = OkumasiBozulan(1, disk)) { T.toLocalDate() }
        esit(emptyList<Oturum>(), d.gununOturumlari(T.toLocalDate()).first())
        esit(listOf("a"), d.gununOturumlari(T.toLocalDate()).first().map { it.uuid })
    } }

    test("okuma hatası günlüğe tür adıyla yazılır (içerik yazılmaz)") { runBlocking {
        val izler = mutableListOf<Pair<String, String>>()
        val eski = HataGunlugu.yazici
        HataGunlugu.yazici = { yer, tur -> synchronized(izler) { izler += yer to tur } }
        try {
            val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = OkumasiBozulan(1, BellekMetinDosyasi())) { T.toLocalDate() }
            d.gonderilmemisOturumlar()
            esit(listOf("depo.kuyruk_okuma" to "IOException"), izler.toList())
        } finally { HataGunlugu.yazici = eski }
    } }

    test("bozuk satır kuyruktan karantinaya taşınır; sonraki yazım onu kuyruktan düşer ama kaybolmaz") { runBlocking {
        val o = otr("ok", 1)
        val disk = BellekMetinDosyasi(KaliciYerelDepo.KUYRUK_BASLIGI + "\n%%bozuk\n" +
            KaliciYerelDepo.kayitliOturumKodla(o to false) + "\n")
        val karantina = BellekMetinDosyasi()
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = disk, karantinaDosyasi = karantina) { T.toLocalDate() }
        esit(listOf(o), d.gonderilmemisOturumlar())
        esit("%%bozuk", karantina.icerik)
        d.oturumKaydet(otr("yeni", 2))
        dogru("%%bozuk" !in disk.icerik!!, "karantinadaki satır kuyruğa geri yazılmaz")
        // Aynı satır yeniden karantinaya gelirse tekrarlanmaz.
        val d2 = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = BellekMetinDosyasi(KaliciYerelDepo.KUYRUK_BASLIGI +
            "\n%%bozuk\nx,y"), karantinaDosyasi = karantina) { T.toLocalDate() }
        d2.gonderilmemisOturumlar()
        esit("%%bozuk\nx,y", karantina.icerik)
    } }

    test("karantina yazılamazsa bozuk satır kuyruk dosyasında aynen kalır (silinmez)") { runBlocking {
        val disk = BellekMetinDosyasi(KaliciYerelDepo.KUYRUK_BASLIGI + "\n%%bozuk")
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = disk, karantinaDosyasi = YazilamayanDosya()) { T.toLocalDate() }
        d.oturumKaydet(otr("yeni", 2))
        val satirlar = disk.icerik!!.split('\n')
        dogru("%%bozuk" in satirlar, "bozuk satır korunmalı")
        esit(listOf("yeni"), KaliciYerelDepo.kuyrukCoz(disk.icerik!!).map { it.first.uuid })
        // Karantina sonra yazılabilirse taşınır.
        val karantina = BellekMetinDosyasi()
        KaliciYerelDepo(BellekDepolama(), oturumDosyasi = disk, karantinaDosyasi = karantina) { T.toLocalDate() }
            .gonderilmemisOturumlar()
        esit("%%bozuk", karantina.icerik)
    } }

    test("yarım kalmış (kesik) son satır karantinaya gider, önceki oturumlar okunur") { runBlocking {
        val tam = KaliciYerelDepo.kuyrukKodla(listOf(otr("a", 1) to false, otr("b", 2) to false))
        val kesik = tam.substring(0, tam.length - 25)
        val karantina = BellekMetinDosyasi()
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = BellekMetinDosyasi(kesik), karantinaDosyasi = karantina) { T.toLocalDate() }
        esit(listOf("a"), d.gonderilmemisOturumlar().map { it.uuid })
        dogru(karantina.icerik!!.startsWith("b,"), "kesik satır karantinada")
    } }

    test("UygulamaDosyasi: dosya yoksa null, dosya varken okuma hatası (izin, EIO) istisna") {
        val dizin = java.nio.file.Files.createTempDirectory("carbon-dosya").toFile()
        try {
            val yok = File(dizin, "yok.txt")
            esit(null, UygulamaDosyasi.okuVeyaYok(yok) { throw java.io.FileNotFoundException("yok") })
            val var_ = File(dizin, "var.txt").apply { writeText("x") }
            dogru(runCatching { UygulamaDosyasi.okuVeyaYok(var_) { throw java.io.FileNotFoundException("EACCES") } }.isFailure)
            dogru(runCatching { UygulamaDosyasi.okuVeyaYok(var_) { throw java.io.IOException("EIO") } }.isFailure)
            esit("x", UygulamaDosyasi.okuVeyaYok(var_) { var_.readBytes() })
        } finally { dizin.deleteRecursively() }
    }

    test("dürtü günlüğü okunamazken eski kayıtların üzerine yazılmaz; okunabilince birleştirilir") {
        var saat = 1_000_000_000_000L
        val ic = BellekMetinDosyasi()
        DurtuGunlugu(ic) { saat }.apply { ekle("youtube"); saat += 60_000; ekle("tiktok") }
        val once = ic.icerik
        val bozulan = OkumasiBozulan(2, ic)                 // kurulumdaki ve ilk yazımdaki okuma başarısız
        saat += 60_000
        val g = DurtuGunlugu(bozulan) { saat }
        g.ekle("instagram")
        esit(once, ic.icerik)                                // okunamayan günlüğün üzerine yazılmadı
        saat += 60_000
        g.ekle("youtube")                                    // artık okunuyor: eskiler + yeniler
        esit(listOf("youtube", "tiktok", "instagram", "youtube"), g.hepsi().map { it.uygulama })
        esit(4, DurtuGunlugu(ic) { saat }.hepsi().size)
    }

    test("yeni ders listesi eşzamanlı yazılır: apply kaybolsa da (süreç öldü) ders diskte") { runBlocking {
        val disk = BellekDepolama()
        val kayipli = object : AnahtarDeger {
            override fun hepsi() = disk.hepsi()
            override fun yaz(anahtar: String, deger: String?) {}           // apply: süreç ölünce kayboldu
            override fun yazHemen(anahtar: String, deger: String?) = disk.yaz(anahtar, deger)
        }
        val ders = KaliciYerelDepo(kayipli).dersEkle("Felsefe", "#35C987", 1800)
        esit(listOf(ders), KaliciYerelDepo(BellekDepolama(disk.hepsi())).dersler.first())
    } }

    test("dersi listede olmayan geçici kimlikli oturum yer tutucu dersle kurtarılır; geçici kimlik yeniden verilmez") { runBlocking {
        val sahipsiz = otr("s1", 1).copy(dersId = -3)
        val disk = BellekMetinDosyasi(KaliciYerelDepo.kuyrukKodla(listOf(sahipsiz to false, otr("pc", 2) to false)))
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = disk) { T.toLocalDate() }
        esit(listOf("s1", "pc"), d.gonderilmemisOturumlar().map { it.uuid })
        val dersler = d.dersler.first()
        esit(listOf(Ders(-3, KaliciYerelDepo.kurtarilanDersAdi(-3), KaliciYerelDepo.KURTARILAN_RENK, 0)), dersler)
        esit("Kurtarılan ders 3", dersAdiTemizle(dersler.single().ad))
        dogru(d.dersEkle("Yeni", "#35C987", 0).id < -3, "yeni ders sahipsiz kimliğin altından kimlik alır")
        // PC dersi oluşturunca oturum PC kimliğine geçer ve gönderilebilir.
        d.dersKimligiDegistir(-3, Ders(42, "Kurtarılan ders 3", "#35C987", 0))
        esit(listOf(42L, 1L), d.gonderilmemisOturumlar().map { it.dersId })
    } }

    test("süren oturumun dersi listede yoksa ders süren kayıttan adıyla geri konur") { runBlocking {
        val saklama = BellekDepolama()
        val ders = Ders(-2, "Tarih", "#123456", 600)
        val s = SurenOturum(SurenEvre.CALISIYOR, ders, "u1", T, emptyList(), T, null)
        KaliciYerelDepo(saklama).surenOturumYaz(s)
        saklama.yaz(KaliciYerelDepo.DERSLER, null)                       // liste yazımı kaybolmuş
        val d = KaliciYerelDepo(BellekDepolama(saklama.hepsi()))
        esit(listOf(ders), d.dersler.first())
        dogru(d.dersEkle("Başka", "#35C987", 0).id < -2)
    } }
}

