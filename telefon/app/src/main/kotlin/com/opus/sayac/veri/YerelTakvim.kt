package com.opus.sayac.veri

/*
 * Telefondan eklenen saatli engel saatleri (bağlantı olmadan da). Kurallar:
 *  - Eklenen saat HEMEN uygulanır (telefon engeli; PC'ye ulaşılamasa da).
 *  - Eklendikten sonraki ilk 5 dakika (yanlışlık payı) yalnız telefonda durur; bu sürede değiştirilebilir ya da
 *    kaldırılabilir. Süre açılıştan geçen süreyle (elapsedRealtime) ölçülür ve aynı açılışta (BOOT_COUNT) geçerlidir:
 *    telefon saatini değiştirmek süreyi uzatmaz; yeniden başlatınca süre kapanmış sayılır. Ayrıca güvenli saat de 5 dk
 *    (+ küçük pay) içinde olmalıdır.
 *  - Süre bitince (ya da "Şimdi gönder" ile) saat kilitlenir: yalnız bilgisayara EKLEME olarak gider. Bilgisayardaki
 *    kural (kaldırma / kısaltma ancak ertesi gece yarısında) böylece hiç atlanmaz: PC hiçbir zaman telefondan
 *    gevşetme almaz. Kilitli saat telefonda, PC kabul edene dek uygulanmaya devam eder.
 * Saf Kotlin (Android yok): EngelMerkezi saatleri verir, testler doğrudan çağırır.
 */

/** Telefondan eklenmiş, PC'ye henüz ulaşmamış saat. [gecenMs]/[acilis]/[sn]: ekleme anı (açılıştan geçen süre,
 *  açılış sayacı, güvenli saat epoch sn). [kilitli]: artık değiştirilemez (gönderilecek). [hata]: PC'nin son reddi. */
data class YerelEk(
    val id: Long,
    val pencereler: List<TakvimPenceresi>,
    val gecenMs: Long,
    val acilis: Int,
    val sn: Long,
    val kilitli: Boolean = false,
    val hata: String? = null,
)

/** Cihazın şimdiki ölçümü: açılıştan geçen süre (ms), açılış sayacı (okunamazsa -1), güvenli saat (epoch sn). */
data class CihazAni(val gecenMs: Long, val acilis: Int, val sn: Long)

object YerelTakvimKurali {
    /** Değiştirme / kaldırma süresi. */
    const val DUZENLEME_MS = 5 * 60_000L
    /** Güvenli saatin (PC'ye çekilebilir) küçük sapma payı. */
    const val SAAT_PAYI_SN = 30L
    /** Kuyrukta en çok saat (PC'ye ulaşamayan telefonda sınırsız büyümesin). */
    const val EN_FAZLA = 20

    /** Bu saat şimdi değiştirilebilir / kaldırılabilir mi? Şüphede (açılış okunamadı, eksi fark) HAYIR. */
    fun duzenlenebilir(e: YerelEk, a: CihazAni): Boolean = kalanMs(e, a) > 0L

    /** Değiştirme süresinden kalan (ms); kapalıysa 0. */
    fun kalanMs(e: YerelEk, a: CihazAni): Long {
        if (e.kilitli || e.acilis < 0 || a.acilis != e.acilis) return 0L
        val gecen = a.gecenMs - e.gecenMs
        if (gecen < 0L || gecen >= DUZENLEME_MS) return 0L
        val saatFarki = a.sn - e.sn
        if (saatFarki < -SAAT_PAYI_SN || saatFarki > DUZENLEME_MS / 1000 + SAAT_PAYI_SN) return 0L
        return DUZENLEME_MS - gecen
    }

    /** Kuyruktaki tüm pencereler (kilitli ya da değil: hepsi telefonda uygulanır). */
    fun pencereler(liste: List<YerelEk>): List<TakvimPenceresi> = TakvimKurali.normallestir(liste.flatMap { it.pencereler })

    /** Yeni saat girdisi için Türkçe hata | null. [istenen]: PC'nin bilinen istenen takvimi. */
    fun eklemeHatasi(liste: List<YerelEk>, istenen: List<TakvimPenceresi>, yeni: List<TakvimPenceresi>): String? {
        if (yeni.isEmpty()) return "En az bir gün seç."
        if (liste.size >= EN_FAZLA) return "Bilgisayara gönderilmeyi bekleyen çok saat var. Bilgisayarla eşitlenince yeniden ekleyebilirsin."
        return TakvimKurali.dogrula(yeni) ?: TakvimKurali.dogrula(TakvimKurali.normallestir(istenen + pencereler(liste) + yeni))
    }

    /** [gunler]e bas–bit (bit 0 = 24:00) penceresini ekler. Kurala uymuyorsa null. */
    fun ekle(
        liste: List<YerelEk>, istenen: List<TakvimPenceresi>, id: Long, gunler: Collection<Int>, bas: Int, bit: Int, a: CihazAni,
    ): List<YerelEk>? {
        val p = pencereYap(gunler, bas, bit)
        if (eklemeHatasi(liste, istenen, p) != null) return null
        return liste + YerelEk(id, p, a.gecenMs, a.acilis, a.sn)
    }

    /** Süre içindeyse [id]yi yeni saatle değiştirir (ekleme anı AYNI kalır: süre uzamaz). Değilse null. */
    fun degistir(
        liste: List<YerelEk>, istenen: List<TakvimPenceresi>, id: Long, gunler: Collection<Int>, bas: Int, bit: Int, a: CihazAni,
    ): List<YerelEk>? {
        val e = liste.firstOrNull { it.id == id }?.takeIf { duzenlenebilir(it, a) } ?: return null
        val p = pencereYap(gunler, bas, bit)
        val digerleri = liste.filterNot { it.id == id }
        if (eklemeHatasi(digerleri, istenen, p) != null) return null
        return liste.map { if (it.id == id) e.copy(pencereler = p) else it }
    }

