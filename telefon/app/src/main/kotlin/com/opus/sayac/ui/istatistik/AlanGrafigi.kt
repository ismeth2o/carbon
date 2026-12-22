package com.opus.sayac.ui.istatistik

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi

/*
 * Alan grafiği (PC İstatistik "Alan" görünümünün aynısı; Bugün saat, diğer dönemler gün/hafta bazında, Compose Canvas; kütüphane yok): günlük süre, derslere göre
 * yığılmış katmanlar, monoton kübik eğri (Fritsch-Carlson), katman α 0.7; yatay ızgara + y etiketleri; hedef çizgisi
 * kesik text_muted (spec-T2). Bir güne dokununca ipucu: gün, toplam, ders kırılımı; yeniden dokununca kapanır.
 */

private val SOL = 44.dp
private val UST = 18.dp
private val SAG = 4.dp
private val ALT = 24.dp

/** "#RRGGBB" ders rengi (kullanıcı verisi); geçersizse null. */
/** Katman rengi her görünümde aynı: dersin rengi; yoksa "Diğer" gri, ders ayrımsız "Toplam" yeşil. */
fun katmanRengi(k: Katman): Color = renkCoz(k.renk) ?: if (k.ad == TOPLAM_KATMANI) OpusRenk.durumCalisma else OpusRenk.textSecondary

fun renkCoz(hex: String?): Color? {
    if (hex == null || !Regex("#[0-9A-Fa-f]{6}").matches(hex)) return null
    return Color(0xFF000000 or hex.substring(1).toLong(16))
}

@Composable
fun AlanGrafigi(veri: AlanVerisi, modifier: Modifier = Modifier) {
    val olcer = rememberTextMeasurer()
    var secili by remember(veri) { mutableStateOf<Int?>(null) }      // başka gün/dönem: ipucu kapanır
    val n = veri.toplam.size
    val hedefSn = veri.hedefSn
    val ozet = if (veri.bos) BOS_METIN else
        veri.toplam.indices.joinToString(", ") { "${veri.basliklar[it]} ${sureMetni(veri.toplam[it])}" }

    Canvas(
        modifier.fillMaxWidth().height(184.dp)
            .semantics { contentDescription = ozet }
            .pointerInput(veri) {
                detectTapGestures { p ->
                    val sol = SOL.toPx()
                    val gen = size.width - sol - SAG.toPx()
                    if (n == 0 || p.x < sol - 8 || veri.bos) return@detectTapGestures
                    val i = ((p.x - sol) / (gen / n)).toInt().coerceIn(0, n - 1)
                    secili = if (secili == i) null else i
                }
            },
    ) {
        if (n == 0) return@Canvas
        val alan = Alan(SOL.toPx(), UST.toPx(), size.width - SAG.toPx(), size.height - ALT.toPx())
        val plan = eksenPlani(veri.toplam.maxOrNull() ?: 0L, hedefSn)
        val etiketStil = TextStyle(fontSize = 12.sp, color = OpusRenk.textSecondary, fontFeatureSettings = "tnum")

        fun x(i: Int) = alan.sol + (alan.sag - alan.sol) / n * (i + 0.5f)
        fun y(sn: Double) = alan.alt - (sn / plan.tavanSn).toFloat().coerceIn(0f, 1.05f) * (alan.alt - alan.ust)

        // Izgara + y etiketleri
        for (k in 0..4) {
            val yy = alan.alt - (alan.alt - alan.ust) * k / 4f
            if (k > 0) drawLine(OpusRenk.border, Offset(alan.sol, yy), Offset(alan.sag, yy), 1.dp.toPx())
            val metin = if (k == 0) "0" else "${sayiYaz(plan.adim * k)} ${plan.birim}"
            val m = olcer.measure(metin, etiketStil)
            drawText(m, topLeft = Offset(alan.sol - 6.dp.toPx() - m.size.width, yy - m.size.height / 2f))
        }
        drawLine(OpusRenk.bgSelected, Offset(alan.sol, alan.alt), Offset(alan.sag, alan.alt), 1.dp.toPx())

        // Yığılmış katmanlar
        if (!veri.bos) {
            val xs = DoubleArray(n) { x(it).toDouble() }
            var altSinir: DoubleArray? = null
            var kum = DoubleArray(n)
            for (k in veri.katmanlar) {
                kum = DoubleArray(n) { kum[it] + k.sn[it] }
                // Tek nokta (ör. tek günlük "Tümü"): alan çizilemez, yuvarlak köşeli sütun.
                if (n == 1) {
                    val gen = 28.dp.toPx()
                    val ust = y(kum[0]); val alt = y(altSinir?.get(0) ?: 0.0)
                    drawRoundRect((renkCoz(k.renk) ?: OpusRenk.textSecondary).copy(alpha = 0.7f), Offset(xs[0].toFloat() - gen / 2, ust),
                        Size(gen, maxOf(0f, alt - ust)), CornerRadius(4.dp.toPx()))
                    altSinir = kum.copyOf()
                    continue
                }
                val (sx, syHam) = hermiteOrnekle(xs, kum, 12)
                var sy = DoubleArray(syHam.size) { maxOf(0.0, syHam[it]) }
                altSinir?.let { a -> sy = DoubleArray(sy.size) { maxOf(sy[it], a[it]) } }   // katmanlar kesişmesin
                val yol = Path()
                yol.moveTo(sx[0].toFloat(), y(sy[0]))
                for (j in 1 until sx.size) yol.lineTo(sx[j].toFloat(), y(sy[j]))
                for (j in sx.indices.reversed()) yol.lineTo(sx[j].toFloat(), y(altSinir?.get(j) ?: 0.0))
                yol.close()
                val tekKatman = veri.yalnizToplam
                drawPath(yol, (if (tekKatman) OpusRenk.durumCalisma else renkCoz(k.renk) ?: OpusRenk.textSecondary).copy(alpha = 0.7f))
                altSinir = sy
            }
        }

        // Hedef
        if (hedefSn > 0 && plan.hedefCizgi) {
            val gy = y(hedefSn.toDouble())
            drawLine(OpusRenk.textMuted, Offset(alan.sol, gy), Offset(alan.sag, gy), 1.5.dp.toPx(),
                pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())))
            val m = olcer.measure("${veri.hedefAdi} ${sureKisa(hedefSn)}", etiketStil)
            val ty = if (gy - m.size.height - 2 > 0) gy - m.size.height - 2 else gy + 2
            drawText(m, topLeft = Offset(alan.sag - m.size.width, ty))
        } else if (hedefSn > 0 && plan.hedefYukarida) {
            val m = olcer.measure("${veri.hedefAdi} ${sureKisa(hedefSn)} ↑", etiketStil)
            drawText(m, topLeft = Offset(alan.sag - m.size.width, 0f))
        }

        // X etiketleri (sığdığı kadar; son nokta her zaman)
        val etiketler = veri.etiketler
        val genis = etiketler.maxOf { olcer.measure(it, etiketStil).size.width } + 10.dp.toPx()
        val adim = etiketAdimi(genis, (alan.sag - alan.sol) / n)
        etiketler.forEachIndexed { i, t ->
            if ((n - 1 - i) % adim != 0) return@forEachIndexed
            val bugun = veri.sonuVurgula && i == n - 1
            val stil = if (bugun) etiketStil.copy(color = OpusRenk.textPrimary, fontWeight = FontWeight.Medium) else etiketStil
            val m = olcer.measure(t, stil)
            drawText(m, topLeft = Offset(x(i) - m.size.width / 2f, alan.alt + 6.dp.toPx()))
        }

        if (veri.bos) {
            val m = olcer.measure(BOS_METIN, OpusYazi.tarih.copy(color = OpusRenk.textSecondary))
            drawText(m, topLeft = Offset((alan.sol + alan.sag - m.size.width) / 2f, (alan.ust + alan.alt - m.size.height) / 2f))
        }

        secili?.takeIf { it < n }?.let { ipucuCiz(olcer, veri, it, alan, ::x, y(veri.toplam[it].toDouble())) }
    }
}

