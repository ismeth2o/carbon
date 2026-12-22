package com.opus.sayac.ui.istatistik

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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.opus.sayac.ui.BaglantiRozeti
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.Ayrac
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.UstCubuk
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.program.SimgeTusu
import com.opus.sayac.ui.kadarMetni
import com.opus.sayac.ui.saatMetni
import com.opus.sayac.ui.saatteMetni
import com.opus.sayac.ui.dakikaPaylari
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.PcDurumu
import java.time.LocalDate
import java.time.OffsetDateTime

/** Yerel oturum sorgusunun alt sınırı ("tüm yerel oturumlar"). */
private val EN_ESKI_GUN: LocalDate = LocalDate.of(2000, 1, 1)

/**
 * İstatistik sekmesi: PC İstatistik sayfasının (stats_page.py) telefona uyarlanmışı. Dönem çipleri (Bugün · 7 gün ·
 * 30 gün · Bu ay · Tümü) → Toplam kartı (cihaz payı + eşitleme satırı) → metrik kartları → çalışma yoğunluğu (alan
 * grafiği) → derslere göre dağılım (halka + detay) → saatlik dağılım → bloklar. Geçmiş PC'den (`/v2/gecmis`),
 * telefon süresi yerel ve canlı.
 */
@Composable
fun IstatistikSayfasi(k: UiKapsami, ayarlaraGit: () -> Unit, eslestirmeyiAc: () -> Unit) {
    val depo = k.bag.depo
    val zaman by simdiAkisi(k.ana::simdi, k.gorunur)
    val gecmis by depo.pcGecmisi.collectAsState()
    // Mantıksal gün (Ana sayfadaki "Bugün" ile aynı): gece 00:00-04:00 arası çalışma önceki gündedir.
    val bugun = gecmis.pcGunu(zaman)
    var donem by rememberSaveable { mutableStateOf(Donem.BUGUN) }
    // "Bugün" döneminde geriye dönük tek gün (epoch günü); null = bugün.
    var gunEpoch by rememberSaveable { mutableStateOf<Long?>(null) }
    val secili = seciliGecmisGun(gunEpoch, bugun)
    // Telefon tüm yerel oturumları verir (gönderilmişler 35 gün); dönem süzmesi hesapta.
    val oturumlar by remember(bugun) { depo.donemOturumlari(EN_ESKI_GUN, bugun) }.collectAsState(emptyList())
    val dersler by depo.dersler.collectAsState(emptyList())
    val sonEsitleme by depo.sonEsitleme.collectAsState(null)
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val sayac by k.ana.sayac.collectAsState()
    val gonderilmemis by produceState(emptySet<String>(), oturumlar, sonEsitleme) {
        value = depo.gonderilmemisOturumlar().map { it.uuid }.toSet()
    }
    val pc by produceState(null as PcDurumu?, sonEsitleme) { value = depo.pcDurumOnbellegi() }

    val suren = sayac.ders?.takeIf { sayac.calisiyor }?.let { SurenPay(it.id, sayac.gecenSn(zaman), sayac.basladi?.let(gecmis::pcGunu)) }
    // Geçmiş gün: PC'nin canlı özeti verilmez (son eşitleme o güne aitse geçmişin yerine eski özet geçerdi) ve sonuç
    // saniyede bir yeniden hesaplanmaz; yalnız veri ya da seçim değişince.
    val hedefYedek = pc?.bugun?.hedefSn ?: 0L
    val gecmisOz = remember(secili, bugun, dersler, oturumlar, gonderilmemis, gecmis, hedefYedek) {
        secili?.let {
            istatistikOzeti(Donem.BUGUN, it, null, dersler, oturumlar, gonderilmemis, null, gecmis, hedefYedek)
                .copy(gecmisGunAdi = gunEtiketi(it, bugun))
        }
    }
    val oz = if (donem == Donem.BUGUN && gecmisOz != null) gecmisOz
    else istatistikOzeti(donem, bugun, pc, dersler, oturumlar, gonderilmemis, suren, gecmis, simdi = zaman)

    Column(Modifier.fillMaxSize()) {
        UstCubuk("İstatistik") { BaglantiRozeti(baglanti, ayarlaraGit) }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Donem.entries.forEach { d -> DonemCipi(d.ad, d == donem) { donem = d; gunEpoch = null } }
            }
            // Geçmiş bir gün seçiliyken boş durum gösterilmez: gezgin hep görünür kalır (o güne dek kayıt olmasa da).
            if (oz.hicKayitYok && !(donem == Donem.BUGUN && secili != null)) {
                BosDurum()
            } else {
                if (donem == Donem.BUGUN) {
                    val gun = secili ?: bugun
                    GunGezgini(gun, bugun) { yeni -> gunEpoch = yeni.takeIf { it.isBefore(bugun) }?.toEpochDay() }
                } else {
                    Text(donemAltBasligi(oz), style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                        modifier = Modifier.padding(start = 4.dp))
                }
                ToplamKarti(oz, baglanti, sonEsitleme, eslestirmeyiAc)
                MetrikKartlari(oz)
                GrafikKarti(oz)
                DagilimKarti(oz)
                DersListesi(oz)
                if (oz.donem != Donem.BUGUN) SaatlikKarti(oz)
                BlokKarti(oz)
            }
            DurtuHaritasiKarti(zaman.toLocalDate())                       // Aşama 3 fikir 4: haftalık ayna (DurtuHaritasi.kt)
        }
    }
}

