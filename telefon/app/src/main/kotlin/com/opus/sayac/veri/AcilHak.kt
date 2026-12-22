package com.opus.sayac.veri

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

/*
 * Günde 1 acil hak (Aşama 3, fikir 2; sözleşme docs/ASAMA3_SOZLESME.md "Takvim cevabında acil alanı" ve
 * "POST /v2/takvim/acil"). YALNIZ saatli engel içindir; seviye / hedef / mola ve ders / elle engeli etkilemez.
 * Saf Kotlin, Android'siz.
 *
 * Kurallar:
 * - Acil hak PC'de tutulur (günde en çok 1, PC + telefon toplamı). Telefon kendine hak VEREMEZ: [AcilHak] yalnız PC'nin
 *   mühürlü takvim cevabından (`ProtokolTakvim.takvimCoz`) ya da o cevaptan yazılmış önbellekten gelir.
 * - [AcilHak.gun] sabit bir takvim günüdür. Saatli engelin o günkü pencereleri o günün sonuna (ertesi 00:00, takvimin
 *   ofsetiyle) dek etkin değildir. Gün, kararı veren saatle (güvenli saat; iki saatli değerlendirmede her saat kendi
 *   çerçevesinde) hesaplanır: saat ileri / geri alınırsa "bugün" o tarih olmaz, başka bir günün pencereleri kalkmaz.
 * - Telefon çevrimdışıyken acil hak kullanılamaz (istek PC'ye gitmeden hak yoktur).
 */

/** PC'nin bildirdiği acil hak. [kalan]: bugün kalan hak (0|1). [gun]: hakkın kullanıldığı son gün | null. */
data class AcilHak(val kalan: Int, val gun: LocalDate?) {
    init {
        require(kalan in 0..1) { "kalan 0|1" }
    }
}

/** `POST /v2/takvim/acil` sonucu. */
sealed interface AcilSonucu {
    /** Hak verildi: PC'nin güncel takvimi (yeni `acil` alanıyla); çağıran engele uygular. */
    data class Verildi(val takvim: TakvimCizelgesi) : AcilSonucu
    /** 409 `hak_yok`: bugünkü hak kullanılmış. */
    data object HakYok : AcilSonucu
}

/** Gevşetme alt sayfasındaki acil hak düğmesinin hâli. */
enum class AcilSecenek {
    /** "Acil hak kullan (bugün 1 kaldı)". */
    KULLANILABILIR,
    /** "Bugünkü acil hakkın kullanıldı" + "Acil hak her gün 00:00'da yenilenir." */
    KULLANILDI,
    /** PC bilgisi yok (eski PC / hiç eşitlenmedi) ya da bilgisayara ulaşılamıyor. */
    BAGLANTI_YOK,
    /** Bugün kalan engel saati yok: hak boşa harcanmasın. */
    BUGUN_ENGEL_YOK,
    /** PC telefona gevşetme izni vermemiş (`gevsetme_izni` false): PC acil isteğini 403 `izin_yok` ile reddeder. */
    IZIN_YOK,
}

/** Saatli engel değişikliğinin ne zaman geçerli olacağı (rozet). */
enum class DegisiklikTuru { HEMEN, ERTELENIR }

object AcilKurali {
    /** Acil hak beklemesi (sn); yalnız arayüzde, basılı tutma yok. */
    const val BEKLEME_SN = 30

    private fun ofsetSn(c: TakvimCizelgesi) = c.ofsetDk * 60L

    /** Gece yarısı payı (sn): telefon saati PC'nin birkaç dakika gerisindeyken gece yarısı kullanılan hak düşmesin. */
    const val GECE_PAYI_SN = 120L

    /**
     * [an] (epoch sn) takvimin kendi gün çerçevesinde acil hakla kaldırılmış günde mi? Sonu telefonun kendi saatiyle
     * görülmüş bir gün ([TakvimCizelgesi.acilGectiGun]) bir daha kalkmaz: saat o güne geri alınsa da.
     */
    fun bugunKalkti(c: TakvimCizelgesi?, an: Long): Boolean {
        val g = c?.acil?.gun ?: return false
        val gun = g.toEpochDay()
        if (c.acilGectiGun?.let { gun <= it } == true) return false
        return TakvimKurali.gunIndeksi(an, ofsetSn(c)) == gun
    }

