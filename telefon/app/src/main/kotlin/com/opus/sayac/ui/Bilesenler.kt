package com.opus.sayac.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.BaglantiDurumu

/* spec-T2 bileşenleri: üst çubuk, rozet, liste grubu/satırı, anahtar, amber uyarı şeridi, nokta. */

/**
 * Kâğıt dilinin sert gölgesi (prototip: box-shadow 2px 3px 0): şeklin kopyası sağ alta kaydırılarak arkaya çizilir.
 * Clip'ten ÖNCE uygulanmalı (gölge öğenin dışına taşar).
 */
fun Modifier.sertGolge(sekil: Shape, renk: Color = OpusRenk.golge, dx: Dp = 2.dp, dy: Dp = 3.dp): Modifier = drawBehind {
    translate(dx.toPx(), dy.toPx()) { drawOutline(sekil.createOutline(size, layoutDirection, this), renk) }
}

/** Kâğıt kart: sert gölge + kâğıt zemin + ince kenar (prototip `.card`). Önceki `clip(kart).background(bgSidebar)` yerine. */
fun Modifier.kagitKart(sekil: Shape = OpusSekil.kart, zemin: Color = OpusRenk.bgSidebar): Modifier =
    sertGolge(sekil).clip(sekil).background(zemin).border(1.dp, OpusRenk.border, sekil)

@Composable
fun UstCubuk(baslik: String, sag: @Composable RowScope.() -> Unit = {}) {
    Row(Modifier.fillMaxWidth().height(64.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(baslik, style = OpusYazi.sayfaBasligi, color = OpusRenk.textPrimary, modifier = Modifier.weight(1f))
        sag()
    }
}

/** Durum noktası 8 dp. [bos]: 1,5 dp halka (Ulaşılamıyor). */
@Composable
fun Nokta(renk: Color, bos: Boolean = false) {
    val m = Modifier.size(8.dp)
    Box(if (bos) m.border(1.5.dp, renk, CircleShape) else m.background(renk, CircleShape))
}

/** Bağlantı rozeti (32 görünür / 48 dokunma). Eşleşme yoksa çizilmez. */
@Composable
fun BaglantiRozeti(d: BaglantiDurumu, tikla: () -> Unit) {
    val (metin, bos) = when (d) {
        BaglantiDurumu.Eslesmemis -> return
        is BaglantiDurumu.Bagli, is BaglantiDurumu.Esitleniyor -> "Bağlı" to false
        is BaglantiDurumu.Ulasilamiyor -> "Ulaşılamıyor" to true
    }
    Box(Modifier.heightIn(min = 48.dp).clickable(role = Role.Button, onClick = tikla), contentAlignment = Alignment.Center) {
        Row(
            Modifier.height(32.dp).background(OpusRenk.bgSidebar, CircleShape).border(1.dp, OpusRenk.border, CircleShape).padding(horizontal = 12.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Nokta(if (bos) OpusRenk.textSecondary else OpusRenk.yaziYesil, bos)
            Text(metin, style = OpusYazi.ipucu.copy(fontSize = OpusYazi.tarih.fontSize), color = OpusRenk.textSecondary)
        }
    }
}

@Composable
fun BolumBasligi(metin: String) {
    Text(metin, style = OpusYazi.bolumBasligi, color = OpusRenk.textSecondary,
        modifier = Modifier.padding(start = 4.dp, top = 8.dp, bottom = 0.dp))
}

/** Liste grubu: kâğıt kart (sert gölgeli), satırlar arasında 16 içeriden 1 dp ayraç. */
@Composable
fun ListeGrubu(icerik: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxWidth().kagitKart(), content = icerik)
}

@Composable
fun Ayrac(sol: Dp = 16.dp) {
    HorizontalDivider(Modifier.padding(start = sol), thickness = 1.dp, color = OpusRenk.border)
}

/** Ayarlar satırı (56): simge 20 + ad (+ alt satır) + sağ içerik. */
@Composable
fun ListeSatiri(
    ad: String,
    simge: ImageVector? = null,
    alt: (@Composable () -> Unit)? = null,
    yukseklik: Dp = 56.dp,
    tikla: (() -> Unit)? = null,
    /** Anahtarlı satır: TalkBack adı ve açık/kapalı durumunu birlikte okur (sağdaki [Anahtar] yalnız görünüm: `degis` null). */
    acik: Boolean? = null,
    bas: (@Composable () -> Unit)? = null,
    sag: @Composable RowScope.() -> Unit = {},
) {
    val m = Modifier.fillMaxWidth().heightIn(min = yukseklik)
    Row(
        when {
            tikla == null -> m
            acik != null -> m.toggleable(acik, role = Role.Switch) { tikla() }
            else -> m.clickable(role = Role.Button, onClick = tikla)
        }.padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        if (simge != null) Icon(simge, null, Modifier.size(20.dp), tint = OpusRenk.textSecondary)
        bas?.invoke()
        Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
            Text(ad, style = OpusYazi.govde, color = OpusRenk.textPrimary)
            alt?.invoke()
        }
        sag()
    }
}

