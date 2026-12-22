package com.opus.sayac.ui.ana

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.sertGolge
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi

/** Hiç ders yokken halkanın ortası: boş teker yerine ne yapılacağı. */
@Composable
internal fun IlkDers() {
    Column(Modifier.width(180.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("İlk dersini ekle", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary, textAlign = TextAlign.Center)
        Text("Adını yaz, sonra başla", style = OpusYazi.tarih, color = OpusRenk.textSecondary, textAlign = TextAlign.Center)
    }
}

/** Basılamayan Başlat'ın yerine; Başlat ile aynı görünüm (52 × ≥168, kobalt). */
@Composable
internal fun DersEkleTusu(tikla: () -> Unit) {
    Row(
        Modifier.height(52.dp).sertGolge(OpusSekil.tus, OpusRenk.kobaltGolge).clip(OpusSekil.tus).background(OpusRenk.accentBtn)
            .clickable(role = Role.Button, onClick = tikla).widthIn(min = 168.dp).padding(start = 14.dp, end = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
    ) {
        Icon(Simge.arti, null, Modifier.size(16.dp), tint = OpusRenk.kagitYazi)
        Text("Ders ekle", style = OpusYazi.basla, color = OpusRenk.kagitYazi)
    }
}
