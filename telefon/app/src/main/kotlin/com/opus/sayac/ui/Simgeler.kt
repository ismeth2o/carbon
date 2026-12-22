package com.opus.sayac.ui

import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.tema.OpusRenk

/*
 * Simgeler: onaylı tasarımın (final-T1.html / final-T2.html) SVG yolları aynen. Simge kütüphanesi yok.
 * Renk `Icon(tint = …)` ile verilir; buradaki boya yalnız yer tutucudur.
 */

private class Parca(val d: String, val cizgi: Float = 0f, val dolgu: Boolean = false)

private fun simge(ad: String, kutu: Float, vararg parcalar: Parca): ImageVector {
    val b = ImageVector.Builder(ad, kutu.dp, kutu.dp, kutu, kutu)
    val boya = SolidColor(OpusRenk.textPrimary)
    parcalar.forEach { p ->
        b.addPath(
            pathData = addPathNodes(p.d),
            fill = if (p.dolgu) boya else null,
            stroke = if (p.cizgi > 0f) boya else null,
            strokeLineWidth = p.cizgi,
            strokeLineCap = StrokeCap.Round,
            strokeLineJoin = StrokeJoin.Round,
        )
    }
    return b.build()
}

private fun c(d: String, w: Float) = Parca(d, cizgi = w)
private fun f(d: String) = Parca(d, dolgu = true)

/** SVG <circle> karşılığı yol. */
private fun daire(cx: Float, cy: Float, r: Float) =
    "M${cx - r},$cy a$r,$r 0 1,0 ${2 * r},0 a$r,$r 0 1,0 ${-2 * r},0z"

/** SVG <rect rx> karşılığı yol. */
private fun kutu(x: Float, y: Float, w: Float, h: Float, r: Float) =
    "M${x + r},$y h${w - 2 * r} a$r,$r 0 0 1 $r,$r v${h - 2 * r} a$r,$r 0 0 1 ${-r},$r h${-(w - 2 * r)} " +
        "a$r,$r 0 0 1 ${-r},${-r} v${-(h - 2 * r)} a$r,$r 0 0 1 $r,${-r}z"

object Simge {
    // Sekmeler (T1, 24 kutu)
    val ev = simge("ev", 24f, c("M4 10.5 12 4l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5.5h-5V20H5a1 1 0 0 1-1-1z", 1.7f))
    val grafik = simge("grafik", 24f, c("M5 20V12M10 20V6M15 20v-9M20 20V9", 1.7f))
    val kalkan24 = simge("kalkan", 24f, c("M12 3 19 5.6v5.6c0 4.4-3 7.8-7 9.3-4-1.5-7-4.9-7-9.3V5.6z", 1.7f))
    val takvim = simge("takvim", 24f, c(kutu(4f, 5.5f, 16f, 14.5f, 2.5f), 1.7f), c("M4 10h16M8.5 3.5v4M15.5 3.5v4", 1.7f))
    val ayar = simge("ayar", 24f, c("M4 7h10M18 7h2M4 17h4M12 17h8", 1.7f), c(daire(16f, 7f, 2f), 1.7f), c(daire(10f, 17f, 2f), 1.7f))

