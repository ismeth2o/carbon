package com.opus.sayac.inceleme

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.engel.BellekSaatSaklama
import com.opus.sayac.engel.GuvenliSaat
import com.opus.sayac.engel.KalanSure
import com.opus.sayac.engel.SaatKaydi
import com.opus.sayac.engel.SaatTabani
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.ana.ACILIS_UYUSMA_MS
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.YENIDEN_BASLATMA_EN_COK_MS
import com.opus.sayac.ui.ana.acilisliKapanisKarari
import com.opus.sayac.ui.ana.guvenilirAcilisAni
import com.opus.sayac.ui.ana.surenOturum
import com.opus.sayac.ui.ana.yenidenBaslatmaKapanisi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.OncekiAcilis
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Bulgu 3: aynı açılışta süreç ölümü sayacı durdurmaz, ama araya yeniden başlatma girince açık aralık sürecin SON
 * görüldüğü anda kapanıyordu (Xiaomi 10. dakikada öldürür, 3 saat çalışılır, telefon kapanır: ders 10 dk). Artık süreç
 * kapanıştan önce ölmüşse aralık, ağ saatiyle doğrulanmış açılış anına dek sayılır (en çok 6 saat); telefon kapanırken
 * süreç canlıysa (kapanış görüldü) ya da açılış anı doğrulanamıyorsa eski sıkı kural.
 * Bulgu 13: önceki açılış anı okununca silinmez; sayaç ekrana kararlı hâliyle tek kez konur ve kayıt karar
 * uygulandıktan sonra silinir.
 * Bulgu 8: saat kavramlarının kalıcı kaydı ve açılış kuralları tek sınıfta (SaatKaydi), anahtarlar eskisiyle aynı.
 */

private val T0 = OffsetDateTime.parse("2026-12-20T10:00:00+03:00")
private fun ms(t: OffsetDateTime) = t.toInstant().toEpochMilli()
private val DERS = Ders(5, "Geometri", "#FFAA00", 3600)
private const val DK = 60_000L

/** Önceki açılış anını veren ve "işlendi" çağrısını sayan engel. */
private class AcilisEngeli(var onceki: OncekiAcilis?) : EngelDenetleyici by SahteEngelDenetleyici() {
    var islendi = 0
    override fun oncekiAcilis(): OncekiAcilis? = onceki
    override fun oncekiAcilisIslendi() { islendi++; onceki = null }
}

