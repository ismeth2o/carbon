package com.opus.sayac.ui.istatistik

import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.pcOzetindeYok
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.GecmisGun
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.PcGecmisi
import com.opus.sayac.veri.oturumGunu
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit
import java.util.TreeMap
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.sqrt

/*
 * İstatistik sekmesi için saf hesaplar: PC İstatistik sayfasının (ui/pages/stats_page.py, services/stats_service.py)
 * telefona uyarlanmışı. Android'e bağımlı değil; JVM birim testleri koşar.
 *
 * Kaynaklar ve çift sayım kuralı:
 *  - PC ders geçmişi ([PcGecmisi], `/v2/gecmis`): günlük ders süreleri, saat dağılımı, bloklar, telefondan gelen pay
 *    (`t`). PC'ye ulaşmış telefon oturumları bunun İÇİNDEDİR.
 *  - Telefon oturumları: yalnız PC verisinde OLMAYANLAR eklenir (gönderilmemiş ya da o günün PC verisi oturum
 *    bitmeden çekilmiş; [PcGecmisi.alindi]). Gün = oturumun başladığı PC mantıksal günü ([oturumGunu]).
 *  - Bugün, PC'nin canlı özeti (`/v2/durum`) varken ana sayfanın kuralıyla (gunOzeti) hesaplanır; o özetin PC
 *    mantıksal gününe ait geçmiş günü kullanılmaz (aynı süre iki kez sayılmaz).
 */

enum class Donem(val ad: String, val uzunAd: String) {
    BUGUN("Bugün", "Bugün"),
    YEDI("7 gün", "Son 7 gün"),
    OTUZ("30 gün", "Son 30 gün"),
    AY("Bu ay", "Bu ay"),
    TUMU("Tümü", "Tüm zamanlar"),
}

/** Dönemin günleri (dahil), PC stats_service ile aynı. Tümü: ilk..son veri günü; veri yoksa bugün. */
fun donemAraligi(d: Donem, bugun: LocalDate, veriGunleri: Collection<LocalDate> = emptyList()): Pair<LocalDate, LocalDate> =
    when (d) {
        Donem.BUGUN -> bugun to bugun
        Donem.YEDI -> bugun.minusDays(6) to bugun
        Donem.OTUZ -> bugun.minusDays(29) to bugun
        Donem.AY -> bugun.withDayOfMonth(1) to bugun
        Donem.TUMU -> if (veriGunleri.isEmpty()) bugun to bugun else veriGunleri.min() to veriGunleri.max()
    }

/** Süren telefon dersi. [gun]: başladığı mantıksal gün (Ana sayfa toplamıyla aynı kural); null: bugün. */
data class SurenPay(val dersId: Long, val sn: Long, val gun: LocalDate? = null)

/** Ders bazlı detay (PC "Ders bazlı detay" tablosu): toplam, çalışılan gün, günlük ortalama, dönem içi pay. */
data class DersPayi(val id: Long, val ad: String, val renk: String, val sn: Long, val gun: Int = 0, val ortSn: Long = 0,
                    val yuzde: Double = 0.0)

/** Alan grafiğinin bir katmanı (bir ders ya da "Diğer"); [renk] null: ikincil renk ("Diğer"/bilinmeyen). */
data class Katman(val ad: String, val renk: String?, val sn: List<Long>)

enum class GrafikKipi { SAATLIK, GUNLUK, HAFTALIK }

/**
 * Çalışma yoğunluğu grafiği (PC `_saatlik_model` / `_gunluk_model`). [etiketler] x ekseni, [basliklar] ipucu başlığı.
 * [hedefSn] 0: hedef çizgisi yok. [sonuVurgula]: son nokta bugün (etiketi vurgulu).
 */
data class AlanVerisi(
    val kip: GrafikKipi,
    val etiketler: List<String>,
    val basliklar: List<String>,
    val toplam: List<Long>,
    val katmanlar: List<Katman>,
    val hedefSn: Long = 0,
    val hedefAdi: String = "Hedef",
    val sonuVurgula: Boolean = false,
) {
    val bos: Boolean get() = toplam.all { it <= 0 }
}

data class EnUzunGun(val gun: LocalDate, val sn: Long)

/** PC blok istatistiği (aynı dersin arası ≤ 2 dk oturumları tek blok): sayı, medyan, en uzun, uzunluk dağılımı. */
data class BlokOzeti(val sayi: Int, val medyanSn: Long, val enUzunSn: Long, val dagilim: List<Pair<String, Int>>)

