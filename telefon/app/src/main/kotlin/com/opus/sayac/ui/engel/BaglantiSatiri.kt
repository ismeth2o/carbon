package com.opus.sayac.ui.engel

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.Nokta
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.BaglantiDurumu

/**
 * A6: PC'de ders sürerken bilgisayar bağlantısı ve ders engelinin ne zamana dek süreceği (metin BaglantiMetni.kt).
 * PC ders engeli yoksa hiçbir şey çizmez. Engel kartında ve Ana sayfada çağrılır.
 */
@Composable
fun BaglantiEngeliSatiri(k: UiKapsami, modifier: Modifier = Modifier) {
    val b by k.bag.engel.baglantiEngeli.collectAsState()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val zaman by simdiAkisi()
    val s = baglantiSatiri(b, baglanti is BaglantiDurumu.Ulasilamiyor, zaman) ?: return
    if (s.kopuk) {
        Row(
            modifier.fillMaxWidth().heightIn(min = 48.dp).background(OpusRenk.izAmber, RoundedCornerShape(12.dp))
                .padding(horizontal = 12.dp, vertical = 10.dp).semantics(mergeDescendants = true) {},
            verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Icon(Simge.uyari, null, Modifier.padding(top = 2.dp).size(16.dp), tint = OpusRenk.yaziAmber)
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(s.baslik, style = OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight), color = OpusRenk.yaziAmber)
                s.alt?.let { Text(it, style = OpusYazi.tarih, color = OpusRenk.textSecondary) }
            }
        }
    } else {
        Row(
            modifier.fillMaxWidth().heightIn(min = 24.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Nokta(OpusRenk.durumCalisma)
            Text(s.baslik, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
    }
}
