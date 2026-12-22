package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayDefteri
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.EngelOlayiTuru
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.security.SecureRandom
import java.time.OffsetDateTime

/*
 * Bulgu 5 uçtan uca (telefon tarafı): WifiEsitleme.engelOlaylariGonder `POST /v2/engel-olaylari` isteğini mühürlü ve
 * dolgulu gönderir, gövde PC sözleşmesine uyar (eklentiler/telefon_esitleme/engel_olaylari.py), cevabın `alinan`
 * listesi defterden düşecek kimliklere çevrilir; eski PC (404) ve ulaşılamama olayları sırada bırakır.
 */

private val OLAY_AN = OffsetDateTime.parse("2026-12-20T14:05:00+03:00")
private val U1 = "11111111-1111-4111-8111-111111111111"
private val U2 = "22222222-2222-4222-8222-222222222222"
private val U3 = "33333333-3333-4333-8333-333333333333"
private val BUYUK = "AAAAAAAA-1111-4111-8111-11111111111A"     // büyük harfli: PC kabul etmez

/** `/v2/engel-olaylari` ucunun sade taklidi (PC: kimlikle idempotent, `{tamam, alinan}`). */
private class OlayPc(val kok: ByteArray) : HttpTasiyici {
    var telefonSn = OLAY_AN.plusMinutes(10).toEpochSecond()
    var farkSn = 0L                                     // telefon - PC (PC cevabındaki zaman = telefonSn - farkSn)
    var ucYok = false                                   // eski PC: 404
    var kapali = false
    var cevapOverride: String? = null                   // null değilse 200 cevabı bu ham JSON
    val alinanlar = LinkedHashSet<String>()
    val govdeler = mutableListOf<Map<String, Any?>>()
    val hamBoylar = mutableListOf<Int>()
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (kapali) throw java.io.IOException("kapalı")
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val duz = KriptoV2.muhurAc(t2p, govde, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val (durum, cevap) = if (metot == "POST" && yol == Protokol.YOL_ENGEL_OLAYLARI && !ucYok) {
            hamBoylar += duz.size
            val m = Json.oku(String(duz, Charsets.UTF_8)).jNesne()
            govdeler += m
            val kimlikler = m["olaylar"].jDizi().map { it.jNesne().metin("kimlik") }
            alinanlar += kimlikler
            200 to (cevapOverride ?: Json.yaz(mapOf("tamam" to true, "alinan" to kimlikler)))
        } else {
            404 to """{"hata":"bulunamadi"}"""
        }
        val cz = (telefonSn - farkSn).toString()
        val veri = KriptoV2.muhurle(p2t, cevap.toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private fun olay(kimlik: String, tur: EngelOlayiTuru = EngelOlayiTuru.VPN_KESILDI, dk: Long = 0,
                 neden: EngelNedeni? = EngelNedeni.DERS) = EngelOlayi(kimlik, tur, OLAY_AN.plusMinutes(dk), neden)

private fun kur(pc: OlayPc, depo: SahteYerelDepo = SahteYerelDepo()) =
    WifiEsitleme(BellekKasasi(EsKaydi(pc.kok, PcAdresi("192.168.1.5", 47815), "EV-PC", null)), depo, http = pc,
        saatMs = { pc.telefonSn * 1000 }, bekle = {})

private fun yeniPc() = OlayPc(ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) })

@Suppress("UNCHECKED_CAST")
private fun Map<String, Any?>.olaylar() = this["olaylar"] as List<Map<String, Any?>>

fun engelOlayAgTestleri() {
    test("engel olayları (bulgu 5): gövde sözleşmeye uyar, en eskiden gider, alınanlar döner, gövde dolgulu") { runBlocking {
        val pc = yeniPc()
        val ist = kur(pc)
        val r = ist.engelOlaylariGonder(listOf(
            olay(U2, EngelOlayiTuru.OZEL_DNS, dk = 5, neden = null),
            olay(U1, EngelOlayiTuru.ZORLA_DURDURMA, dk = 0, neden = EngelNedeni.TAKVIM),
            olay(U3, EngelOlayiTuru.VPN_IZNI_YOK, dk = 9, neden = EngelNedeni.ELLE),
        ))
        esit(AgSonucu.Basarili(listOf(U1, U2, U3)), r)
        val g = pc.govdeler.single()
        esit(setOf("olaylar"), g.keys)
        esit(listOf(
            mapOf("kimlik" to U1, "tur" to "zorla_durdurma", "an" to "2026-12-20T14:05:00+03:00", "neden" to "takvim"),
            mapOf("kimlik" to U2, "tur" to "ozel_dns", "an" to "2026-12-20T14:10:00+03:00", "neden" to null),
            mapOf("kimlik" to U3, "tur" to "vpn_izni_yok", "an" to "2026-12-20T14:14:00+03:00", "neden" to "elle"),
        ), g.olaylar())
        esit(0, pc.hamBoylar.single() % Protokol.DOLGU_KOVA)
    } }
    test("engel olayları (bulgu 5): ölçülmüş saat farkı varsa olay anı PC saatine çevrilir") { runBlocking {
        val pc = yeniPc().apply { farkSn = 30 }           // telefon 30 sn ileride
        val ist = kur(pc)
        ist.engelOlaylariGonder(listOf(olay(U1)))         // ilk cevapta fark ölçülür (bu istekte henüz bilinmiyor)
        esit("2026-12-20T14:05:00+03:00", pc.govdeler[0].olaylar()[0]["an"])
        ist.engelOlaylariGonder(listOf(olay(U2)))
        esit("2026-12-20T14:04:30+03:00", pc.govdeler[1].olaylar()[0]["an"])
    } }
    test("engel olayları (bulgu 5): istek başına en çok 50; PC'nin bilmediğimiz kimliği yok sayılır") { runBlocking {
        val pc = yeniPc()
        val kimlikler = (0 until 60).map { String.format("00000000-0000-4000-8000-%012d", it) }
        val r = kur(pc).engelOlaylariGonder(kimlikler.mapIndexed { i, k -> olay(k, dk = i.toLong()) })
        esit(Protokol.ENGEL_OLAY_EN_COK, pc.govdeler.single().olaylar().size)
        esit(kimlikler.take(50), (r as AgSonucu.Basarili).deger)
        val pc2 = yeniPc().apply { cevapOverride = """{"tamam":true,"alinan":["$U1","$U3","$U1"]}""" }
        esit(AgSonucu.Basarili(listOf(U1)), kur(pc2).engelOlaylariGonder(listOf(olay(U1), olay(U2))))
    } }
    test("engel olayları (bulgu 5): eski PC 404 / ulaşılamama / bozuk cevap hata; olaylar sırada kalır") { runBlocking {
        val eski = yeniPc().apply { ucYok = true }
        dogru(kur(eski).engelOlaylariGonder(listOf(olay(U1))) is AgSonucu.Hata, "404")
        val kapali = yeniPc().apply { kapali = true }
        esit(AgHatasi.ULASILAMIYOR, (kur(kapali).engelOlaylariGonder(listOf(olay(U1))) as AgSonucu.Hata).tur)
        for (kotu in listOf("""{"tamam":false,"alinan":[]}""", """{"tamam":true}""", """{"tamam":true,"alinan":[1]}""", "[]")) {
            val pc = yeniPc().apply { cevapOverride = kotu }
            dogru(kur(pc).engelOlaylariGonder(listOf(olay(U1))) is AgSonucu.Hata, kotu)
        }
        // defterle uçtan uca: hata sırayı korur, başarı düşürür
        val defter = EngelOlayDefteri(BellekDepolama())
        defter.ekle(EngelOlayiTuru.VPN_KESILDI, OLAY_AN, EngelNedeni.DERS)
        defter.ekle(EngelOlayiTuru.ZORLA_DURDURMA, OLAY_AN.plusMinutes(5), null)
        val r1 = kur(eski).engelOlaylariGonder(defter.gonderilecek())
        if (r1 is AgSonucu.Basarili) defter.gonderildi(r1.deger)
        esit(2, defter.olaylar().size)
        val r2 = kur(yeniPc()).engelOlaylariGonder(defter.gonderilecek())
        if (r2 is AgSonucu.Basarili) defter.gonderildi(r2.deger)
        esit(0, defter.olaylar().size)
    } }
    test("engel olayları (bulgu 5): kimliği UUID olmayan bozuk kayıt gönderilmez ama düşürülür; boşsa istek yok") { runBlocking {
        val pc = yeniPc()
        val r = kur(pc).engelOlaylariGonder(listOf(olay("bozuk,kimlik"), olay(U1), olay(BUYUK)))
        esit(listOf(U1), pc.govdeler.single().olaylar().map { it["kimlik"] })
        esit(AgSonucu.Basarili(listOf(U1, "bozuk,kimlik", BUYUK)), r)
        val pc2 = yeniPc()
        esit(AgSonucu.Basarili(listOf("x")), kur(pc2).engelOlaylariGonder(listOf(olay("x"))))
        esit(0, pc2.govdeler.size)
        esit(AgSonucu.Basarili(emptyList<String>()), kur(pc2).engelOlaylariGonder(emptyList()))
    } }
    test("engel olayları (bulgu 5): eşitleme kapalıyken gönderilmez") { runBlocking {
        val pc = yeniPc()
        val depo = SahteYerelDepo().apply { esitlemeAcikYaz(false) }
        dogru(kur(pc, depo).engelOlaylariGonder(listOf(olay(U1))) is AgSonucu.Hata)
        esit(0, pc.govdeler.size)
    } }
}
