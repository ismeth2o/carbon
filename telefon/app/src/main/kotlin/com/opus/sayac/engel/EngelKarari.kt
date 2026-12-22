package com.opus.sayac.engel

import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.AktifPencere
import com.opus.sayac.veri.BaglantiEngeli
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.YerelEk
import com.opus.sayac.veri.YerelTakvimKurali
import java.time.Instant
import java.time.Duration
import java.time.OffsetDateTime

/*
 * Engel kararı (Android'siz, birim testli). Sözleşme (PC engel durumu: docs/sozlesme-esitleme.md §8 GET /v2/engel): engel şu durumlarda
 * etkin — telefonda ders sürüyor, telefonda elle engel açık, ya da son `/engel` cevabında `etkin` ve `bitis` geçmedi
 * (kira). PC'ye ulaşılamazsa önbellekteki liste kullanılır.
 *
 * Kurallar:
 * - Nedenler ayrı tutulur (PC'deki "nedenler" gibi). `durdur()` telefonun kendi nedenlerini (elle + ders) kaldırır;
 *   PC kirası nedeni ELLE ise o da bırakılır (ui aynı anda PC'ye `elle-engel durdur` gönderir). PC kirası DERS (ya da
 *   nedensiz: oturum bekleyen siteleri) ise telefondan KAPATILAMAZ; kira süresi dolunca kendiliğinden kalkar.
 * - Alan listesi: `listeGuncelle` ile verilen yerel liste (telefonda=true olanlar) esastır; hiç verilmediyse son PC
 *   listesi. PC kirası sürerken PC listesi de eklenir (oturumda PC'nin listesi telefondan daraltılamaz).
 * - Son başarılı PC listesi kira bitse de önbellekte kalır.
 * - Saatli engel (takvim, veri/TakvimEngel.kt): pencere içinde engel etkindir; PC'ye ulaşılamasa da önbellekteki takvim
 *   güvenli saatle değerlendirilir. Telefondan kapatılamaz (`durdur` takvime dokunmaz); alanlar = liste + son PC listesi.
 *   Karar saati PC'nin `simdi`sine çekildiği için takvim ayrıca telefonun KENDİ güvenli saatiyle ([EngelHali.kaymaSn])
 *   değerlendirilir; daha sıkı olan geçerlidir (PC saatini oynatmak pencereyi bitirmez, azaltmayı öne çekmez).
 *   Süren pencere ayrıca [EngelHali.takvimKoruma] anına dek sürer (açılıştan geçen süreyle ölçülen kalıcı kalan süre:
 *   iki saat birlikte ileri alınsa ya da saat değiştirilip telefon yeniden başlatılsa da pencere erken bitmez).
 * - Bağlantı koptu = engel sürer (A6, engel/BaglantiKorumasi.kt): PC'nin ders engeli PC'ye ulaşılamasa da
 *   [EngelHali.dersKoruma] anına dek (son taze PC cevabından en çok 90 dk) sürer; saatli ve elle engele dokunmaz.
 */

/** Telefonun kendi engel nedeni. [bitis] null: süresiz (sen kapatana / ders bitene dek). */
data class YerelNeden(val bitis: OffsetDateTime?) {
    fun suruyor(simdi: OffsetDateTime) = bitis == null || bitis.isAfter(simdi)
}

/** Son başarılı `/engel` cevabının özü. [alindi]: telefonun aldığı an (bitis gelmezse kira buradan sayılır). */
data class PcKirasi(
    val etkin: Boolean,
    val neden: EngelNedeni?,
    val bitis: OffsetDateTime?,
    val alanlar: Set<String>,
    val surum: String,
    val alindi: OffsetDateTime,
    /** PC'nin bildirdiği ders sonu (A6; `nedenler`den) | null. Yalnız gösterim ve bağlantı koruması için. */
    val dersSonu: OffsetDateTime? = null,
) {
    /** Kiranın bittiği an; etkin değilse null. PC `bitis` vermezse [VARSAYILAN_KIRA]. */
    fun kiraBitisi(): OffsetDateTime? = if (!etkin) null else bitis ?: alindi.plus(VARSAYILAN_KIRA)
    fun suruyor(simdi: OffsetDateTime) = kiraBitisi()?.isAfter(simdi) == true
    /** Telefondan kapatılabilir mi: yalnız PC'deki elle engel. */
    val telefondanKapanir: Boolean get() = neden == EngelNedeni.ELLE

    companion object {
        val VARSAYILAN_KIRA: Duration = Duration.ofMinutes(30)
    }
}

