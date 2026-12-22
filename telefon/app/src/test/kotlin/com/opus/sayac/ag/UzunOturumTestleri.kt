package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.esitlemeSatiri
import com.opus.sayac.ui.ana.esitlemeUyarisi
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.pcOzetindeYok
import com.opus.sayac.ui.program.ProgramModel
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.KIRPILAN_RED_NEDENI
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.oturumuBol
import com.opus.sayac.veri.pcSinirinda
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.security.SecureRandom
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * 20 Aralık: uzun oturum ve kalıcı red artık sessizce kaybolmuyor; saat farkı gerçek nedeniyle gösteriliyor.
 *  - PC 48 sa (baş-son) / 16 sa (net) sınırını aşan oturumu "sure" diye reddediyordu; telefon bunu kalıcı red sayıp
 *    oturumu "gönderildi" işaretliyor, çalışma PC'ye hiç girmeden telefondan da siliniyordu (Cuma duraklatılıp Pazartesi
 *    bitirilen ders, açık unutulan sayaç). Şimdi oturum PC'nin kabul edeceği parçalara bölünür; kalıcı red "reddedildi"
 *    olarak telefonda kalır ve toplamlarda sayılır.
 *  - Saat farkında PC 401 + {"hata":"saat","pc_zaman"} döner; telefon "yeniden eşleştir" yerine saat farkını söyler.
 */

private val UUID_RE = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
private val CUMA = OffsetDateTime.parse("2026-12-18T20:00:00+03:00")
private const val SA = 3600L

private fun ot(uuid: String, ders: Long, bas: OffsetDateTime, bit: OffsetDateTime, araliklar: List<Aralik>, mola: Long = 0) =
    Oturum(uuid, ders, bas, bit, araliklar.sumOf { it.sureSn }, araliklar, molaSn = mola)

/** Cuma 20:00 başlar, 1 sa çalışır, duraklatılır; Pazartesi 09:00-10:00 çalışılır, 10:05'te bitirilir. */
private fun haftaSonu(uuid: String = "6f1c2d3e-4a5b-4c6d-8e7f-0123456789ab", ders: Long = 7) = ot(
    uuid, ders, CUMA, CUMA.plusDays(2).plusHours(14).plusMinutes(5),
    listOf(Aralik(CUMA, CUMA.plusHours(1)), Aralik(CUMA.plusDays(2).plusHours(13), CUMA.plusDays(2).plusHours(14))),
    mola = 600,
)

/** Gece açık unutulan sayaç: 17 saat kesintisiz. */
private fun unutulan(uuid: String = "0a1b2c3d-4e5f-4a6b-9c7d-fedcba987654") =
    ot(uuid, 7, CUMA, CUMA.plusHours(17), listOf(Aralik(CUMA, CUMA.plusHours(17))))

/**
 * PC'nin `/v2/durum` ve `/v2/oturumlar` davranışının sade taklidi (eklentiler/telefon_esitleme/servis.py +
 * core/durum_api.py dis_oturum_ekle sınırları). [saatFarki] doluyken her mühürlü isteğe 401 {"hata":"saat"} döner.
 */
private class OturumPc(val kok: ByteArray) : HttpTasiyici {
    var saatSn = CUMA.plusDays(3).toEpochSecond()
    var saatFarki: Long? = null
    val yazilan = LinkedHashMap<String, Map<String, Any?>>()
    var istekSayisi = 0
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        istekSayisi++
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duz = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        saatFarki?.let { fark ->
            val pc = z.toLong() - fark
            return HamCevap(401, mapOf("Content-Type" to "application/json; charset=utf-8"),
                "{\"hata\":\"saat\",\"pc_zaman\":$pc}".toByteArray())
        }
        val (durum, nesne) = when (yol) {
            Protokol.YOL_DURUM -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2026-12-21T12:00:00+03:00",
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()),
                "dersler" to emptyList<Any>())
            Protokol.YOL_OTURUMLAR -> {
                val alinan = mutableListOf<String>(); val red = mutableListOf<Map<String, Any?>>()
                for (o in Json.oku(String(duz, Charsets.UTF_8)).jNesne()["oturumlar"].jDizi().map { it.jNesne() }) {
                    val u = o.metin("uuid")
                    check(UUID_RE.matches(u)) { "uuid biçimi: $u" }
                    if (u in yazilan) { alinan += u; continue }
                    val bas = Protokol.isoOku(o.metin("basladi")); val bit = Protokol.isoOku(o.metin("bitti"))
                    val sure = java.time.Duration.between(bas, bit).seconds
                    val net = o.tamsayi("net_sn")
                    val neden = when {
                        o.tamsayi("ders_id") == 9L -> "ders_yok"
                        sure <= 0 || sure > 48 * SA || net > sure || net > 16 * SA -> "sure"
                        else -> null
                    }
                    if (neden != null) red += mapOf("uuid" to u, "neden" to neden)
                    else { yazilan[u] = o; alinan += u }
                }
                200 to mapOf("alinan" to alinan, "reddedilen" to red)
            }
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val cz = saatSn.toString()
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private class Kur(val pc: OturumPc, val depo: KaliciYerelDepo, val ist: WifiEsitleme)

