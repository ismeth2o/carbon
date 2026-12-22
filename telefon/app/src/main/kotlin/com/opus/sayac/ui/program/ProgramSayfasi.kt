package com.opus.sayac.ui.program

import com.opus.sayac.ui.kagitKart
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BaglantiRozeti
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.Nokta
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.UstCubuk
import com.opus.sayac.ui.UyariSeridi
import com.opus.sayac.ui.istatistik.renkCoz
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.GunKapsami
import com.opus.sayac.veri.ProgramGunu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramKurallari
import com.opus.sayac.veri.gunIstegi
import com.opus.sayac.veri.gunKapsamlari
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/*
 * Program sekmesi: PC'deki haftalık programın aynısı. Haftalar arasında gezilir; güne dokununca düzenleyici açılır.
 * Kurallar PC'de denetlenir (ProgramModel -> /v2/program); PC'nin sorusu ve açıklaması aynen gösterilir.
 */

private val TR = Locale.forLanguageTag("tr")
private val GUN_AY = DateTimeFormatter.ofPattern("d MMMM", TR)
private val GUN_AY_KISA = DateTimeFormatter.ofPattern("d MMM", TR)
private val SON_GORULME = DateTimeFormatter.ofPattern("d MMMM HH:mm", TR)

internal const val IZIN_KAPALI_METNI =
    "Programı telefondan düzenleme kapalı. Bilgisayarda Ayarlar › Eklentiler › Telefon kartında \"Haftalık programını " +
        "telefondan … düzenletir\" kutusunu işaretle, sonra bilgisayardaki Carbon'u kapatıp yeniden aç."

