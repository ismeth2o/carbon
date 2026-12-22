package com.opus.sayac.ui.ana

import com.opus.sayac.ui.kagitKart
import com.opus.sayac.ui.IkincilTus
import com.opus.sayac.ui.saatMetni
import com.opus.sayac.ui.istatistik.renkCoz
import com.opus.sayac.veri.BaglantiDurumu
import androidx.compose.animation.Crossfade
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.ListeGrubu
import com.opus.sayac.ui.sertGolge
import com.opus.sayac.ui.ListeSatiri
import com.opus.sayac.ui.SatirDegeri
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.baglam
import com.opus.sayac.ui.erisilebilirlikAyariniAc
import com.opus.sayac.ui.onPlanaGelis
import com.opus.sayac.ui.uygulamaIciEngelAcik
import com.opus.sayac.ui.uygulamaIciEngelCalismiyor
import com.opus.sayac.ui.sayacMetni
import com.opus.sayac.ui.simdi
import com.opus.sayac.ui.saniyeAkisi
import kotlinx.coroutines.flow.StateFlow
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DERS_ADI_EN_COK
import com.opus.sayac.veri.YENI_DERS_NOTU
import com.opus.sayac.veri.dersAdiTemizle
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.KocCumlesi
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.time.LocalDate
import java.time.OffsetDateTime
import com.opus.sayac.veri.PlanKartiKurali
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.gunBloklari
import com.opus.sayac.veri.yakinHaftalar
import java.time.format.DateTimeFormatter
import java.util.Locale

private val TR = Locale.forLanguageTag("tr")

/**
 * Saniyede bir tıklayan şimdi (saniye sınırına hizalı). [saat]: süren sayaç için AnaModel.simdi (tekdüze).
 * [gorunur] verilirse (UiKapsami.gorunur) uygulama ekranda değilken tıklamaz (bulgu 15; [saniyeAkisi]).
 */
@Composable
fun simdiAkisi(saat: () -> OffsetDateTime = ::simdi, gorunur: StateFlow<Boolean>? = null) = produceState(saat()) {
    saniyeAkisi(gorunur, { value = saat() })
}

