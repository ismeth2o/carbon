package com.opus.sayac.ui.ayarlar

import androidx.compose.foundation.background
import androidx.activity.ComponentActivity
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.selection.selectable
import androidx.compose.ui.draw.clip
import com.opus.sayac.ui.sertGolge
import com.opus.sayac.ui.tema.TemaSecimi
import com.opus.sayac.ui.tema.TemaTercihi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.Anahtar
import com.opus.sayac.ui.Ayrac
import com.opus.sayac.ui.BolumBasligi
import com.opus.sayac.ui.Bosluk
import com.opus.sayac.ui.GecmisYenileme
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.ListeSatiri
import com.opus.sayac.ui.Nokta
import com.opus.sayac.ui.SatirDegeri
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.UstCubuk
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.engel.engelAyarMetni
import com.opus.sayac.ui.onPlanaGelis
import com.opus.sayac.ui.ozelDnsAcik
import com.opus.sayac.ui.ozelDnsAyariniAc
import com.opus.sayac.ui.pilAyariniAc
import com.opus.sayac.ui.pilKisitlamasiz
import com.opus.sayac.ui.saatMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.ui.vpnIzniIsteyici
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.EngelDurumu

/** Bilgisayar satırının alt yazısı ve noktası (spec-T2 §4). Saf: birim testli. */
fun pcDurumMetni(d: BaglantiDurumu, esitlemeAcik: Boolean): Pair<String, Boolean> = when {
    !esitlemeAcik -> "Eşitleme kapalı" to true
    d is BaglantiDurumu.Bagli -> "Bağlı · aynı Wi-Fi" to false
    d is BaglantiDurumu.Esitleniyor -> "Eşitleniyor…" to false
    d is BaglantiDurumu.Ulasilamiyor -> (d.sonEsitleme?.let { "Ulaşılamıyor · son ${saatMetni(it)}" } ?: "Ulaşılamıyor") to true
    else -> "Eşli değil" to true
}

fun pcAdi(d: BaglantiDurumu): String? = when (d) {
    is BaglantiDurumu.Bagli -> d.pcAdi
    is BaglantiDurumu.Esitleniyor -> d.pcAdi
    is BaglantiDurumu.Ulasilamiyor -> d.pcAdi
    BaglantiDurumu.Eslesmemis -> null
}

