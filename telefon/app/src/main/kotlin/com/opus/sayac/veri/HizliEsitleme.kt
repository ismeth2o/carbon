package com.opus.sayac.veri

import java.time.Duration
import java.time.LocalDateTime
import java.time.OffsetDateTime

/*
 * Hızlı eşitleme kararı (sözleşme "2"; S1-39). Planlı ders saatlerinin ±15 dk'sında, PC'de ders sürerken ve ağa
 * (Wi-Fi; "ölçülü" işaretli Wi-Fi de) dönüşte eşitleme ~1-2 dk'da bir; diğer zamanlarda eski hız (periyodik ~15 dk'lık iş + uygulama
 * açıkken 60 sn'lik döngü). Konum YOK. Saf Kotlin: Android'e çeviren `arkaplan/HizliEsitleme`.
 * Yalnız ZAMANLAMA kararıdır: hiçbir durum değiştirmez, yeni ağ yolu açmaz (aynı `simdiEsitle`).
 */
object HizliEsitlemeKarari {
    /** Pencere içinde iki eşitleme arası. */
    const val HIZLI_MS = 90_000L
    /** Ağa dönüşte ilk eşitleme (ağ otursun diye kısa bekleme). */
    const val AG_DONUS_MS = 10_000L
    /** Planlı bloğun öncesi ve sonrası pay (dk). */
    const val PAY_DK = 15L
    /** Eski hız: bu süreden uzak pencereler için iş kurulmaz (periyodik iş zaten gelir). */
    const val ESKI_DONEM_MS = 15L * 60_000
    /** PC "ders sürüyor" bilgisi bundan eskiyse güvenilmez (PC kapandı, ağ yok): eski hıza dönülür. */
    const val PC_DURUMU_TAZE_MS = 10L * 60_000

    /** PC'de ders sürüyor ve bilgi taze mi ([alindi] telefonda alınma anı). */
    fun pcDersiSuruyor(pc: PcDurumu?, simdi: OffsetDateTime): Boolean {
        if (pc?.dersAktif == null) return false
        val alindi = pc.alindi ?: return false
        val yas = Duration.between(alindi, simdi).toMillis()
        return yas in -60_000L..PC_DURUMU_TAZE_MS
    }

    /** [simdi] bir bloğun [bas − 15 dk, bit + 15 dk] aralığında mı. */
    fun penceredeMi(simdi: LocalDateTime, bloklar: List<GunBlogu>): Boolean =
        bloklar.any { !simdi.isBefore(it.basAn.minusMinutes(PAY_DK)) && !simdi.isAfter(it.bitAn.plusMinutes(PAY_DK)) }

    /**
     * Sonraki hızlı eşitlemeye kadar bekleme (ms); null: hızlı eşitleme yok, eski hız. [bloklar] bugünün ve yarının
     * planlı blokları (duvar saati), [pcDersi] [pcDersiSuruyor] sonucu, [agDondu] Wi-Fi az önce geri geldi.
     */
    fun gecikme(simdi: LocalDateTime, bloklar: List<GunBlogu>, pcDersi: Boolean, agDondu: Boolean): Long? {
        if (agDondu) return AG_DONUS_MS
        if (pcDersi || penceredeMi(simdi, bloklar)) return HIZLI_MS
        // Pencere yakında açılıyorsa açılışına kurulur (periyodik iş o ana denk gelmeyebilir).
        val yakin = bloklar.map { it.basAn.minusMinutes(PAY_DK) }.filter { it.isAfter(simdi) }.minOrNull() ?: return null
        val ms = Duration.between(simdi, yakin).toMillis()
        return if (ms <= ESKI_DONEM_MS) maxOf(AG_DONUS_MS, ms) else null
    }

    /**
     * Ağa dönüş: varsayılan ağ ölçülmeyen (Wi-Fi) oldu ve önceden ölçülmeyen ağ YOKTU. [onceki] null: henüz bilinmiyor
     * (kayıt anı; o an zaten ağ varsa eşitleme döngüsü kendisi gider).
     */
    fun agDondu(onceki: Boolean?, simdi: Boolean): Boolean = simdi && onceki == false

    /** PC'ye art arda bu kadar ulaşılamazsa hızlı eşitleme bırakılır (yabancı Wi-Fi, PC kapalı), eski hız sürer. */
    const val ULASILAMADI_ESIGI = 2

    /**
     * K-TEL-8: art arda ulaşılamama sayacı. [sonuc] true: eşitleme başarılı (0); false: PC'ye ulaşılamadı (+1); null:
     * bilinmiyor / başka hata / eşitleme denenmedi (aynı kalır). Ağa dönüşte ([agDondu]) sıfırlanır.
     */
    fun ardisikUlasilamadi(onceki: Int, sonuc: Boolean?, agDondu: Boolean): Int = when {
        agDondu || sonuc == true -> 0
        sonuc == false -> minOf(onceki, 1_000) + 1
        else -> onceki
    }

    /** K-TEL-8: hızlı eşitleme sürsün mü (ağa dönüşte bir kez her zaman denenir). */
    fun hizliKalsinMi(ardisik: Int, agDondu: Boolean): Boolean = agDondu || ardisik < ULASILAMADI_ESIGI

    /**
     * K-TEL-11: sonraki hızlı iş için kimlik. Çalışan bir işin kimliği hiç yeniden kurulmaz / iptal edilmez (sistem onu
     * durdurur): çalışmayan ilk kimlik; ikisi de çalışıyorsa null (biten iş `tazele -> sonra` ile yenisini kurar).
     */
    fun hedefKimlik(calisanlar: Set<Int>, a: Int, b: Int): Int? = when {
        a !in calisanlar -> a
        b !in calisanlar -> b
        else -> null
    }
}
