package com.opus.sayac.veri

import java.net.URLDecoder
import java.net.URLEncoder
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime

/*
 * Haftalık program (PC `GET/POST /v2/program`; PC kuralları services/program_uzak.py = PC Program sayfası). Saf Kotlin
 * (Android'e bağımlı değil): veri sınıfları, kural aynaları (yalnız ön denetim; son söz PC'nin), önbellek biçimi.
 * Telefon kuralı GEVŞETEMEZ: her yazma PC'de aynı kurallarla yeniden denetlenir, ret mesajı aynen gösterilir.
 */

/** Programdaki ders (PC etkin dersleri, `dersler: [{id, ad, renk}]`). */
data class ProgramDersi(val id: Long, val ad: String, val renk: String)

/** Bir günün bir dersi: hedef dakika. */
data class ProgramKalemi(val dersId: Long, val dk: Int)

/**
 * Planlı saat bloğu (PC services/planli_saat_servisi.py): o gün [bas]–[bit] arası [dersId]. Duvar saati, takvim gününün
 * içinde (gece yarısını aşmaz). Bloklar her hafta tekrarlanır; değişiklik o günden itibaren geçerlidir.
 */
data class PlanliBlok(val dersId: Long, val bas: LocalTime, val bit: LocalTime) {
    val dk: Int get() = ((bit.toSecondOfDay() - bas.toSecondOfDay()) / 60)
}

/** PC'nin saat kuralları (`saat_kurallari`); null ise PC planlı saatleri desteklemiyor (eski sürüm): düzenleme yok. */
data class SaatKurallari(val enKisaDk: Int = 5, val enUzunDk: Int = 720, val enFazlaBlok: Int = 12)

data class ProgramGunu(
    val tarih: LocalDate,
    /** 0 = Pazartesi … 6 = Pazar. */
    val gun: Int,
    val ad: String,
    val plan: List<ProgramKalemi>,
    val iptal: Boolean,
    val iptalSebebi: String?,
    /** Bugünden önce: salt okunur. */
    val gecmis: Boolean,
    val bugun: Boolean,
    /** Planlı saat blokları (başlangıca göre sıralı); PC desteklemiyorsa boş. */
    val saatler: List<PlanliBlok> = emptyList(),
    /** Yapılan çalışma {ders: dk} (yalnız bugün ve geçmiş günler; PC vermezse null). */
    val yapilan: Map<Long, Int>? = null,
) {
    val toplamDk: Int get() = plan.sumOf { it.dk }
}

/** "Bu haftadan itibaren" (her hafta tekrarlanır) / "Sadece bu hafta" (PC'deki iki kapsam). */
enum class ProgramKapsami(val anahtar: String, val ad: String) {
    ITIBAREN("itibaren", "Bu haftadan itibaren"),
    SADECE("sadece", "Sadece bu hafta");

    companion object {
        fun coz(s: String): ProgramKapsami? = entries.firstOrNull { it.anahtar == s }
    }
}

