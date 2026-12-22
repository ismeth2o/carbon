package com.opus.sayac.veri

import java.net.URLDecoder
import java.net.URLEncoder
import java.time.LocalDate
import java.time.OffsetDateTime
import java.util.TreeMap

/*
 * PC ders geçmişi (`GET /v2/gecmis`, docs/sozlesme-esitleme.md §9): ham oturum değil, PC İstatistik sayfasının kullandığı
 * işlenmiş GÜNLÜK özet. Gün = PC'nin mantıksal günü (gün [PcGecmisi.gunBaslangicSaati]'nde değişir, core/gun.py).
 * Saf Kotlin (JVM birim testleri koşar). Saklama: KaliciYerelDepo (uygulamaya özel dosya, yedek/aktarma dışı);
 * telefon oturumlarındaki 35 gün sınırı bu veriye UYGULANMAZ.
 */

/** PC ders listesindeki ders ([arsiv]: PC'de arşivlenmiş; geçmişte süresi olabilir). */
data class GecmisDers(val id: Long, val ad: String, val renk: String, val arsiv: Boolean)

/** Bir mantıksal günün PC özeti. */
data class GecmisGun(
    val gun: LocalDate,
    /** Ders id -> net sn (molalar düşülmüş; telefondan gelip PC'ye kaydedilmiş oturumlar DAHİL). */
    val dersSn: Map<Long, Long>,
    /** 24 eleman: saat dilimine dağılmış süre (sn; PC dakika verir). Dizin 0 = 00:00-01:00 gerçek saat. */
    val saatSn: List<Long>,
    /** O günün blok süreleri (sn), PC blok kuralı. */
    val bloklarSn: List<Long>,
    /** O gün telefondan gelen net sn ([dersSn]'nin içinde). */
    val telefonSn: Long,
    /** Ders id -> 24 saatlik sn ([saatSn]'nin ders kırılımı). Eski PC/eski kayıt: boş (ders ayrımı bilinmez). */
    val dersSaatSn: Map<Long, List<Long>> = emptyMap(),
) {
    val toplamSn: Long get() = dersSn.values.sum()
}

/** Tek cevap sayfası. [sonraki] null: devam sayfası yok. */
data class GecmisSayfasi(
    val uretim: Long,
    val gunBaslangicSaati: Int,
    val gunlukHedefSn: Long?,
    val dersler: List<GecmisDers>,
    val gunler: List<GecmisGun>,
    val sonraki: LocalDate?,
)

/**
 * Bir çekişin kapsadığı günler ([bas]..[bit] dahil; null = sınırsız) ve çekişin BAŞLADIĞI an (telefon saati).
 * PC'ye gönderilmiş bir telefon oturumu, günü bir kapsamda ve kapsamın alınma anından önce bitmişse PC verisindedir.
 */
data class GecmisKapsami(val bas: LocalDate?, val bit: LocalDate?, val alindi: OffsetDateTime) {
    fun icerir(g: LocalDate): Boolean = (bas == null || !g.isBefore(bas)) && (bit == null || !g.isAfter(bit))

    /** [o]'nun tüm günleri bu kapsamda mı? */
    fun kapsar(o: GecmisKapsami): Boolean =
        (bas == null || (o.bas != null && !o.bas.isBefore(bas))) && (bit == null || (o.bit != null && !o.bit.isAfter(bit)))
}