/** Ayarlar (spec-T2 §4): Bilgisayar · Telefonda engel · Hakkında. */
@Composable
fun AyarlarSayfasi(k: UiKapsami, eslestirmeyiAc: () -> Unit, engeleGit: () -> Unit) {
    val ctx = baglam()
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    val esitlemeAcik by k.tercih.esitlemeAcik.collectAsState()
    val hatirlatmaAcik by k.tercih.hatirlatmaAcik.collectAsState()
    val pcDersiGoster by k.tercih.pcDersiGoster.collectAsState()
    val engelDurumu by k.bag.engel.durum.collectAsState()
    var izinSonucu by remember { mutableIntStateOf(0) }
    val gelis = onPlanaGelis()
    // Sistem durumları her öne gelişte ve VPN izin penceresi kapanınca yeniden okunur.
    val (vpnIzni, dnsAcik, pilSerbest) = remember(gelis, izinSonucu, engelDurumu) {
        Triple(k.bag.engel.izinVar(), ozelDnsAcik(ctx), pilKisitlamasiz(ctx))
    }
    val izinIste = vpnIzniIsteyici(k.bag.engel) { izinSonucu++ }
    var sayfa by remember { mutableStateOf<String?>(null) }
    val surum = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull() ?: "" }

    Column(Modifier.fillMaxSize()) {
        UstCubuk("Ayarlar")
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            BolumBasligi("Bilgisayar")
            ListeGrubu {
                val ad = pcAdi(baglanti)
                if (ad == null) {
                    ListeSatiri("Bilgisayarı eşle", Simge.baglanti, tikla = eslestirmeyiAc) { SatirDegeri("", ok = true) }
                } else {
                    val (metin, bos) = pcDurumMetni(baglanti, esitlemeAcik)
                    ListeSatiri(ad, yukseklik = 72.dp, bas = { PcKutusu() }, alt = {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Nokta(if (bos) OpusRenk.textSecondary else OpusRenk.durumCalisma, bos)
                            Text(metin, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                        }
                    }) {}
                    Ayrac()
                    ListeSatiri("Yeniden eşleştir", Simge.baglanti, tikla = eslestirmeyiAc) { SatirDegeri("", ok = true) }
                    Ayrac()
                    ListeSatiri("Wi-Fi'da eşitle", Simge.wifi, acik = esitlemeAcik, tikla = { k.tercih.esitlemeAcikYaz(!esitlemeAcik) }) {
                        Anahtar(esitlemeAcik, degis = null)
                    }
                    Ayrac()
                    // Sözleşme "7": PC'de ders sürerken kilit ekranında salt okunur bildirim (varsayılan açık).
                    ListeSatiri("PC dersini telefonda göster", Simge.pc, acik = pcDersiGoster,
                        alt = { Text("Bilgisayarda ders sürerken adı ve süresi bildirimde", style = OpusYazi.tarih, color = OpusRenk.textSecondary) },
                        yukseklik = 64.dp, tikla = { k.tercih.pcDersiGosterYaz(!pcDersiGoster) }) {
                        Anahtar(pcDersiGoster, degis = null)
                    }
                    Ayrac()
                    val yenileme by k.gecmisYenileme.collectAsState()
                    val gecmis by k.bag.depo.pcGecmisi.collectAsState()
                    ListeSatiri("Geçmişi yenile", Simge.yenile,
                        tikla = if (esitlemeAcik && yenileme != GecmisYenileme.Suruyor) k::gecmisiYenile else null) {
                        when (yenileme) {
                            GecmisYenileme.Suruyor -> SatirDegeri("Yenileniyor…")
                            GecmisYenileme.Olmadi -> SatirDegeri("Olmadı", OpusRenk.durumAsim)
                            else -> SatirDegeri(gecmis.sonAlindi?.let { "${gecmis.gunler.size} gün · ${saatMetni(it)}" } ?: "")
                        }
                    }
                }
            }

            BolumBasligi("Planlı saatler")
            ListeGrubu {
                ListeSatiri("Ders saatinden önce hatırlat", Simge.saat, acik = hatirlatmaAcik,
                    alt = { Text("Planlı saatten ~15 dk önce nazik bir bildirim", style = OpusYazi.tarih, color = OpusRenk.textSecondary) },
                    yukseklik = 64.dp, tikla = { k.tercih.hatirlatmaAcikYaz(!hatirlatmaAcik) }) {
                    Anahtar(hatirlatmaAcik, degis = null)
                }
            }

            BolumBasligi("Telefonda engel")
            ListeGrubu {
                ListeSatiri("Engel", Simge.kalkan, tikla = engeleGit) {
                    val hazir = engelDurumu is EngelDurumu.Hazir
                    SatirDegeri(engelAyarMetni(engelDurumu), nokta = if (hazir) null else OpusRenk.durumAsim, ok = true)
                }
                Ayrac()
                ListeSatiri("VPN izni", Simge.vpn, tikla = if (vpnIzni) null else izinIste) {
                    if (vpnIzni) SatirDegeri("Verildi", OpusRenk.durumCalisma) else SatirDegeri("Gerekli", OpusRenk.durumAsim, ok = true)
                }
                Ayrac()
                ListeSatiri("Özel DNS", Simge.dns, tikla = { ozelDnsAyariniAc(ctx) }) {
                    if (dnsAcik) SatirDegeri("Açık", OpusRenk.durumAsim, ok = true) else SatirDegeri("Kapalı", OpusRenk.durumCalisma)
                }
                Ayrac()
                ListeSatiri("Pil kısıtlaması", Simge.pil, tikla = { pilAyariniAc(ctx) }) {
                    if (pilSerbest) SatirDegeri("Kısıtlamasız", ok = true) else SatirDegeri("Kısıtlı", OpusRenk.durumAsim, ok = true)
                }
            }
            if (dnsAcik) {
                Text("Özel DNS açıkken telefonda engel atlanır", style = OpusYazi.tarih, color = OpusRenk.yaziAmber,
                    modifier = Modifier.padding(horizontal = 4.dp))
            }

            BolumBasligi("Görünüm")
            ListeGrubu {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Tema", style = OpusYazi.govde, color = OpusRenk.textPrimary)
                    TemaSecici(TemaTercihi.oku(ctx)) { secim -> (ctx as? ComponentActivity)?.let { TemaTercihi.degistir(it, secim) } }
                    Text("Sistem: telefonun karanlık modunu izler", style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                }
            }

            BolumBasligi("Uygulama")
            ListeGrubu {
                ListeSatiri("Uygulama rehberi", Simge.bilgi, tikla = { sayfa = "rehber" }) { SatirDegeri("", ok = true) }
                Ayrac()
                ListeSatiri("Açık kaynak lisansları", Simge.bilgi, tikla = { sayfa = "lisans" }) { SatirDegeri("", ok = true) }
                Ayrac()
                ListeSatiri("Hakkında", Simge.bilgi) { SatirDegeri("Sürüm $surum") }
                Ayrac()
                ListeSatiri("Sürümü güncelle", Simge.yenile, tikla = { sayfa = "guncelle" }) { SatirDegeri("", ok = true) }
            }
            Bosluk(12.dp)
        }
    }
    when (sayfa) {
        "rehber" -> RehberSayfasi { sayfa = null }
        "lisans" -> LisanslarSayfasi { sayfa = null }
        "guncelle" -> GuncellemeSayfasi(surum, ac = { guncellemeSayfasiniAc(ctx) }) { sayfa = null }
    }
}