data class IstatistikOzeti(
    val donem: Donem,
    val bas: LocalDate,
    val bit: LocalDate,
    val toplamSn: Long,
    val pcSn: Long,
    val telefonSn: Long,
    /** PC verisi var (bugünün canlı özeti ya da geçmiş). */
    val pcVar: Boolean,
    /** PC geçmişi hiç gelmedi: Bugün dışı dönemlerde PC payı yalnız bugünü içerir. */
    val pcYalnizBugun: Boolean,
    val calisilanGun: Int,
    /** Dönemin takvim günü sayısı (hedef oranının paydası). */
    val gunSayisi: Int,
    /** Çalışılan günlerin ortalaması (PC: takvim gününe değil). */
    val gunlukOrtSn: Long,
    val enUzunGun: EnUzunGun?,
    /** Günlük hedef (PC'den; bilinmiyorsa 0). */
    val hedefSn: Long,
    /** min(100, toplam / (hedef × gün sayısı)); hedef yoksa 0. */
    val hedefYuzde: Int,
    /** Dönemin ders dağılımı, çoktan aza; süresi 0 olanlar yok. */
    val dersler: List<DersPayi>,
    val grafik: AlanVerisi,
    /** Dönemin saat dağılımı (24 eleman, sn; dizin = gerçek saat). */
    val saatlik: List<Long>,
    val bloklar: BlokOzeti,
    /** Herhangi bir günde (dönem dışı da) kayıt var. */
    val kayitVar: Boolean,
    /** Bugün döneminde geçmiş bir gün gösteriliyorsa onun etiketi ("Dün", "Çarşamba"); bugün için null. */
    val gecmisGunAdi: String? = null,
) {
    /** Kart başlıklarında dönemin adı: geçmiş günde "Dün"/gün adı, yoksa dönemin uzun adı. */
    val donemEtiketi: String get() = gecmisGunAdi ?: donem.uzunAd
    val enCokDers: DersPayi? get() = dersler.firstOrNull { it.id != DIGER_ID }
}

/** Hiçbir günde veri yok: destekleyici boş durum gösterilir. */
val IstatistikOzeti.hicKayitYok: Boolean get() = !kayitVar

internal const val DIGER_ID = Long.MIN_VALUE
private const val ENCOK_KATMAN = 6
/** PC kapanis_servisi.BLOK_ARA_SN: aynı dersin bu kadar yakın oturumları tek blok. */
const val BLOK_ARA_SN = 120L
/** Tüm zamanlar bu kadar günden uzunsa grafik haftalık toplar (PC). */
private const val HAFTALIK_ESIK_GUN = 60
private val BLOK_DILIMLERI = listOf("< 25 dk" to 25 * 60L, "25–50 dk" to 50 * 60L, "50–90 dk" to 90 * 60L, "90 dk +" to Long.MAX_VALUE)

/** Bir günün birleşik verisi. */
private class Gun {
    val ders = HashMap<Long, Long>()
    var pcSn = 0L
    var telSn = 0L
    val saat = DoubleArray(24)
    /** [saat]'in ders kırılımı; dersi bilinmeyen saat (eski PC verisi) [DIGER_ID] altında. */
    val saatDers = HashMap<Long, DoubleArray>()
    val bloklar = ArrayList<Long>()
    val toplam: Long get() = pcSn + telSn

    fun saatEkle(id: Long, dagilim: DoubleArray) {
        val d = saatDers.getOrPut(id) { DoubleArray(24) }
        dagilim.forEachIndexed { i, v -> saat[i] += v; d[i] += v }
    }

    /** PC geçmiş gününün saatleri: ders kırılımı varsa derslere, yoksa (tek ders dışında) "Diğer"e. */
    fun pcSaatEkle(h: GecmisGun) {
        val dk = h.dersSaatSn.filterValues { it.size == 24 }
        val toplam = DoubleArray(24) { h.saatSn[it].toDouble() }
        if (dk.isNotEmpty()) {
            dk.forEach { (id, l) -> saatEkle(id, DoubleArray(24) { l[it].toDouble() }) }
            // ders dakikaları yuvarlanmış: toplamla aradaki (birkaç dk) fark ayrı katman olmasın, yalnız toplama
            val kalan = DoubleArray(24) { maxOf(0.0, toplam[it] - dk.values.sumOf { l -> l[it] }) }
            val esik = 60.0 * dk.size
            kalan.forEachIndexed { i, v -> if (v > esik) saatEkle(DIGER_ID, DoubleArray(24) { j -> if (j == i) v else 0.0 }) else saat[i] += v }
        } else {
            val tekDers = h.dersSn.filterValues { it > 0 }.keys.singleOrNull()
            saatEkle(tekDers ?: DIGER_ID, toplam)
        }
    }
}

/**
 * Dönem özeti. [oturumlar]: telefondaki tüm oturumlar (depo; gönderilmişler 35 gün); [gonderilmemisUuid]: PC'ye
 * henüz gitmemişler; [gecmis]: PC ders geçmişi (yoksa boş: yalnız telefon + bugünün PC özeti). [bugun]: MANTIKSAL gün
 * (gün başlangıcı 04:00; Ana sayfadaki "Bugün" ile aynı), gece yarısından sonra da dünün tarihi olabilir.
 */
