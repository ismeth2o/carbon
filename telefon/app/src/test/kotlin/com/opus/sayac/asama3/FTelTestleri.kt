package com.opus.sayac.asama3

import com.opus.sayac.dogru
import com.opus.sayac.engel.BellekSaatSaklama
import com.opus.sayac.engel.EngelHali
import com.opus.sayac.engel.SaatKaydi
import com.opus.sayac.engel.GorulenEnGec
import com.opus.sayac.engel.GuvenliSaat
import com.opus.sayac.engel.SaatTabani
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.BellekMetinDosyasi
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSurumu
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Güvenlik düzeltme turu, telefon (FTEL): G11-1 telefon tarafı (dünkü acil hak, iki saat de acil gününe geri alınıp
 * telefon yeniden başlatılınca), G02 önerisi (açılış temizliği diske yazılır), G01/G06 (dürtü günlüğü budaması).
 *
 * 20 Aralık (bağımsız inceleme): eskiden [Telefon] EngelMerkezi'nin saat/kayıt akışını saf parçalarla "aynı sırayla"
 * yeniden kuruyordu; EngelMerkezi'deki sıra değişse test yine geçerdi. Artık açılış kuralları ve bütün kalıcı saat
 * kayıtları EngelMerkezi'nin kullandığı sınıfın KENDİSİYLE ([SaatKaydi], bellekte) yürür: açılışta tabanlar, görülen en
 * geç an ve kendi saatin alt sınırı ([SaatKaydi.acilistaKur]), her güncellemede koruma kaydı ([SaatKaydi.korumaYaz]),
 * PC cevabında karar tabanı / ilk PC tabanı / kendi taban yazımı. [Telefon]'da kalan yalnız hâl temizliği sırasıdır.
 * [yamali] = bu turun düzeltmeleri (GorulenEnGec + açılışta kayıt); düzeltmesiz yol karşılaştırma içindir.
 */

