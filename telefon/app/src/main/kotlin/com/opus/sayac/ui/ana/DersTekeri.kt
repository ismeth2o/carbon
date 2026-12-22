package com.opus.sayac.ui.ana

import android.view.HapticFeedbackConstants
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.lerp
import androidx.compose.ui.text.style.TextAlign
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.Ders
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.math.roundToInt

/** Satır adımı: komşu 36 ile seçili 48 satırın ortası arası mesafe. */
private val ADIM = 42.dp

/**
 * Dikey ders tekeri (spec-T1 §8): 3 satır görünür, adlar parmağı 1:1 izler, bırakınca hıza göre fırlatıp
 * en yakın satıra 200 ms ease-out oturur; satır geçişinde CLOCK_TICK, oturunca CONFIRM. Döngüsel değil.
 * Sürüklemesiz dokunma [dokun] (alt sayfa) çağırır.
 */
@Composable
fun DersTekeri(dersler: List<Ders>, secili: Ders?, sec: (Ders) -> Unit, dokun: () -> Unit) {
    val view = LocalView.current
    val yogunluk = LocalDensity.current
    val adimPx = with(yogunluk) { ADIM.toPx() }
    val seciliIndeks = dersler.indexOfFirst { it.id == secili?.id }.coerceAtLeast(0)
    val konum = remember { Animatable(seciliIndeks.toFloat()) }
    var surukleniyor by remember { mutableStateOf(false) }
    val kapsam = rememberCoroutineScope()
    val guncelDersler by rememberUpdatedState(dersler)
    val guncelSec by rememberUpdatedState(sec)
    val guncelDokun by rememberUpdatedState(dokun)

    LaunchedEffect(seciliIndeks, dersler.size) {
        if (!surukleniyor && !konum.isRunning) konum.snapTo(seciliIndeks.toFloat())
    }
    val zeminAlfa by animateFloatAsState(if (surukleniyor || konum.isRunning) 0f else 1f, tween(150), label = "zemin")

    fun otur(hedef: Int) {
        kapsam.launch {
            konum.animateTo(hedef.toFloat(), tween(200, easing = FastOutSlowInEasing))
            view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
            guncelDersler.getOrNull(hedef)?.let(guncelSec)
        }
    }

    val sonIndeks = (dersler.size - 1).coerceAtLeast(0)
    val ad = secili?.ad ?: "yok"
    Box(
        Modifier.width(200.dp).height(120.dp)
            .semantics {
                contentDescription = "Ders: $ad, ayarlanabilir"
                onClick("Ders listesini aç") { dokun(); true }
                customActions = listOf(
                    CustomAccessibilityAction("Sonraki ders") {
                        dersler.getOrNull(seciliIndeks + 1)?.let(sec); true
                    },
                    CustomAccessibilityAction("Önceki ders") {
                        dersler.getOrNull(seciliIndeks - 1)?.let(sec); true
                    },
                )
            }
            .pointerInput(Unit) { detectTapGestures { guncelDokun() } }
            .pointerInput(adimPx) {
                val izci = VelocityTracker()
                var sonTik = konum.value.roundToInt()
                detectVerticalDragGestures(
                    onDragStart = { surukleniyor = true; izci.resetTracking(); sonTik = konum.value.roundToInt() },
                    onDragEnd = {
                        surukleniyor = false
                        val hiz = izci.calculateVelocity().y / adimPx            // satır/sn
                        val n = (guncelDersler.size - 1).coerceAtLeast(0)
                        otur((konum.value - hiz * 0.15f).roundToInt().coerceIn(0, n))
                    },
                    onDragCancel = {
                        surukleniyor = false
                        otur(konum.value.roundToInt().coerceIn(0, (guncelDersler.size - 1).coerceAtLeast(0)))
                    },
                ) { degisim, miktar ->
                    degisim.consume()
                    izci.addPosition(degisim.uptimeMillis, degisim.position)
                    val n = (guncelDersler.size - 1).coerceAtLeast(0)
                    // Uçlarda yaylanma: sınır dışına en çok yarım satır, direnerek.
                    val ham = konum.value - miktar / adimPx
                    val sinirli = when {
                        ham < 0f -> ham * 0.35f
                        ham > n -> n + (ham - n) * 0.35f
                        else -> ham
                    }.coerceIn(-0.5f, n + 0.5f)
                    kapsam.launch { konum.snapTo(sinirli) }
                    val r = sinirli.roundToInt().coerceIn(0, n)
                    if (r != sonTik) {
                        sonTik = r
                        view.performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK)
                    }
                }
            }
            .clipToBounds()
            .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
            .drawWithContent {
                drawContent()
                drawRect(
                    Brush.verticalGradient(0f to Color.Transparent, 0.22f to Color.Black, 0.78f to Color.Black, 1f to Color.Transparent),
                    blendMode = BlendMode.DstIn,
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        // Seçili satır zemini 176×48 tam yuvarlak; sürüklerken söner.
        Box(Modifier.size(176.dp, 48.dp).alpha(zeminAlfa).background(OpusRenk.fill, CircleShape))
        if (dersler.isEmpty()) {
            Text("Ders yok", style = OpusYazi.tekerKomsu, color = OpusRenk.textSecondary)
            return@Box
        }
        val k = konum.value
        val ilk = (k - 2).toInt().coerceAtLeast(0)
        val son = (k + 2).toInt().coerceAtMost(dersler.size - 1)
        for (i in ilk..son) {
            val uzaklik = abs(i - k).coerceAtMost(1f)
            val yakinlik = 1f - uzaklik
            val stil = OpusYazi.tekerKomsu.copy(
                fontSize = lerp(OpusYazi.tekerKomsu.fontSize, OpusYazi.tekerSecili.fontSize, yakinlik),
                fontWeight = if (yakinlik > 0.5f) OpusYazi.tekerSecili.fontWeight else OpusYazi.tekerKomsu.fontWeight,
            )
            Text(
                dersler[i].ad, style = stil, maxLines = 1, overflow = TextOverflow.Ellipsis,
                color = lerp(OpusRenk.textSecondary, OpusRenk.textPrimary, yakinlik),
                modifier = Modifier.width(168.dp).offset(y = ADIM * (i - k)),
                textAlign = TextAlign.Center,
            )
        }
    }
}

/** Halkanın içindeki seçici bloğu: "Ders seç" · ok · teker · ok · bilgi satırı. */
@Composable
fun DersSecici(dersler: List<Ders>, secili: Ders?, bilgi: String, sec: (Ders) -> Unit, dokun: () -> Unit) {
    Column(Modifier.width(200.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text("Ders seç", style = OpusYazi.ipucu, color = OpusRenk.textSecondary, modifier = Modifier.height(18.dp))
        Icon(Simge.yukari, null, Modifier.size(16.dp), tint = OpusRenk.textMuted)
        DersTekeri(dersler, secili, sec, dokun)
        Icon(Simge.asagi, null, Modifier.size(16.dp), tint = OpusRenk.textMuted)
        Text(bilgi, style = OpusYazi.ipucu, color = OpusRenk.textSecondary, maxLines = 1)
    }
}
