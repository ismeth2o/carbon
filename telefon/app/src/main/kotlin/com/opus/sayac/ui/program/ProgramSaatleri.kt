package com.opus.sayac.ui.program

import com.opus.sayac.ui.kagitKart
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimeInput
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.Nokta
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.istatistik.renkCoz
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.HaftaOzetiKurali
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.PlanliSaatKurallari
import com.opus.sayac.veri.ProgramGunu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.SaatKurallari
import com.opus.sayac.veri.saatDuzenlenebilir
import com.opus.sayac.veri.saatIstegi
import com.opus.sayac.veri.saatYaz
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale

/*
 * Program sekmesinin planlı saat parçaları: gün kartındaki saat satırları, "Bu hafta" planlanan/yapılan kartı ve
 * saat düzenleyici (alt sayfa). Kurallar PC'de denetlenir; burada yalnız ön denetim (PlanliSaatKurallari).
 */

private val GUN_AY = DateTimeFormatter.ofPattern("d MMMM", Locale.forLanguageTag("tr"))

/** Gün kartında planlı saatler: "15:00–16:30 · Kimya". */
@Composable
internal fun GunSaatSatirlari(veri: ProgramHaftasi, g: ProgramGunu) {
    if (g.saatler.isEmpty()) return
    val ana = if (g.gecmis) OpusRenk.textSecondary else OpusRenk.textPrimary
    g.saatler.forEach { b ->
        val d = veri.dersAdi[b.dersId]
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Simge.saat, null, Modifier.size(14.dp), tint = renkCoz(d?.renk) ?: OpusRenk.textSecondary)
            Text("${saatYaz(b.bas)}–${saatYaz(b.bit)}", style = OpusYazi.etiket, color = ana)
            Text(d?.ad ?: "Ders", style = OpusYazi.tarih, color = OpusRenk.textSecondary, maxLines = 1,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        }
    }
}

/** Plan satırının sağ yazısı: yapılan biliniyorsa "20 / 60 dk", değilse "60 dk". */
internal fun planDegeri(g: ProgramGunu, dersId: Long, planDk: Int): String {
    val y = g.yapilan ?: return "$planDk dk"
    return "${y[dersId] ?: 0} / $planDk dk"
}

/** "Bu hafta": ders başına planlanan ve yapılan (PC yapılanı gönderiyorsa; gelecek haftalarda görünmez). */
@Composable
internal fun HaftaOzetiKarti(veri: ProgramHaftasi) {
    if (!HaftaOzetiKurali.yapilanVar(veri)) return
    val l = HaftaOzetiKurali.ozet(veri)
    if (l.isEmpty()) return
    Column(
        Modifier.fillMaxWidth().kagitKart().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Bu hafta: planlanan ve yapılan", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
        l.forEach { o ->
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Nokta(renkCoz(o.renk) ?: OpusRenk.textSecondary)
                    Text(o.ad, style = OpusYazi.etiket, color = OpusRenk.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                    Text(
                        if (o.planDk > 0) "${HaftaOzetiKurali.dk(o.yapilanDk)} / ${HaftaOzetiKurali.dk(o.planDk)}"
                        else HaftaOzetiKurali.dk(o.yapilanDk),
                        style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                    )
                }
                if (o.planDk > 0) {
                    Box(Modifier.fillMaxWidth().height(4.dp).clip(CircleShape).background(OpusRenk.bgSelected)) {
                        Box(Modifier.fillMaxWidth(o.oran).fillMaxHeight().background(renkCoz(o.renk) ?: OpusRenk.durumCalisma))
                    }
                }
            }
        }
        Text("Yapılan, bugüne kadar bilgisayara ulaşan çalışmadır.", style = OpusYazi.ipucu, color = OpusRenk.textMuted)
    }
}

/** Saat düzenlenemiyorsa nedeni (tek cümle) ya da null. */
private fun saatSaltSebebi(veri: ProgramHaftasi, g: ProgramGunu, canli: Boolean): String? = when {
    veri.saatKurallari == null -> "Bilgisayardaki Carbon planlı saatleri henüz paylaşmıyor; güncellenince buradan da düzenleyebilirsin."
    g.gecmis -> "Geçmiş günlerin saatleri değiştirilemez."
    !veri.duzenlemeIzni -> IZIN_KAPALI_METNI
    !canli -> ProgramModel.CANLI_DEGIL_METNI
    veri.dersler.isEmpty() -> "Saat eklemek için önce bilgisayarda bir ders eklemen yeterli."
    else -> null
}

