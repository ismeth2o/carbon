package com.opus.sayac.ui.ana

import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.Esitleyici
import com.opus.sayac.ui.SiraliYazici
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.MolaHakki
import com.opus.sayac.veri.OncekiAcilis
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.SurenEvre
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.SurenOturum
import com.opus.sayac.veri.gunlukle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch
import java.time.OffsetDateTime
import java.util.UUID

/**
 * Durdur'a basıldı. Oturum o anda kalıcı kayda (gönderim kuyruğu) yazılmıştır; bu nesne yalnız 3 sn'lik "Geri al"
 * için gerekenleri taşır. [oturum] null: kaydedilecek süre yoktu.
 */
class BekleyenBitis internal constructor(
    internal val onceki: Sayac,
    val oturum: Oturum?,
    internal val oncekiMolalar: List<Aralik>,
) {
    /** Geri al penceresi bitince PC'ye gönderim (uygulama kapsamında; ekran döndü/sekme değişti diye iptal olmaz). */
    internal var gonderim: Job? = null
}

/**
 * Ana sayfa durumu: sayaç + yan etkiler (yerel kayıt, PC'ye gönderim, ders engeli). Zaman ve iş kapsamı
 * dışarıdan verilir (birim testte sahte saat). Ana iş parçacığından çağrılır. [kapsam] uygulama ömürlüdür (UiKapsami):
 * kalıcı yazımlar ekranın ömrüne bağlı değildir. Saatle ilgili bütün bağımlılıklar [saatler]da ([SayacSaatleri]).
 */
