package com.opus.sayac.ui

import android.content.Context
import android.os.Build
import android.util.Log
import com.opus.sayac.OpusUygulama
import com.opus.sayac.arkaplan.AgDonusDinleyici
import com.opus.sayac.arkaplan.HizliEsitleme
import com.opus.sayac.ui.bildirim.MolaHatirlatici
import com.opus.sayac.ui.bildirim.OdakHatirlatici
import com.opus.sayac.ui.bildirim.PcDersiYansitici
import com.opus.sayac.ui.bildirim.PlanliHatirlatici
import com.opus.sayac.ui.bildirim.SayacYansitici
import android.os.SystemClock
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.SayacSaatleri
import com.opus.sayac.ui.esle.EsleEvre
import com.opus.sayac.ui.esle.EslestirmeModel
import com.opus.sayac.ui.esle.cihazAdi
import com.opus.sayac.ui.program.ProgramModel
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.KapanisGecmisi
import com.opus.sayac.veri.YerelDepo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.EngelDurumu
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.runningFold
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import com.opus.sayac.veri.gunlukle
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit

enum class GecmisYenileme { Bos, Suruyor, Tamam, Olmadi }

/** ui'nin kullandığı veri/ arayüzleri (somutları OpusUygulama bağlar). */
class Bagimliliklar(
    val depo: YerelDepo,
    val esitleme: EsitlemeIstemcisi,
    val engel: EngelDenetleyici,
    /** Süreç kapanış geçmişi (zorla durdurulan dersin duraklatılması); sahte ve gösterimde yok. */
    val kapanislar: KapanisGecmisi = KapanisGecmisi.Yok,
)

/** Saniyeye kesilmiş şimdiki zaman: PC ISO-8601 çözümleyicisi kesirli saniye beklemez. */
fun simdi(): OffsetDateTime = OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS)

/** [MonotonSaat] çapasının kalıcı yeri (uygulamanın kendi tercih dosyası; açılış sayacıyla birlikte). */
private class TercihCapaDeposu(private val baglam: Context) : CapaDeposu {
    private val t by lazy { baglam.getSharedPreferences("sayac_capasi", Context.MODE_PRIVATE) }
    override fun acilis(): Int =
        runCatching { android.provider.Settings.Global.getInt(baglam.contentResolver, android.provider.Settings.Global.BOOT_COUNT) }
            .getOrDefault(-1)
    override fun oku(): CapaKaydi? = runCatching {
        if (!t.contains("d")) null else CapaKaydi(t.getLong("d", 0), t.getLong("g", 0), t.getInt("a", -2), t.getString("u", null))
    }.getOrNull()
    /**
     * Tur 3, B5: eşzamanlı `commit` (MIUI süreci `apply`'dan hemen sonra öldürse de çapa diske iner), ana iş parçacığını
     * bekletmemek için tek iş parçacıklı sıralı yürütücüde (yazım sırası korunur). Çapa dersin kimliğini taşır: diske
     * inmeden süreç ölürse geri yükleme başka dersin çapasını değil, yeniden çapalamayı seçer.
     */
    override fun yaz(k: CapaKaydi) {
        yazici.execute {
            runCatching {
                val e = t.edit().putLong("d", k.duvarMs).putLong("g", k.gecenMs).putInt("a", k.acilis)
                if (k.ders == null) e.remove("u") else e.putString("u", k.ders)
                e.commit()
            }
        }
    }
    private val yazici = java.util.concurrent.Executors.newSingleThreadExecutor { r -> Thread(r, "carbon-capa").apply { isDaemon = true } }
}

/** ui tercihleri (kalıcı yeri YerelDepo; ag/ de oradan okur). */
interface UiTercihleri {
    /** Wi-Fi eşitlemesi açık mı (Ayarlar anahtarı). Kapalıyken eşitleme çağrısı yapılmaz. */
    val esitlemeAcik: StateFlow<Boolean>
    fun esitlemeAcikYaz(acik: Boolean)
    /** Planlı saat hatırlatmaları (Ayarlar anahtarı; varsayılan açık). */
    val hatirlatmaAcik: StateFlow<Boolean> get() = BellekTercihleri.ACIK
    fun hatirlatmaAcikYaz(acik: Boolean) {}
    /** "PC dersini telefonda göster" (Ayarlar anahtarı; varsayılan açık). */
    val pcDersiGoster: StateFlow<Boolean> get() = BellekTercihleri.ACIK
    fun pcDersiGosterYaz(acik: Boolean) {}
}

