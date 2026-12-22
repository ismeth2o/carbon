package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.surenOturum
import com.opus.sayac.veri.AnahtarDeger
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.MetinDosyasi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.SurenEvre
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.concurrent.Executors

/*
 * Tur 3 telefon incelemesi: B6 (yazım başarısız olunca bellek/disk ayrışması), B7 (saklama sınırı ve ileri alınan
 * saat), B14 (süren kayıt ana iş parçacığında yazılıyordu). Süreç ölümü diske inmiş içerikten yeni depo kurarak benzetilir.
 */

private val T0 = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")
private val KIM = Ders(3, "Kimya", "#B48CFF", 3000)

/** [bozuk] true iken yazımda G/Ç hatası atan dosya (disk dolu). */
private class BozulanDosya : MetinDosyasi {
    @Volatile var bozuk = false
    @Volatile var icerik: String? = null
    override fun oku(): String? = icerik
    override fun yaz(metin: String?) { if (bozuk) throw java.io.IOException("disk dolu"); icerik = metin }
}

/** Eşzamanlı yazımı başarısız olabilen anahtar-değer (süren kayıt dosyası). */
private class BozulanDepolama(val ic: BellekDepolama = BellekDepolama()) : AnahtarDeger by ic {
    @Volatile var bozuk = false
    @Volatile var yazanIsParcacigi: String? = null
    override fun yazHemen(anahtar: String, deger: String?) {
        yazanIsParcacigi = Thread.currentThread().name
        if (bozuk) throw java.io.IOException("commit başarısız")
        ic.yaz(anahtar, deger)
    }
}

private fun oturum(uuid: String, bas: OffsetDateTime, dk: Long) =
    Oturum(uuid, 3, bas, bas.plusMinutes(dk), dk * 60, listOf(Aralik(bas, bas.plusMinutes(dk))))

/** Çapa deposu; [kaybet] true iken yazım diske inmeden süreç ölmüş gibi kaybolur. */
private class KaybedenCapaDeposu : com.opus.sayac.ui.CapaDeposu {
    var kayit: com.opus.sayac.ui.CapaKaydi? = null
    var kaybet = false
    override fun acilis() = 7
    override fun oku() = kayit
    override fun yaz(k: com.opus.sayac.ui.CapaKaydi) { if (!kaybet) kayit = k }
}

/** Önceki açılış anını veren ve "işlendi" çağrısını sayan engel. */
private class OncekiAcilisEngeli(var onceki: com.opus.sayac.veri.OncekiAcilis?) :
    com.opus.sayac.veri.EngelDenetleyici by SahteEngelDenetleyici() {
    var islendi = 0
    override fun oncekiAcilis() = onceki
    override fun oncekiAcilisIslendi() { islendi++; onceki = null }
}

private fun ms(t: OffsetDateTime) = t.toInstant().toEpochMilli()

/** Yeniden başlatma senaryosu: ders 10:00'da başladı, süreç 10:10'da dondu/öldü, telefon 13:10'da yeniden açıldı. */
private class Acilis(var ag: Long?, tahmini: Long?) {
    val saklama = BellekDepolama()
    val depo = KaliciYerelDepo(saklama)
    val engel = OncekiAcilisEngeli(com.opus.sayac.veri.OncekiAcilis(ms(T0.plusMinutes(10)), kapanisGoruldu = false))
    var saat: OffsetDateTime = T0.plusMinutes(195)
    val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
    val m: AnaModel
    init {
        runBlocking { depo.surenOturumYaz(Sayac().basla(KIM, "u3", T0).surenOturum()) }
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), engel)
        m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, { saat }, guvenilirAcilisMs = { ag },
            tahminiAcilisMs = { tahmini })
        runBlocking { m.geriYukleme.join() }
    }
}

