package com.opus.sayac.ui.ana

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.opus.sayac.OpusUygulama
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.kagitKart
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.PcSeri
import java.time.LocalDate

/**
 * Seri ve direnç kartı (prototip "Seri n gün" + yıldızlar). Seri PC'den gelir (`/v2/durum` seri, salt gösterim);
 * direnç: bugün dürtü kartından derse dönülen her dürtü bir yıldız. İkisi de yoksa çizilmez (kötü günde suçlayan bir
 * "0" görünmesin).
 */
@Composable
fun DirencKarti(bugun: LocalDate, seri: PcSeri? = null) {
    val ctx = baglam()
    val gunluk = remember { runCatching { (ctx.applicationContext as? OpusUygulama)?.durtuler }.getOrNull() }
    if (gunluk != null) DirencKartiIc(gunluk, bugun, seri) else if (seri != null && seri.gun > 0) SeriKarti(seri, 0)
}

@Composable
private fun DirencKartiIc(gunluk: DurtuGunlugu, bugun: LocalDate, seri: PcSeri?) {
    val surum by gunluk.surum.collectAsState()
    val n = remember(surum, bugun) {
        DurtuKartKurali.bugunDerseDonen(runCatching { gunluk.gunun(bugun) }.getOrDefault(emptyList()))
    }
    if (n <= 0 && (seri == null || seri.gun <= 0)) return
    SeriKarti(seri, n)
}

@Composable
private fun SeriKarti(seri: PcSeri?, n: Int) {
    val baslik = if (seri != null && seri.gun > 0) "Seri ${seri.gun} gün" else "Direnç"
    val alt = DurtuKartKurali.direncMetni(n) ?: "Dürtüyü derse çevirdiğinde buraya yıldız eklenir."
    Row(
        Modifier.fillMaxWidth().padding(bottom = 8.dp).kagitKart().padding(horizontal = 14.dp, vertical = 12.dp)
            .semantics(mergeDescendants = true) {},
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(baslik, style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
            Text(alt, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        Yildizlar(n)
    }
}

/** n yıldız (en çok 5 çizilir); n = 0 ise kesik çizgili boş yıldız. */
@Composable
private fun Yildizlar(n: Int) {
    val adet = n.coerceIn(0, 5)
    val dolgu = OpusRenk.fosfor
    val kenar = OpusRenk.textSecondary
    Canvas(Modifier.size(width = (maxOf(1, adet) * 20).dp, height = 20.dp)
        .semantics { contentDescription = if (n > 0) "$n yıldız" else "henüz yıldız yok" }) {
        val b = 20.dp.toPx()
        fun yildiz(cx: Float): Path {
            val noktalar = listOf(10f to 2f, 12.4f to 7.6f, 18.5f to 8.1f, 13.9f to 12f, 15.3f to 18f, 10f to 14.8f,
                4.7f to 18f, 6.1f to 12f, 1.5f to 8.1f, 7.6f to 7.6f)
            val o = b / 20f
            return Path().apply {
                noktalar.forEachIndexed { i, (x, y) -> if (i == 0) moveTo(cx + x * o, y * o) else lineTo(cx + x * o, y * o) }
                close()
            }
        }
        if (adet == 0) {
            drawPath(yildiz(0f), kenar, style = Stroke(1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4f, 4f))))
        } else for (i in 0 until adet) {
            val y = yildiz(i * b)
            drawPath(y, dolgu)
            drawPath(y, OpusRenk.textPrimary.copy(alpha = 0.35f), style = Stroke(1f))
        }
    }
}
