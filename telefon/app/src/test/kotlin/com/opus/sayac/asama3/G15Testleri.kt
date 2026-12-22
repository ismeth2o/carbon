package com.opus.sayac.asama3

import com.opus.sayac.ag.BellekKasasi
import com.opus.sayac.ag.EsKaydi
import com.opus.sayac.ag.HamCevap
import com.opus.sayac.ag.HttpTasiyici
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.KriptoV2
import com.opus.sayac.ag.PcKesifci
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.UdpKesif
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.dogru
import com.opus.sayac.engel.BaglantiKorumasi
import com.opus.sayac.engel.GorulenEnGec
import com.opus.sayac.engel.GuvenliSaat
import com.opus.sayac.engel.KalanSure
import com.opus.sayac.engel.SaatTabani
import com.opus.sayac.engel.SayacCapasi
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.ui.ana.acilisliKapanisKarari
import com.opus.sayac.ui.bildirim.tusKabul
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.runBlocking
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.security.SecureRandom
import java.time.OffsetDateTime

/*
 * Güvenlik 15 tur, telefon düzeltmeleri (F2): K09 şifresiz boş 400 site engelini söndürmez; K10 telefonun kendi
 * adresinden gelen keşif cevabı aday olmaz; K11 sayaç çapası PC/telefon saati geri alınınca geri gitmez; K12 yeniden
 * başlatma açık aralığı şişirmez; K13 boot_count ile saatli engelin kalanı silinmez; K14 kilitliyken Bitir yok sayılır.
 */

private val G15_PC = PcAdresi("192.168.1.5", 47815)
private const val DK = 60_000L
private const val SA = 60 * DK

/** Mühürlü sahte PC: /v2/durum 200; /v2/engel [engel] ile (null: mühürlü 503 site_engeli_kapali); öteki yollar 404. */
private class G15Pc(val kok: ByteArray) : HttpTasiyici {
    var saatSn = 1_800_000_000L
    /** Yalnız /v2/engel'e ham cevap (araya giren cihaz). */
    var engelHam: HamCevap? = null
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (yol == Protokol.YOL_ENGEL) engelHam?.let { return it }
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n)) ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val (durum, nesne) = when (yol) {
            Protokol.YOL_DURUM -> 200 to mapOf("pc_adi" to "EV-PC", "simdi" to "2027-01-15T10:00:00+03:00",
                "bugun" to mapOf("toplam_sn" to 0, "hedef_sn" to 7200, "dersler" to emptyList<Any>()),
                "dersler" to emptyList<Any>())
            Protokol.YOL_ENGEL -> 503 to mapOf("hata" to "site_engeli_kapali")
            else -> 404 to mapOf("hata" to "bulunamadi")
        }
        val cz = saatSn.toString()
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

private val G15_T0 = OffsetDateTime.parse("2027-01-15T14:00:00+03:00")
private val G15_DERS = Ders(3, "Kimya", "#B48CFF", 50 * 60)
private fun t(ms: Long) = G15_T0.plusNanos(ms * 1_000_000L)
private fun ms(z: OffsetDateTime) = z.toInstant().toEpochMilli()

/** Telefonun kendi özel IPv4 adresi (geri döngü dışı); yoksa null (deneme atlanır). */
private fun kendiOzelAdres(): Inet4Address? =
    UdpKesif.kendiIpv4Adresleri().mapNotNull { runCatching { InetAddress.getByName(it) as? Inet4Address }.getOrNull() }
        .firstOrNull { com.opus.sayac.ag.YerelAg.yerelMi(it.address) }

