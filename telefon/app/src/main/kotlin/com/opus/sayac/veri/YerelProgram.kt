package com.opus.sayac.veri

import java.net.URLDecoder
import java.net.URLEncoder
import java.time.LocalDate
import java.time.LocalTime

/*
 * Bağlantısızken haftalık program düzenleme (2026-12-16). Saf Kotlin (Android yok; birim testli).
 *  - Telefonda yapılan değişiklik HEMEN telefonda görünür (önbellekteki haftanın üstüne uygulanır) ve sıraya girer.
 *  - Bilgisayara ulaşılınca sıra, değişikliğin yapıldığı anla (güvenli saat) birlikte gönderilir. PC "en yeni
 *    kazanır" der: arada bilgisayarda o hafta değişmediyse ya da telefondaki değişiklik daha yeniyse uygulanır;
 *    bilgisayardaki daha yeniyse bilgisayarınki kalır ve telefona not düşülür (services/program_uzak.py `_sira`).
 *  - Kurallar GEVŞEMEZ: PC her isteği kendi kurallarıyla yeniden denetler (geçmiş gün, düşürme onayı, yalnız bugün
 *    iptal...). Telefon yalnız ön denetler; düşürme ve iptal sorusu bağlantısızken telefonda sorulur.
 *  - Yalnız önbellekte olan (bilgisayardan en az bir kez görülmüş) hafta düzenlenebilir; PC'deki program düzenleme
 *    izni kapalıysa (son görülen hâliyle) düzenleme yok.
 */

/** Sıradaki değişiklik. [sn]: telefonda yapıldığı an (güvenli saat, epoch sn). */
data class BekleyenProgram(val id: Long, val istek: ProgramIstegi, val sn: Long) {
    val hafta: LocalDate get() = ProgramKurallari.pazartesi(istek.gun)
}

/** Sıra + bilgisayardan dönen son notlar (ör. "bilgisayardaki daha yeni hâli kullanıldı"). */
data class ProgramKuyrugu(val bekleyen: List<BekleyenProgram> = emptyList(), val notlar: List<String> = emptyList())

object YerelProgram {
    /** Sırada en çok değişiklik (PC'ye ulaşamayan telefonda sınırsız büyümesin). */
    const val EN_FAZLA = 30
    const val NOT_EN_FAZLA = 3

    const val SAKLANDI = "Telefonda kaydedildi. Bilgisayara bağlanınca oraya da geçer."
    const val DOLU = "Bilgisayara gönderilmeyi bekleyen çok değişiklik var. Bilgisayarla eşitlenince yeniden deneyebilirsin."
    const val DUSURME_SORUSU = "Bugünün hedefini düşürüyorsun. Devam edilsin mi?"
    const val IPTAL_SORUSU = "Bugünü iptal etmek geri alınamaz; bugünün hedefleri kalkar. Devam edilsin mi?"
    const val PC_YENI_NOTU = "Telefondaki bir program değişikliğinden sonra bilgisayarda da değişiklik yapılmış. En yeni olan bilgisayardaki hâli kullanıldı."
    const val ONAY_NOTU = "Bilgisayar telefondaki bir program değişikliği için onay istedi; uygulanmadı. Program sekmesinden yeniden yapabilirsin."

    /**
     * Telefonun mantıksal günü: PC'nin gün başlangıç saatinde (PC ayarı, son eşitlemede gelir; bilinmiyorsa 04:00)
     * değişir. Saatler farklı olsa, aradaki saatlerde yapılan "bugün" değişikliği PC'de sessizce reddedilirdi.
     */
    fun mantiksalGun(an: java.time.OffsetDateTime, gunBaslangicSaati: Int = 4): LocalDate =
        an.minusHours(gunBaslangicSaati.coerceIn(0, 23).toLong()).toLocalDate()

    /**
     * Önbellekteki haftanın gün bayraklarını telefonun bugününe çeker (dün alınmış önbellekte "bugün" dün kalmasın).
     * Gün yalnız İLERİ gider: telefon saati geri alınarak geçmiş gün yeniden düzenlenebilir olmaz.
     */
    fun tazele(h: ProgramHaftasi, bugun: LocalDate): ProgramHaftasi {
        val b = maxOf(h.bugun, bugun)
        if (b == h.bugun) return h
        val gunler = h.gunler.map { it.copy(gecmis = it.tarih < b, bugun = it.tarih == b) }
        val bg = gunler.firstOrNull { it.bugun }
        val dersVar = h.dersler.isNotEmpty()
        return h.copy(
            bugun = b, gunler = gunler,
            duzenlenebilir = h.duzenlenebilir && !h.hafta.plusDays(6).isBefore(b),
            bugunDuzenlenebilir = dersVar && bg != null,
            bugunIptalEdilebilir = bg != null && !bg.iptal && bg.plan.any { it.dk > 0 },
        )
    }