class AnaModel(
    private val b: Bagimliliklar,
    private val esitleyici: Esitleyici,
    private val kapsam: CoroutineScope,
    private val saatler: SayacSaatleri,
    private val uuidUret: () -> String = { UUID.randomUUID().toString() },
    private val geriAlMs: Long = GERI_AL_MS,
) {
    // Saat kısayolları (aşağıdaki kod bunları kullanır; bazıları başka bileşenlere işlev olarak verilir).
    private val saat: () -> OffsetDateTime = saatler::simdi
    private val saatiEnAz: (OffsetDateTime) -> Unit = saatler::enAz
    private val guvenilirAcilisMs: () -> Long? = saatler::guvenilirAcilisMs
    private val tahminiAcilisMs: () -> Long? = saatler::tahminiAcilisMs
    private val duvarFarkiMs: () -> Long = saatler::duvarFarkiMs
    private fun saatiCapala() = saatler.capala()
    private fun saatiSabitle(uuid: String) = saatler.sabitle(uuid)
    private fun saatiSurdur(uuid: String?) = saatler.surdur(uuid)

    /**
     * Bütün kalıcı yazımlar (süren kayıt, kuyruk, günün molaları, son seçilen ders) bu tek sıralı yürütücüden geçer
     * (tur 3, B1): disk sırası çağrı sırasıdır, önceki yazım askıya alınsa da.
     */
    private val yazici = SiraliYazici(kapsam)

    private val _sayac = MutableStateFlow(Sayac())
    val sayac: StateFlow<Sayac> = _sayac.asStateFlow()

    /** Bugün verilen molalar ("Bugünün akışı" şeridi için; depoda kalıcı, B12: süreç ölse de şerit kaybolmaz). */
    private val _molalar = MutableStateFlow<List<Aralik>>(emptyList())
    val molalar: StateFlow<List<Aralik>> = _molalar.asStateFlow()

    /** Son Durdur'un "Geri al" penceresi (yalnız en sonuncusu geri alınabilir). */
    private var sonBitis: BekleyenBitis? = null

    /**
     * Uygulama ders sürerken zorla durdurulduysa sayacın durduğu an (Ana sayfadaki yumuşak not; [kapanisNotuMetni]).
     * Kullanıcı sayaçla bir şey yapınca ya da notu kapatınca null. Kalıcı değil.
     */
    private val _kapanisNotu = MutableStateFlow<OffsetDateTime?>(null)
    val kapanisNotu: StateFlow<OffsetDateTime?> = _kapanisNotu.asStateFlow()

    fun kapanisNotunuKapat() { _kapanisNotu.value = null }

    /** Mola kartının hesabı ([MolaHakkiModeli]); aşağıdaki üyeler ekran için ona yönlendirir. */
    private val molaHesabi = MolaHakkiModeli(b.depo, kapsam, saat, sayac)
    val molaHakki: StateFlow<MolaHakki?> get() = molaHesabi.hak
    fun molaHakkiniTazele(): Job = molaHesabi.tazele()
    fun kalanMolaHakki(simdi: OffsetDateTime = saat()): Long? = molaHesabi.kalan(simdi)
    fun telefonKazanci(simdi: OffsetDateTime = saat()): Long? = molaHesabi.telefonKazanci(simdi)

    /**
     * Geri yükleme kalıcı bir süren kayıt buldu ve henüz bitmedi (tur 2, B1). Bu arada gelen ders seçimi ve Başla
     * geri yükleme bitince uygulanır ([geriYuklemeden]): eskiden ana sayfanın ders listesi ilk karede `ayarla` ile
     * boş sayacı kalıcı yazıp süren dersin kaydını siliyordu.
     */
    @Volatile private var kayitGeriYukleniyor = false

    /**
     * Süren oturum kalıcı: süreç ölüp uygulama yeniden açılınca sayaç kaldığı yerden sürer. Geri yükleme ilk
     * başlatılan iş olduğundan sonraki yazımlardan (ayarla) önce okunur. Bildirim / widget tuşları bu iş bitince
     * uygulanır (süreç tuşla yeni açıldıysa sayaç önce kayıttan gelmeli).
     *
     * B1 (tur 2): kapanış girdileri okunurken (IO, askıya alır) ekran boş sayaçla çizilir. O arada ne olursa olsun
     * kayıt kaybolmaz: (1) sayaç ekrana konunca süren kayıt her yolda yeniden yazılır; (2) [ayarla] DURUYOR→DURUYOR
     * geçişinde kalıcı yazım yapmaz; (3) ders seçimi / Başla geri yükleme bitince uygulanır; (4) pencerede yine de yeni
     * ders başlamışsa eski oturum kuyruğa yazılır.
     */
    private val ilkOkuma = CompletableDeferred<SurenOturum?>()

    // Süren kayıt sıralı yazıcının İLK işi olarak, model kurulurken okunur (tur 3): sonraki her yazım (Başla, ders
    // seçimi...) bu okumadan sonra koşar; geri yükleme hangi anda başlarsa başlasın önceki açılışın kaydını görür.
    init { yazici.yaz { ilkOkuma.complete(runCatching { b.depo.surenOturum() }.gunlukle("ana.surenOturum").getOrNull()) } }

    val geriYukleme: Job = kapsam.launch {
        molaHakkiniTazele()
        runCatching { b.depo.gunMolalari() }.gunlukle("ana.gunMolalari").getOrNull()?.let { l -> _molalar.value = (l + _molalar.value).distinct() }
        val kayitli = ilkOkuma.await()
        kayitGeriYukleniyor = kayitli != null
        try { geriYukle(kayitli) } finally { kayitGeriYukleniyor = false }
    }

    private suspend fun geriYukle(kayitli: SurenOturum?) {
        // Kapanış kararının girdileri sayaç ekrana konmadan ÖNCE okunur (bulgu 13): eskiden sayaç önce CALISIYOR
        // gösteriliyor, karar okuma bitince veriliyordu; arada Duraklat'a basılırsa karar uygulanmıyor ama yeniden
        // başlatma anı yine de tüketilmiş oluyordu (telefonun kapalı kaldığı süre çalışma sayılıyordu).
        val girdi = kapanisGirdisi()
        if (kayitli == null) { kapanisIsle(girdi, kapanisKarariVer(Sayac(), girdi)); return }
        // Aynı oturum kuyrukta da varsa Durdur kaydedilmiş, ardından süreç ölmüştür (ya da Geri al yarıda
        // kaldı): kuyruktaki biten oturum esas alınır, ders "dirilmez".
        val bitmis = runCatching { b.depo.gonderilmemisOturumlar().any { it.uuid == kayitli.uuid } }.gunlukle("ana.gonderilmemisOturumlar").getOrDefault(false)
        if (bitmis) {
            if (_sayac.value.evre == Evre.DURUYOR) yazici.yaz { runCatching { b.depo.surenOturumSil(kayitli.uuid) }.gunlukle("ana.surenOturumSil") }.join()
            kapanisIsle(girdi, kapanisKarariVer(Sayac(), girdi))
            return
        }
        if (_sayac.value.evre == Evre.DURUYOR) {
            val geri = kayitli.sayaca()
            saatiSurdur(kayitli.uuid)
            geri.sonAn()?.let(saatiEnAz)
            val o = girdi.onceki
            if (acilisKarariErtelenmeli(o != null, runCatching(guvenilirAcilisMs).getOrNull())) {
                // Açılış anı ağ saatiyle doğrulanamıyor: karar ertelenir, sayaç kayıttaki hâliyle sürer, kayıt silinmez.
                bekleyenKarar = girdi
                _sayac.value = geri
                kararBekleyisiniBaslat()
                molaDenetle()
                return
            }
            // Karar askıya almadan verilir ve sayaç ekrana TEK kez, kararlı hâliyle konur (arada dokunuş olamaz).
            val karar = kapanisKarariVer(geri, girdi)
            val yeni = karar.sayac
            if (yeni == null) {
                _sayac.value = geri
            } else {
                molaKaydet(geri, karar.durduAn ?: saat())
                _sayac.value = yeni
                _kapanisNotu.value = karar.durduAn
            }
            // Ekrandaki sayaç HER YOLDA kalıcı kayda yazılır (B1): pencerede kayıt silinmiş olsa da geri gelir. Sıra:
            // önce oturum, sonra "işlendi" kayıtları (arada süreç ölürse sonraki açılışta yeniden değerlendirilir,
            // iki kez uygulanmaz). Kayıt aynıysa depo yazmaz.
            val kayit = (yeni ?: geri).surenOturum()
            yazici.yaz { runCatching { b.depo.surenOturumYaz(kayit) }.gunlukle("ana.surenOturumYaz") }.join()
            kapanisIsle(girdi, karar)
            molaDenetle()
        } else {
            // Pencerede yeni ders başladı (B1, ancak askıya almayan bir yoldan olabilir): eski süren oturum atılmaz,
            // yeni dersin başladığı anda bitmiş sayılıp kuyruğa yazılır (kapanış kararı da uygulanarak).
            val eski = kayitli.sayaca()
            val karar = kapanisKarariVer(eski, girdi)
            val bitis = listOfNotNull(_sayac.value.basladi, saat()).min()
            (karar.sayac ?: eski).bitir(bitis).second?.let { o -> yazici.yaz { runCatching { b.depo.oturumKaydet(o) }.gunlukle("ana.oturumKaydet") }.join() }
            kapanisIsle(girdi, karar)
        }
    }

    /**
     * Süren kayıt geri yüklenirken gelen dokunuş ([f]) geri yükleme bitince uygulanır; değilse hemen. true: ertelendi.
     * Uygulamada geri yükleme ilk karede kaydı okuduğundan pencere yalnız kapanış girdilerinin okunmasıdır (ms).
     */
    private fun geriYuklemeden(f: () -> Unit): Boolean {
        if (!kayitGeriYukleniyor || geriYukleme.isCompleted) return false
        kapsam.launch { geriYukleme.join(); f() }
        return true
    }

    /**
     * Tur 3, B3: ertelenmiş açılış kararı (yeniden başlatma, ağ saati yok). null değilken sayaç kayıttaki hâliyle sürer;
     * [kararBekliyorsaCoz] ağ saati gelince (ekranın saniye saati ya da arka plan denemesi) ya da kullanıcı sayaca
     * dokunmadan hemen önce çözer. Yalnız ana iş parçacığından okunur/yazılır.
     */
    private var bekleyenKarar: KapanisGirdisi? = null

    private fun kararBekleyisiniBaslat() {
        kapsam.launch {
            var gecen = 0L
            while (bekleyenKarar != null && gecen < KARAR_BEKLEME_MS) {
                delay(KARAR_DENEME_MS); gecen += KARAR_DENEME_MS
                kararBekliyorsaCoz(zorla = false)
            }
            kararBekliyorsaCoz(zorla = true)
        }
    }

    /**
     * Ertelenmiş kararı çözer: ağ saatiyle doğrulanmış açılış anı varsa onunla; yoksa yalnız [zorla] ise (kullanıcı
     * sayaca dokunuyor ya da bekleme süresi doldu) cihaz saatinden tahmin edilen anla, daha küçük üst sınırla. Karar
     * sayaca askıya almadan uygulanır; "işlendi" kayıtları sonra yazılır (arada süreç ölürse yeniden değerlendirilir:
     * kalıcı sayaç zaten kararlı hâlde olduğundan iki kez uygulanmaz). Çözdüyse true.
     */
    fun kararBekliyorsaCoz(zorla: Boolean = true): Boolean {
        val g = bekleyenKarar ?: return false
        val dogrulanmis = runCatching(guvenilirAcilisMs).getOrNull()
        if (dogrulanmis == null && !zorla) return false
        bekleyenKarar = null
        val s = _sayac.value
        val karar = if (dogrulanmis != null) kapanisKarariVer(s, g, dogrulanmis)
            else kapanisKarariVer(s, g, runCatching(tahminiAcilisMs).getOrNull(), YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS)
        karar.sayac?.let { yeni ->
            molaKaydet(s, karar.durduAn ?: saat())
            _sayac.value = yeni
            _kapanisNotu.value = karar.durduAn
            val kayit = yeni.surenOturum()
            yazici.yaz { runCatching { b.depo.surenOturumYaz(kayit) }.gunlukle("ana.surenOturumYaz") }
        }
        kapsam.launch { kapanisIsle(g, karar) }
        return true
    }

    /** Açılış kapanış kararının girdileri (okuma; hiçbiri silinmez). */
    private class KapanisGirdisi(val liste: List<SurecKapanisi>, val islenen: Set<Long>?, val onceki: OncekiAcilis?)

    private suspend fun kapanisGirdisi(): KapanisGirdisi {
        val k = b.kapanislar
        return KapanisGirdisi(
            runCatching { k.sonKapanislar() }.gunlukle("ana.sonKapanislar").getOrDefault(emptyList()),
            runCatching { k.islenenler() }.gunlukle("ana.islenenler").getOrDefault(emptySet()),
            // G15 K12: telefon yeniden başlatıldıysa önceki açılışın son görülen anı (AcilisKapanisi).
            runCatching { b.engel.oncekiAcilis() }.gunlukle("ana.oncekiAcilis").getOrNull(),
        )
    }

    /**
     * Açılışta bir kez: süreç ders sürerken kullanıcı tarafından durdurulduysa (Zorla durdur) sayaç o anda, telefon
     * yeniden başlatıldıysa doğrulanmış açılış anında duraklar ([acilisliKapanisKarari]; kural sürecin kapanışta canlı
     * olup olmamasından bağımsız); sonrası çalışma sayılmaz, Ana sayfada yumuşak not çıkar. Diğer kapanış nedenleri (bellek, çökme, pil yöneticisi) sayaca dokunmaz. [s]: geri yüklenen
     * sayaç (yoksa boş: kapanışlar yalnız işlenmiş sayılır). Saf: askıya almaz.
     */
    private fun kapanisKarariVer(
        s: Sayac, g: KapanisGirdisi,
        acilisMs: Long? = runCatching(guvenilirAcilisMs).getOrNull(), enCokMs: Long = YENIDEN_BASLATMA_EN_COK_MS,
    ): KapanisKarari {
        val o = g.onceki
        return acilisliKapanisKarari(s, g.liste, g.islenen, saat(), runCatching(duvarFarkiMs).getOrDefault(0L),
            o?.sonAnMs, guvenilirAcilisMs = if (o != null) acilisMs else null, enCokMs = enCokMs)
    }

    /** Kararın "işlendi" kayıtları, karar uygulandıktan SONRA: Android kapanışları ve önceki açılış anı (bulgu 13). */
    private suspend fun kapanisIsle(g: KapanisGirdisi, karar: KapanisKarari) {
        if (karar.islenenler != g.islenen) runCatching { b.kapanislar.islenenleriYaz(karar.islenenler) }.gunlukle("ana.islenenleriYaz")
        if (g.onceki != null) runCatching { b.engel.oncekiAcilisIslendi() }.gunlukle("ana.oncekiAcilisIslendi")
    }

    /** Ekranın saniye saati: sayaç dururken duvar saatine çapalanır, sürerken tekdüze ilerler. */
    fun simdi(): OffsetDateTime {
        if (bekleyenKarar != null) kararBekliyorsaCoz(zorla = false)
        if (_sayac.value.evre == Evre.DURUYOR) saatiCapala()
        return saat()
    }

    /**
     * Sayacı değiştirir ve süren oturumu kalıcı kayda yazar ([yazici]: disk sırası çağrı sırası). DURUYOR→DURUYOR
     * (ders seçimi) kalıcı kayda dokunmaz: yazılacak süren oturum yoktur, silme yalnız Durdur'un işidir.
     */
    private fun ayarla(yeni: Sayac) {
        val eski = _sayac.value
        if (yeni.evre != eski.evre) _kapanisNotu.value = null
        _sayac.value = yeni
        if (yeni.evre == Evre.DURUYOR && eski.evre == Evre.DURUYOR) return
        val kayit = yeni.surenOturum()
        yazici.yaz { runCatching { b.depo.surenOturumYaz(kayit) }.gunlukle("ana.surenOturumYaz") }
    }

    /** Ders listesi gelince seçimi tamamlar (son seçilen, yoksa ilk ders). */
    fun dersleriGordu(dersler: List<Ders>, sonSecilen: Long?) {
        if (geriYuklemeden { dersleriGordu(dersler, sonSecilen) }) return
        val s = _sayac.value
        if (s.evre != Evre.DURUYOR) return
        val gecerli = s.ders?.let { d -> dersler.firstOrNull { it.id == d.id } }
        val secim = gecerli ?: dersler.firstOrNull { it.id == sonSecilen } ?: dersler.firstOrNull()
        if (secim != s.ders) ayarla(Sayac(ders = secim))
    }

    fun dersSec(d: Ders) {
        if (geriYuklemeden { dersSec(d) }) return
        if (_sayac.value.evre != Evre.DURUYOR) return
        ayarla(Sayac(ders = d))
        yazici.yaz { runCatching { b.depo.sonSecilenDersiYaz(d.id) }.gunlukle("ana.sonSecilenDersiYaz") }
    }

    fun dersEkle(ad: String, renk: String, planSn: Long): Job = kapsam.launch {
        dersSec(b.depo.dersEkle(ad, renk, planSn))
    }

    fun basla() {
        if (geriYuklemeden { basla() }) return
        val s = _sayac.value
        val d = s.ders ?: return
        if (s.evre != Evre.DURUYOR) return
        val uuid = uuidUret()
        saatiCapala()
        saatiSabitle(uuid)
        ayarla(s.basla(d, uuid, saat()))
        // Ders nedeni ayrı tutulur: elle engel açık olsa da eklenir (elle süresi dolunca ders engeli sürer).
        b.engel.baslat(EngelNedeni.DERS, null)
    }

    fun duraklat() { kararBekliyorsaCoz(); molaDenetle(); ayarla(_sayac.value.duraklat(saat())) }
    fun devam() { kararBekliyorsaCoz(); molaDenetle(); ayarla(_sayac.value.devam(saat())) }
    /**
     * Mola: mola hakkı varsa ondan (geri sayım hak kadar, kullanılan düşer), yoksa kısa mola ([MOLA_SN]). PC bakiyesi
     * hiç gelmediyse ([MolaHakki.pcBilinmiyor]: PC'siz kullanım ya da güncellemeden sonra henüz eşitlenmedi) Mola eskisi
     * gibi kısa moladır; kart yalnız tahmini gösterir.
     */
    fun molaVer() {
        kararBekliyorsaCoz()
        molaDenetle()
        val t = saat()
        val hak = if (molaHakki.value?.pcBilinmiyor == false) kalanMolaHakki(t) else null
        ayarla(_sayac.value.molaVer(t, hak))
    }

    /**
     * Bildirim / widget Mola tuşu: ekran açık değilken arka planda yeni bir PC bakiyesi gelmiş olabilir (kullanıcı
     * arada PC'de mola harcadıysa eski hak fazladan mola verirdi). Hak önce depodan tazelenir, sonra [molaVer].
     */
    suspend fun molaVerTazeHakla() {
        molaHakkiniTazele().join()
        molaVer()
    }

    /**
     * Her eşitlemeden sonra ([akis]: son eşitleme anı) mola hakkını tazeler; hangi sekme açık olursa olsun, uygulama
     * ekranda değilken (arka plan işi) de. Uygulama kapsamı kurulurken bir kez çağrılır (UiKapsami); iş kapsamla biter.
     */
    fun esitlemeleriIzle(akis: Flow<OffsetDateTime?>, izKapsami: CoroutineScope = kapsam): Job = izKapsami.launch {
        akis.distinctUntilChanged().collect { molaHakkiniTazele().join() }
    }

    fun molayiBitir() {
        kararBekliyorsaCoz()
        // Mola süresi az önce dolduysa (sayaç duraklatıldı) kullanıcı burada: çalışma şimdi sürer.
        if (molaDenetle()) { devam(); return }
        val s = _sayac.value
        val t = saat()
        molaKaydet(s, t)
        ayarla(s.molayiBitir(t))
    }

    /**
     * Mola süresi ([MOLA_SN]) dolduysa molayı bitirir ve sayacı DURAKLATIR (ekran "Mola bitti — devam edelim mi?"
     * sorar): kullanıcı yokken (ekran kapalı, süreç ölmüş) geçen süre çalışma sayılmaz. Ekranın saniye saati, her
     * tuş ve açılıştaki geri yükleme çağırır. Duraklattıysa true.
     */
    fun molaDenetle(): Boolean {
        val s = _sayac.value
        val son = s.molaBitisi(saat()) ?: return false
        molaKaydet(s, son)
        ayarla(s.molaSuresiDoldu())
        return true
    }

    /**
     * Sayacı durdurur ve biten oturumu HEMEN kalıcı kayda (gönderim kuyruğu) yazar; süren oturum kaydı silinir,
     * ders engel nedeni kalkar. PC'ye gönderim "Geri al" penceresi ([geriAlMs]) bitince uygulama kapsamında gider.
     * Ekran döner, sekme değişir ya da süreç ölürse kayıt tutarlıdır (Geri al yalnız pencere açıkken mümkündür).
     *
     * Pencere boyunca oturum BEKLETİLİR ([YerelDepo.gonderimiBeklet]): arka plan eşitlemesi onu gönderemez. Eskiden
     * eşitleme kısa hâli PC'ye yollarken Geri al aynı kimlikle sayacı sürdürüyordu; PC sonraki uzun hâli "zaten
     * alındı" diye atlayınca Geri al'dan sonraki çalışma kayboluyordu.
     */
    fun durdur(): BekleyenBitis? {
        kararBekliyorsaCoz()
        molaDenetle()
        val s = _sayac.value
        if (s.evre == Evre.DURUYOR) return null
        val (yeni, oturum) = s.bitir(saat())
        val bb = BekleyenBitis(s, oturum, _molalar.value)
        // Kuyruğa yazılmadan ÖNCE bekletilir: hiçbir eşitleme onu pencere kapanmadan göremez.
        oturum?.let { b.depo.gonderimiBeklet(it.uuid) }
        molaKaydet(s, oturum?.bitti ?: saat())
        _sayac.value = yeni
        _kapanisNotu.value = null
        // Sıra: önce biten oturum, sonra süren kaydın silinmesi (arada süreç ölürse açılışta kuyruktaki esas alınır).
        // İkisi tek iş olarak sıralı yazıcıdan geçer: arada başlatılan dersin ya da Geri al'ın yazımı bu işten SONRA
        // koşar. Silme yine de koşulludur: kayıt hâlâ biten dersinse silinir. Kuyruk yazılamadıysa (disk dolu, G/Ç)
        // ders kalıcı kayıtta DURAKLATILMIŞ olarak kalır (bitiş anında): sonraki açılışta geri gelir ama Durdur ile
        // yeniden açılış arası çalışma sayılmaz (B6).
        val bitenUuid = s.uuid
        val yedek = s.durdurulamadiysa(oturum?.bitti ?: saat())
        yazici.yaz {
            val kaydedildi = oturum == null || runCatching { b.depo.oturumKaydet(oturum) }.gunlukle("ana.oturumKaydet").isSuccess
            if (bitenUuid != null) runCatching {
                if (kaydedildi) b.depo.surenOturumSil(bitenUuid) else b.depo.surenOturumDegistir(bitenUuid, yedek)
            }.gunlukle("ana.surenOturumSil")
            // Kullanılan mola artık kuyruktaki oturumda: hak oradan düşülür (sayaç sıfırlandı).
            molaHakkiniTazele()
        }
        // Yalnız ders nedeni kalkar: elle engel ve PC kiraları sürer.
        b.engel.durdur(EngelNedeni.DERS)
        // Önceki pencere hâlâ açıksa kapanır: onun oturumu da kuyrukta, bu bitişin gönderimiyle birlikte gider.
        sonBitis?.let { onceki ->
            onceki.gonderim?.cancel()
            serbestBirak(onceki)
        }
        sonBitis = bb
        bb.gonderim = kapsam.launch {
            delay(geriAlMs)
            esitle(bb)
        }
        return bb
    }

    /**
     * "Geri al": kaydedilen bitişi geri alır, sayaç kaldığı yerden sürer (aradaki saniyeler de sayılır). Yalnız son
     * Durdur için, sayaç hâlâ duruyorken ve oturum henüz PC'ye gitmediyse yapılır; yapıldıysa true.
     */
    fun geriAl(bb: BekleyenBitis): Boolean {
        if (sonBitis !== bb || _sayac.value.evre != Evre.DURUYOR || bb.gonderim?.isActive != true) return false
        bb.gonderim?.cancel()
        sonBitis = null
        // Sayaç dururken saat yeniden çapalanmıştı: oturumun kendi çapasına dönülür (süre aynı çerçevede sürer).
        saatiSurdur(bb.onceki.uuid)
        bb.onceki.sonAn()?.let(saatiEnAz)
        _sayac.value = bb.onceki
        molalariYaz(bb.oncekiMolalar)
        b.engel.baslat(EngelNedeni.DERS, null)
        val kayit = bb.onceki.surenOturum()
        // Sıralı yazıcıda: Durdur'un kuyruk yazımı bitmeden koşmaz (tur 3, B1). Eskiden ayrı bir launch idi; Durdur'un
        // yazımı askıdayken oturumu kuyrukta göremeyip "PC'ye gitmiş" sanıyor ya da Durdur'un silmesi bu kaydı siliyordu.
        yazici.yaz {
            val uuid = bb.oturum?.uuid
            try {
                // Oturum pencere boyunca bekletildiğinden gönderilmiş olamaz. Yine de gitmişse (ör. eski sürümden kalan
                // bekletme dışı bir gönderim) PC'deki kayıt esastır: sayaç aynı kimlikle SÜRMEZ (PC sonraki hâli
                // "zaten alındı" diye atlar, çalışma kaybolurdu).
                if (uuid != null && b.depo.gonderilmemisOturumlar().none { it.uuid == uuid }) {
                    if (_sayac.value === bb.onceki) durdurGeriAlinamadi(bb) else yeniKimlikleSurdur(uuid)
                    return@yaz
                }
                // Sıra: önce süren kayıt, sonra kuyruktan silme (diskteki sıra da bu). Arada süreç ölürse kuyruktaki
                // biten oturum esas alınır (çalışma kaybolmaz, yalnız Geri al olmamış olur).
                try {
                    b.depo.surenOturumYaz(kayit)
                    uuid?.let { b.depo.oturumSil(it) }
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    // Disk hatası: biten oturum kuyrukta kaldı ve PC'ye gidecek. Sayaç aynı kimlikle sürerse PC sonraki
                    // hâli "zaten alındı" diye atlar; yeni kimlik alır (çakışan aralığı PC bir kez sayar).
                    if (uuid != null) yeniKimlikleSurdur(uuid)
                    throw e
                }
                molaHakkiniTazele()
            } finally {
                // Bu arada aynı oturum yeniden durdurulduysa yeni pencerenin bekletmesi kalır.
                if (uuid != null && sonBitis?.oturum?.uuid != uuid) b.depo.gonderimiSerbestBirak(uuid)
            }
        }
        return true
    }

    /**
     * Geri al sonrası kullanıcı sayaca dokunmuşken oturumun PC'ye gittiği anlaşıldı: süren sayaç yeni kimlik alır.
     * PC çakışan çalışma aralıklarını bir kez sayar (dis_oturum_ekle), sonraki gönderim kaybolmaz.
     */
    private fun yeniKimlikleSurdur(eskiUuid: String) {
        val s = _sayac.value
        if (s.evre == Evre.DURUYOR || s.uuid != eskiUuid) return
        val yeni = uuidUret()
        saatiSabitle(yeni)                                // aynı çapa, yeni kimlikle
        ayarla(s.copy(uuid = yeni))
    }

    /** Geri al sırasında oturumun PC'ye gittiği anlaşıldı: Durdur geçerli kalır. */
    private fun durdurGeriAlinamadi(bb: BekleyenBitis) {
        _sayac.value = Sayac(ders = bb.onceki.ders)
        b.engel.durdur(EngelNedeni.DERS)
    }

    /**
     * Geri al penceresini erken kapatır ve bekleyen oturumları PC'ye gönderir (kayıt [durdur]'da yapılmıştır).
     * Ders engeline ve süren oturuma dokunmaz: pencere içinde yeni ders başlatıldıysa o sürer.
     */
    fun bitisiKaydet(bb: BekleyenBitis): Job {
        bb.gonderim?.cancel()
        if (sonBitis === bb) sonBitis = null
        serbestBirak(bb)
        return kapsam.launch { esitle(bb) }
    }

    /** Geri al penceresi kapandı: oturum artık her eşitlemeyle gidebilir. */
    private fun serbestBirak(bb: BekleyenBitis) {
        bb.oturum?.let { b.depo.gonderimiSerbestBirak(it.uuid) }
    }

    private suspend fun esitle(bb: BekleyenBitis) {
        if (sonBitis === bb) sonBitis = null
        serbestBirak(bb)
        // Gönderimden sonra PC durumu tazelenir: "Bugün" toplamı gönderilen oturumu PC tarafında hemen içerir.
        if (esitleyici.oturumlariGonder()) esitleyici.tazele()
        molaHakkiniTazele()
    }

    private fun molaKaydet(s: Sayac, bitis: OffsetDateTime) {
        val m = s.molaBasi ?: return
        if (s.evre == Evre.MOLA && m.isBefore(bitis)) molalariYaz(_molalar.value + Aralik(m, bitis))
    }

    private fun molalariYaz(l: List<Aralik>) {
        _molalar.value = l
        yazici.yaz { runCatching { b.depo.gunMolalariYaz(l) }.gunlukle("ana.gunMolalariYaz") }
    }

    companion object {
        /** Durdur sonrası "Geri al" penceresi (spec-T1 §6). */
        const val GERI_AL_MS = 3000L
        /**
         * Ekrandaki "Geri al" tuşu modelin penceresinden bu kadar önce kalkar: snackbar Durdur'dan biraz sonra
         * çizildiği için pencerenin son anında basılan tuş modelde kapanmış pencereye denk gelip yok sayılıyordu.
         */
        const val GERI_AL_PAYI_MS = 400L
        fun geriAlGosterimMs(pencereMs: Long = GERI_AL_MS): Long = (pencereMs - GERI_AL_PAYI_MS).coerceAtLeast(0L)
        /** Ertelenmiş açılış kararında ağ saati bu aralıkla yeniden denenir... */
        const val KARAR_DENEME_MS = 30_000L
        /** ...ve en çok bu kadar (süreç uyanıkken) beklenir; sonra cihaz saatiyle, küçük üst sınırla çözülür. */
        const val KARAR_BEKLEME_MS = 30 * 60_000L
    }
}

