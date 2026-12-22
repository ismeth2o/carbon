package com.opus.sayac.veri

import java.time.Instant
import java.time.ZoneOffset

/*
 * Saatli engel (2026-12-12; sözleşme telefon/SOZLESME-KOD.md "Saatli engel"; PC karşılığı
 * services/takvim_engel_servisi.py). Saf Kotlin, Android'siz.
 *
 * Haftanın günlerine saat pencereleri: pencere içinde engel KENDİLİĞİNDEN açılır (telefonda VPN/DNS + uygulama içi
 * engel). Takvim SÜRÜMLÜDÜR: her sürüm `gecerli` (epoch sn) anından itibaren geçerlidir; bir andaki takvim = geçerlisi
 * o ana eşit ya da önce olan EN YENİ sürüm; an ilk sürümden önceyse (saat geri alındı) İLK sürüm.
 * Gün sınırları sabit ofsetle (+03:00, PC'nin `ofset_dk`'sı) hesaplanır; telefonun saat dilimi kararı etkilemez.
 *
 * Kesinlik: PC kaynaktır, ama telefon PC'den gelen yeni takvimi [TakvimKurali.birlestir] ile uygular: kendi güvenli
 * saatiyle hesapladığı kapıya (en az 1 saat sonraki ilk gece yarısı) dek eski önbellek ile yeninin BİRLEŞİMİ geçerlidir,
 * kapıdan sonra yeni. Böylece ne PC'nin saati ileri alınarak ne de telefondan yazarak takvim hemen gevşetilemez;
 * artırma (ekleme/uzatma) hemen geçerli olur.
 */

/** Bir pencere: [gun] 0..6 (0 = Pazartesi), [bas]/[bit] gün içinde dakika (bit en çok 1440 = 24:00). */
data class TakvimPenceresi(val gun: Int, val bas: Int, val bit: Int)

/** [gecerli] epoch sn anından itibaren geçerli takvim (normalleştirilmiş: sıralı, gün içinde birleşik). */
data class TakvimSurumu(val gecerli: Long, val pencereler: List<TakvimPenceresi>)

/**
 * Telefondaki takvim. [ofsetDk]: gün sınırlarının ofseti (PC: 180). [imza]/[gevsetmeIzni]: PC'nin son cevabı
 * (düzenleme için; karar bunlara bakmaz).
 */
data class TakvimCizelgesi(
    val ofsetDk: Int,
    val surumler: List<TakvimSurumu>,
    val imza: String = "",
    val gevsetmeIzni: Boolean = false,
    /** Günde 1 acil hak (Aşama 3; bkz. veri/AcilHak.kt). Yalnız PC cevabından; null: PC bilgisi yok (eski PC). */
    val acil: AcilHak? = null,
    /**
     * Telefonun KENDİ saatiyle sonu görülmüş en geç acil günü (epoch gün) | null. O gün (ve öncesi) için gelen acil
     * hak bir daha engeli kaldırmaz: PC ve telefon saati birlikte geri alınıp telefon yeniden başlatılsa da dünkü
     * hak bugün yeniden kullanılamaz (güvenlik G02). Yalnız büyür; [AcilKurali.gecenGunuIsle].
     */
    val acilGectiGun: Long? = null,
)

/** Süren pencere: [basSn]/[bitSn] bu haftaki gerçek anlar (epoch sn). */
data class AktifPencere(val pencere: TakvimPenceresi, val basSn: Long, val bitSn: Long)

/** Arayüz satırı: aynı saatli pencereler tek satırda ("Hafta içi · 17:00–19:00"). */
data class TakvimSatiri(val gunler: List<Int>, val bas: Int, val bit: Int, val metin: String)

/** `POST /v2/takvim-engel` sonucu. [kod]: hemen | ertelendi | degisiklik_yok | izin_yok | degisti | kural. */
data class TakvimSonucu(
    val tamam: Boolean,
    val kod: String,
    val mesaj: String?,
    val gecerli: Long?,
    val takvim: TakvimCizelgesi?,
)

