package com.opus.sayac.ui.engel

import android.os.SystemClock
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.toplamGunu
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.AcilSecenek
import com.opus.sayac.veri.AcilSonucu
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

/*
 * Aşama 3, fikir 2 (prototip T4 "Engel sekmesi + gevşetme akışı", T6): saatli engelde gevşetme yarından geçerli +
 * günde 1 acil hak. Kurallar veri/AcilHak.kt'de (saf, testli); burada yalnız görünüm ve akış. Acil hak PC'den gelir:
 * telefon kendine hak veremez, çevrimdışıyken kullanılamaz. Bekleme 30 sn (basılı tutma yok).
 */

/** Engel sekmesi başlığı: "Acil hak: bugün 1/1" (0 ise amber "0/1"; PC bilgisi yoksa çizilmez). */
@Composable
fun AcilHakRozeti(k: UiKapsami) {
    val engel = k.bag.engel
    val takvim by engel.takvim.collectAsState()
    val zaman by simdiAkisi({ engel.guvenliSimdi() })
    val an = zaman.toEpochSecond()
    val metin = AcilKurali.rozetMetni(takvim, an) ?: return
    val bitti = AcilKurali.kalanBugun(takvim, an) == 0
    Box(Modifier.heightIn(min = 48.dp).padding(end = 8.dp), contentAlignment = Alignment.Center) {
        Box(
            Modifier.height(32.dp)
                .background(if (bitti) OpusRenk.izAmber else OpusRenk.fill, CircleShape)
                .padding(horizontal = 12.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(metin, style = OpusYazi.ipucu.copy(fontSize = OpusYazi.tarih.fontSize),
                color = if (bitti) OpusRenk.yaziAmber else OpusRenk.textSecondary)
        }
    }
}

/** Bekleyen gevşetme: amber şerit "Yarın 00:00'da geçerli" + "Vazgeç" (geri almak sıkılaştırmadır, hemen geçerli). */
@Composable
fun BekleyenGevsetmeSeridi(takvim: TakvimCizelgesi?, an: Long, etkin: Boolean, vazgec: () -> Unit) {
    val bekleyen = TakvimKurali.bekleyenAni(takvim, an) ?: return
    val ofset = takvim?.ofsetDk ?: TakvimKurali.VARSAYILAN_OFSET_DK
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).background(OpusRenk.izAmber, OpusSekil.serit)
            .padding(start = 12.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(Simge.saat, null, Modifier.size(16.dp), tint = OpusRenk.yaziAmber)
        Text(AcilKurali.bekleyenRozetMetni(bekleyen, an, ofset), style = OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight),
            color = OpusRenk.yaziAmber, modifier = Modifier.weight(1f))
        TextButton(vazgec, enabled = etkin) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textPrimary) }
    }
}

/** Sıkılaştıran değişiklik sonrası yeşil "Hemen geçerli" rozeti (simge + metin). */
@Composable
fun HemenGecerliRozeti() {
    Row(
        Modifier.height(32.dp).background(OpusRenk.izYesil, CircleShape).border(1.dp, OpusRenk.kenarYesil, CircleShape)
            .padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Icon(Simge.tik, null, Modifier.size(14.dp), tint = OpusRenk.yaziYesil)
        Text("Hemen geçerli", style = OpusYazi.ipucu.copy(fontSize = OpusYazi.tarih.fontSize), color = OpusRenk.textPrimary)
    }
}

/** Acil hakla kalkmışsa gri satır (kırmızı değil). */
@Composable
fun AcilDurduSatiri(takvim: TakvimCizelgesi?, an: Long) {
    if (!AcilKurali.bugunKalkti(takvim, an)) return
    Text(
        "Bugün acil hakla durduruldu. Yarın 00:00'da kendiliğinden döner.",
        style = OpusYazi.tarih, color = OpusRenk.textSecondary,
        modifier = Modifier.fillMaxWidth().background(OpusRenk.fill, OpusSekil.serit).padding(horizontal = 12.dp, vertical = 10.dp),
    )
}

