package com.opus.sayac.ui.tema

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.dp

/** Yarıçaplar (Kâğıt prototipi): kart 12, tuş 12, alt sayfa üst 20; çip/hap tam yuvarlak (CircleShape). */
object OpusSekil {
    val kart = RoundedCornerShape(12.dp)
    val tus = RoundedCornerShape(12.dp)
    val serit = RoundedCornerShape(10.dp)
    val altSayfa = RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp)
}

private fun renkler() = (if (OpusRenk.aktif.koyu) darkColorScheme() else lightColorScheme()).let { taban ->
    taban.copy(
    primary = OpusRenk.accentBtn,
    onPrimary = OpusRenk.kagitYazi,
    primaryContainer = OpusRenk.izYesil,
    onPrimaryContainer = OpusRenk.textPrimary,
    secondary = OpusRenk.yaziMola,
    onSecondary = if (OpusRenk.aktif.koyu) OpusRenk.dolguYazi else OpusRenk.kagitYazi,
    secondaryContainer = OpusRenk.izMola,
    onSecondaryContainer = OpusRenk.textPrimary,
    background = OpusRenk.bgWindow,
    onBackground = OpusRenk.textPrimary,
    surface = OpusRenk.bgSidebar,
    onSurface = OpusRenk.textPrimary,
    surfaceVariant = OpusRenk.fill,
    onSurfaceVariant = OpusRenk.textSecondary,
    surfaceContainer = OpusRenk.bgSidebar,
    surfaceContainerLow = OpusRenk.bgSidebar,
    surfaceContainerHigh = OpusRenk.bgSidebar,
    surfaceContainerHighest = OpusRenk.bgSelected,
    inverseSurface = OpusRenk.textPrimary,
    inverseOnSurface = OpusRenk.bgSidebar,
    outline = OpusRenk.textSecondary,
    outlineVariant = OpusRenk.border,
    error = OpusRenk.danger,
    scrim = OpusRenk.perde,
    )
}

/** Uygulamanın teması: etkin palet (Kâğıt aydınlık ya da Gece karanlık; Ayarlar > Tema). */
@Composable
fun OpusTema(icerik: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = renkler(),
        typography = opusTypography,
        shapes = Shapes(small = OpusSekil.tus, medium = OpusSekil.kart, large = OpusSekil.kart),
        content = icerik,
    )
}
