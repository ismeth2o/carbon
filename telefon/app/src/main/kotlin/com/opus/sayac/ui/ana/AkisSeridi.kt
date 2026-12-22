package com.opus.sayac.ui.ana

import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.TakvimKurali
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime

/*
 * "Bugünün akışı" şeridinin saf hesabı. Şerit mantıksal günün tamamıdır: gün başlangıcından (varsayılan 04:00) ertesi
 * gün aynı saate. Gece yarısından sonraki çalışma böylece günün sonunda, ait olduğu günde görünür.
 */

private const val GUN_SN = 86_400f

/** Şerit üzerinde 0..1 konumlu plan parçası. */
data class PlanParcasi(val dersId: Long, val yer: ClosedFloatingPointRange<Float>)

/** [basSaat]'ten 24 saatlik şerit ve 0..1 konumlu parçalar. */
data class AkisSeridi(
    val basSaat: Int,
    val calisma: List<ClosedFloatingPointRange<Float>>,
    val mola: List<ClosedFloatingPointRange<Float>>,
    val simdi: Float,
    /** [calisma] ile aynı sırada her parçanın dersi (bilinmiyorsa null); yalnız renk için. */
    val calismaDers: List<Long?> = emptyList(),
    val plan: List<PlanParcasi> = emptyList(),
) {
    /** Eşit aralıklı beş saat etiketi: 04:00 10:00 16:00 22:00 04:00. */
    val etiketler: List<String> get() = (0..4).map { "%02d:00".format((basSaat + it * 6) % 24) }
}

/**
 * [gun]: mantıksal gün ([toplamGunu]). [dersler]: [araliklar] ile aynı sırada ders kimliği (boşsa bilinmiyor).
 * [plan]: takvim günüyle planlı bloklar ([gun] ve ertesi gün); gün başlangıcından önceki bloklar önceki güne düşer.
 * Şeridin dışında başlayan aralık alınmaz, sonunu aşan kesilir; ters aralık (saat geri kaydı) boş sayılır.
 */
fun akisSeridi(
    gun: LocalDate, araliklar: List<Aralik>, molalar: List<Aralik>, simdi: OffsetDateTime,
    dersler: List<Long?> = emptyList(), plan: List<Pair<LocalDate, PlanliBlok>> = emptyList(),
    gunBaslangicSaati: Int = 4,
): AkisSeridi {
    val h = gunBaslangicSaati.coerceIn(0, 23)
    val bas = gun.atTime(h, 0)
    val basAn = bas.atOffset(simdi.offset)
    fun konum(z: OffsetDateTime) = Duration.between(basAn, z).seconds / GUN_SN
    fun parca(a: Aralik): ClosedFloatingPointRange<Float>? {
        val x = konum(a.basladi)
        if (x < 0f || x >= 1f) return null
        return x..konum(a.bitti).coerceIn(x, 1f)
    }
    val calisma = araliklar.mapIndexedNotNull { i, a -> parca(a)?.let { it to dersler.getOrNull(i) } }
    fun yerel(z: LocalDateTime) = Duration.between(bas, z).seconds / GUN_SN
    val planli = plan.mapNotNull { (t, b) ->
        val x = yerel(t.atTime(b.bas))
        val y = yerel(t.atTime(b.bit)).coerceAtMost(1f)
        if (x < 0f || x >= 1f || y <= x) null else PlanParcasi(b.dersId, x..y)
    }
    return AkisSeridi(h, calisma.map { it.first }, molalar.mapNotNull(::parca), konum(simdi).coerceIn(0f, 1f),
        calisma.map { it.second }, planli)
}

/** Saatli engel penceresinin şeritteki yeri; [bas]/[bit]: takvim gününün dakikaları. [kalkti]: o gün acil hakla kapalı. */
data class SeritPenceresi(val bas: Int, val bit: Int, val yer: ClosedFloatingPointRange<Float>, val kalkti: Boolean = false)

/**
 * [bugunku] mantıksal günün, [yarinki] ertesi takvim gününün pencereleri (gece yarısından dakika). Yalnız şeritte
 * görünen kısım kalır: gün başlangıcından önceki kısım önceki günündür, ertesi günün gece kısmı bu günündür.
 */
fun seritPencereleri(
    bugunku: List<Pair<Int, Int>>, yarinki: List<Pair<Int, Int>>, gunBaslangicSaati: Int = 4,
    bugunKalkti: Boolean = false, yarinKalkti: Boolean = false,
): List<SeritPenceresi> {
    val h = gunBaslangicSaati.coerceIn(0, 23) * 60
    fun parca(p: Pair<Int, Int>, kaydir: Int, kalkti: Boolean): SeritPenceresi? {
        val a = maxOf(p.first + kaydir - h, 0)
        val b = minOf(p.second + kaydir - h, 1440)
        return if (b <= a) null else SeritPenceresi(p.first, p.second, a / 1440f..b / 1440f, kalkti)
    }
    return bugunku.mapNotNull { parca(it, 0, bugunKalkti) } + yarinki.mapNotNull { parca(it, 1440, yarinKalkti) }
}

/** Şeridin altındaki satır: geçerli engel saatleri (aynı saat bir kez); hepsi acil hakla kalktıysa bunu söyler. */
fun engelSeridiMetni(pencereler: List<SeritPenceresi>): String {
    val gecerli = pencereler.filterNot { it.kalkti }.map { it.bas to it.bit }.distinct()
    if (gecerli.isEmpty()) return "Engel bugün kapalı"
    return "Engel " + gecerli.joinToString(", ") { (a, b) -> "${TakvimKurali.saatYaz(a)}–${TakvimKurali.saatYaz(b)}" }
}
