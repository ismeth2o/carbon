package com.opus.sayac.ui.ana

import com.opus.sayac.engel.DurtuOlayi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.Durtu
import com.opus.sayac.veri.DurtuSonucu

/*
 * Aşama 3 (fikir 1): dürtü kartı ve direnç sayacının saf kararları (Android'siz; A1Testleri dener).
 * Kart yalnız bir yöne iter: dersi başlatır ya da kapanır. Engeli kaldıran, gevşeten bir seçeneği YOKTUR; kartın
 * kapanması (süre dolması, geri tuşu, "10 dk sonra") Shorts/Reels engeline dokunmaz.
 */

/** Kartta seçilen yol. KAPAT: geri tuşu ya da "Kapat"; SURE_DOLDU: 20 sn doldu (ikisinde de sonuç ENGELDE kalır). */
enum class DurtuSecimi { BES_DK, IKI_DK, ERTELE, KAPAT, SURE_DOLDU }

/** "5 dk başla" / "2 dk soru çöz" basılınca sayaca ne yapılır. */
enum class DurtuSayacEylemi {
    /** Sayaç duruyor: ders seçilip başlatılır. */
    BASLAT,
    /** Sayaç duraklatılmış: kaldığı yerden sürer. */
    DEVAM,
    /** Ders zaten sürüyor: yalnız kart kapanır. */
    YALNIZ_KAPAT,
    /** Molada: "Derse dön" molayı bitirir (kullanıcının kendi seçimi), ders sürer. */
    MOLAYI_BITIR,
    /** Hiç ders yok: başlatılacak bir şey yok, kart kapanır, dürtü derse dönmüş sayılmaz. */
    DERS_YOK,
}

object DurtuKartKurali {
    /** Kart en çok bu kadar açık kalır (etkileşim yoksa kendiliğinden kapanır); yakalamadan sonra da bu süre içinde açılır. */
    const val GOSTERIM_MS = 20_000L

    /** Günün bu sayıdan fazla dürtüsünde kart kısalır: tek seçenek, tek dokunuş. */
    const val KISA_ESIK = 3

    /** "10 dk sonra tekrar sor". */
    const val ERTELE_MS = 10 * 60_000L

    /**
     * Kart açılsın mı: ekranda (Opus önde), son dürtü [GOSTERIM_MS] içinde yakalanmış ve bu dürtünün kartı daha önce
     * kapatılmamış. [simdiMs] ve olayın anı tekdüze saattir; ileri tarihli an (olmamalı) açtırmaz.
     */
    fun acilsin(olay: DurtuOlayi?, kapatilan: Long?, simdiMs: Long, gorunur: Boolean): Boolean {
        if (olay == null || !gorunur) return false
        if (olay.durtu.zamanMs == kapatilan) return false
        if (olay.durtu.sonuc != DurtuSonucu.ENGELDE) return false
        val gecen = simdiMs - olay.anMs
        return gecen in 0 until GOSTERIM_MS
    }

    /** Açık kartın süresi doldu mu ([acildiMs] kartın açıldığı tekdüze an). Saat geri gitmiş görünürse kapanır. */
    fun zamanAsimi(acildiMs: Long, simdiMs: Long): Boolean {
        val gecen = simdiMs - acildiMs
        return gecen < 0 || gecen >= GOSTERIM_MS
    }

    /** Geri sayım metni için kalan saniye (0..20, yukarı yuvarlı). */
    fun kalanSn(acildiMs: Long, simdiMs: Long): Int {
        val gecen = (simdiMs - acildiMs).coerceIn(0L, GOSTERIM_MS)
        return ((GOSTERIM_MS - gecen + 999) / 1000).toInt()
    }

    /** Günün kaçıncı dürtüsü (bugünkü kayıt sayısı) [KISA_ESIK]'i geçtiyse kısa kart. */
    fun kisa(bugunkuSayi: Int): Boolean = bugunkuSayi > KISA_ESIK

    /** Kartın başlığındaki ad: uygulama etiketinden ("youtube" -> Shorts). */
    fun uygulamaAdi(etiket: String): String = when (etiket) {
        "youtube" -> "Shorts"
        "instagram" -> "Reels"
        "tiktok" -> "TikTok"
        else -> "Bu uygulama"
    }

    fun baslik(etiket: String): String = "${uygulamaAdi(etiket)} şimdilik kapalı."

    fun denemeMetni(bugunkuSayi: Int): String = "Bugün ${maxOf(1, bugunkuSayi)}. deneme"

