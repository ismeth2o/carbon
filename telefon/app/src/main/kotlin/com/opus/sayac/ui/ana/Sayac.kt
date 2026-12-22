package com.opus.sayac.ui.ana

import com.opus.sayac.ui.sayacMetni
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.oturumBicimHatasi
import java.time.Duration
import java.time.OffsetDateTime

/*
 * Ders sayacının durum makinesi (spec-T1 §7). Saf Kotlin: zaman dışarıdan verilir, Android'e bağımlı değil.
 * Sayaç zaman damgasıyla yürür (ön plan servisi yok); geçen süre = kapanmış aralıklar + açık aralık.
 * Çalışma aralıkları duraklama ve molaları HARİÇ tutar (POST /v1/oturumlar `araliklar`).
 */

enum class Evre { DURUYOR, CALISIYOR, DURAKLATILDI, MOLA }

/** Hedef süresi bilinmeyen derste halka bu süreye göre dolar. */
const val VARSAYILAN_HEDEF_SN = 50L * 60

/** Telefonda kısa mola uzunluğu (spec-T1 örneği "mola · 5 dk"); mola hakkı bilinmiyor ya da bitmişse kullanılır. */
const val MOLA_SN = 5L * 60

/** "Mola kullan" en az bu kadar hak varsa mola hakkından gider (daha azında kısa mola). */
const val EN_AZ_BAKIYE_MOLASI_SN = 60L

/** Mola hakkından tek molanın üst sınırı (PC `/v2/durum` mola sınırıyla aynı, 6 sa). */
const val EN_COK_BAKIYE_MOLASI_SN = 6L * 3600

