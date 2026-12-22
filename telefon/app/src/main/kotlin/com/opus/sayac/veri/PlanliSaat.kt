package com.opus.sayac.veri

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.format.DateTimeFormatter

/*
 * Planlı saatler (PC services/planli_saat_servisi.py; `/v2/program` gün `saatler`, yazma `{islem: saat}`). Saf Kotlin
 * (Android'e bağımlı değil; birim testli): kural aynası (yalnız ön denetim, son söz PC'nin), sıradaki blok, hatırlatma
 * zamanı, Ana sayfa plan kartı kararı ve haftalık planlı/yapılan özeti. Bloklar duvar saatidir, takvim gününe aittir.
 */

private val SS_DD: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")

fun saatYaz(t: LocalTime): String = t.format(SS_DD)

/** Takvim gününün bir bloğu. */
data class GunBlogu(val tarih: LocalDate, val blok: PlanliBlok) {
    val basAn: LocalDateTime get() = tarih.atTime(blok.bas)
    val bitAn: LocalDateTime get() = tarih.atTime(blok.bit)
}

object PlanliSaatKurallari {
    /** Yeni blok için varsayılan uzunluk ve başlangıç (PC penceresiyle aynı: son bloğun bitişi, yoksa 15:00). */
    const val VARSAYILAN_DK = 60
    val VARSAYILAN_BAS: LocalTime = LocalTime.of(15, 0)
    /** Düzenleyicide −/+ adımı (dk). */
    const val ADIM_DK = 5

    /** PC bloklari_dogrula aynası. Geçerliyse null, değilse PC'nin mesajı. */
    fun hata(bloklar: List<PlanliBlok>, k: SaatKurallari = SaatKurallari()): String? {
        if (bloklar.size > k.enFazlaBlok) return "Bir güne en çok ${k.enFazlaBlok} saat bloğu eklenebilir."
        for (b in bloklar) {
            val ad = "${saatYaz(b.bas)}–${saatYaz(b.bit)}"
            if (!b.bit.isAfter(b.bas)) return "$ad: bitiş saati başlangıçtan sonra olmalı."
            if (b.dk < k.enKisaDk) return "$ad: bir blok en az ${k.enKisaDk} dakika olmalı."
            if (b.dk > k.enUzunDk) return "$ad: bir blok en çok ${k.enUzunDk / 60} saat olabilir."
        }
        val sirali = sirala(bloklar)
        for ((a, b) in sirali.zipWithNext()) {
            if (b.bas.isBefore(a.bit)) {
                return "${saatYaz(a.bas)}–${saatYaz(a.bit)} ile ${saatYaz(b.bas)}–${saatYaz(b.bit)} çakışıyor; birini kaydırman yeterli."
            }
        }
        return null
    }

    fun sirala(bloklar: List<PlanliBlok>): List<PlanliBlok> = bloklar.sortedWith(compareBy({ it.bas }, { it.bit }))

    /** Eklenecek yeni bloğun önerisi: son bloğun bitişinden [VARSAYILAN_DK]; gün sonuna sığmazsa 22:00–23:00. */
    fun yeniBlok(dersId: Long, mevcut: List<PlanliBlok>): PlanliBlok {
        val son = mevcut.maxOfOrNull { it.bit } ?: VARSAYILAN_BAS
        val bas = if (son.isAfter(LocalTime.of(22, 0))) LocalTime.of(22, 0) else son
        return PlanliBlok(dersId, bas, bas.plusMinutes(VARSAYILAN_DK.toLong()))
    }

    /** Süre −/+ (dk): 60'a kadar 5'er, üstünde 15'er; [k] sınırları ve gün sonu (23:59) içinde. */
    fun sureyiDegistir(b: PlanliBlok, yukari: Boolean, k: SaatKurallari = SaatKurallari()): PlanliBlok {
        val dk = b.dk
        val adim = if (if (yukari) dk >= 60 else dk > 60) 15 else ADIM_DK
        val gunSonu = (24 * 60 - 1) - b.bas.toSecondOfDay() / 60
        val ust = minOf(k.enUzunDk, gunSonu)
        if (ust < k.enKisaDk) return b       // gün sonuna sığmıyor: başlangıç değişmeli (hata zaten gösterilir)
        val yeni = (dk + if (yukari) adim else -adim).coerceIn(k.enKisaDk, ust)
        return b.copy(bit = b.bas.plusMinutes(yeni.toLong()))
    }

