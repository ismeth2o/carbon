package com.opus.sayac.ui.ayarlar

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.UstCubuk
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi

/*
 * Ayarlar'ın alt bölümü: Uygulama rehberi, Açık kaynak lisansları, Sürümü güncelle. Metinler sabit (ağ yok, veri yok). Metinlerin kendisi RehberMetni.kt'de.
 */


@Composable
private fun TamEkran(baslik: String, kapat: () -> Unit, icerik: @Composable () -> Unit) {
    Dialog(onDismissRequest = kapat, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Column(Modifier.fillMaxSize().background(OpusRenk.bgSidebar).padding(horizontal = 16.dp)) {
            UstCubuk(baslik) {
                TextButton(kapat) { Text("Kapat", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            }
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) { icerik() }
        }
    }
}

@Composable
fun RehberSayfasi(kapat: () -> Unit) = TamEkran("Uygulama rehberi", kapat) {
    REHBER.forEach { b ->
        ListeGrubu {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(b.baslik, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
                b.satirlar.forEach { Text(it, style = OpusYazi.govde, color = OpusRenk.textSecondary) }
            }
        }
    }
}

@Composable
fun LisanslarSayfasi(kapat: () -> Unit) = TamEkran("Açık kaynak lisansları", kapat) {
    Text(PROJE_LISANSI, style = OpusYazi.govde, color = OpusRenk.textPrimary)
    Text("Bu uygulama aşağıdaki açık kaynak bileşenleri kullanır. Simgeler uygulamanın kendi tasarımıdır; yazı tipi " +
        "telefonun kendi yazı tipidir.", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
    ListeGrubu {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            LISANSLAR.forEach { l ->
                Column {
                    Text(l.ad, style = OpusYazi.govde, color = OpusRenk.textPrimary)
                    Text("${l.surum} · ${l.lisans}", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                }
            }
        }
    }
    Text(APACHE_OZETI, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
}

@Composable
fun GuncellemeSayfasi(surum: String, ac: () -> Unit, kapat: () -> Unit) = TamEkran("Sürümü güncelle", kapat) {
    Text("Şu anki sürüm: $surum", style = OpusYazi.govde, color = OpusRenk.textPrimary)
    ListeGrubu {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(
                "1. Aşağıdaki düğme en yeni sürümün sayfasını tarayıcıda açar. Sayfa açılmazsa tarayıcıda GitHub'a giriş yap.",
                "2. opus-sayac.apk dosyasını indir ve aç.",
                "3. Android ilk seferde tarayıcının uygulama kurmasına izin isteyebilir. İzin verip Güncelle'ye dokun.",
                "4. Kurulum bitince bu izni kapatabilirsin: Ayarlar › Uygulamalar › tarayıcın › Bilinmeyen uygulamaları yükle.",
                "Android güncellemeyi yalnız aynı imzalı Carbon'un üzerine kurar; verilerin silinmez. Başka biri tarafından " +
                    "değiştirilmiş bir dosya telefondaki uygulamanın üzerine kurulamaz.",
            ).forEach { Text(it, style = OpusYazi.govde, color = OpusRenk.textSecondary) }
        }
    }
    BirincilTus("En yeni sürümün sayfasını aç", Modifier.fillMaxWidth(), tikla = ac)
}

/** Güncelleme sayfasını tarayıcıda açar. Açılamazsa false. */
fun guncellemeSayfasiniAc(ctx: Context): Boolean = try {
    ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(GUNCELLEME_ADRESI)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    true
} catch (e: ActivityNotFoundException) {
    false
}