data class Sayac(
    val evre: Evre = Evre.DURUYOR,
    val ders: Ders? = null,
    val uuid: String? = null,
    val basladi: OffsetDateTime? = null,
    /** Kapanmış çalışma aralıkları. */
    val araliklar: List<Aralik> = emptyList(),
    /** CALISIYOR evresinde açık aralığın başı. */
    val acikBasi: OffsetDateTime? = null,
    /** MOLA evresinde molanın başı. */
    val molaBasi: OffsetDateTime? = null,
    /** Mola süresi doldu, sayaç kendiliğinden duraklatıldı: ekran "Mola bitti" sorar (Devam'a dek). Kalıcı değil. */
    val molaBitti: Boolean = false,
    /**
     * MOLA evresinde mola hakkından kullanılan molanın uzunluğu (sn; "Mola kullan", 20 Aralık): sayaç bundan geriye
     * sayar, kullanılan kısmı [harcananMolaSn]'a eklenir. null: kısa mola ([MOLA_SN]; hakka dokunmaz).
     */
    val bakiyeMolaSn: Long? = null,
    /** Bu derste mola hakkından harcanan, kapanmış molaların toplamı (sn); ders bitince [Oturum.molaSn] olur. */
    val harcananMolaSn: Long = 0,
) {
    val calisiyor get() = evre != Evre.DURUYOR

    fun hedefSn(): Long = ders?.planSn?.takeIf { it > 0 } ?: VARSAYILAN_HEDEF_SN

    /** Net çalışma süresi (sn). */
    fun gecenSn(simdi: OffsetDateTime): Long {
        val kapali = araliklar.sumOf { it.sureSn }
        val acik = acikBasi?.let { maxOf(0L, Duration.between(it, simdi).seconds) } ?: 0L
        return kapali + acik
    }

    /** Bu dersin [simdi]'ye dek çalışma aralıkları (açık aralık dahil; tahmini mola kazancı için). */
    fun calismaAraliklari(simdi: OffsetDateTime): List<Aralik> {
        val b = acikBasi ?: return araliklar
        return if (b.isBefore(simdi)) araliklar + Aralik(b, simdi) else araliklar
    }

    /** Süren molanın uzunluğu: mola hakkından kullanılıyorsa o süre, değilse kısa mola ([MOLA_SN]). */
    fun molaUzunluguSn(): Long = bakiyeMolaSn ?: MOLA_SN

    fun molaKalanSn(simdi: OffsetDateTime): Long {
        val b = molaBasi ?: return 0
        val u = molaUzunluguSn()
        // Saat geri alınırsa (simdi < başı) kalan mola süresini aşmasın: 0..uzunluk arasında tutulur.
        return (u - Duration.between(b, simdi).seconds).coerceIn(0L, u)
    }

    /** Süren molada [an]'a dek mola hakkından kullanılan süre (sn): 0..uzunluk; kısa molada 0. */
    private fun surenBakiyeMolasiSn(an: OffsetDateTime): Long {
        val u = bakiyeMolaSn ?: return 0
        val b = molaBasi ?: return 0
        return Duration.between(b, an).seconds.coerceIn(0L, u)
    }

    /** Bu derste mola hakkından kullanılan toplam süre (sn; süren mola dahil, [simdi]'ye dek). Mola kartı düşer. */
    fun kullanilanMolaSn(simdi: OffsetDateTime): Long =
        harcananMolaSn + (if (evre == Evre.MOLA) surenBakiyeMolasiSn(simdi) else 0L)

    /** Mola kapanırken ([an]) mola hakkından kullanılan kısım harcanana eklenir. */
    private fun harcanan(an: OffsetDateTime): Long = harcananMolaSn + surenBakiyeMolasiSn(an)

    // --- Geçişler (geçersiz geçişte durum aynen döner)

    fun basla(ders: Ders, uuid: String, simdi: OffsetDateTime): Sayac =
        if (evre != Evre.DURUYOR) this
        else Sayac(Evre.CALISIYOR, ders, uuid, simdi, emptyList(), acikBasi = simdi)

    /*
     * Geçişler saati hiçbir zaman oturumda kayıtlı son andan ([sonAn]) geriye götürmez (20 Aralık düzeltmesi). Uygulama
     * süreci ölüp yeniden açılınca sayacın saati yeniden çapalanır; yeni çapa eskisinden geride kalırsa Devam'ın açtığı
     * aralık öncekilerle üst üste biniyordu ve Durdur'da oturumun TAMAMI sessizce atılıyordu ("Geri al" çıkıp süre
     * kayboluyordu).
     */
    fun duraklat(simdiHam: OffsetDateTime): Sayac {
        if (evre != Evre.CALISIYOR) return this
        val simdi = ileri(simdiHam)
        return copy(evre = Evre.DURAKLATILDI, araliklar = aralikKapat(simdi), acikBasi = null)
    }

    fun devam(simdiHam: OffsetDateTime): Sayac =
        if (evre != Evre.DURAKLATILDI) this else copy(evre = Evre.CALISIYOR, acikBasi = ileri(simdiHam), molaBitti = false)

    /**
     * Mola başlar. [kalanHakSn] (mola hakkından kalan, sn) en az [EN_AZ_BAKIYE_MOLASI_SN] ise "Mola kullan": sayaç bu
     * süreden geriye sayar (en çok [EN_COK_BAKIYE_MOLASI_SN]) ve kullanılan kısım haktan düşer. Yoksa (null, az ya da
     * eksi) eskisi gibi kısa mola ([MOLA_SN]).
     */
    fun molaVer(simdiHam: OffsetDateTime, kalanHakSn: Long? = null): Sayac {
        if (evre != Evre.CALISIYOR && evre != Evre.DURAKLATILDI) return this
        val simdi = ileri(simdiHam)
        val araliklar = aralikKapat(simdi)
        // Hiç çalışılmadan kullanılan hak PC'ye gidemezdi (çalışmasız ders kaydedilmez, mola düşülmezdi): kısa mola.
        val hak = kalanHakSn?.takeIf { it >= EN_AZ_BAKIYE_MOLASI_SN && araliklar.sumOf { a -> a.sureSn } >= 1L }
            ?.coerceAtMost(EN_COK_BAKIYE_MOLASI_SN)
        return copy(evre = Evre.MOLA, araliklar = araliklar, acikBasi = null, molaBasi = simdi, molaBitti = false,
            bakiyeMolaSn = hak)
    }

    /** Mola süresi doldu: çalışmaya değil DURAKLATILDI'ya geçer (kullanıcı yokken geçen süre çalışma sayılmaz). */
    fun molaSuresiDoldu(): Sayac =
        if (evre != Evre.MOLA) this
        else copy(evre = Evre.DURAKLATILDI, molaBasi = null, acikBasi = null, molaBitti = true,
            harcananMolaSn = harcananMolaSn + (bakiyeMolaSn ?: 0L), bakiyeMolaSn = null)

    fun molayiBitir(simdi: OffsetDateTime): Sayac =
        if (evre != Evre.MOLA) this
        else copy(evre = Evre.CALISIYOR, molaBasi = null, acikBasi = ileri(simdi), harcananMolaSn = harcanan(simdi),
            bakiyeMolaSn = null)

    /** [simdi] oturumda kayıtlı son andan gerideyse son an (saat geri gitse de aralıklar sıralı ve ayrık kalır). */
    private fun ileri(simdi: OffsetDateTime): OffsetDateTime = sonAn()?.takeIf { it.isAfter(simdi) } ?: simdi

    /**
     * Uygulama ders sürerken kullanıcı tarafından durduruldu ([an]: durduğu an): çalışma o anda duraklar, molada ise
     * mola orada biter ve sayaç DURAKLATILDI'da bekler (arada geçen süre çalışma sayılmaz). Diğer evrelerde aynen.
     */
    fun kapanistaDuraklat(an: OffsetDateTime): Sayac = when (evre) {
        Evre.CALISIYOR -> duraklat(an)
        Evre.MOLA -> copy(evre = Evre.DURAKLATILDI, molaBasi = null, acikBasi = null, molaBitti = false,
            harcananMolaSn = harcanan(an), bakiyeMolaSn = null)
        else -> this
    }

    /**
     * Oturumu bitirir. Dönen oturum biçim kurallarına ([oturumBicimHatasi]) uymuyorsa (ör. hiç çalışılmadı) null:
     * kaydedilmez, kullanıcıya hata gösterilmez. Aralık sayısı burada sınırlanmaz (B7): PC'nin 500 aralık sınırını
     * aşan ders gönderimde parçalara bölünür.
     */
    fun bitir(simdiHam: OffsetDateTime): Pair<Sayac, Oturum?> {
        if (evre == Evre.DURUYOR) return this to null
        // Saat geri gittiyse (NTP/elle/saat dilimi) bitiş, kaydedilmiş son andan önceye düşmesin: kapalı aralıklar
        // korunur, geri giden açık aralık boş sayılır (oturum PC kurallarına uyar, çalışılan süre kaybolmaz).
        val simdi = ileri(simdiHam)
        val bas = basladi ?: simdi
        // Eski sürümün (ya da geri giden saatin) bıraktığı bozuk aralıklar oturumu attırmasın: onarılır (sıralanır,
        // oturum sınırına kırpılır, üst üste binenler birleşir). Çalışılan süre kaybolmaz, iki kez de sayılmaz.
        val a = araliklariOnar(aralikKapat(simdi), bas, simdi)
        val d = ders ?: return Sayac() to null
        val o = Oturum(
            uuid = uuid ?: return Sayac() to null,
            dersId = d.id,
            basladi = bas,
            bitti = simdi,
            netSn = a.sumOf { it.sureSn },
            araliklar = a,
            // Ders molada bittiyse süren molanın kullanılan kısmı da sayılır.
            molaSn = if (evre == Evre.MOLA) harcanan(simdi) else harcananMolaSn,
        )
        // Ders seçimi kalsın: Duruyor hâlinde teker aynı derste açılır.
        return Sayac(ders = d) to (if (oturumBicimHatasi(o) == null) o else null)
    }

    /** Bu oturumda kaydedilmiş en geç an (başlangıç, aralık bitişleri, açık aralık/mola başı). */
    fun sonAn(): OffsetDateTime? =
        (listOfNotNull(basladi, acikBasi, molaBasi) + araliklar.map { it.bitti }).maxOrNull()

    /** MOLA evresinde molanın kendiliğinden bittiği an (başı + mola uzunluğu); [simdi] ona ulaşmadıysa null. */
    fun molaBitisi(simdi: OffsetDateTime): OffsetDateTime? {
        if (evre != Evre.MOLA) return null
        val son = (molaBasi ?: return null).plusSeconds(molaUzunluguSn())
        return if (simdi.isBefore(son)) null else son
    }

    private fun aralikKapat(simdi: OffsetDateTime): List<Aralik> {
        val b = acikBasi ?: return araliklar
        // Sıfır uzunluklu aralık PC'de geçersiz: atlanır.
        return if (b.isBefore(simdi)) araliklar + Aralik(b, simdi) else araliklar
    }
}