/** Gün düzenleyicisinin "Planlı saatler" bölümü: mevcut saatler + düzenleme tuşu. */
@Composable
internal fun GunSaatBolumu(veri: ProgramHaftasi, g: ProgramGunu, saatleriAc: () -> Unit) {
    if (veri.saatKurallari == null && g.saatler.isEmpty()) return
    Text("Planlı saatler", style = OpusYazi.bolumBasligi, color = OpusRenk.textSecondary,
        modifier = Modifier.padding(start = 4.dp, top = 8.dp))
    Column(Modifier.fillMaxWidth().clip(OpusSekil.kart).background(OpusRenk.bgWindow).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (g.saatler.isEmpty()) Text("Bu gün için saat yok.", style = OpusYazi.etiket, color = OpusRenk.textMuted)
        else GunSaatSatirlari(veri, g)
    }
    IkincilTus(if (g.saatler.isEmpty()) "Saat ekle" else "Saatleri düzenle", Modifier.fillMaxWidth(), simge = Simge.saat,
        tikla = saatleriAc)
}

/**
 * Saat düzenleyici (alt sayfa). Kaydedince bu günden itibaren aynı hafta günlerinde geçerli olur (PC kuralı).
 * [canli]: veri PC'den taze ve gönderim sürmüyor.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun SaatDuzenleyici(
    veri: ProgramHaftasi, g: ProgramGunu, canli: Boolean, kapat: () -> Unit, kaydet: (ProgramIstegi) -> Unit,
    /** Aşama 3 (A3): kayıtlı bloğun altındaki "engel saati de yap" anahtarı (EngelSaatiAnahtari). */
    engelSaati: (@Composable (PlanliBlok) -> Unit)? = null,
) {
    val k = veri.saatKurallari ?: SaatKurallari()
    val duzenlenir = saatDuzenlenebilir(veri, g, canli)
    val eski = remember(veri.imza, g.tarih) { PlanliSaatKurallari.sirala(g.saatler) }
    var taslak by remember(veri.imza, g.tarih) { mutableStateOf(eski) }
    var saatSecilen by remember { mutableStateOf<Int?>(null) }
    val hata = PlanliSaatKurallari.hata(taslak, k)
    val degisti = PlanliSaatKurallari.sirala(taslak) != eski

    Column(
        Modifier.fillMaxWidth().navigationBarsPadding().verticalScroll(rememberScrollState())
            .padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Column {
            Text("Planlı saatler", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
            Text("${g.ad}, ${g.tarih.format(GUN_AY)}", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        saatSaltSebebi(veri, g, canli)?.let { BilgiSatiri(it) }

        Column(Modifier.fillMaxWidth().clip(OpusSekil.kart).background(OpusRenk.bgWindow)) {
            if (taslak.isEmpty()) {
                Text(if (duzenlenir) "Henüz saat yok. \"Saat ekle\" ile başlayabilirsin." else "Bu gün için saat yok.",
                    style = OpusYazi.etiket, color = OpusRenk.textMuted, modifier = Modifier.padding(16.dp))
            }
            taslak.forEachIndexed { i, b ->
                SaatSatiri(veri, b, duzenlenir, k,
                    degis = { yeni -> taslak = taslak.toMutableList().also { it[i] = yeni } },
                    saatSec = { saatSecilen = i },
                    sil = { taslak = taslak.filterIndexed { j, _ -> j != i } },
                )
                if (b in eski) engelSaati?.invoke(b)        // kaydedilmemiş blok engel saati yapılamaz
            }
        }

        if (duzenlenir) {
            IkincilTus("Saat ekle", Modifier.fillMaxWidth(), simge = Simge.arti, etkin = taslak.size < k.enFazlaBlok) {
                val ders = veri.dersler.first().id
                taslak = taslak + PlanliSaatKurallari.yeniBlok(ders, taslak)
            }
            if (hata != null) Text(hata, style = OpusYazi.tarih, color = OpusRenk.yaziAmber, modifier = Modifier.padding(start = 4.dp))
            BilgiSatiri("Kaydedince bu günden itibaren her ${g.ad.lowercase(Locale.forLanguageTag("tr"))} geçerli olur. Telefon, saatten yaklaşık 15 dk önce hatırlatır.")
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IkincilTus("Vazgeç", Modifier.weight(1f), tikla = kapat)
                BirincilTus("Kaydet", Modifier.weight(1f), etkin = degisti && hata == null, yesil = true) {
                    kaydet(saatIstegi(veri, g, taslak))
                }
            }
        } else {
            IkincilTus("Kapat", Modifier.fillMaxWidth().padding(top = 8.dp), tikla = kapat)
        }
    }

    val i = saatSecilen
    if (i != null && i < taslak.size) {
        val b = taslak[i]
        val durum = rememberTimePickerState(b.bas.hour, b.bas.minute, is24Hour = true)
        AlertDialog(
            onDismissRequest = { saatSecilen = null }, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
            title = { Text("Başlangıç saati", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
            text = { TimeInput(durum) },
            confirmButton = {
                TextButton({
                    val yeni = PlanliSaatKurallari.basiAyarla(b, LocalTime.of(durum.hour, durum.minute))
                    taslak = taslak.toMutableList().also { it[i] = yeni }
                    saatSecilen = null
                }) { Text("Tamam", style = OpusYazi.tus, color = OpusRenk.yaziYesil) }
            },
            dismissButton = {
                TextButton({ saatSecilen = null }) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            },
        )
    }
}

/** Tek blok: ders (dokununca liste), başlangıç (dokununca saat), süre −/+, kaldır. */
@Composable
private fun SaatSatiri(
    veri: ProgramHaftasi, b: PlanliBlok, duzenlenir: Boolean, k: SaatKurallari,
    degis: (PlanliBlok) -> Unit, saatSec: () -> Unit, sil: () -> Unit,
) {
    val d = veri.dersAdi[b.dersId]
    var menu by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = 8.dp, bottom = 4.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Nokta(renkCoz(d?.renk) ?: OpusRenk.textSecondary)
            Box(Modifier.weight(1f)) {
                Text(
                    d?.ad ?: "Ders", style = OpusYazi.govde, color = OpusRenk.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.clip(OpusSekil.tus)
                        .clickable(enabled = duzenlenir, role = Role.Button, onClickLabel = "Dersi değiştir") { menu = true }
                        .heightIn(min = 40.dp).padding(vertical = 8.dp),
                )
                DropdownMenu(menu, { menu = false }, containerColor = OpusRenk.bgSelected) {
                    veri.dersler.forEach { s ->
                        DropdownMenuItem(
                            text = { Text(s.ad, style = OpusYazi.govde, color = OpusRenk.textPrimary) },
                            leadingIcon = { Nokta(renkCoz(s.renk) ?: OpusRenk.textSecondary) },
                            onClick = { menu = false; degis(b.copy(dersId = s.id)) },
                        )
                    }
                }
            }
            if (duzenlenir) {
                TextButton(sil) { Text("Kaldır", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(
                "${saatYaz(b.bas)}–${saatYaz(b.bit)}", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary,
                modifier = Modifier.weight(1f).clip(OpusSekil.tus)
                    .clickable(enabled = duzenlenir, role = Role.Button, onClickLabel = "Başlangıç saatini değiştir", onClick = saatSec)
                    .heightIn(min = 48.dp).padding(vertical = 12.dp),
            )
            if (duzenlenir) {
                SimgeTusu(Simge.eksi, "Süreyi kısalt", etkin = b.dk > k.enKisaDk) { degis(PlanliSaatKurallari.sureyiDegistir(b, false, k)) }
            }
            Text("${b.dk} dk", style = OpusYazi.etiket, color = OpusRenk.textSecondary)
            if (duzenlenir) {
                SimgeTusu(Simge.arti, "Süreyi uzat", etkin = b.dk < k.enUzunDk) { degis(PlanliSaatKurallari.sureyiDegistir(b, true, k)) }
            }
        }
    }
}