/** "7 – 13 Aralık" / "29 Aralık – 4 Ocak". */
internal fun haftaAraligi(pzt: LocalDate): String {
    val paz = pzt.plusDays(6)
    return if (pzt.month == paz.month) "${pzt.dayOfMonth} – ${paz.format(GUN_AY)}" else "${pzt.format(GUN_AY)} – ${paz.format(GUN_AY)}"
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProgramSayfasi(k: UiKapsami, snack: SnackbarHostState, ayarlaraGit: () -> Unit, eslestirmeyiAc: () -> Unit) {
    val model = k.program
    val ekran by model.ekran.collectAsState()
    val bildirim by model.bildirim.collectAsState()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val kapsam = rememberCoroutineScope()

    // İlk açılışta ve bağlantı türü değişince (ör. eve gelince) yeniden al; seçili hafta korunur.
    val ulasilamiyor = baglanti is BaglantiDurumu.Ulasilamiyor
    val eslesmemis = baglanti is BaglantiDurumu.Eslesmemis
    LaunchedEffect(ulasilamiyor, eslesmemis) { model.yukle() }

    // Kısa not: snackbar ayrı kapsamda (bildirim temizlenince iptal olmasın).
    LaunchedEffect(bildirim) {
        val b = bildirim
        if (b is ProgramBildirimi.Not) {
            kapsam.launch { snack.showSnackbar(b.metin) }
            model.bildirimOkundu()
        }
    }

    var acikGun by rememberSaveable { mutableStateOf<String?>(null) }
    var iptalAcik by rememberSaveable { mutableStateOf(false) }
    var acikSaat by rememberSaveable { mutableStateOf<String?>(null) }

    val veri = ekran.veri
    Column(Modifier.fillMaxSize()) {
        UstCubuk("Program") {
            if (!ekran.eslesmemis) {
                SimgeTusu(Simge.yenile, "Yenile", etkin = !ekran.yukleniyor) { model.yukle() }
            }
            BaglantiRozeti(baglanti, ayarlaraGit)
        }
        HaftaGezgini(ekran, veri, model)
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (ekran.eslesmemis) {
                EslesmemisKarti(ekran.durumMetni ?: ProgramModel.ESLESMEMIS_METNI, eslestirmeyiAc)
            } else if (ekran.durumMetni != null) {
                UyariSeridi(ekran.durumMetni!!, "Yenile") { model.yukle() }
            }
            if (veri != null) {
                if (!ekran.canli && veri.alindi != null) {
                    BilgiSatiri("Son görülen hâli: ${veri.alindi.format(SON_GORULME)}")
                }
                veri.not?.let { BilgiSatiri(it) }
                if (!veri.duzenlemeIzni) BilgiSatiri(IZIN_KAPALI_METNI)   // önbellekte de görünsün: nedeni hemen bilinsin
                if (ekran.gonderiliyor) BilgiSatiri("Kaydediliyor…")
                if (ekran.bekleyen > 0) {
                    BilgiSatiri("Bilgisayara gönderilmeyi bekleyen ${ekran.bekleyen} değişiklik var; bağlanınca gider.")
                }
                ekran.sonNot?.let { UyariSeridi(it, "Tamam") { model.notuKapat() } }
                // Prototip: önce bugünün blokları (saat ayarına tek dokunuş).
                veri.gunler.firstOrNull { it.bugun }?.let { bugun ->
                    BugunkuBloklarKarti(k, veri, bugun, ekran.canli && !ekran.gonderiliyor) { acikSaat = bugun.tarih.toString() }
                }
                val toplam = veri.gunler.filterNot { it.iptal }.sumOf { it.toplamDk }
                Text("Haftalık toplam: ${sureMetni(toplam * 60L)}", style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                    modifier = Modifier.padding(start = 4.dp, top = 4.dp))
                HaftaOzetiKarti(veri)
                veri.gunler.forEach { g -> GunKarti(veri, g) { acikGun = g.tarih.toString() } }
                // Saatli engel (site engeli saatleri): sık bakılmadığı için en altta; asıl yeri Engel sekmesi.
                com.opus.sayac.ui.engel.TakvimKarti(k, snack)
            } else if (ekran.yukleniyor) {
                BilgiSatiri("Program yükleniyor…")
            }
        }
    }

    // Gün düzenleyici (alt sayfa).
    val gun = veri?.gunler?.firstOrNull { it.tarih.toString() == acikGun }
    if (veri != null && gun != null) {
        val durum = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { acikGun = null }, sheetState = durum, shape = OpusSekil.altSayfa,
            containerColor = OpusRenk.bgSidebar, scrimColor = OpusRenk.perde,
            dragHandle = { Box(Modifier.padding(top = 16.dp, bottom = 12.dp).size(32.dp, 4.dp).background(OpusRenk.textMuted, RoundedCornerShape(2.dp))) },
        ) {
            GunDuzenleyici(
                veri, gun, ekran.duzenlenebilir,
                kapat = { acikGun = null },
                kaydet = { istek -> acikGun = null; model.gonder(istek) },
                iptalEt = { acikGun = null; iptalAcik = true },
                saatleriAc = { acikGun = null; acikSaat = gun.tarih.toString() },
            )
        }
    }

    // Planlı saat düzenleyici (alt sayfa).
    val saatGunu = veri?.gunler?.firstOrNull { it.tarih.toString() == acikSaat }
    if (veri != null && saatGunu != null) {
        val durum = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { acikSaat = null }, sheetState = durum, shape = OpusSekil.altSayfa,
            containerColor = OpusRenk.bgSidebar, scrimColor = OpusRenk.perde,
            dragHandle = { Box(Modifier.padding(top = 16.dp, bottom = 12.dp).size(32.dp, 4.dp).background(OpusRenk.textMuted, RoundedCornerShape(2.dp))) },
        ) {
            SaatDuzenleyici(
                veri, saatGunu, !ekran.gonderiliyor,      // bağlantısız da düzenlenir (sıraya girer)
                kapat = { acikSaat = null },
                kaydet = { istek -> acikSaat = null; model.gonder(istek) },
                engelSaati = { b -> EngelSaatiAnahtari(k, saatGunu, b, ekran.canli && !ekran.gonderiliyor) },
            )
        }
    }

    // İptal yalnız bugün, planı varken ve PC'den taze veriyle (aksi hâlde pencere kapanır).
    val iptalBugun = veri?.takeIf { it.bugunIptalEdilebilir && ekran.duzenlenebilir }?.gunler?.firstOrNull { it.bugun }
    LaunchedEffect(iptalBugun == null) { if (iptalBugun == null) iptalAcik = false }
    if (iptalAcik && veri != null && iptalBugun != null) {
        IptalPenceresi(veri.iptalSebepleri, kapat = { iptalAcik = false }) { sebep ->
            iptalAcik = false
            model.gonder(ProgramIstegi.Iptal(iptalBugun.tarih, sebep, veri.imza))
        }
    }

    when (val b = bildirim) {
        is ProgramBildirimi.Bilgi -> AlertDialog(
            onDismissRequest = model::bildirimOkundu, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
            title = { Text(b.baslik, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
            text = { Text(b.metin, style = OpusYazi.govde, color = OpusRenk.textSecondary) },
            confirmButton = {
                TextButton(model::bildirimOkundu) { Text("Tamam", style = OpusYazi.tus, color = OpusRenk.yaziYesil) }
            },
        )
        is ProgramBildirimi.Onay -> AlertDialog(
            onDismissRequest = model::bildirimOkundu, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
            title = { Text("Emin misin?", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
            text = { Text(b.metin, style = OpusYazi.govde, color = OpusRenk.textSecondary) },
            confirmButton = {
                TextButton({ model.bildirimOkundu(); model.gonder(b.istek) }) {
                    Text(b.tus, style = OpusYazi.tus, color = OpusRenk.yaziAmber)
                }
            },
            dismissButton = {
                TextButton(model::bildirimOkundu) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            },
        )
        else -> Unit
    }
}

@Composable
internal fun SimgeTusu(simge: ImageVector, aciklama: String, etkin: Boolean = true, tikla: () -> Unit) {
    Box(
        Modifier.size(48.dp).clip(CircleShape).clickable(enabled = etkin, role = Role.Button, onClickLabel = aciklama, onClick = tikla),
        contentAlignment = Alignment.Center,
    ) { Icon(simge, aciklama, Modifier.size(20.dp), tint = if (etkin) OpusRenk.textSecondary else OpusRenk.textMuted) }
}

@Composable
private fun HaftaGezgini(ekran: ProgramEkrani, veri: ProgramHaftasi?, model: ProgramModel) {
    val pzt = veri?.hafta ?: ekran.hafta
    val buHafta = veri?.let { v -> v.gunler.any { it.bugun } } ?: (ekran.hafta == null)
    Row(Modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically) {
        SimgeTusu(Simge.geri, "Önceki hafta", etkin = !ekran.eslesmemis) { model.onceki() }
        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(pzt?.let(::haftaAraligi) ?: "Bu hafta", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
            if (buHafta && pzt != null) Text("Bu hafta", style = OpusYazi.ipucu, color = OpusRenk.yaziYesil)
        }
        SimgeTusu(Simge.ileri, "Sonraki hafta", etkin = !ekran.eslesmemis) { model.sonraki() }
    }
    if (!buHafta) {
        Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
            TextButton(model::buHafta) { Text("Bu haftaya dön", style = OpusYazi.etiket, color = OpusRenk.yaziYesil) }
        }
    }
}

@Composable
internal fun BilgiSatiri(metin: String) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 2.dp),
        verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(Simge.bilgi, null, Modifier.padding(top = 1.dp).size(16.dp), tint = OpusRenk.textSecondary)
        Text(metin, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
    }
}