/** Kalıcı kayıt biçimi (Duruyor: null). */
internal fun Sayac.surenOturum(): SurenOturum? {
    val d = ders ?: return null
    val u = uuid ?: return null
    val b = basladi ?: return null
    val e = when (evre) {
        Evre.DURUYOR -> return null
        Evre.CALISIYOR -> SurenEvre.CALISIYOR
        Evre.DURAKLATILDI -> SurenEvre.DURAKLATILDI
        Evre.MOLA -> SurenEvre.MOLA
    }
    return SurenOturum(e, d, u, b, araliklar, acikBasi, molaBasi, bakiyeMolaSn, harcananMolaSn,
        molaBitti = molaBitti && evre == Evre.DURAKLATILDI)
}

internal fun SurenOturum.sayaca(): Sayac = Sayac(
    evre = when (evre) {
        SurenEvre.CALISIYOR -> Evre.CALISIYOR
        SurenEvre.DURAKLATILDI -> Evre.DURAKLATILDI
        SurenEvre.MOLA -> Evre.MOLA
    },
    ders = ders, uuid = uuid, basladi = basladi, araliklar = araliklar, acikBasi = acikBasi, molaBasi = molaBasi,
    // Kısa molada bakiyeMolaSn null kalır; MOLA dışında süren bir hak molası olamaz.
    bakiyeMolaSn = bakiyeMolaSn?.takeIf { evre == SurenEvre.MOLA }, harcananMolaSn = harcananMolaSn,
    molaBitti = molaBitti && evre == SurenEvre.DURAKLATILDI,
)

/**
 * B6 (tur 3): Durdur'un kuyruk yazımı başarısız olursa kalıcı kayda yazılacak hâl: ders biten anda ([an])
 * duraklatılmış (molada ise mola orada biter). Sonraki açılışta ders geri gelir, Durdur ile yeniden açılış arası
 * çalışma sayılmaz; kullanıcı yeniden Durdur'a basınca kayıt tekrar denenir.
 */
internal fun Sayac.durdurulamadiysa(an: OffsetDateTime): SurenOturum? = kapanistaDuraklat(an).surenOturum()
