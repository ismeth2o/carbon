package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayDefteri
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.EngelOlayiTuru
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.durumKirilmasi
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import com.opus.sayac.veri.zorlaDurdurmaOlaylari
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Bulgu 5: engel (zorla durdurma, VPN kesme, Özel DNS...) birkaç dokunuşla kalkıyor ve hiçbir yere yansımıyordu.
 * Artık engel etkinken olan kırılmalar kalıcı deftere yazılır ve eşitlemede PC'ye gider; PC'nin aldıkları düşer,
 * desteklemeyen PC'de sırada kalır.
 */

private val T = OffsetDateTime.parse("2026-12-20T14:00:00+03:00")
private fun ms(t: OffsetDateTime) = t.toInstant().toEpochMilli()

/** Olay gönderimini kaydeden istemci; [alinan] null: desteklemiyor (eski PC). */
private class OlayIstemcisi(var alinan: ((List<EngelOlayi>) -> List<String>)?) : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
    val gonderilen = mutableListOf<List<EngelOlayi>>()
    override val baglanti: kotlinx.coroutines.flow.StateFlow<com.opus.sayac.veri.BaglantiDurumu> =
        kotlinx.coroutines.flow.MutableStateFlow(com.opus.sayac.veri.BaglantiDurumu.Bagli("PC", null))
    override suspend fun simdiEsitle(): AgSonucu<com.opus.sayac.veri.EsitlemeOzeti> = AgSonucu.Basarili(
        com.opus.sayac.veri.EsitlemeOzeti(com.opus.sayac.veri.PcDurumu("PC", T, null,
            com.opus.sayac.veri.BugunOzeti(0, 0, emptyList()), emptyList(), 0), null))
    override suspend fun engelOlaylariGonder(olaylar: List<EngelOlayi>): AgSonucu<List<String>> {
        gonderilen += olaylar
        val f = alinan ?: return AgSonucu.Hata(com.opus.sayac.veri.AgHatasi.GECERSIZ, "desteklenmiyor")
        return AgSonucu.Basarili(f(olaylar))
    }
}

/** Defteri tutan engel (gerçek EngelMerkezi gibi engelOlaylari / engelOlaylariGonderildi). */
private class DefterliEngel(val defter: EngelOlayDefteri) : EngelDenetleyici by SahteEngelDenetleyici() {
    override fun engelOlaylari(): List<EngelOlayi> = defter.gonderilecek()
    override fun engelOlaylariGonderildi(kimlikler: Collection<String>) = defter.gonderildi(kimlikler)
}