fun istatistikOzeti(
    donem: Donem,
    bugun: LocalDate,
    pc: PcDurumu?,
    dersler: List<Ders>,
    oturumlar: List<Oturum>,
    gonderilmemisUuid: Set<String>,
    surenDers: SurenPay?,
    gecmis: PcGecmisi = PcGecmisi(),
    /** PC geçmişinde günlük hedef yoksa kullanılacak hedef (geçmiş gün gösterilirken PC'nin canlı özeti verilmez). */
    hedefYedekSn: Long = 0L,
    /** Şu an (süren oturumun saat grafiğine girmesi için); null: süren oturum yalnız toplamlara girer. */
    simdi: OffsetDateTime? = null,
): IstatistikOzeti {
    // PC'nin canlı özeti PC'nin mantıksal gününe aittir (gün 04:00'te döner): gece 00:00-04:00 arası alınan özet DÜNÜN
    // özetidir, "bugün"e yazılırsa bugün dünün aynısı görünür (dün de geçmişten aynı sayılarla gelir).
    val pcBugun = pc?.takeIf { gecmis.pcGunu(it.simdi) == bugun }
    val canliPcGunu = pcBugun?.let { gecmis.pcGunu(it.simdi) }

    // Gün başlangıcını aşan süren ders başladığı günündür: durdurulunca da o güne yazılır.
    val suren = surenDers?.takeIf { it.gun == null || it.gun == bugun }

    /** Telefon oturumu PC verisinde mi (o zaman PC tarafından sayılır)? */
    fun pcde(o: Oturum): Boolean {
        if (o.uuid in gonderilmemisUuid || o.redNedeni != null) return false   // PC reddetti: PC verisinde yok
        val pcGun = gecmis.pcGunu(o.basladi)
        if (pcBugun != null && pcGun == canliPcGunu) return !pcOzetindeYok(o, gonderilmemisUuid, pcBugun)
        val alindi = gecmis.alindi(pcGun) ?: return false
        return !o.bitti.isAfter(alindi)
    }

    val gunler = TreeMap<LocalDate, Gun>()
    fun gun(g: LocalDate) = gunler.getOrPut(g) { Gun() }

    // 1) PC geçmişi (canlı özetin günü hariç; o gün aşağıda "bugün" olarak gelir).
    for ((g, h) in gecmis.gunler) {
        if (g.isAfter(bugun) || g == canliPcGunu || (g == bugun && pcBugun != null)) continue
        val x = gun(g)
        h.dersSn.forEach { (id, sn) -> if (sn > 0) x.ders.merge(id, sn, Long::plus) }
        val tel = h.telefonSn.coerceIn(0, h.toplamSn)
        x.telSn += tel
        x.pcSn += h.toplamSn - tel
        x.pcSaatEkle(h)
        h.bloklarSn.filter { it > 0 }.forEach { x.bloklar += it }
    }

    // 2) PC verisinde olmayan telefon oturumları (bugün canlı özet varsa aşağıda gunOzeti kuralıyla).
    val yerelEk = HashMap<LocalDate, MutableList<Oturum>>()
    for (o in oturumlar) {
        val g = oturumGunu(o, gecmis.gunBaslangicSaati)       // bulgu 9: PC geçmişiyle aynı mantıksal gün
        if (g.isAfter(bugun) || (g == bugun && pcBugun != null) || pcde(o)) continue
        val x = gun(g)
        x.ders.merge(o.dersId, o.netSn, Long::plus)
        x.telSn += o.netSn
        x.saatEkle(o.dersId, saatleriDagit(o))
        yerelEk.getOrPut(g) { ArrayList() } += o
    }
    yerelEk.forEach { (g, l) -> gun(g).bloklar += yerelBloklar(l) }
    if (suren == null && surenDers != null && surenDers.sn > 0 && surenDers.gun?.isBefore(bugun) == true) {
        val x = gun(surenDers.gun)
        x.ders.merge(surenDers.dersId, surenDers.sn, Long::plus)
        x.telSn += surenDers.sn
    }

    // 3) Bugün.
    if (pcBugun != null) {
        val x = gun(bugun)
        val oz = gunOzeti(bugun, pcBugun, oturumlar, gonderilmemisUuid, suren?.sn ?: 0L, gunBaslangicSaati = gecmis.gunBaslangicSaati)
        val bugunku = oturumlar.filter { oturumGunu(it, gecmis.gunBaslangicSaati) == bugun }
        val disarida = bugunku.filter { pcOzetindeYok(it, gonderilmemisUuid, pcBugun) }
        pcBugun.bugun.dersler.forEach { if (it.sn > 0) x.ders.merge(it.id, it.sn, Long::plus) }
        disarida.forEach { x.ders.merge(it.dersId, it.netSn, Long::plus) }
        if (suren != null && suren.sn > 0) x.ders.merge(suren.dersId, suren.sn, Long::plus)
        if (suren != null) surenSaatleri(suren, simdi)?.let { x.saatEkle(suren.dersId, it) }
        // PC toplamı ders listesinden büyükse (listede olmayan ders) fark "Diğer"e.
        val dersToplami = x.ders.values.sum()
        if (oz.toplamSn > dersToplami) x.ders.merge(DIGER_ID, oz.toplamSn - dersToplami, Long::plus)
        x.pcSn = oz.pcSn
        x.telSn = oz.telefonSn
        // Saat dağılımı ve bloklar: canlı günün PC geçmişi (her eşitlemede tazelenir) + PC'de olmayan telefon oturumları.
        gecmis.gunler[canliPcGunu]?.let { h ->
            x.pcSaatEkle(h)
            h.bloklarSn.filter { it > 0 }.forEach { x.bloklar += it }
        }
        disarida.forEach { o -> x.saatEkle(o.dersId, saatleriDagit(o)) }
        x.bloklar += yerelBloklar(disarida)
    } else if (suren != null && suren.sn > 0) {
        val x = gun(bugun)
        x.ders.merge(suren.dersId, suren.sn, Long::plus)
        x.telSn += suren.sn
        surenSaatleri(suren, simdi)?.let { x.saatEkle(suren.dersId, it) }
    }

    // Ad/renk: PC geçmişi, PC'nin bugünkü listeleri, sonra telefondaki ders listesi (en günceli).
    val adRenk = HashMap<Long, Pair<String, String>>()
    gecmis.dersler.forEach { adRenk[it.id] = it.ad to it.renk }
    pcBugun?.dersler?.forEach { adRenk[it.id] = it.ad to it.renk }
    pcBugun?.bugun?.dersler?.forEach { adRenk[it.id] = it.ad to it.renk }
    dersler.forEach { adRenk[it.id] = it.ad to it.renk }
    fun ad(id: Long) = if (id == DIGER_ID) "Diğer" else adRenk[id]?.first?.takeIf { it.isNotBlank() } ?: "Ders"
    fun renk(id: Long) = if (id == DIGER_ID) "" else adRenk[id]?.second ?: ""

    // Dönem
    val veriGunleri = gunler.filter { it.value.toplam > 0 }.keys
    val (bas, bit) = donemAraligi(donem, bugun, veriGunleri)
    val gunSayisi = (ChronoUnit.DAYS.between(bas, bit) + 1).toInt()
    val donemGunleri = generateSequence(bas) { it.plusDays(1) }.take(gunSayisi).toList()
    fun toplamOf(g: LocalDate) = gunler[g]?.toplam ?: 0L

    val toplam = donemGunleri.sumOf { toplamOf(it) }
    val tel = minOf(toplam, donemGunleri.sumOf { gunler[it]?.telSn ?: 0L })
    val calisilan = donemGunleri.count { toplamOf(it) > 0 }
    // PC: max(daily.items()) ilk en büyüğü verir; telefonda en erken en uzun gün.
    val enUzun = donemGunleri.filter { toplamOf(it) > 0 }.maxByOrNull { toplamOf(it) }?.let { EnUzunGun(it, toplamOf(it)) }
    // Geçmişte o günün hedefi kayıtlı değilse bugünkü hedef kullanılır (yaklaşık; hedef sonradan değişmiş olabilir).
    val hedef = gecmis.gunlukHedefSn ?: pcBugun?.bugun?.hedefSn ?: hedefYedekSn
    val hedefYuzde = if (hedef > 0) minOf(100L, Math.round(toplam * 100.0 / (hedef * gunSayisi))).toInt() else 0

    // Ders bazlı detay
    val dersSn = HashMap<Long, Long>()
    val dersGun = HashMap<Long, Int>()
    donemGunleri.forEach { g ->
        gunler[g]?.ders?.forEach { (id, sn) ->
            if (sn > 0) { dersSn.merge(id, sn, Long::plus); dersGun.merge(id, 1, Int::plus) }
        }
    }
    val dersToplam = dersSn.values.sum().toDouble()
    val dersPaylari = dersSn.map { (id, sn) ->
        val n = dersGun[id] ?: 1
        DersPayi(id, ad(id), renk(id), sn, n, sn / n, if (dersToplam > 0) sn * 100.0 / dersToplam else 0.0)
    }.sortedWith(compareBy<DersPayi> { it.id == DIGER_ID }.thenByDescending { it.sn }.thenBy { it.ad })

    // Saat dağılımı ve bloklar
    val saatlik = DoubleArray(24)
    val saatlikDers = HashMap<Long, DoubleArray>()
    val bloklar = ArrayList<Long>()
    donemGunleri.forEach { g ->
        gunler[g]?.let { x ->
            x.saat.forEachIndexed { i, v -> saatlik[i] += v }
            x.saatDers.forEach { (id, d) -> saatlikDers.getOrPut(id) { DoubleArray(24) }.let { t -> d.forEachIndexed { i, v -> t[i] += v } } }
            bloklar += x.bloklar
        }
    }

    val grafik = when {
        donem == Donem.BUGUN -> saatlikGrafik(saatlik.map { Math.round(it) },
            (0 until 24).map { h -> saatlikDers.mapValues { Math.round(it.value[h]) }.filterValues { it > 0 } }, ::ad, ::renk)
        donem == Donem.TUMU && gunSayisi > HAFTALIK_ESIK_GUN -> haftalikGrafik(donemGunleri, gunler, ::ad, ::renk, hedef)
        else -> gunlukGrafik(donemGunleri, gunler, ::ad, ::renk, hedef, sonuBugun = bit == bugun)
    }

    return IstatistikOzeti(
        donem = donem, bas = bas, bit = bit,
        toplamSn = toplam,
        pcSn = toplam - tel,
        telefonSn = tel,
        pcVar = pcBugun != null || !gecmis.bos,
        pcYalnizBugun = pcBugun != null && gecmis.bos && donem != Donem.BUGUN,
        calisilanGun = calisilan,
        gunSayisi = gunSayisi,
        gunlukOrtSn = if (calisilan > 0) toplam / calisilan else 0L,
        enUzunGun = enUzun,
        hedefSn = hedef,
        hedefYuzde = hedefYuzde,
        dersler = dersPaylari,
        grafik = grafik,
        saatlik = saatlik.map { Math.round(it) },
        bloklar = blokOzeti(bloklar),
        kayitVar = veriGunleri.isNotEmpty(),
    )
}