data class PcGecmisi(
    /** Yalnız verisi olan günler, artan sırada. */
    val gunler: Map<LocalDate, GecmisGun> = emptyMap(),
    val dersler: List<GecmisDers> = emptyList(),
    val gunBaslangicSaati: Int = 4,
    /** PC'deki günlük hedef (yoksa null). */
    val gunlukHedefSn: Long? = null,
    val kapsamlar: List<GecmisKapsami> = emptyList(),
) {
    /** Hiç çekilmedi. */
    val bos: Boolean get() = kapsamlar.isEmpty()

    /** [g] gününün PC verisinin en son alındığı an; o gün hiç çekilmediyse null. */
    fun alindi(g: LocalDate): OffsetDateTime? =
        kapsamlar.filter { it.icerir(g) }.maxByOrNull { it.alindi.toInstant() }?.alindi

    /**
     * PC ders bazlı saat gönderiyor (en az bir günde var) ama saklı günlerin bazıları bu alandan önce çekilmiş: bir
     * kez tüm geçmiş yeniden çekilmeli (düzenli eşitleme yalnız son 7 günü tazeler). Yeni PC, en az 25 dk'lık dersi
     * olan her güne ders saati yollar (bir saatte ≥ 1 dk), bu yüzden tam çekişten sonra bu yanlışa döner, döngü olmaz.
     */
    val dersSaatiYenilenmeli: Boolean
        get() = gunler.values.any { it.dersSaatSn.isNotEmpty() } &&
            gunler.values.any { g -> g.dersSaatSn.isEmpty() && g.dersSn.values.any { it >= 25 * 60 } }

    val sonAlindi: OffsetDateTime? get() = kapsamlar.maxByOrNull { it.alindi.toInstant() }?.alindi

    /** PC'nin mantıksal günü: zamanın kendi yerel saatinden [gunBaslangicSaati] saat geri (core/gun.py). */
    fun pcGunu(t: OffsetDateTime): LocalDate = t.minusHours(gunBaslangicSaati.toLong()).toLocalDate()

    companion object {
        /** Saklanan kapsam kaydı üst sınırı (eskiler atılır; atılan kapsamın günleri "çekilmemiş" sayılır). */
        const val EN_COK_KAPSAM = 32
    }
}

/**
 * Sayfayı geçmişe işler. [kapsamBas]..[kapsamBit] (dahil, null = sınırsız) arasındaki ESKİ günler silinir — PC yalnız
 * verisi olan günleri listeler, PC'de silinen gün böylece telefonda da kalkar — ve sayfanın bu aralıktaki günleri
 * yazılır. Ders listesi, gün başlangıç saati ve hedef sayfadakiyle değişir. Kapsam [alindi] ile eklenir.
 */
fun PcGecmisi.sayfaEkle(s: GecmisSayfasi, kapsamBas: LocalDate?, kapsamBit: LocalDate?, alindi: OffsetDateTime): PcGecmisi {
    val yeniKapsam = GecmisKapsami(kapsamBas, kapsamBit, alindi)
    val g = TreeMap(gunler)
    g.keys.removeAll { yeniKapsam.icerir(it) }
    s.gunler.filter { yeniKapsam.icerir(it.gun) }.forEach { g[it.gun] = it }
    return PcGecmisi(
        gunler = g,
        dersler = s.dersler,
        gunBaslangicSaati = s.gunBaslangicSaati,
        gunlukHedefSn = s.gunlukHedefSn,
        kapsamlar = kapsamEkle(kapsamlar, yeniKapsam),
    )
}

/**
 * Kapsam listesine ekler: yenisinin tümüyle kapsadığı daha eski kayıtlar atılır; aynı çekişin (aynı an) bitişik
 * sayfaları tek kayıtta birleşir; en çok [PcGecmisi.EN_COK_KAPSAM] kayıt (en yeniler) kalır.
 */
internal fun kapsamEkle(l: List<GecmisKapsami>, yeni: GecmisKapsami): List<GecmisKapsami> {
    var sonuc = l.filterNot { yeni.kapsar(it) && !it.alindi.isAfter(yeni.alindi) }
    val ayniCekis = sonuc.firstOrNull { it.alindi.toInstant() == yeni.alindi.toInstant() && bitisik(it, yeni) }
    sonuc = if (ayniCekis != null) {
        sonuc - ayniCekis + GecmisKapsami(
            if (ayniCekis.bas == null || yeni.bas == null) null else minOf(ayniCekis.bas, yeni.bas),
            if (ayniCekis.bit == null || yeni.bit == null) null else maxOf(ayniCekis.bit, yeni.bit),
            yeni.alindi,
        )
    } else sonuc + yeni
    return sonuc.sortedBy { it.alindi.toInstant() }.takeLast(PcGecmisi.EN_COK_KAPSAM)
}

private fun bitisik(a: GecmisKapsami, b: GecmisKapsami): Boolean {
    // [a] ile [b] üst üste biniyor ya da arada gün yok.
    val aBit = a.bit?.plusDays(1)
    val bBit = b.bit?.plusDays(1)
    val aOnce = aBit == null || b.bas == null || !b.bas.isAfter(aBit)
    val bOnce = bBit == null || a.bas == null || !a.bas.isAfter(bBit)
    return aOnce && bOnce
}

/*
 * Kalıcı biçim (satır tabanlı; URL kodlu alanlar). Günler + dersler + ayarlar tek dosyada; kapsamlar küçük ve her
 * eşitlemede değiştiği için ayrı (anahtar-değer deposunda) tutulur. Bozuk satır atlanır.
 */