/** `GET /v2/program` cevabı. [alindi]: telefonun aldığı an (protokolde yok; önbellek tazeliği için). */
data class ProgramHaftasi(
    /** Haftanın Pazartesisi. */
    val hafta: LocalDate,
    /** PC'nin mantıksal bugünü. */
    val bugun: LocalDate,
    val dersler: List<ProgramDersi>,
    val gunler: List<ProgramGunu>,
    /** Hafta düzenlenebilir mi (geçmiş hafta değil ve ders var). */
    val duzenlenebilir: Boolean,
    /** Bugün bu haftada ve ders var: "Yalnız bugün" düzenlemesi yapılabilir. */
    val bugunDuzenlenebilir: Boolean,
    /** Bugün bu haftada, planı var ve iptal edilmemiş. */
    val bugunIptalEdilebilir: Boolean,
    /** PC'de `program_yazma` izni açık mı (kapalıysa telefon yalnız gösterir). */
    val duzenlemeIzni: Boolean,
    /** Neden düzenlenemediği (PC metni) ya da null. */
    val not: String?,
    val kapsamlar: List<ProgramKapsami>,
    val iptalSebepleri: List<String>,
    val gunlukAzamiDk: Int,
    /** PC'nin bu haftaya verdiği imza: yazarken geri gönderilir (arada PC'de değiştiyse PC reddeder). */
    val imza: String,
    val alindi: OffsetDateTime? = null,
    /** PC planlı saatleri destekliyorsa kuralları; null: saat düzenlenemez (yalnız gösterilir, varsa). */
    val saatKurallari: SaatKurallari? = null,
    /**
     * PC planlı saatleri destekliyor ama bu cevapta okuyamadı: saatler eksik geldi. Önbelleğe yazılmaz;
     * [saatleriKoru] önceki saatleri korur ki hatırlatmalar ve Ana sayfa kartı kaybolmasın.
     */
    val saatlerOkunamadi: Boolean = false,
) {
    val dersAdi: Map<Long, ProgramDersi> get() = dersler.associateBy { it.id }
}

/**
 * `POST /v2/program` gövdesi. [onay]: PC'nin "onay_gerekli" sorusuna kullanıcı "Devam" dedi. [zaman]: değişikliğin
 * telefonda yapıldığı an (güvenli saat, epoch sn); yalnız bağlantısızken sıraya alınan değişiklikte gönderilir. PC
 * imza eskiyse "en yeni kazanır" der: telefondaki değişiklik bilgisayardaki son değişiklikten yeniyse uygulanır.
 */
sealed interface ProgramIstegi {
    val imza: String
    val onay: Boolean
    val zaman: Long?

    /** Haftanın TÜM hücreleri (PC'deki "Programı düzenle" tablosu gibi); 0 = o gün yok. */
    data class Hafta(
        val hafta: LocalDate, val kapsam: ProgramKapsami, val hedefler: Map<Pair<Int, Long>, Int>,
        override val imza: String, override val onay: Boolean = false, override val zaman: Long? = null,
    ) : ProgramIstegi

    /** "Bugünü düzenle": yalnız bugün (PC'deki gibi). */
    data class Bugun(
        val tarih: LocalDate, val plan: Map<Long, Int>, override val imza: String, override val onay: Boolean = false,
        override val zaman: Long? = null,
    ) : ProgramIstegi

    /** "Bugünü iptal et": sebep PC listesinden; geri alınamaz. */
    data class Iptal(
        val tarih: LocalDate, val sebep: String, override val imza: String, override val onay: Boolean = false,
        override val zaman: Long? = null,
    ) : ProgramIstegi

    /** Planlı saatler: [tarih] gününün haftanın günü için bloklar o tarihten itibaren (her hafta) geçerli olur. */
    data class Saat(
        val tarih: LocalDate, val bloklar: List<PlanliBlok>, override val imza: String, override val onay: Boolean = false,
        override val zaman: Long? = null,
    ) : ProgramIstegi

    fun onayli(): ProgramIstegi = when (this) {
        is Hafta -> copy(onay = true)
        is Bugun -> copy(onay = true)
        is Iptal -> copy(onay = true)
        is Saat -> copy(onay = true)
    }

    /** Sıradaki öğenin onayı, telefonun görmediği bir PC hâline taşınmasın diye düşürülür (PC yeniden sorar). Bugünün
     *  iptali hariç: PC iptalin onayını her durumda ister ve iptal hep sıkılaştırır; onaysız kalırsa hep reddedilirdi. */
    fun onaysiz(): ProgramIstegi = when (this) {
        is Hafta -> copy(onay = false)
        is Bugun -> copy(onay = false)
        is Iptal -> this
        is Saat -> copy(onay = false)
    }