// ---------------------------------------------------------------- PC kurallarının aynası

/**
 * PC `saatleri_dagit`: oturumun NET süresini başladığı günün 24 saatine duvar saati kesişimiyle orantılı dağıtır.
 * Toplam her zaman net süreye eşittir; gece yarısını aşan kısım 23:00'a eklenir; bitiş yoksa/öncesiyse başlangıç saatine.
 */
fun saatleriDagit(o: Oturum): DoubleArray {
    val sonuc = DoubleArray(24)
    if (o.netSn <= 0) return sonuc
    val bas = o.basladi.toLocalDateTime()
    val bit = o.bitti.atZoneSameInstant(o.basladi.offset).toLocalDateTime()
    if (!bit.isAfter(bas)) { sonuc[bas.hour] = o.netSn.toDouble(); return sonuc }
    val gunSonu = bas.toLocalDate().plusDays(1).atStartOfDay()
    val agirlik = DoubleArray(24)
    var imlec = bas
    val sinir = minOf(bit, gunSonu)
    while (imlec.isBefore(sinir)) {
        val saatSonu = imlec.truncatedTo(ChronoUnit.HOURS).plusHours(1)
        val parcaSonu = minOf(saatSonu, sinir)
        agirlik[imlec.hour] += saniye(imlec, parcaSonu)
        imlec = parcaSonu
    }
    if (bit.isAfter(gunSonu)) agirlik[23] += saniye(gunSonu, bit)
    val toplam = agirlik.sum()
    if (toplam <= 0) { sonuc[bas.hour] = o.netSn.toDouble(); return sonuc }
    for (i in 0 until 24) sonuc[i] = o.netSn * agirlik[i] / toplam
    return sonuc
}