/**
 * Bugün dönemindeki küçük gün gezgini: ‹ tarih ›. Tarihe dokununca küçük takvim açılır (ileri tarih seçilmez);
 * bugünden ileri gidilmez. Eski alt başlık satırının yerini alır, yani fazla yer kaplamaz.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun GunGezgini(gun: LocalDate, bugun: LocalDate, sec: (LocalDate) -> Unit) {
    var takvimAcik by rememberSaveable { mutableStateOf(false) }      // döndürünce takvim kapanmasın
    Row(Modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically) {
        SimgeTusu(Simge.geri, "Önceki gün") { sec(gun.minusDays(1)) }
        Row(
            Modifier.weight(1f).height(48.dp).clip(OpusSekil.tus)
                .clickable(role = Role.Button, onClickLabel = "Tarih seç") { takvimAcik = true },
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
        ) {
            Icon(Simge.takvim, null, Modifier.size(16.dp), tint = OpusRenk.textSecondary)
            Text(gunGezginiBasligi(gun, bugun), style = OpusYazi.tarih, color = OpusRenk.textPrimary, maxLines = 1,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite })   // TalkBack yeni günü okur
        }
        SimgeTusu(Simge.ileri, "Sonraki gün", etkin = gun.isBefore(bugun)) { sec(gun.plusDays(1)) }
    }
    if (takvimAcik) {
        val gunMs = 86_400_000L
        val sonGun = bugun.toEpochDay()
        val durum = rememberDatePickerState(
            initialSelectedDateMillis = gun.toEpochDay() * gunMs,
            yearRange = minOf(gun.year, bugun.year - 10)..bugun.year,
            selectableDates = object : SelectableDates {
                override fun isSelectableDate(utcTimeMillis: Long) = Math.floorDiv(utcTimeMillis, gunMs) <= sonGun
                override fun isSelectableYear(year: Int) = year <= bugun.year
            },
        )
        DatePickerDialog(
            onDismissRequest = { takvimAcik = false },
            confirmButton = {
                TextButton({
                    durum.selectedDateMillis?.let { sec(LocalDate.ofEpochDay(Math.floorDiv(it, gunMs))) }
                    takvimAcik = false
                }) { Text("Göster", style = OpusYazi.etiket, color = OpusRenk.yaziYesil) }
            },
            dismissButton = {
                TextButton({ sec(bugun); takvimAcik = false }) {
                    Text("Bugün", style = OpusYazi.etiket, color = OpusRenk.textSecondary)
                }
            },
        ) { DatePicker(durum, title = null, headline = null, showModeToggle = false) }
    }
}

@Composable
private fun Kart(icerik: @Composable () -> Unit) {
    Column(
        Modifier.fillMaxWidth().kagitKart().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) { icerik() }
}

/** Dönem çipi (Engel'deki süre çipiyle aynı görünüm): 36 görünür / 48 dokunma, seçili iz_yesil + yeşil. */
@Composable
private fun DonemCipi(ad: String, secili: Boolean, tikla: () -> Unit) {
    Box(Modifier.heightIn(min = 48.dp).selectable(secili, role = Role.RadioButton, onClick = tikla), contentAlignment = Alignment.Center) {
        val m = Modifier.height(36.dp).clip(CircleShape)
        Box(
            (if (secili) m.background(OpusRenk.izYesil).border(1.dp, OpusRenk.kenarYesil, CircleShape)
            else m.background(OpusRenk.fill).border(1.dp, OpusRenk.border, CircleShape)).padding(horizontal = 14.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(ad, style = if (secili) OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight) else OpusYazi.etiket,
                color = if (secili) OpusRenk.yaziYesil else OpusRenk.textSecondary)
        }
    }
}

