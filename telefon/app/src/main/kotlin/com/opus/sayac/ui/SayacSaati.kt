package com.opus.sayac.ui

import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId

/*
 * Ders sayacının saati (saf Kotlin, birim testli). UiKapsami'den taşındı (20 Aralık).
 *
 * 20 Aralık düzeltmesi (sayaç 6:59'da takıldı, geometri sayılmadı): Uygulama süreci ders sürerken ölüp yeniden
 * açılınca (Xiaomi'de sık) sayaç eskiden YENİ bir çapa alıyordu. Yeni çapa güvenli saatin o anki değeriydi; güvenli
 * saat ders sürerken PC saatine çekilebildiği için eski çapadan geride kalabiliyordu. Sonuç: açık aralığın başı
 * "gelecekte" kalıyor, ekrandaki süre o fark kapanana dek DONUYOR; arada Duraklat/Devam yapılırsa aralıklar üst üste
 * biniyor ve Durdur'da oturumun tamamı atılıyordu. Artık çapa ders başlarken kalıcı yazılır ([sabitle]) ve aynı
 * açılışta (telefon yeniden başlatılmadıysa) süreç yeniden açılınca aynen sürer ([surdur]): açılıştan geçen süre
 * (elapsedRealtime) değişmediği için süre kesintisiz ve tek çerçevede ölçülür.
 */

/**
 * Kalıcı çapa: duvar anı (ms), o andaki açılıştan geçen süre (ms), açılış sayacı (BOOT_COUNT; okunamazsa -1) ve
 * çapanın ait olduğu dersin kimliği ([ders]; tur 3, B5: aynı açılıştaki ÖNCEKİ dersin çapası kullanılmasın).
 */
data class CapaKaydi(val duvarMs: Long, val gecenMs: Long, val acilis: Int, val ders: String? = null) {
    /**
     * Bu açılışta alınmış mı: açılış sayacı aynı ve açılıştan geçen süre geri gitmemiş. Açılış sayacı okunamadıysa
     * (eksi) aynı açılış SAYILMAZ: yeniden başlatmadan sonra eski çapa yeni açılışın geçen süresiyle birleşip yanlış
     * saat üretmesin (yeniden çapalanır; düzeltme öncesi davranış).
     */
    fun ayniAcilis(acilis: Int, gecenMs: Long): Boolean = this.acilis >= 0 && this.acilis == acilis && gecenMs >= this.gecenMs
}

interface CapaDeposu {
    fun acilis(): Int
    fun oku(): CapaKaydi?
    fun yaz(k: CapaKaydi)
}

/**
 * Süre ölçen tekdüze saat: duvar saati yalnız çapada okunur (oturum etiketleri), aradaki süre [gecenMs]
 * (SystemClock.elapsedRealtime: uykuda da sayar, saat ayarından etkilenmez) ile ölçülür. Telefon saati elle/NTP/saat
 * dilimiyle geri-ileri alınsa da süren oturumun süresi bozulmaz. [capala] sayaç dururken çağrılır. [depo] verilirse
 * ders başlarken çapa kalıcı yazılır ve süreç yeniden açılınca aynı açılışta sürdürülür.
 */
class MonotonSaat(
    private val duvar: () -> OffsetDateTime,
    private val gecenMs: () -> Long,
    private val depo: CapaDeposu? = null,
) {
    @Volatile private var capa: Pair<OffsetDateTime, Long> = duvar() to gecenMs()
    /** Şimdiki çapanın sabitlendiği ders (kalıcı kayda da yazılır). */
    @Volatile private var capaDersi: String? = null

    fun capala() { capa = duvar() to gecenMs() }

    fun simdi(): OffsetDateTime {
        val (d, e) = capa
        return d.plusSeconds(maxOf(0L, gecenMs() - e) / 1000)
    }

    /**
     * Ders başladı: şimdiki çapa [ders] kimliğiyle kalıcı yazılır (süreç ölüp açılınca [surdur] onu kullanır). [ders]
     * verilmezse son sabitlenen dersin kimliği kalır ([enAz] çapayı kaydırırken).
     */
    fun sabitle(ders: String? = capaDersi) {
        capaDersi = ders
        val k = depo ?: return
        val (d, e) = capa
        runCatching { k.yaz(CapaKaydi(d.toInstant().toEpochMilli(), e, k.acilis(), ders)) }
    }

    /**
     * Süren ders ([ders]) geri yüklenirken: kayıtlı çapa bu açılışta ve BU ders için alınmışsa aynen kullanılır (true);
     * değilse (telefon yeniden başladı, kayıt yok/bozuk, başka dersin çapası) yeniden çapalanır ve yenisi kalıcı yazılır
     * (false). Başka dersin çapası eskiden kullanılıyordu: güvenli saat arada geri çekildiyse süre o fark kadar şişerdi.
     */
    fun surdur(ders: String? = null): Boolean {
        val k = depo
        if (k != null) {
            val g = gecenMs()
            val kayit = runCatching { k.oku() }.getOrNull()
            if (kayit != null && kayit.ders == ders && kayit.ayniAcilis(runCatching { k.acilis() }.getOrDefault(-1), g)) {
                val bolge = runCatching { duvar().offset }.getOrNull() ?: ZoneId.systemDefault()
                capa = OffsetDateTime.ofInstant(Instant.ofEpochMilli(kayit.duvarMs), bolge) to kayit.gecenMs
                capaDersi = ders
                return true
            }
        }
        capala()
        sabitle(ders)
        return false
    }

    /** Saat [an]'dan gerideyse çapa [an]'a kaydırılır (sayaç hiçbir zaman kayıtlı son andan geride okumasın). */
    fun enAz(an: OffsetDateTime) {
        if (simdi().isBefore(an)) {
            capa = an to gecenMs()
            sabitle()
        }
    }
}
