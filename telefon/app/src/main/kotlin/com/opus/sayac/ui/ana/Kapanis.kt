package com.opus.sayac.ui.ana

import com.opus.sayac.ui.saatteMetni
import com.opus.sayac.veri.SurecKapanisi
import java.time.Instant
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit

/*
 * Ders sürerken uygulama zorla durduruldu mu (Ayarlar > Zorla durdur, ya da Android'in "kullanıcı istedi" diye
 * bildirdiği kaydırma)? Saf Kotlin: kapanış listesi (veri/KapanisGecmisi) ve zaman dışarıdan verilir.
 *
 * Kural: yalnız kullanıcının durdurduğu ve daha önce işlenmemiş kapanışlar sayılır. Süren oturumun son açık
 * aralığı (CALISIYOR: açık aralığın başı, MOLA: molanın başı) başladıktan SONRAKİ en erken kapanış anında sayaç
 * duraklar; arada geçen süre çalışma sayılmaz. Bellek yetersizliği / çökme / pil yöneticisi kapanışları kullanıcıyı
 * cezalandırmaz (sayaç eskisi gibi sürer). İlk açılışta (kayıt hiç yok) eski kapanışlar yalnız işlenmiş sayılır.
 *
 * Saat kurcalama (saldırı benzetimi 7, 2026-12-11): Android kapanış anını DUVAR saatiyle yazar, sayaç ise güvenli
 * saatle (GuvenliSaat) ölçer. Kapanış anı önce güvenli çerçeveye çevrilir ([duvarFarkiMs]); saat ileri alınıp
 * uygulama kapatıldıysa (çevrilmiş an şimdiden [KAPANIS_SAAT_PAYI_MS]'den fazla ileride) kapanışın gerçek anı
 * bilinemez: açık aralık hiç sayılmaz (sayaç aralığın başında durur). Eskiden şimdiye çekiliyordu; uygulama ölüyken
 * (engel kapalıyken) geçen süre çalışma sayılıyordu.
 */

/** Sonuç. [sayac] null: sayaca dokunulmaz. [islenenler]: kalıcı yazılacak işlenmiş kapanış zamanları. */
data class KapanisKarari(val sayac: Sayac?, val durduAn: OffsetDateTime?, val islenenler: Set<Long>)

/** İşlenen kapanış kaydında tutulan en çok zaman (sistem listesi zaten küçük; kayıt sınırsız büyümesin). */
const val ISLENEN_KAPANIS_SINIRI = 64

/** Güvenli çerçeveye çevrilmiş kapanış anı şimdiyi bu kadar aşabilir (saat eşitleme kayması); fazlası kurcalama. */
const val KAPANIS_SAAT_PAYI_MS = 5 * 60_000L

/** Taşmasız toplama (bozuk / uç kapanış zamanı). */
private fun doyumluTopla(a: Long, b: Long): Long {
    val r = a + b
    return if (((a xor r) and (b xor r)) < 0) (if (b > 0) Long.MAX_VALUE else Long.MIN_VALUE) else r
}

/**
 * [s]: geri yüklenen sayaç, [kapanislar]: Android'in son kapanışları, [islenenler]: daha önce işlenenler (null: hiç
 * yazılmadı), [simdi]: sayacın saati (kurcalamaya dayanıklı), [duvarFarkiMs]: şu an (güvenli saat − duvar saati);
 * kapanış zamanları bu farkla güvenli çerçeveye çevrilir. Aynı girdiyle ikinci kez çağrı (sonucun [islenenler]'i
 * ile) hiçbir şey yapmaz. Çevrilmiş kapanış anı [simdi]'yi [KAPANIS_SAAT_PAYI_MS] içinde aşıyorsa [simdi]'ye
 * çekilir, daha fazla aşıyorsa (saat ileri alınıp kapatıldı) açık aralık hiç sayılmaz; açık aralığın başından
 * önceyse yok sayılır (o aralıktan önceki bir kapanış). Bilinen sınır: saat geri alınıp uygulama kapatılır ve açmadan
 * önce saat düzeltilirse duvar saatli kayıt aralıktan önceki bir kapanıştan ayırt edilemez (cihazda süreç kimliğiyle
 * çözülebilir).
 */
fun kapanisKarari(
    s: Sayac, kapanislar: List<SurecKapanisi>, islenenler: Set<Long>?, simdi: OffsetDateTime, duvarFarkiMs: Long = 0L,
): KapanisKarari {
    val kullanici = kapanislar.filter { it.kullaniciDurdurdu }.map { it.zamanMs }.toSet()
    val kayit = (islenenler.orEmpty() + kullanici).sortedDescending().take(ISLENEN_KAPANIS_SINIRI).toSet()
    val hic = KapanisKarari(null, null, kayit)
    if (islenenler == null) return hic
    val bas = when (s.evre) {
        Evre.CALISIYOR -> s.acikBasi
        Evre.MOLA -> s.molaBasi
        else -> null
    } ?: return hic
    val basMs = bas.toInstant().toEpochMilli()
    val ilk = (kullanici - islenenler).map { doyumluTopla(it, duvarFarkiMs) }.filter { it >= basMs }.minOrNull() ?: return hic
    // Mola kapanıştan önce kendiliğinden bitmişti: molaDenetle "Mola bitti" diye duraklatır, burada iş yok.
    if (s.evre == Evre.MOLA && ilk >= basMs + s.molaUzunluguSn() * 1000) return hic
    val simdiMs = simdi.toInstant().toEpochMilli()
    val anMs = when {
        ilk <= simdiMs -> ilk
        ilk - simdiMs <= KAPANIS_SAAT_PAYI_MS -> simdiMs
        else -> basMs                                    // saat ileri alınıp kapatıldı: açık aralık sayılmaz
    }
    val an = OffsetDateTime.ofInstant(Instant.ofEpochMilli(anMs), simdi.offset).truncatedTo(ChronoUnit.SECONDS)
        .let { if (it.isBefore(bas)) bas else it }
    return KapanisKarari(s.kapanistaDuraklat(an), an, kayit)
}

/** Ana sayfadaki yumuşak not: "Carbon kapatıldığında sayaç 14:05'te durdu. Devam etmek için Devam'a dokun." */
fun kapanisNotuMetni(an: OffsetDateTime): String =
    "Carbon kapatıldığında sayaç ${saatteMetni(an)} durdu. Devam etmek için Devam'a dokun."