    /**
     * PC'den gelen acil alanı önbelleğe alınır mı: günü, telefonun [an] (iki saatin ERKENİ) anındaki gününden (gece
     * yarısı payıyla) sonra değilse. PC saati ileri alınıp verilen "yarının" hakkı telefonda yarın çevrimdışıyken
     * engeli kaldırmasın, telefon saati de ileri alınınca bugünü kaldırmasın.
     */
    fun kabulEdilir(a: AcilHak, an: Long, ofsetDk: Int): Boolean {
        val g = a.gun ?: return true
        return g.toEpochDay() <= TakvimKurali.gunIndeksi(an + GECE_PAYI_SN, ofsetDk * 60L)
    }

    /**
     * Telefonun KENDİ saati ([kendiAn]) acil gününün sonunu geçtiyse o günü "sonu görüldü" diye işaretler (yalnız
     * büyür, kalıcı kayda gider). Böylece PC + telefon saati birlikte geri alınıp telefon yeniden başlatılsa da dünkü
     * acil hak bugün yeniden engeli ve kalıcı korumayı kaldırmaz.
     */
    fun gecenGunuIsle(c: TakvimCizelgesi, kendiAn: Long): TakvimCizelgesi {
        val g = c.acil?.gun?.toEpochDay() ?: return c
        if (TakvimKurali.gunIndeksi(kendiAn, ofsetSn(c)) <= g) return c
        if (c.acilGectiGun?.let { it >= g } == true) return c
        return c.copy(acilGectiGun = g)
    }

    /** Acil hakla kalkmışsa kendiliğinden döneceği an (ertesi yerel 00:00, epoch sn) | null. */
    fun bitisi(c: TakvimCizelgesi?, an: Long): Long? {
        if (c == null || !bugunKalkti(c, an)) return null
        return TakvimKurali.geceYarisi(TakvimKurali.gunIndeksi(an, ofsetSn(c)) + 1, ofsetSn(c))
    }

    /** Takvimin gün çerçevesinde [an]ın tarihi. */
    fun bugun(c: TakvimCizelgesi?, an: Long): LocalDate =
        LocalDate.ofEpochDay(TakvimKurali.gunIndeksi(an, (c?.ofsetDk ?: TakvimKurali.VARSAYILAN_OFSET_DK) * 60L))

    /**
     * Rozet için bugün kalan hak (0|1) | null (PC bilgisi yok: rozet gösterilmez). Hak bugün kullanıldıysa 0; son
     * kullanım önceki bir gündeyse hak gece yarısı yenilenmiştir (önbellekteki dünkü `kalan` = 0 gösterilmez): 1.
     */
    fun kalanBugun(c: TakvimCizelgesi?, an: Long): Int? {
        val a = c?.acil ?: return null
        val g = a.gun ?: return a.kalan
        val fark = TakvimKurali.gunIndeksi(an, ofsetSn(c)) - g.toEpochDay()
        return when {
            fark == 0L -> 0
            fark > 0L -> 1
            else -> a.kalan
        }
    }

    /** Bugün (acil hak yokmuş gibi) süren ya da başlayacak saatli engel penceresi var mı? */
    fun bugunEngelKaldi(c: TakvimCizelgesi?, an: Long): Boolean {
        c ?: return false
        val yalin = c.copy(acil = null)
        if (TakvimKurali.aktif(yalin, an) != null) return true
        val geceYarisi = TakvimKurali.geceYarisi(TakvimKurali.gunIndeksi(an, ofsetSn(c)) + 1, ofsetSn(c))
        val s = TakvimKurali.siradaki(yalin, an, geceYarisi - an) ?: return false
        return s.basSn < geceYarisi
    }

    /** Alt sayfadaki acil hak düğmesi. [bagli]: bilgisayara şu an ulaşılıyor (çevrimdışıyken hak kullanılamaz). */
    fun secenek(c: TakvimCizelgesi?, an: Long, bagli: Boolean): AcilSecenek {
        val kalan = kalanBugun(c, an)
        return when {
            kalan == 0 -> AcilSecenek.KULLANILDI
            kalan == null || !bagli -> AcilSecenek.BAGLANTI_YOK
            c?.gevsetmeIzni != true -> AcilSecenek.IZIN_YOK
            !bugunEngelKaldi(c, an) -> AcilSecenek.BUGUN_ENGEL_YOK
            else -> AcilSecenek.KULLANILABILIR
        }
    }

    /** Engel sekmesi başlığındaki rozet metni | null (PC bilgisi yok). */
    fun rozetMetni(c: TakvimCizelgesi?, an: Long): String? = kalanBugun(c, an)?.let { "Acil hak: bugün $it/1" }