    /** Başlangıcı [t] yapar, süreyi korur (gün sonuna sığmazsa kısaltır). */
    fun basiAyarla(b: PlanliBlok, t: LocalTime): PlanliBlok {
        val gunSonu = (24 * 60 - 1) - t.toSecondOfDay() / 60
        val dk = b.dk.coerceIn(1, maxOf(1, gunSonu))
        return PlanliBlok(b.dersId, t, t.plusMinutes(dk.toLong()))
    }
}

/** Saat düzenlenebilir mi (PC desteği + izin + geçmiş değil + canlı veri). Değilse neden ya da null. */
fun saatDuzenlenebilir(h: ProgramHaftasi, g: ProgramGunu, canli: Boolean): Boolean =
    canli && h.saatKurallari != null && h.duzenlemeIzni && !g.gecmis && h.dersler.isNotEmpty()

/** Gün düzenleyicisindeki saat taslağını PC isteğine çevirir (sıralı). */
fun saatIstegi(h: ProgramHaftasi, g: ProgramGunu, bloklar: List<PlanliBlok>): ProgramIstegi =
    ProgramIstegi.Saat(g.tarih, PlanliSaatKurallari.sirala(bloklar), h.imza)

/** Önbellekteki haftalardan [tarih] gününün blokları; o hafta yoksa null (bilinmiyor). */
fun gunBloklari(haftalar: List<ProgramHaftasi>, tarih: LocalDate): List<PlanliBlok>? =
    haftalar.firstNotNullOfOrNull { h -> h.gunler.firstOrNull { it.tarih == tarih } }?.saatler

/**
 * Önbellekten bugünün ve yarının haftaları (yarın yeni haftaya düşerse o hafta da; yoksa atlanır). Hatırlatma ve Ana
 * sayfa kartı yalnız buradan okur: ağ beklenmez, ev dışında da son görülen saatler kullanılır.
 */
suspend fun yakinHaftalar(depo: YerelDepo, bugun: LocalDate): List<ProgramHaftasi> {
    val bu = depo.programOnbellegi(bugun)
    val yarin = bugun.plusDays(1)
    val sonraki = if (bu != null && bu.gunler.any { it.tarih == yarin }) null else depo.programOnbellegi(yarin)
    return listOfNotNull(bu, sonraki)
}

/** [haftalar]'daki ders adı (PC'nin ders listesi); bilinmiyorsa null. */
fun planliDersAdi(haftalar: List<ProgramHaftasi>, dersId: Long): String? =
    haftalar.firstNotNullOfOrNull { h -> h.dersler.firstOrNull { it.id == dersId }?.ad }

/** Bugün (takvim) ve yarının blokları, sıralı. */
private fun yakinBloklar(haftalar: List<ProgramHaftasi>, simdi: LocalDateTime): List<GunBlogu> {
    val bugun = simdi.toLocalDate()
    return listOf(bugun, bugun.plusDays(1)).flatMap { t -> gunBloklari(haftalar, t).orEmpty().map { GunBlogu(t, it) } }
        .sortedBy { it.basAn }
}

/** Bir sonraki hatırlatma: [tetik] (en erken [simdi]) ve blok. */
data class Hatirlatma(val tetik: LocalDateTime, val gb: GunBlogu)

object PlanliHatirlatmaKurali {
    /** Hatırlatma bloğun başlangıcından bu kadar önce istenir (inexact alarm penceresi bunun içine düşer). */
    const val ONCE_DK = 15L
    /** Alarm penceresi (Android 12+ en kısa pencere 10 dk): bildirim başlangıçtan 15–5 dk önce gelir. */
    const val PENCERE_DK = 10L
    /** Alarm gecikirse: başlangıçtan bu kadar sonrasına kadar yine gösterilir; daha geç olursa atlanır. */
    const val GEC_KALMA_DK = 5L

    /**
     * Sıradaki hatırlatma. Adaylar: bugün ve yarın başlangıcı [simdi]'den sonra olan ve [sonBildirilen]'den (son
     * gösterilen bloğun başlangıcı) sonra başlayan bloklar. Aynı blok iki kez hatırlatılmaz; eşitleme sonrası yeniden
     * kurulsa da bekleyen hatırlatma kaybolmaz (tetik geçmişteyse [simdi]).
     */
    fun siradaki(haftalar: List<ProgramHaftasi>, simdi: LocalDateTime, sonBildirilen: LocalDateTime?): Hatirlatma? {
        val son = gecerliSon(sonBildirilen, simdi)
        val gb = yakinBloklar(haftalar, simdi).firstOrNull {
            it.basAn.isAfter(simdi) && (son == null || it.basAn.isAfter(son))
        } ?: return null
        val tetik = gb.basAn.minusMinutes(ONCE_DK)
        return Hatirlatma(if (tetik.isBefore(simdi)) simdi else tetik, gb)
    }

