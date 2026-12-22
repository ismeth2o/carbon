package com.opus.sayac.ui.bildirim

import com.opus.sayac.veri.AktifDersDurumu
import com.opus.sayac.veri.PcDurumu
import java.time.Duration
import java.time.format.DateTimeFormatter

/*
 * Telefonda PC dersinin canlı hâli (sözleşme "7"; S1-36). Saf Kotlin: birim testte denenir; Android'e çeviren
 * PcDersBildirimi. SALT OKUNUR: düğme yok, dokununca yalnız uygulama açılır; hiçbir şeyi değiştirmez.
 */

data class PcDersGosterimi(
    val baslik: String,
    val metin: String,
    /** Kronometre tabanı (telefon duvar saati, ms); null: süre gösterilmez (duraklatıldı). */
    val kronometreMs: Long?,
    /** Kronometre geri sayıyor mu (PC molasının bitişine). */
    val geriSayim: Boolean,
)

private val SS_DD: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")

/**
 * Gösterilecek PC dersi; ders yoksa, bilgi eski/ eksikse ya da ayar kapalıysa null. [simdiMs] telefon duvar saati.
 * Bilgi [PC_DERSI_TAZE_MS]'den eskiyse gösterilmez (PC kapandı / ağ yok: eski ders "sürüyor" görünmesin).
 * Ağdan gelen uç zamanlar (yıl ±999999999: milisaniyeye çevrilirken taşar) istisna atmaz, null döner: bu işlev
 * arka planda istisna yakalanmadan çağrılsa da uygulamayı çökertemez.
 */
fun pcDersGosterimi(pc: PcDurumu?, simdiMs: Long, acik: Boolean): PcDersGosterimi? = try {
    pcDersGosterimiKati(pc, simdiMs, acik)
} catch (_: ArithmeticException) {
    null
} catch (_: java.time.DateTimeException) {
    null
}

/** Kilit ekranında gösterilen ders adı en çok bu kadar karakter (PC'den gelen ad sınırsız olabilir). */
const val PC_DERS_ADI_EN_COK = 60

/** Kilit ekranında görünmeyen ya da metni ters çeviren karakter türleri (Cf: U+202E, U+2066..2069, U+200B; Zl, Zp). */
private val GORUNMEZ_TURLER = setOf(
    Character.FORMAT.toInt(), Character.LINE_SEPARATOR.toInt(), Character.PARAGRAPH_SEPARATOR.toInt(),
)

internal fun kisaDersAdi(ad: String): String {
    // K-TEL-7: denetim karakterleri yanında yön/biçim (bidi, sıfır genişlik) ve satır/paragraf ayırıcıları da atılır.
    val t = ad.filterNot { it.isISOControl() || Character.getType(it) in GORUNMEZ_TURLER }.trim()
    if (t.length <= PC_DERS_ADI_EN_COK) return t
    val kes = if (t[PC_DERS_ADI_EN_COK - 2].isHighSurrogate()) PC_DERS_ADI_EN_COK - 2 else PC_DERS_ADI_EN_COK - 1
    return t.take(kes) + "…"
}

private fun pcDersGosterimiKati(pc: PcDurumu?, simdiMs: Long, acik: Boolean): PcDersGosterimi? {
    if (!acik || pc == null) return null
    val d = pc.dersAktif ?: return null
    val alindi = pc.alindi ?: return null
    val fark = Duration.between(pc.simdi, alindi).toMillis()
    val alindiMs = alindi.toInstant().toEpochMilli()
    if (simdiMs - alindiMs > PC_DERSI_TAZE_MS || alindiMs - simdiMs > 60_000L) return null
    // fark: PC'nin `simdi`si ile telefonun alınma anı arası; PC zamanlarını telefon saatine çevirir.
    val ad = kisaDersAdi(d.dersAdi).ifEmpty { "Ders" }
    val baslangic = d.basladi.atZoneSameInstant(java.time.ZoneId.systemDefault()).toLocalTime().format(SS_DD)
    return when (d.durum) {
        AktifDersDurumu.CALISIYOR -> PcDersGosterimi(
            baslik = "PC'de: $ad",
            metin = "Bilgisayarda ders sürüyor · başlangıç $baslangic",
            kronometreMs = d.basladi.toInstant().toEpochMilli() + fark,
            geriSayim = false,
        )
        AktifDersDurumu.DURAKLATILDI -> PcDersGosterimi(
            baslik = "PC'de: $ad",
            metin = "Bilgisayarda ders duraklatıldı · başlangıç $baslangic",
            kronometreMs = null,
            geriSayim = false,
        )
        AktifDersDurumu.MOLA -> {
            val bitis = pc.mola?.bitis?.toInstant()?.toEpochMilli()?.plus(fark)?.takeIf { it > simdiMs }
            PcDersGosterimi(
                baslik = "PC'de: $ad",
                metin = if (bitis != null) "Bilgisayarda mola · kalan süre" else "Bilgisayarda mola",
                kronometreMs = bitis,
                geriSayim = bitis != null,
            )
        }
    }
}

/** PC'nin durum bilgisi en çok bu kadar eski olabilir (ms). */
const val PC_DERSI_TAZE_MS = 30L * 60_000