/** Süren oturumun saat dağılımı: şu andan geriye net süre kadar (molalar bilinmez; yaklaşık). */
private fun surenSaatleri(s: SurenPay, simdi: OffsetDateTime?): DoubleArray? {
    if (s.sn <= 0 || simdi == null) return null
    return saatleriDagit(Oturum("", s.dersId, simdi.minusSeconds(s.sn), simdi, s.sn, emptyList()))
}

private fun saniye(a: LocalDateTime, b: LocalDateTime): Double = Duration.between(a, b).toMillis() / 1000.0

/** PC `KapanisServisi.bloklar`: zamana göre sıralı oturumlardan aynı dersin arası ≤ [BLOK_ARA_SN] olanlar birleşir. */
fun yerelBloklar(oturumlar: List<Oturum>): List<Long> {
    val sonuc = ArrayList<Long>()
    var sonDers: Long? = null
    var sonBit: java.time.Instant? = null
    for (o in oturumlar.sortedBy { it.basladi.toInstant() }) {
        val bas = o.basladi.toInstant()
        val ara = sonBit?.let { Duration.between(it, bas).seconds }
        if (sonDers == o.dersId && ara != null && ara in 0..BLOK_ARA_SN) {
            sonuc[sonuc.size - 1] += o.netSn
            if (o.bitti.toInstant().isAfter(sonBit)) sonBit = o.bitti.toInstant()
        } else {
            sonuc += o.netSn
            sonDers = o.dersId
            sonBit = o.bitti.toInstant()
        }
    }
    return sonuc.filter { it > 0 }
}

/** PC `get_block_stats`: sayı + medyan (statistics.median, tam sayıya kesilir) + en uzun + uzunluk dağılımı. */
fun blokOzeti(sureler: List<Long>): BlokOzeti {
    val l = sureler.filter { it > 0 }.sorted()
    val medyan = when {
        l.isEmpty() -> 0L
        l.size % 2 == 1 -> l[l.size / 2]
        else -> (l[l.size / 2 - 1] + l[l.size / 2]) / 2
    }
    val dagilim = BLOK_DILIMLERI.mapIndexed { i, (ad, ust) ->
        val alt = if (i == 0) 0L else BLOK_DILIMLERI[i - 1].second
        ad to l.count { it >= alt && it < ust }
    }
    return BlokOzeti(l.size, medyan, l.lastOrNull() ?: 0L, dagilim)
}

// ---------------------------------------------------------------- grafik modelleri (PC stats_page.py)