    /**
     * Alarm geldiğinde gösterilecek blok: [simdi] bloğun hatırlatma aralığında ([ONCE_DK] + 1 dk erken ile
     * [GEC_KALMA_DK] geç arası) ve daha önce gösterilmemiş. Erken ya da çok geç gelen alarmda null (yeniden kurulur).
     * Hangi alarmın (pencereli ya da Doze yedeği) önce geldiği önemli değil: ikincisi bir şey göstermez.
     */
    fun simdiGosterilecek(haftalar: List<ProgramHaftasi>, simdi: LocalDateTime, sonBildirilen: LocalDateTime?): GunBlogu? {
        val son = gecerliSon(sonBildirilen, simdi)
        return yakinBloklar(haftalar, simdi).firstOrNull {
            (son == null || it.basAn.isAfter(son)) &&
                !simdi.isBefore(it.basAn.minusMinutes(ONCE_DK + 1)) && gosterilsinMi(it, simdi)
        }
    }

    /**
     * Saklanan "son gösterilen" en çok [ONCE_DK] + 1 dk ileridedir. Daha ilerideyse (saat ileri alınıp geri çekildi,
     * bozuk tercih) yok sayılır; yoksa o tarihe kadar hiçbir hatırlatma gösterilmezdi.
     */
    fun gecerliSon(son: LocalDateTime?, simdi: LocalDateTime): LocalDateTime? = son?.takeIf { !it.isAfter(simdi.plusMinutes(ONCE_DK + 1)) }

    /** Hatırlatılacak blok yoksa yeniden bakılacak an: yarın 00:10 (yarının yarını önbelleğe sonradan girebilir). */
    fun yenidenBak(simdi: LocalDateTime): LocalDateTime = simdi.toLocalDate().plusDays(1).atTime(0, 10)

    /** Alarm geldiğinde bildirim gösterilsin mi (blok hâlâ yeni başlıyor ya da başlamak üzere). */
    fun gosterilsinMi(gb: GunBlogu, simdi: LocalDateTime): Boolean = !simdi.isAfter(gb.basAn.plusMinutes(GEC_KALMA_DK))

    /** "Matematik 15:00'te başlıyor" / "Ders 10:00'da başlıyor" (bulunma eki okunuşa göre; eskiden hep 'te idi). */
    fun baslik(dersAdi: String?, gb: GunBlogu): String =
        "${dersAdi ?: "Ders"} ${TakvimKurali.saatte(gb.blok.bas.toSecondOfDay() / 60)} başlıyor"

    fun metin(gb: GunBlogu): String =
        "${saatYaz(gb.blok.bas)}–${saatYaz(gb.blok.bit)} planlı. Hazır olduğunda başlayabilirsin; kısa bir başlangıç da sayılır."
}

/**
 * Planlı saat bildiriminin AnaEtkinlik'e taşıdığı ders. AnaEtkinlik dışa açık başlatıcıdır: başka bir uygulama da
 * `planli_ders` ekstrasıyla açabilir. Ders yalnız bildirimin (değişmez PendingIntent) taşıdığı, uygulamaya özel rastgele
 * jetonla birlikte gelirse ve niyet "Son uygulamalar"dan yeniden açılış değilse kabul edilir.
 */
object PlanliNiyetKurali {
    /** Jeton uzunluğu (onaltılık; 128 bit). */
    const val JETON_UZUNLUK = 32

    fun ders(id: Long, gelenJeton: String?, beklenenJeton: String?, gecmistenAcildi: Boolean): Long? {
        if (gecmistenAcildi || id < 0 || gelenJeton == null || beklenenJeton == null) return null
        if (beklenenJeton.length != JETON_UZUNLUK || gelenJeton.length != JETON_UZUNLUK) return null
        return if (java.security.MessageDigest.isEqual(gelenJeton.toByteArray(), beklenenJeton.toByteArray())) id else null
    }

    fun yeniJeton(rastgele: java.security.SecureRandom = java.security.SecureRandom()): String =
        ByteArray(JETON_UZUNLUK / 2).also(rastgele::nextBytes).joinToString("") { "%02x".format(it) }
}

/** Ana sayfadaki planlı saat kartı (ders durmuşken). */
sealed interface PlanKarti {
    val gb: GunBlogu

    /** Blok şu an sürüyor. */
    data class Simdi(override val gb: GunBlogu) : PlanKarti
    /** Bugün sıradaki blok ([kalanDk] sonra başlar). */
    data class Siradaki(override val gb: GunBlogu, val kalanDk: Long) : PlanKarti
    /** Bugün biten bir blokta o derse hiç çalışılmadı: suçlamadan küçük bir başlangıç önerilir. */
    data class Kacan(override val gb: GunBlogu) : PlanKarti
}