data class EngelHali(
    val elle: YerelNeden? = null,
    val ders: YerelNeden? = null,
    val pc: PcKirasi? = null,
    /** `listeGuncelle` ile verilen liste; null: hiç verilmedi. */
    val yerelListe: Set<String>? = null,
    /** Saatli engel takvimi (PC'den; birleştirilmiş önbellek). null: hiç gelmedi. */
    val takvim: TakvimCizelgesi? = null,
    /**
     * Telefonun KENDİ güvenli saati eksi karar saati ([simdi]; PC'nin `simdi`sine çekilir), sn. Kalıcı değil
     * (EngelMerkezi her güncellemede verir). Saatli engel iki saatle de değerlendirilir ve daha sıkı olan geçerlidir:
     * PC saati ileri / geri alınıp eşitlense de pencere telefonun kendi saatine göre sürer, azaltma öne gelmez.
     */
    val kaymaSn: Long = 0,
    /**
     * Süren saatli engel en az bu ana dek sürer (karar saati çerçevesinde; null: yok). Kalıcı değil: EngelMerkezi
     * açılıştan geçen süreyle ölçtüğü kalan süreden (GuvenliSaat.KalanSure) her güncellemede verir.
     */
    val takvimKoruma: OffsetDateTime? = null,
    /**
     * A6 bağlantı koruması (engel/BaglantiKorumasi.kt): PC'nin ders engeli, PC'ye ulaşılamasa da en az bu ana dek
     * sürer (karar saati çerçevesinde; null: yok). Kalıcı değil: EngelMerkezi açılıştan geçen süreyle ölçtüğü kalan
     * süreden her güncellemede verir. Telefondan kapatılamaz; taze PC cevabı onu yeniden kurar ya da siler.
     */
    val dersKoruma: OffsetDateTime? = null,
    /** Telefondan eklenip PC'ye henüz ulaşmamış saatler (veri/YerelTakvim.kt). Kalıcı; takvimle birlikte uygulanır. */
    val yerelEkler: List<YerelEk> = emptyList(),
    /**
     * [yerelEkler]den değiştirme süresi (5 dk) hâlâ açık olanların kimlikleri. Kalıcı değil: EngelMerkezi her
     * güncellemede verir. Bunlar engeli açar ama kalıcı kalan süreye ([takvimKoruma]) yazılmaz: süre içinde kaldırılan
     * saat engeli gerçekten kaldırsın.
     */
    val acikEkIdleri: Set<Long> = emptySet(),
    /** Geçici: açık düzeltme süresinin en erken bittiği an (karar saati, sn); açılıştan geçen süreyle hesaplanır. */
    val ekSiniri: Long? = null,
) {
    /** Kararı veren takvim: PC takvimi + telefondan eklenen saatler. */
    private val kararTakvimi: TakvimCizelgesi? get() = YerelTakvimKurali.ekliTakvim(takvim, yerelEkler)

    /** Kalıcı kalan süreyi besleyen takvim: değiştirme süresi açık olan saatler hariç. */
    private val kesinTakvim: TakvimCizelgesi?
        get() = YerelTakvimKurali.ekliTakvim(takvim, yerelEkler.filterNot { it.id in acikEkIdleri })

    /** Kalıcı kalan süre ([takvimKoruma]) için süren pencere: [takvimPenceresi] gibi, ama [kesinTakvim] ile. */
    fun korumaPenceresi(simdi: OffsetDateTime): AktifPencere? = pencereBul(kesinTakvim, simdi)

    /** Süren saatli engel penceresi (anlar karar saati çerçevesinde) | null. İki saatten biri pencere içindeyse sürer;
     *  ikisi de içindeyse bitişi geç olan. */
    fun takvimPenceresi(simdi: OffsetDateTime): AktifPencere? = pencereBul(kararTakvimi, simdi)

    private fun pencereBul(c: TakvimCizelgesi?, simdi: OffsetDateTime): AktifPencere? {
        val t = simdi.toEpochSecond()
        val karar = TakvimKurali.aktif(c, t)
        if (kaymaSn == 0L) return karar
        val kendi = TakvimKurali.aktif(c, t + kaymaSn)?.let { it.copy(basSn = it.basSn - kaymaSn, bitSn = it.bitSn - kaymaSn) }
        return listOfNotNull(karar, kendi).maxByOrNull { it.bitSn }
    }

    /** Saatli engel kararının kendiliğinden değişebileceği ilk an (karar saati çerçevesinde, epoch sn) | null. Alarm için. */
    fun takvimSiniri(simdi: OffsetDateTime): Long? {
        val t = simdi.toEpochSecond()
        val c = kararTakvimi
        val kendi = if (kaymaSn == 0L) null else TakvimKurali.sonrakiSinir(c, t + kaymaSn)?.minus(kaymaSn)
        val koruma = takvimKoruma?.plusNanos(999_999_999)?.toEpochSecond()?.takeIf { it > t }   // yukarı yuvarla
        // 5 dakikalık düzeltme süresi biten yerel ek: o an kesinleşip kalıcı korumaya (takvimKoruma) girsin
        val ekSonu = ekSiniri?.takeIf { it > t }
        return listOfNotNull(TakvimKurali.sonrakiSinir(c, t), kendi, koruma, ekSonu).minOrNull()
    }

    /**
     * Kalıcı kalan süre (saatlerden bağımsız) sürüyor mu. PC'nin verdiği acil hak bugünü İKİ saatte de kapsıyorsa
     * koruma da durur (acil hak yalnız o takvim günü için; saat başka güne alınırsa koruma yine işler).
     */
    private fun korumaSuruyor(simdi: OffsetDateTime): Boolean = takvimKoruma?.isAfter(simdi) == true &&
        !(AcilKurali.bugunKalkti(takvim, simdi.toEpochSecond()) && AcilKurali.bugunKalkti(takvim, simdi.toEpochSecond() + kaymaSn))

    fun takvimSuruyor(simdi: OffsetDateTime): Boolean = takvimPenceresi(simdi) != null || korumaSuruyor(simdi)

    /** A6: PC ders engelinin bağlantı koruması sürüyor mu. */
    fun dersKorumaSuruyor(simdi: OffsetDateTime): Boolean = dersKoruma?.isAfter(simdi) == true

    /** PC'nin kısa süreli ders izni (kira) sürüyor mu: PC'ye ulaşılıyor demektir. */
    private fun pcDersKirasiSuruyor(simdi: OffsetDateTime): Boolean =
        pc?.suruyor(simdi) == true && pc.neden == EngelNedeni.DERS

    private fun an(sn: Long, simdi: OffsetDateTime): OffsetDateTime =
        OffsetDateTime.ofInstant(Instant.ofEpochSecond(sn), simdi.offset)

    fun etkin(simdi: OffsetDateTime): Boolean =
        elle?.suruyor(simdi) == true || ders?.suruyor(simdi) == true || pc?.suruyor(simdi) == true ||
            takvimSuruyor(simdi) || dersKorumaSuruyor(simdi)

    /** Görünen bitiş: süren nedenlerden biri süresizse null, değilse en geç bitiş. Etkin değilse null. */
    fun bitis(simdi: OffsetDateTime): OffsetDateTime? {
        val bitisler = buildList {
            elle?.takeIf { it.suruyor(simdi) }?.let { add(it.bitis) }
            ders?.takeIf { it.suruyor(simdi) }?.let { add(it.bitis) }
            // A6: bağlantı korumalı PC ders izni kısa kiradır (yenilenir); gerçek bitiş PC'nin ders sonu (yoksa süresiz)
            val korumali = dersKorumaSuruyor(simdi)
            pc?.takeIf { it.suruyor(simdi) }?.let {
                add(if (korumali && it.neden == EngelNedeni.DERS) it.dersSonu?.takeIf { s -> s.isAfter(simdi) } else it.kiraBitisi())
            }
            takvimPenceresi(simdi)?.let { add(an(it.bitSn, simdi)) }
            if (korumaSuruyor(simdi)) add(takvimKoruma)
            if (korumali && !pcDersKirasiSuruyor(simdi)) add(dersKoruma)     // bağlantı koptu: koruma sonuna dek
        }
        if (bitisler.isEmpty() || bitisler.any { it == null }) return null
        return bitisler.filterNotNull().max()
    }

    /** Engellenecek alanlar (ham; süzme AlanKumesi.kur'da). */
    fun alanlar(simdi: OffsetDateTime): Set<String> {
        val pcAlanlari = pc?.alanlar.orEmpty()
        val temel = yerelListe ?: pcAlanlari
        return if (pc?.suruyor(simdi) == true || takvimSuruyor(simdi) || dersKorumaSuruyor(simdi)) temel + pcAlanlari else temel
    }

    /** Durumun kendiliğinden değişeceği en yakın an (süre sonu); yoksa null. Zamanlayıcı için. */
    fun sonrakiDegisim(simdi: OffsetDateTime): OffsetDateTime? = listOfNotNull(
        elle?.bitis, ders?.bitis, pc?.kiraBitisi(), dersKoruma,
        takvimSiniri(simdi)?.let { an(it, simdi) },
    ).filter { it.isAfter(simdi) }.minOrNull()

    /** TAKVIM elle başlatılmaz (takvim PC'den gelir): hâl aynen kalır. */
    fun baslat(neden: EngelNedeni, bitis: OffsetDateTime?): EngelHali = when (neden) {
        EngelNedeni.ELLE -> copy(elle = YerelNeden(bitis))
        EngelNedeni.DERS -> copy(ders = YerelNeden(bitis))
        EngelNedeni.TAKVIM -> this
    }

    /**
     * Yalnız [neden]'i kaldırır (güvenlik bulgusu 2: telefonda ders bitince elle engel ve PC elle kirası kalmalı).
     * DERS: telefonun ders nedeni (PC ders kirası telefondan kapatılamaz, dokunulmaz).
     * ELLE: telefonun elle nedeni + PC'nin ELLE kirası (ui PC'ye `elle-engel durdur` gönderir).
     */
    fun durdur(neden: EngelNedeni): EngelHali = when (neden) {
        EngelNedeni.TAKVIM -> this                          // saatli engel telefondan kapatılamaz
        EngelNedeni.DERS -> copy(ders = null)
        EngelNedeni.ELLE -> copy(
            elle = null,
            pc = pc?.let { if (it.etkin && it.telefondanKapanir) it.copy(etkin = false) else it },
        )
    }

    /** Engel kartındaki anahtar: telefonun tüm nedenleri + PC elle kirası (PC ders kirası kalır). */
    fun durdur(): EngelHali = copy(
        elle = null,
        ders = null,
        pc = pc?.let { if (it.etkin && it.telefondanKapanir) it.copy(etkin = false) else it },
    )

    fun listeUygula(alanlar: Set<String>): EngelHali = copy(yerelListe = alanlar.toSet())

    /**
     * PC'den gelen takvim ([simdi]: güvenli saat). Önbellekle birleştirilir (TakvimKurali.birlestir): artırma hemen,
     * azaltma en erken telefonun hesapladığı gece yarısında (karar saati ve kendi saati için; geç olanı).
     */
    fun takvimUygula(yeni: TakvimCizelgesi, simdi: OffsetDateTime): EngelHali =
        copy(takvim = TakvimKurali.birlestir(takvim, yeni, simdi.toEpochSecond(), simdi.toEpochSecond() + kaymaSn))

    fun pcUygula(b: EngelBilgisi, simdi: OffsetDateTime): EngelHali = copy(
        pc = PcKirasi(
            etkin = b.etkin,
            neden = b.neden,
            bitis = b.bitis,
            alanlar = b.siteler.flatMapTo(LinkedHashSet()) { it.alanlar },
            surum = b.surum,
            alindi = simdi,
            dersSonu = b.dersSonu,
        ),
    )

    /** Taze PC cevabı: kira yenilenir; telefonda kapatılmış PC elle kirası aynı cevapla yeniden açılmaz. */
    fun tazePcUygula(b: EngelBilgisi, simdi: OffsetDateTime): EngelHali {
        val p = pc
        if (p != null && !p.etkin && p.telefondanKapanir && ayniPcCevabiMi(b)) return this
        return pcUygula(b, simdi)
    }

    /** Ders nedeni sürüyor mu: telefonda ders ya da PC'nin ders / nedensiz (oturum bekleyen siteleri) kirası. */
    fun dersSuruyor(simdi: OffsetDateTime): Boolean =
        ders?.suruyor(simdi) == true || dersKorumaSuruyor(simdi) ||
            (pc?.suruyor(simdi) == true && pc.neden != EngelNedeni.ELLE && pc.neden != EngelNedeni.TAKVIM)

    /**
     * A6: PC ders engelinin ui görünümü (karar saati çerçevesinde; EngelMerkezi duvar saatine çevirir). Bağlantı
     * koruması sürmüyorsa null.
     */
    fun baglantiGorunumu(simdi: OffsetDateTime): BaglantiEngeli? {
        val k = dersKoruma?.takeIf { it.isAfter(simdi) } ?: return null
        val p = pc?.takeIf { it.neden == EngelNedeni.DERS }
        return BaglantiEngeli(korumaBitisi = k, kiraBitisi = p?.kiraBitisi(), dersSonu = p?.dersSonu)
    }

    /** Kartta gösterilecek neden (öncelik: DERS > TAKVIM > ELLE); etkin değilse null. */
    fun gosterilenNeden(simdi: OffsetDateTime): EngelNedeni? = when {
        !etkin(simdi) -> null
        dersSuruyor(simdi) -> EngelNedeni.DERS
        takvimSuruyor(simdi) || (pc?.suruyor(simdi) == true && pc.neden == EngelNedeni.TAKVIM) -> EngelNedeni.TAKVIM
        else -> EngelNedeni.ELLE
    }

    /** Aynı PC cevabı mı (yerel önbellekten tekrar okununca kirayı yeniden açmamak için). */
    fun ayniPcCevabiMi(b: EngelBilgisi): Boolean {
        val p = pc ?: return false
        return p.surum == b.surum && p.bitis == b.bitis && p.neden == b.neden &&
            (p.etkin == b.etkin || (!p.etkin && p.telefondanKapanir))
    }

    /** Süresi dolmuş yerel nedenleri atar (PC listesi önbellek olarak kalır). */
    fun temizle(simdi: OffsetDateTime): EngelHali = copy(
        elle = elle?.takeIf { it.suruyor(simdi) },
        ders = ders?.takeIf { it.suruyor(simdi) },
        // iki saatin erkenine göre budanır (ileri alınmış karar saati kendi saatin hâlâ kullandığı sürümü atmasın)
        takvim = takvim?.let { TakvimKurali.budanmis(it, minOf(simdi.toEpochSecond(), simdi.toEpochSecond() + kaymaSn)) }
            // acil gününün sonu telefonun kendi saatiyle görüldüyse işaretlenir (saat geri alınınca yeniden kalkmasın)
            ?.let { AcilKurali.gecenGunuIsle(it, simdi.toEpochSecond() + kaymaSn) },
    )

    // ---------------------------------------------------------------- kalıcı kayıt (SharedPreferences anahtar -> metin)
    fun kayda(): Map<String, String> = buildMap {
        put("surum", "1")
        elle?.let { put("elle", it.bitis?.toString() ?: "") }
        ders?.let { put("ders", it.bitis?.toString() ?: "") }
        pc?.let {
            put("pc_etkin", it.etkin.toString())
            put("pc_neden", it.neden?.name ?: "")
            put("pc_bitis", it.bitis?.toString() ?: "")
            put("pc_alanlar", it.alanlar.joinToString("\n"))
            put("pc_surum", it.surum)
            put("pc_alindi", it.alindi.toString())
            it.dersSonu?.let { s -> put("pc_ders_sonu", s.toString()) }
        }
        yerelListe?.let { put("yerel", it.joinToString("\n")) }
        takvim?.let { put("takvim", TakvimKurali.kayda(it)) }
        if (yerelEkler.isNotEmpty()) put("yerel_takvim", YerelTakvimKurali.kayda(yerelEkler))
    }

    companion object {
        private fun zaman(m: String?): OffsetDateTime? =
            if (m.isNullOrEmpty()) null else runCatching { OffsetDateTime.parse(m) }.getOrNull()

        private fun liste(m: String?): Set<String> =
            m.orEmpty().split('\n').filter { it.isNotBlank() }.toCollection(LinkedHashSet())

        /** Bozuk alanlar atılır; bozuk bitiş süresiz SAYILMAZ (neden atılır). */
        fun kayittan(k: Map<String, String?>): EngelHali {
            fun neden(anahtar: String): YerelNeden? {
                val m = k[anahtar] ?: return null
                if (m.isEmpty()) return YerelNeden(null)
                return zaman(m)?.let { YerelNeden(it) }
            }
            val pc = run {
                val alindi = zaman(k["pc_alindi"]) ?: return@run null
                val bitisMetni = k["pc_bitis"].orEmpty()
                val bitis = zaman(bitisMetni)
                if (bitisMetni.isNotEmpty() && bitis == null) return@run null
                PcKirasi(
                    etkin = k["pc_etkin"] == "true",
                    neden = EngelNedeni.entries.firstOrNull { it.name == k["pc_neden"] },
                    bitis = bitis,
                    alanlar = liste(k["pc_alanlar"]),
                    surum = k["pc_surum"].orEmpty(),
                    alindi = alindi,
                    dersSonu = zaman(k["pc_ders_sonu"]),      // bozuksa null: koruma tavanı (90 dk) geçerli
                )
            }
            return EngelHali(neden("elle"), neden("ders"), pc, k["yerel"]?.let { liste(it) },
                TakvimKurali.kayittan(k["takvim"]), yerelEkler = YerelTakvimKurali.kayittan(k["yerel_takvim"]))
        }
    }
}