internal fun g15Testleri() {
    // ------------------------------------------------------------ K09
    test("G15 K09: /v2/engel'e şifresiz boş 400 eşitlemeyi başarısız yapar, son eşitleme yazılmaz") { runBlocking {
        val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
        val pc = G15Pc(kok)
        val kasa = BellekKasasi(EsKaydi(kok, G15_PC, "EV-PC", 1_799_999_000_000L))
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, kesifci = PcKesifci { emptyList() },
            saatMs = { pc.saatSn * 1000 }, bekle = {})
        pc.engelHam = HamCevap(400, emptyMap(), ByteArray(0))
        val s = ist.simdiEsitle()
        dogru(s is AgSonucu.Hata, "şifresiz 400 'site engeli kapalı' sayılmamalı: $s")
        esit(AgHatasi.GECERSIZ, (s as AgSonucu.Hata).tur)
        esit(1_799_999_000_000L, kasa.kayit!!.sonEsitlemeMs)
    } }
    test("G15 K09: PC'nin mühürlü 503 site_engeli_kapali cevabı eşitlemeyi bozmaz (engel yok)") { runBlocking {
        val kok = ByteArray(KriptoV2.ANAHTAR_BAYT).also { SecureRandom().nextBytes(it) }
        val pc = G15Pc(kok)
        val kasa = BellekKasasi(EsKaydi(kok, G15_PC, "EV-PC", 1_799_999_000_000L))
        val ist = WifiEsitleme(kasa, SahteYerelDepo(), http = pc, kesifci = PcKesifci { emptyList() },
            saatMs = { pc.saatSn * 1000 }, bekle = {})
        val s = ist.simdiEsitle()
        dogru(s is AgSonucu.Basarili, "mühürlü 503 başarılı kalmalı: $s")
        esit(null, (s as AgSonucu.Basarili).deger.engel)
        esit(pc.saatSn * 1000, kasa.kayit!!.sonEsitlemeMs)
    } }

    // ------------------------------------------------------------ K10
    test("G15 K10: telefonun kendi adresinden gelen keşif cevabı listeye girmez, başka IP girer") {
        val kendi = setOf("192.168.1.20", "10.111.222.1")
        val l = LinkedHashMap<String, PcAdresi>()
        dogru(!UdpKesif.cevapEkle(l, "192.168.1.20", "OPUS!v2 47999 Opus", kendi))
        dogru(!UdpKesif.cevapEkle(l, "10.111.222.1", "OPUS!v2 47999 Opus", kendi))
        dogru(UdpKesif.cevapEkle(l, "192.168.1.5", "OPUS!v2 47815 Opus", kendi))
        esit(listOf(PcAdresi("192.168.1.5", 47815)), l.values.toList())
        // Varsayılan (kendi kümesi verilmezse) eskisi gibi
        dogru(UdpKesif.cevapEkle(LinkedHashMap(), "192.168.1.20", "OPUS!v2 47999 Opus"))
    }
    test("G15 K10: kendi arayüz adresleri geri döngü içermez; gerçek UDP: kendi adresten cevap atlanır") {
        dogru(UdpKesif.kendiIpv4Adresleri().none { it.startsWith("127.") }, "geri döngü kümede olmamalı")
        val adres = kendiOzelAdres() ?: run { println("        (özel IPv4 arayüz yok: UDP denemesi atlandı)"); return@test }
        DatagramSocket(InetSocketAddress(adres, 0)).use { kotu ->
            kotu.soTimeout = 3_000
            val is1 = Thread {
                val tampon = ByteArray(64)
                repeat(2) {
                    try {
                        val p = DatagramPacket(tampon, tampon.size)
                        kotu.receive(p)
                        val c = "OPUS!v2 47999 Opus".toByteArray()
                        kotu.send(DatagramPacket(c, c.size, p.socketAddress))
                    } catch (e: Exception) {
                        return@Thread
                    }
                }
            }.also { it.isDaemon = true; it.start() }
            // Denetim: süzgeç kapalıyken (boş küme) bu ortamda cevap gerçekten alınıyor mu
            val acik = UdpKesif(kotu.localPort, hedefler = { listOf(adres) }, kendiAdresleri = { emptySet() }).kesfet(800)
            if (acik.isEmpty()) { println("        (bu ortamda yerel UDP cevabı alınamadı: atlandı)"); return@test }
            esit(listOf(PcAdresi(adres.hostAddress!!, 47999)), acik)
            // Varsayılan: telefonun kendi adresi atlanır
            esit(emptyList<PcAdresi>(), UdpKesif(kotu.localPort, hedefler = { listOf(adres) }).kesfet(800))
            is1.join(4_000)
        }
    }

    // ------------------------------------------------------------ K11
    test("G15 K11: yeniden başlatma + telefon saati 1 gün geri: sayaç çapası gerçek saatte kalır (D07-2)") {
        // Önceki açılış (7): son görülen an = gerçek 10:00; telefon kapandı, 2 dk sonra açıldı (açılış 8, 60 sn geçti),
        // saat 1 gün geri. Gerçek an 10:03.
        val gercek = ms(G15_T0)
        val sonAn = gercek - 3 * DK
        val g = 60_000L
        val duvar = gercek - 24 * SA
        val karar = GuvenliSaat.tabanSec(SaatTabani(sonAn, 9_000_000L, 7), 8, g, duvar)
        val kendi = GuvenliSaat.tabanSec(SaatTabani(sonAn, 9_000_000L, 7), 8, g, duvar, sonAn)
        val enGec = GorulenEnGec.acilista(SaatTabani(sonAn, 9_000_000L, 7), 8, g, kendi.simdiMs(g))
        esit(duvar, karar.simdiMs(g))                                         // karar saati 1 gün geride
        val capa = SayacCapasi.capaMs(karar.simdiMs(g), enGec.simdiMs(g), kendi.simdiMs(g))
        dogru(capa in gercek - 3 * DK..gercek, "çapa gerçek saatin ~3 dk içinde olmalı: ${capa - gercek}")
    }
    test("G15 K11: PC saati 24 sa geri (Z2): karar saati geri gitse de çapa gerçek saat") {
        val gercek = ms(G15_T0)
        esit(gercek, SayacCapasi.capaMs(gercek - 24 * SA, gercek, gercek))
    }
    test("G15 K11: olağan durumda çapa karar saati; biri tek başına ileride kalırsa çapa ileri kaçmaz") {
        val gercek = ms(G15_T0)
        esit(gercek, SayacCapasi.capaMs(gercek, gercek - 5_000L, gercek))   // en geç an biraz geride (açılış sonrası)
        esit(gercek, SayacCapasi.capaMs(gercek, null, null))
        // PC + telefon saati birlikte 1 gün ileri alınıp düzeltildi: en geç an ileride kaldı, kendi saat düzeldi
        esit(gercek, SayacCapasi.capaMs(gercek, gercek + 24 * SA, gercek))
        // Telefon saati ileri + yeniden başlatma (PC yok): kendi saat ileride, en geç an değil
        esit(gercek, SayacCapasi.capaMs(gercek, gercek - DK, gercek + 5 * SA))
    }

    // ------------------------------------------------------------ K12
    test("G15 K12: ders sürerken saat +5 sa + yeniden başlatma: açık aralık önceki açılışın son anında kapanır (D04-1)") {
        val s = Sayac().basla(G15_DERS, "u15", G15_T0)
        val simdi = G15_T0.plusHours(5).plusMinutes(11)                       // yeni açılışta karar saati duvardan
        val sonAn = ms(G15_T0.plusMinutes(11))                               // saat değişince / kapanışta yazıldı
        val k = acilisliKapanisKarari(s, emptyList(), emptySet(), simdi, 0L, sonAn)
        val y = k.sayac!!
        dogru(y.evre != Evre.CALISIYOR, "sayaç duraklamalı: ${y.evre}")
        dogru(y.gecenSn(simdi) <= 12 * 60, "kayıtlı süre ≤ 12 dk olmalı: ${y.gecenSn(simdi)} sn")
        esit(G15_T0.plusMinutes(11), k.durduAn)
        dogru(k.islenenler.isEmpty(), "sözde kapanış işlenen kayda yazılmaz: ${k.islenenler}")
    }
    test("G15 K12: aynı açılışta süreç ölümü (önceki açılış anı yok) davranışı değiştirmez") {
        val s = Sayac().basla(G15_DERS, "u15", G15_T0)
        val simdi = G15_T0.plusMinutes(40)
        val k = acilisliKapanisKarari(s, listOf(SurecKapanisi(ms(G15_T0.plusMinutes(5)), false)), emptySet(), simdi, 0L, null)
        esit(null, k.sayac)
        // Kullanıcı zorla durdurduysa eski kural aynen
        val z = acilisliKapanisKarari(s, listOf(SurecKapanisi(ms(G15_T0.plusMinutes(5)), true)), emptySet(), simdi, 0L, null)
        esit(G15_T0.plusMinutes(5), z.durduAn)
        esit(setOf(ms(G15_T0.plusMinutes(5))), z.islenenler)
    }
    test("G15 K12: yeniden başlatma anı açık aralıktan önceyse dokunulmaz; zorla durdurma daha erkense o geçerli") {
        val s = Sayac().basla(G15_DERS, "u15", G15_T0)
        val simdi = G15_T0.plusMinutes(40)
        esit(null, acilisliKapanisKarari(s, emptyList(), emptySet(), simdi, 0L, ms(G15_T0.minusMinutes(1))).sayac)
        val k = acilisliKapanisKarari(s, listOf(SurecKapanisi(ms(G15_T0.plusMinutes(5)) - 7_000L, true)), emptySet(),
            simdi, 7_000L, ms(G15_T0.plusMinutes(20)))
        esit(G15_T0.plusMinutes(5), k.durduAn)                               // duvar farkı çevrildi, en erken kapanış
        esit(setOf(ms(G15_T0.plusMinutes(5)) - 7_000L), k.islenenler)
        // Duraklatılmış sayaç: açık aralık yok, dokunulmaz
        esit(null, acilisliKapanisKarari(s.duraklat(G15_T0.plusMinutes(3)), emptyList(), emptySet(), simdi, 0L,
            ms(G15_T0.plusMinutes(20))).sayac)
    }

    // ------------------------------------------------------------ K13
    test("G15 K13: ADB ile boot_count değişse de saatli engelin kalıcı kalanı silinmez (D04 Deneme B)") {
        // Açılış 7, geçen 10_000_000 ms iken 90 dk kaldı; 1 dk sonra boot_count 999, saat pencere sonrasına (yeni kalan 0)
        val k0 = GuvenliSaat.kalanUzat(null, 90 * DK, 10_000_000L, 7)!!
        val g = 10_000_000L + DK
        esit(0L, k0.simdiKalan(g, 999))                                      // eski düşüm: tümü silinirdi
        val k1 = GuvenliSaat.kalanUzat(k0, 0L, g, 999)
        esit(89 * DK, k1?.kalanMs)
        esit(89 * DK, BaglantiKorumasi.kalanSikiMs(k0, g))
    }
    test("G15 K13: gerçek yeniden başlatma: kalan yeni açılışta geçen süre kadar düşer; aynı açılışta kalan kısalmaz/uzamaz") {
        val k0 = KalanSure(90 * DK, 10_000_000L, 7)
        esit(90 * DK - 40_000L, GuvenliSaat.kalanUzat(k0, 0L, 40_000L, 8)?.kalanMs)
        esit(30 * DK, GuvenliSaat.kalanUzat(k0, 0L, 10_000_000L + 60 * DK, 7)?.kalanMs)
        esit(null, GuvenliSaat.kalanUzat(k0, 0L, 10_000_000L + 91 * DK, 7))  // süre dolunca biter (kilitlenme yok)
    }

    // ------------------------------------------------------------ K14
    test("G15 K14: kilitliyken yalnız Bitir yok sayılır; kilit açıkken hepsi geçer") {
        dogru(!tusKabul(SayacTusu.DURDUR, kilitli = true))
        dogru(tusKabul(SayacTusu.DURDUR, kilitli = false))
        for (t in SayacTusu.entries.filter { it != SayacTusu.DURDUR }) dogru(tusKabul(t, kilitli = true), "$t")
    }
}
