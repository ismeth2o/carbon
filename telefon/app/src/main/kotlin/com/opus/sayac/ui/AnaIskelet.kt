package com.opus.sayac.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.ana.AnaSayfa
import com.opus.sayac.ui.ana.DurtuKatmani
import com.opus.sayac.ui.ayarlar.AyarlarSayfasi
import com.opus.sayac.ui.engel.EngelSayfasi
import com.opus.sayac.ui.esle.EslestirmeSayfasi
import com.opus.sayac.ui.istatistik.IstatistikSayfasi
import com.opus.sayac.ui.program.ProgramSayfasi
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi

/** Alt sekmeler (sozlesme-final.md: herkes aynı çizer). */
enum class Sekme(val ad: String) { ANA("Ana sayfa"), PROGRAM("Program"), ISTATISTIK("İstatistik"), ENGEL("Engel"), AYARLAR("Ayarlar") }

private fun Sekme.simge(): ImageVector = when (this) {
    Sekme.ANA -> Simge.ev
    Sekme.PROGRAM -> Simge.takvim
    Sekme.ISTATISTIK -> Simge.grafik
    Sekme.ENGEL -> Simge.kalkan24
    Sekme.AYARLAR -> Simge.ayar
}

/**
 * Uygulama kabuğu: zemin + sekme içeriği + sekme çubuğu; eşleştirme tam ekran (sekme çubuğu gizli).
 * Açılışta önbellekteki engel listesi süzgece verilir.
 */
@Composable
fun AnaIskelet(k: UiKapsami) {
    var secili by rememberSaveable { mutableStateOf(Sekme.ANA) }
    var eslestirme by rememberSaveable { mutableStateOf(false) }
    val snack = remember { SnackbarHostState() }

    LaunchedEffect(Unit) { k.esitleyici.listeyiUygula() }
    // Planlı saat bildirimine dokunulunca Ana sayfa açılır (ilk değer 0: açılışta sekmeye dokunulmaz).
    val anaIstegi by k.anaSekmeIstegi.collectAsState()
    LaunchedEffect(anaIstegi) { if (anaIstegi > 0) { secili = Sekme.ANA; if (eslestirme) k.esle.vazgec(); eslestirme = false } }   // yarım eşleşme açık kalmaz
    // Eşitleme zamanlaması UiKapsami'daki düzenli döngüde (tercih / eşleşme değişince hemen de çalışır).

    Box(Modifier.fillMaxSize().background(OpusRenk.bgWindow)) {
        if (eslestirme) {
            Box(Modifier.fillMaxSize().statusBarsPadding()) {
                EslestirmeSayfasi(k) { eslestirme = false }
            }
        } else {
            Column(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f).fillMaxWidth().statusBarsPadding().padding(horizontal = 16.dp)) {
                    when (secili) {
                        Sekme.ANA -> AnaSayfa(k, snack, istatistigeGit = { secili = Sekme.ISTATISTIK }, engeleGit = { secili = Sekme.ENGEL })
                        Sekme.PROGRAM -> ProgramSayfasi(k, snack, ayarlaraGit = { secili = Sekme.AYARLAR },
                            eslestirmeyiAc = { k.esle.sifirla(); eslestirme = true })
                        Sekme.ISTATISTIK -> IstatistikSayfasi(k, ayarlaraGit = { secili = Sekme.AYARLAR },
                            eslestirmeyiAc = { k.esle.sifirla(); eslestirme = true })
                        Sekme.ENGEL -> EngelSayfasi(k, snack) { secili = Sekme.AYARLAR }
                        Sekme.AYARLAR -> AyarlarSayfasi(k, eslestirmeyiAc = { k.esle.sifirla(); eslestirme = true },
                            engeleGit = { secili = Sekme.ENGEL })
                    }
                }
                SekmeCubugu(secili) { secili = it }
            }
        }
        // Aşama 3: dürtü kartı (uygulama içi engel yakalayınca, süreç içi sinyalle; ui/ana/DurtuKarti.kt).
        DurtuKatmani(k, snack)
        SnackbarHost(snack, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = 88.dp, start = 16.dp, end = 16.dp)) {
            Snackbar(it, containerColor = OpusRenk.textPrimary, contentColor = OpusRenk.bgSidebar,
                actionColor = if (OpusRenk.aktif.koyu) OpusRenk.accentBtn else OpusRenk.fosfor, shape = OpusSekil.tus)
        }
    }
}

/** Sekme çubuğu: 80 yükseklik, simge 24 + hap 64×32, ad 12/500; kâğıt zemin, üstte ince çizgi; seçili hap açık yeşil + mürekkep kenar. */
@Composable
private fun SekmeCubugu(secili: Sekme, sec: (Sekme) -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(OpusRenk.bgSidebar).drawBehind {
            drawLine(OpusRenk.border, Offset(0f, 0f), Offset(size.width, 0f), 1.dp.toPx())
        }.navigationBarsPadding().height(80.dp)
            .padding(top = 8.dp),
        horizontalArrangement = Arrangement.SpaceEvenly,
    ) {
        Sekme.entries.forEach { s ->
            val acik = s == secili
            val renk = if (acik) OpusRenk.textPrimary else OpusRenk.textSecondary
            Column(
                Modifier.weight(1f).selectable(acik, role = Role.Tab) { sec(s) },
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(
                    Modifier.width(64.dp).height(32.dp).background(if (acik) OpusRenk.izYesil else OpusRenk.bgSidebar, CircleShape)
                        .then(if (acik) Modifier.border(1.5.dp, OpusRenk.textPrimary, CircleShape) else Modifier),
                    contentAlignment = Alignment.Center,
                ) { Icon(s.simge(), null, Modifier.size(24.dp), tint = renk) }
                Text(s.ad, style = OpusYazi.sekme, color = renk, modifier = Modifier.padding(top = 4.dp))
            }
        }
    }
}