/** Engel kartının tek durum satırı (spec-T2 §3 önceliği). */
fun durumHesapla(
    izinVar: Boolean,
    baskaVpn: Boolean,
    ozelDns: Boolean,
    hali: EngelHali,
    simdi: OffsetDateTime,
): EngelDurumu = when {
    // Engel kapalıyken başka VPN'in açık olması sorun değildir (Hazir); engel etkinken süzgeç çalışmıyordur.
    baskaVpn && (!izinVar || hali.etkin(simdi)) ->
        EngelDurumu.BaskaVpnAcik(engelBekliyor = hali.etkin(simdi))
    !izinVar -> EngelDurumu.VpnIzniYok
    ozelDns -> EngelDurumu.OzelDnsAcik
    else -> if (!hali.etkin(simdi)) EngelDurumu.Hazir(false, null, baskaVpn = baskaVpn)
    else EngelDurumu.Hazir(true, hali.bitis(simdi), hali.gosterilenNeden(simdi))
}

/** "18:30" -> "18:30'a", "12:00" -> "12:00'ye" (okunuşun son sözcüğüne göre ünlü uyumu). */
fun saatYonelme(saat: Int, dakika: Int): String {
    val metin = String.format(java.util.Locale.ROOT, "%02d:%02d", saat, dakika)
    val sayi = if (dakika == 0) saat else dakika
    val ek = when {
        sayi == 0 -> "'a"                                       // sıfır
        sayi % 10 != 0 -> listOf("", "'e", "'ye", "'e", "'e", "'e", "'ya", "'ye", "'e", "'a")[sayi % 10]
        else -> listOf("", "'a", "'ye", "'a", "'a", "'ye")[sayi / 10]   // on, yirmi, otuz, kırk, elli
    }
    return metin + ek
}