    /** Sıradan gönderilirken: güncel imza ve değişikliğin anı. */
    fun gonderimIcin(imza: String, zaman: Long?): ProgramIstegi = when (this) {
        is Hafta -> copy(imza = imza, zaman = zaman)
        is Bugun -> copy(imza = imza, zaman = zaman)
        is Iptal -> copy(imza = imza, zaman = zaman)
        is Saat -> copy(imza = imza, zaman = zaman)
    }

    /** İsteğin ilgili olduğu gün (haftalık istekte haftanın Pazartesisi). */
    val gun: LocalDate
        get() = when (this) {
            is Hafta -> hafta
            is Bugun -> tarih
            is Iptal -> tarih
            is Saat -> tarih
        }
}

/** `POST /v2/program` cevabı. [hafta]: PC'nin güncel hâli (ret ya da onay sorusunda da gelir). */
data class ProgramSonucu(
    val tamam: Boolean,
    val kod: String?,
    val mesaj: String?,
    val onayGerekli: Boolean,
    val hafta: ProgramHaftasi?,
    /** Kabul edildiyse nasıl: "imza" (telefonun gördüğü hâl tuttu) | "zaten" | "zaman" (en yeni kazandı); eski PC: null. */
    val sira: String? = null,
)

/** Kural aynaları (PC services/program_servisi.py + program_dialoglari.py). Yalnız telefonda ön denetim içindir. */
object ProgramKurallari {
    const val GUNLUK_AZAMI_DK = 24 * 60
    /** Adım (PC'deki dakika kutusu 5'er artar). */
    const val ADIM_DK = 5
    val GUN_ADLARI = listOf("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")

    fun pazartesi(t: LocalDate): LocalDate = t.minusDays((t.dayOfWeek.value - DayOfWeek.MONDAY.value).toLong())

    /** Haftanın tüm hücreleri {(gün, ders): dk} (yalnız dk > 0). */
    fun hedefler(h: ProgramHaftasi): Map<Pair<Int, Long>, Int> =
        h.gunler.flatMap { g -> g.plan.filter { it.dk > 0 }.map { (g.gun to it.dersId) to it.dk } }.toMap()

    /** Günün planı {ders: dk} (yalnız dk > 0). */
    fun gunPlani(g: ProgramGunu): Map<Long, Int> = g.plan.filter { it.dk > 0 }.associate { it.dersId to it.dk }

    /** [gun] gününün planı [yeni] ile değişmiş tam hafta (diğer günler aynen: PC tablosu gibi tümü gönderilir). */
    fun gunuDegistir(h: ProgramHaftasi, gun: Int, yeni: Map<Long, Int>): Map<Pair<Int, Long>, Int> =
        hedefler(h).filterKeys { it.first != gun } + yeni.filterValues { it > 0 }.mapKeys { gun to it.key }

    /** PC plan_dogrula aynası: dakika 0..1440, gün toplamı 24 saati aşamaz. Geçerliyse null, değilse PC'nin mesajı. */
    fun planHatasi(hedefler: Map<Pair<Int, Long>, Int>, azami: Int = GUNLUK_AZAMI_DK): String? {
        if (hedefler.values.any { it < 0 || it > azami }) return "Dakika 0 ile $azami arasında olmalı."
        val gunluk = hedefler.entries.groupBy({ it.key.first }, { it.value }).mapValues { it.value.sum() }
        for ((gun, toplam) in gunluk.toSortedMap()) {
            if (toplam > azami) return "${GUN_ADLARI.getOrElse(gun) { "Gün" }} günü toplamı 24 saati aşamaz ($toplam dk)."
        }
        return null
    }

    /** PC dusuruyor_mu aynası: yeni plan eski planın herhangi bir dersini düşürüyor ya da kaldırıyor mu? */
    fun dusuruyorMu(eski: Map<Long, Int>, yeni: Map<Long, Int>): Boolean = eski.any { (d, dk) -> (yeni[d] ?: 0) < dk }

