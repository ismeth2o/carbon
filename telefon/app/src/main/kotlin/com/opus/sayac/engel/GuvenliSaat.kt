package com.opus.sayac.engel

import java.time.Duration
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId

/*
 * Kurcalamaya dayanıklı saat (Android'siz, birim testli). Güvenlik bulgusu 1: telefon saati ileri alınınca kira/süre
 * erken bitmesin. Kararlar duvar saatine değil bir TABAN'a göre verilir: taban (duvar, açılıştan geçen süre) çifti bir
 * kez alınır ve kalıcı yazılır; "şimdi" = taban.duvar + (açılıştan geçen - taban.gecen). Açılıştan geçen süre
 * (elapsedRealtime) kullanıcı tarafından değiştirilemez. Saat değiştirmek kararı etkilemez.
 * - Aynı açılışta (açılış sayacı aynı, geçen süre geri gitmemiş) kayıtlı taban korunur: uygulama kapalıyken saat
 *   değiştirilse de etkisi olmaz.
 * - Yeniden açılışta taban duvar saatinden yeniden alınır (geçen süre sıfırlanır). Telefonun KENDİ tabanı ise en az
 *   kalıcı "son görülen an"dan ([tabanSec] sonAnMs) kurulur: saati geri alıp yeniden başlatmak onu geri götürmez.
 *   Saat ileri alınıp yeniden başlatılırsa iki taban da ileri kurulur (bilinen sınır); süren saatli engel penceresi
 *   bu yüzden ayrıca açılıştan geçen süreyle ölçülen kalıcı kalan süreyle ([KalanSure]) sürdürülür.
 * - PC'nin `simdi`si gelirse taban PC saatine çekilir (iki cihaz saatinin farkı da kapanır). Aynı açılışta yalnız ilk
 *   PC tabanı serbesttir; sonra PC saati o ilk tabandan en çok [UYUSMA_MS] ileri gidebilir ([pcSaatiKabul]).
 */
data class SaatTabani(val duvarMs: Long, val gecenMs: Long, val acilis: Int) {
    fun simdiMs(gecenMs: Long): Long = duvarMs + (gecenMs - this.gecenMs)
}

object GuvenliSaat {
    /**
     * Kayıtlı taban bu açılışta hâlâ geçerliyse onu, değilse duvar saatinden yeni tabanı döner.
     * [acilis]: Settings.Global.BOOT_COUNT (okunamazsa -1: yalnız geçen sürenin geri gitmesiyle anlaşılır).
     */
    fun tabanSec(kayitli: SaatTabani?, acilis: Int, gecenMs: Long, duvarMs: Long, sonAnMs: Long? = null): SaatTabani {
        if (ayniAcilis(kayitli, acilis, gecenMs)) return kayitli!!
        // [sonAnMs]: önceki açılışta en son görülen an. Aradan en az açılıştan geçen süre kadar zaman geçmiştir.
        val enAz = sonAnMs?.plus(gecenMs) ?: duvarMs
        return SaatTabani(maxOf(duvarMs, enAz), gecenMs, acilis)
    }

    /** [t] bu açılışta (açılış sayacı aynı, geçen süre geri gitmemiş) alınmış bir taban mı. */
    fun ayniAcilis(t: SaatTabani?, acilis: Int, gecenMs: Long): Boolean =
        t != null && t.acilis == acilis && gecenMs >= t.gecenMs

    /** PC saatine göre taban: PC'nin [pcSimdiMs] anı, cevabın alındığı geçen süreye eşlenir. */
    fun pcTabani(pcSimdiMs: Long, gecenMs: Long, acilis: Int) = SaatTabani(pcSimdiMs, gecenMs, acilis)

    /** Kendi saat ile karar saatinin duvar saatine "uyuşuyor" sayıldığı en büyük fark. */
    const val UYUSMA_MS = 120_000L

    /**
     * PC'nin bildirdiği an kabul edilir mi. [ilk]: bu açılıştaki ilk PC tabanı. Açılıştaki ilk PC cevabı serbesttir;
     * sonra PC saati o tabandan (açılıştan geçen süreyle ilerletilmiş hâlinden) en çok [UYUSMA_MS] İLERİ gidebilir:
     * büyük ileri sıçrama (PC saati ileri alınmış) yok sayılır, küçük adımlarla ileri kaydırma da birikmez (hep ilk
     * tabana göre ölçülür). Geri gitmek kabul edilir (karar saati geride: sıkı yön; PC kirası PC saatiyle ölçülür;
     * kendi saati etkilemez, bkz. [kendiTabanGuncelle]).
     */
    fun pcSaatiKabul(ilk: SaatTabani?, pcSimdiMs: Long, gecenMs: Long, acilis: Int): Boolean =
        !ayniAcilis(ilk, acilis, gecenMs) || pcSimdiMs - ilk!!.simdiMs(gecenMs) <= UYUSMA_MS

