package com.opus.sayac.ui.esle

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.BaglantiDurumu
import kotlinx.coroutines.delay

/**
 * "Bilgisayarı eşle" tam ekranı (spec-T2 §5; kamera izni olmadığından yalnız "Kodu elle gir" yolu).
 * Doğrulama kodu (SAS) yalnız telefonda görünür; kullanıcı onu bilgisayara yazar (PC kodu göstermez, yanlış kod
 * eşleştirmeyi iptal eder). Telefon "Tamam"/"Vazgeç" sorar.
 * Eşliyse en altta "Eşleştirmeyi kaldır".
 */
@Composable
fun EslestirmeSayfasi(k: UiKapsami, kapat: () -> Unit) {
    val model = k.esle
    val evre by model.evre.collectAsState()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    var kaldirSor by rememberSaveable { mutableStateOf(false) }
    // Geri / "Geri" tuşu: yarım eşleşme iptal edilir (aday anahtar kalıcı olmaz). Tamam sonrası kapanış iptal etmez.
    val geri = { model.vazgec(); kapat() }
    BackHandler(onBack = geri)

    LaunchedEffect(evre) {
        if (evre is EsleEvre.Tamam) {
            delay(1000)       // "… ile eşleşti" 1 sn görünür, sonra Ayarlar
            kapat()
        }
    }

    Column(Modifier.fillMaxSize().navigationBarsPadding().imePadding()) {
        Row(Modifier.fillMaxWidth().height(64.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(48.dp).clip(OpusSekil.tus).clickable(role = Role.Button, onClickLabel = "Geri", onClick = geri)
                    .semantics { contentDescription = "Geri" },
                contentAlignment = Alignment.Center,
            ) { Icon(Simge.geri, null, Modifier.size(24.dp), tint = OpusRenk.textPrimary) }
            Text("Bilgisayarı eşle", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(OpusRenk.bgSidebar).padding(horizontal = 24.dp, vertical = 20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                when (val e = evre) {
                    EsleEvre.KodGir -> KodGirisi(model)
                    EsleEvre.Araniyor -> Bekleme("Bilgisayar aranıyor…")
                    EsleEvre.Gonderiliyor -> Bekleme("Bağlanılıyor…")
                    EsleEvre.AdresGir -> AdresGirisi(model)
                    is EsleEvre.AdresSec -> {
                        Baslik("Hangi bilgisayar?")
                        e.adresler.forEach { a -> IkincilTus("${a.ip}:${a.port}", Modifier.fillMaxWidth(), Simge.pc) { model.baglan(a) } }
                    }
                    is EsleEvre.Karsilastir -> Karsilastirma(e, model)
                    is EsleEvre.Tamam -> {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            Icon(Simge.tik, null, Modifier.size(24.dp), tint = OpusRenk.yaziYesil)
                            Text("${e.pcAdi} ile eşleşti", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
                        }
                    }
                    is EsleEvre.Hata -> {
                        Baslik("Eşleşmedi")
                        Ipucu(hataMetni(e.neden))
                        IkincilTus("Yeniden dene", Modifier.fillMaxWidth()) { model.sifirla() }
                    }
                    EsleEvre.Vazgecildi -> {
                        Baslik("Eşleşme durduruldu")
                        Ipucu("Bilgisayarda Reddet'e bas, sonra yeni kodla yeniden dene.")
                        IkincilTus("Yeniden dene", Modifier.fillMaxWidth()) { model.sifirla() }
                    }
                }
            }
            if (baglanti !is BaglantiDurumu.Eslesmemis && evre == EsleEvre.KodGir) {
                Box(
                    Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(OpusSekil.tus).clickable(role = Role.Button) { kaldirSor = true },
                    contentAlignment = Alignment.Center,
                ) { Text("Eşleştirmeyi kaldır", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            }
        }
    }

    if (kaldirSor) AlertDialog(
        onDismissRequest = { kaldirSor = false }, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
        title = { Text("Eşleştirme kaldırılsın mı?", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
        text = { Text("İstediğin zaman yeniden eşleyebilirsin.", style = OpusYazi.govde, color = OpusRenk.textSecondary) },
        confirmButton = {
            TextButton({ kaldirSor = false; model.eslesmeyiKaldir(); kapat() }) {
                Text("Kaldır", style = OpusYazi.tus, color = OpusRenk.textPrimary)
            }
        },
        dismissButton = { TextButton({ kaldirSor = false }) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) } },
    )
}

@Composable private fun Baslik(m: String) = Text(m, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
@Composable private fun Ipucu(m: String) = Text(m, style = OpusYazi.tarih, color = OpusRenk.textSecondary)

@Composable
private fun Bekleme(metin: String) {
    Row(Modifier.heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        CircularProgressIndicator(Modifier.size(20.dp), color = OpusRenk.yaziYesil, trackColor = OpusRenk.fill, strokeWidth = 2.dp)
        Text(metin, style = OpusYazi.govde, color = OpusRenk.textPrimary)
    }
}

@Composable
private fun alanRenkleri() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = OpusRenk.durumCalisma, unfocusedBorderColor = OpusRenk.border,
    focusedLabelColor = OpusRenk.yaziYesil, unfocusedLabelColor = OpusRenk.textSecondary,
    cursorColor = OpusRenk.durumCalisma, errorBorderColor = OpusRenk.durumAsim, errorLabelColor = OpusRenk.yaziAmber,
    errorSupportingTextColor = OpusRenk.yaziAmber, focusedTextColor = OpusRenk.textPrimary, unfocusedTextColor = OpusRenk.textPrimary,
)

@Composable
private fun KodGirisi(model: EslestirmeModel) {
    // Ham metin klavyenin yazdığı gibi kalır (birleştirme bozulmasın); büyük harf ve tireler yalnız görünümde.
    var alan by remember { mutableStateOf(TextFieldValue("")) }
    val kod = alan.text
    val gecerli = kodNormal(kod) != null
    Baslik("Bilgisayarda kodu aç")
    Ipucu("Carbon › Ayarlar › Telefon › Telefon eşleştir · aynı Wi-Fi")
    OutlinedTextField(
        alan, { yeni ->
            val temiz = yeni.text.filter { it.isLetterOrDigit() }.take(KOD_UZUNLUGU)
            alan = if (temiz == yeni.text) yeni else TextFieldValue(temiz, TextRange(temiz.length))
        }, Modifier.fillMaxWidth(), visualTransformation = KodGorunumu,
        label = { Text("Kod") }, placeholder = { Text("ABCD-EFGH-JKLM-NPQR-STUV") }, singleLine = true,
        textStyle = OpusYazi.govde.copy(fontFamily = FontFamily.Monospace),
        supportingText = { Text("${kod.length} / $KOD_UZUNLUGU") },
        // Güvenlik G15 K15: şifre türü alan; klavye kodu öğrenmesin / saklamasın (kod KodGorunumu ile görünür kalır).
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, keyboardType = KeyboardType.Password, autoCorrectEnabled = false),
        keyboardActions = KeyboardActions(onDone = { if (gecerli) model.kodGir(kod) }),
        colors = alanRenkleri(), shape = OpusSekil.tus,
    )
    BirincilTus("Eşle", Modifier.fillMaxWidth(), etkin = gecerli, yesil = true) { model.kodGir(kod) }
}

/** "abcdefgh" -> "ABCD-EFGH": büyük harf + her 4 karakterde tire (imleç eşlemesiyle). */
private object KodGorunumu : VisualTransformation {
    override fun filter(text: AnnotatedString): TransformedText {
        val n = text.length
        val gorunen = text.text.uppercase().chunked(4).joinToString("-")
        val eslem = object : OffsetMapping {
            override fun originalToTransformed(offset: Int) = offset + (offset - 1).coerceAtLeast(0) / 4
            override fun transformedToOriginal(offset: Int) = (offset - offset / 5).coerceIn(0, n)
        }
        return TransformedText(AnnotatedString(gorunen), eslem)
    }
}

@Composable
private fun AdresGirisi(model: EslestirmeModel) {
    var adres by rememberSaveable { mutableStateOf("") }
    var hatali by rememberSaveable { mutableStateOf(false) }
    Baslik("Bilgisayar bulunamadı")
    Ipucu("Aynı Wi-Fi'da olduğunu kontrol et ya da adresi elle gir.")
    OutlinedTextField(
        adres, { adres = it.filter { c -> c.isDigit() || c == '.' || c == ':' }.take(21); hatali = false }, Modifier.fillMaxWidth(),
        label = { Text("Bilgisayarın adresi") }, placeholder = { Text("192.168.1.20") }, singleLine = true, isError = hatali,
        supportingText = { if (hatali) Text("Adres 192.168.1.20 biçiminde olmalı") },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), colors = alanRenkleri(), shape = OpusSekil.tus,
    )
    BirincilTus("Bağlan", Modifier.fillMaxWidth(), etkin = adres.isNotBlank(), yesil = true) { hatali = !model.adresGir(adres) }
    IkincilTus("Yeniden ara", Modifier.fillMaxWidth(), Simge.yenile) { model.sifirla() }
}

/** Doğrulama kodu yalnız telefonda: kullanıcı bilgisayara yazar. */
@Composable
private fun Karsilastirma(e: EsleEvre.Karsilastir, model: EslestirmeModel) {
    Ipucu("Doğrulama kodu")
    Text(
        e.sas, style = OpusYazi.toplamSure, color = OpusRenk.textPrimary, textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth().semantics { contentDescription = "Doğrulama kodu ${e.sas.filter(Char::isDigit).toList().joinToString(" ")}" },
    )
    if (!e.telefonOnayi) {
        // PC bu kodu GÖSTERMEZ: kullanıcı bilgisayara yazar (kodu PC ekranında gören yabancı onaylanamaz). PC "kod
        // tutmadı" derse araya giren bir cihaz olabilir: Vazgeç.
        Text("Bu kodu bilgisayara yaz ve Onayla'ya bas. Bilgisayar onaylayınca eşleşme burada kendiliğinden tamamlanır.",
            style = OpusYazi.govde, color = OpusRenk.textPrimary,
            textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            IkincilTus("Vazgeç", Modifier.weight(1f)) { model.yanit(false) }
            BirincilTus("Tamam", Modifier.weight(1f), yesil = true) { model.yanit(true) }
        }
    } else {
        Bekleme("Bilgisayarda bu kodu yazıp Onayla'ya bas")
    }
}