@Composable
private fun EslesmemisKarti(metin: String, eslestirmeyiAc: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().kagitKart().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Simge.takvim, null, Modifier.size(24.dp), tint = OpusRenk.textSecondary)
            Text("Haftalık programın", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
        }
        Text(metin, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        BirincilTus("Bilgisayarla eşleştir", Modifier.fillMaxWidth(), yesil = true, tikla = eslestirmeyiAc)
    }
}

@Composable
private fun GunKarti(veri: ProgramHaftasi, g: ProgramGunu, tikla: () -> Unit) {
    val soluk = g.gecmis
    val ana = if (soluk) OpusRenk.textSecondary else OpusRenk.textPrimary
    var m = Modifier.fillMaxWidth().clip(OpusSekil.kart).background(if (g.bugun) OpusRenk.izYesil else OpusRenk.bgSidebar)
    if (g.bugun) m = m.border(1.dp, OpusRenk.kenarYesil, OpusSekil.kart)
    Column(
        m.clickable(role = Role.Button, onClickLabel = "${g.ad} gününü aç", onClick = tikla).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(g.ad, style = OpusYazi.kartBasligi, color = ana)
            Text(g.tarih.format(GUN_AY_KISA), style = OpusYazi.tarih, color = OpusRenk.textSecondary, modifier = Modifier.weight(1f))
            if (g.bugun) Text("Bugün", style = OpusYazi.ipucu, color = OpusRenk.yaziYesil)
            Text(
                if (g.iptal) "İptal" else if (g.plan.isEmpty()) "—" else sureMetni(g.toplamDk * 60L),
                style = OpusYazi.etiket, color = if (g.iptal) OpusRenk.yaziAmber else OpusRenk.textSecondary,
            )
        }
        when {
            g.iptal -> Text("İptal edildi" + (g.iptalSebebi?.let { " · $it" } ?: ""), style = OpusYazi.tarih,
                color = OpusRenk.textSecondary)
            g.plan.isEmpty() -> Text("Plan yok", style = OpusYazi.tarih, color = OpusRenk.textMuted)
            else -> g.plan.forEach { p ->
                val d = veri.dersAdi[p.dersId]
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Nokta(renkCoz(d?.renk) ?: OpusRenk.textSecondary)
                    Text(d?.ad ?: "Ders", style = OpusYazi.etiket, color = ana, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f))
                    Text(planDegeri(g, p.dersId, p.dk), style = OpusYazi.etiket, color = OpusRenk.textSecondary)
                }
            }
        }
        GunSaatSatirlari(veri, g)
    }
}