/**
 * Gevşetme alt sayfası. [yarindan] null değilse birincil seçenek "Yarından itibaren" (kayıt PC'de ertelenir); her
 * durumda "Acil hak kullan" (30 sn bekleme, sonra `takvimAcil`) ve "Vazgeç, engel kalsın".
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GevsetmeSayfasi(k: UiKapsami, snack: SnackbarHostState, yarindan: (() -> Unit)?, kapat: () -> Unit) {
    val engel = k.bag.engel
    val takvim by engel.takvim.collectAsState()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val zaman by simdiAkisi({ engel.guvenliSimdi() })
    val an = zaman.toEpochSecond()
    var bekle by remember { mutableStateOf(false) }
    var gonderiliyor by remember { mutableStateOf(false) }
    val kalanHedef by produceState(null as Long?) { value = kalanHedefSn(k) }
    val bagli = baglanti is BaglantiDurumu.Bagli || baglanti is BaglantiDurumu.Esitleniyor
    val secenek = AcilKurali.secenek(takvim, an, bagli)

    fun takvimiTazele() = k.kapsam.launch {
        (k.bag.esitleme.takvimAl() as? AgSonucu.Basarili)?.deger?.let { engel.takvimUygula(it) }
    }

    fun acilKullan() {
        if (gonderiliyor) return
        gonderiliyor = true
        // Sayfa kapansa da istek yarıda kesilmesin: uygulama kapsamında.
        k.kapsam.launch {
            try {
                val gun = AcilKurali.bugun(engel.takvim.value, engel.guvenliSimdi().toEpochSecond())
                when (val r = k.bag.esitleme.takvimAcil(gun)) {
                    is AgSonucu.Basarili -> when (val s = r.deger) {
                        is AcilSonucu.Verildi -> {
                            engel.takvimUygula(s.takvim)
                            k.kapsam.launch { k.esitleyici.tazele() }          // PC'nin site engeli kirası da tazelensin
                            kapat()
                            snack.showSnackbar("Engel bugün kapalı. Yarın 00:00'da kendiliğinden döner.")
                        }
                        AcilSonucu.HakYok -> {
                            takvimiTazele()
                            kapat()
                            snack.showSnackbar("Bugünkü acil hakkın kullanıldı. Acil hak her gün 00:00'da yenilenir.")
                        }
                    }
                    is AgSonucu.Hata -> {
                        takvimiTazele()
                        kapat()
                        snack.showSnackbar(AcilKurali.hataMetni(r))
                    }
                }
            } finally {
                gonderiliyor = false
            }
        }
    }

    fun vazgecildi() {
        kapat()
        val ek = kalanHedef?.takeIf { it > 0 }?.let { " Kalan hedefin ${sureMetni(it)}." }.orEmpty()
        k.kapsam.launch { snack.showSnackbar("Engel kalıyor.$ek") }
    }

    val durum = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = kapat, sheetState = durum, shape = OpusSekil.altSayfa,
        containerColor = OpusRenk.bgSidebar, scrimColor = OpusRenk.perde,
        dragHandle = { Box(Modifier.padding(top = 16.dp, bottom = 12.dp).size(32.dp, 4.dp).background(OpusRenk.textMuted, RoundedCornerShape(2.dp))) },
    ) {
        Column(
            Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            if (!bekle) {
                Secim(yarindan, secenek, kalanHedef, acil = { bekle = true }, vazgec = ::vazgecildi)
            } else {
                Bekleme(kalanHedef, gonderiliyor, onay = ::acilKullan, vazgec = ::vazgecildi)
            }
        }
    }
}

@Composable
private fun Secim(yarindan: (() -> Unit)?, secenek: AcilSecenek, kalanHedef: Long?, acil: () -> Unit, vazgec: () -> Unit) {
    Text(if (yarindan != null) "Engel saatini kaldırmak mı istiyorsun?" else "Saatli engeli bugün durdurmak mı istiyorsun?",
        style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
    kalanHedef?.takeIf { it > 0 }?.let {
        Text("Bugünkü hedefine ${sureMetni(it)} kaldı.", style = OpusYazi.govde, color = OpusRenk.textPrimary)
    }
    Text("Dürtü dalga gibi, birkaç dakikada geçer.", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
    if (yarindan != null) {
        BirincilTus("Yarından itibaren", Modifier.fillMaxWidth(), tikla = yarindan)
        Text("Bu saat bugün sürer, yarın 00:00'dan itibaren kalkar. İstersen Vazgeç ile geri alırsın.",
            style = OpusYazi.tarih, color = OpusRenk.textSecondary)
    }
    val metin = when (secenek) {
        AcilSecenek.KULLANILDI -> "Bugünkü acil hakkın kullanıldı"
        else -> "Acil hak kullan (bugün 1 kaldı)"
    }
    IkincilTus(metin, Modifier.fillMaxWidth(), etkin = secenek == AcilSecenek.KULLANILABILIR, tikla = acil)
    when (secenek) {
        AcilSecenek.KULLANILABILIR -> null
        AcilSecenek.KULLANILDI -> "Acil hak her gün 00:00'da yenilenir."
        AcilSecenek.BAGLANTI_YOK -> "Bilgisayara bağlanınca kullanılabilir."
        AcilSecenek.BUGUN_ENGEL_YOK -> "Bugün kalan engel saati yok."
        AcilSecenek.IZIN_YOK -> AcilKurali.IZIN_YOK_METNI
    }?.let { Text(it, style = OpusYazi.tarih, color = OpusRenk.textSecondary) }
    if (yarindan != null) {
        TextButton(vazgec, Modifier.fillMaxWidth()) { Text("Vazgeç, engel kalsın", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
    } else {
        BirincilTus("Vazgeç, engel kalsın", Modifier.fillMaxWidth(), tikla = vazgec)
    }
}

/** 30 sn bekleme: halka geri sayım (tekdüze saatle; duvar saati beklemeyi kısaltmaz), kalan hedef, onay süre bitince açılır. */
@Composable
private fun Bekleme(kalanHedef: Long?, gonderiliyor: Boolean, onay: () -> Unit, vazgec: () -> Unit) {
    val bas = remember { SystemClock.elapsedRealtime() }
    var simdiMs by remember { mutableStateOf(bas) }
    val kalan = AcilKurali.beklemeKalanSn(bas, simdiMs)
    LaunchedEffect(bas) {
        while (AcilKurali.beklemeKalanSn(bas, SystemClock.elapsedRealtime()) > 0) {
            delay(200)
            simdiMs = SystemClock.elapsedRealtime()
        }
        simdiMs = SystemClock.elapsedRealtime()
    }
    Text("30 saniye bekleyelim", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        GeriSayimHalkasi(kalan)
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            kalanHedef?.takeIf { it > 0 }?.let {
                Text("Bu arada kalan hedefin", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                Text(sureMetni(it), style = OpusYazi.karoDegeri, color = OpusRenk.textPrimary)
            }
            Text("Engel yarın 00:00'da kendiliğinden döner.", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
    }
    Text("Dürtü dalga gibi, birkaç dakikada geçer.", style = OpusYazi.govde, color = OpusRenk.textPrimary)
    BirincilTus("Vazgeç, engel kalsın", Modifier.fillMaxWidth(), tikla = vazgec)
    IkincilTus(AcilKurali.onayMetni(kalan), Modifier.fillMaxWidth(), etkin = AcilKurali.onayAcik(kalan) && !gonderiliyor, tikla = onay)
}

@Composable
private fun GeriSayimHalkasi(kalan: Int) {
    Box(Modifier.size(104.dp).semantics { contentDescription = "$kalan saniye kaldı" }, contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(104.dp)) {
            val k = 10.dp.toPx()
            val ust = Offset(k / 2, k / 2)
            val boyut = Size(size.width - k, size.height - k)
            drawArc(OpusRenk.border, 0f, 360f, false, ust, boyut, style = Stroke(k))
            val oran = kalan / AcilKurali.BEKLEME_SN.toFloat()
            if (oran > 0f) drawArc(OpusRenk.accentBtn, -90f, 360f * oran, false, ust, boyut, style = Stroke(k, cap = StrokeCap.Round))
        }
        Text("$kalan", style = OpusYazi.tekerSecili, color = OpusRenk.textPrimary)
    }
}

/** Bugünkü kalan hedef (sn) | null (PC hedefi bilinmiyor). Ana sayfayla aynı toplam kuralı. */
private suspend fun kalanHedefSn(k: UiKapsami): Long? = runCatching {
    val depo = k.bag.depo
    val zaman = k.ana.simdi()
    val h = depo.pcGecmisi.value.gunBaslangicSaati
    val bugun = toplamGunu(zaman, h)                          // bulgu 9: PC'nin mantıksal günü
    val sayac = k.ana.sayac.value
    val oz = gunOzeti(
        bugun, depo.pcDurumOnbellegi(), depo.gununOturumlari(bugun).first(),
        depo.gonderilmemisOturumlar().map { it.uuid }.toSet(), if (sayac.calisiyor) sayac.gecenSn(zaman) else 0L,
        sayac.basladi, h,
    )
    if (oz.hedefSn > 0) maxOf(0L, oz.hedefSn - oz.toplamSn) else null
}.getOrNull()