    /** Dakika adımı: [dk]'yı [adim] kadar değiştirir, 0..[azami] içinde tutar. */
    fun adimla(dk: Int, adim: Int, azami: Int = GUNLUK_AZAMI_DK): Int = (dk + adim).coerceIn(0, azami)

    /** Düzenleyicinin −/+ adımı: 60 dk'ya kadar 5'er, üstünde 15'er (uzun planlar az dokunuşla). */
    fun adimBoyu(dk: Int, yukari: Boolean): Int = if (if (yukari) dk >= 60 else dk > 60) 15 else ADIM_DK

    /** −/+ dokunuşunun yeni değeri. */
    fun dokun(dk: Int, yukari: Boolean, azami: Int = GUNLUK_AZAMI_DK): Int =
        adimla(dk, if (yukari) adimBoyu(dk, true) else -adimBoyu(dk, false), azami)
}

/** Düzenleme kapsamı seçenekleri (gün düzenleyicide): PC'nin sunduklarının telefondaki karşılığı. */
enum class GunKapsami(val ad: String, val aciklama: String) {
    /** PC "Bugünü düzenle": yalnız bugün. */
    YALNIZ_BUGUN("Yalnız bugün", "Sadece bugünün hedefi değişir."),
    /** PC "Programı düzenle" + "Sadece bu hafta". */
    SADECE_BU_HAFTA("Sadece bu hafta", "Yalnız bu haftanın bu günü değişir; diğer haftalar aynı kalır."),
    /** PC "Programı düzenle" + "Bu haftadan itibaren". */
    ITIBAREN("Bu haftadan itibaren", "Her hafta bu gün böyle olur; geçmiş haftalar değişmez."),
}

/** Gün için sunulan kapsamlar (sıra: varsayılan önce). Düzenlenemiyorsa boş. */
fun gunKapsamlari(h: ProgramHaftasi, g: ProgramGunu): List<GunKapsami> {
    if (!h.duzenlemeIzni || g.gecmis) return emptyList()
    val l = mutableListOf<GunKapsami>()
    if (g.bugun && h.bugunDuzenlenebilir) l += GunKapsami.YALNIZ_BUGUN
    if (h.duzenlenebilir) {
        if (ProgramKapsami.SADECE in h.kapsamlar) l += GunKapsami.SADECE_BU_HAFTA
        if (ProgramKapsami.ITIBAREN in h.kapsamlar) l += GunKapsami.ITIBAREN
    }
    return l
}

/** Gün düzenleyicisinin sonucunu PC isteğine çevirir. */
fun gunIstegi(h: ProgramHaftasi, g: ProgramGunu, yeni: Map<Long, Int>, kapsam: GunKapsami): ProgramIstegi = when (kapsam) {
    GunKapsami.YALNIZ_BUGUN -> ProgramIstegi.Bugun(g.tarih, yeni.filterValues { it > 0 }, h.imza)
    GunKapsami.SADECE_BU_HAFTA -> ProgramIstegi.Hafta(h.hafta, ProgramKapsami.SADECE, ProgramKurallari.gunuDegistir(h, g.gun, yeni), h.imza)
    GunKapsami.ITIBAREN -> ProgramIstegi.Hafta(h.hafta, ProgramKapsami.ITIBAREN, ProgramKurallari.gunuDegistir(h, g.gun, yeni), h.imza)
}

/**
 * Program önbelleğinin metin biçimi (YerelDepo; ev dışında son görülen hafta salt okunur gösterilir). Satır tabanlı,
 * serbest metinler URL kodlu. Bozuk hafta atlanır. Son [EN_COK_HAFTA] hafta saklanır.
 */
/**
 * PC saatleri okuyamadıysa ([ProgramHaftasi.saatlerOkunamadi]) aynı haftanın [onceki] sürümündeki saatleri ve saat
 * kurallarını taşır; aksi halde (ya da önceki yoksa) kendisini döndürür. Plan, iptal, imza yeni cevaptan gelir.
 */
