package com.opus.sayac.ui.bildirim

import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.ui.ana.SayacTusu
import com.opus.sayac.ui.sayacMetni
import java.time.OffsetDateTime

/*
 * Sayacın ekran dışı görünümü (bildirim + ana ekran widget'ı). Saf Kotlin: birim testte denenir; Android'e çeviren
 * DersBildirimi ve PencereCizici'dir.
 */

data class DersGosterimi(
    val evre: Evre,
    val baslik: String,
    val metin: String,
    /** CALISIYOR / DURAKLATILDI: net çalışma (sn); MOLA: kalan mola (sn); DURUYOR: 0. */
    val sureSn: Long,
    /** Süre geri sayıyor mu (mola). */
    val geriSayim: Boolean,
    /** Süre kendiliğinden ilerliyor mu (duraklatıldıysa / duruyorsa donuk). */
    val isliyor: Boolean,
    val tuslar: List<SayacTusu>,
) {
    /** Bildirim yalnız ders sürerken görünür. */
    val bildirimde: Boolean get() = evre != Evre.DURUYOR

    val sureMetni: String get() = sayacMetni(sureSn)
}

/** Bildirim / widget tuş yazısı (kısa). */
fun SayacTusu.kisaAd(): String = when (this) {
    SayacTusu.BASLAT -> "Başla"
    SayacTusu.DURAKLAT -> "Duraklat"
    SayacTusu.DEVAM -> "Devam"
    SayacTusu.MOLA -> "Mola"
    SayacTusu.MOLAYI_BITIR -> "Molayı bitir"
    SayacTusu.DURDUR -> "Bitir"
}

fun dersGosterimi(s: Sayac, simdi: OffsetDateTime, engelAcik: Boolean): DersGosterimi {
    val ad = s.ders?.ad ?: ""
    val engelEki = if (engelAcik) " · Engel açık" else ""
    return when (s.evre) {
        Evre.DURUYOR -> DersGosterimi(
            evre = Evre.DURUYOR,
            baslik = s.ders?.ad ?: "Ders seçilmedi",
            metin = if (s.ders != null) "Başlamaya hazır" else "Uygulamadan bir ders seç",
            sureSn = 0, geriSayim = false, isliyor = false,
            tuslar = if (s.ders != null) listOf(SayacTusu.BASLAT) else emptyList(),
        )
        Evre.CALISIYOR -> {
            val g = s.gecenSn(simdi)
            val h = s.hedefSn()
            DersGosterimi(
                evre = Evre.CALISIYOR, baslik = ad,
                metin = (if (g > h) "Hedef aşıldı, harika gidiyorsun" else "Çalışılıyor · hedef ${h / 60} dk") + engelEki,
                sureSn = g, geriSayim = false, isliyor = true,
                tuslar = listOf(SayacTusu.DURAKLAT, SayacTusu.MOLA, SayacTusu.DURDUR),
            )
        }
        Evre.DURAKLATILDI -> DersGosterimi(
            evre = Evre.DURAKLATILDI, baslik = ad,
            metin = (if (s.molaBitti) "Mola bitti · devam edelim mi?" else "Duraklatıldı") + engelEki,
            sureSn = s.gecenSn(simdi), geriSayim = false, isliyor = false,
            tuslar = listOf(SayacTusu.DEVAM, SayacTusu.MOLA, SayacTusu.DURDUR),
        )
        Evre.MOLA -> DersGosterimi(
            evre = Evre.MOLA, baslik = "Molada",
            metin = "Sonra: $ad$engelEki",
            sureSn = s.molaKalanSn(simdi), geriSayim = true, isliyor = true,
            tuslar = listOf(SayacTusu.MOLAYI_BITIR, SayacTusu.DURDUR),
        )
    }
}

/**
 * Bildirim kronometresinin tabanı (`Notification.setWhen`, duvar saati ms): sistem kronometresi süreyi duvar saatine
 * göre çizer. [duvarMs] çizim anının duvar saati; ileri sayımda geçen süre kadar geri, geri sayımda kalan kadar ileri.
 * Bulgu 15: telefon saati değişince taban eskisi kalırsa bildirimdeki süre bir sonraki çizime dek kayıyordu; saat
 * değişince ([SayacYansitici] ACTION_TIME_CHANGED dinler) yeniden çizilir ve taban yeni duvar saatinden alınır.
 */
fun kronometreTabani(duvarMs: Long, g: DersGosterimi): Long =
    if (g.geriSayim) duvarMs + g.sureSn * 1000 else duvarMs - g.sureSn * 1000