    /** Bugün kalan hedef (sn). Hedef yoksa null (satır gizlenir); hedef aşıldıysa 0. */
    fun kalanHedefSn(hedefSn: Long, toplamSn: Long): Long? = if (hedefSn <= 0) null else maxOf(0L, hedefSn - toplamSn)

    /** Kartın önerdiği ders: sayaçtaki ders (sürüyorsa ya da seçiliyse), yoksa son seçilen, yoksa ilk ders. */
    fun ders(dersler: List<Ders>, sayactaki: Ders?, sonSecilen: Long?): Ders? =
        sayactaki?.let { s -> dersler.firstOrNull { it.id == s.id } ?: s }
            ?: dersler.firstOrNull { it.id == sonSecilen } ?: dersler.firstOrNull()

    fun sayacEylemi(duruyor: Boolean, duraklatildi: Boolean, dersVar: Boolean, molada: Boolean = false): DurtuSayacEylemi = when {
        duruyor && !dersVar -> DurtuSayacEylemi.DERS_YOK
        duruyor -> DurtuSayacEylemi.BASLAT
        duraklatildi -> DurtuSayacEylemi.DEVAM
        molada -> DurtuSayacEylemi.MOLAYI_BITIR
        else -> DurtuSayacEylemi.YALNIZ_KAPAT
    }

    /**
     * Dürtünün yazılacak sonucu (null: dokunulmaz, ENGELDE kalır). Derse dönüş yalnız gerçekten bir ders başladıysa
     * ya da zaten sürüyorsa sayılır.
     */
    fun sonuc(secim: DurtuSecimi, eylem: DurtuSayacEylemi): DurtuSonucu? = when (secim) {
        DurtuSecimi.BES_DK, DurtuSecimi.IKI_DK ->
            if (eylem == DurtuSayacEylemi.DERS_YOK) null else DurtuSonucu.DERSE_DONDU
        DurtuSecimi.ERTELE -> DurtuSonucu.ERTELEDI
        DurtuSecimi.KAPAT, DurtuSecimi.SURE_DOLDU -> null
    }

    /** Birincil düğme: sayaç duruyorsa "5 dk başla · Ders", ders sürüyorsa "Derse dön · Ders". */
    fun birincilEtiket(duruyor: Boolean, dersAdi: String?): String {
        val ad = dersAdi?.takeIf { it.isNotBlank() }
        val bas = if (duruyor) "5 dk başla" else "Derse dön"
        return if (ad == null) bas else "$bas · $ad"
    }

    /** Seçimden sonra kısa not (snackbar); suçlamayan, prototip dili. */
    fun notMetni(secim: DurtuSecimi, eylem: DurtuSayacEylemi, etiket: String): String? = when (secim) {
        DurtuSecimi.BES_DK -> if (eylem == DurtuSayacEylemi.DERS_YOK) "Önce bir ders ekle, sonra 5 dk ile başla." else "Dürtüyü derse çevirdin."
        DurtuSecimi.IKI_DK -> if (eylem == DurtuSayacEylemi.DERS_YOK) "Önce bir ders ekle, sonra 2 dk ile başla."
        else "2 dakika, tek soru. Bitince devam etmek de durmak da senin kararın."
        DurtuSecimi.ERTELE -> "Tamam, 10 dk sonra yeniden soracağım. ${uygulamaAdi(etiket)} bu arada kapalı."
        DurtuSecimi.KAPAT -> null
        DurtuSecimi.SURE_DOLDU -> "Kart kapandı. ${uygulamaAdi(etiket)} kapalı kalıyor."
    }

    /** Bugün derse dönen dürtü sayısı (direnç sayacı). */
    fun bugunDerseDonen(bugunku: List<Durtu>): Int = bugunku.count { it.sonuc == DurtuSonucu.DERSE_DONDU }

    /** Ana sayfadaki direnç satırı; hiç yoksa null (kart gösterilmez). */
    fun direncMetni(n: Int): String? = if (n > 0) "Bugün $n direnç: dürtüyü derse çevirdin." else null

    /**
     * "10 dk sonra tekrar sor" bildirimi gösterilsin mi. [bekleyenMs] kurulan hedef an (tekdüze; yoksa null: zaten
     * gösterildi ya da hiç kurulmadı). Ders o arada başladıysa gösterilmez; çok geç gelen alarm (1 saatten eski) de.
     */
    fun hatirlatmaGosterilsin(bekleyenMs: Long?, simdiMs: Long, dersSuruyor: Boolean): Boolean {
        if (bekleyenMs == null || dersSuruyor) return false
        val gecen = simdiMs - bekleyenMs
        return gecen >= -60_000L && gecen <= 60 * 60_000L
    }

    const val HATIRLATMA_METNI = "Hazırsan 5 dk ile başla."
}