fun yenidenBaslatmaTestleri() {
    // ------------------------------------------------------------ bulgu 3: kural
    test("yeniden başlatma: aralık doğrulanmış açılış anına dek sayılır (10 dk değil 3 sa 10 dk)") {
        val s = Sayac().basla(DERS, "u", T0)
        val sonAn = ms(T0.plusMinutes(10))                                  // süreç 10. dakikada öldü (son nabız)
        val acilis = ms(T0.plusMinutes(190))                                // telefon 3 sa sonra kapandı, hemen açıldı
        val simdi = T0.plusMinutes(195)
        val k = acilisliKapanisKarari(s, emptyList(), emptySet(), simdi, 0L, sonAn, guvenilirAcilisMs = acilis)
        esit(T0.plusMinutes(190), k.durduAn)
        esit(Evre.DURAKLATILDI, k.sayac!!.evre)
        esit(190 * 60L, k.sayac!!.gecenSn(simdi))
        dogru(k.islenenler.isEmpty(), "sözde kapanış işlenen kayda yazılmaz")
    }

    test("yeniden başlatma: açılış anı doğrulanamadıysa sıkı kural (önceki açılışın son anı)") {
        val s = Sayac().basla(DERS, "u", T0)
        val agYok = acilisliKapanisKarari(s, emptyList(), emptySet(), T0.plusMinutes(195), 0L, ms(T0.plusMinutes(10)))
        esit(T0.plusMinutes(10), agYok.durduAn)
    }

    test("yeniden başlatma: kazanç en çok 6 saat ve en çok şimdi; açılış anı son andan önceyse son an") {
        val son = ms(T0)
        val simdi = T0.plusHours(20)
        esit(son + YENIDEN_BASLATMA_EN_COK_MS, yenidenBaslatmaKapanisi(son, ms(T0.plusHours(10)), simdi))
        esit(ms(T0.plusMinutes(30)), yenidenBaslatmaKapanisi(son, ms(T0.plusHours(2)), T0.plusMinutes(30)))
        esit(son, yenidenBaslatmaKapanisi(son, son - DK, simdi))
        esit(son, yenidenBaslatmaKapanisi(son, ms(T0.plusHours(1)), T0.minusHours(1)))   // şimdi geride
        esit(son, yenidenBaslatmaKapanisi(son, null, simdi))
    }

    test("yeniden başlatma kuralı sürecin kapanışta canlı olup olmamasından bağımsız (AnaModel, iki durum aynı sonuç)") { runBlocking {
        val sonuclar = listOf(true, false).map { canli ->
            val depo = SahteYerelDepo()
            depo.surenOturumYaz(Sayac().basla(DERS, "u4", T0).surenOturum())
            val engel = AcilisEngeli(OncekiAcilis(ms(T0.plusMinutes(10)), kapanisGoruldu = canli))
            val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), engel)
            val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { T0.plusMinutes(95) },
                guvenilirAcilisMs = { ms(T0.plusMinutes(90)) })
            m.geriYukleme.join()
            Triple(m.sayac.value.evre, m.sayac.value.gecenSn(T0.plusMinutes(95)), m.kapanisNotu.value)
        }
        esit(sonuclar[0], sonuclar[1])
        esit(Triple(Evre.DURAKLATILDI, 90 * 60L, T0.plusMinutes(90)), sonuclar[0])
    } }

    test("bulgu 3: açılış anı yalnız ağ saati sayaç saatiyle uyuşursa güvenilir (saat ileri alınıp yeniden başlatma)") {
        val sayac = ms(T0.plusHours(3))
        esit(sayac - 5 * DK, guvenilirAcilisAni(sayac, sayac + 30_000L, 5 * DK))
        esit(null, guvenilirAcilisAni(sayac, sayac - 5 * 3_600_000L, 5 * DK))     // saat 5 sa ileri alınmış
        esit(null, guvenilirAcilisAni(sayac, sayac + ACILIS_UYUSMA_MS + 1, 5 * DK))
        esit(null, guvenilirAcilisAni(sayac, null, 5 * DK))                       // ağ saati yok
        // G15 K12 saldırısı: saat +5 sa + yeniden başlatma, ağ saati yok -> 11 dk'dan fazla sayılmaz
        val s = Sayac().basla(DERS, "u", T0)
        val k = acilisliKapanisKarari(s, emptyList(), emptySet(), T0.plusHours(5).plusMinutes(11), 0L,
            ms(T0.plusMinutes(11)), guvenilirAcilisMs = null)
        dogru(k.sayac!!.gecenSn(T0.plusHours(5).plusMinutes(11)) <= 11 * 60, "şişmemeli")
    }

    // ------------------------------------------------------------ bulgu 13: AnaModel
    test("bulgu 13: geri yüklenen sayaç ekrana kararlı hâliyle konur; önceki açılış anı karar uygulanınca silinir") { runBlocking {
        val depo = SahteYerelDepo()
        val calisan = Sayac().basla(DERS, "u13", T0)
        depo.surenOturumYaz(calisan.surenOturum())
        val engel = AcilisEngeli(OncekiAcilis(ms(T0.plusMinutes(10)), kapanisGoruldu = true))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), engel)
        val gorulen = mutableListOf<Evre>()
        // Telefon 10. dakikada kapatılıp hemen açıldı (açılış anı doğrulandı).
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { T0.plusMinutes(60) },
            guvenilirAcilisMs = { ms(T0.plusMinutes(10)) })
        val izle = launch { m.sayac.collect { gorulen += it.evre } }
        m.geriYukleme.join()
        kotlinx.coroutines.yield()
        izle.cancel()
        esit(Evre.DURAKLATILDI, m.sayac.value.evre)
        esit(10 * 60L, m.sayac.value.gecenSn(T0.plusMinutes(60)))
        dogru(Evre.CALISIYOR !in gorulen, "sayaç bir an bile çalışıyor görünmemeli: $gorulen")
        esit(1, engel.islendi)
        esit(T0.plusMinutes(10), m.kapanisNotu.value)
        esit(com.opus.sayac.veri.SurenEvre.DURAKLATILDI, depo.surenOturum()!!.evre)    // kalıcı kayıt da duraklatıldı
    } }

    test("bulgu 3 + 13: AnaModel ağ saatiyle doğrulanmış açılış anına dek sayar; süren ders yoksa an yine silinir") { runBlocking {
        val depo = SahteYerelDepo()
        depo.surenOturumYaz(Sayac().basla(DERS, "u3", T0).surenOturum())
        val engel = AcilisEngeli(OncekiAcilis(ms(T0.plusMinutes(10)), kapanisGoruldu = false))
        val b = Bagimliliklar(depo, SahteEsitlemeIstemcisi(), engel)
        val m = AnaModel(b, Esitleyici(b, BellekTercihleri(false)), this, { T0.plusMinutes(195) },
            guvenilirAcilisMs = { ms(T0.plusMinutes(190)) })
        m.geriYukleme.join()
        esit(190 * 60L, m.sayac.value.gecenSn(T0.plusMinutes(195)))
        esit(1, engel.islendi)

        val bos = AcilisEngeli(OncekiAcilis(ms(T0), kapanisGoruldu = true))
        val b2 = Bagimliliklar(SahteYerelDepo(), SahteEsitlemeIstemcisi(), bos)
        AnaModel(b2, Esitleyici(b2, BellekTercihleri(false)), this, { T0 }).geriYukleme.join()
        esit(1, bos.islendi)
    } }

    // ------------------------------------------------------------ bulgu 8 + 13: SaatKaydi
    test("bulgu 8: SaatKaydi eski anahtarları aynen okur; aynı açılışta tabanlar korunur") {
        val kv = BellekSaatSaklama(mapOf("duvar" to 1_000_000L, "gecen" to 5_000L, "acilis" to 7,
            "k_duvar" to 1_000_500L, "k_gecen" to 5_000L, "k_acilis" to 7,
            "p_duvar" to 999_000L, "p_gecen" to 4_000L, "p_acilis" to 7,
            "t_kalan" to 60_000L, "t_gecen" to 5_000L, "t_acilis" to 7))
        val k = SaatKaydi(kv)
        val a = k.acilistaKur(acilis = 7, gecenMs = 9_000L, duvarMs = 99_999_999L)       // duvar saati oynatıldı
        esit(SaatTabani(1_000_000L, 5_000L, 7), a.taban)
        esit(SaatTabani(1_000_500L, 5_000L, 7), a.kendi)
        esit(SaatTabani(999_000L, 4_000L, 7), a.pcIlk)
        esit(KalanSure(60_000L, 5_000L, 7), a.takvimKalan)
        esit(null, k.oncekiAcilis())
    }

    test("bulgu 8 + 3: yeniden başlatmada sayaç son anı ve kapanış görüldü bilgisi bir kez devralınır") {
        val kv = BellekSaatSaklama()
        val k = SaatKaydi(kv)
        k.acilistaKur(acilis = 1, gecenMs = 1_000L, duvarMs = 10_000_000L)
        k.korumaYaz(null, sonAnMs = 10_060_000L, capaSonAnMs = 10_060_000L, enGec = null, dersKalan = null)
        // Telefon kapanırken süreç canlı değildi: kapanış işareti yok
        val a = k.acilistaKur(acilis = 2, gecenMs = 2_000L, duvarMs = 20_000_000L)
        esit(OncekiAcilis(10_060_000L, kapanisGoruldu = false), k.oncekiAcilis())
        esit(OncekiAcilis(10_060_000L, kapanisGoruldu = false), k.oncekiAcilis())        // okumak silmez (bulgu 13)
        dogru(a.kendi.simdiMs(2_000L) >= 10_060_000L + 2_000L, "kendi saat en az son görülen andan")
        // İşlenmeden bir yeniden başlatma daha: en erken an kalır
        k.korumaYaz(null, sonAnMs = 20_100_000L, capaSonAnMs = 20_100_000L, enGec = null, dersKalan = null, kapanis = true)
        k.acilistaKur(acilis = 3, gecenMs = 500L, duvarMs = 30_000_000L)
        esit(OncekiAcilis(10_060_000L, kapanisGoruldu = false), k.oncekiAcilis())
        k.oncekiAcilisIslendi()
        esit(null, k.oncekiAcilis())
        // Kapanışı gören süreç: işaret 1
        k.korumaYaz(null, sonAnMs = 30_200_000L, capaSonAnMs = 30_200_000L, enGec = null, dersKalan = null, kapanis = true)
        k.acilistaKur(acilis = 4, gecenMs = 500L, duvarMs = 40_000_000L)
        esit(OncekiAcilis(30_200_000L, kapanisGoruldu = true), k.oncekiAcilis())
        esit(null, kv.icerik["c_kapanis"])                                                   // işaret bir açılışlık
    }

    test("bulgu 8: koruma kaydı kalan süreleri yazar ve null ile siler; aynı açılışta önceki an devralınmaz") {
        val kv = BellekSaatSaklama()
        val k = SaatKaydi(kv)
        k.acilistaKur(acilis = 1, gecenMs = 1_000L, duvarMs = 10_000_000L)
        k.korumaYaz(KalanSure(30 * DK, 1_000L, 1), 10_000_000L, 10_000_000L, SaatTabani(10_000_000L, 1_000L, 1),
            KalanSure(90 * DK, 1_000L, 1))
        esit(KalanSure(30 * DK, 1_000L, 1), k.takvimKalan())
        esit(KalanSure(90 * DK, 1_000L, 1), k.dersKalan())
        esit(SaatTabani(10_000_000L, 1_000L, 1), k.enGec())
        k.korumaYaz(null, null, null, null, null)
        esit(null, k.takvimKalan()); esit(null, k.dersKalan())
        esit(10_000_000L, k.capaSonAnMs())                                                   // null an yazımı silmez
        k.acilistaKur(acilis = 1, gecenMs = 9_000L, duvarMs = 10_008_000L)                   // süreç yeniden açıldı
        esit(null, k.oncekiAcilis())
        dogru(GuvenliSaat.ayniAcilis(k.taban(), 1, 9_000L), "taban korunur")
    }
}