    // 16 kutu
    val kalkanTik = simge("kalkanTik", 16f, c("M8 1.8 13 3.6v4c0 3.1-2.1 5.5-5 6.6-2.9-1.1-5-3.5-5-6.6v-4z", 1.5f),
        c("M5.8 7.9 7.4 9.5l2.9-3", 1.5f))
    val kalkan = simge("kalkan16", 16f, c("M8 1.8 13 3.6v4c0 3.1-2.1 5.5-5 6.6-2.9-1.1-5-3.5-5-6.6v-4z", 1.4f))
    val hedef = simge("hedef", 16f, c(daire(8f, 8f, 6f), 1.5f), c(daire(8f, 8f, 2.6f), 1.5f))
    val wifi = simge("wifi", 16f, c("M2 6.2a8.5 8.5 0 0 1 12 0M4.2 8.6a5.3 5.3 0 0 1 7.6 0M6.4 11a2.2 2.2 0 0 1 3.2 0", 1.5f),
        f(daire(8f, 13f, .9f)))
    val wifiYok = simge("wifiYok", 16f,
        c("M1.8 6.2a9 9 0 0 1 3.3-2M8 3.4a9 9 0 0 1 6.2 2.8M4 8.6a6 6 0 0 1 2.2-1.4M10 7.3a6 6 0 0 1 2 1.3M6.2 11a3 3 0 0 1 3.6 0", 1.4f),
        c("M2.5 2.5l11 11", 1.4f), f(daire(8f, 13.3f, .9f)))
    val yenile = simge("yenile", 16f, c("M13 8a5 5 0 1 1-1.5-3.6", 1.4f), c("M11.8 1.8v2.8H9", 1.4f))
    val oynat = simge("oynat", 16f, Parca("M5 3.2v9.6L12.6 8z", cizgi = 1.2f, dolgu = true))
    val durakla = simge("durakla", 16f, c("M5.5 3.5v9M10.5 3.5v9", 2f))
    val durdur = simge("durdur", 16f, f(kutu(3.8f, 3.8f, 8.4f, 8.4f, 2f)))
    val fincan = simge("fincan", 16f, c("M2.5 6h8.5v3.5a3.5 3.5 0 0 1-3.5 3.5H6a3.5 3.5 0 0 1-3.5-3.5z", 1.5f),
        c("M11 7h1a1.8 1.8 0 0 1 0 3.6h-1", 1.5f), c("M5.5 2v1.8M8 2v1.8", 1.5f))
    val yukari = simge("yukari", 16f, c("M4 10 8 6l4 4", 1.6f))
    val asagi = simge("asagi", 16f, c("M4 6 8 10l4-4", 1.6f))
    val tik = simge("tik", 16f, c("M3.5 8.5 6.5 11.5 12.5 5", 1.8f))
    val arti = simge("arti", 16f, c("M8 3v10M3 8h10", 1.6f))
    val eksi = simge("eksi", 16f, c("M3 8h10", 1.6f))
    val ileri = simge("ileri", 16f, c("M6 3.5 10.5 8 6 12.5", 1.6f))
    val geri = simge("geri", 16f, c("M10 3.5 5.5 8 10 12.5", 1.6f))
    val pc = simge("pc", 16f, c("M3 10.5V4.2A1.2 1.2 0 0 1 4.2 3h7.6A1.2 1.2 0 0 1 13 4.2v6.3", 1.4f),
        c("M1.5 10.5h13v.6a1.4 1.4 0 0 1-1.4 1.4H2.9a1.4 1.4 0 0 1-1.4-1.4z", 1.4f))
    val tel = simge("tel", 16f, c(kutu(4.5f, 1.8f, 7f, 12.4f, 1.6f), 1.4f), c("M7 4h2", 1.4f))
    val uyari = simge("uyari", 16f, c("M8 2.2 14.2 13H1.8z", 1.4f), c("M8 6.5v3", 1.4f), f(daire(8f, 11.3f, .85f)))
    val vpn = simge("vpn", 16f, c(kutu(3f, 7f, 10f, 7f, 1.5f), 1.4f), c("M5.5 7V5a2.5 2.5 0 0 1 5 0v2", 1.4f))
    val dns = simge("dns", 16f, c(daire(8f, 8f, 6.2f), 1.4f), c("M1.8 8h12.4M8 1.8c-2 2.2-2 10.2 0 12.4M8 1.8c2 2.2 2 10.2 0 12.4", 1.4f))
    val pil = simge("pil", 16f, c(kutu(4f, 2.8f, 8f, 11.4f, 1.5f), 1.4f), c("M6.5 1.5h3", 1.4f), c("M8.6 5.5 6.6 8.6h2.8l-2 3", 1.4f))
    val saat = simge("saat", 16f, c(daire(8f, 8f, 6.2f), 1.4f), c("M8 4.8V8l2.2 1.5", 1.4f))
    val bilgi = simge("bilgi", 16f, c(daire(8f, 8f, 6.2f), 1.4f), c("M8 7.3v3.8", 1.4f), f(daire(8f, 5f, .9f)))
    val klavye = simge("klavye", 16f, c(kutu(1.5f, 4f, 13f, 8.5f, 1.5f), 1.3f), c("M4 6.8h.1M6.6 6.8h.1M9.3 6.8h.1M12 6.8h.1M5 9.8h6", 1.3f))
    val baglanti = simge("baglanti", 16f, c("M6.8 9.2a2.6 2.6 0 0 0 3.7 0l2.2-2.2a2.6 2.6 0 0 0-3.7-3.7l-.9.9", 1.4f),
        c("M9.2 6.8a2.6 2.6 0 0 0-3.7 0L3.3 9a2.6 2.6 0 0 0 3.7 3.7l.9-.9", 1.4f))
}