/** IPv6 başlıklı bir TCP SYN ya da UDP paketi (uzantı başlıksız). */
private fun ip6Paket(protokol: Int, kaynak: String, hedef: String, kPort: Int, hPort: Int, govde: ByteArray): ByteArray {
    val k = com.opus.sayac.engel.GenelCozuculer.ipv6Coz(kaynak)!!
    val h = com.opus.sayac.engel.GenelCozuculer.ipv6Coz(hedef)!!
    val ust = if (protokol == 6) 20 else 8 + govde.size
    val p = ByteArray(40 + ust)
    p[0] = 0x60; p[4] = (ust shr 8).toByte(); p[5] = ust.toByte(); p[6] = protokol.toByte(); p[7] = 64
    System.arraycopy(k, 0, p, 8, 16); System.arraycopy(h, 0, p, 24, 16)
    p[40] = (kPort shr 8).toByte(); p[41] = kPort.toByte(); p[42] = (hPort shr 8).toByte(); p[43] = hPort.toByte()
    if (protokol == 6) {
        p[44] = 0x12; p[45] = 0x34; p[46] = 0x56; p[47] = 0x78                 // sıra numarası
        p[52] = 0x50; p[53] = 0x02                                                // SYN
    } else {
        p[44] = (ust shr 8).toByte(); p[45] = ust.toByte()
        System.arraycopy(govde, 0, p, 48, govde.size)
    }
    return p
}