    /** Süre içindeyse [id]yi kaldırır; değilse null (kilitli saat yalnız PC'den, ertelenmiş kuralla kalkar). */
    fun kaldir(liste: List<YerelEk>, id: Long, a: CihazAni): List<YerelEk>? {
        liste.firstOrNull { it.id == id }?.takeIf { duzenlenebilir(it, a) } ?: return null
        return liste.filterNot { it.id == id }
    }

    /** "Şimdi gönder": değiştirme süresini erken kapatır (geri açılmaz). */
    fun kilitle(liste: List<YerelEk>, id: Long): List<YerelEk> = liste.map { if (it.id == id) it.copy(kilitli = true) else it }

    /** PC'ye gidecekler: kilitli ya da süresi geçmiş olanlar. */
    fun gonderilecekler(liste: List<YerelEk>, a: CihazAni): List<YerelEk> = liste.filterNot { duzenlenebilir(it, a) }

    /** Süresi geçmişleri kalıcı olarak kilitler (saat sonradan geri alınsa da süre yeniden açılmasın). */
    fun suresiGecenleriKilitle(liste: List<YerelEk>, a: CihazAni): List<YerelEk> =
        liste.map { if (!it.kilitli && !duzenlenebilir(it, a)) it.copy(kilitli = true) else it }

    /** PC'nin şimdiki ve istenen takvimi kapsadığı saatler kuyruktan düşer (artık PC'de). */
    fun pcKapsayanlariDus(liste: List<YerelEk>, c: TakvimCizelgesi?, an: Long, idler: Set<Long>): List<YerelEk> {
        c ?: return liste
        val simdiki = TakvimKurali.normallestir(TakvimKurali.etkin(c.surumler, an))
        val istenen = TakvimKurali.normallestir(TakvimKurali.istenen(c))
        return liste.filterNot { it.id in idler && TakvimKurali.kapsar(simdiki, it.pencereler) && TakvimKurali.kapsar(istenen, it.pencereler) }
    }

    /**
     * PC'ye gönderilecek istenen takvim: PC'nin istenen takvimi + [gid] saatleri (yalnız EKLEME; PC'nin takviminden hiçbir
     * şey çıkmaz). PC zaten kapsıyorsa null (gönderilecek bir şey yok).
     */
    fun gonderimTakvimi(c: TakvimCizelgesi, gid: List<YerelEk>): List<TakvimPenceresi>? {
        val istenen = TakvimKurali.normallestir(TakvimKurali.istenen(c))
        val ek = pencereler(gid)
        if (TakvimKurali.kapsar(istenen, ek)) return null
        return TakvimKurali.normallestir(istenen + ek)
    }

    /** PC takvimi + kuyruk: kararı bu verir. Kuyruk her sürüme eklenir (yalnız sıkılaştırır). */
    fun ekliTakvim(c: TakvimCizelgesi?, liste: List<YerelEk>): TakvimCizelgesi? {
        if (liste.isEmpty()) return c
        val ek = pencereler(liste)
        if (c == null) return TakvimCizelgesi(TakvimKurali.VARSAYILAN_OFSET_DK, listOf(TakvimSurumu(0L, ek)))
        if (c.surumler.isEmpty()) return c.copy(surumler = listOf(TakvimSurumu(0L, ek)))
        return c.copy(surumler = c.surumler.map { it.copy(pencereler = TakvimKurali.birlesim(it.pencereler, ek)) })
    }

    private fun pencereYap(gunler: Collection<Int>, bas: Int, bit: Int): List<TakvimPenceresi> {
        val b = if (bit == 0) 1440 else bit
        return TakvimKurali.normallestir(gunler.distinct().map { TakvimPenceresi(it, bas, b) })
    }

    // ---------------------------------------------------------------- kalıcı kayıt
    /** "y1;id,gecenMs,acilis,sn,kilitli,g-b-e/g-b-e;..." (hata metni saklanmaz: sonraki denemede yeniden gelir). */
    fun kayda(liste: List<YerelEk>): String = buildString {
        append("y1")
        liste.forEach { e ->
            append(';').append(e.id).append(',').append(e.gecenMs).append(',').append(e.acilis).append(',').append(e.sn)
            append(',').append(if (e.kilitli) 1 else 0).append(',')
            append(e.pencereler.joinToString("/") { "${it.gun}-${it.bas}-${it.bit}" })
        }
    }

    /** Bozuk kayıt: okunamayan girdi atılır, okunabilenler kalır. */
    fun kayittan(m: String?): List<YerelEk> {
        if (m.isNullOrEmpty()) return emptyList()
        val p = m.split(';')
        if (p[0] != "y1") return emptyList()
        return p.drop(1).take(EN_FAZLA).mapNotNull { parca ->
            runCatching {
                val a = parca.split(',')
                require(a.size == 6)
                val pencereler = a[5].split('/').map { x ->
                    val (g, b, e) = x.split('-').map { it.toInt() }
                    TakvimPenceresi(g, b, e)
                }
                require(pencereler.isNotEmpty() && TakvimKurali.yapiGecerli(pencereler))
                YerelEk(a[0].toLong(), pencereler, a[1].toLong(), a[2].toInt(), a[3].toLong(), a[4] == "1")
            }.getOrNull()
        }
    }
}
