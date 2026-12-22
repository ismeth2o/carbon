package com.opus.sayac.ui.engel

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimeInput
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.BirincilTus
import com.opus.sayac.ui.BolumBasligi
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSatiri
import com.opus.sayac.veri.YerelEk
import com.opus.sayac.veri.YerelTakvimKurali
import androidx.compose.runtime.LaunchedEffect
import java.util.concurrent.ThreadLocalRandom
import kotlinx.coroutines.launch

/** Ağ olmadan düzenleme denendiğinde. */
private const val BAGLANTI_YOK = "Saatleri değiştirmek için bilgisayarla aynı Wi-Fi'da ol; kayıtlı saatler yine çalışır."

/**
 * Engel sekmesi: "Saatli engel" kartı. Saatler bilgisayarda saklanır; telefon son hâli önbellekte tutar ve
 * bilgisayara ulaşamasa da uygular. Ekleme hemen geçerli; kaldırma yarından itibaren (ve yalnız bilgisayardaki izinle).
 * Telefondan eklenen saat önce telefonda durur (bağlantı gerekmez, hemen uygulanır): ilk 5 dakika değiştirilebilir ya
 * da kaldırılabilir, sonra bilgisayara ekleme olarak gider (veri/YerelTakvim.kt).
 */
@Composable
fun TakvimKarti(k: UiKapsami, snack: SnackbarHostState) {
    val engel = k.bag.engel
    val takvim by engel.takvim.collectAsState()
    val yerel by engel.yerelTakvim.collectAsState()
    val zaman by simdiAkisi({ engel.guvenliSimdi() })
    var duzenlenen by remember { mutableStateOf<YerelEk?>(null) }
    val kapsam = rememberCoroutineScope()
    var ekleAcik by remember { mutableStateOf(false) }
    var mesgul by remember { mutableStateOf(false) }
    var gevsetSatiri by remember { mutableStateOf<TakvimSatiri?>(null) }     // Aşama 3: gevşetme alt sayfası
    var bugunDurdur by remember { mutableStateOf(false) }
    var hemenGecerli by remember { mutableStateOf(false) }
    val an = zaman.toEpochSecond()
    val istenen = TakvimKurali.istenen(takvim)
    val satirlar = TakvimKurali.satirlar(istenen)
    val bekleyen = TakvimKurali.bekleyenAni(takvim, an)
    val cihaz = remember(zaman) { engel.cihazAni() }
    val gonderilecekVar = YerelTakvimKurali.gonderilecekler(yerel, cihaz).any { it.hata == null }

    /** Kilitli / süresi biten saatleri bilgisayara yollar (ulaşılamazsa sonraki eşitlemede). */
    fun yerelGonder(bildir: Boolean) {
        kapsam.launch {
            val tamam = k.esitleyici.yerelTakvimiGonder()
            if (bildir) snack.showSnackbar(
                if (tamam) "Bilgisayara gönderildi." else "Bilgisayara şimdi ulaşılamadı. Saat telefonda çalışıyor, bağlanınca gönderilir.",
            )
        }
    }
    // 5 dakika dolunca (kart açıkken) hemen gönderilir; kapalıyken arka plan eşitlemesi gönderir.
    LaunchedEffect(gonderilecekVar) { if (gonderilecekVar) k.esitleyici.yerelTakvimiGonder() }

    /** Telefona ekler (bağlantısız da): hemen geçerli, 5 dk değiştirilebilir. */
    fun yereleEkle(gunler: Set<Int>, bas: Int, bit: Int) {
        val id = ThreadLocalRandom.current().nextLong(1, Long.MAX_VALUE)
        val oldu = engel.yerelTakvimDegistir { l, a -> YerelTakvimKurali.ekle(l, istenen, id, gunler, bas, bit, a) }
        kapsam.launch {
            snack.showSnackbar(
                if (oldu) "Eklendi, hemen geçerli. 5 dakika içinde değiştirebilir ya da kaldırabilirsin."
                else YerelTakvimKurali.eklemeHatasi(yerel, istenen, gunler.map { TakvimPenceresi(it, bas, if (bit == 0) 1440 else bit) })
                    ?: "Saat eklenemedi.",
            )
        }
    }

    /** Güncel takvimi (gerekirse PC'den) alır, [degis] ile isteneni değiştirip gönderir. */
    fun gonder(degis: (List<TakvimPenceresi>) -> List<TakvimPenceresi>) {
        if (mesgul) return
        mesgul = true
        hemenGecerli = false
        kapsam.launch {
            try {
                val c: TakvimCizelgesi = takvim?.takeIf { it.imza.isNotEmpty() }
                    ?: when (val r = k.bag.esitleme.takvimAl()) {
                        is AgSonucu.Basarili -> r.deger.also { engel.takvimUygula(it) }
                        is AgSonucu.Hata -> { snack.showSnackbar(BAGLANTI_YOK); return@launch }
                    }
                val yeni = degis(TakvimKurali.istenen(c))
                TakvimKurali.dogrula(yeni)?.let { snack.showSnackbar(it); return@launch }
                when (val r = k.bag.esitleme.takvimDuzenle(yeni, c.imza)) {
                    is AgSonucu.Hata -> snack.showSnackbar(BAGLANTI_YOK)
                    is AgSonucu.Basarili -> {
                        r.deger.takvim?.let { engel.takvimUygula(it) }
                        hemenGecerli = r.deger.kod == "hemen"
                        r.deger.mesaj?.let { snack.showSnackbar(it) }
                    }
                }
            } finally {
                mesgul = false
            }
        }
    }

    BolumBasligi("Saatli engel")
    ListeGrubu {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(
                "Seçtiğin gün ve saatlerde engel kendiliğinden açılır; bilgisayar kapalı olsa da. Saat eklemek için " +
                    "bağlantı gerekmez ve hemen geçerli olur. Eklediğin saati ilk 5 dakika değiştirebilir ya da " +
                    "kaldırabilirsin; sonra kaldırmak yarından itibaren geçerli olur.",
                style = OpusYazi.tarih, color = OpusRenk.textSecondary,
            )
            TakvimKurali.durumMetni(YerelTakvimKurali.ekliTakvim(takvim, yerel), an)?.let {
                Text(it, style = OpusYazi.etiket, color = OpusRenk.yaziYesil)
            }
            AcilDurduSatiri(takvim, an)
            if (hemenGecerli) HemenGecerliRozeti()
            if (satirlar.isEmpty() && yerel.isEmpty()) {
                Text(
                    if (takvim == null) "Henüz saat yok ya da bilgisayarla eşitlenmedi." else "Henüz saat yok. Örneğin hafta içi 17:00–19:00 ekleyebilirsin.",
                    style = OpusYazi.etiket, color = OpusRenk.textMuted,
                )
            }
            satirlar.forEach { s ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(s.metin, style = OpusYazi.govde, color = OpusRenk.textPrimary, modifier = Modifier.weight(1f))
                    TextButton(
                        { gevsetSatiri = s },
                        enabled = !mesgul && takvim?.gevsetmeIzni == true,
                    ) { Text("Kaldır", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
                }
            }
            yerel.forEach { e ->
                YerelEkSatiri(
                    e, YerelTakvimKurali.kalanMs(e, cihaz),
                    degistir = { duzenlenen = e },
                    kaldir = {
                        val oldu = engel.yerelTakvimDegistir { l, a -> YerelTakvimKurali.kaldir(l, e.id, a) }
                        kapsam.launch { snack.showSnackbar(if (oldu) "Kaldırıldı." else SURE_DOLDU) }
                    },
                    simdiGonder = {
                        engel.yerelTakvimDegistir { l, _ -> YerelTakvimKurali.kilitle(l, e.id) }
                        yerelGonder(bildir = true)
                    },
                )
            }
            BekleyenGevsetmeSeridi(takvim, an, etkin = !mesgul) {
                AcilKurali.vazgecTakvimi(takvim, an)?.let { y -> gonder { y } }
            }
            if (bekleyen != null) {
                val simdiki = TakvimKurali.satirlar(TakvimKurali.etkin(takvim?.surumler.orEmpty(), an))
                Text(
                    "Kaldırdığın ya da kısalttığın saatler ${TakvimKurali.zamanMetni(bekleyen, an, takvim?.ofsetDk ?: TakvimKurali.VARSAYILAN_OFSET_DK)} " +
                        "geçerli olacak. O zamana dek: " + (simdiki.joinToString("; ") { it.metin }.ifEmpty { "saat yok" }) + ".",
                    style = OpusYazi.tarih, color = OpusRenk.yaziAmber,
                )
            }
            if (takvim?.gevsetmeIzni == false && satirlar.isNotEmpty()) {
                Text(
                    "Telefondan saat eklemek serbest. Kaldırmak için bilgisayarda Ayarlar › Eklentiler › Telefon'da " +
                        "program düzenleme iznini açabilir ya da bilgisayardan kaldırabilirsin.",
                    style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                )
            }
            IkincilTus("Saat ekle", Modifier.fillMaxWidth(), simge = Simge.arti, etkin = !mesgul) { ekleAcik = true }
            if (bugunDurdurGorunur(takvim, an)) {
                TextButton({ bugunDurdur = true }, Modifier.fillMaxWidth()) {
                    Text("Engeli bugün durdur", style = OpusYazi.etiket, color = OpusRenk.textSecondary)
                }
            }
        }
    }

    gevsetSatiri?.let { s ->
        GevsetmeSayfasi(k, snack, yarindan = { gevsetSatiri = null; gonder { TakvimKurali.kaldir(it, s) } }) { gevsetSatiri = null }
    }
    if (bugunDurdur) GevsetmeSayfasi(k, snack, yarindan = null) { bugunDurdur = false }

    if (ekleAcik) {
        SaatEkleDialogu(kapat = { ekleAcik = false }) { gunler, bas, bit ->
            ekleAcik = false
            yereleEkle(gunler, bas, bit)
        }
    }
    duzenlenen?.let { e ->
        val ilk = TakvimKurali.satirlar(e.pencereler).firstOrNull()
        SaatEkleDialogu(
            kapat = { duzenlenen = null },
            baslik = "Saati değiştir", tus = "Kaydet",
            ilkGunler = ilk?.gunler?.toSet(), ilkBas = ilk?.bas, ilkBit = ilk?.bit,
        ) { gunler, bas, bit ->
            duzenlenen = null
            val oldu = engel.yerelTakvimDegistir { l, a -> YerelTakvimKurali.degistir(l, istenen, e.id, gunler, bas, bit, a) }
            kapsam.launch {
                snack.showSnackbar(
                    when {
                        oldu -> "Değiştirildi."
                        !YerelTakvimKurali.duzenlenebilir(e, engel.cihazAni()) -> SURE_DOLDU
                        else -> YerelTakvimKurali.eklemeHatasi(yerel.filterNot { it.id == e.id }, istenen,
                            gunler.map { TakvimPenceresi(it, bas, if (bit == 0) 1440 else bit) }) ?: "Saat değiştirilemedi."
                    },
                )
            }
        }
    }
}

