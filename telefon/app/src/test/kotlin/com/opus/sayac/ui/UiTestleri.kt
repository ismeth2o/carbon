package com.opus.sayac.ui

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.HalkaTuru
import com.opus.sayac.ui.ana.MOLA_SN
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.ui.ana.dersBugunSn
import com.opus.sayac.ui.ana.engelKarosu
import com.opus.sayac.ui.ana.esitlemeSatiri
import com.opus.sayac.ui.ana.gorunum
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ayarlar.pcDurumMetni
import com.opus.sayac.ui.engel.CihazHali
import com.opus.sayac.ui.engel.KurulumUyarisi
import com.opus.sayac.ui.engel.engelKartMetni
import com.opus.sayac.ui.engel.engelListesi
import com.opus.sayac.ui.engel.kurulumUyarisi
import com.opus.sayac.ui.engel.telefonAlanlari
import com.opus.sayac.ui.esle.EsleEvre
import com.opus.sayac.ui.esle.EslestirmeModel
import com.opus.sayac.ui.esle.adim
import com.opus.sayac.ui.esle.adresCoz
import com.opus.sayac.ui.esle.cihazAdi
import com.opus.sayac.ui.esle.kodNormal
import com.opus.sayac.ui.esle.yanit
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelGrubu
import com.opus.sayac.veri.EngelSitesi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.SiteHedefi
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.EsitlemeOzeti
import java.time.LocalDate
import java.time.OffsetDateTime

/* ui/ paketinin durum mantığı testleri (Android'siz). TestKosucu.main'den `uiTestleri()` ile çağrılır. */

