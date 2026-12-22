package com.opus.sayac.ui.ana

import androidx.compose.foundation.Canvas
import androidx.compose.ui.graphics.Color
import com.opus.sayac.ui.istatistik.renkCoz
import android.os.SystemClock
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.opus.sayac.OpusUygulama
import com.opus.sayac.engel.DurtuOlayi
import com.opus.sayac.engel.DurtuSinyali
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.simdi
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.DurtuSonucu
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/*
 * Aşama 3 (fikir 1): dürtü kartı. Uygulama içi engel bir Shorts/Reels/TikTok açılışını yakalayınca süreç içi
 * [DurtuSinyali] yazar; Opus öndeyken (ve yakalama son 20 sn içindeyse) bu katman tam ekran, sakin bir kart açar.
 * Kart engeli kaldırmaz, gevşetmez: tek yönü derse dönmektir. Kararlar saf [DurtuKartKurali]'nda.
 */

/** AnaIskelet'in en üstünde durur; kart yokken hiçbir şey çizmez. */
@Composable
fun DurtuKatmani(k: UiKapsami, snack: SnackbarHostState) {
    val ctx = baglam()
    val gunluk = remember { runCatching { (ctx.applicationContext as? OpusUygulama)?.durtuler }.getOrNull() }
    if (gunluk != null) DurtuKatmaniIc(k, snack, gunluk)
}

@Composable
private fun DurtuKatmaniIc(k: UiKapsami, snack: SnackbarHostState, gunluk: DurtuGunlugu) {
    val ctx = baglam()
    val olay by DurtuSinyali.son.collectAsState()
    val gorunur by k.gorunur.collectAsState()
    var acik by remember { mutableStateOf<DurtuOlayi?>(null) }
    var acildiMs by remember { mutableStateOf(0L) }
    val kapsam = rememberCoroutineScope()

    LaunchedEffect(olay, gorunur) {
        val o = olay
        if (acik == null && DurtuKartKurali.acilsin(o, DurtuSinyali.kapatilan, SystemClock.elapsedRealtime(), gorunur)) {
            acildiMs = SystemClock.elapsedRealtime()
            acik = o
        }
    }

    val a = acik ?: return
    val sayac by k.ana.sayac.collectAsState()
    val dersler by k.bag.depo.dersler.collectAsState(emptyList())
    val surum by gunluk.surum.collectAsState()
    val bugun = simdi().toLocalDate()
    val bugunku = remember(surum, bugun) { runCatching { gunluk.gunun(bugun) }.getOrDefault(emptyList()) }
    val sonSecilen by produceState<Long?>(null, a) { value = runCatching { k.bag.depo.sonSecilenDers() }.getOrNull() }
    // Bugün kalan hedef: Ana sayfanın "Günlük hedef" karosuyla aynı toplam kuralı (gunOzeti); hedef yoksa satır gizli.
    val kalanHedef by produceState<Long?>(null, a) {
        value = runCatching {
            val depo = k.bag.depo
            val s = k.ana.sayac.value
            val suren = if (s.calisiyor) s.gecenSn(k.ana.simdi()) else 0L
            val h = depo.pcGecmisi.value.gunBaslangicSaati
            val gun = toplamGunu(k.ana.simdi(), h)                 // bulgu 9: PC'nin mantıksal günü
            val oz = gunOzeti(
                gun, depo.pcDurumOnbellegi(), depo.gununOturumlari(gun).first(),
                depo.gonderilmemisOturumlar().map { it.uuid }.toSet(), suren, s.basladi, h,
            )
            DurtuKartKurali.kalanHedefSn(oz.hedefSn, oz.toplamSn)
        }.getOrNull()
    }
    // Prototip "mini maket": bugün çalışılan dersler (renk, saniye); yalnız gösterim.
    val bugunDersler by produceState(emptyList<Pair<Color, Long>>(), a, dersler) {
        value = runCatching {
            val depo = k.bag.depo
            val pc = depo.pcDurumOnbellegi()
            val h = depo.pcGecmisi.value.gunBaslangicSaati
            val gun = toplamGunu(k.ana.simdi(), h)
            val ot = depo.gununOturumlari(gun).first()
            val gm = depo.gonderilmemisOturumlar().map { it.uuid }.toSet()
            dersler.map { d -> (renkCoz(d.renk) ?: OpusRenk.durumCalisma) to dersBugunSn(d.id, gun, pc, ot, gm, h) }
                .filter { it.second > 0 }
        }.getOrDefault(emptyList())
    }
    var kalanSn by remember(a) { mutableStateOf(DurtuKartKurali.kalanSn(acildiMs, SystemClock.elapsedRealtime())) }

    val ders = DurtuKartKurali.ders(dersler, sayac.ders, sonSecilen)
    val duruyor = sayac.evre == Evre.DURUYOR

    fun sec(secim: DurtuSecimi) {
        if (acik !== a) return
        acik = null
        DurtuSinyali.kapandi(a.durtu.zamanMs)
        val s = k.ana.sayac.value
        val d = DurtuKartKurali.ders(dersler, s.ders, sonSecilen)
        val eylem = DurtuKartKurali.sayacEylemi(s.evre == Evre.DURUYOR, s.evre == Evre.DURAKLATILDI, d != null, s.evre == Evre.MOLA)
        val derse = secim == DurtuSecimi.BES_DK || secim == DurtuSecimi.IKI_DK
        val sonuc = DurtuKartKurali.sonuc(secim, eylem)
        when {
            derse && eylem == DurtuSayacEylemi.BASLAT && d != null -> k.kapsam.launch {
                // Ders başladıysa (ya da arada başka yoldan başlatıldıysa) dürtü derse dönmüş sayılır.
                if (runCatching { dersiBaslat(k, d) }.getOrDefault(false)) sonuc?.let { r -> sonucuYaz(gunluk, a.durtu.zamanMs, r) }
            }
            else -> {
                if (derse && eylem == DurtuSayacEylemi.DEVAM) runCatching { k.ana.devam() }
                if (derse && eylem == DurtuSayacEylemi.MOLAYI_BITIR) runCatching { k.ana.molayiBitir() }
                if (secim == DurtuSecimi.ERTELE) runCatching { DurtuHatirlatma.kur(ctx) }
                sonuc?.let { r -> k.kapsam.launch { sonucuYaz(gunluk, a.durtu.zamanMs, r) } }
            }
        }
        DurtuKartKurali.notMetni(secim, eylem, a.durtu.uygulama)?.let { m -> kapsam.launch { snack.showSnackbar(m) } }
    }

    // Etkileşim yoksa 20 sn sonra kendiliğinden kapanır (sonuç ENGELDE kalır, engel sürer).
    LaunchedEffect(a) {
        while (true) {
            val s = SystemClock.elapsedRealtime()
            if (DurtuKartKurali.zamanAsimi(acildiMs, s)) { sec(DurtuSecimi.SURE_DOLDU); break }
            kalanSn = DurtuKartKurali.kalanSn(acildiMs, s)
            delay(250)
        }
    }
    BackHandler { sec(DurtuSecimi.KAPAT) }

    DurtuKartiGorunumu(
        baslik = DurtuKartKurali.baslik(a.durtu.uygulama),
        deneme = DurtuKartKurali.denemeMetni(bugunku.size),
        kisa = DurtuKartKurali.kisa(bugunku.size),
        kalanHedefSn = kalanHedef,
        birincil = DurtuKartKurali.birincilEtiket(duruyor, ders?.ad),
        kalanSn = kalanSn,
        bugunDersler = bugunDersler,
        sec = ::sec,
    )
}