/** Neden düzenlenemediği (gösterilecek tek cümle) ya da null. */
private fun saltOkunurSebebi(veri: ProgramHaftasi, g: ProgramGunu, duzenlenebilir: Boolean): String? = when {
    g.gecmis -> "Geçmiş günler değiştirilemez."
    !veri.duzenlemeIzni -> IZIN_KAPALI_METNI
    veri.not != null -> veri.not
    !duzenlenebilir -> ProgramModel.CANLI_DEGIL_METNI
    // Önceden burada sessiz kalıyordu: düzenleyici açılıyor ama neden kilitli olduğu yazmıyordu.
    veri.dersler.isEmpty() -> "Programı düzenlemek için önce bilgisayarda en az bir ders eklemelisin."
    else -> "Bu gün şu an telefondan değiştirilemiyor; bilgisayardaki Program kartından düzenleyebilirsin."
}

@Composable
private fun GunDuzenleyici(
    veri: ProgramHaftasi, g: ProgramGunu, duzenlenebilir: Boolean,
    kapat: () -> Unit, kaydet: (ProgramIstegi) -> Unit, iptalEt: () -> Unit, saatleriAc: () -> Unit,
) {
    val kapsamlar = if (duzenlenebilir) gunKapsamlari(veri, g) else emptyList()
    val eski = remember(veri.imza, g.tarih) { ProgramKurallari.gunPlani(g) }
    var taslak by remember(veri.imza, g.tarih) { mutableStateOf(eski) }
    // Kapsamlar sonradan da gelebilir (gün "Kaydediliyor" sırasında açıldıysa): seçim yoksa ilki.
    var secim by remember(veri.imza, g.tarih) { mutableStateOf<GunKapsami?>(null) }
    val secili = secim?.takeIf { it in kapsamlar } ?: kapsamlar.firstOrNull()
    val salt = g.iptal || kapsamlar.isEmpty()
    val toplam = taslak.values.sum()
    val hata = ProgramKurallari.planHatasi(taslak.mapKeys { g.gun to it.key }, veri.gunlukAzamiDk)
    val degisti = taslak.filterValues { it > 0 } != eski

    Column(
        Modifier.fillMaxWidth().navigationBarsPadding().verticalScroll(rememberScrollState())
            .padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(g.ad, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
                Text(g.tarih.format(GUN_AY), style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            }
            Text(if (g.iptal) "İptal" else sureMetni(toplam * 60L), style = OpusYazi.kartBasligi,
                color = if (g.iptal) OpusRenk.yaziAmber else OpusRenk.textPrimary)
        }
        if (g.iptal) {
            BilgiSatiri("Bu gün iptal edildi" + (g.iptalSebebi?.let { " ($it)" } ?: "") + ". İptal geri alınamaz.")
        } else if (salt) {
            saltOkunurSebebi(veri, g, duzenlenebilir)?.let { BilgiSatiri(it) }
        }

        val dersler = veri.dersler
        // Salt okunurda yalnız plandakiler; düzenlemede tüm etkin dersler (0 = o gün yok).
        val gosterilen = if (salt) dersler.filter { (taslak[it.id] ?: 0) > 0 } else dersler
        Column(Modifier.fillMaxWidth().clip(OpusSekil.kart).background(OpusRenk.bgWindow)) {
            if (gosterilen.isEmpty()) {
                Text("Bu gün için plan yok.", style = OpusYazi.etiket, color = OpusRenk.textMuted,
                    modifier = Modifier.padding(16.dp))
            }
            gosterilen.forEach { d ->
                val dk = taslak[d.id] ?: 0
                Row(
                    Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(start = 16.dp, end = 4.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Nokta(renkCoz(d.renk) ?: OpusRenk.textSecondary)
                    Text(d.ad, style = OpusYazi.govde, color = if (dk > 0) OpusRenk.textPrimary else OpusRenk.textSecondary,
                        maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    if (!salt) {
                        SimgeTusu(Simge.eksi, "${d.ad} azalt", etkin = dk > 0) {
                            taslak = taslak + (d.id to ProgramKurallari.dokun(dk, false, veri.gunlukAzamiDk))
                        }
                    }
                    Text(if (dk > 0) "$dk dk" else "—", style = OpusYazi.etiket, color = OpusRenk.textPrimary,
                        modifier = Modifier.widthIn(min = 56.dp), maxLines = 1)
                    if (!salt) {
                        SimgeTusu(Simge.arti, "${d.ad} artır", etkin = dk < veri.gunlukAzamiDk) {
                            taslak = taslak + (d.id to ProgramKurallari.dokun(dk, true, veri.gunlukAzamiDk))
                        }
                    }
                }
            }
        }

        if (!salt) {
            if (hata != null) Text(hata, style = OpusYazi.tarih, color = OpusRenk.yaziAmber, modifier = Modifier.padding(start = 4.dp))
            if (kapsamlar.size > 1) {
                Text("Nereye uygulansın?", style = OpusYazi.bolumBasligi, color = OpusRenk.textSecondary,
                    modifier = Modifier.padding(start = 4.dp, top = 8.dp))
                kapsamlar.forEach { kp ->
                    KapsamSatiri(kp, kp == secili) { secim = kp }
                }
            } else {
                secili?.let { BilgiSatiri(it.aciklama) }
            }
            Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                IkincilTus("Vazgeç", Modifier.weight(1f), tikla = kapat)
                val olur = degisti && hata == null && secili != null
                BirincilTus("Kaydet", Modifier.weight(1f), etkin = olur, yesil = true) {
                    val k = secili ?: return@BirincilTus
                    kaydet(gunIstegi(veri, g, taslak.filterValues { it > 0 }, k))
                }
            }
        } else {
            IkincilTus("Kapat", Modifier.fillMaxWidth().padding(top = 8.dp), tikla = kapat)
        }
        GunSaatBolumu(veri, g, saatleriAc)
        if (g.bugun && veri.bugunIptalEdilebilir && veri.duzenlemeIzni && duzenlenebilir) {
            Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                TextButton(iptalEt) { Text("Bugünü iptal et", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
            }
        }
    }
}

@Composable
private fun KapsamSatiri(k: GunKapsami, secili: Boolean, sec: () -> Unit) {
    var m = Modifier.fillMaxWidth().clip(OpusSekil.tus)
        .background(if (secili) OpusRenk.izYesil else OpusRenk.bgWindow)
    m = m.border(1.dp, if (secili) OpusRenk.kenarYesil else OpusRenk.border, OpusSekil.tus)
    Row(
        m.selectable(secili, role = Role.RadioButton, onClick = sec).heightIn(min = 56.dp).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(
            Modifier.size(18.dp).border(1.5.dp, if (secili) OpusRenk.durumCalisma else OpusRenk.textMuted, CircleShape),
            contentAlignment = Alignment.Center,
        ) { if (secili) Box(Modifier.size(9.dp).background(OpusRenk.durumCalisma, CircleShape)) }
        Column(Modifier.weight(1f)) {
            Text(k.ad, style = OpusYazi.govde, color = OpusRenk.textPrimary)
            Text(k.aciklama, style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
        }
    }
}

@Composable
private fun IptalPenceresi(sebepler: List<String>, kapat: () -> Unit, devam: (String) -> Unit) {
    var secili by rememberSaveable { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = kapat, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
        title = { Text("Bugünü iptal et", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("Bazen plan aksar, sorun değil. Sebebi seçer misin?", style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                    modifier = Modifier.padding(bottom = 4.dp))
                sebepler.forEach { s ->
                    Row(
                        Modifier.fillMaxWidth().clip(OpusSekil.tus).selectable(s == secili, role = Role.RadioButton) { secili = s }
                            .heightIn(min = 48.dp).padding(horizontal = 8.dp),
                        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Box(
                            Modifier.size(18.dp).border(1.5.dp, if (s == secili) OpusRenk.durumCalisma else OpusRenk.textMuted, CircleShape),
                            contentAlignment = Alignment.Center,
                        ) { if (s == secili) Box(Modifier.size(9.dp).background(OpusRenk.durumCalisma, CircleShape)) }
                        Text(s, style = OpusYazi.govde, color = OpusRenk.textPrimary)
                    }
                }
            }
        },
        confirmButton = {
            val olur = secili != null
            TextButton({ secili?.let(devam) }, enabled = olur) {
                Text("Devam", style = OpusYazi.tus, color = if (olur) OpusRenk.yaziAmber else OpusRenk.textMuted)
            }
        },
        dismissButton = { TextButton(kapat) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) } },
    )
}

/**
 * "Bugünkü bloklar" (prototip): bugünün planlı saatleri; geçmiş ve süren bloklar kilit simgeli. "Saatleri ayarla"
 * mevcut saat düzenleyicisini açar; gelecek blokta "engel saati" anahtarı (kurallar ve kayıt aynı; yalnız kısa yol).
 */
@Composable
private fun BugunkuBloklarKarti(k: UiKapsami, veri: ProgramHaftasi, g: ProgramGunu, canli: Boolean, ayarla: () -> Unit) {
    if (veri.saatKurallari == null && g.saatler.isEmpty()) return
    val zaman by com.opus.sayac.ui.ana.simdiAkisi(k.ana::simdi, k.gorunur)       // açık ekranda da ilerler
    val simdi = zaman.toLocalDateTime()
    Column(
        Modifier.fillMaxWidth().kagitKart().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text("Bugünkü bloklar", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
        if (g.saatler.isEmpty()) Text("Bugün için planlı saat yok.", style = OpusYazi.etiket, color = OpusRenk.textMuted)
        g.saatler.forEach { b ->
            val d = veri.dersAdi[b.dersId]
            val hal = blokHali(g.tarih, b, simdi)
            val kilitli = hal != BlokHali.SIRADAKI
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(10.dp).background(renkCoz(d?.renk) ?: OpusRenk.textSecondary, CircleShape))
                Column(Modifier.weight(1f)) {
                    Text("${com.opus.sayac.veri.saatYaz(b.bas)}–${com.opus.sayac.veri.saatYaz(b.bit)} · ${d?.ad ?: "Ders"}",
                        style = OpusYazi.etiket, color = if (kilitli) OpusRenk.textSecondary else OpusRenk.textPrimary, maxLines = 1)
                    Text(hal.metin,
                        style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
                }
                if (kilitli) Icon(Simge.vpn, "kilitli", Modifier.size(16.dp), tint = OpusRenk.textSecondary)
            }
            // Prototip T6: gelecek bloğun yanında "engel saati de olsun" (mevcut anahtar; kurallar aynı).
            if (!kilitli) EngelSaatiAnahtari(k, g, b, canli)
        }
        IkincilTus(if (g.saatler.isEmpty()) "Saat ekle" else "Saatleri ayarla", Modifier.fillMaxWidth(), simge = Simge.saat, tikla = ayarla)
    }
}
