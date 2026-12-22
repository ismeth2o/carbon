package com.opus.sayac.ag

import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import java.io.File
import java.net.InetAddress
import java.util.UUID
import kotlin.system.exitProcess

/*
 * Uçtan uca: GERÇEK Python PC sunucusuna (eklentiler/telefon_esitleme, geçici veritabanı) karşı GERÇEK telefon istemcisi
 * (WifiEsitleme + SoketHttp + UdpKesif, gerçek soketler). Sürücü: araclar/esitleme_kotlin_uctan_uca.py (PC'yi kurar,
 * telefonun gösterdiği kodu PC'de onaylar, bu dosyayı derleyip [main]'i koşar). Gradle'da OPUS_E2E_ADRES verilirse
 * agTestleri() de çağırır. Ortam: OPUS_E2E_ADRES=ip:port, OPUS_E2E_KOD, OPUS_E2E_SAS_DOSYASI (PC'nin onayladığı kod),
 * OPUS_E2E_KESIF_PORTU. Dış bağımlılık yok: başarısızlıklar listesi döner.
 */
internal fun pcUctanUca(adresMetni: String, yaz: (String) -> Unit = ::println): List<String> = runBlocking {
    val hatalar = mutableListOf<String>()
    fun dogrula(kosul: Boolean, ne: String) { if (kosul) yaz("GEÇTİ   E2E: $ne") else { hatalar += ne; yaz("KALDI   E2E: $ne") } }
    val (ip, port) = adresMetni.split(':').let { it[0] to it[1].toInt() }
    val adres = PcAdresi(ip, port)
    val kod = System.getenv("OPUS_E2E_KOD") ?: return@runBlocking listOf("OPUS_E2E_KOD yok")
    val kp = System.getenv("OPUS_E2E_KESIF_PORTU")?.toInt() ?: UdpKesif.KESIF_PORTU
    // Keşif: aynı makinede yayın, belirli adrese bağlı sokete ulaşmaz; PC'ye doğrudan (tek hedef) sorulur. Aynı makine
    // olduğundan "telefonun kendi adresi" süzgeci kapatılır.
    val kesif = UdpKesif(kp, hedefler = { listOf(InetAddress.getByName(ip)) }, kendiAdresleri = { emptySet() })
    val kasa = UctanUcaKasasi()
    val depo = SahteYerelDepo()
    val ist = WifiEsitleme(kasa, depo, kesifci = kesif, onayYoklamaMs = 300, onaySuresiMs = 30_000)
    val bulunan = ist.eslestirmeIcinKesfet(kod, 1500)
    dogrula(bulunan == listOf(adres), "kodla etiketli keşif yalnız PC'yi bulur: $bulunan")

    val adimlar = ist.eslestir(adres, kod, "E2E Telefon · Ayşe").toList()
    yaz("        eşleşme adımları: $adimlar")
    val gosterilen = adimlar.filterIsInstance<EslestirmeAdimi.DogrulamaKodu>().firstOrNull()?.kod?.replace(" ", "")
    val sasDosyasi = System.getenv("OPUS_E2E_SAS_DOSYASI")?.let(::File)
    if (sasDosyasi != null) dogrula(sasDosyasi.isFile && sasDosyasi.readText().trim() == gosterilen,
        "telefonun gösterdiği kod PC'nin beklediğiyle aynı ($gosterilen)")
    dogrula(adimlar.lastOrNull() is EslestirmeAdimi.Tamam, "iki adımlı eşleşme tamamlandı")
    dogrula(kasa.kayit?.adresBagli == true, "eşleşme kaydı adres bağlı")

    val d = ist.durumAl()
    dogrula(d is AgSonucu.Basarili && d.deger.dersler.isNotEmpty(), "durum (adrese bağlı mühürlü cevap): $d")
    val durum = (d as? AgSonucu.Basarili)?.deger
    if (durum != null) {
        val bas = durum.simdi.withNano(0).minusMinutes(40)       // PC saatine göre (deneme PC'si sabit saatte olabilir)
        val o = Oturum(UUID.randomUUID().toString(), durum.dersler[0].id, bas, bas.plusMinutes(30), 20 * 60,
            listOf(Aralik(bas, bas.plusMinutes(10)), Aralik(bas.plusMinutes(15), bas.plusMinutes(25))))
        depo.oturumKaydet(o)
        val r1 = ist.oturumlariGonder(listOf(o))
        dogrula(r1 is AgSonucu.Basarili && r1.deger.alinan == listOf(o.uuid), "oturum PC'ye gitti: $r1")
        val r2 = ist.oturumlariGonder(listOf(o))
        dogrula(r2 is AgSonucu.Basarili && r2.deger.alinan == listOf(o.uuid), "yeniden gönderim idempotent: $r2")
        val d2 = (ist.durumAl() as? AgSonucu.Basarili)?.deger
        // Mantıksal gün sınırına (04:00) denk gelirse fark 0 olabilir; iki kez sayılmamalı.
        dogrula(d2 != null && d2.bugun.toplamSn - durum.bugun.toplamSn in setOf(0L, 20L * 60), "oturum bir kez sayıldı")
    }
    val s = ist.simdiEsitle()
    yaz("        şimdi eşitle: $s, bağlantı: ${ist.baglanti.value}")
    dogrula(s is AgSonucu.Basarili, "tam eşitleme (durum, engel, geçmiş, program, takvim)")
    hatalar
}

private class UctanUcaKasasi(var kayit: EsKaydi? = null) : AnahtarKasasi {
    override fun ozet() = kayit
    override fun oku() = kayit
    override fun yaz(kayit: EsKaydi) { this.kayit = kayit }
    override fun sil() { kayit = null }
}

/** araclar/esitleme_kotlin_uctan_uca.py'nin koştuğu giriş noktası: çıkış kodu 0 = hepsi geçti. */
object PcUctanUcaKosucu {
    @JvmStatic
    fun main(args: Array<String>) {
        val adres = System.getenv("OPUS_E2E_ADRES") ?: run { println("OPUS_E2E_ADRES yok"); exitProcess(2) }
        val hatalar = pcUctanUca(adres)
        println("E2E sonuç: ${if (hatalar.isEmpty()) "GEÇTİ" else "KALDI (${hatalar.size})"}")
        exitProcess(if (hatalar.isEmpty()) 0 else 1)
    }
}