/** Dürtü günlüğü dosyaya yazar: ana iş parçacığında değil (servis de IO'da yazar); hata kartı düşürmez. */
private suspend fun sonucuYaz(gunluk: DurtuGunlugu, zamanMs: Long, sonuc: DurtuSonucu) {
    withContext(Dispatchers.IO) { runCatching { gunluk.sonuclandir(zamanMs, sonuc) } }
}

/** Sayaç duruyorsa dersi seçip başlatır (AnaModel'in olağan yolu; kural gevşemez). Ders sürüyorsa true. */
private suspend fun dersiBaslat(k: UiKapsami, d: Ders): Boolean {
    val m = k.ana
    m.geriYukleme.join()
    val s = m.sayac.value
    if (s.evre != Evre.DURUYOR) return s.calisiyor
    m.dersSec(d)
    m.basla()
    return m.sayac.value.evre == Evre.CALISIYOR
}

/** Tam ekran sakin kart (prototip T3 "Dürtü kartı"). Arkadaki sayfaya dokunuş geçmez. */
@Composable
private fun DurtuKartiGorunumu(
    baslik: String,
    deneme: String,
    kisa: Boolean,
    kalanHedefSn: Long?,
    birincil: String,
    kalanSn: Int,
    bugunDersler: List<Pair<Color, Long>>,
    sec: (DurtuSecimi) -> Unit,
) {
    Box(
        Modifier.fillMaxSize().background(OpusRenk.bgSidebar).pointerInput(Unit) { detectTapGestures { } }
            .statusBarsPadding().navigationBarsPadding(),
    ) {
        Column(
            Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 16.dp),
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Row(
                    Modifier.clip(CircleShape).background(OpusRenk.fill).padding(horizontal = 10.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(Simge.kalkan, null, Modifier.size(14.dp), tint = OpusRenk.textSecondary)
                    Text(deneme, style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
                }
                Spacer(Modifier.weight(1f))
                Box(
                    Modifier.heightIn(min = 48.dp).clip(OpusSekil.tus).clickable(role = Role.Button) { sec(DurtuSecimi.KAPAT) }
                        .semantics { contentDescription = "Kartı kapat" }.padding(horizontal = 12.dp),
                    contentAlignment = Alignment.Center,
                ) { Text("Kapat", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            }
            Text(baslik, style = OpusYazi.tekerSecili, color = OpusRenk.textPrimary, modifier = Modifier.padding(top = 24.dp))
            if (kisa) {
                kalanHedefSn?.let { KalanSatiri(it, buyuk = false) }
                BirincilTus(birincil, Modifier.fillMaxWidth().padding(top = 24.dp).height(56.dp)) { sec(DurtuSecimi.BES_DK) }
            } else {
                Text("5 dakika ders, sonra karar senin.", style = OpusYazi.tekerKomsu, color = OpusRenk.textPrimary,
                    modifier = Modifier.padding(top = 4.dp))
                kalanHedefSn?.let { KalanSatiri(it, buyuk = true) }
                if (bugunDersler.isNotEmpty()) MiniMaket(bugunDersler)
                BirincilTus(birincil, Modifier.fillMaxWidth().padding(top = 20.dp).height(56.dp)) { sec(DurtuSecimi.BES_DK) }
                IkincilTus("2 dk soru çöz", Modifier.fillMaxWidth().padding(top = 10.dp)) { sec(DurtuSecimi.IKI_DK) }
                Box(
                    Modifier.fillMaxWidth().padding(top = 4.dp).heightIn(min = 48.dp).clip(OpusSekil.tus)
                        .clickable(role = Role.Button) { sec(DurtuSecimi.ERTELE) },
                    contentAlignment = Alignment.Center,
                ) { Text("10 dk sonra tekrar sor", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            }
            Spacer(Modifier.weight(1f))
            Text("Dürtü dalga gibi, birkaç dakikada geçer.", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            // Geri sayım şeridi: yalnız renk değil, metin de söyler.
            Box(
                Modifier.padding(top = 10.dp).fillMaxWidth().height(6.dp).clip(CircleShape).background(OpusRenk.bgSelected),
            ) {
                val oran = (kalanSn.toFloat() / (DurtuKartKurali.GOSTERIM_MS / 1000)).coerceIn(0f, 1f)
                Box(Modifier.fillMaxWidth(oran).fillMaxHeight().background(OpusRenk.veriTel))
            }
            Text("$kalanSn sn sonra kendiliğinden kapanır", style = OpusYazi.ipucu, color = OpusRenk.textSecondary,
                modifier = Modifier.padding(top = 6.dp))
        }
    }
}

@Composable
private fun KalanSatiri(sn: Long, buyuk: Boolean) {
    if (sn <= 0L) {
        Row(Modifier.padding(top = 16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Simge.tik, null, Modifier.size(16.dp), tint = OpusRenk.yaziYesil)
            Text("Bugünkü hedefin tamam.", style = OpusYazi.govde, color = OpusRenk.textPrimary)
        }
        return
    }
    if (buyuk) {
        Column(Modifier.padding(top = 18.dp)) {
            Text("Bugün kalan", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            Text(sureMetni(sn), style = OpusYazi.toplamSure, color = OpusRenk.textPrimary)
        }
    } else {
        Text("Bugün kalan: ${sureMetni(sn)}", style = OpusYazi.tekerKomsu, color = OpusRenk.textSecondary,
            modifier = Modifier.padding(top = 8.dp))
    }
}

/** Mini maket (prototip): bugün çalışılan her ders bir izometrik blok, yüksekliği süresiyle orantılı. */
@Composable
private fun MiniMaket(dersler: List<Pair<Color, Long>>) {
    val enCok = dersler.maxOf { it.second }.coerceAtLeast(1L)
    val acik = OpusRenk.kagitYazi
    val koyu = Color.Black
    Column(Modifier.fillMaxWidth().padding(top = 14.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Canvas(Modifier.fillMaxWidth().height(84.dp).semantics { contentDescription = "Bugün yaptıkların: ${dersler.size} ders" }) {
            val w = 30.dp.toPx(); val dx = 10.dp.toPx(); val dy = 7.dp.toPx(); val ara = 12.dp.toPx()
            val toplamG = dersler.size * (w + ara) - ara + dx
            var x = (size.width - toplamG) / 2f
            val taban = size.height - 4.dp.toPx()
            val tavan = size.height - dy - 10.dp.toPx()
            dersler.forEach { (c, sn) ->
                val h = (sn.toFloat() / enCok * tavan).coerceAtLeast(6.dp.toPx())
                val ust = taban - h
                drawRect(c, androidx.compose.ui.geometry.Offset(x, ust), androidx.compose.ui.geometry.Size(w, h))
                drawPath(androidx.compose.ui.graphics.Path().apply {
                    moveTo(x, ust); lineTo(x + w, ust); lineTo(x + w + dx, ust - dy); lineTo(x + dx, ust - dy); close()
                }, androidx.compose.ui.graphics.lerp(c, acik, 0.3f))
                drawPath(androidx.compose.ui.graphics.Path().apply {
                    moveTo(x + w, ust); lineTo(x + w + dx, ust - dy); lineTo(x + w + dx, taban - dy); lineTo(x + w, taban); close()
                }, androidx.compose.ui.graphics.lerp(c, koyu, 0.25f))
                x += w + ara
            }
        }
        Text("Bugün yaptıkların", style = OpusYazi.ipucu, color = OpusRenk.textSecondary)
    }
}
