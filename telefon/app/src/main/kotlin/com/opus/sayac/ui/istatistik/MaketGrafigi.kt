package com.opus.sayac.ui.istatistik

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi

/** Grafik görünümü (prototip "Maket | 2D"): Maket her ders kendi şeridinde arka arkaya; 2D üst üste yığılmış alan. */
enum class GrafikGorunumu { MAKET, IKI_D }

/** Maket/2D seçici: prototipteki küçük iki parçalı düğme. */
@Composable
fun GorunumSecici(secili: GrafikGorunumu, sec: (GrafikGorunumu) -> Unit) {
    Row(Modifier.background(OpusRenk.fill, RoundedCornerShape(10.dp)).padding(3.dp), horizontalArrangement = Arrangement.spacedBy(3.dp)) {
        listOf(GrafikGorunumu.MAKET to "Maket", GrafikGorunumu.IKI_D to "2D").forEach { (g, ad) ->
            val acik = g == secili
            var m = Modifier.heightIn(min = 36.dp).clip(RoundedCornerShape(8.dp)).background(if (acik) OpusRenk.bgSidebar else OpusRenk.fill)
            if (acik) m = m.border(1.5.dp, OpusRenk.textPrimary, RoundedCornerShape(8.dp))
            Box(m.selectable(acik, role = Role.RadioButton) { sec(g) }.padding(horizontal = 14.dp), contentAlignment = Alignment.Center) {
                Text(ad, style = OpusYazi.sekme, color = if (acik) OpusRenk.textPrimary else OpusRenk.textSecondary)
            }
        }
    }
}

/** Ders lejantı (prototip): renk noktası + ad + dönem toplamı; dokununca o ders öne gelir, diğerleri soluklaşır. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DersLejanti(katmanlar: List<Katman>, secili: String?, sec: (String?) -> Unit) {
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)) {
        katmanlar.filter { k -> k.sn.any { it > 0 } }.forEach { k ->
            val acik = secili == k.ad
            var m = Modifier.heightIn(min = 36.dp).clip(CircleShape)
                .background(if (acik) OpusRenk.izYesil else OpusRenk.bgSelected)
            if (acik) m = m.border(1.5.dp, OpusRenk.textPrimary, CircleShape)
            Row(
                m.alpha(if (secili != null && !acik) 0.55f else 1f)
                    .selectable(acik, role = Role.Button) { sec(if (acik) null else k.ad) }.padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Box(Modifier.size(8.dp).background(katmanRengi(k), CircleShape))
                Text(k.ad, style = OpusYazi.ipucu, color = OpusRenk.textPrimary, maxLines = 1)
                Text(sureMetni(k.sn.sum()), style = OpusYazi.ipucu.copy(fontFamily = OpusYazi.karoDegeri.fontFamily),
                    color = OpusRenk.textSecondary)
            }
        }
    }
}

private fun koyult(c: Color, k: Float) = Color(c.red * k, c.green * k, c.blue * k, c.alpha)

/**
 * İzometrik maket (prototip "Izometrik Maket" / tasarım 7): her ders kendi şeridinde, arkadan öne; şerit başına
 * dolgu alan + koyu kenar + taban çubuğu. Seçili ders en öne çizilir, diğerleri soluk. Yalnız gösterim.
 */