fun ProgramHaftasi.saatleriKoru(onceki: ProgramHaftasi?): ProgramHaftasi {
    if (!saatlerOkunamadi || onceki == null || onceki.hafta != hafta) return this
    val eskiSaatler = onceki.gunler.associate { it.tarih to it.saatler }
    val gecerli = dersler.map { it.id }.toSet()
    return copy(
        gunler = gunler.map { g -> g.copy(saatler = (eskiSaatler[g.tarih] ?: emptyList()).filter { it.dersId in gecerli }) },
        saatKurallari = saatKurallari ?: onceki.saatKurallari,
    )
}

object ProgramBicimi {
    const val EN_COK_HAFTA = 8
    /** P2 (2026-12-11): G satırına planlı saatler ve yapılan, H satırına saat kuralları eklendi. P1 de okunur. */
    private const val SURUM = "P2"
    private const val ESKI_SURUM = "P1"
    private const val YOK = "\u0000"
    /** Gün başına en çok blok (ağ çözücüsüyle aynı sınır); bozuk önbellek bundan fazlasını getiremez. */
    private const val EN_COK_BLOK = 48

    private fun e(s: String) = URLEncoder.encode(s, "UTF-8")
    private fun c(s: String) = URLDecoder.decode(s, "UTF-8")
    private fun b(v: Boolean) = if (v) "1" else "0"

    fun kodla(haftalar: List<ProgramHaftasi>): String = buildString {
        append(SURUM).append('\n')
        for (h in haftalar.takeLast(EN_COK_HAFTA)) {
            append(listOf("H", h.hafta, h.bugun, b(h.duzenlenebilir) + b(h.bugunDuzenlenebilir) + b(h.bugunIptalEdilebilir) +
                b(h.duzenlemeIzni), h.gunlukAzamiDk, e(h.imza), e(h.alindi?.toString() ?: ""), e(h.not ?: YOK),
                e(h.kapsamlar.joinToString(",") { it.anahtar }), e(h.iptalSebepleri.joinToString("\n")),
                h.saatKurallari?.let { "${it.enKisaDk},${it.enUzunDk},${it.enFazlaBlok}" } ?: "").joinToString("|"))
            append('\n')
            for (d in h.dersler) append("D|${d.id}|${e(d.ad)}|${e(d.renk)}\n")
            for (g in h.gunler) {
                append(listOf("G", g.gun, g.tarih, e(g.ad), b(g.iptal), e(g.iptalSebebi ?: YOK), b(g.gecmis), b(g.bugun),
                    g.plan.joinToString(";") { "${it.dersId}:${it.dk}" },
                    g.saatler.joinToString(";") { "${it.dersId}~${it.bas}~${it.bit}" },
                    g.yapilan?.let { y -> "=" + y.entries.joinToString(";") { "${it.key}:${it.value}" } } ?: "").joinToString("|"))
                append('\n')
            }
            append("-\n")
        }
    }

    fun coz(metin: String?): List<ProgramHaftasi> {
        if (metin == null) return emptyList()
        val satirlar = metin.split('\n')
        if (satirlar.firstOrNull() != SURUM && satirlar.firstOrNull() != ESKI_SURUM) return emptyList()
        val sonuc = mutableListOf<ProgramHaftasi>()
        var blok = mutableListOf<String>()
        for (s in satirlar.drop(1)) {
            if (s == "-") {
                runCatching { haftaCoz(blok) }.getOrNull()?.let { sonuc += it }
                blok = mutableListOf()
            } else if (s.isNotEmpty()) blok += s
        }
        return sonuc
    }