object TakvimKurali {
    const val EN_KISA_DK = 15
    const val GUNLUK_EN_FAZLA = 6
    const val EN_FAZLA_GIRDI = 60
    const val EN_FAZLA_SURUM = 8
    const val BEKLEME_SN = 3600L
    const val GUN_SN = 86_400L
    const val VARSAYILAN_OFSET_DK = 180
    /** Kayıtta / PC cevabında bir sürümde en çok pencere. Birleşim sürümleri (eski ∪ yeni; PC'nin "hemen" sürümü)
     *  günde 6'yı ve toplam 60'ı aşabilir: yapı sınırı (pencere ≥ 15 dk, araları ≥ 1 dk: günde en çok 90). */
    const val EN_FAZLA_KAYIT_PENCERE = 7 * 96
    /** Kabul edilen en geç sürüm anı (2100-01-01): bozuk / düşmanca cevapta tarih hesapları taşmasın. */
    const val EN_GEC_GECERLI = 4_102_444_800L
    val GUN_KISA = listOf("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
    val GUN_UZUN = listOf("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")

    // ---------------------------------------------------------------- zaman
    fun gunIndeksi(t: Long, ofsetSn: Long): Long = Math.floorDiv(t + ofsetSn, GUN_SN)
    fun geceYarisi(gun: Long, ofsetSn: Long): Long = gun * GUN_SN - ofsetSn
    fun haftaGunu(gun: Long): Int = Math.floorMod(gun + 3, 7L).toInt()      // 1970-01-01 Perşembe

    /** Azaltmanın en erken geçerli olacağı an: simdi + 1 saatten sonraki (ya da eşit) ilk yerel gece yarısı. */
    fun gevsetmeAni(simdi: Long, ofsetSn: Long): Long {
        val esik = simdi + BEKLEME_SN
        val g = gunIndeksi(esik, ofsetSn)
        val m = geceYarisi(g, ofsetSn)
        return if (m >= esik) m else geceYarisi(g + 1, ofsetSn)
    }

    // ---------------------------------------------------------------- takvim
    /** Sıralar; aynı günde çakışan ya da uç uca pencereleri birleştirir; boşları atar. */
    fun normallestir(p: List<TakvimPenceresi>): List<TakvimPenceresi> {
        val sonuc = mutableListOf<TakvimPenceresi>()
        p.filter { it.bit > it.bas }.groupBy { it.gun }.toSortedMap().forEach { (_, liste) ->
            var acik: TakvimPenceresi? = null
            for (x in liste.sortedWith(compareBy({ it.bas }, { it.bit }))) {
                val a = acik
                acik = if (a != null && x.bas <= a.bit) a.copy(bit = maxOf(a.bit, x.bit)) else { a?.let(sonuc::add); x }
            }
            acik?.let(sonuc::add)
        }
        return sonuc
    }

    /** Kurala uymuyorsa Türkçe neden, uyuyorsa null (PC aynı kuralı yeniden uygular). */
    fun dogrula(p: List<TakvimPenceresi>): String? {
        if (p.size > EN_FAZLA_GIRDI) return "En çok $EN_FAZLA_GIRDI saat aralığı eklenebilir."
        for (x in p) {
            if (x.gun !in 0..6 || x.bas !in 0 until 1440 || x.bit !in 1..1440) return "Saat aralığı geçersiz."
            if (x.bit <= x.bas) return "${saatYaz(x.bas)}–${saatYaz(x.bit)}: bitiş saati başlangıçtan sonra olmalı."
            if (x.bit - x.bas < EN_KISA_DK) {
                return "${saatYaz(x.bas)}–${saatYaz(x.bit)}: bir saat aralığı en az $EN_KISA_DK dakika olmalı."
            }
        }
        val n = normallestir(p)
        for (g in 0..6) if (n.count { it.gun == g } > GUNLUK_EN_FAZLA) {
            return "${GUN_UZUN[g]} için en çok $GUNLUK_EN_FAZLA ayrı saat aralığı olabilir."
        }
        return null
    }

    /**
     * Saklanan / PC'den gelen sürüm için YAPI denetimi ([dogrula] kullanıcı girdisi içindir): aralıklar geçerli ve en az
     * [EN_KISA_DK]; günlük 6 / toplam 60 sınırı YOK (birleşim sürümleri bunları aşar; aşınca önbellek atılırsa telefon
     * takvimi çevrimdışı uygulayamaz ve bir sonraki PC cevabına ertelemesiz güvenirdi).
     */
    fun yapiGecerli(p: List<TakvimPenceresi>): Boolean =
        p.size <= EN_FAZLA_KAYIT_PENCERE &&
            p.all { it.gun in 0..6 && it.bas in 0 until 1440 && it.bit in 1..1440 && it.bit - it.bas >= EN_KISA_DK }

    fun birlesim(a: List<TakvimPenceresi>, b: List<TakvimPenceresi>) = normallestir(a + b)

    /** a, b'nin her anını kapsıyor mu (a ⊇ b)? a normalleştirilmiş olmalı. */
    fun kapsar(a: List<TakvimPenceresi>, b: List<TakvimPenceresi>): Boolean =
        b.all { x -> a.any { it.gun == x.gun && it.bas <= x.bas && x.bit <= it.bit } }

    fun surumleriNormallestir(s: List<TakvimSurumu>): List<TakvimSurumu> {
        val sozluk = sortedMapOf<Long, List<TakvimPenceresi>>()
        s.forEach { sozluk[it.gecerli] = normallestir(it.pencereler) }
        val sonuc = mutableListOf<TakvimSurumu>()
        sozluk.forEach { (g, p) -> if (sonuc.lastOrNull()?.pencereler != p) sonuc += TakvimSurumu(g, p) }
        return sonuc
    }

    /** [an]daki takvim (ilk sürümden önce: ilk sürüm). */
    fun etkin(s: List<TakvimSurumu>, an: Long): List<TakvimPenceresi> {
        if (s.isEmpty()) return emptyList()
        var secilen = s[0].pencereler
        for (x in s) if (x.gecerli <= an) secilen = x.pencereler else break
        return secilen
    }

    fun aktif(c: TakvimCizelgesi?, an: Long): AktifPencere? {
        c ?: return null
        if (AcilKurali.bugunKalkti(c, an)) return null                    // PC'nin verdiği acil hak: bugün kalktı
        val ofset = c.ofsetDk * 60L
        val gun = gunIndeksi(an, ofset)
        val yarisi = geceYarisi(gun, ofset)
        val dk = ((an - yarisi) / 60).toInt()
        val hg = haftaGunu(gun)
        val p = etkin(c.surumler, an).firstOrNull { it.gun == hg && it.bas <= dk && dk < it.bit } ?: return null
        return AktifPencere(p, yarisi + p.bas * 60L, yarisi + p.bit * 60L)
    }

    /** (an, başlangıç mı) — [bas]'tan sonra [ufuk] içinde kararın değişebileceği anlar (pencere başı/sonu, sürüm). */
    private fun sinirlar(c: TakvimCizelgesi, bas: Long, ufuk: Long): List<Pair<Long, Boolean>> {
        val ofset = c.ofsetDk * 60L
        val s = c.surumler
        val aday = mutableSetOf<Pair<Long, Boolean>>()
        s.filter { it.gecerli in (bas + 1)..(bas + ufuk) }.forEach { aday += it.gecerli to false }
        for (surum in s) {
            for (gun in gunIndeksi(bas, ofset)..gunIndeksi(bas + ufuk, ofset)) {
                val hg = haftaGunu(gun)
                val yarisi = geceYarisi(gun, ofset)
                for (p in surum.pencereler) {
                    if (p.gun != hg) continue
                    for ((an, basMi) in listOf(yarisi + p.bas * 60L to true, yarisi + p.bit * 60L to false)) {
                        if (an in (bas + 1)..(bas + ufuk) && etkin(s, if (basMi) an else an - 1) == surum.pencereler) {
                            aday += an to basMi
                        }
                    }
                }
            }
        }
        return aday.sortedBy { it.first }
    }

    /** Kararın kendiliğinden değişebileceği ilk an (epoch sn) | null. Zamanlayıcı/alarm için. */
    fun sonrakiSinir(c: TakvimCizelgesi?, an: Long, ufuk: Long = 8 * GUN_SN): Long? =
        c?.let { listOfNotNull(sinirlar(it, an, ufuk).firstOrNull()?.first, AcilKurali.bitisi(it, an)).minOrNull() }

    /** [an]dan sonra başlayacak ilk pencere | null. */
    fun siradaki(c: TakvimCizelgesi?, an: Long, ufuk: Long = 8 * GUN_SN): AktifPencere? {
        c ?: return null
        return sinirlar(c, an, ufuk).filter { it.second }.firstNotNullOfOrNull { aktif(c, it.first) }
    }

    /** Şimdi etkin olandan önceki sürümleri atar (etkin + gelecek kalır). */
    fun budanmis(c: TakvimCizelgesi, an: Long): TakvimCizelgesi {
        val s = surumleriNormallestir(c.surumler)
        val i = s.indexOfLast { it.gecerli <= an }
        return c.copy(surumler = if (i <= 0) s else s.drop(i))
    }

    /**
     * PC'den gelen [yeni] takvimi telefondaki [eski] önbelleğe uygular. [simdi]: karar saati (PC'ye çekilen güvenli
     * saat); [simdi2]: telefonun KENDİ güvenli saati (PC saati onu değiştirmez; verilmezse aynı). İki saatin erkeninden
     * kapıya dek her an eski ∪ yeni; kapı = iki saatle hesaplanan gevşetme anlarının geçi; kapıdan sonra yeni. Artırma
     * hemen, azaltma en erken kapıda: PC saati ileri / geri alınsa da kapı telefonun kendi saatine göre öne gelmez.
     */
    fun birlestir(eski: TakvimCizelgesi?, yeni: TakvimCizelgesi, simdi: Long, simdi2: Long = simdi): TakvimCizelgesi {
        // Acil hak alanını göndermeyen cevap (ör. yalnız takvimi taşıyan POST cevabı) önbellektekini silmez: hak yalnız
        // PC'nin verdiği gün için geçerlidir, gün geçince kendiliğinden etkisizdir.
        // Telefonun saatine göre GELECEK bir gün için gelen acil alınmaz (PC saati ileri alınarak yarının hakkı bugünden
        // önbelleğe yazılamasın; güvenlik G02): önbellekteki kalır, gün gelince PC'nin sonraki cevabıyla gelir.
        val yAcil = yeni.acil?.takeIf { AcilKurali.kabulEdilir(it, minOf(simdi, simdi2), yeni.ofsetDk) }
        val y = yeni.copy(
            surumler = surumleriNormallestir(yeni.surumler),
            acil = yAcil ?: eski?.acil,
            acilGectiGun = listOfNotNull(eski?.acilGectiGun, yeni.acilGectiGun).maxOrNull(),
        )
        val bas = minOf(simdi, simdi2)
        if (eski == null || eski.surumler.isEmpty()) return budanmis(y, bas).let(::kirp)
        val e = eski.copy(surumler = surumleriNormallestir(eski.surumler))
        val ofset = y.ofsetDk * 60L
        val kapi = maxOf(gevsetmeAni(simdi, ofset), gevsetmeAni(simdi2, ofset))
        val anlar = (listOf(bas) + (e.surumler + y.surumler).map { it.gecerli }.filter { it in (bas + 1) until kapi })
            .distinct().sorted()
        val once = anlar.map { TakvimSurumu(it, birlesim(etkin(e.surumler, it), etkin(y.surumler, it))) }
        val sonra = listOf(TakvimSurumu(kapi, etkin(y.surumler, kapi))) + y.surumler.filter { it.gecerli > kapi }
        return kirp(y.copy(surumler = surumleriNormallestir(once + sonra)))
    }

    /** Sürüm sınırı: en çok 2 * EN_FAZLA_SURUM; en ERKEN sürümler kalır (uzak gelecekteki gevşetme düşerse takvim
     *  yalnız daha sıkı kalır, PC'den yeniden gelir). */
    private fun kirp(c: TakvimCizelgesi): TakvimCizelgesi =
        if (c.surumler.size <= 2 * EN_FAZLA_SURUM) c else c.copy(surumler = c.surumler.take(2 * EN_FAZLA_SURUM))

    /** Kullanıcının istediği (en son) takvim: bekleyen azaltma varsa o. */
    fun istenen(c: TakvimCizelgesi?): List<TakvimPenceresi> = c?.surumler?.lastOrNull()?.pencereler.orEmpty()

    /** Bekleyen (gelecekte geçerli olacak) değişikliğin anı | null. */
    fun bekleyenAni(c: TakvimCizelgesi?, an: Long): Long? = c?.surumler?.lastOrNull()?.gecerli?.takeIf { it > an }

    /** Telefondan istenen değişiklik takvimi azaltıyor mu (şimdiki ya da istenen takvimi daraltıyor)? */
    fun gevsetirMi(c: TakvimCizelgesi?, istenen: List<TakvimPenceresi>, an: Long): Boolean {
        val n = normallestir(istenen)
        val s = c?.surumler.orEmpty()
        return !kapsar(n, etkin(s, an)) || !kapsar(n, istenen(c))
    }

    /** Düzenleyici: [gunler]e bas–bit penceresi eklenmiş istenen takvim (bit 0 = 24:00). */
    fun ekle(istenen: List<TakvimPenceresi>, gunler: Collection<Int>, bas: Int, bit: Int): List<TakvimPenceresi> {
        val b = if (bit == 0) 1440 else bit
        return normallestir(istenen + gunler.distinct().map { TakvimPenceresi(it, bas, b) })
    }

    /** Düzenleyici: bir satırın (aynı saatli günler) kaldırıldığı istenen takvim. */
    fun kaldir(istenen: List<TakvimPenceresi>, satir: TakvimSatiri): List<TakvimPenceresi> =
        istenen.filterNot { it.gun in satir.gunler && it.bas == satir.bas && it.bit == satir.bit }

    // ---------------------------------------------------------------- metinler
    fun gunMetni(gunler: List<Int>): String {
        val g = gunler.distinct().sorted()
        if (g.size == 7) return "Her gün"
        if (g == listOf(0, 1, 2, 3, 4)) return "Hafta içi"
        if (g == listOf(5, 6)) return "Hafta sonu"
        val parca = mutableListOf<String>()
        var i = 0
        while (i < g.size) {
            var j = i
            while (j + 1 < g.size && g[j + 1] == g[j] + 1) j++
            if (j - i >= 2) parca += "${GUN_KISA[g[i]]}–${GUN_KISA[g[j]]}" else (i..j).forEach { parca += GUN_KISA[g[it]] }
            i = j + 1
        }
        return parca.joinToString(", ")
    }

    fun satirlar(p: List<TakvimPenceresi>): List<TakvimSatiri> =
        p.groupBy { it.bas to it.bit }.toSortedMap(compareBy({ it.first }, { it.second })).map { (k, l) ->
            val gunler = l.map { it.gun }.sorted()
            TakvimSatiri(gunler, k.first, k.second, "${gunMetni(gunler)} · ${saatYaz(k.first)}–${saatYaz(k.second)}")
        }

    fun saatYaz(dk: Int): String = String.format(java.util.Locale.ROOT, "%02d:%02d", dk / 60, dk % 60)

    /** "17:00" -> "17:00'de", "16:30" -> "16:30'da" (bulunma eki; okunuşun son sözcüğüne göre). */
    fun saatte(dk: Int): String {
        val sa = dk / 60
        val d = dk % 60
        val n = if (d == 0) sa else d
        val ek = when {
            n == 0 -> "'da"
            n % 10 != 0 -> listOf("", "'de", "'de", "'te", "'te", "'te", "'da", "'de", "'de", "'da")[n % 10]
            else -> listOf("", "'da", "'de", "'da", "'ta", "'de")[n / 10]
        }
        return saatYaz(dk) + ek
    }

    /** Süren pencere: "Saatli engel: 17:00–19:00 arası açık". */
    fun aktifMetni(p: AktifPencere): String = "Saatli engel: ${saatYaz(p.pencere.bas)}–${saatYaz(p.pencere.bit)} arası açık"

    /** Sıradaki: "Saatli engel 17:00'de açılacak" / "Saatli engel yarın 17:00'de açılacak" / "... Cuma 17:00'de ...". */
    fun siradakiMetni(c: TakvimCizelgesi?, an: Long): String? {
        c ?: return null
        val s = siradaki(c, an) ?: return null
        val ofset = c.ofsetDk * 60L
        val fark = gunIndeksi(s.basSn, ofset) - gunIndeksi(an, ofset)
        val gun = when (fark) { 0L -> ""; 1L -> "yarın "; else -> "${GUN_UZUN[s.pencere.gun]} " }
        return "Saatli engel $gun${saatte(s.pencere.bas)} açılacak"
    }

    /** Ana ekran / engel kartı tek satırı: süren pencere ya da 24 saat içinde başlayacak olan; yoksa null. */
    fun durumMetni(c: TakvimCizelgesi?, an: Long): String? {
        aktif(c, an)?.let { return aktifMetni(it) }
        val s = siradaki(c, an, GUN_SN) ?: return null
        return siradakiMetni(c, an).takeIf { s.basSn - an <= GUN_SN }
    }

    /** Ertelenen değişikliğin anı: "yarından itibaren" | "öbür günden itibaren" | "14 Aralık'tan itibaren". */
    fun zamanMetni(gecerli: Long, an: Long, ofsetDk: Int): String {
        val ofset = ofsetDk * 60L
        return when (gunIndeksi(gecerli, ofset) - gunIndeksi(an, ofset)) {
            0L, 1L -> "yarından itibaren"
            2L -> "öbür günden itibaren"
            else -> {
                val t = Instant.ofEpochSecond(gecerli).atOffset(ZoneOffset.ofTotalSeconds(ofset.toInt()))
                // Ayrılma eki ayın son sesine göre (Aralık'tan, Eylül'den, Kasım'dan).
                val ay = listOf("Ocak'tan", "Şubat'tan", "Mart'tan", "Nisan'dan", "Mayıs'tan", "Haziran'dan", "Temmuz'dan",
                    "Ağustos'tan", "Eylül'den", "Ekim'den", "Kasım'dan", "Aralık'tan")[t.monthValue - 1]
                "${t.dayOfMonth} $ay itibaren"
            }
        }
    }

    // ---------------------------------------------------------------- kalıcı kayıt (tek satır metin)
    /**
     * "v1|ofset|izin|imza|gecerli:g-b-e,g-b-e|gecerli:..." (boş takvim sürümü: "gecerli:"). Acil hak bilgisi varsa
     * "v2|ofset|izin|imza|kalan,YYYY-MM-DD|gecerli:..." (gün yoksa "kalan,"); v1 kayıtları okunmaya devam eder.
     */
    fun kayda(c: TakvimCizelgesi): String = buildString {
        append(if (c.acil == null) "v1|" else "v2|")
        append(c.ofsetDk).append('|').append(if (c.gevsetmeIzni) 1 else 0).append('|').append(c.imza)
        c.acil?.let {
            append('|').append(it.kalan).append(',').append(it.gun?.toString().orEmpty())
            c.acilGectiGun?.let { g -> append(',').append(g) }
        }
        c.surumler.forEach { s ->
            append('|').append(s.gecerli).append(':')
            append(s.pencereler.joinToString(",") { "${it.gun}-${it.bas}-${it.bit}" })
        }
    }

    /** Bozuk kayıt: null (takvim yok sayılır; PC'den yeniden gelir). */
    fun kayittan(m: String?): TakvimCizelgesi? = runCatching {
        val p = m!!.split('|')
        require((p[0] == "v1" && p.size >= 4) || (p[0] == "v2" && p.size >= 5))
        val v2 = p[0] == "v2"
        val ofset = p[1].toInt()
        require(ofset in -14 * 60..14 * 60)
        val surumler = p.drop(if (v2) 5 else 4).map { parca ->
            val (g, l) = parca.split(':', limit = 2).let { it[0].toLong() to it[1] }
            val pencereler = if (l.isEmpty()) emptyList() else l.split(',').map { x ->
                val (a, b, e) = x.split('-').map { it.toInt() }
                TakvimPenceresi(a, b, e)
            }
            require(g in 0..EN_GEC_GECERLI && yapiGecerli(pencereler))
            TakvimSurumu(g, pencereler)
        }
        require(surumler.size <= 4 * EN_FAZLA_SURUM)
        val a = if (v2) acilKayittan(p[4]) else null
        TakvimCizelgesi(ofset, surumleriNormallestir(surumler), p[3], p[2] == "1", a?.first, a?.second)
    }.getOrNull()

    /**
     * "kalan,YYYY-MM-DD" | "kalan," (+ isteğe bağlı ",<sonu görülmüş acil günü, epoch gün>"). Bozuksa null (acil hak
     * yok sayılır: engel daha sıkı kalır, takvim yine kullanılır).
     */
    private fun acilKayittan(m: String): Pair<AcilHak, Long?>? = runCatching {
        val parca = m.split(',').also { require(it.size == 2 || it.size == 3) }
        val (k, g) = parca
        require(k == "0" || k == "1")
        require(g.isEmpty() || Regex("[0-9]{4}-[0-9]{2}-[0-9]{2}").matches(g))
        val gecti = parca.getOrNull(2)?.let {
            require(Regex("[0-9]{1,6}").matches(it))
            it.toLong().also { x -> require(x <= EN_GEC_GECERLI / GUN_SN) }
        }
        AcilHak(k.toInt(), if (g.isEmpty()) null else java.time.LocalDate.parse(g)) to gecti
    }.getOrNull()
}
