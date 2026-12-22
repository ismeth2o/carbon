package com.opus.sayac.ui.istatistik

import com.opus.sayac.ui.kagitKart
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.opus.sayac.OpusUygulama
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import java.time.LocalDate
import java.time.ZoneId

/*
 * Aşama 3 fikir 4 (haftalık ayna), telefon: İstatistik sekmesinde "Dürtü haritası" kartı. Son 7 gün × 24 saat ısı
 * şeridi (satır = gün, en alt bugün; tek tonlu kobalt rampa, 0 boş zemin), altında DurtuAyna.cumle tek cümlesi, küçük
 * lejant ve dokunulan hücrenin bilgisi. Veri `OpusUygulama.durtuler`, `surum` akışıyla yenilenir. Yalnız sayı ve saat;
 * uygulama adı gösterilmez. Hesaplar DurtuHaritasiHesap.kt'de (saf, testli).
 */

private val SATIR = 16.dp
private val SOL = 34.dp
private val ALT_ETIKET = 18.dp
private const val BOS_IPUCU = "Bir hücreye dokun, o saatin sayısını gör."

/** [bugun]: İstatistik sayfasının bugünü (gece yarısı geçince harita kayar). */
@Composable
fun DurtuHaritasiKarti(bugun: LocalDate) {
    val gunluk = (baglam().applicationContext as? OpusUygulama)?.durtuler ?: return
    val surum by gunluk.surum.collectAsState()
    val veri = remember(surum, bugun) { durtuHaritaVerisi(gunluk.hepsi(), bugun, ZoneId.systemDefault()) }
    var secili by remember(bugun) { mutableStateOf<Pair<Int, Int>?>(null) }

    Column(
        Modifier.fillMaxWidth().kagitKart().padding(16.dp)
            .semantics(mergeDescendants = true) { contentDescription = veri.aciklama },
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text("Dürtü haritası", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
            Text("Son 7 gün · en alt satır bugün", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        Text(veri.cumle, style = OpusYazi.etiket, color = OpusRenk.textPrimary)
        if (veri.bos) {
            Text(
                "Engel bir Shorts ya da Reels açılışını yakaladığında hangi saatte olduğu burada görünür.",
                style = OpusYazi.tarih, color = OpusRenk.textSecondary,
            )
        } else {
            IsiSeridi(veri, secili) { h -> secili = if (secili == h) null else h }
            IsiLejanti()
            val bilgi = secili?.let { (g, s) -> isiHucreMetni(veri.gunler[g], s, veri.sayi(g, s)) }
            Text(
                bilgi ?: BOS_IPUCU,
                style = OpusYazi.tarih, color = if (bilgi != null) OpusRenk.textPrimary else OpusRenk.textSecondary,
                modifier = Modifier.heightIn(min = 20.dp),
            )
        }
    }
}

@Composable
private fun IsiSeridi(veri: DurtuHaritaVerisi, secili: Pair<Int, Int>?, dokun: (Pair<Int, Int>) -> Unit) {
    val olcer = rememberTextMeasurer()
    Canvas(
        Modifier.fillMaxWidth().height(SATIR * 7 + ALT_ETIKET)
            .pointerInput(veri) {
                detectTapGestures { p ->
                    IsiIzgarasi(SOL.toPx(), size.width.toFloat(), SATIR.toPx()).hucre(p.x, p.y)?.let(dokun)
                }
            },
    ) {
        val iz = IsiIzgarasi(SOL.toPx(), size.width, SATIR.toPx())
        val bosluk = 1.5.dp.toPx()
        val kose = CornerRadius(2.dp.toPx())
        val etiketStil = TextStyle(fontSize = 11.sp, color = OpusRenk.textSecondary, fontFeatureSettings = "tnum")
        val bugunStil = etiketStil.copy(color = OpusRenk.textPrimary)
        for (g in 0 until 7) {
            val y = g * iz.satirPx
            val m = olcer.measure(isiGunKisa(veri.gunler[g]), if (g == 6) bugunStil else etiketStil)
            drawText(m, topLeft = Offset(0f, y + (iz.satirPx - bosluk - m.size.height) / 2f))
            for (s in 0 until 24) {
                drawRoundRect(
                    OpusRenk.isiRampasi[isiDuzeyi(veri.sayi(g, s))],
                    Offset(iz.solPx + s * iz.hucreGen, y), Size(iz.hucreGen - bosluk, iz.satirPx - bosluk), kose,
                )
            }
        }
        secili?.let { (g, s) ->
            drawRoundRect(
                OpusRenk.textPrimary, Offset(iz.solPx + s * iz.hucreGen, g * iz.satirPx),
                Size(iz.hucreGen - bosluk, iz.satirPx - bosluk), kose, style = Stroke(2.dp.toPx()),
            )
        }
        for (s in listOf(0, 6, 12, 18, 23)) {
            val m = olcer.measure(s.toString().padStart(2, '0'), etiketStil)
            val x = (iz.solPx + s * iz.hucreGen + iz.hucreGen / 2f - m.size.width / 2f).coerceIn(0f, maxOf(0f, size.width - m.size.width))
            drawText(m, topLeft = Offset(x, 7 * iz.satirPx + 3.dp.toPx()))
        }
    }
}

/** "az ▢▢▢▢▢ çok · yalnız sayı ve saat" (renk tek başına anlam taşımaz: dokununca sayı yazılı görünür). */
@Composable
private fun IsiLejanti() {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("az", style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
        OpusRenk.isiRampasi.forEach { renk ->
            Box(Modifier.size(width = 14.dp, height = 12.dp).background(renk, RoundedCornerShape(2.dp)))
        }
        Text("çok", style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
        Text("· yalnız sayı ve saat", style = OpusYazi.ipucu, color = OpusRenk.textMuted,
            modifier = Modifier.padding(start = 4.dp), maxLines = 1)
    }
}