/** "2 sa 05 dk" -> büyük rakam + küçük birim (44/300 + 20/400 text_secondary). */
@Composable
private fun ToplamSure(sn: Long) {
    val dk = maxOf(0L, sn) / 60
    val birim = SpanStyle(fontSize = 20.sp, fontWeight = OpusYazi.govde.fontWeight,
        color = OpusRenk.textSecondary)
    val metin = buildAnnotatedString {
        if (dk >= 60) {
            append("${dk / 60}"); withStyle(birim) { append(" sa ") }
            append((dk % 60).toString().padStart(2, '0')); withStyle(birim) { append(" dk") }
        } else {
            append("$dk"); withStyle(birim) { append(" dk") }
        }
    }
    Text(metin, style = OpusYazi.toplamSure, color = OpusRenk.textPrimary,
        modifier = Modifier.semantics { contentDescription = "Toplam ${sureMetni(sn)}" })
}

@Composable
private fun ToplamKarti(oz: IstatistikOzeti, baglanti: BaglantiDurumu, sonEsitleme: OffsetDateTime?, eslestirmeyiAc: () -> Unit) {
    val eslesmemis = baglanti is BaglantiDurumu.Eslesmemis
    val pcGoster = !eslesmemis
    val soluk = baglanti is BaglantiDurumu.Ulasilamiyor
    val pcRenk = if (soluk) OpusRenk.durumCalisma.copy(alpha = 0.45f) else OpusRenk.durumCalisma
    Kart {
        Text("Toplam çalışma", style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
        ToplamSure(oz.toplamSn)
        // Cihaz payı çubuğu (10 yükseklik, parçalar arası 2 dp, uçlar 4)
        if (oz.toplamSn > 0) {
            Row(Modifier.fillMaxWidth().height(10.dp), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                if (pcGoster && oz.pcSn > 0) Box(Modifier.weight(oz.pcSn.toFloat()).height(10.dp).background(pcRenk, RoundedCornerShape(4.dp)))
                val tel = if (pcGoster) oz.telefonSn else oz.toplamSn
                if (tel > 0) Box(Modifier.weight(tel.toFloat()).height(10.dp).background(OpusRenk.veriTel, RoundedCornerShape(4.dp)))
            }
        }
        // Parçalar ekranda toplama eşit olsun (dakikalar birlikte yuvarlanır).
        val (pcDk, telDk) = dakikaPaylari(listOf(if (pcGoster) oz.pcSn else 0L, if (pcGoster) oz.telefonSn else oz.toplamSn), oz.toplamSn)
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            if (pcGoster) {
                val ek = when {
                    soluk && sonEsitleme != null -> "· ${kadarMetni(sonEsitleme)}"
                    oz.pcYalnizBugun -> "· yalnız bugün"
                    !oz.pcVar -> "· eşitleme bekleniyor"
                    else -> null
                }
                LejantSatiri(pcRenk, Simge.pc, "Bilgisayar", ek, sureMetni(pcDk * 60), soluk)
            }
            LejantSatiri(OpusRenk.veriTel, Simge.tel, "Telefon", null,
                sureMetni(telDk * 60), false)
        }
        EsitlemeSatiri(baglanti, sonEsitleme, eslestirmeyiAc)
    }
}