    /**
     * Telefonun KENDİ tabanı (saatli engel için ikinci saat; PC saati onu değiştirmez). Yalnız iki bağımsız kaynak,
     * duvar saati ([duvarMs]) ile PC'ye çekilmiş karar saati ([kararMs]), [UYUSMA_MS] içinde uyuşursa duvar saatine
     * yeniden çekilir; yoksa aynen kalır. Tek kaynağı (yalnız PC saati ya da yalnız telefon saati) oynatmak kendi
     * tabanı kaydırmaz.
     * - Aynı açılışta kendi taban İLERİ hiç çekilmez (açılıştan geçen süre güvenilir; telefon ve PC saatini birlikte
     *   ileri alma hilesi). Uyuşma payının altındaki kayma zaten düzeltilmez.
     * - Geri çekme (kendi saat ileride kalmışsa, ör. önceki açılıştan gelen "son an" yüzünden) yalnız karar saati bu
     *   açılışın İLK PC tabanıysa ([kararPcden]) yapılır (PC'nin sonraki geri sıçramaları kendi saati çekmez).
     */
    fun kendiTabanGuncelle(
        kendi: SaatTabani, duvarMs: Long, kararMs: Long, gecenMs: Long, acilis: Int, kararPcden: Boolean = true,
    ): SaatTabani {
        if (Math.abs(duvarMs - kararMs) > UYUSMA_MS) return kendi
        val fark = duvarMs - kendi.simdiMs(gecenMs)                   // > 0: kendi saat geride (ileri çekilecek)
        if (Math.abs(fark) <= UYUSMA_MS) return kendi
        if (fark > 0 && ayniAcilis(kendi, acilis, gecenMs)) return kendi
        if (fark < 0 && !kararPcden) return kendi
        return SaatTabani(duvarMs, gecenMs, acilis)
    }

    /** Kendi taban ile karar tabanı arasındaki sabit fark (sn; aynı geçen süre için kendi - karar). */
    fun kaymaSn(kendi: SaatTabani?, karar: SaatTabani?): Long {
        if (kendi == null || karar == null) return 0
        return Math.floorDiv((kendi.duvarMs - kendi.gecenMs) - (karar.duvarMs - karar.gecenMs), 1000L)
    }

    fun zaman(ms: Long, bolge: ZoneId = ZoneId.systemDefault()): OffsetDateTime =
        OffsetDateTime.ofInstant(Instant.ofEpochMilli(ms), bolge)

    /**
     * ui'dan gelen duvar saatli bitişi güvenli saat çerçevesine çevirir (ui "şimdi + 25 dk"yı duvar saatiyle hesaplar;
     * saat kurcalanmışsa aradaki fark eklenir ki süre gerçekten 25 dk olsun).
     */
    fun cerceveyeCevir(bitis: OffsetDateTime?, duvar: OffsetDateTime, guvenli: OffsetDateTime): OffsetDateTime? =
        bitis?.plus(Duration.between(duvar, guvenli))

    /** Kalıcı kalan sürenin üst sınırı: şüphede engel sürer ama en çok bu kadar (yeniden başlatmada sıfırdan sayılır). */
    const val EN_COK_KALAN_MS = 24 * 3_600_000L

    /**
     * Süren saatli engelin kalan süresini uzatır: eski kaydın bugünkü kalanı ile [yeniKalanMs]'nin (güncel pencereden,
     * en çok [EN_COK_KALAN_MS]) büyüğü. Saatler ileri alınınca güncel kalan 0 görünür ama eski kayıt kısalmaz; kayıt
     * kendini uzatmaz (yalnız gerçek pencere uzatır). Kalan yoksa null.
     */
    fun kalanUzat(eski: KalanSure?, yeniKalanMs: Long, gecenMs: Long, acilis: Int): KalanSure? {
        // G15 K13 (G05-2): eski kaydın kalanı açılış sayacına güvenmeden düşülür (BaglantiKorumasi.kalanSikiMs);
        // ADB ile boot_count değiştirilince açılıştan geçen TÜM süre düşülüp kalan silinmesin.
        val k = maxOf(eski?.let { BaglantiKorumasi.kalanSikiMs(it, gecenMs) } ?: 0L, yeniKalanMs.coerceIn(0L, EN_COK_KALAN_MS))
        return if (k <= 0L) null else KalanSure(k, gecenMs, acilis)
    }
}

/**
 * Açılıştan geçen süreyle (elapsedRealtime) ölçülen kalan süre: [acilis] açılışında geçen süre [gecenMs] iken
 * [kalanMs] kalmıştı. Duvar ya da PC saati değişse de bu süre dolmadan bitmez.
 */
data class KalanSure(val kalanMs: Long, val gecenMs: Long, val acilis: Int) {
    /**
     * Şu an kalan (ms, en az 0). Başka açılışta kapalı kalınan süre bilinmez (saat güvenilmez): yalnız açılıştan
     * geçen süre düşülür (sıkı yön; en çok kayıttaki kalan kadar fazladan sürer).
     */
    fun simdiKalan(gecenMs: Long, acilis: Int): Long {
        val gecti = if (this.acilis == acilis && gecenMs >= this.gecenMs) gecenMs - this.gecenMs else gecenMs
        return (kalanMs - gecti).coerceAtLeast(0L)
    }
}
