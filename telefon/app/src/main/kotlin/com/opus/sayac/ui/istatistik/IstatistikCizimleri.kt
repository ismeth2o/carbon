package com.opus.sayac.ui.istatistik

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi

/* İstatistik sekmesinin küçük çizimleri (Compose Canvas; kütüphane yok): ders halkası ve saatlik sütunlar. */

/** Halkanın bir dilimi: ekran rengiyle. */
class Dilim(val ad: String, val renk: Color, val sn: Long, val yuzde: Double)

fun halkaDilimleri(dersler: List<DersPayi>): List<Dilim> =
    halkaPaylari(dersler).map { Dilim(it.ad, renkCoz(it.renk) ?: OpusRenk.textSecondary, it.sn, it.yuzde) }

/** Ders halkası (PC Halka): yuvarlak uçlu dilimler, aralarda küçük boşluk, ortada toplam. */
@Composable
fun Halka(dilimler: List<Dilim>, orta: String, modifier: Modifier = Modifier) {
    val ozet = dilimler.joinToString(", ") { "${it.ad} ${yuzdeMetni(it.yuzde)}" }
    Box(modifier.size(116.dp).semantics { contentDescription = "Derslere göre dağılım: $ozet" }, contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(116.dp)) {
            val kalinlik = 14.dp.toPx()
            val yari = kalinlik / 2
            val kutu = Size(size.width - kalinlik, size.height - kalinlik)
            drawArc(OpusRenk.fill, 0f, 360f, false, Offset(yari, yari), kutu, style = Stroke(kalinlik))
            val toplam = dilimler.sumOf { it.sn }.toFloat()
            if (toplam <= 0f) return@Canvas
            val bosluk = if (dilimler.size > 1) 6f else 0f
            var aci = -90f
            for (d in dilimler) {
                val tam = d.sn / toplam * 360f
                val cizilen = (tam - bosluk).coerceAtLeast(0.5f)
                drawArc(d.renk, aci + bosluk / 2, cizilen, false, Offset(yari, yari), kutu,
                    style = Stroke(kalinlik, cap = if (dilimler.size > 1 && tam > 14f) StrokeCap.Round else StrokeCap.Butt))
                aci += tam
            }
        }
        Text(orta, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
    }
}

/** 24 saatlik sütun grafiği; [tepe] vurgulu. Etiketler 00 · 06 · 12 · 18. */
@Composable
fun SaatlikCubuklar(saatSn: List<Long>, tepe: Int?, modifier: Modifier = Modifier) {
    val olcer = rememberTextMeasurer()
    val enCok = (saatSn.maxOrNull() ?: 0L).coerceAtLeast(1L)
    val ozet = saatSn.indices.filter { saatSn[it] > 0 }.joinToString(", ") { "${it}:00 ${sureMetni(saatSn[it])}" }
    Canvas(modifier.fillMaxWidth().height(112.dp).semantics { contentDescription = "Saatlik dağılım: $ozet" }) {
        val etiketStil = TextStyle(fontSize = 11.sp, color = OpusRenk.textSecondary, fontFeatureSettings = "tnum")
        val altBosluk = 18.dp.toPx()
        val yukseklik = size.height - altBosluk
        val slot = size.width / 24f
        val gen = (slot * 0.62f).coerceAtLeast(2f)
        for (i in 0 until 24) {
            val x = i * slot + (slot - gen) / 2
            drawRoundRect(OpusRenk.fill, Offset(x, 0f), Size(gen, yukseklik), CornerRadius(gen / 2))
            val h = saatSn[i] / enCok.toFloat() * yukseklik
            if (h > 0f) {
                val renk = if (i == tepe) OpusRenk.durumCalisma else OpusRenk.durumCalisma.copy(alpha = 0.55f)
                val hh = h.coerceAtLeast(gen)
                drawRoundRect(renk, Offset(x, yukseklik - hh), Size(gen, hh), CornerRadius(gen / 2))
            }
        }
        for (s in listOf(0, 6, 12, 18)) {
            val m = olcer.measure(s.toString().padStart(2, '0'), etiketStil)
            drawText(m, topLeft = Offset(s * slot + slot / 2 - m.size.width / 2f, yukseklik + 4.dp.toPx()))
        }
    }
}