class BellekTercihleri(baslangic: Boolean = true) : UiTercihleri {
    private val _acik = MutableStateFlow(baslangic)
    override val esitlemeAcik: StateFlow<Boolean> = _acik.asStateFlow()
    override fun esitlemeAcikYaz(acik: Boolean) { _acik.value = acik }

    internal companion object {
        val ACIK: StateFlow<Boolean> = MutableStateFlow(true).asStateFlow()
    }
}

/** Tercihler YerelDepo'da (uygulama kapanıp açılınca korunur). */
class DepoTercihleri(private val depo: YerelDepo) : UiTercihleri {
    override val esitlemeAcik: StateFlow<Boolean> get() = depo.esitlemeAcik
    override fun esitlemeAcikYaz(acik: Boolean) = depo.esitlemeAcikYaz(acik)
    override val hatirlatmaAcik: StateFlow<Boolean> get() = depo.hatirlatmaAcik
    override fun hatirlatmaAcikYaz(acik: Boolean) = depo.hatirlatmaAcikYaz(acik)
    override val pcDersiGoster: StateFlow<Boolean> get() = depo.pcDersiGoster
    override fun pcDersiGosterYaz(acik: Boolean) = depo.pcDersiGosterYaz(acik)
}

/**
 * Uygulama ömrü boyunca yaşayan ui durumu (etkinlik yeniden oluşunca sayaç sıfırlanmasın diye).
 * Yalnız uygulama bağlamı tutulur.
 */