private fun kur(): Kur {
    val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
    val pc = OturumPc(kok)
    val depo = KaliciYerelDepo(BellekDepolama()) { LocalDate.of(2026, 12, 21) }
    val ist = WifiEsitleme(BellekKasasi(EsKaydi(kok, PcAdresi("192.168.1.5", 47815), "EV-PC", null)), depo, http = pc,
        saatMs = { pc.saatSn * 1000 }, bekle = {})
    return Kur(pc, depo, ist)
}

internal fun uzunOturumTestleri() {
    // ------------------------------------------------------------ bölme (saf)
    test("uzun oturum: sınır içindeki oturum bölünmez") {
        val o = ot("u", 7, CUMA, CUMA.plusHours(3), listOf(Aralik(CUMA, CUMA.plusHours(2))))
        dogru(pcSinirinda(o))
        esit(null, oturumuBol(o))
    }
    test("uzun oturum: Cuma duraklat, Pazartesi bitir -> iki parça, gün kuralı ve mola korunur") {
        val o = haftaSonu()
        dogru(!pcSinirinda(o), "62 saatlik oturum sınır dışı olmalı")
        val b = oturumuBol(o)!!
        esit(null, b.kirpilan)
        esit(2, b.parcalar.size)
        val (p0, p1) = b.parcalar
        esit(CUMA, p0.basladi)                                 // ilk parça oturumun kendi başlangıcını korur
        esit(CUMA.plusHours(1), p0.bitti)
        esit(CUMA.plusDays(2).plusHours(13), p1.basladi)
        esit(o.bitti, p1.bitti)                                // son parça oturumun kendi bitişini korur
        esit(listOf(SA, SA), b.parcalar.map { it.netSn })
        dogru(b.parcalar.all { pcSinirinda(it) && oturumHatasi(it) == null }, "her parça PC'ye uygun olmalı")
        esit(listOf(0L, 300L), b.parcalar.map { it.molaSn })   // mola parçanın çalışma dışı süresine sığdığı kadar
        dogru(b.parcalar.all { UUID_RE.matches(it.uuid) && it.uuid != o.uuid }, "parça kimliği UUID olmalı")
        esit(2, b.parcalar.map { it.uuid }.toSet().size)
        esit(b.parcalar.map { it.uuid }, oturumuBol(o)!!.parcalar.map { it.uuid })   // deterministik (yeniden gönderim)
        esit(b.parcalar.map { it.uuid }, oturumuBol(o.copy(uuid = o.uuid.uppercase()))!!.parcalar.map { it.uuid })
    }
    test("uzun oturum: 16 saati aşan tek aralık kırpılır, fazlası 'reddedildi' kalır") {
        val o = unutulan()
        val b = oturumuBol(o)!!
        esit(1, b.parcalar.size)
        esit(16 * SA, b.parcalar[0].netSn)
        esit(listOf(Aralik(CUMA, CUMA.plusHours(16))), b.parcalar[0].araliklar)
        val k = b.kirpilan!!
        esit(KIRPILAN_RED_NEDENI, k.redNedeni)
        esit(SA, k.netSn)
        esit(listOf(Aralik(CUMA.plusHours(16), CUMA.plusHours(17))), k.araliklar)
        esit(o.netSn, b.parcalar.sumOf { it.netSn } + k.netSn)  // hiçbir saniye kaybolmaz
    }
    test("uzun oturum: 48 saat içinde net 16 saati aşan çok aralık neti bölerek gider") {
        val a = (0 until 4).map { i -> Aralik(CUMA.plusHours(6L * i), CUMA.plusHours(6L * i + 5)) }   // 4 × 5 sa
        val o = ot("u2", 7, CUMA, CUMA.plusHours(24), a)
        val b = oturumuBol(o)!!
        esit(listOf(15 * SA, 5 * SA), b.parcalar.map { it.netSn })
        esit(CUMA, b.parcalar[0].basladi); esit(o.bitti, b.parcalar[1].bitti)
        dogru(b.parcalar.all { pcSinirinda(it) && oturumHatasi(it) == null })
    }
    test("uzun oturum: 500'den çok aralık da parçalara bölünür (eskiden yerel 'zaman' reddiyle silinirdi)") {
        val a = (0 until 700).map { i -> Aralik(CUMA.plusMinutes(2L * i), CUMA.plusMinutes(2L * i + 1)) }
        val o = ot("u3", 7, CUMA, CUMA.plusMinutes(1400), a)
        esit("zaman", oturumHatasi(o))
        val b = oturumuBol(o)!!
        esit(listOf(500, 200), b.parcalar.map { it.araliklar.size })
        dogru(b.parcalar.all { oturumHatasi(it) == null })
    }
    test("uzun oturum: bozuk oturum bölünmez (yerel kural ayrıca reddeder)") {
        val o = ot("u4", 7, CUMA, CUMA.plusDays(3), listOf(Aralik(CUMA.plusDays(4), CUMA.plusDays(4).plusHours(1))))
        esit(null, oturumuBol(o))
    }

    // ------------------------------------------------------------ depo
    test("depo: oturumuParcala kaydı parçalarla değiştirir; kırpılan 'reddedildi', kayıt yeniden okununca korunur") { runBlocking {
        val saklama = BellekDepolama()
        val d = KaliciYerelDepo(saklama) { LocalDate.of(2026, 12, 21) }
        val o = unutulan()
        d.oturumKaydet(o)
        val b = oturumuBol(o)!!
        dogru(d.oturumuParcala(o.uuid, b.parcalar, b.kirpilan))
        dogru(!d.oturumuParcala(o.uuid, b.parcalar, b.kirpilan), "ikinci kez bölünmez")
        esit(b.parcalar.map { it.uuid }, d.gonderilmemisOturumlar().map { it.uuid })
        esit(listOf(b.kirpilan!!.uuid), d.reddedilenOturumlar().first().map { it.uuid })
        val yeni = KaliciYerelDepo(saklama) { LocalDate.of(2026, 12, 21) }
        esit(b.parcalar.map { it.uuid }, yeni.gonderilmemisOturumlar().map { it.uuid })
        esit(listOf("sure"), yeni.reddedilenOturumlar().first().map { it.redNedeni })
    } }
    test("depo: kalıcı red silmez; toplamda sayılır, 35 günden sonra da (400 gün) kalır") { runBlocking {
        var gun = LocalDate.of(2026, 12, 21)
        val saklama = BellekDepolama()
        val d = KaliciYerelDepo(saklama) { gun }
        val red = ot("r1", 7, CUMA, CUMA.plusHours(1), listOf(Aralik(CUMA, CUMA.plusHours(1))))
        val iyi = ot("g1", 7, CUMA, CUMA.plusHours(1), listOf(Aralik(CUMA, CUMA.plusHours(1))))
        d.oturumKaydet(red); d.oturumKaydet(iyi)
        d.gonderildiIsaretle(listOf("g1"))
        d.reddedildiIsaretle(mapOf("r1" to "ders_yok", "g1" to "eski"))      // PC'ye ulaşmış kayıt reddedilemez
        esit(emptyList<String>(), d.gonderilmemisOturumlar().map { it.uuid })
        esit(listOf("r1" to "ders_yok"), d.reddedilenOturumlar().first().map { it.uuid to it.redNedeni })
        esit(null, d.gununOturumlari(CUMA.toLocalDate()).first().first { it.uuid == "g1" }.redNedeni)
        gun = gun.plusDays(100)
        // Saklama kuralı yazımda, kuyruktaki en yeni dersten sayılarak uygulanır (tur 3, B7): 100 gün sonraki bir ders.
        val sonra = CUMA.plusDays(100)
        d.oturumKaydet(ot("y1", 7, sonra, sonra.plusHours(1), listOf(Aralik(sonra, sonra.plusHours(1)))))
        d.gonderildiIsaretle(listOf("y1"))
        esit(listOf("r1"), KaliciYerelDepo(saklama) { gun }.donemOturumlari(CUMA.toLocalDate(), CUMA.toLocalDate()).first().map { it.uuid })
    } }
    test("toplam: reddedilen oturum PC özetinde yok sayılır, telefon kendisi ekler") {
        val pc = PcDurumu("EV-PC", CUMA.plusHours(3), null, BugunOzeti(1800, 7200, emptyList()), emptyList(), 0,
            alindi = CUMA.plusHours(3))
        val red = ot("r", 7, CUMA, CUMA.plusHours(1), listOf(Aralik(CUMA, CUMA.plusHours(1)))).copy(redNedeni = "eski")
        val gitti = red.copy(uuid = "g", redNedeni = null)
        dogru(pcOzetindeYok(red, emptySet(), pc))
        dogru(!pcOzetindeYok(gitti, emptySet(), pc))
        esit(1800L + SA, gunOzeti(CUMA.toLocalDate(), pc, listOf(red, gitti), emptySet(), 0).toplamSn)
    }

    // ------------------------------------------------------------ uçtan uca (sahte PC)
    test("eşitleme: uzun oturum bölünüp gider, PC reddi ve kırpılan silinmez, yeniden gönderim tekrar yazmaz") { runBlocking {
        val k = kur()
        val uzun = haftaSonu()
        val dersYok = ot("1b2c3d4e-5f60-4718-8293-a4b5c6d7e8f9", 9, CUMA, CUMA.plusHours(1), listOf(Aralik(CUMA, CUMA.plusHours(1))))
        val unut = unutulan()
        listOf(uzun, dersYok, unut).forEach { k.depo.oturumKaydet(it) }
        val r = (k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar()) as AgSonucu.Basarili).deger
        esit(3, r.alinan.size)                                   // 2 hafta sonu parçası + unutulan sayacın 16 saati
        esit(listOf(dersYok.uuid to "ders_yok"), r.reddedilen.map { it.uuid to it.neden })
        esit(3, k.pc.yazilan.size)
        esit(300L, k.pc.yazilan.values.sumOf { (it["mola_sn"] as? Long) ?: 0L })   // mola yalnız sığan kadar
        esit(emptyList<String>(), k.depo.gonderilmemisOturumlar().map { it.uuid })
        val red = k.depo.reddedilenOturumlar().first()
        esit(setOf(dersYok.uuid to "ders_yok", oturumuBol(unut)!!.kirpilan!!.uuid to "sure"),
            red.map { it.uuid to it.redNedeni }.toSet())
        // Toplam çalışma telefonda eksiksiz: PC'ye gidenler + reddedilenler = asıl oturumlar.
        val hepsi = k.depo.donemOturumlari(CUMA.toLocalDate(), CUMA.toLocalDate().plusDays(3)).first()
        esit(uzun.netSn + dersYok.netSn + unut.netSn, hepsi.sumOf { it.netSn })
        // Parçalar kuyruktan düştüyse de aynı kimlikle yeniden gönderim PC'de tekrar yazılmaz.
        val parcalar = oturumuBol(uzun)!!.parcalar
        esit(parcalar.map { it.uuid }, (k.ist.oturumlariGonder(parcalar) as AgSonucu.Basarili).deger.alinan)
        esit(3, k.pc.yazilan.size)
        // Uyarı satırı
        esit("2 oturum bilgisayara aktarılamadı, telefonda sayılıyor", esitlemeUyarisi(null, red, CUMA.plusDays(3)))
        esit(null, esitlemeUyarisi(null, red, CUMA.plusDays(30)))
    } }
    test("eşitleme: süren oturumun kimliği taşıyan kayıt bölünmez, kuyrukta kalır") { runBlocking {
        val k = kur()
        val o = haftaSonu()
        k.depo.oturumKaydet(o)
        k.depo.surenOturumYaz(com.opus.sayac.veri.SurenOturum(com.opus.sayac.veri.SurenEvre.CALISIYOR,
            com.opus.sayac.veri.Ders(7, "Kimya", "#38bdf8"), o.uuid, o.basladi, o.araliklar, null, null))
        k.ist.oturumlariGonder(k.depo.gonderilecekOturumlar())
        esit(listOf(o.uuid), k.depo.gonderilmemisOturumlar().map { it.uuid })
        esit(0, k.pc.yazilan.size)
    } }

    // ------------------------------------------------------------ saat farkı
    test("saat farkı: 401 gövdesi çözülür; boş / bozuk / başka hata çözülmez") {
        val t = 1_800_000_000L
        esit(10_800L, SaatFarki.coz(401, "{\"hata\":\"saat\",\"pc_zaman\":${t - 10_800}}".toByteArray(), t))
        esit(-90L, SaatFarki.coz(401, "{\"hata\":\"saat\",\"pc_zaman\":${t + 90}}".toByteArray(), t))
        esit(null, SaatFarki.coz(401, ByteArray(0), t))
        esit(null, SaatFarki.coz(400, "{\"hata\":\"saat\",\"pc_zaman\":$t}".toByteArray(), t))
        esit(null, SaatFarki.coz(401, "{\"hata\":\"baska\",\"pc_zaman\":$t}".toByteArray(), t))
        esit(null, SaatFarki.coz(401, "{\"hata\":\"saat\",\"pc_zaman\":5}".toByteArray(), t))
        esit(null, SaatFarki.coz(401, "{\"hata\":\"saat\"".toByteArray(), t))
        esit(10_800L, SaatFarki.ayrintidan(SaatFarki.ONEK + 10_800))
        esit(null, SaatFarki.ayrintidan(WifiEsitleme.SIFRESIZ + 401))
    }
    test("saat farkı: metinler gerçek nedeni ve yönü söyler") {
        esit("3 saat", SaatFarki.sureYazisi(10_800)); esit("2 saat 5 dakika", SaatFarki.sureYazisi(-7_500))
        esit("1 gün 2 saat", SaatFarki.sureYazisi(93_600)); esit("1 dakika", SaatFarki.sureYazisi(61))
        dogru(SaatFarki.metin(10_800).startsWith("Telefonun saati bilgisayarınkinden 3 saat ileride."), SaatFarki.metin(10_800))
        dogru("otomatik" in SaatFarki.metin(-600) && "10 dakika geride" in SaatFarki.metin(-600))
        dogru("birkaç saniye geride" in SaatFarki.metin(-20))
        esit("Telefon saati 3 saat ileride · otomatik saati aç", SaatFarki.kisaMetin(10_800))
        val h = AgSonucu.Hata(AgHatasi.YETKISIZ, SaatFarki.ONEK + "-7200")
        esit(SaatFarki.metin(-7200), ProgramModel.hataMetni(h, true))
        dogru("yeniden eşleştir" in ProgramModel.hataMetni(AgSonucu.Hata(AgHatasi.YETKISIZ, WifiEsitleme.SIFRESIZ + 401), true))
    }
    test("saat farkı: istemci 401 saat cevabını YETKISIZ + fark olarak verir, doğrulanmış cevapta temizler") { runBlocking {
        val k = kur()
        k.pc.saatFarki = 3 * SA                                  // telefon 3 saat ileride
        val r = k.ist.durumAl()
        dogru(r is AgSonucu.Hata && r.tur == AgHatasi.YETKISIZ && r.ayrinti == SaatFarki.ONEK + 3 * SA, "$r")
        esit(3 * SA, k.ist.saatFarkiSn.value)
        val oz = gunOzeti(CUMA.toLocalDate(), null, emptyList(), emptySet(), 0)
        val satir = esitlemeSatiri(oz, BaglantiDurumu.Bagli("EV-PC", null), null,
            uyari = esitlemeUyarisi(k.ist.saatFarkiSn.value, emptyList(), CUMA))
        esit("Telefon saati 3 saat ileride · otomatik saati aç · Bugün 0 dk", satir)
        k.pc.saatFarki = null
        dogru(k.ist.durumAl() is AgSonucu.Basarili)
        esit(null, k.ist.saatFarkiSn.value)
    } }
}