private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun ms(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toInstant().toEpochMilli()
private fun tarih(gun: Int) = LocalDate.of(2026, 12, gun)
private const val DK = 60_000L
private const val SA = 60 * DK

/** Her gün 17:00–19:00 (yerel, +03:00). */
private fun cizelge(acil: AcilHak?) = TakvimCizelgesi(
    180, listOf(TakvimSurumu(an(1, 0).toEpochSecond(), (0..6).map { TakvimPenceresi(it, 1020, 1140) })),
    "0123456789abcdef", true, acil,
)

/** EngelMerkezi'nin saat ve kayıt akışı (Android'siz). Kalıcı kısım: [kayit] (engel hâli) ve [saatKaydi]. */
private class Telefon(var kayit: Map<String, String?>, private val yamali: Boolean) {
    /** opus_engel_saat'in bellekteki karşılığı: EngelMerkezi ile aynı sınıf. */
    val saatKaydi = SaatKaydi(BellekSaatSaklama())
    private var acilis = 0
    lateinit var kendi: SaatTabani
    lateinit var karar: SaatTabani
    var enGec: SaatTabani? = null
    lateinit var hali: EngelHali

    private fun saatEkle(h: EngelHali, g: Long): EngelHali {
        val takvim = enGec?.let { e -> h.takvim?.let { AcilKurali.gecenGunuIsle(it, Math.floorDiv(e.simdiMs(g), 1000L)) } } ?: h.takvim
        return h.copy(kaymaSn = GuvenliSaat.kaymaSn(kendi, karar), takvim = takvim)
    }

    private fun simdi(g: Long) = GuvenliSaat.zaman(karar.simdiMs(g))

    private fun korumaYaz(g: Long) {
        saatKaydi.korumaYaz(null, kendi.simdiMs(g), karar.simdiMs(g), enGec?.let { GorulenEnGec.yazilacak(it, g, acilis) }, null)
    }

    /** Yeni açılış (EngelMerkezi.kur -> SaatKaydi.acilistaKur): telefon saati [duvar]; açılıştan 1 dk geçmiş. */
    fun ac(duvar: Long) {
        acilis++
        val g = DK
        val a = saatKaydi.acilistaKur(acilis, g, duvar)
        kendi = a.kendi
        karar = a.taban
        enGec = if (yamali) a.enGec else null
        hali = saatEkle(EngelHali.kayittan(kayit), g).temizle(simdi(g))
        korumaYaz(g)
        if (yamali && hali.kayda() != kayit) kayit = hali.kayda()
    }

    /** PC cevabı (pcSaati -> saatDegisti): [g] anında PC ve telefon saati. */
    fun pc(pcMs: Long, duvarMs: Long, g: Long) {
        karar = GuvenliSaat.pcTabani(pcMs, g, acilis)
        if (!GuvenliSaat.ayniAcilis(saatKaydi.pcIlk(), acilis, g)) saatKaydi.pcIlkYaz(karar)
        saatKaydi.tabanYaz(karar)
        kendi = GuvenliSaat.kendiTabanGuncelle(kendi, duvarMs, pcMs, g, acilis, kararPcden = true)
        saatKaydi.kendiYaz(kendi)
        enGec = enGec?.let { GorulenEnGec.uyusunca(it, duvarMs, pcMs, g, acilis) }
        guncelle(g)
    }

    fun guncelle(g: Long, degistir: (EngelHali) -> EngelHali = { it }) {
        val ham = saatEkle(degistir(hali), g)
        korumaYaz(g)
        val yeni = saatEkle(ham, g).temizle(simdi(g))
        if (yeni != hali) { hali = yeni; kayit = yeni.kayda() }
    }

    /** Karar saatine göre [g] anında saatli engel sürüyor mu. */
    fun etkin(g: Long) = hali.etkin(simdi(g))
}

/** 9 Aralık 16:00'da açık telefon, PC ile uyumlu; 16:30'da acil hak kullanıldı (PC cevabı acil.gun = 9 Aralık). */
private fun aciliKullanmis(yamali: Boolean): Telefon {
    val t = Telefon(EngelHali(takvim = cizelge(AcilHak(1, null))).kayda(), yamali)
    t.ac(ms(9, 16))
    t.pc(ms(9, 16), ms(9, 16), DK)
    t.guncelle(DK + 30 * DK) { it.takvimUygula(cizelge(AcilHak(0, tarih(9))), an(9, 16, 30)) }
    esit(AcilHak(0, tarih(9)), EngelHali.kayittan(t.kayit).takvim?.acil)
    dogru(!t.etkin(DK + 90 * DK), "meşru kullanım: 9 Aralık 17:30'da saatli engel kalkar")
    return t
}

internal fun fTelTestleri() {
    test("FTEL G11-1: telefon gece açıkken G02 işareti dünkü hakkı kapatır (iki saat geri + yeniden başlatma)") {
        for (yamali in listOf(false, true)) {
            val t = aciliKullanmis(yamali)
            t.guncelle(DK + 8 * SA)                                 // gece yarısı alarmı (kendi saat 10 Aralık 00:00)
            esit(tarih(9).toEpochDay(), EngelHali.kayittan(t.kayit).takvim?.acilGectiGun)
            t.guncelle(DK + 18 * SA)                                 // 10 Aralık 10:00, kapanış
            // iki saat de 9 Aralık 17:30'a alınıp yeniden başlatıldı; PC aynı saati bildiriyor: kendi saat geri çekilir
            t.ac(ms(9, 17, 30))
            t.pc(ms(9, 17, 30), ms(9, 17, 30), 2 * DK)
            esit(ms(9, 17, 30), t.kendi.simdiMs(2 * DK))
            dogru(t.etkin(3 * DK), "dünkü hak bugün engeli kaldırmamalı (yamali=$yamali)")
            dogru(t.hali.copy(takvimKoruma = an(9, 19)).etkin(an(9, 17, 33)), "kalıcı koruma da susmamalı")
        }
    }
    test("FTEL G02 önerisi: gece kapalı kalan telefonda açılış temizliğinin işareti hemen diske yazılır") {
        val t = aciliKullanmis(yamali = true)
        t.guncelle(DK + 6 * SA)                                       // 22:00, sonra kapatıldı
        esit(null, EngelHali.kayittan(t.kayit).takvim?.acilGectiGun)
        t.ac(ms(10, 8))                                               // 10 Aralık 08:00, saatler doğru
        esit(tarih(9).toEpochDay(), EngelHali.kayittan(t.kayit).takvim?.acilGectiGun)
        // hiçbir güncelleme hâli değiştirmeden saatler geri alınıp iki kez yeniden başlatılsa da işaret kalır
        repeat(2) {
            t.ac(ms(9, 17, 30))
            t.pc(ms(9, 17, 30), ms(9, 17, 30), 2 * DK)
            dogru(t.etkin(3 * DK), "dünkü hak yeniden kullanılmamalı")
        }
        // değişmeyen kayıt yeniden yazılmaz (kayıttan geri gelen hâl aynı)
        val sabit = EngelHali(takvim = cizelge(AcilHak(1, null))).kayda()
        esit(sabit, EngelHali.kayittan(sabit).temizle(an(9, 12)).kayda())
    }
    test("FTEL G11-1: gece kapalı, saatler açılmadan geri alınmış: G02 yetmez, görülen en geç an kapatır") {
        // düzeltmesiz: her gün saatleri 9 Aralık'a alıp açmak dünkü hakla engeli kaldırıyor
        val eski = aciliKullanmis(yamali = false)
        eski.guncelle(DK + 7 * SA)                                    // 23:00, kapatıldı
        repeat(3) {
            eski.ac(ms(9, 17, 30))
            eski.pc(ms(9, 17, 30), ms(9, 17, 30), 2 * DK)
            eski.guncelle(30 * DK)
            dogru(!eski.etkin(31 * DK), "düzeltmesiz açık (gösterim)")
        }
        // düzeltmeli
        val t = aciliKullanmis(yamali = true)
        t.guncelle(DK + 7 * SA)                                       // 23:00, kapatıldı
        t.ac(ms(9, 17, 30))                                           // ertesi gün, saatler önceden 9 Aralık 17:30
        t.pc(ms(9, 17, 30), ms(9, 17, 30), 2 * DK)
        esit(ms(9, 17, 30), t.kendi.simdiMs(2 * DK))                  // kendi saat geri çekildi
        esit(ms(9, 23, 0) + 2 * DK, t.enGec!!.simdiMs(2 * DK))         // görülen en geç an geri gitmedi
        dogru(!t.etkin(30 * DK), "bilinen sınır: son görülen andan gece yarısına kadarlık açık kalma süresi")
        t.guncelle(62 * DK)                                           // açılıştan ~1 saat: en geç an 10 Aralık
        esit(tarih(9).toEpochDay(), EngelHali.kayittan(t.kayit).takvim?.acilGectiGun)
        dogru(t.etkin(63 * DK), "dünkü hak artık kalkmamalı")
        // bir daha yeniden başlatılıp saatler yine 9 Aralık'a alınsa da işaret ve en geç an sürer
        t.ac(ms(9, 17, 30))
        t.pc(ms(9, 17, 30), ms(9, 17, 30), 2 * DK)
        dogru(t.etkin(3 * DK))
        dogru(t.enGec!!.simdiMs(3 * DK) > ms(10, 0))
    }
    test("FTEL G11-1: görülen en geç an meşru kullanımı bozmaz (tek saat ileri, uzun kapalı kalma, süreç yeniden başlatma)") {
        val e0 = GorulenEnGec.acilista(null, 1, DK, ms(9, 10))
        esit(SaatTabani(ms(9, 10), DK, 1), e0)
        // yalnız telefon saati ileri alınıp yeniden başlatılır: en geç an duvar saatiyle ilerlemez, PC uyuşmadıkça çekilmez
        val e1 = GorulenEnGec.acilista(GorulenEnGec.yazilacak(e0, 2 * SA, 1), 2, DK, ms(20, 10))
        esit(ms(9, 12), e1.simdiMs(DK))                               // son yazılan an (11:59) + yeni açılışın 1 dk'sı
        esit(e1, GorulenEnGec.uyusunca(e1, ms(14, 12), ms(9, 12), 2 * DK, 2))
        esit(e1, GorulenEnGec.uyusunca(e1, ms(14, 12), null, 2 * DK, 2))
        // bu hâlde bugünün (9 Aralık) acil hakkı en geç anla işaretlenmez
        esit(null, AcilKurali.gecenGunuIsle(cizelge(AcilHak(0, tarih(9))), e1.simdiMs(DK) / 1000).acilGectiGun)
        // üç gün kapalı kaldı: geride kalır, iki saat uyuşunca gerçeğe çekilir; yeni günün hakkı çalışır
        val e2 = GorulenEnGec.uyusunca(e1, ms(12, 9), ms(12, 9) + 30_000, 3 * DK, 2)
        esit(ms(12, 9), e2.simdiMs(3 * DK))
        val c = AcilKurali.gecenGunuIsle(cizelge(AcilHak(0, tarih(12))), e2.simdiMs(3 * DK + 8 * SA) / 1000)
        esit(null, c.acilGectiGun)
        dogru(AcilKurali.bugunKalkti(c, an(12, 17, 30).toEpochSecond()))
        // iki saat birlikte geri alınınca en geç an geri gitmez
        esit(e2, GorulenEnGec.uyusunca(e2, ms(11, 9), ms(11, 9), 4 * DK, 2))
        // aynı açılışta süreç yeniden başlarsa kayıt aynen sürer
        val kayit = GorulenEnGec.yazilacak(e2, 5 * DK, 2)
        esit(kayit, GorulenEnGec.acilista(kayit, 2, 9 * DK, ms(1, 0)))
        esit(e2.simdiMs(9 * DK), GorulenEnGec.acilista(kayit, 2, 9 * DK, ms(1, 0)).simdiMs(9 * DK))
    }
    test("FTEL G01/G06: saat ileri alınıp yakalanan dürtü geçmişi silmez; olağan budama sürer") {
        val gun = 86_400_000L
        var t = ms(1, 10)
        val g = DurtuGunlugu(BellekMetinDosyasi()) { t }
        for (i in 0 until 10) { t = ms(1, 10) + i * gun; g.ekle(if (i % 2 == 0) "youtube" else "tiktok") }
        esit(10, g.hepsi().size)
        t = ms(10, 10) + 40 * gun                                     // saat 40 gün ileri
        g.ekle("instagram")
        esit(10, g.hepsi().size)                                      // en çok bir eski kayıt düştü, geçmiş duruyor
        t = ms(10, 10) + 40 * gun + DK
        g.ekle("youtube")
        esit(10, g.hepsi().size)
        // olağan kullanımda 35 günden eskiler yazımlarla düşer
        val h = DurtuGunlugu(BellekMetinDosyasi()) { t }
        t = ms(1, 10); h.ekle("youtube")
        t = ms(1, 11); h.ekle("tiktok")
        t = ms(1, 10) + 36 * gun; h.ekle("instagram")
        t += DK; h.ekle("youtube")
        esit(listOf("instagram", "youtube"), h.hepsi().map { it.uygulama })
    }
}