private const val BOS_METIN = "Bu dönemde kayıt yok"

private class Alan(val sol: Float, val ust: Float, val sag: Float, val alt: Float)

private fun DrawScope.ipucuCiz(olcer: TextMeasurer, veri: AlanVerisi, i: Int, alan: Alan, x: (Int) -> Float, noktaY: Float) {
    val cx = x(i)
    drawLine(OpusRenk.textMuted, Offset(cx, alan.ust), Offset(cx, alan.alt), 1.dp.toPx())
    drawCircle(OpusRenk.textPrimary, 3.5.dp.toPx(), Offset(cx, noktaY))

    val ustStil = TextStyle(fontSize = 12.sp, color = OpusRenk.textSecondary)
    val degerStil = TextStyle(fontSize = 13.sp, color = OpusRenk.textPrimary, fontWeight = FontWeight.SemiBold, fontFeatureSettings = "tnum")
    val satirStil = TextStyle(fontSize = 12.sp, color = OpusRenk.textPrimary, fontFeatureSettings = "tnum")
    val ust = olcer.measure(veri.basliklar[i], ustStil)
    val v = veri.toplam[i]
    val deger = olcer.measure(if (v > 0) sureMetni(v) else "Çalışma yok", degerStil)
    val satirlar = veri.katmanlar.filter { it.sn[i] > 0 && !veri.yalnizToplam }.map { it to olcer.measure("${it.ad}  ${sureMetni(it.sn[i])}", satirStil) }

    val ic = 10.dp.toPx()
    val nokta = 14.dp.toPx()
    val w = maxOf(ust.size.width, deger.size.width, satirlar.maxOfOrNull { it.second.size.width + nokta.toInt() } ?: 0) + 2 * ic
    val satirH = 18.dp.toPx()
    val h = ic + ust.size.height + 2.dp.toPx() + deger.size.height + satirlar.size * satirH + ic
    var bx = cx + 10.dp.toPx()
    if (bx + w > size.width) bx = cx - 10.dp.toPx() - w
    bx = bx.coerceAtLeast(0f)
    val by = alan.ust.coerceAtMost(size.height - h).coerceAtLeast(0f)

    drawRoundRect(OpusRenk.bgSelected, Offset(bx, by), Size(w, h), CornerRadius(8.dp.toPx()))
    drawRoundRect(OpusRenk.border, Offset(bx, by), Size(w, h), CornerRadius(8.dp.toPx()), style = Stroke(1.dp.toPx()))
    var yy = by + ic
    drawText(ust, topLeft = Offset(bx + ic, yy)); yy += ust.size.height + 2.dp.toPx()
    drawText(deger, topLeft = Offset(bx + ic, yy)); yy += deger.size.height
    for ((k, m) in satirlar) {
        val orta = yy + satirH / 2
        drawCircle(renkCoz(k.renk) ?: OpusRenk.textSecondary, 3.5.dp.toPx(), Offset(bx + ic + 4.dp.toPx(), orta))
        drawText(m, topLeft = Offset(bx + ic + nokta, orta - m.size.height / 2f))
        yy += satirH
    }
}
