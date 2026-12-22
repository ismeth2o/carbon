package com.opus.sayac.ui.engel

import com.opus.sayac.ui.kagitKart
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.Anahtar
import com.opus.sayac.ui.Ayrac
import com.opus.sayac.ui.BaglantiRozeti
import com.opus.sayac.ui.BolumBasligi
import com.opus.sayac.ui.Bosluk
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.Nokta
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.UstCubuk
import com.opus.sayac.ui.UyariSeridi
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.ozelDnsAyariniAc
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.ui.vpnAyariniAc
import com.opus.sayac.ui.vpnIzniIsteyici
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import kotlinx.coroutines.launch

/** Elle engel süre çipleri: null = süresiz. */
private val SURELER = listOf<Int?>(null, 25, 50)

/** Hiçbir çip seçili değil (çip değerleriyle çakışmaz). */
private const val HICBIRI = -1

/**
 * Engel sekmesi (spec-T2 §3). Telefondaki engel kartı + PC'den gelen listenin SALT OKUNUR görünümü
 * (grup/site düzenleme PC'de; cihaz çiftleri yalnız durum gösterir).
 */
@Composable
fun EngelSayfasi(k: UiKapsami, snack: SnackbarHostState, ayarlaraGit: () -> Unit) {
    val engel = k.bag.engel
    val durum by engel.durum.collectAsState()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val sonEsitleme by k.bag.depo.sonEsitleme.collectAsState(null)
    val hedefler by k.bag.depo.siteHedefleri.collectAsState(emptyList())
    val bilgi by produceState(null as EngelBilgisi?, sonEsitleme) { value = k.bag.depo.engelOnbellegi() }
    val sayac by k.ana.sayac.collectAsState()
    val zaman by simdiAkisi()
    val ctx = baglam()
    val kapsam = rememberCoroutineScope()
    var sure by rememberSaveable { mutableStateOf<Int?>(null) }
    var acikGrup by rememberSaveable { mutableStateOf<String?>(null) }
    val izinIste = vpnIzniIsteyici(engel) { engel.durumuYenile() }

    val hazir = durum as? EngelDurumu.Hazir
    val acik = hazir?.acik == true
    // Ders nedeni (telefonda ders ya da PC'nin ders kirası) ya da saatli engel sürerken engel telefondan kapatılamaz.
    val saatliEngel = acik && hazir.neden == EngelNedeni.TAKVIM && !sayac.calisiyor
    val dersEngeli = acik && (hazir.neden == EngelNedeni.DERS || saatliEngel || sayac.calisiyor)
    // Açıkken seçili çip gerçek bitişi yansıtır: süresizse "Süresiz", süreliyse kullanıcının seçtiği süre
    // (bitiş başka yerden geldiyse — PC, yeniden açılış — hiçbiri seçili değil; bitiş saati üst satırda).
    val seciliCip: Int? = when {
        !acik -> sure
        hazir.bitis == null -> null
        sure != null -> sure
        else -> HICBIRI
    }
    fun ac(dk: Int?) = engel.baslat(EngelNedeni.ELLE, dk?.let { zaman.plusMinutes(it.toLong()) })

    Column(Modifier.fillMaxSize()) {
        UstCubuk("Engel") { AcilHakRozeti(k); BaglantiRozeti(baglanti, ayarlaraGit) }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            // Engel kartı
            Column(
                Modifier.fillMaxWidth().kagitKart().padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                val (baslik, alt) = engelKartMetni(durum, zaman)
                Row(Modifier.heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Icon(if (acik) Simge.kalkanTik else Simge.kalkan, null, Modifier.size(24.dp),
                        tint = if (acik) OpusRenk.yaziYesil else OpusRenk.textSecondary)
                    Column(Modifier.weight(1f)) {
                        Text(baslik, style = OpusYazi.altBaslik, color = OpusRenk.textPrimary)
                        Text(alt, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                    }
                    Anahtar(acik, degis = { yeni ->
                        when {
                            yeni && durum is EngelDurumu.Hazir -> ac(sure)
                            yeni -> izinIste()
                            dersEngeli -> {
                                engel.durdur(EngelNedeni.ELLE)      // elle payı kalkar; ders / saatli engel sürer
                                kapsam.launch {
                                    snack.showSnackbar(if (saatliEngel) "Saatli engel bitene kadar engel açık kalır" else "Ders sürerken engel açık kalır")
                                }
                            }
                            else -> engel.durdur(EngelNedeni.ELLE)
                        }
                    })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SURELER.forEach { s ->
                        SureCipi(if (s == null) "Süresiz" else "$s dk", seciliCip == s) {
                            sure = s
                            if (acik && !dersEngeli) ac(s)     // açıkken çip süreyi şimdiden yeniden başlatır
                        }
                    }
                }
                when (val u = kurulumUyarisi(durum)) {
                    null -> Row(Modifier.heightIn(min = 24.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Nokta(OpusRenk.durumCalisma)
                        Text(if (acik) "Telefonda çalışıyor · VPN" else "Hazır", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                    }
                    else -> UyariSeridi(u.metin, u.tus) {
                        when (u) {
                            KurulumUyarisi.VPN_IZNI -> izinIste()
                            KurulumUyarisi.OZEL_DNS -> ozelDnsAyariniAc(ctx)
                            KurulumUyarisi.BASKA_VPN, KurulumUyarisi.BASKA_VPN_ENGELLIYOR -> vpnAyariniAc(ctx)
                        }
                    }
                }
                BaglantiEngeliSatiri(k)                     // A6: PC ders engeli · bağlı / ulaşılamıyor
            }

            TakvimKarti(k, snack)

            UygulamaIciKart()

            // Koruma n/7 kartı kullanıcı isteğiyle kaldırıldı (12 Aralık). Engelin kendisi değişmedi.

            val liste = engelListesi(bilgi, hedefler)
            if (bilgi == null) {
                Text("Liste bilgisayarla eşitlenince burada görünür", style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                    modifier = Modifier.padding(horizontal = 4.dp))
            } else {
                Text("Liste bilgisayarda düzenlenir", style = OpusYazi.tarih, color = OpusRenk.textSecondary,
                    modifier = Modifier.padding(horizontal = 4.dp))
                if (liste.gruplar.isNotEmpty()) {
                    BolumBasligi("Hazır gruplar")
                    ListeGrubu {
                        liste.gruplar.forEachIndexed { i, g ->
                            if (i > 0) Ayrac()
                            GrupSatir(g, acikGrup == g.kimlik) { acikGrup = if (acikGrup == g.kimlik) null else g.kimlik }
                            if (acikGrup == g.kimlik) g.siteler.forEach { s -> Ayrac(); SiteSatir(s, girinti = 52) }
                        }
                    }
                }
                if (liste.kendi.isNotEmpty()) {
                    BolumBasligi("Kendi sitelerin")
                    ListeGrubu {
                        liste.kendi.forEachIndexed { i, s ->
                            if (i > 0) Ayrac()
                            SiteSatir(s, girinti = 16)
                        }
                    }
                }
            }
            Bosluk(12.dp)
        }
    }
}

@Composable
private fun SureCipi(ad: String, secili: Boolean, tikla: () -> Unit) {
    Box(Modifier.heightIn(min = 48.dp).selectable(secili, role = Role.RadioButton, onClick = tikla), contentAlignment = Alignment.Center) {
        val m = Modifier.height(36.dp).clip(CircleShape)
        Box(
            (if (secili) m.background(OpusRenk.izYesil).border(1.dp, OpusRenk.kenarYesil, CircleShape)
            else m.background(OpusRenk.fill).border(1.dp, OpusRenk.border, CircleShape)).padding(horizontal = 16.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(ad, style = if (secili) OpusYazi.etiket.copy(fontWeight = OpusYazi.tus.fontWeight) else OpusYazi.etiket,
                color = if (secili) OpusRenk.yaziYesil else OpusRenk.textSecondary)
        }
    }
}

/** Grup satırı (56): seçim dairesi · ad + "N site" · cihaz çifti (seçili değilse gizli) · ok. */
@Composable
private fun GrupSatir(g: GrupSatiri, acik: Boolean, tikla: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp).clickable(role = Role.Button, onClickLabel = if (acik) "Kapat" else "Aç", onClick = tikla)
            .padding(horizontal = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Box(
            Modifier.size(24.dp).semantics { stateDescription = if (g.secili) "listede" else "listede değil" }.let {
                if (g.secili) it.background(OpusRenk.durumCalisma, CircleShape) else it.border(2.dp, OpusRenk.textMuted, CircleShape)
            },
            contentAlignment = Alignment.Center,
        ) { if (g.secili) Icon(Simge.tik, null, Modifier.size(16.dp), tint = OpusRenk.textPrimary) }
        Column(Modifier.weight(1f)) {
            Text(g.ad, style = OpusYazi.govde, color = if (g.secili) OpusRenk.textPrimary else OpusRenk.textSecondary)
            Text("${g.siteler.size} site", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        if (g.secili) CihazCifti(g.ad, g.telefon, g.bilgisayar)
        Icon(if (acik) Simge.asagi else Simge.ileri, null, Modifier.size(24.dp).padding(4.dp), tint = OpusRenk.textSecondary)
    }
}

/** Site satırı (52): alan adı 14 · cihaz çifti · 24 boşluk (grup okuyla sütun hizası). */
@Composable
private fun SiteSatir(s: SiteSatiri, girinti: Int) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 52.dp).padding(start = girinti.dp, end = 16.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(s.alan, style = OpusYazi.etiket, color = if (s.duraklatildi) OpusRenk.textSecondary else OpusRenk.textPrimary,
            modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        CihazCifti(s.alan, s.telefon, s.bilgisayar)
        Box(Modifier.width(24.dp))
    }
}

/** Cihaz çifti 88×36 (salt okunur): sol telefon, sağ bilgisayar. */
@Composable
private fun CihazCifti(ad: String, telefon: CihazHali, bilgisayar: CihazHali) {
    fun hal(h: CihazHali) = when (h) {
        CihazHali.ACIK -> "engelli"
        CihazHali.KAPALI -> "engelsiz"
        CihazHali.KISMI -> "bazı sitelerde engelli"
    }
    Row(
        Modifier.height(36.dp).border(1.dp, OpusRenk.border, CircleShape)
            .semantics { contentDescription = "$ad: telefonda ${hal(telefon)}, bilgisayarda ${hal(bilgisayar)}" },
    ) {
        CihazYarimi(telefon, Simge.tel)
        CihazYarimi(bilgisayar, Simge.pc)
    }
}

@Composable
private fun CihazYarimi(h: CihazHali, simge: androidx.compose.ui.graphics.vector.ImageVector) {
    val m = Modifier.size(44.dp, 36.dp)
    Box(if (h == CihazHali.ACIK) m.background(OpusRenk.izYesil, CircleShape) else m, contentAlignment = Alignment.Center) {
        Icon(simge, null, Modifier.size(18.dp), tint = if (h == CihazHali.KAPALI) OpusRenk.textMuted else OpusRenk.yaziYesil)
        if (h == CihazHali.KISMI) Box(Modifier.align(Alignment.TopEnd).offset(x = (-9).dp, y = 8.dp).size(5.dp)
            .background(OpusRenk.durumCalisma, CircleShape))
    }
}