/**
 * Ana sayfa (spec-T1 §5). Ekran dikeye kilitli (manifest); küçük ekranda sayfa dikey kayar (teker kendi dikey
 * sürüklemesini önce alır, sayfa yalnız teker dışında kayar).
 * [sekmeyeGit]: karolar İstatistik / Engel sekmesini açar.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AnaSayfa(k: UiKapsami, snack: SnackbarHostState, istatistigeGit: () -> Unit, engeleGit: () -> Unit) {
    val model = k.ana
    val depo = k.bag.depo
    val zaman by simdiAkisi(model::simdi, k.gorunur)
    val bugun = zaman.toLocalDate()
    // Bulgu 9: "Bugün" toplamı PC'nin mantıksal günüyle (gün PC'nin gün başlangıç saatinde döner, oturum başladığı güne).
    val gecmis by depo.pcGecmisi.collectAsState()
    val gunBas = gecmis.gunBaslangicSaati
    val toplamGun = toplamGunu(zaman, gunBas)
    val sayac by model.sayac.collectAsState()
    val molalar by model.molalar.collectAsState()
    // null: henüz okunmadı ("İlk dersini ekle" bir an görünüp kaybolmasın).
    val dersKaydi by depo.dersler.collectAsState(null as List<Ders>?)
    val dersler = dersKaydi.orEmpty()
    val dersYok = dersKaydi?.isEmpty() == true
    val oturumlar by remember(toplamGun) { depo.gununOturumlari(toplamGun) }.collectAsState(emptyList())
    val sonEsitleme by depo.sonEsitleme.collectAsState(null)
    val baglanti by k.bag.esitleme.baglanti.collectAsState()
    // 20 Aralık: eşitleme satırında gerçek neden (saat farkı / bilgisayara aktarılamayan oturum).
    val saatFarki by k.bag.esitleme.saatFarkiSn.collectAsState()
    val reddedilen by remember { depo.reddedilenOturumlar() }.collectAsState(emptyList())
    val engelDurumu by k.bag.engel.durum.collectAsState()
    // Telefonda eklenip PC'ye henüz gitmemiş engel saatleri de geçerlidir (Engel sekmesiyle aynı).
    val pcTakvimi by k.bag.engel.takvim.collectAsState()
    val yerelTakvim by k.bag.engel.yerelTakvim.collectAsState()
    val takvim = remember(pcTakvimi, yerelTakvim) { com.opus.sayac.veri.YerelTakvimKurali.ekliTakvim(pcTakvimi, yerelTakvim) }
    val gonderilmemis by produceState(emptySet<String>(), oturumlar, sonEsitleme) {
        value = depo.gonderilmemisOturumlar().map { it.uuid }.toSet()
    }
    val pc by produceState(null as com.opus.sayac.veri.PcDurumu?, sonEsitleme) { value = depo.pcDurumOnbellegi() }
    val kapanisNotu by model.kapanisNotu.collectAsState()
    val molaHakki by model.molaHakki.collectAsState()
    // Mola hakkı her eşitlemede uygulama kapsamında tazelenir (AnaModel.esitlemeleriIzle; ekran açık olmasa da).
    // Planlı saatler yalnız program önbelleğinden (eşitleme / Program sekmesi yazınca tazelenir; ağ beklenmez).
    val planSurumu by k.planSurumu.collectAsState()
    val plan by produceState(emptyList<PlanliBlok>() to emptyMap<Long, String>(), bugun, sonEsitleme, planSurumu) {
        val h = yakinHaftalar(depo, bugun)
        value = gunBloklari(h, bugun).orEmpty() to h.flatMap { it.dersler }.associate { it.id to it.ad }
    }
    // Akış şeridinin planı: mantıksal gün + ertesi günün gece kısmı.
    val akisPlani by produceState(emptyList<Pair<LocalDate, PlanliBlok>>(), toplamGun, sonEsitleme, planSurumu) {
        val h = yakinHaftalar(depo, toplamGun)
        value = listOf(toplamGun, toplamGun.plusDays(1)).flatMap { t -> gunBloklari(h, t).orEmpty().map { t to it } }
    }
    // Erişilebilirlik servisi uygulama arka plandayken açılıp kapanabilir: ekran her öne gelince yeniden okunur.
    val ctx = baglam()
    val gelis = onPlanaGelis()
    val icEngelAcik = remember(gelis) { uygulamaIciEngelAcik(ctx) }
    val icEngelCalismiyor = remember(gelis) { uygulamaIciEngelCalismiyor(ctx) }

    LaunchedEffect(dersler) { model.dersleriGordu(dersler, depo.sonSecilenDers()) }
    // Mola süresi dolunca kendiliğinden biter (çalışma molanın bittiği andan sürer).
    LaunchedEffect(zaman) { model.molaDenetle() }

    val surenSn = if (sayac.calisiyor) sayac.gecenSn(zaman) else 0L
    val oz = gunOzeti(toplamGun, pc, oturumlar, gonderilmemis, surenSn, sayac.basladi, gunBas)
    fun dersSn(d: Ders) = dersBugunSn(d.id, toplamGun, pc, oturumlar, gonderilmemis, gunBas)

    var listeAcik by rememberSaveable { mutableStateOf(false) }
    var yeniDersAcik by rememberSaveable { mutableStateOf(false) }
    val kapsam = rememberCoroutineScope()

    fun durdur() {
        // Kayıt model içinde hemen ve kalıcı yapılır; snackbar yalnız gösterim + "Geri al" (spec-T1 §6). Ekran
        // döner / sekme değişirse yalnız snackbar kapanır, kayıt etkilenmez.
        // K-TEL-2 / K-TEL-10: koç için o derste ve günde bu oturumdan ÖNCE yapılan (kayıttan önce, ekrandaki değerlerle;
        // dersBugunSn süren oturumu içermez).
        val oncekiDers = sayac.ders
        val dersOnceSn = oncekiDers?.let { runCatching { dersSn(it) }.getOrNull() } ?: 0L
        val gunOnceSn = maxOf(0L, oz.toplamSn - surenSn)
        val gunHedefSn = oz.hedefSn
        val bb = model.durdur() ?: return
        // Sözleşme "5": kaydedilen oturumun sonunda tek koç cümlesi (yerel; Claude çağrısı yok).
        val koc = bb.oturum?.let { o ->
            runCatching {
                val d = bb.onceki.ders
                val once = if (d != null && d.id == oncekiDers?.id) dersOnceSn else 0L
                val hedef = KocCumlesi.kocHedefSn(d?.planSn ?: 0L, once, bb.onceki.hedefSn())
                val gunTamam = gunHedefSn > 0 && gunOnceSn + o.netSn >= gunHedefSn
                KocSayaci.oturumSonuCumlesi(ctx, o.netSn, hedef, d?.ad, bugun, gunTamam)
            }.getOrNull()
        }
        kapsam.launch {
            val sonuc = withTimeoutOrNull(AnaModel.geriAlGosterimMs()) {
                snack.showSnackbar(
                    if (bb.oturum != null) (if (koc != null) "Oturum bitti. $koc" else "Oturum bitti") else "Sayaç durdu",
                    "Geri al",
                )
            }
            // Pencere yine de kapanmışsa (ör. ana iş parçacığı gecikti) sessiz kalınmaz: oturum kayıtlıdır.
            if (sonuc == SnackbarResult.ActionPerformed && !model.geriAl(bb)) {
                snack.showSnackbar("Geri alınamadı: oturum kaydedildi")
            }
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        // 1. Başlık 56
        Row(Modifier.fillMaxWidth().height(56.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.Center) {
                Text("Bugün", style = OpusYazi.sayfaBasligi, color = OpusRenk.textPrimary)
                Text(bugun.format(DateTimeFormatter.ofPattern("d MMMM, EEEE", TR)), style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            }
            // Koruma n/7 rozeti kullanıcı isteğiyle kaldırıldı (12 Aralık: Xiaomi'de izinler kendiliğinden düşüyor, kart
            // yalnız rahatsız ediyordu). Engelin kendisi değişmedi.
        }
        // 2. Halka 260, başlıktan 8 aşağıda
        val g = sayac.gorunum(zaman)
        // Dış halka: bugünün dersleri, her biri kendi renginde, günlük hedefe oranla (prototip); iç ince yay: bu oturum.
        val dilimler = run {
            val payda = maxOf(oz.hedefSn, oz.toplamSn, 1L).toFloat()
            dersler.mapNotNull { d ->
                val sn = dersSn(d) + if (sayac.ders?.id == d.id) surenSn else 0L
                if (sn <= 0L) null else (renkCoz(d.renk) ?: OpusRenk.durumCalisma) to sn / payda
            }
        }
        Box(Modifier.fillMaxWidth().padding(top = 8.dp), contentAlignment = Alignment.Center) {
            Halka(g, dilimler)
            Crossfade(sayac.evre == Evre.DURUYOR, animationSpec = tween(200), label = "orta") { duruyor ->
                if (duruyor && dersYok) IlkDers()
                else if (duruyor) {
                    val d = sayac.ders
                    val bilgi = if (d == null) "Listeden ders ekle"
                    else "${sayac.hedefSn() / 60} dk · bugün ${sureMetni(dersSn(d))}"
                    DersSecici(dersler, d, bilgi, sec = model::dersSec, dokun = { listeAcik = true })
                } else {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        sayac.ders?.let { Text(it.ad, style = OpusYazi.kartBasligi, color = OpusRenk.textPrimary, maxLines = 1,
                            overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 180.dp).padding(bottom = 4.dp)) }
                        Text(g.sure ?: "", style = OpusYazi.sure,
                            color = if (g.halka == HalkaTuru.DONUK) OpusRenk.textSecondary else OpusRenk.textPrimary)
                        Text(g.sureAlt ?: "", style = OpusYazi.etiket, color = OpusRenk.textSecondary,
                            modifier = Modifier.padding(top = 6.dp))
                        Text(gunlukMetni(oz), style = OpusYazi.ipucu, color = OpusRenk.textSecondary, modifier = Modifier.padding(top = 4.dp))
                    }
                }
            }
        }
        // 3. Kontrol alanı (sabit 100)
        Column(
            Modifier.fillMaxWidth().height(100.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
        ) {
            if (g.durumAd != null) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Box(Modifier.size(8.dp).background(halkaRengi(g.durumNokta ?: HalkaTuru.CALISMA), CircleShape))
                    Text(
                        buildAnnotatedString {
                            append(g.durumAd)
                            withStyle(SpanStyle(color = OpusRenk.textSecondary)) { append(" · ${g.durumEk}") }
                        },
                        style = OpusYazi.govde, color = OpusRenk.textPrimary, maxLines = 1,
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (sayac.evre == Evre.DURUYOR && dersYok) DersEkleTusu { yeniDersAcik = true }
                else g.tuslar.forEach { t ->
                    SayacTusuGorunumu(t, etkin = t != SayacTusu.BASLAT || sayac.ders != null) {
                        when (t) {
                            SayacTusu.BASLAT -> model.basla()
                            SayacTusu.DURAKLAT -> model.duraklat()
                            SayacTusu.DEVAM -> model.devam()
                            SayacTusu.MOLA -> model.molaVer()
                            SayacTusu.MOLAYI_BITIR -> model.molayiBitir()
                            SayacTusu.DURDUR -> durdur()
                        }
                    }
                }
                // Prototip: Başlat'ın yanında "Ders değiştir" (mevcut ders listesini açar).
                if (sayac.evre == Evre.DURUYOR && dersler.isNotEmpty()) {
                    IkincilTus("Ders değiştir", Modifier.height(52.dp)) { listeAcik = true }
                }
            }
        }
        // 3a. Durum şeridi (prototip): engel + eşitleme tek kartta; dokununca Engel.
        DurumSeridi(engelDurumu, baglanti,
            esitlemeSatiri(oz, baglanti, sonEsitleme, uyari = esitlemeUyarisi(saatFarki, reddedilen, zaman)), engeleGit)
        // 3a'. Mola kartı (20 Aralık): kalan mola hakkı + "Mola kullan" (sayacın Mola tuşuyla aynı).
        val mk = molaKarti(molaHakki, model.kalanMolaHakki(zaman), sayac, zaman, model.telefonKazanci(zaman) ?: 0)
        NotKarti(Simge.saat, mk.baslik, mk.metin, mk.dugme ?: "", ok = mk.dugme != null,
            tikla = if (mk.dugme != null) model::molaVer else null)
        // 3b. Yumuşak notlar (yalnız gerektiğinde): zorla durdurulan ders, ders/engel sürerken kapalı Shorts engeli.
        val an = kapanisNotu
        if (an != null && sayac.evre == Evre.DURAKLATILDI) {
            NotKarti(Simge.bilgi, "Sayaç durdu", kapanisNotuMetni(an), "Tamam", ok = false, tikla = model::kapanisNotunuKapat)
        }
        if (shortsUyarisiGorunur(sayac.calisiyor, engelDurumu, icEngelAcik && !icEngelCalismiyor)) {
            NotKarti(
                Simge.kalkan, shortsUyarisiBasligi(icEngelCalismiyor), shortsUyarisiMetni(sayac.calisiyor, icEngelCalismiyor),
                "Aç", ok = true,
            ) {
                erisilebilirlikAyariniAc(ctx)
            }
        }
        // 3c. Planlı saat kartı (ders durmuşken): şimdiki / sıradaki blok ya da az önce geçen ve çalışılmamış blok.
        if (sayac.evre == Evre.DURUYOR) {
            val pk = PlanKartiKurali.karar(bugun, plan.first, zaman.toLocalDateTime()) { id ->
                dersler.firstOrNull { it.id == id }?.let(::dersSn) ?: 0L
            }
            if (pk != null) {
                val d = dersler.firstOrNull { it.id == pk.gb.blok.dersId }
                val secili = d != null && sayac.ders?.id == d.id
                NotKarti(
                    Simge.saat, PlanKartiKurali.baslik(pk, d?.ad ?: plan.second[pk.gb.blok.dersId] ?: "Ders"), PlanKartiKurali.metin(pk),
                    deger = when { d == null -> ""; secili -> "Başla"; else -> "Seç" }, ok = d != null,
                    tikla = if (d == null) null else ({ if (secili) model.basla() else model.dersSec(d) }),
                )
            }
        }
        // 3d. Saatli engel: pencere sürüyor ya da 24 saat içinde açılacak (ör. "Saatli engel 17:00'de açılacak").
        com.opus.sayac.veri.TakvimKurali.durumMetni(takvim, k.bag.engel.guvenliSimdi().toEpochSecond())?.let { m ->
            NotKarti(Simge.kalkan, "Saatli engel", m, "", ok = true, tikla = engeleGit)
        }
        com.opus.sayac.ui.engel.BaglantiEngeliSatiri(k, Modifier.padding(bottom = 8.dp))   // A6: bağlantı koptu = engel sürer
        // 4. Bugünün akışı
        val surenAralik = sayac.acikBasi?.let { listOf(Aralik(it, zaman)) }.orEmpty()
        val suremMola = sayac.molaBasi?.let { listOf(Aralik(it, zaman)) }.orEmpty()
        val oturumAraliklari = oturumlar.flatMap { o -> o.araliklar.map { it to o.dersId } }
        // Süren ders başladığı güne sayılır (toplamla aynı kural): 04:00'ü aşan ders yeni günün şeridine girmez.
        val surenBugunun = sayac.basladi?.let { toplamGunu(it, gunBas) == toplamGun } ?: true
        val surenler = if (!surenBugunun) emptyList()
        else (sayac.araliklar.takeIf { sayac.calisiyor }.orEmpty() + surenAralik).map { it to sayac.ders?.id }
        val hepsi = oturumAraliklari + surenler
        // Saatli engel pencereleri (prototip: akış şeridinin altında); acil hakla kalktıysa kesik gri.
        val engelAn = k.bag.engel.guvenliSimdi().toEpochSecond()
        val pencereler = com.opus.sayac.veri.TakvimKurali.etkin(takvim?.surumler.orEmpty(), engelAn)
        fun gununku(t: LocalDate) = pencereler.filter { it.gun == t.dayOfWeek.value - 1 }.map { it.bas to it.bit }
        // Acil hak yalnız takvimin o günkü pencerelerini kaldırır: şeritteki ertesi günün penceresi kapalı sayılmaz.
        val kalkanGun = com.opus.sayac.veri.AcilKurali.run { if (bugunKalkti(takvim, engelAn)) bugun(takvim, engelAn) else null }
        AkisKarti(
            akisSeridi(toplamGun, hepsi.map { it.first }, molalar + suremMola, zaman, hepsi.map { it.second }, akisPlani, gunBas),
            oz.toplamSn, saatMetni(zaman), dersler,
            seritPencereleri(gununku(toplamGun), gununku(toplamGun.plusDays(1)), gunBas,
                bugunKalkti = kalkanGun == toplamGun, yarinKalkti = kalkanGun == toplamGun.plusDays(1)),
        )
        // 5. İki karo (prototip): Bugün / hedef · Shorts denemesi (dürtü günlüğü). Engel durumu yukarıdaki şeritte.
        Row(Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Karo(Simge.hedef, "Bugün", Modifier.weight(1f), istatistigeGit) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Text(sureMetni(oz.toplamSn), style = OpusYazi.karoDegeri, color = OpusRenk.textPrimary)
                    if (oz.hedefSn > 0) Text(" / ${sureMetni(oz.hedefSn)}", style = OpusYazi.tarih,
                        color = OpusRenk.textSecondary, modifier = Modifier.padding(bottom = 2.dp))
                }
                val oran = if (oz.hedefSn > 0) (oz.toplamSn.toFloat() / oz.hedefSn).coerceIn(0f, 1f) else 0f
                Box(Modifier.fillMaxWidth().height(4.dp).clip(CircleShape).background(OpusRenk.bgSelected)) {
                    Box(Modifier.fillMaxWidth(oran).fillMaxHeight().background(OpusRenk.durumCalisma))
                }
            }
            ShortsKarosu(bugun, Modifier.weight(1f), istatistigeGit)
        }
        // 6. Seri ve direnç (prototip: en altta; PC serisi + bugün derse dönülen dürtüler): ui/ana/DirencKarti.kt
        DirencKarti(bugun, pc?.seri)
    }

    if (listeAcik) {
        val durum = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { listeAcik = false }, sheetState = durum, shape = OpusSekil.altSayfa,
            containerColor = OpusRenk.bgSidebar, scrimColor = OpusRenk.perde,
            dragHandle = { Box(Modifier.padding(top = 16.dp, bottom = 12.dp).size(32.dp, 4.dp).background(OpusRenk.textMuted, RoundedCornerShape(2.dp))) },
        ) {
            DersListesi(dersler, sayac.ders, ::dersSn,
                sec = { model.dersSec(it); listeAcik = false },
                yeni = { listeAcik = false; yeniDersAcik = true })
        }
    }
    if (yeniDersAcik) YeniDersPenceresi(kapat = { yeniDersAcik = false }) { ad, dk ->
        model.dersEkle(ad, OpusRenk.YENI_DERS_HEX, dk * 60L)
        yeniDersAcik = false
    }
}

fun halkaRengi(t: HalkaTuru): Color = when (t) {
    HalkaTuru.BOS -> OpusRenk.border
    HalkaTuru.CALISMA -> OpusRenk.durumCalisma
    HalkaTuru.DONUK -> OpusRenk.textSecondary
    HalkaTuru.MOLA -> OpusRenk.durumMola
}

/**
 * Halka 260×260 (Kâğıt prototipi): dış kalın halka (14 dp) bugünün dersleri, her biri kendi renginde ve günlük hedefe
 * oranla, saat 12'den saat yönüne; içteki ince yay (4 dp) bu oturumun hedefi, hedef aşılınca aynı izde amber ikinci tur.
 */