@Composable
private fun LejantSatiri(renk: Color, simge: androidx.compose.ui.graphics.vector.ImageVector, ad: String, ek: String?,
                         deger: String, soluk: Boolean) {
    Row(Modifier.fillMaxWidth().heightIn(min = 32.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(Modifier.size(10.dp).background(renk, RoundedCornerShape(3.dp)))
        Icon(simge, null, Modifier.size(16.dp), tint = OpusRenk.textSecondary)
        Text(
            buildAnnotatedString {
                append(ad)
                if (ek != null) withStyle(SpanStyle(color = OpusRenk.textMuted)) { append(" $ek") }
            },
            style = OpusYazi.etiket, color = OpusRenk.textSecondary, modifier = Modifier.weight(1f), maxLines = 1,
        )
        Text(deger, style = OpusYazi.etiket, color = if (soluk) OpusRenk.textSecondary else OpusRenk.textPrimary)
    }
}

@Composable
private fun EsitlemeSatiri(baglanti: BaglantiDurumu, sonEsitleme: OffsetDateTime?, eslestirmeyiAc: () -> Unit) {
    val (simge, metin) = when (baglanti) {
        BaglantiDurumu.Eslesmemis -> Simge.baglanti to "Bilgisayarı eşle ›"
        is BaglantiDurumu.Esitleniyor -> Simge.yenile to "Eşitleniyor…"
        is BaglantiDurumu.Bagli -> Simge.wifi to ((baglanti.sonEsitleme ?: sonEsitleme)?.let { "${saatteMetni(it)} eşitlendi" } ?: "Bağlı")
        is BaglantiDurumu.Ulasilamiyor -> Simge.wifiYok to ((baglanti.sonEsitleme ?: sonEsitleme)
            ?.let { "Son eşitleme ${saatMetni(it)} · Wi-Fi'da eşitlenir" } ?: "Wi-Fi'da eşitlenir")
    }
    val m = Modifier.fillMaxWidth().heightIn(min = if (baglanti is BaglantiDurumu.Eslesmemis) 48.dp else 20.dp)
    Row(
        if (baglanti is BaglantiDurumu.Eslesmemis) m.clickable(role = Role.Button, onClick = eslestirmeyiAc) else m,
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Icon(simge, null, Modifier.size(16.dp), tint = OpusRenk.textSecondary)
        Text(metin, style = OpusYazi.tarih, color = OpusRenk.textSecondary, maxLines = 1)
    }
}

@Composable
private fun GrafikKarti(oz: IstatistikOzeti) {
    // Prototip: Maket | 2D seçici (varsayılan Maket) ve ders lejantı; seçili ders öne gelir. 2D eski alan grafiği.
    var gorunum by rememberSaveable { mutableStateOf(GrafikGorunumu.MAKET) }
    var seciliHam by rememberSaveable { mutableStateOf<String?>(null) }
    // Başka gün/dönemde o ders yoksa seçim düşer (yoksa tüm katmanlar soluk kalır, kaldıracak çip de olmaz).
    val secili = seciliHam?.takeIf { s -> oz.grafik.katmanlar.any { it.ad == s && it.sn.any { v -> v > 0 } } }
    Kart {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f)) {
                KartBasligi("Çalışma yoğunluğu", "${oz.donemEtiketi} · ${when (oz.grafik.kip) {
                    GrafikKipi.SAATLIK -> "saat"; GrafikKipi.GUNLUK -> "gün"; GrafikKipi.HAFTALIK -> "hafta" }} bazında")
            }
            if (!oz.grafik.bos) GorunumSecici(gorunum) { gorunum = it }
        }
        if (gorunum == GrafikGorunumu.MAKET && !oz.grafik.bos) MaketGrafigi(oz.grafik, secili, Modifier.padding(top = 8.dp))
        else AlanGrafigi(oz.grafik)
        if (!oz.grafik.bos) DersLejanti(oz.grafik.katmanlar, secili) { seciliHam = it }
    }
}

/** Kart başlığı (PC stKartBaslik) + isteğe bağlı yardımcı satır. */
@Composable
private fun KartBasligi(baslik: String, alt: String? = null) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(baslik, style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary)
        if (alt != null) Text(alt, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
    }
}