/** Eski PC verisinde ders ayrımı bilinmeyen gün için tek katmanın adı (tek renk çizilir). */
const val TOPLAM_KATMANI = "Toplam"

/** Grafik yalnız ders ayrımı bilinmeyen toplamı mı gösteriyor? */
val AlanVerisi.yalnizToplam: Boolean get() = katmanlar.size == 1 && katmanlar[0].ad == TOPLAM_KATMANI && katmanlar[0].renk == null

/**
 * Bugün, saat bazında: etkin saatlerin bir öncesi..bir sonrası, en az 8 saat (PC `_saatlik_model`). [saatDers]: 24 saat
 * için ders -> sn; ders katmanları haftalık/aylık grafikle aynı kuralla (ENCOK_KATMAN, "Diğer"). Hiç ders ayrımı yoksa
 * (yalnız eski PC verisi) tek "Toplam" katmanı.
 */
fun saatlikGrafik(
    saatSn: List<Long>,
    saatDers: List<Map<Long, Long>> = emptyList(),
    ad: (Long) -> String = { "Ders" },
    renk: (Long) -> String = { "" },
): AlanVerisi {
    val etkin = saatSn.indices.filter { saatSn[it] > 0 }
    var lo = if (etkin.isEmpty()) 9 else maxOf(0, etkin.min() - 1)
    var hi = if (etkin.isEmpty()) 16 else minOf(23, etkin.max() + 1)
    while (hi - lo + 1 < 8) {
        if (hi < 23) hi++
        if (hi - lo + 1 < 8 && lo > 0) lo--
    }
    val saatler = (lo..hi).toList()
    fun iki(n: Int) = n.toString().padStart(2, '0')
    val toplam = saatler.map { saatSn[it] }
    return AlanVerisi(
        kip = GrafikKipi.SAATLIK,
        etiketler = saatler.map { iki(it) },
        basliklar = saatler.map { "${iki(it)}:00 – ${iki((it + 1) % 24)}:00" },
        toplam = toplam,
        katmanlar = when {
            toplam.none { it > 0 } -> emptyList()
            saatDers.size == 24 && saatDers.any { m -> m.keys.any { it != DIGER_ID } } ->
                katmanlar(saatler.map { saatDers[it] }, toplam, ad, renk)
            else -> listOf(Katman(TOPLAM_KATMANI, null, toplam))
        },
    )
}

private fun katmanlar(
    noktalar: List<Map<Long, Long>>, toplamSeri: List<Long>, ad: (Long) -> String, renk: (Long) -> String,
): List<Katman> {
    val genel = HashMap<Long, Long>()
    noktalar.forEach { m -> m.forEach { (id, sn) -> genel.merge(id, sn, Long::plus) } }
    val sirali = genel.filter { it.value > 0 && it.key != DIGER_ID }.entries
        .sortedWith(compareByDescending<Map.Entry<Long, Long>> { it.value }.thenBy { ad(it.key) }).map { it.key }
    val ayri = if (sirali.size + (if ((genel[DIGER_ID] ?: 0) > 0) 1 else 0) > ENCOK_KATMAN) sirali.take(ENCOK_KATMAN - 1) else sirali
    val sonuc = ayri.map { id -> Katman(ad(id), renk(id).ifEmpty { null }, noktalar.map { it[id] ?: 0L }) }.toMutableList()
    val diger = noktalar.mapIndexed { i, m -> m.filterKeys { it !in ayri }.values.sum().coerceAtMost(toplamSeri[i]) }
    if (diger.any { it > 0 }) sonuc += Katman("Diğer", null, diger)
    return sonuc
}

private fun gunlukGrafik(
    gunler: List<LocalDate>, veri: Map<LocalDate, Gun>, ad: (Long) -> String, renk: (Long) -> String, hedef: Long,
    sonuBugun: Boolean,
): AlanVerisi {
    val toplam = gunler.map { veri[it]?.toplam ?: 0L }
    val noktalar = gunler.map { veri[it]?.ders ?: emptyMap<Long, Long>() }
    return AlanVerisi(
        kip = GrafikKipi.GUNLUK,
        etiketler = gunler.map { if (gunler.size <= 7) gunKisa(it) else it.dayOfMonth.toString() },
        basliklar = gunler.map { gunUzun(it) },
        toplam = toplam,
        katmanlar = katmanlar(noktalar, toplam, ad, renk),
        hedefSn = hedef,
        hedefAdi = "Hedef",
        sonuVurgula = sonuBugun,
    )
}