@Composable
private fun Halka(g: SayacGorunumu, dilimler: List<Pair<Color, Float>>) {
    val oran by animateFloatAsState(g.oran, tween(250), label = "oran")
    val asim by animateFloatAsState(g.asimOrani, tween(250), label = "asim")
    val renk by animateColorAsState(halkaRengi(g.halka), tween(250), label = "renk")
    Canvas(Modifier.size(260.dp)) {
        val k = 14.dp.toPx()
        val ust = Offset(k / 2, k / 2)
        val boyut = Size(size.width - k, size.height - k)
        drawArc(OpusRenk.halkaIzi, 0f, 360f, false, ust, boyut, style = Stroke(k))
        var bas = -90f
        dilimler.forEach { (r, pay) ->
            val aci = (360f * pay).coerceAtMost(270f - bas)
            if (aci > 0f) drawArc(r, bas, aci, false, ust, boyut, style = Stroke(k))
            bas += aci
        }
        val ic = k + 7.dp.toPx()
        val icUst = Offset(ic, ic)
        val icBoyut = Size(size.width - 2 * ic, size.height - 2 * ic)
        val ince = Stroke(4.dp.toPx(), cap = StrokeCap.Round)
        if (oran > 0f) {
            drawArc(OpusRenk.halkaIzi, 0f, 360f, false, icUst, icBoyut, style = Stroke(4.dp.toPx()))
            drawArc(renk, -90f, 360f * oran, false, icUst, icBoyut, style = ince)
        }
        if (asim > 0f) drawArc(OpusRenk.durumAsim, -90f, 360f * asim, false, icUst, icBoyut, style = ince)
    }
}