    // ---------------------------------------------------------------- 30 sn bekleme (saf)
    /**
     * Beklemede kalan saniye (yukarı yuvarlı, 0..[sure]). [basMs]/[simdiMs] tekdüze saatten (açılıştan geçen süre;
     * duvar saati değiştirilerek bekleme kısaltılamaz). Saat geriye giderse (olmamalı) bekleme baştan sayılır.
     */
    fun beklemeKalanSn(basMs: Long, simdiMs: Long, sure: Int = BEKLEME_SN): Int {
        val gecen = simdiMs - basMs
        if (gecen < 0) return sure
        val kalanMs = sure * 1000L - gecen
        return if (kalanMs <= 0) 0 else ((kalanMs + 999) / 1000).toInt().coerceAtMost(sure)
    }

    /** Onay düğmesi yalnız bekleme bitince açılır. */
    fun onayAcik(kalanSn: Int): Boolean = kalanSn <= 0

    fun onayMetni(kalanSn: Int): String = if (kalanSn > 0) "Engeli bugün kaldır ($kalanSn sn)" else "Engeli bugün kaldır"

    // ---------------------------------------------------------------- gevşetme sınıflandırması ve metinler
    /** Telefondan istenen takvim hemen mi geçerli (sıkılaştırma) yoksa ertelenir mi (kısaltma / silme)? */
    fun degisiklikTuru(c: TakvimCizelgesi?, istenen: List<TakvimPenceresi>, an: Long): DegisiklikTuru =
        if (TakvimKurali.gevsetirMi(c, istenen, an)) DegisiklikTuru.ERTELENIR else DegisiklikTuru.HEMEN

    /**
     * "Vazgeç": bekleyen gevşetmeyi geri almak için gönderilecek takvim = şimdi yürürlükte olan (önbellekte eski ∪ yeni).
     * Yürürlüktekini kapsadığı için PC'de sıkılaştırmadır, hemen geçerli olur. Bekleyen yoksa null.
     */
    fun vazgecTakvimi(c: TakvimCizelgesi?, an: Long): List<TakvimPenceresi>? {
        c ?: return null
        TakvimKurali.bekleyenAni(c, an) ?: return null
        return TakvimKurali.etkin(c.surumler, an)
    }

    /** Bekleyen gevşetmenin amber rozeti: "Yarın 00:00'da geçerli" | "Öbür gün 00:00'da geçerli" | "14 Aralık 00:00'da geçerli". */
    fun bekleyenRozetMetni(gecerli: Long, an: Long, ofsetDk: Int): String {
        val ofset = ofsetDk * 60L
        return when (TakvimKurali.gunIndeksi(gecerli, ofset) - TakvimKurali.gunIndeksi(an, ofset)) {
            0L, 1L -> "Yarın 00:00'da geçerli"
            2L -> "Öbür gün 00:00'da geçerli"
            else -> {
                val t = Instant.ofEpochSecond(gecerli).atOffset(ZoneOffset.ofTotalSeconds(ofset.toInt()))
                val ay = listOf("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
                    "Ekim", "Kasım", "Aralık")[t.monthValue - 1]
                "${t.dayOfMonth} $ay 00:00'da geçerli"
            }
        }
    }

    /** PC'de acil hak izni yok (B2 `M_ACIL_IZIN_YOK` ile aynı dil). */
    const val IZIN_YOK_METNI = "Telefondan acil hak kullanmak için bilgisayarda Ayarlar › Eklentiler › Telefon'da program düzenleme iznini açman gerekir."

    /** `takvimAcil` hatasının Türkçe, suçlamayan metni. */
    fun hataMetni(h: AgSonucu.Hata): String {
        val a = h.ayrinti.orEmpty()
        return when {
            h.tur != AgHatasi.GECERSIZ || a == "esitleme_kapali" -> "Bilgisayara bağlanınca kullanılabilir."
            a == "desteklenmiyor" || a == "bulunamadi" || a == "http 404" ->
                "Bilgisayardaki Carbon güncellenince acil hak kullanılabilir."
            a == "izin_yok" -> IZIN_YOK_METNI
            a == "gun_uyusmuyor" -> "Telefonla bilgisayarın tarihi uyuşmuyor. Engel aynen sürüyor."
            else -> "Bilgisayar isteği kabul etmedi. Engel aynen sürüyor."
        }
    }
}