/** Tüm zamanlar > 60 gün: Pazartesi başlangıçlı haftalar, uçlar dönemle kırpılır (PC `haftalik_topla`). */
private fun haftalikGrafik(
    gunler: List<LocalDate>, veri: Map<LocalDate, Gun>, ad: (Long) -> String, renk: (Long) -> String, hedef: Long,
): AlanVerisi {
    val haftalar = LinkedHashMap<LocalDate, MutableList<LocalDate>>()
    gunler.forEach { g -> haftalar.getOrPut(g.minusDays(g.dayOfWeek.value - 1L)) { ArrayList() } += g }
    val araliklar = haftalar.values.map { it.first() to it.last() }
    val noktalar = haftalar.values.map { l ->
        HashMap<Long, Long>().also { m -> l.forEach { g -> veri[g]?.ders?.forEach { (id, sn) -> m.merge(id, sn, Long::plus) } } }
    }
    val toplam = haftalar.values.map { l -> l.sumOf { veri[it]?.toplam ?: 0L } }
    return AlanVerisi(
        kip = GrafikKipi.HAFTALIK,
        etiketler = araliklar.map { (a, _) -> "${a.dayOfMonth} ${AY_KISA[a.monthValue - 1]}" },
        basliklar = araliklar.map { (a, b) -> "${a.dayOfMonth} ${AY_KISA[a.monthValue - 1]} – ${b.dayOfMonth} ${AY_KISA[b.monthValue - 1]} ${b.year}" },
        toplam = toplam,
        katmanlar = katmanlar(noktalar, toplam, ad, renk),
        hedefSn = hedef * 7,
        hedefAdi = "Haftalık hedef",
    )
}

/** Dönem alt başlığı (PC `_alt_baslik_yaz`): "6 Aralık 2026 · Bugün" / "30 Kas – 6 Ara 2026 · Son 7 gün". */
fun donemAltBasligi(oz: IstatistikOzeti): String =
    if (oz.bas == oz.bit) "${oz.bas.dayOfMonth} ${AY_UZUN[oz.bas.monthValue - 1]} ${oz.bas.year} · ${oz.donem.uzunAd}"
    else "${oz.bas.dayOfMonth} ${AY_KISA[oz.bas.monthValue - 1]}${if (oz.bas.year != oz.bit.year) " ${oz.bas.year}" else ""} – " +
        "${oz.bit.dayOfMonth} ${AY_KISA[oz.bit.monthValue - 1]} ${oz.bit.year} · ${oz.donem.uzunAd}"

/** "16 Aralık 2026". */
fun tarihUzun(g: LocalDate): String = "${g.dayOfMonth} ${AY_UZUN[g.monthValue - 1]} ${g.year}"

/** Gün gezgininin etiketi: "Bugün", "Dün", son bir haftada günün adı ("Çarşamba"), daha eskide kısa tarih. */
fun gunEtiketi(gun: LocalDate, bugun: LocalDate): String = when {
    gun == bugun -> "Bugün"
    gun == bugun.minusDays(1) -> "Dün"
    gun.isAfter(bugun.minusDays(7)) -> GUN_UZUN[gun.dayOfWeek.value - 1]
    else -> tarihKisa(gun)
}

/** Gün gezgini başlığı: "16 Aralık 2026 · Dün". */
fun gunGezginiBasligi(gun: LocalDate, bugun: LocalDate): String =
    if (gun.isAfter(bugun.minusDays(7))) "${tarihUzun(gun)} · ${gunEtiketi(gun, bugun)}" else tarihUzun(gun)

/** Seçilen geçmiş gün; bugün ya da ileri bir gün seçilemez (null = bugün). */
fun seciliGecmisGun(epochGun: Long?, bugun: LocalDate): LocalDate? =
    epochGun?.let(LocalDate::ofEpochDay)?.takeIf { it.isBefore(bugun) }

/** "6 Ara 2026". */
fun tarihKisa(g: LocalDate): String = "${g.dayOfMonth} ${AY_KISA[g.monthValue - 1]} ${g.year}"

// ---------------------------------------------------------------- grafik yardımcıları (PC stats_grafik.py ile aynı)