/** Satır sağındaki değer (14 text_secondary) + isteğe bağlı nokta ve ok. */
@Composable
fun SatirDegeri(metin: String, nokta: Color? = null, ok: Boolean = false) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        if (nokta != null) Nokta(nokta)
        Text(metin, style = OpusYazi.etiket, color = OpusRenk.textSecondary)
        if (ok) Icon(Simge.ileri, null, Modifier.size(16.dp), tint = OpusRenk.textSecondary)
    }
}

/** Anahtar 52×32: Kâğıt dili (prototip `.toggle`): mürekkep kenar ve top; açık yeşil, kapalı nötr iz. */
@Composable
fun Anahtar(acik: Boolean, degis: ((Boolean) -> Unit)?, etkin: Boolean = true) {
    Switch(
        checked = acik, onCheckedChange = degis, enabled = etkin,
        colors = SwitchDefaults.colors(
            checkedTrackColor = OpusRenk.durumCalisma, checkedThumbColor = OpusRenk.textPrimary,
            checkedBorderColor = OpusRenk.textPrimary,
            uncheckedTrackColor = OpusRenk.bgSelected, uncheckedThumbColor = OpusRenk.textPrimary,
            uncheckedBorderColor = OpusRenk.textPrimary,
            disabledCheckedTrackColor = OpusRenk.izYesil, disabledCheckedThumbColor = OpusRenk.textMuted,
            disabledUncheckedTrackColor = OpusRenk.fill, disabledUncheckedThumbColor = OpusRenk.textMuted,
        ),
    )
}

/** Amber kurulum şeridi (48, yarıçap 12): uyarı simgesi + metin + metin tuşu. */
@Composable
fun UyariSeridi(metin: String, tus: String, tikla: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).background(OpusRenk.izAmber, RoundedCornerShape(12.dp))
            .border(1.dp, OpusRenk.durumAsim, RoundedCornerShape(12.dp)).padding(start = 12.dp, end = 4.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(Simge.uyari, null, Modifier.size(16.dp), tint = OpusRenk.yaziAmber)
        Text(metin, style = OpusYazi.tarih, color = OpusRenk.yaziAmber, modifier = Modifier.weight(1f))
        Box(
            Modifier.heightIn(min = 48.dp).clip(OpusSekil.tus).clickable(role = Role.Button, onClick = tikla)
                .padding(horizontal = 8.dp),
            contentAlignment = Alignment.Center,
        ) { Text(tus, style = OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight), color = OpusRenk.yaziAmber) }
    }
}

/** İkincil tuş (48): kâğıt zemin + 1,5 dp mürekkep kenar (prototip `.btn`). */
@Composable
fun IkincilTus(metin: String, modifier: Modifier = Modifier, simge: ImageVector? = null, etkin: Boolean = true, tikla: () -> Unit) {
    Row(
        modifier.heightIn(min = 48.dp).clip(OpusSekil.tus).background(OpusRenk.bgSidebar)
            .border(1.5.dp, if (etkin) OpusRenk.textPrimary else OpusRenk.textMuted, OpusSekil.tus)
            .clickable(enabled = etkin, role = Role.Button, onClick = tikla).padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
    ) {
        val renk = if (etkin) OpusRenk.textPrimary else OpusRenk.textMuted
        if (simge != null) Icon(simge, null, Modifier.size(20.dp), tint = renk)
        Text(metin, style = OpusYazi.tus, color = renk)
    }
}

/**
 * Birincil tuş (48): kobalt zemin, beyaz yazı, koyu kobalt sert gölge (prototip `.btn.primary`). [yesil]: açık yeşil
 * zemin + mürekkep kenar (eşleştirme ekranının "Eşle"/"Bağlan"/"Aynı" tuşları).
 */
@Composable
fun BirincilTus(metin: String, modifier: Modifier = Modifier, etkin: Boolean = true, yesil: Boolean = false, tikla: () -> Unit) {
    var m = modifier.heightIn(min = 48.dp)
    if (etkin && !yesil) m = m.sertGolge(OpusSekil.tus, OpusRenk.kobaltGolge)
    m = m.clip(OpusSekil.tus).background(if (!etkin) OpusRenk.fill else if (yesil) OpusRenk.izYesil else OpusRenk.accentBtn)
    if (etkin && yesil) m = m.border(1.5.dp, OpusRenk.kenarYesil, OpusSekil.tus)
    if (!etkin) m = m.border(1.dp, OpusRenk.border, OpusSekil.tus)
    val yazi = when { !etkin -> OpusRenk.textMuted; yesil -> OpusRenk.dolguYazi; else -> OpusRenk.kagitYazi }
    Box(
        m
            .clickable(enabled = etkin, role = Role.Button, onClick = tikla).padding(horizontal = 16.dp),
        contentAlignment = Alignment.Center,
    ) { Text(metin, style = OpusYazi.tus, color = yazi) }
}

@Composable
fun Bosluk(y: Dp) = Spacer(Modifier.height(y))