/** Aydınlık · Karanlık · Sistem: üç parçalı seçici (prototipteki çip izi). Yalnız görünümü değiştirir. */
@Composable
private fun TemaSecici(secili: TemaSecimi, sec: (TemaSecimi) -> Unit) {
    Row(
        Modifier.fillMaxWidth().background(OpusRenk.fill, RoundedCornerShape(10.dp)).padding(3.dp),
        horizontalArrangement = Arrangement.spacedBy(3.dp),
    ) {
        TemaSecimi.entries.forEach { t ->
            val acik = t == secili
            Box(
                Modifier.weight(1f).height(40.dp)
                    .then(if (acik) Modifier.sertGolge(RoundedCornerShape(8.dp), dx = 1.dp, dy = 2.dp) else Modifier)
                    .clip(RoundedCornerShape(8.dp))
                    .background(if (acik) OpusRenk.bgSidebar else OpusRenk.fill)
                    .then(if (acik) Modifier.border(1.5.dp, OpusRenk.textPrimary, RoundedCornerShape(8.dp)) else Modifier)
                    .selectable(selected = acik, role = Role.RadioButton) { sec(t) },
                contentAlignment = Alignment.Center,
            ) {
                Text(t.ad, style = OpusYazi.tus, color = if (acik) OpusRenk.textPrimary else OpusRenk.textSecondary)
            }
        }
    }
}

/** Bilgisayar satırının 40×40 simge kutusu (r12, fill). */
@Composable
private fun PcKutusu() {
    Box(Modifier.size(40.dp).background(OpusRenk.fill, RoundedCornerShape(12.dp)), contentAlignment = Alignment.Center) {
        Icon(Simge.pc, null, Modifier.size(20.dp), tint = OpusRenk.textPrimary)
    }
}
