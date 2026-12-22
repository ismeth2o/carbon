package com.opus.sayac.ui.ana

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.istatistik.renkCoz
import com.opus.sayac.ui.kagitKart
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.Ders

/** "Bugünün akışı": dolu alan çalışılan ders, kesikli çerçeve planlı saat, alttaki ince şerit saatli engel. */
@Composable
internal fun AkisKarti(
    s: AkisSeridi, toplamSn: Long, simdiMetni: String, dersler: List<Ders>,
    engelPencereleri: List<SeritPenceresi> = emptyList(),
) {
    fun renk(id: Long?) = dersler.firstOrNull { it.id == id }?.let { renkCoz(it.renk) } ?: OpusRenk.durumCalisma
    Column(Modifier.fillMaxWidth().kagitKart().padding(horizontal = 16.dp, vertical = 14.dp)) {
        Row(verticalAlignment = Alignment.Bottom) {
            Text("Bugünün akışı", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary, modifier = Modifier.weight(1f))
            Text("şimdi $simdiMetni · ${sureMetni(toplamSn)}", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        BoxWithConstraints(
            Modifier.padding(top = 10.dp).fillMaxWidth().height(20.dp).clip(RoundedCornerShape(6.dp)).background(OpusRenk.bgWindow)
                .semantics { contentDescription = "Bugünün çalışma şeridi" },
        ) {
            val w = maxWidth
            s.calisma.forEachIndexed { i, r ->
                Box(Modifier.offset(x = w * r.start).width(maxOf(2.dp, w * (r.endInclusive - r.start))).fillMaxHeight()
                    .background(renk(s.calismaDers.getOrNull(i)), RoundedCornerShape(3.dp)))
            }
            s.mola.forEach { r ->
                Box(Modifier.offset(x = w * r.start).width(w * (r.endInclusive - r.start)).fillMaxHeight()
                    .background(OpusRenk.durumMola, RoundedCornerShape(4.dp)))
            }
            // Plan çalışmanın üstünde yalnız çerçevedir: planlı saatte çalışıldıysa ikisi birlikte görünür.
            s.plan.forEach { p ->
                Box(Modifier.offset(x = w * p.yer.start).width(maxOf(4.dp, w * (p.yer.endInclusive - p.yer.start))).fillMaxHeight()
                    .kesikliCerceve(OpusRenk.textPrimary))
            }
            Box(Modifier.offset(x = w * s.simdi - 1.dp).width(2.dp).fillMaxHeight().background(OpusRenk.textPrimary))
        }
        if (engelPencereleri.isNotEmpty()) EngelSeridi(engelPencereleri)
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            s.etiketler.forEach { Text(it, style = OpusYazi.saatEtiketi, color = OpusRenk.textSecondary) }
        }
        Aciklama(dersler.filter { d -> d.id in s.calismaDers }, ::renk, planVar = s.plan.isNotEmpty())
    }
}

@Composable
private fun EngelSeridi(pencereler: List<SeritPenceresi>) {
    BoxWithConstraints(Modifier.padding(top = 6.dp).fillMaxWidth().height(9.dp)
        .semantics { contentDescription = "Engel saatleri şeridi" }) {
        val w = maxWidth
        pencereler.forEach { p ->
            Box(Modifier.offset(x = w * p.yer.start).width(w * (p.yer.endInclusive - p.yer.start).coerceAtLeast(0.005f)).fillMaxHeight()
                .background(if (p.kalkti) OpusRenk.griSerit else OpusRenk.isiRampasi[1], RoundedCornerShape(3.dp))
                .border(1.dp, if (p.kalkti) OpusRenk.textSecondary else OpusRenk.accentBtn, RoundedCornerShape(3.dp)))
        }
    }
    Text(engelSeridiMetni(pencereler), style = OpusYazi.saatEtiketi, color = OpusRenk.textSecondary,
        modifier = Modifier.padding(top = 2.dp))
}

/** Şeritte görünen derslerin adları ve kesikli çerçevenin anlamı; ikisi de yoksa satır yok. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Aciklama(dersler: List<Ders>, renk: (Long?) -> Color, planVar: Boolean) {
    if (dersler.isEmpty() && !planVar) return
    FlowRow(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        dersler.forEach { d ->
            Oge(d.ad) { Box(Modifier.size(8.dp).background(renk(d.id), CircleShape)) }
        }
        if (planVar) Oge("Planlı") { Box(Modifier.size(14.dp, 9.dp).kesikliCerceve(OpusRenk.textPrimary)) }
    }
}

@Composable
private fun Oge(ad: String, isaret: @Composable () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        isaret()
        Text(ad, style = OpusYazi.saatEtiketi, color = OpusRenk.textSecondary, maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.widthIn(max = 140.dp))
    }
}

private fun Modifier.kesikliCerceve(renk: Color): Modifier = drawBehind {
    val k = 1.5.dp.toPx()
    drawRoundRect(renk, Offset(k / 2, k / 2), Size(size.width - k, size.height - k), CornerRadius(3.dp.toPx()),
        style = Stroke(k, pathEffect = PathEffect.dashPathEffect(floatArrayOf(3.dp.toPx(), 2.dp.toPx()))))
}