/** 5 dakika dolunca değiştirme / kaldırma denendiğinde. */
private const val SURE_DOLDU = "5 dakika doldu, bu saat artık kesinleşti. Kaldırmak istersen bilgisayara ulaşınca " +
    "kaldırabilirsin; yarından itibaren geçerli olur."

/** Telefondan eklenmiş, bilgisayara henüz gitmemiş saat. Süre açıkken Değiştir / Kaldır / Şimdi gönder. */
@Composable
private fun YerelEkSatiri(e: YerelEk, kalanMs: Long, degistir: () -> Unit, kaldir: () -> Unit, simdiGonder: () -> Unit) {
    val metin = TakvimKurali.satirlar(e.pencereler).joinToString("; ") { it.metin }
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(metin, style = OpusYazi.govde, color = OpusRenk.textPrimary)
        if (kalanMs > 0L) {
            val dk = (kalanMs + 59_999L) / 60_000L
            Text(
                "Telefonda çalışıyor. $dk dakika içinde değiştirebilir ya da kaldırabilirsin.",
                style = OpusYazi.tarih, color = OpusRenk.yaziYesil,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(degistir) { Text("Değiştir", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
                TextButton(kaldir) { Text("Kaldır", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
                TextButton(simdiGonder) { Text("Şimdi kesinleştir", style = OpusYazi.etiket, color = OpusRenk.textSecondary) }
            }
        } else {
            Text(
                e.hata?.let { "Telefonda çalışıyor. Bilgisayar henüz kabul etmedi: $it" }
                    ?: "Telefonda çalışıyor, bilgisayara ulaşınca oraya da eklenecek. O zamana kadar yalnız bu telefonda korunur.",
                style = OpusYazi.tarih, color = if (e.hata != null) OpusRenk.yaziAmber else OpusRenk.textSecondary,
            )
        }
    }
}

/** Gün çipleri + başlangıç / bitiş saati. Saatlere dokununca TimeInput açılır. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SaatEkleDialogu(
    kapat: () -> Unit,
    baslik: String = "Saat ekle",
    tus: String = "Ekle",
    ilkGunler: Set<Int>? = null,
    ilkBas: Int? = null,
    ilkBit: Int? = null,
    ekle: (Set<Int>, Int, Int) -> Unit,
) {
    var gunler by remember { mutableStateOf(ilkGunler ?: setOf(0, 1, 2, 3, 4)) }
    var bas by remember { mutableStateOf(ilkBas ?: (17 * 60)) }
    var bit by remember { mutableStateOf(ilkBit?.let { it % 1440 } ?: (19 * 60)) }
    var secilen by remember { mutableStateOf<Boolean?>(null) }       // true: başlangıç, false: bitiş
    val bitDk = if (bit == 0) 1440 else bit
    val hata = when {
        gunler.isEmpty() -> "En az bir gün seç."
        else -> TakvimKurali.dogrula(gunler.map { TakvimPenceresi(it, bas, bitDk) })
    }
    AlertDialog(
        onDismissRequest = kapat, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
        title = { Text(baslik, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                listOf(0..3, 4..6).forEach { aralik ->           // iki satır: dar ekranda da sığar
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        aralik.forEach { i ->
                            GunCipi(TakvimKurali.GUN_KISA[i], TakvimKurali.GUN_UZUN[i], i in gunler) {
                                gunler = if (i in gunler) gunler - i else gunler + i
                            }
                        }
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SaatKutusu("Başlangıç", TakvimKurali.saatYaz(bas), Modifier.weight(1f)) { secilen = true }
                    Text("–", style = OpusYazi.govde, color = OpusRenk.textSecondary)
                    SaatKutusu("Bitiş", TakvimKurali.saatYaz(bitDk), Modifier.weight(1f)) { secilen = false }
                }
                if (hata != null) Text(hata, style = OpusYazi.tarih, color = OpusRenk.yaziAmber)
                Text("Eklediğin saat hemen geçerli olur. İlk 5 dakika değiştirebilir ya da kaldırabilirsin; sonra " +
                    "kaldırmak yarından itibaren geçerli olur.",
                    style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            }
        },
        confirmButton = {
            BirincilTus(tus, etkin = hata == null, yesil = true) { ekle(gunler, bas, bitDk) }
        },
        dismissButton = { IkincilTus("Vazgeç", tikla = kapat) },
    )
    val s = secilen
    if (s != null) {
        val ilk = if (s) bas else bitDk % 1440
        val durum = rememberTimePickerState(ilk / 60, ilk % 60, is24Hour = true)
        AlertDialog(
            onDismissRequest = { secilen = null }, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
            title = { Text(if (s) "Başlangıç saati" else "Bitiş saati", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
            text = { TimeInput(durum) },
            confirmButton = {
                TextButton({
                    val dk = durum.hour * 60 + durum.minute
                    if (s) bas = dk else bit = dk
                    secilen = null
                }) { Text("Tamam", style = OpusYazi.tus, color = OpusRenk.yaziYesil) }
            },
            dismissButton = {
                TextButton({ secilen = null }) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) }
            },
        )
    }
}

@Composable
private fun GunCipi(ad: String, uzun: String, secili: Boolean, tikla: () -> Unit) {
    val m = Modifier.heightIn(min = 40.dp).clip(CircleShape)
    Box(
        (if (secili) m.background(OpusRenk.izYesil).border(1.dp, OpusRenk.kenarYesil, CircleShape)
        else m.background(OpusRenk.fill).border(1.dp, OpusRenk.border, CircleShape))
            .clickable(role = Role.Checkbox, onClick = tikla)
            .semantics { contentDescription = uzun + if (secili) ", seçili" else "" }
            .padding(horizontal = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(ad, style = OpusYazi.etiket, color = if (secili) OpusRenk.textPrimary else OpusRenk.textSecondary,
            modifier = Modifier.padding(vertical = 10.dp))
    }
}

@Composable
private fun SaatKutusu(ad: String, saat: String, modifier: Modifier, tikla: () -> Unit) {
    Column(
        modifier.clip(OpusSekil.tus).background(OpusRenk.fill).border(1.dp, OpusRenk.border, OpusSekil.tus)
            .clickable(role = Role.Button, onClickLabel = "$ad saatini değiştir", onClick = tikla)
            .heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 6.dp),
    ) {
        Text(ad, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        Text(saat, style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary, modifier = Modifier.height(28.dp))
    }
}