    /** Sıradaki değişiklikler [h] haftasının üstüne (gösterim için; son söz PC'nin). */
    fun uygula(h: ProgramHaftasi, l: List<BekleyenProgram>): ProgramHaftasi {
        var gunler = h.gunler
        for (b in l) {
            val i = b.istek
            gunler = when (i) {
                is ProgramIstegi.Hafta -> {
                    val gecerli = if (i.kapsam == ProgramKapsami.SADECE) i.hafta == h.hafta else !h.hafta.isBefore(i.hafta)
                    if (!gecerli) gunler else gunler.map { g ->
                        val yeni = i.hedefler.filterKeys { it.first == g.gun }.mapKeys { it.key.second }
                        when {
                            g.gecmis -> g
                            // PC: "bu haftadan itibaren" bugünü düşürmez (bugünün hedefleri sabit kalır)
                            g.bugun && i.kapsam == ProgramKapsami.ITIBAREN &&
                                ProgramKurallari.dusuruyorMu(ProgramKurallari.gunPlani(g), yeni) -> g
                            else -> g.copy(plan = planYap(h, yeni))
                        }
                    }
                }
                is ProgramIstegi.Bugun -> gunler.map { g -> if (g.tarih == i.tarih) g.copy(plan = planYap(h, i.plan)) else g }
                is ProgramIstegi.Iptal -> gunler.map { g -> if (g.tarih == i.tarih) g.copy(iptal = true, iptalSebebi = i.sebep) else g }
                is ProgramIstegi.Saat -> gunler.map { g ->
                    if (g.tarih.dayOfWeek == i.tarih.dayOfWeek && !g.tarih.isBefore(i.tarih)) g.copy(saatler = i.bloklar.sortedBy { it.bas }) else g
                }
            }
        }
        if (gunler == h.gunler) return h
        val bg = gunler.firstOrNull { it.bugun }
        return h.copy(gunler = gunler, bugunIptalEdilebilir = h.bugunIptalEdilebilir && bg != null && !bg.iptal)
    }

    private fun planYap(h: ProgramHaftasi, m: Map<Long, Int>): List<ProgramKalemi> {
        val sira = h.dersler.withIndex().associate { it.value.id to it.index }
        return m.filterValues { it > 0 }.entries.sortedWith(compareBy({ sira[it.key] ?: Int.MAX_VALUE }, { it.key }))
            .map { ProgramKalemi(it.key, it.value) }
    }

    /** Bağlantısızken telefonda sorulacak soru (PC'deki onay sorusunun karşılığı) ya da null. */
    fun onaySorusu(h: ProgramHaftasi, istek: ProgramIstegi): String? {
        if (istek.onay) return null
        val bg = h.gunler.firstOrNull { it.bugun } ?: return if (istek is ProgramIstegi.Iptal) IPTAL_SORUSU else null
        val eski = ProgramKurallari.gunPlani(bg)
        return when (istek) {
            is ProgramIstegi.Iptal -> IPTAL_SORUSU
            is ProgramIstegi.Bugun -> DUSURME_SORUSU.takeIf { istek.tarih == bg.tarih && ProgramKurallari.dusuruyorMu(eski, istek.plan) }
            is ProgramIstegi.Hafta -> DUSURME_SORUSU.takeIf {
                istek.kapsam == ProgramKapsami.SADECE && istek.hafta == h.hafta &&
                    ProgramKurallari.dusuruyorMu(eski, istek.hedefler.filterKeys { it.first == bg.gun }.mapKeys { it.key.second })
            }
            is ProgramIstegi.Saat -> null
        }
    }

    /** Sıraya ekler; dolu ise null. */
    fun ekle(k: ProgramKuyrugu, id: Long, istek: ProgramIstegi, sn: Long): ProgramKuyrugu? {
        if (k.bekleyen.size >= EN_FAZLA) return null
        return k.copy(bekleyen = k.bekleyen + BekleyenProgram(id, istek, sn))
    }

    fun notEkle(k: ProgramKuyrugu, not: String): ProgramKuyrugu =
        k.copy(notlar = (k.notlar.filterNot { it == not } + not).takeLast(NOT_EN_FAZLA))