    private fun haftaCoz(blok: List<String>): ProgramHaftasi {
        val h = blok.first().split('|')
        require(h[0] == "H" && (h.size == 10 || h.size == 11))
        val bayrak = h[3]
        require(bayrak.length == 4)
        val dersler = blok.filter { it.startsWith("D|") }.map {
            val a = it.split('|'); ProgramDersi(a[1].toLong(), c(a[2]), c(a[3]))
        }
        val gunler = blok.filter { it.startsWith("G|") }.map {
            val a = it.split('|')
            require(a.size == 9 || a.size == 11)
            ProgramGunu(
                tarih = LocalDate.parse(a[2]), gun = a[1].toInt(), ad = c(a[3]),
                plan = if (a[8].isEmpty()) emptyList() else a[8].split(';').map { p ->
                    val (d, dk) = p.split(':'); ProgramKalemi(d.toLong(), dk.toInt())
                },
                iptal = a[4] == "1", iptalSebebi = c(a[5]).takeIf { it != YOK }, gecmis = a[6] == "1", bugun = a[7] == "1",
                // Ağ çözücüsü kadar katı: bozuk blok (ters / sıfır süreli, fazla) haftayı geçersiz kılar (hafta atlanır).
                saatler = if (a.size < 11 || a[9].isEmpty()) emptyList() else a[9].split(';').also { require(it.size <= EN_COK_BLOK) }
                    .map { p ->
                        val (d, bs, bt) = p.split('~')
                        PlanliBlok(d.toLong(), LocalTime.parse(bs), LocalTime.parse(bt)).also { require(it.bit.isAfter(it.bas)) }
                    },
                yapilan = if (a.size < 11 || !a[10].startsWith("=")) null else a[10].drop(1).split(';').filter { it.isNotEmpty() }
                    .associate { p -> val (d, dk) = p.split(':'); d.toLong() to dk.toInt().also { require(it in 0..2 * 24 * 60) } },
            )
        }
        require(gunler.size == 7)
        return ProgramHaftasi(
            hafta = LocalDate.parse(h[1]), bugun = LocalDate.parse(h[2]), dersler = dersler, gunler = gunler,
            duzenlenebilir = bayrak[0] == '1', bugunDuzenlenebilir = bayrak[1] == '1', bugunIptalEdilebilir = bayrak[2] == '1',
            duzenlemeIzni = bayrak[3] == '1', gunlukAzamiDk = h[4].toInt(), imza = c(h[5]),
            alindi = c(h[6]).takeIf { it.isNotEmpty() }?.let { OffsetDateTime.parse(it) },
            not = c(h[7]).takeIf { it != YOK },
            kapsamlar = c(h[8]).split(',').mapNotNull { ProgramKapsami.coz(it) },
            iptalSebepleri = c(h[9]).split('\n').filter { it.isNotEmpty() },
            saatKurallari = h.getOrNull(10)?.takeIf { it.isNotEmpty() }?.split(',')?.map { it.toInt() }
                ?.let { (k, u, n) ->
                    require(k in 1..60 && u in k..1440 && n in 1..EN_COK_BLOK)
                    SaatKurallari(k, u, n)
                },
        )
    }

    /**
     * Önbelleğe yeni haftayı ekler (aynı hafta varsa yerine geçer); en çok [EN_COK_HAFTA] kalır. Taşarsa bugüne EN UZAK
     * haftalar düşer (eşitlikte eskisi): geçmişte ya da ileride gezinmek bu/gelecek haftayı önbellekten atmasın;
     * hatırlatmalar ve Ana kart çevrimdışıyken onu okur.
     */
    fun ekle(l: List<ProgramHaftasi>, yeni: ProgramHaftasi): List<ProgramHaftasi> {
        val t = l.filterNot { it.hafta == yeni.hafta } + yeni
        if (t.size <= EN_COK_HAFTA) return t
        val buHafta = ProgramKurallari.pazartesi(yeni.bugun).toEpochDay()
        val dus = t.map { it.hafta }.filter { it != yeni.hafta }
            .sortedWith(compareByDescending<LocalDate> { kotlin.math.abs(it.toEpochDay() - buHafta) }.thenBy { it })
            .take(t.size - EN_COK_HAFTA).toSet()
        return t.filterNot { it.hafta in dus }
    }
}
