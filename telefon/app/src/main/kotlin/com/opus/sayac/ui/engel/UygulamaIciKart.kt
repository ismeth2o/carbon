package com.opus.sayac.ui.engel

import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BolumBasligi
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.ListeSatiri
import com.opus.sayac.ui.SatirDegeri
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.erisilebilirlikAyariniAc
import com.opus.sayac.ui.onPlanaGelis
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.ui.uygulamaIciEngelAcik
import com.opus.sayac.ui.uygulamaIciEngelCalismiyor

/**
 * Engel sekmesi: uygulama içi engel (Erişilebilirlik) kartı. Durumu gösterir, dokununca Erişilebilirlik ayarını açar.
 * Android 13'te mağaza dışından kurulan uygulamalarda bu izin "kısıtlı ayar" olabilir; kapalıyken yol tarifi görünür.
 */
@Composable
fun UygulamaIciKart() {
    val ctx = baglam()
    val gelis = onPlanaGelis()
    val acik = remember(gelis) { uygulamaIciEngelAcik(ctx) }
    val calismiyor = remember(gelis) { uygulamaIciEngelCalismiyor(ctx) }
    BolumBasligi("Uygulama içi engel")
    ListeGrubu {
        ListeSatiri(
            ad = "Shorts, Reels ve TikTok",
            alt = {
                Text(
                    "Ders ya da engel açıkken bu bölümler açılınca geri çıkarsın",
                    style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                )
            },
            tikla = { erisilebilirlikAyariniAc(ctx) },
        ) {
            SatirDegeri(
                when { calismiyor -> "Çalışmıyor"; acik -> "Açık"; else -> "Kapalı" },
                nokta = if (acik && !calismiyor) OpusRenk.durumCalisma else OpusRenk.textMuted, ok = true,
            )
        }
    }
    if (calismiyor) {
        Text(
            "Telefon bu hizmeti durdurmuş (Ayarlar'da \"hatalı çalışıyor\" görünür). Erişilebilirlik > Yüklü " +
                "uygulamalar > Carbon'u kapatıp yeniden aç. Tekrarlarsa Ayarlar > Uygulamalar > Carbon'da " +
                "Otomatik başlatma'yı aç ve Pil tasarrufu'nu Kısıtlama yok yap.",
            style = OpusYazi.tarih, color = OpusRenk.textSecondary,
            modifier = Modifier.padding(horizontal = 4.dp),
        )
    }
    if (!acik) {
        Text(
            "Açmak için: Erişilebilirlik > Yüklü uygulamalar > Carbon. Anahtar gri kalırsa önce " +
                "Ayarlar > Uygulamalar > Carbon > sağ üstteki üç nokta > Kısıtlı ayarlara izin ver.",
            style = OpusYazi.tarih, color = OpusRenk.textSecondary,
            modifier = Modifier.padding(horizontal = 4.dp),
        )
    }
}