    // ---------------------------------------------------------------- kalıcı kayıt
    private fun e(s: String) = URLEncoder.encode(s, "UTF-8")
    private fun c(s: String) = URLDecoder.decode(s, "UTF-8")

    /** "Q1" + satır başına bir değişiklik ("B|…") ya da not ("N|…"). */
    fun kodla(k: ProgramKuyrugu): String = buildString {
        append("Q1\n")
        for (b in k.bekleyen.takeLast(EN_FAZLA)) {
            val i = b.istek
            val (islem, govde) = when (i) {
                is ProgramIstegi.Hafta -> "hafta" to "${i.hafta}~${i.kapsam.anahtar}~" +
                    i.hedefler.entries.joinToString(",") { "${it.key.first}:${it.key.second}:${it.value}" }
                is ProgramIstegi.Bugun -> "bugun" to "${i.tarih}~" + i.plan.entries.joinToString(",") { "${it.key}:${it.value}" }
                is ProgramIstegi.Iptal -> "iptal" to "${i.tarih}~${e(i.sebep)}"
                is ProgramIstegi.Saat -> "saat" to "${i.tarih}~" + i.bloklar.joinToString(",") { "${it.dersId}/${it.bas}/${it.bit}" }
            }
            append(listOf("B", b.id, b.sn, e(i.imza), if (i.onay) "1" else "0", islem, govde).joinToString("|")).append('\n')
        }
        for (n in k.notlar.takeLast(NOT_EN_FAZLA)) append("N|").append(e(n)).append('\n')
    }

    /** Bozuk satır atılır, okunabilenler kalır. */
    fun coz(m: String?): ProgramKuyrugu {
        if (m.isNullOrEmpty()) return ProgramKuyrugu()
        val satirlar = m.split('\n')
        if (satirlar.first() != "Q1") return ProgramKuyrugu()
        val bekleyen = mutableListOf<BekleyenProgram>()
        val notlar = mutableListOf<String>()
        for (s in satirlar.drop(1)) {
            if (s.startsWith("N|")) runCatching { notlar += c(s.substring(2)).take(400) }
            if (s.startsWith("B|")) runCatching { bekleyen += satirCoz(s) }
        }
        return ProgramKuyrugu(bekleyen.takeLast(EN_FAZLA), notlar.takeLast(NOT_EN_FAZLA))
    }

    private fun satirCoz(s: String): BekleyenProgram {
        val a = s.split('|')
        require(a.size == 7)
        val imza = c(a[3])
        require(imza.length <= 64)
        val onay = a[4] == "1"
        val p = a[6].split('~')
        fun dk(x: String) = x.toInt().also { require(it in 0..ProgramKurallari.GUNLUK_AZAMI_DK) }
        val istek: ProgramIstegi = when (a[5]) {
            "hafta" -> {
                require(p.size == 3)
                ProgramIstegi.Hafta(
                    LocalDate.parse(p[0]), requireNotNull(ProgramKapsami.coz(p[1])),
                    if (p[2].isEmpty()) emptyMap() else p[2].split(',').associate { x ->
                        val (g, d, v) = x.split(':'); require(g.toInt() in 0..6); (g.toInt() to d.toLong()) to dk(v)
                    },
                    imza, onay,
                )
            }
            "bugun" -> {
                require(p.size == 2)
                ProgramIstegi.Bugun(LocalDate.parse(p[0]),
                    if (p[1].isEmpty()) emptyMap() else p[1].split(',').associate { x -> val (d, v) = x.split(':'); d.toLong() to dk(v) },
                    imza, onay)
            }
            "iptal" -> { require(p.size == 2); ProgramIstegi.Iptal(LocalDate.parse(p[0]), c(p[1]).take(100), imza, onay) }
            "saat" -> {
                require(p.size == 2)
                ProgramIstegi.Saat(LocalDate.parse(p[0]),
                    if (p[1].isEmpty()) emptyList() else p[1].split(',').also { require(it.size <= 48) }.map { x ->
                        val (d, bs, bt) = x.split('/')
                        PlanliBlok(d.toLong(), LocalTime.parse(bs), LocalTime.parse(bt)).also { require(it.bit.isAfter(it.bas)) }
                    },
                    imza, onay)
            }
            else -> throw IllegalArgumentException("islem")
        }
        return BekleyenProgram(a[1].toLong(), istek, a[2].toLong())
    }
}