fun engelOlayTestleri() {
    test("bulgu 5: defter olayları kalıcı tutar, yinelemeyi (60 sn, VPN kesildi = izin yok) tek sayar, gönderilince düşer") {
        val kv = BellekDepolama()
        var n = 0
        val d = EngelOlayDefteri(kv) { "k${n++}" }
        dogru(d.ekle(EngelOlayiTuru.VPN_KESILDI, T, EngelNedeni.TAKVIM) != null, "ilk olay yazılır")
        esit(null, d.ekle(EngelOlayiTuru.VPN_IZNI_YOK, T.plusSeconds(2), EngelNedeni.TAKVIM))     // aynı eylem
        dogru(d.ekle(EngelOlayiTuru.OZEL_DNS, T.plusSeconds(5), EngelNedeni.DERS) != null, "başka tür yazılır")
        dogru(d.ekle(EngelOlayiTuru.VPN_KESILDI, T.plusMinutes(5), null) != null, "60 sn sonra yeni olay")
        val acilis = EngelOlayDefteri(BellekDepolama(kv.icerik))
        esit(listOf("k0", "k1", "k2"), acilis.olaylar().map { it.kimlik })
        esit(EngelOlayi("k1", EngelOlayiTuru.OZEL_DNS, T.plusSeconds(5), EngelNedeni.DERS), acilis.olaylar()[1])
        d.gonderildi(listOf("k0", "k2"))
        esit(listOf("k1"), EngelOlayDefteri(BellekDepolama(kv.icerik)).olaylar().map { it.kimlik })
    }

    test("bulgu 5: defter sınırlı (en çok 100, 60 günden eski atılır), bozuk kayıt açılışı bozmaz") {
        val kv = BellekDepolama()
        var n = 0
        val d = EngelOlayDefteri(kv) { "k${n++}" }
        repeat(130) { d.ekle(EngelOlayiTuru.OZEL_DNS, T.plusMinutes(it * 2L), null) }
        esit(100, d.olaylar().size)
        esit("k30", d.olaylar().first().kimlik)
        d.ekle(EngelOlayiTuru.VPN_KESILDI, T.plusDays(61), null)
        esit(1, d.olaylar().size)                                               // 60 günden eskiler atıldı
        val bozuk = BellekDepolama(mapOf(EngelOlayDefteri.ANAHTAR to "x,y\nk9,bilinmeyen,2026-12-20T14:00+03:00,\n" +
            "k8,ozel_dns,2026-12-20T14:00+03:00,DERS"))
        esit(listOf("k8"), EngelOlayDefteri(bozuk).olaylar().map { it.kimlik })
        esit(50, EngelOlayDefteri(BellekDepolama()).let { e -> repeat(80) { e.ekle(EngelOlayiTuru.OZEL_DNS, T.plusMinutes(it * 2L), null) }; e.gonderilecek().size })
    }

    test("bulgu 5: zorla durdurma yalnız engel etkinken ve yalnız bir kez sayılır; ilk açılışta eski kapanışlar işlenir") {
        val k = listOf(SurecKapanisi(ms(T), true), SurecKapanisi(ms(T.plusMinutes(10)), false), SurecKapanisi(ms(T.plusMinutes(20)), true))
        val etkin = { m: Long -> m >= ms(T.plusMinutes(15)) }
        esit(emptyList<Long>() to ms(T.plusMinutes(20)), zorlaDurdurmaOlaylari(k, null, etkin))
        esit(listOf(ms(T.plusMinutes(20))) to ms(T.plusMinutes(20)), zorlaDurdurmaOlaylari(k, ms(T.minusMinutes(1)), etkin))
        esit(emptyList<Long>() to ms(T.plusMinutes(20)), zorlaDurdurmaOlaylari(k, ms(T.plusMinutes(20)), etkin))
        // Temiz kurulum: ilk açılışta hiç kapanış yok; sonraki İLK zorla durdurma sayılır.
        val temiz = EngelOlayDefteri(BellekDepolama())
        esit(0, temiz.zorlaDurdurmalariIsle(emptyList(), etkin) { T to null })
        esit(1, temiz.zorlaDurdurmalariIsle(k, etkin) { T to null })
        val kv = BellekDepolama(mapOf(EngelOlayDefteri.SON_ZORLA to ms(T.minusMinutes(1)).toString()))
        val d = EngelOlayDefteri(kv)
        esit(1, d.zorlaDurdurmalariIsle(k, etkin) { OffsetDateTime.ofInstant(java.time.Instant.ofEpochMilli(it), T.offset) to EngelNedeni.DERS })
        esit(0, d.zorlaDurdurmalariIsle(k, etkin) { T to null })              // aynı kapanış ikinci açılışta yok
        esit(listOf(EngelOlayiTuru.ZORLA_DURDURMA), d.olaylar().map { it.tur })
        esit(T.plusMinutes(20), d.olaylar().single().an)
    }

    test("bulgu 5: durum satırı kırık hâle GEÇİNCE olay (engel etkinken); süreç açılışında ve engel kapalıyken yok") {
        val acik = EngelDurumu.Hazir(true, null, EngelNedeni.TAKVIM)
        esit(EngelOlayiTuru.OZEL_DNS, durumKirilmasi(acik, EngelDurumu.OzelDnsAcik, etkin = true))
        esit(EngelOlayiTuru.VPN_IZNI_YOK, durumKirilmasi(acik, EngelDurumu.BaskaVpnAcik(), etkin = true))
        esit(EngelOlayiTuru.VPN_IZNI_YOK, durumKirilmasi(EngelDurumu.OzelDnsAcik, EngelDurumu.VpnIzniYok, etkin = true))
        esit(null, durumKirilmasi(EngelDurumu.OzelDnsAcik, EngelDurumu.OzelDnsAcik, etkin = true))
        esit(null, durumKirilmasi(null, EngelDurumu.OzelDnsAcik, etkin = true))
        esit(null, durumKirilmasi(acik, EngelDurumu.OzelDnsAcik, etkin = false))
        esit(null, durumKirilmasi(EngelDurumu.OzelDnsAcik, acik, etkin = true))
    }

    test("bulgu 5: eşitlemede olaylar PC'ye gider, alınanlar düşer; desteklemeyen PC'de sırada kalır") { runBlocking {
        val d = EngelOlayDefteri(BellekDepolama())
        d.ekle(EngelOlayiTuru.VPN_KESILDI, T, EngelNedeni.TAKVIM)
        d.ekle(EngelOlayiTuru.OZEL_DNS, T.plusMinutes(3), EngelNedeni.DERS)
        val es = OlayIstemcisi(null)
        val b = Bagimliliklar(SahteYerelDepo(), es, DefterliEngel(d))
        val e = Esitleyici(b, BellekTercihleri(true))
        esit(true, e.tazele())
        esit(1, es.gonderilen.size)
        esit(2, d.olaylar().size)                                               // eski PC: sırada kaldı
        es.alinan = { l -> l.take(1).map { it.kimlik } }                          // PC yalnız birini aldı
        esit(true, e.tazele())
        esit(listOf(EngelOlayiTuru.OZEL_DNS), d.olaylar().map { it.tur })
        es.alinan = { l -> l.map { it.kimlik } }
        e.tazele()
        esit(0, d.olaylar().size)
        val once = es.gonderilen.size
        e.tazele()
        esit(once, es.gonderilen.size)                                          // olay yoksa istek yok
    } }
}