object PlanKartiKurali {
    /** Bloğun dersine bu kadar çalışıldıysa "kaçan" sayılmaz. */
    const val CALISILDI_SN = 60L
    /** "Kaçan" kartı blok bittikten sonra bu kadar görünür (bütün gün hatırlatıp durmasın). */
    const val KACAN_GORUNUR_DK = 180L

    /** [bloklar]: bugünün (takvim) blokları; [dersSn]: dersin bugünkü çalışması (sn). */
    fun karar(bugun: LocalDate, bloklar: List<PlanliBlok>, simdi: LocalDateTime, dersSn: (Long) -> Long): PlanKarti? {
        val l = bloklar.map { GunBlogu(bugun, it) }.sortedBy { it.basAn }
        l.firstOrNull { !it.basAn.isAfter(simdi) && it.bitAn.isAfter(simdi) }?.let { return PlanKarti.Simdi(it) }
        l.firstOrNull { it.basAn.isAfter(simdi) }?.let {
            return PlanKarti.Siradaki(it, ((java.time.Duration.between(simdi, it.basAn).seconds + 59) / 60).coerceAtLeast(1L))
        }
        return l.lastOrNull {
            !it.bitAn.isAfter(simdi) && it.bitAn.plusMinutes(KACAN_GORUNUR_DK).isAfter(simdi) && dersSn(it.blok.dersId) < CALISILDI_SN
        }?.let { PlanKarti.Kacan(it) }
    }

    fun baslik(k: PlanKarti, ad: String): String = when (k) {
        is PlanKarti.Simdi -> "Şimdi planlı: $ad"
        is PlanKarti.Siradaki -> "Sıradaki: $ad · ${saatYaz(k.gb.blok.bas)}"
        is PlanKarti.Kacan -> "$ad için ayırdığın saat geçti"
    }

    fun metin(k: PlanKarti): String = when (k) {
        is PlanKarti.Simdi -> "${saatYaz(k.gb.blok.bit)}'e kadar · dersi seçip başlayabilirsin."
        is PlanKarti.Siradaki -> "${saatYaz(k.gb.blok.bas)}–${saatYaz(k.gb.blok.bit)} · " +
            if (k.kalanDk >= 60) "${k.kalanDk / 60} sa ${k.kalanDk % 60} dk sonra".replace(" 0 dk", "") else "${k.kalanDk} dk sonra"
        is PlanKarti.Kacan -> "Sorun değil; şimdi 5 dakikalık kısa bir başlangıç bile iyi gelir."
    }
}

/** Bir dersin haftalık planlı / yapılan özeti (Program sekmesi "Bu hafta" kartı). */
data class DersHaftaOzeti(val dersId: Long, val ad: String, val renk: String, val planDk: Int, val yapilanDk: Int) {
    val oran: Float get() = if (planDk > 0) (yapilanDk.toFloat() / planDk).coerceIn(0f, 1f) else 0f
}

object HaftaOzetiKurali {
    /** PC yapılanı gönderiyor mu (eski PC: hiçbir günde yok). */
    fun yapilanVar(h: ProgramHaftasi): Boolean = h.gunler.any { it.yapilan != null }

    /**
     * Ders başına: plan = iptal edilmemiş günlerin hedefleri; yapılan = PC'nin gün gün yapılanı (bugün ve geçmiş).
     * Yalnız planı ya da yapılanı olan dersler, ders listesi sırasıyla.
     */
    fun ozet(h: ProgramHaftasi): List<DersHaftaOzeti> {
        val plan = HashMap<Long, Int>()
        val yap = HashMap<Long, Int>()
        for (g in h.gunler) {
            if (!g.iptal) for (p in g.plan) plan[p.dersId] = (plan[p.dersId] ?: 0) + p.dk
            g.yapilan?.forEach { (d, dk) -> yap[d] = (yap[d] ?: 0) + dk }
        }
        return h.dersler.filter { (plan[it.id] ?: 0) > 0 || (yap[it.id] ?: 0) > 0 }
            .map { DersHaftaOzeti(it.id, it.ad, it.renk, plan[it.id] ?: 0, yap[it.id] ?: 0) }
    }

    /** "2 sa 30 dk / 5 sa" biçimi için dakika metni. */
    fun dk(dk: Int): String = when {
        dk <= 0 -> "0 dk"
        dk < 60 -> "$dk dk"
        dk % 60 == 0 -> "${dk / 60} sa"
        else -> "${dk / 60} sa ${dk % 60} dk"
    }
}
