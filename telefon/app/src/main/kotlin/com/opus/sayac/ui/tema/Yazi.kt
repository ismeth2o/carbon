package com.opus.sayac.ui.tema

import androidx.compose.material3.Typography
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/*
 * Yazı: gövde sistem sans (Android'de Roboto); süre ve sayılar eş aralıklı (Kâğıt prototipi `.num`: monospace,
 * tabular). BÜYÜK HARF ve harf aralığı yok. Rakamlar tabular ("tnum").
 */
private val aile = FontFamily.Default
private val rakam = FontFamily.Monospace
private fun s(boyut: Int, kalinlik: Int, f: FontFamily = aile) = TextStyle(
    fontFamily = f, fontSize = boyut.sp, fontWeight = FontWeight(kalinlik),
    letterSpacing = 0.sp, fontFeatureSettings = "tnum",
)

object OpusYazi {
    val sure = s(48, 600, rakam)        // sayaç süresi (eş aralıklı)
    val toplamSure = s(38, 600, rakam)  // İstatistik toplamı
    val sayfaBasligi = s(24, 650)
    val tekerSecili = s(24, 600)
    val karoDegeri = s(20, 600, rakam)
    val altBaslik = s(17, 600)
    val tekerKomsu = s(16, 400)
    val basla = s(16, 500)
    val tus = s(15, 500)
    val kartBasligi = s(15, 600)
    val govde = s(15, 400)
    val etiket = s(14, 400)
    val tarih = s(13, 400)
    val bolumBasligi = s(13, 500)
    val ipucu = s(12, 400)
    val sekme = s(12, 500)
    val saatEtiketi = s(11, 400)
}

internal val opusTypography = Typography(
    headlineSmall = OpusYazi.sayfaBasligi,
    titleMedium = OpusYazi.altBaslik,
    titleSmall = OpusYazi.kartBasligi,
    bodyLarge = OpusYazi.govde,
    bodyMedium = OpusYazi.etiket,
    bodySmall = OpusYazi.tarih,
    labelLarge = OpusYazi.tus,
    labelMedium = OpusYazi.sekme,
    labelSmall = OpusYazi.saatEtiketi,
)