/** Halka + orta + durum satırı + tuşlar için türetilmiş görünüm (spec-T1 §7 tablo). */
data class SayacGorunumu(
    val halka: HalkaTuru,
    /** Ana yay doluluğu 0..1. */
    val oran: Float,
    /** Hedef aşıldıysa ikinci ince turun doluluğu 0..1, yoksa 0. */
    val asimOrani: Float,
    val sure: String?,
    val sureAlt: String?,
    val durumNokta: HalkaTuru?,
    val durumAd: String?,
    val durumEk: String?,
    val tuslar: List<SayacTusu>,
)

enum class HalkaTuru { BOS, CALISMA, DONUK, MOLA }

enum class SayacTusu { BASLAT, DURAKLAT, DEVAM, MOLA, MOLAYI_BITIR, DURDUR }

fun Sayac.gorunum(simdi: OffsetDateTime): SayacGorunumu {
    val ad = ders?.ad ?: ""
    return when (evre) {
        Evre.DURUYOR -> SayacGorunumu(HalkaTuru.BOS, 0f, 0f, null, null, null, null, null, listOf(SayacTusu.BASLAT))
        Evre.CALISIYOR, Evre.DURAKLATILDI -> {
            val g = gecenSn(simdi)
            val h = hedefSn()
            val asti = g > h
            val donuk = evre == Evre.DURAKLATILDI
            SayacGorunumu(
                halka = if (donuk) HalkaTuru.DONUK else HalkaTuru.CALISMA,
                oran = if (asti) 1f else (g.toFloat() / h).coerceIn(0f, 1f),
                asimOrani = if (asti) ((g - h).toFloat() / h).coerceIn(0f, 1f) else 0f,
                sure = sayacMetni(g),
                sureAlt = "/ ${h / 60} dk",
                durumNokta = if (donuk) HalkaTuru.DONUK else HalkaTuru.CALISMA,
                durumAd = if (donuk && molaBitti) "Mola bitti" else ad,
                durumEk = when {
                    donuk && molaBitti -> "devam edelim mi?"
                    donuk -> "duraklatıldı"
                    asti -> "hedef aşıldı"
                    else -> "çalışılıyor"
                },
                tuslar = if (donuk) listOf(SayacTusu.DEVAM, SayacTusu.MOLA, SayacTusu.DURDUR)
                else listOf(SayacTusu.DURAKLAT, SayacTusu.MOLA, SayacTusu.DURDUR),
            )
        }
        Evre.MOLA -> {
            val kalan = molaKalanSn(simdi)
            val uzunluk = molaUzunluguSn()
            SayacGorunumu(
                halka = HalkaTuru.MOLA,
                oran = (kalan.toFloat() / uzunluk).coerceIn(0f, 1f),
                asimOrani = 0f,
                sure = sayacMetni(kalan),
                sureAlt = if (bakiyeMolaSn != null) "mola hakkından · ${(uzunluk + 59) / 60} dk" else "mola · ${MOLA_SN / 60} dk",
                durumNokta = HalkaTuru.MOLA,
                durumAd = "Molada",
                durumEk = "sonra $ad",
                tuslar = listOf(SayacTusu.MOLAYI_BITIR, SayacTusu.DURDUR),
            )
        }
    }
}