private val t0 = OffsetDateTime.parse("2026-12-06T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)
private val KIMYA = Ders(3, "Kimya", "#B48CFF", 50 * 60)

/** Çağrıları kaydeden sahte eşitleme istemcisi. */
private class KayitliEsitleme(
    ilk: BaglantiDurumu = BaglantiDurumu.Bagli("PC", null),
    val adresler: List<PcAdresi> = listOf(PcAdresi("192.168.1.20", 47815)),
    val adimlar: List<EslestirmeAdimi> = emptyList(),
    val pc: PcDurumu? = null,
    val engel: EngelBilgisi? = null,
    /** Verilirse gönderilen oturumlar sözleşmedeki gibi "gönderildi" işaretlenir. */
    val depo: YerelDepo? = null,
    val onayCevabi: Boolean = true,
) : EsitlemeIstemcisi {
    var onaylandi = 0
    var iptalEdildi = 0
    val durumBayragi = MutableStateFlow(ilk)
    override val baglanti: StateFlow<BaglantiDurumu> = durumBayragi
    val gonderilen = mutableListOf<List<Oturum>>()
    var kaldirildi = 0
    var eslestirKodu: String? = null
    override suspend fun kesfet(zamanAsimiMs: Long) = adresler
    override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> {
        eslestirKodu = kod
        return flowOf(*adimlar.toTypedArray())
    }
    override suspend fun eslesmeyiOnayla(): Boolean { onaylandi++; return onayCevabi }
    override suspend fun eslesmeyiIptal() { iptalEdildi++ }
    override suspend fun eslesmeyiKaldir() { kaldirildi++ }
    override suspend fun durumAl(): AgSonucu<PcDurumu> = pc?.let { AgSonucu.Basarili(it) } ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun engelAl(): AgSonucu<EngelBilgisi> = engel?.let { AgSonucu.Basarili(it) } ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
    override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> {
        gonderilen += oturumlar
        depo?.gonderildiIsaretle(oturumlar.map { it.uuid })
        return AgSonucu.Basarili(OturumGonderimSonucu(oturumlar.map { it.uuid }, emptyList()))
    }
    override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> = AgSonucu.Basarili(Unit)
    override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> =
        pc?.let { AgSonucu.Basarili(EsitlemeOzeti(it, engel)) } ?: AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
}

private fun pcDurumu(gun: OffsetDateTime, toplamSn: Long) = PcDurumu(
    "PC", gun, null, BugunOzeti(toplamSn, 190 * 60, listOf(DersGunluk(3, "Kimya", "#B48CFF", 20 * 60, 55 * 60))),
    listOf(Ders(3, "Kimya", "#B48CFF")), 0,
)

private fun oturum(uuid: String, basla: OffsetDateTime, dk: Long, dersId: Long = 3) =
    Oturum(uuid, dersId, basla, basla.plusMinutes(dk), dk * 60, listOf(Aralik(basla, basla.plusMinutes(dk))))

fun uiTestleri() {
    // --- Sayaç durum makinesi
    test("ui sayaç: başlat-duraklat-devam-mola-bitir aralıkları") {
        var s = Sayac(ders = KIMYA).basla(KIMYA, "u1", sn(0))
        s = s.duraklat(sn(600)).devam(sn(660)).molaVer(sn(900)).molayiBitir(sn(1200))
        esit(Evre.CALISIYOR, s.evre)
        esit(840L + 60, s.gecenSn(sn(1260)))
        val (yeni, o) = s.bitir(sn(1500))
        esit(Evre.DURUYOR, yeni.evre)
        esit(KIMYA, yeni.ders)
        dogru(o != null, "oturum oluşmalı")
        esit(listOf(Aralik(sn(0), sn(600)), Aralik(sn(660), sn(900)), Aralik(sn(1200), sn(1500))), o!!.araliklar)
        esit(600L + 240 + 300, o.netSn)
        esit(null, oturumHatasi(o))
        esit(sn(0), o.basladi); esit(sn(1500), o.bitti)
    }
    test("ui sayaç: hiç çalışılmadan bitirilen oturum kaydedilmez") {
        val (_, o) = Sayac(ders = KIMYA).basla(KIMYA, "u", sn(0)).bitir(sn(0))
        esit(null, o)
    }
    test("ui sayaç: geçersiz geçişler durumu değiştirmez") {
        val d = Sayac(ders = KIMYA)
        esit(d, d.duraklat(sn(1))); esit(d, d.molaVer(sn(1))); esit(d, d.molayiBitir(sn(1)))
        val c = d.basla(KIMYA, "u", sn(0))
        esit(c, c.basla(KIMYA, "v", sn(5)))
        esit(c, c.devam(sn(5)))
    }
    test("ui sayaç görünümü: duruyor / sürüyor / duraklatıldı / hedef aşıldı") {
        esit(listOf(SayacTusu.BASLAT), Sayac(ders = KIMYA).gorunum(sn(0)).tuslar)
        val c = Sayac().basla(KIMYA, "u", sn(0))
        val g = c.gorunum(sn(1475))
        esit("24:35", g.sure); esit("/ 50 dk", g.sureAlt); esit("çalışılıyor", g.durumEk)
        esit(listOf(SayacTusu.DURAKLAT, SayacTusu.MOLA, SayacTusu.DURDUR), g.tuslar)
        dogru(kotlin.math.abs(g.oran - 1475f / 3000f) < 1e-4f)
        val dur = c.duraklat(sn(100)).gorunum(sn(500))
        esit(HalkaTuru.DONUK, dur.halka); esit("01:40", dur.sure); esit(SayacTusu.DEVAM, dur.tuslar.first())
        val asim = c.gorunum(sn(3600))
        esit("hedef aşıldı", asim.durumEk); esit(1f, asim.oran); dogru(asim.asimOrani > 0.19f && asim.asimOrani < 0.21f)
    }
    test("ui sayaç görünümü: molada geri sayım") {
        val m = Sayac().basla(KIMYA, "u", sn(0)).molaVer(sn(60))
        val g = m.gorunum(sn(60 + 48))
        esit("04:12", g.sure); esit("Molada", g.durumAd); esit("sonra Kimya", g.durumEk)
        esit(listOf(SayacTusu.MOLAYI_BITIR, SayacTusu.DURDUR), g.tuslar)
        esit(0L, m.molaKalanSn(sn(60 + MOLA_SN + 30)))
    }
    test("ui sayaç: hedefi olmayan ders 50 dk sayılır") {
        esit(50L * 60, Sayac().basla(Ders(9, "Türkçe", "#000000", 0), "u", sn(0)).hedefSn())
    }

    // --- Biçimler
    test("ui biçim: süre ve saat metinleri") {
        esit("2 sa 05 dk", sureMetni(7500)); esit("45 dk", sureMetni(2700)); esit("0 dk", sureMetni(-5))
        esit("24:35", sayacMetni(1475)); esit("1:02:05", sayacMetni(3725))
        esit("18:30'a kadar", kadarMetni(OffsetDateTime.parse("2026-12-06T18:30:00+03:00")))
        esit("14:20'ye kadar", kadarMetni(OffsetDateTime.parse("2026-12-06T14:20:00+03:00")))
        esit("21:23'te", saatteMetni(OffsetDateTime.parse("2026-12-06T21:23:00+03:00")))
        esit("14:20'de", saatteMetni(OffsetDateTime.parse("2026-12-06T14:20:00+03:00")))
        esit("18:40'ta", saatteMetni(OffsetDateTime.parse("2026-12-06T18:40:00+03:00")))
        esit("09:00'da", saatteMetni(OffsetDateTime.parse("2026-12-06T09:00:00+03:00")))
    }

    test("ui biçim: kadarMetni yönelme eki örnekleri (ünlü uyumu + kaynaştırma y)") {
        fun k(s: String) = kadarMetni(OffsetDateTime.parse("2026-12-06T$s:00+03:00"))
        for ((saat, ek) in listOf("14:20" to "ye", "14:30" to "a", "14:00" to "e", "09:05" to "e", "10:40" to "a",
            "12:50" to "ye", "13:00" to "e", "16:00" to "ya", "00:00" to "a", "10:00" to "a", "20:00" to "ye",
            "22:00" to "ye", "07:00" to "ye", "08:09" to "a", "11:16" to "ya", "23:59" to "a", "18:01" to "e")) {
            esit("$saat'$ek kadar", k(saat))
        }
    }
    test("ui biçim: kadarMetni tüm saat/dakika değerleri (1440)") {
        // Bağımsız tablo: okunuşun son sözcüğü -> yönelme eki. 0 sıfır, 1 bir, 2 iki, 3 üç, 4 dört, 5 beş, 6 altı,
        // 7 yedi, 8 sekiz, 9 dokuz; 10 on, 20 yirmi, 30 otuz, 40 kırk, 50 elli.
        val birlerEki = listOf("a", "e", "ye", "e", "e", "e", "ya", "ye", "e", "a")
        val onlarEki = listOf("a", "a", "ye", "a", "a", "ye")
        fun ek(n: Int) = if (n % 10 != 0) birlerEki[n % 10] else onlarEki[n / 10]
        for (h in 0..23) for (m in 0..59) {
            val z = OffsetDateTime.of(2026, 12, 6, h, m, 0, 0, java.time.ZoneOffset.ofHours(3))
            val beklenen = "%02d:%02d'%s kadar".format(h, m, ek(if (m == 0) h else m))
            esit(beklenen, kadarMetni(z))
        }
    }

    // --- Gün özeti: çift sayım yok
    test("ui gün özeti: PC toplamı + gönderilmemiş telefon + süren") {
        val bugun = t0.toLocalDate()
        val gitti = oturum("a", t0.minusHours(3), 20)
        val gitmedi = oturum("b", t0.minusHours(1), 10)
        val oz = gunOzeti(bugun, pcDurumu(t0, 80 * 60), listOf(gitti, gitmedi), setOf("b"), 5 * 60)
        esit(95L * 60, oz.toplamSn); esit(35L * 60, oz.telefonSn); esit(60L * 60, oz.pcSn); esit(190L * 60, oz.hedefSn)
        esit("Bugün 1 sa 35 dk · PC 1 sa 00 dk + telefon 35 dk", esitlemeSatiri(oz, BaglantiDurumu.Bagli("PC", null), null))
        esit("Bugün 1 sa 35 dk", esitlemeSatiri(oz, BaglantiDurumu.Bagli("PC", null), null, kisa = true))
        esit("Bugün 1 sa 35 dk · son eşitleme 14:20",
            esitlemeSatiri(oz, BaglantiDurumu.Ulasilamiyor("PC", null), OffsetDateTime.parse("2026-12-06T14:20:00+03:00")))
        // Kimya: PC 20 dk (a dahil) + gönderilmemiş b 10 dk
        esit(30L * 60, dersBugunSn(3, bugun, pcDurumu(t0, 80 * 60), listOf(gitti, gitmedi), setOf("b")))
    }
    test("ui gün özeti: dünkü PC önbelleği sayılmaz") {
        val oz = gunOzeti(t0.toLocalDate(), pcDurumu(t0.minusDays(1), 500 * 60), listOf(oturum("a", t0, 10)), setOf("a"), 0)
        esit(10L * 60, oz.toplamSn); esit(0L, oz.hedefSn); esit(false, oz.pcVar)
    }
    test("ui engel karosu metinleri") {
        esit("Açık" to "18:30'a kadar", engelKarosu(EngelDurumu.Hazir(true, OffsetDateTime.parse("2026-12-06T18:30:00+03:00"))))
        esit("Kapalı" to "VPN izni gerekli", engelKarosu(EngelDurumu.VpnIzniYok))
    }

    // --- Engel listesi (salt okunur)
    test("ui engel listesi: gruplar, karışık hal, kendi siteler, duraklatılmış site") {
        val bilgi = EngelBilgisi(
            true, null, null,
            listOf(EngelSitesi("Instagram", listOf("instagram.com"), "sosyal"), EngelSitesi("TikTok", listOf("TikTok.com"), "sosyal"),
                EngelSitesi("Ekşi", listOf("eksisozluk.com"), null)),
            listOf(EngelGrubu("sosyal", "Sosyal medya"), EngelGrubu("haber", "Haber")), "1",
        )
        val hedef = listOf(SiteHedefi("tiktok.com", "sosyal", true, false), SiteHedefi("eksisozluk.com", null, false, false))
        val l = engelListesi(bilgi, hedef)
        esit(listOf("Sosyal medya", "Haber"), l.gruplar.map { it.ad })
        val sosyal = l.gruplar[0]
        esit(true, sosyal.secili); esit(CihazHali.ACIK, sosyal.telefon); esit(CihazHali.KISMI, sosyal.bilgisayar)
        esit(false, l.gruplar[1].secili); esit(CihazHali.KAPALI, l.gruplar[1].telefon)
        esit(listOf("eksisozluk.com"), l.kendi.map { it.alan }); esit(true, l.kendi[0].duraklatildi)
        esit(setOf("instagram.com", "tiktok.com"), telefonAlanlari(bilgi, hedef))
        esit(0, engelListesi(null, hedef).gruplar.size)
    }
    test("ui engel kartı ve kurulum uyarısı önceliği") {
        esit("Engel açık" to "18:42 kaldı · 21:23'te kapanır",
            engelKartMetni(EngelDurumu.Hazir(true, OffsetDateTime.parse("2026-12-06T21:23:00+03:00")),
                OffsetDateTime.parse("2026-12-06T21:04:18+03:00")))
        esit("Engel açık" to "Sen kapatana kadar", engelKartMetni(EngelDurumu.Hazir(true, null), t0))
        esit("Engel açık" to "Ders bitene kadar", engelKartMetni(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), t0))
        esit("Açık" to "Ders bitene kadar", engelKarosu(EngelDurumu.Hazir(true, null, EngelNedeni.DERS)))
        esit("Engel kapalı" to "Süre seç, sonra aç", engelKartMetni(EngelDurumu.VpnIzniYok, t0))
        esit(KurulumUyarisi.VPN_IZNI, kurulumUyarisi(EngelDurumu.VpnIzniYok))
        esit(KurulumUyarisi.OZEL_DNS, kurulumUyarisi(EngelDurumu.OzelDnsAcik))
        esit(null, kurulumUyarisi(EngelDurumu.Hazir(false, null)))
    }

    // --- Eşleştirme
    test("ui eşleştirme: kod normalleştirme") {
        esit("ABCDEFGHJKLMNPQRSTUV", kodNormal("abcd-efgh jklm-npqr-stuv"))
        esit(null, kodNormal("ABCD-EFGH-JKLM-NPQR-STU"))      // 19
        esit(null, kodNormal("ABCD-EFGH-JKLM-NPQR-STU0"))     // 0 alfabede yok
    }
    test("ui eşleştirme: adres çözümleme") {
        esit(PcAdresi("192.168.1.5", 47815), adresCoz(" 192.168.1.5 "))
        esit(PcAdresi("10.0.0.2", 47816), adresCoz("10.0.0.2:47816"))
        esit(null, adresCoz("192.168.1")); esit(null, adresCoz("192.168.1.300")); esit(null, adresCoz("1.2.3.4:0"))
        esit(null, adresCoz("a.b.c.d"))
    }
    test("ui eşleştirme: PC onayı (anahtar yazıldı) kullanıcı yanıtlamadan da doğrudan Tamam (bulgu 2)") {
        var e: EsleEvre = EsleEvre.Gonderiliyor
        e = e.adim(EslestirmeAdimi.DogrulamaKodu("123 456")).adim(EslestirmeAdimi.OnayBekleniyor)
        esit(EsleEvre.Karsilastir("123 456"), e)
        esit(EsleEvre.Vazgecildi, e.yanit(false))
        e = e.adim(EslestirmeAdimi.Tamam("PC"))
        esit(EsleEvre.Tamam("PC"), e)
        esit(EsleEvre.Tamam("PC"), e.yanit(false))                // tamamlanmış eşleşmede Vazgeç bir şey değiştirmez
    }
    test("ui eşleştirme: 'Aynı' sonra PC onayı; doğrulama kodu görülmeden Tamam kabul edilmez") {
        val e = EsleEvre.Karsilastir("111 222").yanit(true)
        esit(EsleEvre.Karsilastir("111 222", telefonOnayi = true), e)
        esit(EsleEvre.Tamam("PC"), e.adim(EslestirmeAdimi.Tamam("PC")))
        esit(EsleEvre.Hata(EslestirmeHatasi.IMZA_GECERSIZ), EsleEvre.Gonderiliyor.adim(EslestirmeAdimi.Tamam("PC")))
        esit(EsleEvre.Hata(EslestirmeHatasi.REDDEDILDI), e.adim(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.REDDEDILDI)))
        esit(EsleEvre.Vazgecildi, EsleEvre.Vazgecildi.adim(EslestirmeAdimi.Tamam("PC")))
    }
    test("ui eşleştirme modeli: tek PC bulunur, kod gönderilir, PC onayıyla (Tamam beklenmeden) tamamlanır") {
        val es = KayitliEsitleme(adimlar = listOf(EslestirmeAdimi.Gonderiliyor, EslestirmeAdimi.DogrulamaKodu("482 913"),
            EslestirmeAdimi.OnayBekleniyor, EslestirmeAdimi.Tamam("masaüstü-ADA")))
        val m = EslestirmeModel(es, CoroutineScope(Dispatchers.Unconfined), "Telefon")
        esit(false, m.kodGir("KISA"))
        esit(true, m.kodGir("abcd-efgh-jklm-npqr-stuv"))
        esit("ABCDEFGHJKLMNPQRSTUV", es.eslestirKodu)
        esit(EsleEvre.Tamam("masaüstü-ADA"), m.evre.value)
        m.yanit(true)                                              // sonlanmış evrede yanıt yok sayılır
        esit(EsleEvre.Tamam("masaüstü-ADA"), m.evre.value)
        esit(0, es.onaylandi); esit(0, es.kaldirildi); esit(0, es.iptalEdildi)
    }
    test("ui eşleştirme modeli (M1): onay alınamazsa / ağ katmanı yazamazsa eşleşti gösterilmez; geri/çıkış iptal eder") {
        // Telefon "Tamam" der ama ağ katmanında süren eşleşme yok (vazgeçilmiş): hata
        val bekleyen = { t: KayitliEsitleme -> object : EsitlemeIstemcisi by t {
            override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> =
                kotlinx.coroutines.flow.flow {
                    emit(EslestirmeAdimi.DogrulamaKodu("482 913"))
                    kotlinx.coroutines.awaitCancellation()
                }
        } }
        val es = KayitliEsitleme(onayCevabi = false)
        val m = EslestirmeModel(bekleyen(es), CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit(EsleEvre.Karsilastir("482 913"), m.evre.value)
        m.yanit(true)
        esit(EsleEvre.Hata(EslestirmeHatasi.IPTAL), m.evre.value)
        // Ağ katmanı anahtarı yazamadı: akış Basarisiz yayar, Tamam gösterilmez
        val m1 = EslestirmeModel(KayitliEsitleme(adimlar = listOf(EslestirmeAdimi.DogrulamaKodu("482 913"),
            EslestirmeAdimi.Basarisiz(EslestirmeHatasi.REDDEDILDI))), CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m1.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit(EsleEvre.Hata(EslestirmeHatasi.REDDEDILDI), m1.evre.value)
        // Kullanıcı PC onayından önce geri çıkar: iptal edilir, önceki eşleşmeye dokunulmaz
        val adimlar = listOf(EslestirmeAdimi.DogrulamaKodu("482 913"), EslestirmeAdimi.Tamam("PC"))
        val es2 = KayitliEsitleme()
        val m2 = EslestirmeModel(bekleyen(es2), CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m2.kodGir("ABCDEFGHJKLMNPQRSTUV")
        m2.vazgec()
        esit(EsleEvre.KodGir, m2.evre.value); esit(1, es2.iptalEdildi); esit(0, es2.onaylandi); esit(0, es2.kaldirildi)
        // Tamamlanmış eşleşmeden sonra kapanış iptal etmez
        val es3 = KayitliEsitleme(adimlar = adimlar)
        val m3 = EslestirmeModel(es3, CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m3.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit(EsleEvre.Tamam("PC"), m3.evre.value)
        m3.vazgec()
        esit(0, es3.iptalEdildi)
    }
    test("ui eşleştirme modeli: Vazgeç eşleşmeyi iptal eder (önceki eşleşme kalır); PC yoksa adres sorulur") {
        val es = KayitliEsitleme()
        val m = EslestirmeModel(object : EsitlemeIstemcisi by es {
            override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> =
                kotlinx.coroutines.flow.flow {
                    emit(EslestirmeAdimi.DogrulamaKodu("482 913"))
                    kotlinx.coroutines.awaitCancellation()
                }
            override suspend fun eslesmeyiIptal() { es.eslesmeyiIptal() }
        }, CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m.kodGir("ABCDEFGHJKLMNPQRSTUV")
        m.yanit(false)
        esit(EsleEvre.Vazgecildi, m.evre.value); esit(1, es.iptalEdildi); esit(0, es.kaldirildi)
        val yok = EslestirmeModel(KayitliEsitleme(adresler = emptyList()), CoroutineScope(Dispatchers.Unconfined), "T")
        yok.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit(EsleEvre.AdresGir, yok.evre.value)
        esit(false, yok.adresGir("999.1.1.1"))
        // Akış sonuç vermeden biterse hata
        esit(true, yok.adresGir("192.168.1.9"))
        esit(EsleEvre.Hata(EslestirmeHatasi.ULASILAMIYOR), yok.evre.value)
    }
    test("ui eşleştirme modeli (düşük 2): gecikmiş iptal yeni eşleştirme akışını bitirmez") {
        val olaylar = mutableListOf<String>()
        val iptalBitsin = kotlinx.coroutines.CompletableDeferred<Unit>()
        val temel = KayitliEsitleme()
        val es = object : EsitlemeIstemcisi by temel {
            override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> =
                kotlinx.coroutines.flow.flow {
                    olaylar += "eslestir"
                    emit(EslestirmeAdimi.DogrulamaKodu("482 913"))
                    kotlinx.coroutines.awaitCancellation()
                }
            override suspend fun eslesmeyiIptal() {
                olaylar += "iptal-basladi"; iptalBitsin.await(); olaylar += "iptal-bitti"
            }
        }
        val m = EslestirmeModel(es, CoroutineScope(Dispatchers.Unconfined), "Telefon")
        m.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit(EsleEvre.Karsilastir("482 913"), m.evre.value)
        m.vazgec()                                         // iptal gönderildi ama henüz bitmedi (ağ gecikmesi)
        m.kodGir("ABCDEFGHJKLMNPQRSTUV")                   // kullanıcı hemen yeniden dener
        esit(listOf("eslestir", "iptal-basladi"), olaylar.toList())
        esit(EsleEvre.Gonderiliyor, m.evre.value)
        iptalBitsin.complete(Unit)
        esit(listOf("eslestir", "iptal-basladi", "iptal-bitti", "eslestir"), olaylar.toList())
        esit(EsleEvre.Karsilastir("482 913"), m.evre.value)
        // 'Farklı' yanıtı da aynı sırayla: yeni akış iptalin ardından başlar
        m.yanit(false)
        esit(EsleEvre.Vazgecildi, m.evre.value)
        esit("iptal-bitti", olaylar.last())
        m.kodGir("ABCDEFGHJKLMNPQRSTUV")
        esit("eslestir", olaylar.last())
        m.vazgec()
    }
    test("ui cihaz adı: 1-40 yazdırılabilir karakter") {
        esit("Xiaomi Redmi Note 12 Pro", cihazAdi("Xiaomi", "Redmi Note 12 Pro"))
        esit("Google Pixel 8", cihazAdi("Google", "Pixel 8"))
        esit("Google Pixel", cihazAdi("google", "Google Pixel"))
        esit("Android telefon", cihazAdi(null, "  "))
        dogru(cihazAdi("X", "Y".repeat(80)).length <= 40)
    }
    test("ui ayarlar: bilgisayar durum metni") {
        esit("Bağlı · aynı Wi-Fi" to false, pcDurumMetni(BaglantiDurumu.Bagli("PC", null), true))
        esit("Ulaşılamıyor · son 14:20" to true,
            pcDurumMetni(BaglantiDurumu.Ulasilamiyor("PC", OffsetDateTime.parse("2026-12-06T14:20:00+03:00")), true))
        esit("Eşitleme kapalı" to true, pcDurumMetni(BaglantiDurumu.Bagli("PC", null), false))
    }

    // --- Ana model + eşitleyici (yan etkiler)
    test("ui ana model: durdur -> yerel kayıt -> PC'ye gönderim -> gönderildi işareti; ders engeli kapanır") { runBlocking {
        var saat = t0
        val depo = SahteYerelDepo()
        val es = KayitliEsitleme(depo = depo)
        val engel = SahteEngelDenetleyici()
        val b = Bagimliliklar(depo, es, engel)
        val tercih = BellekTercihleri(true)
        val m = AnaModel(b, Esitleyici(b, tercih), this, { saat }, { "uuid-1" })
        m.dersleriGordu(listOf(Ders(1, "Fizik", "#000000"), KIMYA), sonSecilen = 3)
        esit(KIMYA, m.sayac.value.ders)
        engel.baslat(EngelNedeni.ELLE, sn(3600))              // elle engel açık: ders bitince kalmalı
        m.basla()
        esit(EngelDurumu.Hazir(true, null, EngelNedeni.DERS), engel.durum.value)
        saat = sn(1500)
        val bb = m.durdur()!!
        esit(Evre.DURUYOR, m.sayac.value.evre)
        m.bitisiKaydet(bb).join()
        esit(1, es.gonderilen.size); esit("uuid-1", es.gonderilen[0][0].uuid); esit(1500L, es.gonderilen[0][0].netSn)
        esit(emptyList<Oturum>(), depo.gonderilmemisOturumlar())
        esit(1, depo.gununOturumlari(LocalDate.of(2026, 12, 6)).first().size)
        esit(EngelDurumu.Hazir(true, sn(3600), EngelNedeni.ELLE), engel.durum.value)   // yalnız ders nedeni kalktı
    } }
    test("ui ana model: Geri al sayacı sürdürür; eşitleme kapalıyken gönderilmez") { runBlocking {
        var saat = t0
        val depo = SahteYerelDepo()
        val es = KayitliEsitleme(depo = depo)
        val b = Bagimliliklar(depo, es, SahteEngelDenetleyici())
        val tercih = BellekTercihleri(false)
        val m = AnaModel(b, Esitleyici(b, tercih), this, { saat })
        m.dersSec(KIMYA); m.basla()
        saat = sn(600)
        val bb = m.durdur()!!
        m.geriAl(bb)
        esit(Evre.CALISIYOR, m.sayac.value.evre)
        saat = sn(900)
        esit(900L, m.sayac.value.gecenSn(saat))
        m.bitisiKaydet(m.durdur()!!).join()
        esit(0, es.gonderilen.size)
        esit(1, depo.gonderilmemisOturumlar().size)
        // Eşitleme açılınca bekleyen oturum gider
        tercih.esitlemeAcikYaz(true)
        Esitleyici(b, tercih).oturumlariGonder()
        esit(1, es.gonderilen.size); esit(0, depo.gonderilmemisOturumlar().size)
    } }
    test("ui eşitleyici: tazele taze PC cevabını engele uygular (pcSaati, kira, liste); eşleşmemişse dokunmaz") { runBlocking {
        val depo = SahteYerelDepo()
        val bilgi = EngelBilgisi(false, null, null, listOf(EngelSitesi("X", listOf("x.com"), null)), emptyList(), "1")
        val es = KayitliEsitleme(pc = pcDurumu(t0, 80 * 60), engel = bilgi)
        val engel = SahteEngelDenetleyici()
        val b = Bagimliliklar(depo, es, engel)
        esit(true, Esitleyici(b, BellekTercihleri()).tazele())
        esit(listOf(t0), engel.pcSaatleri); esit(listOf(bilgi), engel.pcCevaplari); esit(setOf("x.com"), engel.liste)
        esit(false, Esitleyici(b, BellekTercihleri(false)).tazele())       // eşitleme kapalı
        esit(1, engel.pcSaatleri.size)
        val es2 = KayitliEsitleme(ilk = BaglantiDurumu.Eslesmemis, pc = pcDurumu(t0, 1))
        val engel2 = SahteEngelDenetleyici()
        esit(false, Esitleyici(Bagimliliklar(SahteYerelDepo(), es2, engel2), BellekTercihleri()).tazele())
        esit(0, engel2.pcSaatleri.size)
    } }
    test("ui ana model: süren oturum kalıcı; yeni model (uygulama yeniden açıldı) kaldığı yerden sürer") { runBlocking {
        var saat = t0
        val saklama = BellekDepolama()
        val depo = KaliciYerelDepo(saklama)
        val b = Bagimliliklar(depo, KayitliEsitleme(depo = depo), SahteEngelDenetleyici())
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { saat }, { "uuid-k" })
        m.dersSec(KIMYA); m.basla()
        saat = sn(600); m.duraklat()
        saat = sn(700); m.devam()
        yield()
        // "uygulama kapandı": aynı saklamadan yeni depo + model
        val depo2 = KaliciYerelDepo(BellekDepolama(saklama.icerik))
        val b2 = Bagimliliklar(depo2, KayitliEsitleme(), SahteEngelDenetleyici())
        val m2 = AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { saat }, { "yeni" })
        yield()
        esit(Evre.CALISIYOR, m2.sayac.value.evre); esit("uuid-k", m2.sayac.value.uuid); esit(KIMYA, m2.sayac.value.ders)
        saat = sn(1000)
        esit(900L, m2.sayac.value.gecenSn(saat))
        // Durdur kaydı hemen kalıcı yazar (Geri al penceresi beklenmez): süren kayıt silinir, oturum kuyrukta
        val bb = m2.durdur()!!
        yield()
        esit(null, depo2.surenOturum())
        esit(1, depo2.gonderilmemisOturumlar().size)
        m2.bitisiKaydet(bb).join()
        esit(null, depo2.surenOturum())
        esit(1, depo2.gonderilmemisOturumlar().size)
    } }
    test("veri kalıcı depo: gönderilmiş oturumlar 35 gün saklanır, eskiler silinir (Hafta/Ay istatistiği)") { runBlocking {
        val saklama = BellekDepolama()
        val bugun = LocalDate.of(2026, 12, 6)
        val d = KaliciYerelDepo(saklama) { bugun }
        // 2026-12-06 bugün: 34 gün önce (11-02) son saklanan gün, 35 gün önce (11-01) silinir
        val sinirIci = oturum("ic", t0.minusDays(34), 10)
        val sinirDisi = oturum("dis", t0.minusDays(35), 10)
        val eskiGitmedi = oturum("gitmedi", t0.minusDays(90), 10)
        val dun = oturum("dun", t0.minusDays(1), 10)
        // Tur 3, B7: sınır kuyruktaki en yeni dersten sayılır (bugün bir ders var).
        val bugunku = oturum("bugun", t0, 10)
        listOf(sinirIci, sinirDisi, eskiGitmedi, dun, bugunku).forEach { d.oturumKaydet(it) }
        d.gonderildiIsaretle(listOf("ic", "dis", "dun", "bugun"))
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.icerik)) { bugun }
        val kalan = d2.donemOturumlari(bugun.minusDays(200), bugun).first().map { it.uuid }.toSet()
        esit(setOf("ic", "gitmedi", "dun", "bugun"), kalan)
        esit(listOf("gitmedi"), d2.gonderilmemisOturumlar().map { it.uuid })
        // Ay görünümü (ayın 1'i) ve son 30 gün kayıttan okunabilir
        esit(listOf("dun", "bugun"), d2.donemOturumlari(LocalDate.of(2026, 12, 1), bugun).first().map { it.uuid })
        // Boyut sınırı: en çok AZAMI_GONDERILMIS gönderilmiş (en yeniler) kalır; gönderilmemişler sayılmaz
        val n = KaliciYerelDepo.AZAMI_GONDERILMIS
        val cok = (0 until n + 5).map { i -> oturum("g$i", t0.minusMinutes(i.toLong()), 1) to true } +
            (oturum("bekleyen", t0.minusDays(400), 1) to false)
        val sakli = KaliciYerelDepo.saklananlar(cok, bugun)
        esit(n + 1, sakli.size)
        dogru(sakli.none { it.first.uuid in setOf("g${n}", "g${n + 4}") }, "en eskiler atılmalı")
        dogru(sakli.any { it.first.uuid == "g0" } && sakli.any { it.first.uuid == "bekleyen" })
        esit(cok.filter { it.first.uuid in sakli.map { s -> s.first.uuid }.toSet() }, sakli)   // sıra korunur
    } }
    test("veri kalıcı depo: oturum kuyruğu, dersler, tercih, site hedefleri yeniden açılışta korunur") { runBlocking {
        val saklama = BellekDepolama()
        val d = KaliciYerelDepo(saklama) { LocalDate.of(2026, 12, 6) }
        d.dersleriYaz(listOf(Ders(1, "Fizik, ileri\nseviye %20", "#000000", 600)))
        val yeni = d.dersEkle("Yerel", "", 0)
        val o1 = oturum("a", t0, 25); val o2 = oturum("b", t0, 10)
        d.oturumKaydet(o1); d.oturumKaydet(o2); d.gonderildiIsaretle(listOf("a"))
        d.esitlemeAcikYaz(false)
        d.sonSecilenDersiYaz(1)
        d.siteHedefiYaz(SiteHedefi("x.com", null, telefonda = true, bilgisayarda = false))
        d.sonEsitlemeYaz(t0)
        val d2 = KaliciYerelDepo(BellekDepolama(saklama.icerik)) { LocalDate.of(2026, 12, 6) }
        esit(d.dersler.first(), d2.dersler.first())
        esit(listOf(o2), d2.gonderilmemisOturumlar())
        esit(2, d2.gununOturumlari(LocalDate.of(2026, 12, 6)).first().size)
        esit(false, d2.esitlemeAcik.value); esit(1L, d2.sonSecilenDers())
        esit(listOf(SiteHedefi("x.com", null, true, false)), d2.siteHedefleri.first())
        esit(t0, d2.sonEsitleme.first())
        dogru(d2.dersEkle("İkinci", "", 0).id < yeni.id, "geçici kimlik çakışmamalı")
        // Gönderilmiş oturumlar 35 gün (bugün dahil) kalır; gönderilmemişler her zaman kalır
        val d3 = KaliciYerelDepo(BellekDepolama(saklama.icerik)) { LocalDate.of(2026, 12, 9) }
        d3.oturumKaydet(oturum("c", t0.plusDays(3), 5))
        esit(setOf("a", "b", "c"), d3.gununOturumlari(LocalDate.of(2026, 12, 6)).first().map { it.uuid }.toSet() +
            d3.gununOturumlari(LocalDate.of(2026, 12, 9)).first().map { it.uuid })
        // Bozuk kayıt açılışı engellemez
        val bozuk = KaliciYerelDepo(BellekDepolama(mapOf("oturumlar" to "%%bozuk", "suren_oturum" to "x", "dersler" to "a,b")))
        esit(emptyList<Oturum>(), bozuk.gonderilmemisOturumlar()); esit(null, bozuk.surenOturum())
        esit(true, bozuk.esitlemeAcik.value)
    } }
}