class UiKapsami(val bag: Bagimliliklar, val tercih: UiTercihleri, uyg: Context? = null) {
    // B6: yakalanmamış istisna süreci çökertmez (yalnız türü günlüğe; içerik/sayı yazılmaz).
    val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate +
        kapsamHataIsleyici { Log.w("Carbon", "Uygulama kapsamında yakalanmamış hata: ${it.javaClass.simpleName}") })
    /** Sözleşme "2": her eşitleme denemesinden sonra sonraki hızlı eşitleme kurulur (uygulama bağlamı varsa). */
    private val hizliBaglam: Context? = uyg?.applicationContext
    private val esitlemeSonrasi: suspend (Boolean?) -> Unit = { sonuc ->
        hizliBaglam?.let { HizliEsitleme.planla(it, sonuc = sonuc) }
    }
    val esitleyici = Esitleyici(bag, tercih, sonra = esitlemeSonrasi)
    /**
     * Çapa duvar saatinden değil engelin güvenli saatinden alınır: saat geri alınıp ders başlatılsa ya da ders
     * sürerken uygulama zorla durdurulup saat değiştirilse de (geri yüklemede yeniden çapalanır) süre şişmez.
     * G15 K11: çapa [EngelDenetleyici.sayacSimdi] (PC ya da telefon saati geri alınınca geri gitmez); kapanış kararı
     * da aynı çerçevede.
     */
    private val saat = MonotonSaat({ bag.engel.sayacSimdi().truncatedTo(ChronoUnit.SECONDS) }, SystemClock::elapsedRealtime,
        uyg?.let { TercihCapaDeposu(it.applicationContext) })
    /**
     * Süreç yeniden açılınca sayaç aynı açılışta başlangıçtaki çapayla sürer ([MonotonSaat.surdur]); kapanış kararı da
     * sayacın kendi çerçevesinde verilir (çapa sürdürülünce güvenli saatten birkaç saniye/dakika ayrık olabilir).
     */
    private val sayacSaatleri = object : SayacSaatleri {
        override fun simdi(): OffsetDateTime = saat.simdi()
        override fun capala() { saat.capala() }
        override fun duvarFarkiMs(): Long = saat.simdi().toInstant().toEpochMilli() - System.currentTimeMillis()
        override fun sabitle(uuid: String) { saat.sabitle(uuid) }
        override fun surdur(uuid: String?) { saat.surdur(uuid) }
        override fun enAz(an: OffsetDateTime) { saat.enAz(an) }
        // Açılış anı yalnız ağ saatiyle (API 33 SystemClock.currentNetworkTimeClock) doğrulanabiliyorsa kullanılır.
        override fun guvenilirAcilisMs(): Long? {
            val g = SystemClock.elapsedRealtime()
            val ag = runCatching { SystemClock.currentNetworkTimeClock().millis() }.getOrNull()
            return com.opus.sayac.ui.ana.guvenilirAcilisAni(saat.simdi().toInstant().toEpochMilli(), ag, g)
        }
        // Ağ saati hiç gelmeden çözülmesi gereken ertelenmiş kararda açılış anının cihaz saatinden tahmini
        // (doğrulanmamış; AnaModel küçük üst sınırla kullanır).
        override fun tahminiAcilisMs(): Long? = saat.simdi().toInstant().toEpochMilli() - SystemClock.elapsedRealtime()
    }
    val ana = AnaModel(bag, esitleyici, kapsam, sayacSaatleri)
    val esle = EslestirmeModel(bag.esitleme, kapsam, cihazAdi(Build.MANUFACTURER, Build.MODEL))
    /** Program önbelleği değişti (eşitleme ya da Program sekmesi): planlı saat kartı ve hatırlatma yeniden okur. */
    private val _planSurumu = MutableStateFlow(0)
    val planSurumu: StateFlow<Int> = _planSurumu.asStateFlow()
    fun planDegisti() { _planSurumu.update { it + 1 } }

    // Telefonun mantıksal günü (PC'nin gün başlangıç saati, güvenli saatle): bağlantısız düzenlemede "bugün" buna göre.
    val program = ProgramModel(bag, tercih, kapsam, degisti = ::planDegisti,
        bugun = {
            com.opus.sayac.veri.YerelProgram.mantiksalGun(bag.engel.guvenliSimdi(), bag.depo.pcGecmisi.value.gunBaslangicSaati)
        })

    /** Planlı saat bildirimine dokunulunca: Ana sayfa sekmesi açılsın (AnaIskelet dinler). */
    val anaSekmeIstegi = MutableStateFlow(0)

    /** Kalıcı ders bildirimi + ana ekran widget'ı (uygulama bağlamı verildiyse; birim testlerde yok). */
    val yansitici: SayacYansitici? = uyg?.let { SayacYansitici(it.applicationContext, ana, bag.engel, kapsam, bag.depo).also { y -> y.baslat() } }

    /** K-TEL-3: PC ile eşleşme var mı (kaldırılınca eski PC'nin dersi/molası bildirim ve alarm üretmesin). */
    private fun eslesmis(): Flow<Boolean> =
        bag.esitleme.baglanti.map { it !is BaglantiDurumu.Eslesmemis }.distinctUntilChanged()

    /** Sözleşme "M": mola bitince (uzun molada 1 dk kala da) "Mola" kanalında hatırlatma; telefonun ve PC'nin molası. */
    val molaHatirlatici: MolaHatirlatici? = uyg?.let { MolaHatirlatici(it, ana, bag.depo, kapsam, eslesmis()).also { h -> h.baslat() } }

    /** Sözleşme "7": PC'de ders sürerken salt okunur kalıcı bildirim (Ayarlar anahtarı). */
    val pcDersiYansitici: PcDersiYansitici? = uyg?.let {
        PcDersiYansitici(it, bag.depo, tercih.pcDersiGoster, kapsam, eslesmis()).also { y -> y.baslat() }
    }

    /** Sözleşme "2": Wi-Fi geri gelince kısa süre sonra bir eşitleme (konum yok; süreç yaşadıkça). */
    private val agDonusu: AgDonusDinleyici? = uyg?.applicationContext?.let { b ->
        AgDonusDinleyici(b) { kapsam.launch { HizliEsitleme.planla(b, agDondu = true) } }.also { it.baslat() }
    }

    /** Planlı saat hatırlatması: eşitleme, program yazımı ya da tercih değişince yeniden kurulur (uygulama bağlamı varsa). */
    val hatirlatici: PlanliHatirlatici? = uyg?.let {
        PlanliHatirlatici(it.applicationContext, bag.depo, tercih.hatirlatmaAcik, planSurumu, kapsam).also { h -> h.baslat() }
    }

    /** Aşama 3 (A3): saatli engel başlamadan ~10 dk önce "odak saati" sorusu (aynı tercih; uygulama bağlamı varsa). */
    val odakHatirlatici: OdakHatirlatici? = uyg?.let {
        OdakHatirlatici(it.applicationContext, bag.depo, bag.engel, tercih.hatirlatmaAcik,
            ana.sayac.map { s -> s.evre != com.opus.sayac.ui.ana.Evre.DURUYOR }, kapsam).also { h -> h.baslat() }
    }

    /** Uygulama ekranda mı (AnaEtkinlik onStart/onStop). Düzenli eşitleme döngüsü ekrandayken ya da engel açıkken döner. */
    val gorunur = MutableStateFlow(false)

    /** Ayarlar "Geçmişi yenile" durumu (uygulama ömürlü: sekme değişse de iş sürer). */
    private val _gecmisYenileme = MutableStateFlow<GecmisYenileme>(GecmisYenileme.Bos)
    val gecmisYenileme: StateFlow<GecmisYenileme> = _gecmisYenileme.asStateFlow()

    fun gecmisiYenile() {
        if (_gecmisYenileme.value == GecmisYenileme.Suruyor) return
        _gecmisYenileme.value = GecmisYenileme.Suruyor
        kapsam.launch {
            _gecmisYenileme.value = when (esitleyici.gecmisiYenile()) {
                is com.opus.sayac.veri.AgSonucu.Basarili -> GecmisYenileme.Tamam
                else -> GecmisYenileme.Olmadi
            }
        }
    }

    init {
        // Mola hakkı her eşitlemeden sonra tazelenir (yalnız Ana sayfa açıkken değil: arka plan işi ve öteki sekmeler).
        ana.esitlemeleriIzle(bag.depo.sonEsitleme)
        // Güvenlik G15 K12: ders sürerken son görülen an dakikada bir (ve her yeni açık aralıkta hemen) kalıcı yazılır;
        // telefon yeniden başlatılınca açık aralık o anda kapanır (AnaModel geri yüklemesi).
        kapsam.launch {
            ana.sayac.map { s ->
                if (s.evre == com.opus.sayac.ui.ana.Evre.CALISIYOR || s.evre == com.opus.sayac.ui.ana.Evre.MOLA) {
                    s.evre to (s.acikBasi ?: s.molaBasi)
                } else null
            }.distinctUntilChanged().collectLatest { suren ->
                while (suren != null) {
                    runCatching { bag.engel.nabiz() }.gunlukle("kapsam.nabiz")
                    delay(NABIZ_ARALIGI_MS)
                }
            }
        }
        // Düzenli eşitleme (uygulama süreci yaşadıkça; VPN servisi açıkken arka planda da): PC'nin engel kirası
        // (bitişsiz kira 30 dk) böyle tazelenir. Tercih ya da eşleşme değişince hemen yeniden başlar; zaten eşliyken
        // yeniden eşleşince de (eşleştirme Tamam) döngü baştan başlar, ilk eşitleme beklemeden gider.
        val eslesmeler = esle.evre.map { it is EsleEvre.Tamam }.distinctUntilChanged().runningFold(0) { n, tamam ->
            if (tamam) n + 1 else n
        }.distinctUntilChanged()
        kapsam.launch {
            // Aşama 2: kapsam artık widget, bildirim tuşu, arka plan işi ve erişilebilirlik servisinin yaşattığı
            // süreçte de kurulur; döngü yalnız ekran açıkken ya da engel açıkken (PC kirası tazelensin) döner.
            // Gerisini ~15 dk'lık arka plan işi (EsitlemeIsi) yapar.
            val engelAcik = bag.engel.durum.map { (it as? EngelDurumu.Hazir)?.acik == true }
            combine(
                tercih.esitlemeAcik, bag.esitleme.baglanti.map { it is BaglantiDurumu.Eslesmemis }, eslesmeler, gorunur, engelAcik,
            ) { acik, eslesmemis, n, g, e ->
                (acik && !eslesmemis && (g || e)) to n
            }.distinctUntilChanged().collectLatest { (calis, _) ->
                while (calis) {
                    val tamam = esitleyici.tazele()
                    delay(if (tamam) ESITLEME_ARALIGI_MS else YENIDEN_DENEME_MS)
                }
            }
        }
    }

    companion object {
        const val ESITLEME_ARALIGI_MS = 60_000L
        const val YENIDEN_DENEME_MS = 120_000L
        /** G15 K12: ders sürerken son görülen anın yazılma aralığı. */
        const val NABIZ_ARALIGI_MS = 60_000L

        @Volatile private var tek: UiKapsami? = null

        fun al(olustur: () -> UiKapsami): UiKapsami =
            tek ?: synchronized(this) { tek ?: olustur().also { tek = it } }

        /**
         * Gerçek bağımlılıklarla kapsam (bildirim/widget tuşu, widget güncellemesi, arka plan eşitlemesi: etkinlik
         * olmadan süreç açıldığında). Etkinlik önce açıldıysa onunki döner.
         */
        fun gercek(app: OpusUygulama): UiKapsami = al {
            UiKapsami(Bagimliliklar(app.depo, app.esitleme, app.engel, app.kapanislar), DepoTercihleri(app.depo), app)
        }
    }
}