/**
 * Çalışma aralıklarını PC kurallarına ([com.opus.sayac.veri.oturumHatasi]) uyar hâle getirir: [bas]..[bit] dışına taşan kısım kırpılır,
 * boş aralık atılır, sıralanır, üst üste binen aralıklar birleşir. Toplam süre hiçbir zaman artmaz
 * (çakışan saniyeler bir kez sayılır). Geçerli liste aynen döner.
 */
fun araliklariOnar(araliklar: List<Aralik>, bas: OffsetDateTime, bit: OffsetDateTime): List<Aralik> {
    val sirali = araliklar.mapNotNull { r ->
        val b = if (r.basladi.isBefore(bas)) bas else r.basladi
        val e = if (r.bitti.isAfter(bit)) bit else r.bitti
        if (b.isBefore(e)) Aralik(b, e) else null
    }.sortedBy { it.basladi.toInstant() }
    val sonuc = ArrayList<Aralik>(sirali.size)
    for (r in sirali) {
        val son = sonuc.lastOrNull()
        if (son != null && r.basladi.isBefore(son.bitti)) {
            if (r.bitti.isAfter(son.bitti)) sonuc[sonuc.size - 1] = Aralik(son.basladi, r.bitti)
        } else sonuc += r
    }
    return sonuc
}