/** PC'nin metrik kartları (Günlük ortalama, En uzun gün, Hedef oranı) + Çalışılan gün; 2×2. */
@Composable
private fun MetrikKartlari(oz: IstatistikOzeti) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            MetrikKarti("Günlük ort.", sureMetni(oz.gunlukOrtSn),
                if (oz.hedefSn > 0) "Hedef ${sureKisa(oz.hedefSn)}" else "Hedef yok", Modifier.weight(1f))
            MetrikKarti("En uzun gün", oz.enUzunGun?.let { sureMetni(it.sn) } ?: "—",
                oz.enUzunGun?.let { tarihKisa(it.gun) } ?: "", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            MetrikKarti("Çalışılan gün", "${oz.calisilanGun}", "${oz.gunSayisi} günde", Modifier.weight(1f))
            MetrikKarti("Hedef", if (oz.hedefSn > 0) "%${oz.hedefYuzde}" else "—", null, Modifier.weight(1f)) {
                if (oz.hedefSn > 0) IlerlemeCubugu(oz.hedefYuzde)
            }
        }
    }
}

@Composable
private fun MetrikKarti(baslik: String, deger: String, alt: String?, modifier: Modifier, ek: @Composable () -> Unit = {}) {
    Column(
        modifier.kagitKart().padding(14.dp).heightIn(min = 76.dp)
            .semantics(mergeDescendants = true) {},
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(baslik, style = OpusYazi.tarih, color = OpusRenk.textSecondary, maxLines = 1)
        Text(deger, style = OpusYazi.karoDegeri, color = OpusRenk.textPrimary, maxLines = 1)
        if (alt != null) Text(alt, style = OpusYazi.ipucu, color = OpusRenk.textSecondary, maxLines = 1)
        ek()
    }
}

/** İnce, yuvarlak uçlu ilerleme çubuğu (PC IlerlemeCubugu). */
@Composable
private fun IlerlemeCubugu(yuzde: Int) {
    Box(Modifier.padding(top = 6.dp).fillMaxWidth().height(6.dp).clip(CircleShape).background(OpusRenk.fill)) {
        Box(Modifier.fillMaxWidth(yuzde.coerceIn(0, 100) / 100f).height(6.dp).clip(CircleShape).background(OpusRenk.durumCalisma))
    }
}

/** PC "Derslere göre dağılım": halka (>6 ders: ilk 5 + Diğer) + yüzdeli lejant + en çok çalışılan. */
@Composable
private fun DagilimKarti(oz: IstatistikOzeti) {
    if (oz.dersler.isEmpty()) return
    val dilimler = halkaDilimleri(oz.dersler)
    Kart {
        KartBasligi("Derslere göre dağılım")
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            Halka(dilimler, sureKisa(oz.toplamSn))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                dilimler.forEach { d ->
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Box(Modifier.size(8.dp).background(d.renk, CircleShape))
                        Text(d.ad, style = OpusYazi.etiket, color = OpusRenk.textPrimary, maxLines = 1, modifier = Modifier.weight(1f))
                        Text(yuzdeMetni(d.yuzde), style = OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight),
                            color = OpusRenk.textPrimary)
                    }
                }
            }
        }
        oz.enCokDers?.let {
            Text("En çok: ${it.ad} · ${sureMetni(it.sn)}", style = OpusYazi.tarih, color = OpusRenk.textSecondary, maxLines = 1)
        }
    }
}