/** Halkanın ortasındaki "Bugün 2 sa 10 dk / 4 sa" satırı. */
fun gunlukMetni(oz: GunOzeti): String =
    if (oz.hedefSn > 0) "Bugün ${sureMetni(oz.toplamSn)} / ${sureMetni(oz.hedefSn)}" else "Bugün ${sureMetni(oz.toplamSn)}"

/**
 * Durum şeridi (prototip `okstrip` / `pending` / `graystrip`): engel açık ve bilgisayara bağlıysa açık yeşil, bilgisayara
 * ulaşılamıyorsa amber, engel kapalıysa gri. Yalnız gösterim; dokununca Engel sekmesi.
 */
@Composable
private fun DurumSeridi(engel: EngelDurumu, baglanti: BaglantiDurumu, esitleme: String, tikla: () -> Unit) {
    val (deger, alt) = engelKarosu(engel)
    val acik = engel is EngelDurumu.Hazir && engel.acik
    val ulasilamiyor = baglanti is BaglantiDurumu.Ulasilamiyor
    val (zemin, nokta) = when {
        ulasilamiyor -> OpusRenk.izAmber to OpusRenk.durumAsim
        acik -> OpusRenk.okSerit to OpusRenk.yaziYesil
        else -> OpusRenk.griSerit to OpusRenk.textSecondary
    }
    var m = Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 8.dp).clip(OpusSekil.serit).background(zemin)
    if (ulasilamiyor) m = m.border(1.5.dp, OpusRenk.durumAsim, OpusSekil.serit)
    Row(
        m.clickable(role = Role.Button, onClick = tikla).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(Modifier.size(8.dp).background(nokta, CircleShape))
        Column(Modifier.weight(1f)) {
            Text("Site engeli ${deger.replaceFirstChar { it.lowercase(TR) }} · $alt", style = OpusYazi.etiket, color = OpusRenk.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(esitleme, style = OpusYazi.ipucu, color = OpusRenk.textSecondary, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/**
 * Sayaç tuşları: görünür 44 / dokunma 48; Başlat 52 × ≥168. Kâğıt dili: Başlat ve Devam kobalt (beyaz yazı, koyu kobalt
 * sert gölge), diğerleri kâğıt zemin + 1,5 dp mürekkep kenar; Molayı bitir açık camgöbeği.
 */
@Composable
private fun SayacTusuGorunumu(t: SayacTusu, etkin: Boolean, tikla: () -> Unit) {
    data class Tus(val ad: String, val simge: ImageVector, val simgeRengi: Color, val zemin: Color, val yazi: Color, val kobalt: Boolean)
    val tus = when (t) {
        SayacTusu.BASLAT -> Tus("Başlat", Simge.oynat, OpusRenk.kagitYazi, OpusRenk.accentBtn, OpusRenk.kagitYazi, true)
        SayacTusu.DEVAM -> Tus("Devam", Simge.oynat, OpusRenk.kagitYazi, OpusRenk.accentBtn, OpusRenk.kagitYazi, true)
        SayacTusu.DURAKLAT -> Tus("Duraklat", Simge.durakla, OpusRenk.textPrimary, OpusRenk.bgSidebar, OpusRenk.textPrimary, false)
        SayacTusu.MOLA -> Tus("Mola", Simge.fincan, OpusRenk.yaziMola, OpusRenk.bgSidebar, OpusRenk.textPrimary, false)
        SayacTusu.MOLAYI_BITIR -> Tus("Molayı bitir", Simge.oynat, OpusRenk.yaziMola, OpusRenk.izMola, OpusRenk.textPrimary, false)
        SayacTusu.DURDUR -> Tus("Durdur", Simge.durdur, OpusRenk.danger, OpusRenk.bgSidebar, OpusRenk.textPrimary, false)
    }
    val basla = t == SayacTusu.BASLAT
    Box(Modifier.heightIn(min = 48.dp).clickable(enabled = etkin, role = Role.Button, onClick = tikla), contentAlignment = Alignment.Center) {
        var m = Modifier.height(if (basla) 52.dp else 44.dp)
        if (tus.kobalt && etkin) m = m.sertGolge(OpusSekil.tus, OpusRenk.kobaltGolge)
        m = m.clip(OpusSekil.tus).background(if (tus.kobalt && !etkin) OpusRenk.fill else tus.zemin)
        if (!tus.kobalt || !etkin) m = m.border(1.5.dp, if (etkin) OpusRenk.textPrimary else OpusRenk.textMuted, OpusSekil.tus)
        if (basla) m = m.widthIn(min = 168.dp)
        Row(
            m.padding(start = 14.dp, end = 16.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
        ) {
            Icon(tus.simge, null, Modifier.size(16.dp), tint = if (etkin) tus.simgeRengi else OpusRenk.textMuted)
            Text(tus.ad, style = if (basla) OpusYazi.basla else OpusYazi.tus, color = if (etkin) tus.yazi else OpusRenk.textMuted)
        }
    }
}

/** "Shorts denemesi" karosu (prototip): bugün dürtü kartına düşen deneme sayısı ve derse dönülenler (dürtü günlüğü). */
@Composable
private fun ShortsKarosu(bugun: java.time.LocalDate, modifier: Modifier, tikla: () -> Unit) {
    val ctx = baglam()
    val gunluk = remember { runCatching { (ctx.applicationContext as? com.opus.sayac.OpusUygulama)?.durtuler }.getOrNull() }
    val surum by (gunluk?.surum ?: kotlinx.coroutines.flow.MutableStateFlow(0)).collectAsState()
    val (n, donen) = remember(surum, bugun) {
        val l = gunluk?.let { runCatching { it.gunun(bugun) }.getOrNull() }.orEmpty()
        l.size to DurtuKartKurali.bugunDerseDonen(l)
    }
    Karo(Simge.kalkan, "Shorts denemesi", modifier, tikla) {
        Text("$n", style = OpusYazi.karoDegeri, color = OpusRenk.textPrimary)
        Text(if (n == 0) "Bugün hiç denenmedi" else "$donen derse döndü", style = OpusYazi.ipucu, color = OpusRenk.textSecondary, maxLines = 1)
    }
}

/** Ana sayfa notu: Engel sekmesindeki uygulama içi engel kartıyla aynı liste satırı; dokununca [tikla]. */
@Composable
private fun NotKarti(simge: ImageVector, baslik: String, metin: String, deger: String, ok: Boolean, tikla: (() -> Unit)?) {
    Box(Modifier.padding(bottom = 8.dp)) {
        ListeGrubu {
            ListeSatiri(
                ad = baslik, simge = simge,
                alt = { Text(metin, style = OpusYazi.tarih, color = OpusRenk.textSecondary) },
                tikla = tikla,
            ) { SatirDegeri(deger, ok = ok) }
        }
    }
}

@Composable
private fun Karo(simge: ImageVector, etiket: String, modifier: Modifier, tikla: () -> Unit, icerik: @Composable () -> Unit) {
    Column(
        modifier.height(88.dp).kagitKart().clickable(role = Role.Button, onClick = tikla)
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Icon(simge, null, Modifier.size(16.dp), tint = OpusRenk.textSecondary)
            Text(etiket, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
        }
        icerik()
    }
}

/** Alt sayfa "Ders seç" (spec-T1 §8, T1·4). */
@Composable
private fun DersListesi(dersler: List<Ders>, secili: Ders?, dersSn: (Ders) -> Long, sec: (Ders) -> Unit, yeni: () -> Unit) {
    Column(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 28.dp)) {
        Text("Ders seç", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary, modifier = Modifier.padding(bottom = 4.dp))
        LazyColumn(Modifier.heightIn(max = 480.dp)) {
            items(dersler, key = { it.id }) { d ->
                val s = d.id == secili?.id
                var m = Modifier.fillMaxWidth().height(56.dp)
                if (s) m = m.clip(OpusSekil.tus).background(OpusRenk.bgSelected)
                Row(
                    m.clickable(role = Role.Button) { sec(d) }.padding(horizontal = if (s) 12.dp else 4.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Text(d.ad, style = OpusYazi.tekerKomsu, color = OpusRenk.textPrimary, modifier = Modifier.weight(1f),
                        maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(sureMetni(dersSn(d)), style = OpusYazi.tarih, color = OpusRenk.textSecondary)
                    if (s) Icon(Simge.tik, "Seçili", Modifier.size(20.dp), tint = OpusRenk.yaziYesil)
                }
            }
            item {
                Row(
                    Modifier.fillMaxWidth().height(56.dp).clickable(role = Role.Button, onClick = yeni).padding(horizontal = 4.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Icon(Simge.arti, null, Modifier.size(20.dp), tint = OpusRenk.textSecondary)
                    Text("Yeni ders", style = OpusYazi.tekerKomsu, color = OpusRenk.textSecondary)
                }
            }
        }
    }
}

/**
 * "+ Yeni ders": ad + hedef dakika. Ders yerel eklenir; sonraki eşitlemede bilgisayarda da oluşturulur (aynı adlı ders
 * varsa o kullanılır). Ad bilgisayarın kuralıyla temizlenir ([dersAdiTemizle]).
 */
@Composable
private fun YeniDersPenceresi(kapat: () -> Unit, ekle: (String, Int) -> Unit) {
    var ad by rememberSaveable { mutableStateOf("") }
    var dk by rememberSaveable { mutableStateOf("50") }
    val dakika = dk.toIntOrNull()?.takeIf { it in 1..600 }
    val temizAd = dersAdiTemizle(ad)
    val gecerli = temizAd != null && dakika != null
    val renkler = OutlinedTextFieldDefaults.colors(
        focusedBorderColor = OpusRenk.durumCalisma, unfocusedBorderColor = OpusRenk.border,
        focusedLabelColor = OpusRenk.yaziYesil, unfocusedLabelColor = OpusRenk.textSecondary,
        cursorColor = OpusRenk.durumCalisma,
    )
    AlertDialog(
        onDismissRequest = kapat, containerColor = OpusRenk.bgSidebar, shape = OpusSekil.kart,
        title = { Text("Yeni ders", style = OpusYazi.altBaslik, color = OpusRenk.textPrimary) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedTextField(ad, { ad = it.take(DERS_ADI_EN_COK) }, label = { Text("Ders adı") }, singleLine = true,
                    colors = renkler, shape = OpusSekil.tus)
                OutlinedTextField(dk, { dk = it.filter(Char::isDigit).take(3) }, label = { Text("Hedef (dk)") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), colors = renkler, shape = OpusSekil.tus)
                Text(YENI_DERS_NOTU, style = OpusYazi.tarih, color = OpusRenk.textSecondary)
            }
        },
        confirmButton = {
            TextButton({ if (gecerli) ekle(temizAd, dakika!!) }, enabled = gecerli) {
                Text("Ekle", style = OpusYazi.tus, color = if (gecerli) OpusRenk.yaziYesil else OpusRenk.textMuted)
            }
        },
        dismissButton = { TextButton(kapat) { Text("Vazgeç", style = OpusYazi.tus, color = OpusRenk.textSecondary) } },
    )
}