@Composable
fun MaketGrafigi(veri: AlanVerisi, secili: String?, modifier: Modifier = Modifier) {
    val olcer = rememberTextMeasurer()
    val katmanlar = veri.katmanlar.filter { k -> k.sn.any { it > 0 } }
    val n = katmanlar.size.coerceAtLeast(1)
    val dx = 12.dp
    val dy = 9.dp
    val plotH = 118.dp
    val yukseklik = plotH + dy * (n - 1) + 44.dp
    val ozet = katmanlar.joinToString(", ") { "${it.ad} ${sureMetni(it.sn.sum())}" }
    val etiketStil = TextStyle(fontSize = 11.sp, color = OpusRenk.textSecondary)
    val adStil = TextStyle(fontSize = 12.sp, color = OpusRenk.textPrimary, fontWeight = FontWeight.SemiBold)
    val tabanZemin = OpusRenk.griSerit
    val tabanKenar = OpusRenk.golge
    BoxWithConstraints(modifier.fillMaxWidth()) {
        Canvas(Modifier.fillMaxWidth().height(yukseklik).semantics { contentDescription = "Maket: her ders kendi şeridinde. $ozet" }) {
            val x0 = 6.dp.toPx()
            val adGenislik = 64.dp.toPx()
            val dxp = dx.toPx(); val dyp = dy.toPx()
            val plotW = (size.width - x0 - adGenislik - dxp * (n - 1)).coerceAtLeast(40f)
            val y0 = size.height - 26.dp.toPx()
            val m = veri.toplam.size
            val enBuyuk = katmanlar.maxOfOrNull { k -> k.sn.maxOrNull() ?: 0L }?.coerceAtLeast(1L) ?: 1L
            val olcek = plotH.toPx() / enBuyuk
            fun xs(i: Int) = if (m <= 1) x0 + plotW / 2 else x0 + i * plotW / (m - 1)
            // Taban (masa) paraleli
            val L = n - 1
            val taban = Path().apply {
                moveTo(x0 - 8f, y0 + 6f); lineTo(x0 + plotW + 8f, y0 + 6f)
                lineTo(x0 + plotW + 8f + L * dxp, y0 + 6f - L * dyp); lineTo(x0 - 8f + L * dxp, y0 + 6f - L * dyp); close()
            }
            drawPath(taban, tabanZemin)
            drawPath(taban, tabanKenar, style = Stroke(1f))
            var sira = katmanlar.mapIndexed { k, kat -> k to kat }.reversed()
            if (secili != null) sira = sira.filter { it.second.ad != secili } + sira.filter { it.second.ad == secili }
            sira.forEach { (k, kat) ->
                val renk = katmanRengi(kat)
                val a = if (secili != null && secili != kat.ad) 0.3f else 1f
                translate(k * dxp, -k * dyp) {
                    drawRect(koyult(renk, 0.55f).copy(alpha = a), Offset(x0, y0), Size(plotW, 4.dp.toPx()))
                    val yol = Path().apply {
                        moveTo(x0, y0)
                        if (m <= 1) {
                            val y = y0 - (kat.sn.firstOrNull() ?: 0L) * olcek
                            lineTo(x0, y); lineTo(x0 + plotW, y)
                        } else kat.sn.forEachIndexed { i, v -> lineTo(xs(i), y0 - v * olcek) }
                        lineTo(x0 + plotW, y0); close()
                    }
                    drawPath(yol, renk.copy(alpha = a))
                    drawPath(yol, koyult(renk, 0.65f).copy(alpha = a), style = Stroke(1.5.dp.toPx(), join = StrokeJoin.Round))
                    val ad = olcer.measure(kat.ad, adStil.copy(color = adStil.color.copy(alpha = a)), maxLines = 1,
                        constraints = androidx.compose.ui.unit.Constraints(maxWidth = (adGenislik - 6.dp.toPx()).toInt()))
                    drawText(ad, topLeft = Offset(x0 + plotW + 6.dp.toPx(), y0 - ad.size.height))
                }
            }
            // Gün / saat etiketleri: en çok 7 tane, öndeki şeridin altında.
            val adim = maxOf(1, (m + 6) / 7)
            for (i in 0 until m step adim) {
                val t = olcer.measure(veri.etiketler.getOrElse(i) { "" }, etiketStil)
                val x = (xs(i) - t.size.width / 2f).coerceIn(0f, maxOf(0f, size.width - t.size.width))   // dar alanda çökmez
                drawText(t, topLeft = Offset(x, y0 + 8.dp.toPx()))
            }
        }
    }
}