@Composable
private fun DersListesi(oz: IstatistikOzeti) {
    if (oz.dersler.isEmpty()) {
        Text(
            when {
                oz.gecmisGunAdi != null -> "O gün çalışma kaydı yok."
                oz.donem == Donem.BUGUN -> "Bugün henüz ders yok. Başladığında burada görünür."
                else -> "Bu dönemde ders yok."
            },
            style = OpusYazi.tarih, color = OpusRenk.textSecondary, modifier = Modifier.padding(start = 4.dp),
        )
        return
    }
    val dakikalar = dakikaPaylari(oz.dersler.map { it.sn })
    Text("Ders bazlı detay", style = OpusYazi.bolumBasligi, color = OpusRenk.textSecondary,
        modifier = Modifier.padding(start = 4.dp, top = 4.dp))
    ListeGrubu {
        oz.dersler.forEachIndexed { i, d ->
            if (i > 0) Ayrac()
            Row(Modifier.fillMaxWidth().heightIn(min = 60.dp).padding(horizontal = 16.dp, vertical = 8.dp)
                .semantics(mergeDescendants = true) {},
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.size(10.dp).background(renkCoz(d.renk) ?: OpusRenk.textSecondary, CircleShape))
                Column(Modifier.weight(1f)) {
                    Text(d.ad, style = OpusYazi.govde, color = OpusRenk.textPrimary, maxLines = 1)
                    if (oz.donem != Donem.BUGUN && d.id != DIGER_ID) {
                        Text("${d.gun} gün · ort. ${sureMetni(d.ortSn)}", style = OpusYazi.ipucu, color = OpusRenk.textSecondary, maxLines = 1)
                    }
                }
                Text(sureMetni(dakikalar[i] * 60), style = OpusYazi.etiket, color = OpusRenk.textPrimary)
            }
        }
    }
}

/** Dönemin saatlere dağılımı (24 sütun) ve en yoğun saat. */
@Composable
private fun SaatlikKarti(oz: IstatistikOzeti) {
    val tepe = oz.saatlik.indices.maxByOrNull { oz.saatlik[it] }?.takeIf { oz.saatlik[it] > 0 }
    Kart {
        KartBasligi("Saatlik dağılım",
            tepe?.let { "En yoğun ${it.toString().padStart(2, '0')}:00 – ${((it + 1) % 24).toString().padStart(2, '0')}:00" }
                ?: "Bu dönemde kayıt yok")
        SaatlikCubuklar(oz.saatlik, tepe)
    }
}

/** PC blok istatistiği: aynı dersin arası ≤ 2 dk oturumları tek blok. */
@Composable
private fun BlokKarti(oz: IstatistikOzeti) {
    val b = oz.bloklar
    if (b.sayi == 0) return
    Kart {
        KartBasligi("Çalışma blokları", "Arası 2 dk'dan kısa oturumlar tek blok")
        Row(Modifier.fillMaxWidth()) {
            BlokSayisi("Blok", "${b.sayi}", Modifier.weight(1f))
            BlokSayisi("Medyan", sureMetni(b.medyanSn), Modifier.weight(1f))
            BlokSayisi("En uzun", sureMetni(b.enUzunSn), Modifier.weight(1f))
        }
        val enCok = b.dagilim.maxOf { it.second }.coerceAtLeast(1)
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            b.dagilim.forEach { (ad, n) ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.semantics(mergeDescendants = true) {}) {
                    Text(ad, style = OpusYazi.ipucu, color = OpusRenk.textSecondary, modifier = Modifier.width(64.dp), maxLines = 1)
                    Box(Modifier.weight(1f).height(8.dp).clip(CircleShape).background(OpusRenk.fill)) {
                        if (n > 0) Box(Modifier.fillMaxWidth(n / enCok.toFloat()).height(8.dp).clip(CircleShape)
                            .background(OpusRenk.durumCalisma.copy(alpha = 0.8f)))
                    }
                    Text("$n", style = OpusYazi.ipucu, color = OpusRenk.textPrimary, modifier = Modifier.width(28.dp),
                        textAlign = androidx.compose.ui.text.style.TextAlign.End)
                }
            }
        }
    }
}

@Composable
private fun BlokSayisi(ad: String, deger: String, modifier: Modifier) {
    Column(modifier.semantics(mergeDescendants = true) {}, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(deger, style = OpusYazi.karoDegeri, color = OpusRenk.textPrimary, maxLines = 1)
        Text(ad, style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
    }
}

@Composable
private fun BosDurum() {
    Kart {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Simge.grafik, null, Modifier.size(24.dp), tint = OpusRenk.textSecondary)
            Column(Modifier.width(0.dp).weight(1f)) {
                Text("Henüz kayıt yok", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
                Text("İlk dersini başlattığında süren burada birikir.", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            }
        }
    }
}