fun tur3TelefonTestleri() {
    // ------------------------------------------------------------------ B9
    test("tur 3 B9: IPv6 genel çözücü rotaları geçerli; IPv6 ayrıştırıcı ve önek denetimi") {
        val G = com.opus.sayac.engel.GenelCozuculer
        dogru(G.ROTALAR6.all { (a, o) -> G.rota6GecerliMi(a, o) }, "geçersiz: " + G.ROTALAR6.filterNot { (a, o) -> G.rota6GecerliMi(a, o) })
        dogru(G.ROTALAR6.any { it.first == "2001:4860:4860::8888" } && G.ROTALAR6.any { it.first == "2606:4700:4700::1111" })
        esit(listOf(0x20, 0x01, 0x48, 0x60), G.ipv6Coz("2001:4860:4860::8888")!!.take(4).map { it.toInt() and 0xFF })
        esit(0x88, G.ipv6Coz("2001:4860:4860::8888")!![15].toInt() and 0xFF)
        esit(null, G.ipv6Coz("1::2::3")); esit(null, G.ipv6Coz("12345::")); esit(null, G.ipv6Coz("1:2:3:4:5:6:7"))
        esit(false, G.rota6GecerliMi("2a07:a8c0::1", 32))                        // önekten sonra bit var
        esit(false, G.rota6GecerliMi("2001:4860:4860::8888", 8))
        dogru(G.rota6GecerliMi("fd6f:7075:73a1::1", 128))                        // OpusVpnServisi.TUN6_ADRESI
    }

    test("tur 3 B9: IPv6 çözücüye TCP (DoH/DoT) SYN anında RST; UDP 53 süzülür, cevabın sağlaması doğru; UDP 443 düşer") {
        val ben = "fd6f:7075:73a1::1"; val goog = "2001:4860:4860::8888"
        val syn = ip6Paket(6, ben, goog, 40000, 443, ByteArray(0))
        val t = com.opus.sayac.engel.TunelPaketi.ayir(syn, syn.size)
        dogru(t is com.opus.sayac.engel.TunelPaketi.Rst, "SYN RST olmalı: $t")
        val rst = com.opus.sayac.engel.IpPaketi.tcpRst((t as com.opus.sayac.engel.TunelPaketi.Rst).syn)
        esit(60, rst.size); esit(6, (rst[0].toInt() shr 4) and 0xF)
        esit(syn.copyOfRange(24, 40).toList(), rst.copyOfRange(8, 24).toList())   // kaynak = isteğin hedefi
        esit(0x14, rst[53].toInt() and 0xFF)                                       // RST|ACK
        esit(listOf(0x12, 0x34, 0x56, 0x79), rst.copyOfRange(48, 52).map { it.toInt() and 0xFF })   // ack = sıra + 1
        dogru(com.opus.sayac.engel.IpPaketi.tcpSaglamaDogruMu(rst), "RST sağlaması")
        val soru = byteArrayOf(0x12, 0x34, 0x01, 0x00, 0, 1, 0, 0, 0, 0, 0, 0, 7) + "youtube".toByteArray() +
            byteArrayOf(3) + "com".toByteArray() + byteArrayOf(0, 0, 1, 0, 1)
        val udp = ip6Paket(17, ben, goog, 5353, 53, soru)
        val d = com.opus.sayac.engel.TunelPaketi.ayir(udp, udp.size)
        dogru(d is com.opus.sayac.engel.TunelPaketi.Dns, "UDP 53 DNS olmalı: $d")
        val p = (d as com.opus.sayac.engel.TunelPaketi.Dns).udp
        esit("youtube.com", com.opus.sayac.engel.DnsPaketi.soruAyristir(p.veri, p.yukBas, p.yukUzunluk)?.ad)
        val cevap = com.opus.sayac.engel.IpPaketi.udpCevabi(p, byteArrayOf(1, 2, 3))
        dogru(com.opus.sayac.engel.IpPaketi.udpSaglamaDogruMu(cevap), "UDP cevap sağlaması")
        esit(udp.copyOfRange(24, 40).toList(), cevap.copyOfRange(8, 24).toList())
        val doq = ip6Paket(17, ben, goog, 5353, 853, soru)
        esit(com.opus.sayac.engel.TunelPaketi.Dusur, com.opus.sayac.engel.TunelPaketi.ayir(doq, doq.size))
    }

    // ------------------------------------------------------------------ B4 / B12
    test("tur 3 B4/B12: tazeleme alarmı: mola bitişi kesin; hedef ve gün dönümü pencereli; erken olan seçilir") {
        val gun = 5 * 3_600_000L
        esit(com.opus.sayac.ui.bildirim.TazelemePlani(300_500L, kesin = true),
            com.opus.sayac.ui.bildirim.tazelemePlani(Evre.MOLA, 300, null, gun))
        esit(com.opus.sayac.ui.bildirim.TazelemePlani(gun + 1_000L, kesin = false),       // mola gün dönümünden uzun
            com.opus.sayac.ui.bildirim.tazelemePlani(Evre.MOLA, 6 * 3600, null, gun))
        esit(com.opus.sayac.ui.bildirim.TazelemePlani(600_500L, kesin = false),
            com.opus.sayac.ui.bildirim.tazelemePlani(Evre.CALISIYOR, 0, 600, gun))
        esit(com.opus.sayac.ui.bildirim.TazelemePlani(gun + 1_000L, kesin = false),       // hedef geçildi
            com.opus.sayac.ui.bildirim.tazelemePlani(Evre.CALISIYOR, 0, -5, gun))
        esit(com.opus.sayac.ui.bildirim.TazelemePlani(2_000L, kesin = false),             // gün dönümü şimdi: en az 1 sn
            com.opus.sayac.ui.bildirim.tazelemePlani(Evre.DURUYOR, 0, null, 0))
    }

    // ------------------------------------------------------------------ Ş2
    test("tur 3 Ş2: kilit açılırken gelen Bitir kilit birkaç yüz ms içinde açılırsa uygulanır; açılmazsa yok sayılır") { runBlocking {
        var okuma = 0
        esit(true, com.opus.sayac.ui.bildirim.kilitAcilirsa({ ++okuma < 4 }, sureMs = 1_000, adimMs = 1))
        esit(false, com.opus.sayac.ui.bildirim.kilitAcilirsa({ true }, sureMs = 20, adimMs = 1))
        esit(true, com.opus.sayac.ui.bildirim.kilitAcilirsa({ false }, sureMs = 0, adimMs = 1))
    } }

    // ------------------------------------------------------------------ B2
    test("tur 3 B2: güncelleme anına yakın ya da güncelleme/üretici izli 'kullanıcı' kapanışı dersi kesmez") {
        val g = 1_000_000_000L
        fun k(aciklama: String?, an: Long = g - 10 * 60_000L, guncelleme: Long? = g, istedi: Boolean = true, paket: Boolean = false) =
            com.opus.sayac.veri.kullaniciKapanisiMi(istedi, paket, aciklama, an, guncelleme)
        esit(true, k("from pid 1234"))                                       // Ayarlar > Zorla durdur
        esit(false, k("from pid 1234", an = g - 5_000L))                     // installYayin: güncellemeden 5 sn önce
        esit(false, k("from pid 1234", an = g + 10_000L))
        esit(true, k("from pid 1234", an = g + 10 * 60_000L))               // güncellemeden 10 dk sonra: kullanıcı
        esit(false, k("replace pkg"))                                        // AOSP güncelleme açıklaması
        esit(false, k("installPackageLI"))
        esit(false, k("com.miui.securitycenter clean"))                      // üretici temizleyicisi
        esit(false, k("kill background"))                                    // bellek temizleyici uygulama (öykünücüde ölçüldü)
        esit(true, k("stop com.carbon.sayac due to from pid 11547"))         // Zorla durdur'un gerçek açıklaması
        esit(false, k(null, paket = true))                                   // API 34 REASON_PACKAGE_UPDATED
        esit(false, k("from pid 1", istedi = false))                         // bellek/çökme vb.
        esit(true, k(null, guncelleme = null))                               // açıklama ve kurulum anı yok: eski kural
    }

    // ------------------------------------------------------------------ B3
    test("tur 3 B3: açılışta ağ saati yokken karar ertelenir: kayıt silinmez, sayaç sürer; ağ saati gelince doğru anda kapanır") {
        val a = Acilis(ag = null, tahmini = null)
        esit(Evre.CALISIYOR, a.m.sayac.value.evre)
        esit(0, a.engel.islendi)                                           // eskiden: hemen silinip 10 dk'da kapanıyordu
        esit(SurenEvre.CALISIYOR, runBlocking { a.depo.surenOturum() }!!.evre)
        a.ag = ms(T0.plusMinutes(190))                                     // ağ saati geldi: açılış 13:10 doğrulandı
        a.m.simdi()                                                        // ekranın saniye saati
        esit(Evre.DURAKLATILDI, a.m.sayac.value.evre)
        esit(190 * 60L, a.m.sayac.value.gecenSn(a.saat))
        esit(1, a.engel.islendi)
        esit(SurenEvre.DURAKLATILDI, runBlocking { a.depo.surenOturum() }!!.evre)
        esit(T0.plusMinutes(190), a.m.kapanisNotu.value)
        a.kapsam.cancel()
    }

    test("tur 3 B3: ağ saati hiç gelmeden Durdur: cihaz saatinden tahmin en çok 2 saat sayılır; tahmin yoksa sıkı kural") {
        val a = Acilis(ag = null, tahmini = ms(T0.plusMinutes(190)))
        val bb = a.m.durdur()!!
        esit(130 * 60L, bb.oturum!!.netSn)                                 // 10 dk + en çok 2 sa (doğrulanmamış)
        esit(1, a.engel.islendi)
        a.kapsam.cancel()
        val sik = Acilis(ag = null, tahmini = null)
        esit(10 * 60L, sik.m.durdur()!!.oturum!!.netSn)
        sik.kapsam.cancel()
    }

    test("erteleme yalnız önceki açılış var + açılış anı doğrulanamadı iken (kapanışın görülmesine bakılmaz)") {
        esit(true, com.opus.sayac.ui.ana.acilisKarariErtelenmeli(true, null))
        esit(false, com.opus.sayac.ui.ana.acilisKarariErtelenmeli(true, 5L))
        esit(false, com.opus.sayac.ui.ana.acilisKarariErtelenmeli(false, null))
        val son = ms(T0)
        esit(son + 2 * 3_600_000L, com.opus.sayac.ui.ana.yenidenBaslatmaKapanisi(son, son + 5 * 3_600_000L,
            T0.plusHours(9), com.opus.sayac.ui.ana.YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS))
    }

    // ------------------------------------------------------------------ B5
    test("tur 3 B5: aynı açılıştaki ÖNCEKİ dersin çapası sürdürülmez (güvenli saat geri çekildiyse süre şişerdi)") {
        val depo = KaybedenCapaDeposu()
        var duvar = T0
        var gecen = 1_000_000L
        val saat = com.opus.sayac.ui.MonotonSaat({ duvar }, { gecen }, depo)
        saat.capala(); saat.sabitle("A")                                  // A dersi 10:00'da başladı
        gecen += 3_600_000L
        duvar = T0.plusMinutes(30)                                         // güvenli saat PC'ye çekildi: 30 dk geride
        saat.capala()                                                      // A bitti, sayaç dururken yeniden çapalandı
        depo.kaybet = true
        saat.sabitle("B")                                                  // B'nin çapası diske inmeden süreç öldü
        val b = Sayac().basla(KIM, "B", saat.simdi())
        gecen += 600_000L
        depo.kaybet = false                                                // yeniden açılış: yazımlar yine iner
        val yeni = com.opus.sayac.ui.MonotonSaat({ duvar.plusMinutes(10) }, { gecen }, depo)
        dogru(!yeni.surdur("B"), "A'nın çapası B için kullanılmamalı")
        esit(600L, b.gecenSn(yeni.simdi()))                                // A'nın çapasıyla 40 dk görünürdü
        val ayni = com.opus.sayac.ui.MonotonSaat({ T0 }, { gecen }, depo)
        dogru(ayni.surdur("B"), "B'nin kendi (yeniden yazılan) çapası sürmeli")
    }

    // ------------------------------------------------------------------ B6
    test("tur 3 B6: kuyruk dosyası yazılamazsa oturum bellekte de kuyruğa girmez (eşitleme diske inmemişi göndermez)") { runBlocking {
        val dosya = BozulanDosya()
        val d = KaliciYerelDepo(BellekDepolama(), oturumDosyasi = dosya)
        d.oturumKaydet(oturum("a", T0, 10))
        dosya.bozuk = true
        dogru(runCatching { d.oturumKaydet(oturum("b", T0.plusHours(1), 10)) }.isFailure, "hata çağırana gitmeli")
        esit(listOf("a"), d.gonderilmemisOturumlar().map { it.uuid })
        dogru(runCatching { d.gonderildiIsaretle(listOf("a")) }.isFailure)
        esit(listOf("a"), d.gonderilmemisOturumlar().map { it.uuid })        // işaret de diske inmeden belleğe geçmez
    } }

    test("tur 3 B6: süren kayıt yazılamazsa bellekteki kayıt da eskisi kalır") { runBlocking {
        val s = BozulanDepolama()
        val d = KaliciYerelDepo(BellekDepolama(), surenDepo = s)
        val bir = Sayac().basla(KIM, "u1", T0).surenOturum()
        d.surenOturumYaz(bir)
        s.bozuk = true
        dogru(runCatching { d.surenOturumYaz(null) }.isFailure)
        esit("u1", d.surenOturum()?.uuid)
        esit(false, d.surenOturumSil("baska"))                              // koşullu silme: başka ders silinmez
        s.bozuk = false
        esit(true, d.surenOturumSil("u1"))
        esit(null, d.surenOturum())
    } }

    test("tur 3 B6: Durdur'un kuyruk yazımı başarısızsa ders bitiş anında DURAKLATILMIŞ kalır (açılışa dek süre şişmez)") {
        val dosya = BozulanDosya()
        val saklama = BellekDepolama()
        var saat = T0
        val depo = KaliciYerelDepo(saklama, oturumDosyasi = dosya)
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), kapsam, { saat }, { "u1" })
        runBlocking { m.geriYukleme.join() }
        m.dersSec(KIM); m.basla()
        saat = T0.plusMinutes(25)
        dosya.bozuk = true
        dogru(m.durdur() != null)
        kapsam.cancel()
        // Süreç öldü, 3 saat sonra açıldı.
        val depo2 = KaliciYerelDepo(BellekDepolama(saklama.hepsi()), oturumDosyasi = BellekMetinDosyasi(dosya.icerik))
        val suren = runBlocking { depo2.surenOturum() }
        esit(SurenEvre.DURAKLATILDI, suren?.evre)
        esit("u1", suren?.uuid)
        val kapsam2 = CoroutineScope(SupervisorJob() + Dispatchers.Unconfined)
        val b2 = Bagimliliklar(depo2, SahteEsitlemeIstemcisi(), SahteEngelDenetleyici())
        val m2 = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), kapsam2, { T0.plusHours(3) })
        runBlocking { m2.geriYukleme.join() }
        esit(Evre.DURAKLATILDI, m2.sayac.value.evre)
        esit(25 * 60L, m2.sayac.value.gecenSn(T0.plusHours(3)))
        esit(emptyList<String>(), runBlocking { depo2.gonderilmemisOturumlar() }.map { it.uuid })
        kapsam2.cancel()
    }

    // ------------------------------------------------------------------ B7
    test("tur 3 B7: telefon saati 1 yıl ileri alınıp kuyruk yazılsa da gönderilmiş oturumlar silinmez") { runBlocking {
        val saklama = BellekDepolama()
        var bugun = LocalDate.of(2026, 12, 20)
        val d = KaliciYerelDepo(saklama) { bugun }
        d.oturumKaydet(oturum("eski", T0.minusDays(20), 30))
        d.oturumKaydet(oturum("dun", T0.minusDays(1), 30))
        d.gonderildiIsaretle(listOf("eski", "dun"))
        bugun = bugun.plusYears(1)                                            // saat ileri alındı
        d.oturumKaydet(oturum("bekleyen", T0, 10))                            // herhangi bir kuyruk yazımı
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.icerik)) { bugun }
        esit(setOf("eski", "dun", "bekleyen"),
            d2.donemOturumlari(LocalDate.of(2026, 1, 1), LocalDate.of(2028, 1, 1)).first().map { it.uuid }.toSet())
    } }

    test("tur 3 B7: saklama günü = bugün ile kuyruktaki en yeni dersin günü arasındaki erken olan") {
        val bugun = LocalDate.of(2026, 12, 20)
        esit(bugun, KaliciYerelDepo.saklamaGunu(emptyList(), bugun))
        esit(LocalDate.of(2026, 12, 18), KaliciYerelDepo.saklamaGunu(listOf(oturum("a", T0.minusDays(2), 5) to true), bugun))
        esit(bugun, KaliciYerelDepo.saklamaGunu(listOf(oturum("a", T0.plusDays(30), 5) to true), bugun))   // saat geri: bugün
    }

    // ------------------------------------------------------------------ B14
    test("tur 3 B14: süren kayıt çağıranın iş parçacığında değil depo G/Ç bağlamında, eşzamanlı yazılır") {
        val havuz = Executors.newSingleThreadExecutor { r -> Thread(r, "carbon-io") }
        try {
            val s = BozulanDepolama()
            val d = KaliciYerelDepo(BellekDepolama(), surenDepo = s, io = havuz.asCoroutineDispatcher())
            runBlocking { d.surenOturumYaz(Sayac().basla(KIM, "u1", T0).surenOturum()) }
            esit("carbon-io", s.yazanIsParcacigi)
            dogru(s.ic.hepsi().isNotEmpty(), "döndüğünde kayıt diskte olmalı")
        } finally { havuz.shutdown() }
    }
}