private val GUN_KISA = arrayOf("Pt", "Sa", "Ça", "Pe", "Cu", "Ct", "Pz")
private val AY_KISA = arrayOf("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
private val GUN_UZUN = arrayOf("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
private val AY_UZUN = arrayOf("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")

/** "Pt", "Sa" … "Pz". */
fun gunKisa(g: LocalDate): String = GUN_KISA[g.dayOfWeek.value - 1]

/** İpucu başlığı: "Pz 6 Ara". */
fun gunUzun(g: LocalDate): String = "${gunKisa(g)} ${g.dayOfMonth} ${AY_KISA[g.monthValue - 1]}"

/** Eksen/etiket için kısa süre: "4 sa", "1,5 sa", "45 dk". */
fun sureKisa(sn: Long): String =
    if (sn >= 3600) "${sayiYaz(sn / 3600.0)} sa" else "${Math.round(sn / 60.0)} dk"

/** 1.5 -> "1,5"; 2.0 -> "2". */
fun sayiYaz(v: Double): String {
    val y = Math.round(v * 10) / 10.0
    return if (y == floor(y)) y.toLong().toString() else y.toString().replace('.', ',')
}

private val DAKIKA_ADIMLARI = doubleArrayOf(0.1, 0.2, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 20.0, 30.0, 60.0)

/** Eksen için "güzel" adım: (adım, tavan); tavan = adım*adet >= maks. [dakika]: 15/20/30 gibi adımlar. */
fun guzelTikler(maks: Double, adet: Int = 4, dakika: Boolean = false): Pair<Double, Double> {
    if (maks <= 0) return 1.0 to adet.toDouble()
    if (dakika) for (a in DAKIKA_ADIMLARI) if (a * adet >= maks * (1 - 1e-9)) return a to a * adet
    val ham = maks / adet
    val taban = Math.pow(10.0, floor(log10(ham)))
    for (c in doubleArrayOf(1.0, 2.0, 2.5, 5.0, 10.0)) {
        val a = c * taban
        if (a * adet >= maks * (1 - 1e-9)) return a to a * adet
    }
    return 10 * taban to 10 * taban * adet
}

/** Y ekseni planı: birim ("dk"/"sa"), bölen (60/3600), adım, tavan (birim cinsinden), hedef çizgisi çizilsin mi. */
data class EksenPlani(val birim: String, val bolen: Double, val adim: Double, val tavan: Double, val hedefCizgi: Boolean,
                      val hedefYukarida: Boolean) {
    val tavanSn: Double get() = tavan * bolen
}

/** Hedef veriye yakınsa (≤ 1,5 kat) ölçeğe girer ve çizgi çizilir; çok yüksekse kenarda "↑" etiketi. */
fun eksenPlani(veriMaksSn: Long, hedefSn: Long): EksenPlani {
    var ust = veriMaksSn.toDouble()
    var cizgi = false
    var yukarida = false
    if (hedefSn > 0) {
        if (hedefSn <= 1.5 * veriMaksSn) { ust = maxOf(ust, hedefSn.toDouble()); cizgi = true } else yukarida = true
    }
    val (birim, bolen) = if (ust < 3600) "dk" to 60.0 else "sa" to 3600.0
    val (adim, tavan) = guzelTikler(ust / bolen, 4, dakika = birim == "dk")
    return EksenPlani(birim, bolen, adim, tavan, cizgi, yukarida)
}

/** Monoton kübik Hermite eğimleri (Fritsch-Carlson): gerçek noktalar arasında yeni tepe/dip üretmez. */
fun fritschCarlsonEgimleri(x: DoubleArray, y: DoubleArray): DoubleArray {
    val n = x.size
    val m = DoubleArray(n)
    if (n < 2) return m
    val d = DoubleArray(n - 1) { (y[it + 1] - y[it]) / (x[it + 1] - x[it]) }
    m[0] = d[0]; m[n - 1] = d[n - 2]
    for (i in 1 until n - 1) m[i] = if (d[i - 1] * d[i] <= 0) 0.0 else (d[i - 1] + d[i]) / 2
    for (i in 0 until n - 1) {
        if (d[i] == 0.0) { m[i] = 0.0; m[i + 1] = 0.0; continue }
        val a = m[i] / d[i]
        val b = m[i + 1] / d[i]
        val s = a * a + b * b
        if (s > 9) {
            val t = 3 / sqrt(s)
            m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]
        }
    }
    return m
}

/** Monoton kübik eğriyi her aralıkta [adim] örnekle. */
fun hermiteOrnekle(x: DoubleArray, y: DoubleArray, adim: Int = 12): Pair<DoubleArray, DoubleArray> {
    if (x.size < 2) return x.copyOf() to y.copyOf()
    val m = fritschCarlsonEgimleri(x, y)
    val xs = ArrayList<Double>(); val ys = ArrayList<Double>()
    xs += x[0]; ys += y[0]
    for (i in 0 until x.size - 1) {
        val h = x[i + 1] - x[i]
        for (k in 1..adim) {
            val t = k.toDouble() / adim
            val t2 = t * t; val t3 = t2 * t
            xs += x[i] + t * h
            ys += (2 * t3 - 3 * t2 + 1) * y[i] + (t3 - 2 * t2 + t) * h * m[i] + (-2 * t3 + 3 * t2) * y[i + 1] +
                (t3 - t2) * h * m[i + 1]
        }
    }
    return xs.toDoubleArray() to ys.toDoubleArray()
}

/** Etiket seyrekleştirme: [genislik] px'lik etiketler [slot] px'lik aralıklara sığsın diye her kaçıncı yazılır. */
fun etiketAdimi(genislik: Float, slot: Float): Int = maxOf(1, ceil(genislik / slot).toInt())

/** Halka dilimleri (PC `halka_dilimleri`): 6'dan çok ders varsa ilk 5 + "Diğer" (renk ""). */
fun halkaPaylari(dersler: List<DersPayi>): List<DersPayi> {
    if (dersler.size <= 6) return dersler
    val kalan = dersler.drop(5)
    val sn = kalan.sumOf { it.sn }
    return dersler.take(5) + DersPayi(DIGER_ID, "Diğer", "", sn, yuzde = kalan.sumOf { it.yuzde })
}

/** PC lejant yüzdesi: 0 < y < 1 -> "<%1", değilse "%{yuvarlak}". */
fun yuzdeMetni(y: Double): String = if (y > 0 && y < 1) "<%1" else "%${Math.round(y)}"
