package com.opus.sayac.engel

import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelNedeni
import java.time.Duration
import java.time.OffsetDateTime

/*
 * Aşama 3, fikir 6 "Bağlantı koptu = engel sürer" (A6; güvenlik turu 7, 03-B2; Android'siz, birim testli).
 *
 * Sorun: PC'de ders sürerken PC'nin `/v2/engel` cevabı kısa süreli bir izin verir (`bitis` = PC'nin şimdisi + birkaç
 * dk; her yenilemede uzar). Telefonda Wi-Fi kapatılınca (ya da PC'ye ulaşılamayınca) bu izin birkaç dakikada biter ve
 * engel kalkardı: "Wi-Fi'ı kapat" en ucuz kaçıştı.
 *
 * Kural: Taze bir PC cevabı DERS engelini etkin bildirdiğinde telefon bir "bağlantı koruması" kurar: PC'ye bir daha
 * ulaşılamazsa engel en çok [EN_COK] (90 dk) daha sürer; PC ders sonunu bildirdiyse ([EngelBilgisi.dersSonu]) o daha
 * erkense o ana dek. Her taze PC cevabı korumayı YENİDEN kurar (PC'nin sözü geçerli): ders bitmişse (etkin=false ya
 * da neden DERS değil) koruma hemen silinir ve engel PC'nin dediği gibi kalkar.
 *
 * Süre saatlerden bağımsız tutulur: [KalanSure] (açılıştan geçen süre, elapsedRealtime + açılış sayacı) ile; saat
 * ileri / geri alınsa da uzamaz ya da kısalmaz. Telefon yeniden başlatılırsa kapalı geçen süre bilinemez (duvar saati
 * güvenilmez): kayıttaki kalan süre yeni açılışta sürer (sıkı yön), yine en çok 90 dk. EngelMerkezi kalanı her
 * güncellemede ve kapanışta o anki değerine çekip yazar; böylece yeniden açılışta son görülen kalandan devam eder.
 *
 * Saatli engel (takvim) ve elle engel bu korumadan etkilenmez: yalnız PC'nin DERS nedeni koruma kurar.
 * Önbellekten okunan (taze olmayan) PC cevabı korumaya dokunmaz.
 */
object BaglantiKorumasi {
    /** Bağlantı kopunca ders engelinin en çok süreceği süre (son başarılı PC temasından). Kesin üst sınır. */
    val EN_COK: Duration = Duration.ofMinutes(90)
    val EN_COK_MS: Long = EN_COK.toMillis()

    /**
     * Taze PC cevabından sonra bağlantı kopunca engelin sürebileceği süre (ms, 0..[EN_COK_MS]); 0: koruma yok.
     * [simdi]: güvenli saat (PC saatine çekilmiş; [EngelBilgisi.dersSonu] PC saatindedir).
     */
    fun kalanMs(b: EngelBilgisi, simdi: OffsetDateTime): Long {
        if (!b.etkin || b.neden != EngelNedeni.DERS) return 0L
        val son = b.dersSonu ?: return EN_COK_MS
        return Duration.between(simdi, son).toMillis().coerceIn(0L, EN_COK_MS)
    }

    /** Taze PC cevabıyla kurulan yeni koruma (eskisinin yerine; PC'nin sözü geçerli). null: koruma yok / silinir. */
    fun tazeCevap(b: EngelBilgisi, simdi: OffsetDateTime, gecenMs: Long, acilis: Int): KalanSure? =
        kalanMs(b, simdi).takeIf { it > 0L }?.let { KalanSure(it, gecenMs, acilis) }

    /**
     * Kaydı şu anki kalanına çeker (yeniden açılışta kapalı kalınan süre bilinmediğinden kayıt hep son görülen kalanı
     * taşısın). Kayıt asla uzamaz; tavan [EN_COK_MS]. Bitmişse null.
     */
    fun guncel(k: KalanSure?, gecenMs: Long, acilis: Int): KalanSure? {
        val kalan = k?.let { kalanSikiMs(it, gecenMs) }?.coerceAtMost(EN_COK_MS) ?: return null
        return if (kalan <= 0L) null else KalanSure(kalan, gecenMs, acilis)
    }

    /**
     * Güvenlik G05: kalan süre AÇILIŞ SAYACINA GÜVENMEDEN. Açılış sayacı (Settings.Global.BOOT_COUNT) ADB ile
     * değiştirilebilir (`settings put global boot_count …`); [KalanSure.simdiKalan] sayaç farklıysa açılıştan geçen
     * TÜM süreyi düşer, telefon uzun süredir açıksa koruma anında biterdi. Burada geçen süre geri gitmediyse aynı
     * açılış sayılır: düşülen süre hiçbir durumda gerçekte geçenden fazla olamaz (gerçek yeniden başlatmada en çok
     * kayıttaki kalan kadar fazladan sürer; sıkı yön, tavan [EN_COK_MS]).
     */
    internal fun kalanSikiMs(k: KalanSure, gecenMs: Long): Long {
        val gecti = if (gecenMs >= k.gecenMs) gecenMs - k.gecenMs else gecenMs
        return (k.kalanMs - gecti).coerceAtLeast(0L)
    }
}