internal object GecmisBicimi {
    private const val BASLIK = "pcgecmis1"

    private fun e(s: String) = URLEncoder.encode(s, "UTF-8")
    private fun c(s: String) = URLDecoder.decode(s, "UTF-8")

    fun kodla(p: PcGecmisi): String = buildString {
        append(BASLIK).append('\n')
        append("ayar,").append(p.gunBaslangicSaati).append(',').append(p.gunlukHedefSn?.toString() ?: "-").append('\n')
        for (d in p.dersler) {
            append("ders,").append(d.id).append(',').append(e(d.ad)).append(',').append(e(d.renk)).append(',')
                .append(if (d.arsiv) '1' else '0').append('\n')
        }
        for (g in p.gunler.values) {
            append("gun,").append(g.gun).append(',').append(g.telefonSn).append(',')
            append(g.dersSn.entries.joinToString(";") { "${it.key}:${it.value}" }).append(',')
            append(g.saatSn.joinToString(";")).append(',')
            append(g.bloklarSn.joinToString(";"))
            // 7. alan (isteğe bağlı): ders saatleri "id:s0|s1|…|s23;…" — eski sürüm bu alanı okumaz
            if (g.dersSaatSn.isNotEmpty()) {
                append(',').append(g.dersSaatSn.entries.joinToString(";") { "${it.key}:${it.value.joinToString("|")}" })
            }
            append('\n')
        }
    }

    /** Metin bu biçimde (ilk satır tam olarak başlık) mi? Değilse dosya bozuk sayılır. */
    fun gecerliMi(metin: String?): Boolean = metin != null && metin.substringBefore('\n') == BASLIK

    /** Bozuk/başka biçimli metinde boş geçmiş (kapsamsız) döner. */
    fun coz(metin: String?): PcGecmisi {
        if (metin == null || !metin.startsWith(BASLIK)) return PcGecmisi()
        var saat = 4
        var hedef: Long? = null
        val dersler = mutableListOf<GecmisDers>()
        val gunler = TreeMap<LocalDate, GecmisGun>()
        for (satir in metin.split('\n').drop(1)) {
            if (satir.isEmpty()) continue
            satirCoz {
                val a = satir.split(',')
                when (a[0]) {
                    "ayar" -> { saat = a[1].toInt().coerceIn(0, 23); hedef = a[2].takeIf { it != "-" }?.toLong() }
                    "ders" -> dersler += GecmisDers(a[1].toLong(), c(a[2]), c(a[3]), a[4] == "1")
                    "gun" -> {
                        val gun = LocalDate.parse(a[1])
                        val ders = if (a[3].isEmpty()) emptyMap() else a[3].split(';').associate {
                            val (k, v) = it.split(':'); k.toLong() to v.toLong()
                        }
                        val s = a[4].split(';').map { it.toLong() }
                        require(s.size == 24)
                        val k = if (a[5].isEmpty()) emptyList() else a[5].split(';').map { it.toLong() }
                        val sd = if (a.size < 7 || a[6].isEmpty()) emptyMap() else a[6].split(';').associate {
                            val (kim, v) = it.split(':')
                            val l = v.split('|').map { x -> x.toLong() }
                            require(l.size == 24)
                            kim.toLong() to l
                        }
                        gunler[gun] = GecmisGun(gun, ders, s, k, a[2].toLong(), sd)
                    }
                }
            }
        }
        return PcGecmisi(gunler, dersler, saat, hedef)
    }

    fun kapsamKodla(l: List<GecmisKapsami>): String =
        l.joinToString("\n") { "${it.bas ?: "-"},${it.bit ?: "-"},${it.alindi}" }

    fun kapsamCoz(metin: String?): List<GecmisKapsami> =
        metin?.takeIf { it.isNotEmpty() }?.split('\n')?.mapNotNull { satir ->
            runCatching {
                val a = satir.split(',')
                GecmisKapsami(a[0].takeIf { it != "-" }?.let(LocalDate::parse), a[1].takeIf { it != "-" }?.let(LocalDate::parse),
                    OffsetDateTime.parse(a[2]))
            }.getOrNull()
        } ?: emptyList()
}

/** Tek kayıt satırını çözer; bozuksa atlanır (açılışı engellemez). */
private inline fun satirCoz(blok: () -> Unit) {
    try { blok() } catch (e: Exception) { /* bozuk satır atlanır */ }
}
