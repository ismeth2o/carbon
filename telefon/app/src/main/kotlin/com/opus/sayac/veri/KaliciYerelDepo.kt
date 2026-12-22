package com.opus.sayac.veri

import android.content.Context
import android.util.AtomicFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.time.LocalDate
import java.time.OffsetDateTime
import kotlin.coroutines.CoroutineContext
import kotlin.coroutines.EmptyCoroutineContext


/**
 * [YerelDepo]'nun kalıcı gövdesi (yalnız yerleşik SharedPreferences ve uygulama dosyaları; dış kütüphane yok). Kalıcı
 * olanlar: dersler, son seçilen ders, SÜREN OTURUM, oturum kuyruğu (gönderilmemişler + son 35 günün gönderilmişleri),
 * son eşitleme, eşitleme tercihi, site hedefleri, haftalık program önbelleği (son 8 hafta), günün molaları. PC
 * durum/engel önbelleği yalnız bellekte (ilk eşitlemede dolar; engel/ PC kirasını kendi dosyasında ayrıca tutar).
 * Küçük kayıtlar kurulurken bir kez okunur; yazımları `apply` ile arka planda.
 *
 * Oturum kuyruğu ayrı bir dosyada ([oturumDosyasi]; uygulamada AtomicFile `oturumlar.txt`): ilk gerektiğinde [io]'da
 * okunur (uygulama açılışında ana iş parçacığında çözülmez), her değişiklikte [io]'da kodlanıp EŞZAMANLI yazılır ve
 * yazım bitmeden işlev dönmez. Böylece "önce biten oturum kuyruğa, sonra süren kaydın silinmesi" sırası diskte de
 * geçerlidir. Kuyruk dosyası okunamazsa (dosya var ama G/Ç hatası) kuyruk boş SAYILMAZ: yazımlar istisna atar, okumalar
 * boş döner ve sonraki çağrı yeniden okur. Çözülemeyen satır karantina dosyasına taşınır. Eski sürümün tek
 * SharedPreferences dizgesindeki (çift URL kodlu) kuyruk ilk okumada dosyaya taşınır; anahtar ancak dosya yazıldıktan
 * sonra silinir.
 * PC ders geçmişi ayrı dosyada ([MetinDosyasi]; yalnız değişince yeniden yazılır), çekiş kapsamları anahtar-değerde.
 * Bozuk küçük kayıt (tercih, önbellek) atlanır ve günlüğe yazılır (uygulama açılışını engellemez).
 */
class KaliciYerelDepo(
    private val d: AnahtarDeger,
    private val gecmisDosyasi: MetinDosyasi = BellekMetinDosyasi(),
    /** Tekdüze saat (ns): "Geri al" bekletmesinin güvenlik süresi için ([BEKLETME_EN_COK_NS]). */
    private val tekduzeNs: () -> Long = System::nanoTime,
    /**
     * Duvar saati (epoch ms): "gönderildi" işaretinin anı, PC durumunun [PcDurumu.alindi]'siyle karşılaştırılır (ikisi
     * de telefonun duvar saati; bkz. [molaHesabindakiOturumlar]).
     */
    private val duvarMs: () -> Long = System::currentTimeMillis,
    /**
     * Süren oturumun ayrı, küçük kaydı (bulgu 12): her Duraklat / Devam / Mola yazımı ana dosyanın (1000 oturum, program
     * önbelleği) TAMAMINI yeniden yazıyordu. Uygulamada `opus_suren` (eşzamanlı commit); verilmezse ana kayıt (testler).
     */
    private val surenDepo: AnahtarDeger = d,
    /** Oturum kuyruğu. Verilmezse ana kayıtta tek anahtar (testler; eşzamanlı yazılır). */
    private val oturumDosyasi: MetinDosyasi = AnahtarMetni(d, OTURUM_KAYDI),
    /**
     * Kuyruk dosyasında çözülemeyen satırların karantinası (uygulamada `oturumlar_karantina.txt`). Bozuk satır
     * kuyruktan atılırken silinmez, buraya taşınır (elle kurtarma için). Verilmezse ana kayıtta tek anahtar (testler).
     */
    private val karantinaDosyasi: MetinDosyasi = AnahtarMetni(d, KARANTINA_KAYDI),
    /** Oturum kuyruğunun okunduğu, kodlandığı ve yazıldığı bağlam (uygulamada Dispatchers.IO; testte aynı iş parçacığı). */
    private val io: CoroutineContext = EmptyCoroutineContext,
    /** Son parametre kalır: testler `KaliciYerelDepo(saklama) { gun }` biçimiyle verir. */
    private val bugun: () -> LocalDate = LocalDate::now,
) : YerelDepo {

    constructor(baglam: Context) : this(
        PaylasimliDepolama(baglam, DOSYA), gecmisDosyasi = UygulamaDosyasi(File(baglam.filesDir, GECMIS_DOSYASI)),
        surenDepo = PaylasimliDepolama(baglam, SUREN_DOSYASI, hemen = true),
        oturumDosyasi = UygulamaDosyasi(File(baglam.filesDir, OTURUM_DOSYASI)),
        karantinaDosyasi = UygulamaDosyasi(File(baglam.filesDir, KARANTINA_DOSYASI)), io = Dispatchers.IO,
    )

    private val ilk = runCatching { d.hepsi() }.gunlukle("depo.ilk_okuma").getOrDefault(emptyMap())
    /** Ayrı süren kaydı; eski sürümün ana dosyadaki süren kaydı ilk yazımda taşınır (yoksa ana dosyadan okunur). */
    private val ilkSuren: String? = if (surenDepo === d) ilk[SUREN]
        else runCatching { surenDepo.hepsi()[SUREN] }.gunlukle("depo.suren_okuma").getOrNull() ?: ilk[SUREN]
    @Volatile private var anaDosyadaSuren = surenDepo !== d && ilk[SUREN] != null

    private val _dersler = MutableStateFlow(coz(ilk[DERSLER]) { dersCoz(it) })
    /** Oturum kuyruğu: [oturumlarHazir] olana dek boş; okuma [oturumlariHazirla] ile [io]'da, ilk gerektiğinde. */
    private val oturumlar = MutableStateFlow<List<Pair<Oturum, Boolean>>>(emptyList())
    /** Oturum kuyruğunun bütün okuma-değiştirme-yazma işleri bu kilitle sıralanır (dosya sırası = bellek sırası). */
    private val oturumKilidi = Mutex()
    @Volatile private var oturumlarHazir = false
    /**
     * Kuyruk dosyasında çözülemeyen ve karantinaya da yazılamayan ham satırlar: her kuyruk yazımında dosyanın sonuna
     * aynen geri yazılır (karantina yazılabilene dek kaybolmasınlar). [oturumKilidi] altında değişir.
     */
    private var bozukSatirlar: List<String> = emptyList()
    /** Eski sürümün ana kayıttaki kuyruğu (taşınana dek). */
    @Volatile private var eskiOturumlar: String? = ilk[OTURUMLAR]
    private val _sonEsitleme = MutableStateFlow(ilk[SON_ESITLEME]?.let { zamanOku(it) })
    private val _siteler = MutableStateFlow(coz(ilk[SITELER]) { siteCoz(it) })
    private val _esitlemeAcik = MutableStateFlow(ilk[ESITLEME_ACIK] != "0")
    private val _hatirlatmaAcik = MutableStateFlow(ilk[HATIRLATMA_ACIK] != "0")
    private val _pcDersiGoster = MutableStateFlow(ilk[PC_DERSI_GOSTER] != "0")
    @Volatile private var sonSecilen: Long? = ilk[SON_SECILEN]?.toLongOrNull()
    @Volatile private var suren: SurenOturum? = ilkSuren?.let { runCatching { surenCoz(it) }.gunlukle("depo.suren_coz").getOrNull() }
    @Volatile private var pcDurumu: PcDurumu? = null
    @Volatile private var molaBakiye: MolaBakiyesi? = ilk[MOLA_BAKIYE]?.let { runCatching { molaBakiyeCoz(it) }.gunlukle("depo.mola_bakiye_coz").getOrNull() }
    /**
     * Gönderildi işaretlenmiş ama PC mola bakiyesi o andan sonra okunmamış oturumlar (uuid -> işaret anı, epoch ms).
     * Kalıcı: POST ile durum arasında süreç ölse de bayat bakiye şişmesin. Bkz. [molaHesabindakiOturumlar].
     */
    @Volatile private var molaBekleyen: Map<String, Long> = molaBekleyenCoz(ilk[MOLA_BEKLEYEN])
    private val molaBekleyenKilidi = Any()
    @Volatile private var engel: EngelBilgisi? = null
    private val kimlikKilidi = Any()
    private val _pcGecmisi = MutableStateFlow(gecmisOku())
    private val gecmisKilidi = Mutex()
    /** Telefonda eklenen derslerin PC kimlikleri (geçici negatif -> PC); kalıcı ([dersKimligiDegistir]). */
    @Volatile private var dersEslesme: Map<Long, Long> = eslesmeCoz(ilk[DERS_ESLESME])
    /** Eşlemesi olan geçici kimlik yeniden verilmez (yoksa eski eşleme yeni dersin oturumunu başka derse çevirirdi). */
    private var geciciKimlik = minOf(-1L, (_dersler.value.minOfOrNull { it.id } ?: 0L) - 1,
        (dersEslesme.keys.minOrNull() ?: 0L) - 1)

    init {
        // Telefonda eklenen dersle başlatılmış süren oturum var ama ders listede yok (eski sürüm listeyi `apply` ile
        // yazıyordu; süreç hemen ölürse liste yazımı kaybolabiliyordu): ders süren kayıttan (adı ve rengiyle) geri konur.
        // Yoksa ders PC'de hiç oluşturulmaz, oturumu sonsuza dek kuyrukta kalırdı.
        suren?.ders?.let { s ->
            if (s.id < 0 && s.id !in dersEslesme && _dersler.value.none { it.id == s.id }) sahipsizDersleriEkle(listOf(s), hemen = false)
        }
    }
    /**
     * "Geri al" penceresi açık oturumlar (uuid -> bekletmenin başladığı tekdüze an): gönderilmez. Yalnız bellekte
     * (süreç ölünce kalkar; Geri al da kalmaz). Pencere kapanmadan kapsam iptal olsa bile oturum sonsuza dek kalmasın
     * diye [BEKLETME_EN_COK_NS] sonra kendiliğinden düşer.
     */
    private val bekletilen = HashMap<String, Long>()

    /** Eşlenmiş geçici ders kimliği PC kimliğine çevrilir (eşleme yoksa aynen). */
    private fun pcKimligi(id: Long): Long = if (id < 0) dersEslesme[id] ?: id else id

    // --- Dersler
    override val dersler: Flow<List<Ders>> = _dersler.asStateFlow()
    override suspend fun dersleriYaz(dersler: List<Ders>) {
        _dersler.update { eski -> dersler + eski.filter { it.id < 0 } }
        d.yaz(DERSLER, kodla(_dersler.value) { dersKodla(it) })
    }
    override suspend fun dersEkle(ad: String, renk: String, planSn: Long): Ders {
        val temiz = dersAdiTemizle(ad) ?: ad.trim()
        // Aynı adlı ders zaten varsa (PC'den gelmiş ya da az önce eklenmiş) o seçilir: PC'de de aynısı kullanılırdı.
        _dersler.value.firstOrNull { ayniDersAdi(it.ad, temiz) }?.let { return it }
        val ders = synchronized(kimlikKilidi) {
            Ders(geciciKimlik--, temiz, renk, planSn).also { yeniDersGunleriYaz((yeniDersGunleri + (it.id to bugun())).entries.toList().takeLast(50).associate { e -> e.key to e.value }) }
        }
        _dersler.update { it + ders }
        // Eşzamanlı (commit): hemen ardından gelen Başla / Durdur süren kaydı ve kuyruğu eşzamanlı yazar. Liste `apply`
        // ile yazılsaydı süreç arada ölünce oturum kuyrukta kalır, dersi listede olmazdı (PC'de oluşturulamazdı).
        withContext(io) { runCatching { d.yazHemen(DERSLER, kodla(_dersler.value) { dersKodla(it) }) }.gunlukle("depo.ders_ekle") }
        return ders
    }

    /**
     * [yeni] dersleri (listede olmayanları) listeye ekler ve listeyi yazar; geçici kimlik sayacı onların altına iner
     * (aynı geçici kimlik yeni bir derse verilip eski oturumlar ona bağlanmasın). [hemen]: eşzamanlı yazım (IO
     * iş parçacığında çağrılırken); false: `apply` (kurucuda).
     */
    private fun sahipsizDersleriEkle(yeni: List<Ders>, hemen: Boolean) {
        if (yeni.isEmpty()) return
        _dersler.update { l -> l + yeni.filter { y -> l.none { it.id == y.id } }.distinctBy { it.id } }
        synchronized(kimlikKilidi) { geciciKimlik = minOf(geciciKimlik, yeni.minOf { it.id } - 1) }
        val metin = kodla(_dersler.value) { dersKodla(it) }
        if (hemen) runCatching { d.yazHemen(DERSLER, metin) }.gunlukle("depo.sahipsiz_ders") else d.yaz(DERSLER, metin)
    }

    /**
     * Kuyrukta, listede ve eşlemede karşılığı olmayan geçici (negatif) ders kimliği taşıyan gönderilmemiş oturumların
     * dersi: süren kayıttaki ders (adıyla) ya da [kurtarilanDersAdi] adlı yer tutucu. Eşitleme bu dersi PC'de oluşturur
     * ve oturumlar gider (kullanıcı PC'de adını değiştirebilir). Yer tutucu olmasaydı bu oturumlar hiç gönderilmezdi.
     */
    private fun sahipsizDersler(liste: List<Pair<Oturum, Boolean>>): List<Ders> {
        val bilinen = _dersler.value.mapTo(HashSet()) { it.id }.apply { addAll(dersEslesme.keys) }
        val sahipsiz = liste.filter { !it.second && it.first.dersId < 0 && it.first.dersId !in bilinen }
            .map { it.first.dersId }.distinct()
        val surenDersi = suren?.ders
        return sahipsiz.map { id -> surenDersi?.takeIf { it.id == id } ?: Ders(id, kurtarilanDersAdi(id), KURTARILAN_RENK, 0L) }
    }
    override suspend fun dersKimligiDegistir(eski: Long, yeni: Ders) {
        if (eski >= 0 || yeni.id <= 0) return
        synchronized(kimlikKilidi) {
            val m = dersEslesme + (eski to yeni.id)
            // En yeniler (en negatif kimlikler) kalır: en küçük anahtar korunur, geçici kimlik tekrar verilmez.
            dersEslesme = if (m.size <= ESLESME_EN_COK) m else m.entries.sortedBy { it.key }.take(ESLESME_EN_COK)
                .associate { it.key to it.value }
            d.yaz(DERS_ESLESME, eslesmeKodla(dersEslesme))
            if (eski in yeniDersGunleri) yeniDersGunleriYaz(yeniDersGunleri - eski)
        }
        _dersler.update { l ->
            val yerel = l.firstOrNull { it.id == eski }
            val pc = yeni.copy(renk = yeni.renk.ifEmpty { yerel?.renk ?: "" }, planSn = yeni.planSn.takeIf { it > 0 } ?: yerel?.planSn ?: 0L)
            if (l.any { it.id == yeni.id }) l.filterNot { it.id == eski } else l.map { if (it.id == eski) pc else it }
                .let { if (yerel == null) it + pc else it }
        }
        d.yaz(DERSLER, kodla(_dersler.value) { dersKodla(it) })
        oturumIslemi {
            val once = oturumlar.value
            val l = once.map { (o, g) -> (if (o.dersId == eski) o.copy(dersId = yeni.id) else o) to g }
            if (l != once) oturumlariYaz(l)
        }
        // Oku-değiştir-yaz süren kilidi altında: arada sayaç yeni ders yazdıysa eski kayıt geri yazılmaz.
        surenKilidi.withLock { suren?.let { s -> if (s.ders.id == eski) surenYazKilitli(s) } }
        if (sonSecilen == eski) sonSecilenDersiYaz(yeni.id)
    }
    override suspend fun sonSecilenDers(): Long? = sonSecilen
    override suspend fun sonSecilenDersiYaz(dersId: Long) {
        val id = pcKimligi(dersId)
        sonSecilen = id
        d.yaz(SON_SECILEN, id.toString())
    }

    // --- Süren oturum
    /**
     * Süren kaydın bütün yazımları bu kilitle sıralanır (tur 3, B1/B14) ve [io]'da, eşzamanlı (`commit`) yapılır: ana
     * iş parçacığında disk yazımı yok; döndüğünde kayıt diskte. Bellek ancak disk yazımı başarılıysa güncellenir (B6):
     * yazım istisna atarsa [surenOturum] diskteki hâli göstermeye devam eder.
     */
    private val surenKilidi = Mutex()
    override suspend fun surenOturum(): SurenOturum? = suren
    override suspend fun surenOturumYaz(oturum: SurenOturum?) = surenKilidi.withLock { surenYazKilitli(oturum) }
    override suspend fun surenOturumSil(uuid: String): Boolean = surenKilidi.withLock {
        if (suren?.uuid != uuid) false else { surenYazKilitli(null); true }
    }
    override suspend fun surenOturumDegistir(uuid: String, yeni: SurenOturum?): Boolean = surenKilidi.withLock {
        if (suren?.uuid != uuid) false else { surenYazKilitli(yeni); true }
    }
    private suspend fun surenYazKilitli(oturum: SurenOturum?) {
        // Sayaç bellekte eşlenmiş geçici dersi taşıyabilir: kayıt PC kimliğiyle tutulur.
        val kayit = oturum?.let { s -> pcKimligi(s.ders.id).let { y -> if (y == s.ders.id) s else s.copy(ders = s.ders.copy(id = y)) } }
        if (kayit == suren && !anaDosyadaSuren) return
        val metin = kayit?.let { surenKodla(it) }
        withContext(io) {
            surenDepo.yazHemen(SUREN, metin)
            // Göç: eski sürümün ana dosyadaki kaydı yenisi yazıldıktan SONRA silinir (arada süreç ölürse eski okunur).
            if (anaDosyadaSuren) { d.yaz(SUREN, null); anaDosyadaSuren = false }
        }
        suren = kayit
    }

    // --- Günün molaları (B12)
    @Volatile private var gunMolalari: List<Aralik> =
        runCatching { araliklarCoz(ilk[GUN_MOLALARI].orEmpty()) }.gunlukle("depo.gun_molalari_coz").getOrDefault(emptyList())
    override suspend fun gunMolalari(): List<Aralik> = gunMolasiSakla(gunMolalari, bugun())
    override suspend fun gunMolalariYaz(molalar: List<Aralik>) {
        val l = gunMolasiSakla(molalar, bugun())
        if (l == gunMolalari) return
        gunMolalari = l
        d.yaz(GUN_MOLALARI, if (l.isEmpty()) null else araliklarKodla(l))
    }

    // --- Oturumlar
    /** Döndüğünde oturum diskte (eşzamanlı yazım); yazılamazsa istisna atar (çağıran süren kaydı silmemeli). */
    override suspend fun oturumKaydet(oturum: Oturum) {
        val y = pcKimligi(oturum.dersId)
        val kayit = if (y == oturum.dersId) oturum else oturum.copy(dersId = y)
        oturumIslemi { oturumlariYaz(oturumlar.value.filterNot { it.first.uuid == kayit.uuid } + (kayit to false)) }
    }
    override suspend fun oturumSil(uuid: String) {
        oturumIslemi {
            val once = oturumlar.value
            val l = once.filterNot { !it.second && it.first.uuid == uuid }
            if (l.size != once.size) oturumlariYaz(l)
        }
    }
    // Ders eşlemesi kuyruktan önce diske yazılır: arada süreç ölürse kuyrukta geçici (negatif) kimlik kalabilir. Gönderirken
    // eşlemeden PC kimliğine çevrilir; yoksa o oturumlar hiç gönderilmezdi.
    override suspend fun gonderilmemisOturumlar(): List<Oturum> = oturumlariHazirla().filterNot { it.second }
        .map { (o, _) -> pcKimligi(o.dersId).let { id -> if (id != o.dersId) o.copy(dersId = id) else o } }
    override suspend fun gonderilecekOturumlar(): List<Oturum> {
        val simdi = tekduzeNs()
        val bekleyen = synchronized(bekletilen) {
            bekletilen.entries.removeAll { simdi - it.value !in 0L until BEKLETME_EN_COK_NS }
            bekletilen.keys.toSet()
        }
        return gonderilmemisOturumlar().filterNot { it.uuid in bekleyen }
    }
    override fun gonderimiBeklet(uuid: String) { synchronized(bekletilen) { bekletilen[uuid] = tekduzeNs() } }
    override fun gonderimiSerbestBirak(uuid: String) { synchronized(bekletilen) { bekletilen.remove(uuid) } }
    override suspend fun gonderildiIsaretle(uuidler: Collection<String>) {
        val k = uuidler.toSet()
        if (k.isEmpty()) return
        oturumIslemi {
            val yeniGiden = oturumlar.value.filter { (o, g) -> !g && o.uuid in k }.map { it.first.uuid }
            // Önce mola bekletmesi, EŞZAMANLI (diskte): arada süreç ölürse oturum yine gönderilmemiş (hesapta) kalır,
            // çift düşülmez. Eskiden bekletme `apply` ile gecikmeli giderken kuyruk ondan önce diske inebiliyordu.
            if (yeniGiden.isNotEmpty()) {
                val an = duvarMs()
                withContext(io) { molaBekleyenDegistir(hemen = true) { m -> m + yeniGiden.associateWith { an } } }
            }
            oturumlariYaz(oturumlar.value.map { (o, g) -> o to (g || o.uuid in k) })
        }
    }
    override suspend fun molaHesabindakiOturumlar(): List<Oturum> {
        val bekleyen = molaBekleyen
        val giden = if (bekleyen.isEmpty()) emptyList() else oturumlariHazirla()
            .filter { (o, g) -> g && o.redNedeni == null && o.uuid in bekleyen }.map { it.first }
        return gonderilmemisOturumlar() + giden
    }

    private fun molaBekleyenDegistir(hemen: Boolean = false, f: (Map<String, Long>) -> Map<String, Long>) = synchronized(molaBekleyenKilidi) {
        val yeni = f(molaBekleyen).let { m ->
            if (m.size <= MOLA_BEKLEYEN_EN_COK) m else m.entries.sortedBy { it.value }.takeLast(MOLA_BEKLEYEN_EN_COK)
                .associate { it.key to it.value }
        }
        if (yeni == molaBekleyen) return@synchronized
        molaBekleyen = yeni
        if (hemen) d.yazHemen(MOLA_BEKLEYEN, molaBekleyenKodla(yeni)) else d.yaz(MOLA_BEKLEYEN, molaBekleyenKodla(yeni))
    }
    override suspend fun reddedildiIsaretle(nedenler: Map<String, String>) {
        if (nedenler.isEmpty()) return
        oturumIslemi { reddet(nedenler) }
    }
    private suspend fun reddet(nedenler: Map<String, String>) {
        oturumlariYaz(oturumlar.value.map { (o, g) ->
            val n = nedenler[o.uuid] ?: return@map o to g
            // Yalnız gönderilmemiş kayıt reddedilir (PC'ye ulaşmış kayıt "reddedildi" olamaz).
            if (g && o.redNedeni == null) o to g else o.copy(redNedeni = redNedeniTemizle(n)) to true
        })
    }
    override suspend fun oturumuParcala(uuid: String, parcalar: List<Oturum>, kirpilan: Oturum?): Boolean {
        // Süren kayıt hâlâ bu kimliği taşıyorsa (Durdur yarıda kaldı) bölünmez: açılışta "biten oturum kuyrukta mı"
        // denetimi bu kimliğe bakar. Süren kayıt temizlenince sonraki eşitlemede bölünür.
        if (suren?.uuid == uuid) return false
        return oturumIslemi { parcala(uuid, parcalar, kirpilan) }
    }
    private suspend fun parcala(uuid: String, parcalar: List<Oturum>, kirpilan: Oturum?): Boolean {
        val l = oturumlar.value
        val i = l.indexOfFirst { !it.second && it.first.uuid == uuid }
        if (i < 0) return false
        run {
            val mevcut = l.mapTo(HashSet()) { it.first.uuid }
            // Kayıt PC kimliğiyle tutulur (oturumKaydet gibi); aynı kimlikli kayıt zaten varsa yenisi eklenmez.
            val yeni = parcalar.map { p -> pcKimligi(p.dersId).let { y -> if (y == p.dersId) p else p.copy(dersId = y) } to false } +
                listOfNotNull(kirpilan?.let { k ->
                    (pcKimligi(k.dersId).let { y -> if (y == k.dersId) k else k.copy(dersId = y) })
                        .copy(redNedeni = redNedeniTemizle(k.redNedeni ?: KIRPILAN_RED_NEDENI)) to true
                })
            oturumlariYaz(l.subList(0, i) + yeni.filterNot { it.first.uuid in mevcut } + l.subList(i + 1, l.size))
        }
        return true
    }
    override fun reddedilenOturumlar(): Flow<List<Oturum>> = hazirAkis(
        oturumlar.map { l -> l.filter { it.second && it.first.redNedeni != null }.map { it.first } })
    // Gün PC'nin mantıksal günü (gün başlangıç saati PC geçmişinden; değişince akış yeniden hesaplanır).
    override fun gununOturumlari(gun: LocalDate): Flow<List<Oturum>> = hazirAkis(
        combine(oturumlar, _pcGecmisi) { l, g -> l.map { it.first }.filter { oturumGunu(it, g.gunBaslangicSaati) == gun } })
    override fun donemOturumlari(bas: LocalDate, bit: LocalDate): Flow<List<Oturum>> = hazirAkis(
        combine(oturumlar, _pcGecmisi) { l, gc ->
            l.map { it.first }.filter { val g = oturumGunu(it, gc.gunBaslangicSaati); !g.isBefore(bas) && !g.isAfter(bit) }
        })

    /** Kuyruk okunmadan akış başlamaz (açılışta boş liste "bugün 0" diye görünmesin). */
    private fun <T> hazirAkis(a: Flow<T>): Flow<T> = flow { oturumlariHazirla(); emitAll(a) }

    /**
     * Kilitli okuma-değiştirme-yazma; kuyruk henüz okunmadıysa önce okunur. Kuyruk dosyası okunamıyorsa istisna
     * atar ve [f] HİÇ çalışmaz: okunamayan kuyruğun yerine yalnız yeni kaydı içeren bir dosya yazılmaz (çağıran
     * süren kaydı silmez; sonraki çağrı yeniden okur).
     */
    private suspend fun <T> oturumIslemi(f: suspend () -> T): T = oturumKilidi.withLock { hazirlaKilitli(); f() }

    /**
     * Kuyruğun güncel hâli (ilk çağrıda dosyadan okunur). Okuma yolu (ekranlar, eşitleme, mola hesabı) çökmesin diye
     * okuma hatası burada yutulur ve günlüğe yazılır, ama kuyruk HAZIR SAYILMAZ: bellek boş kalır, sonraki çağrı
     * dosyayı yeniden okur. Yazım yolu ([oturumIslemi]) aynı durumda istisna atar.
     */
    private suspend fun oturumlariHazirla(): List<Pair<Oturum, Boolean>> {
        if (!oturumlarHazir) oturumKilidi.withLock { yutVeGunlukle("depo.kuyruk_okuma") { hazirlaKilitli() } }
        return oturumlar.value
    }

    /**
     * Kuyruğu [io]'da okur. Dosya varsa esastır (eski anahtar artık gereksiz: silinir). Dosya YOKSA eski sürümün
     * anahtarı çözülür, ÖNCE dosyaya yazılır, SONRA anahtar silinir (arada süreç ölürse sonraki açılışta yine
     * anahtardan taşınır; dosya yazılamazsa anahtar kalır). Dosya VAR AMA OKUNAMIYORSA istisna yukarı çıkar ve kuyruk
     * hazır işaretlenmez ("dosya yok" sayılsaydı ilk yazım gönderilmemiş bütün oturumları silerdi). Çözülemeyen satır
     * kuyruktan çıkar ama silinmez: karantina dosyasına eklenir; o da yazılamazsa sonraki kuyruk yazımlarında
     * aynen korunur ([bozukSatirlar]). Kilit tutulurken çağrılır.
     */
    private suspend fun hazirlaKilitli() {
        if (oturumlarHazir) return
        val eski = eskiOturumlar
        val (liste, dosyada) = withContext(io) {
            val metin = oturumDosyasi.oku()
            if (metin != null) {
                val okuma = kuyrukOku(metin)
                if (okuma.bozuk.isNotEmpty()) {
                    val tasindi = runCatching { karantinayaEkle(okuma.bozuk) }.gunlukle("depo.karantina").isSuccess
                    bozukSatirlar = if (tasindi) emptyList() else okuma.bozuk
                }
                okuma.liste to true
            } else {
                val l = coz(eski) { kayitliOturumCoz(it) }
                l to (eski != null && runCatching { oturumDosyasi.yaz(kuyrukKodla(l)) }.gunlukle("depo.kuyruk_tasima").isSuccess)
            }
        }
        oturumlar.value = liste
        oturumlarHazir = true
        sahipsizDersler(liste).takeIf { it.isNotEmpty() }?.let { k ->
            HataGunlugu.olay("depo.sahipsiz_oturum", "kurtarildi")
            withContext(io) { sahipsizDersleriEkle(k, hemen = true) }
        }
        if (eski != null && dosyada) {
            eskiOturumlar = null
            d.yaz(OTURUMLAR, null)
        }
    }

    /** Karantinaya [satirlar]'ı ekler (tekrarsız, en çok [KARANTINA_EN_COK] satır, en yeniler). [io]'da çağrılır. */
    private fun karantinayaEkle(satirlar: List<String>) {
        val mevcut = karantinaDosyasi.oku()?.split('\n')?.filter { it.isNotEmpty() }.orEmpty()
        val yeni = (mevcut + satirlar).distinct().takeLast(KARANTINA_EN_COK)
        if (yeni != mevcut) karantinaDosyasi.yaz(yeni.joinToString("\n"))
    }

    /**
     * PC'ye gönderilmiş oturumlar son [SAKLAMA_GUN] gün (bugün dahil) saklanır — İstatistik Hafta/Ay ve "son 30 gün"
     * grafiği için; daha eskileri kayıttan atılır. Boyut sınırı: en çok [AZAMI_GONDERILMIS] gönderilmiş oturum (en
     * yeniler) kalır. Gönderilmemişlere dokunulmaz (PC'ye ulaşana dek tek kayıt onlar).
     *
     * Kodlama ve yazım [io]'da, eşzamanlı: döndüğünde kuyruk diskte. Bellek ([oturumlar]) ancak disk yazımı başarılıysa
     * [yeni]'ye geçer (tur 3, B6): yazım istisna atarsa bellek ve disk ayrışmaz (eşitleme diske inmemiş bir oturumu
     * göndermez, çağıran süren kaydı silmez). Saklama günü [saklamaGunu] ile: duvar saati ileri alınsa da kayıt silinmez
     * (B7). [oturumKilidi] tutulurken çağrılır.
     */
    private suspend fun oturumlariYaz(yeni: List<Pair<Oturum, Boolean>>) {
        val l = saklananlar(yeni, saklamaGunu(yeni, bugun()))
        val bozuk = bozukSatirlar
        withContext(io) {
            val metin = kuyrukKodla(l)
            oturumDosyasi.yaz(if (bozuk.isEmpty()) metin else metin + "\n" + bozuk.joinToString("\n"))
        }
        oturumlar.value = l
    }

    // --- Önbellek
    override suspend fun pcDurumOnbellegi(): PcDurumu? = pcDurumu
    override suspend fun pcDurumOnbellegiYaz(durum: PcDurumu) {
        pcDurumu = durum
        // Kural gelmediyse (eski PC ya da okunamadı) son bilinen kural kalır.
        val m = MolaBakiyesi(durum.molaBakiyeSn, durum.alindi, durum.molaKurali ?: molaBakiye?.kurallar.orEmpty())
        if (m != molaBakiye) { molaBakiye = m; d.yaz(MOLA_BAKIYE, molaBakiyeKodla(m)) }
        // Bu bakiye, alındığı andan önce gönderilmiş oturumları içerir: onlar artık yerelden sayılmaz. Alınma anı
        // bilinmiyorsa (eski yol) hepsi içeriyor sayılır.
        val alindiMs = durum.alindi?.toInstant()?.toEpochMilli()
        molaBekleyenDegistir { b -> if (alindiMs == null) emptyMap() else b.filterValues { it > alindiMs } }
    }
    override suspend fun pcDurumOnbellegiSil() {
        pcDurumu = null
        molaBakiye = null
        d.yaz(MOLA_BAKIYE, null)
        molaBekleyenDegistir { emptyMap() }
    }
    override suspend fun molaBakiyesi(): MolaBakiyesi? = molaBakiye
    override suspend fun engelOnbellegi(): EngelBilgisi? = engel
    override suspend fun engelOnbellegiYaz(engel: EngelBilgisi) { this.engel = engel }
    override val sonEsitleme: Flow<OffsetDateTime?> = _sonEsitleme.asStateFlow()
    override suspend fun sonEsitlemeYaz(zaman: OffsetDateTime) {
        _sonEsitleme.value = zaman
        d.yaz(SON_ESITLEME, zaman.toString())
    }

    // --- PC ders geçmişi
    override val pcGecmisi: StateFlow<PcGecmisi> = _pcGecmisi.asStateFlow()

    /** Dosya yoksa/bozuksa kapsam da yok sayılır: "çekildi" denip günleri olmayan geçmiş, PC'ye gitmiş oturumları yutmasın. */
    private fun gecmisOku(): PcGecmisi {
        val metin = runCatching { gecmisDosyasi.oku() }.gunlukle("depo.gecmis_oku").getOrNull() ?: return PcGecmisi()
        if (!GecmisBicimi.gecerliMi(metin)) return PcGecmisi()          // bozuk başlık: kapsam da yok sayılır
        val g = runCatching { GecmisBicimi.coz(metin) }.gunlukle("depo.gecmis_coz").getOrNull() ?: return PcGecmisi()
        return g.copy(kapsamlar = GecmisBicimi.kapsamCoz(ilk[GECMIS_KAPSAM]))
    }

    override suspend fun pcGecmisiYaz(sayfa: GecmisSayfasi, kapsamBas: LocalDate?, kapsamBit: LocalDate?, alindi: OffsetDateTime) {
        gecmisKilidi.withLock {
            val eski = _pcGecmisi.value
            val yeni = eski.sayfaEkle(sayfa, kapsamBas, kapsamBit, alindi)
            // Önce gün dosyası, sonra kapsam: yarıda kalırsa kapsam eski kalır (çift sayım değil, en çok eksik yerel ek).
            if (yeni.copy(kapsamlar = emptyList()) != eski.copy(kapsamlar = emptyList()) || eski.bos) {
                withContext(Dispatchers.IO) { gecmisDosyasi.yaz(GecmisBicimi.kodla(yeni)) }
            }
            d.yaz(GECMIS_KAPSAM, GecmisBicimi.kapsamKodla(yeni.kapsamlar))
            _pcGecmisi.value = yeni
        }
    }

    override suspend fun pcGecmisiSil() {
        gecmisKilidi.withLock {
            _pcGecmisi.value = PcGecmisi()
            d.yaz(GECMIS_KAPSAM, null)
            withContext(Dispatchers.IO) { gecmisDosyasi.yaz(null) }
        }
    }

    // --- Haftalık program önbelleği
    @Volatile private var programlar: List<ProgramHaftasi> = runCatching { ProgramBicimi.coz(ilk[PROGRAM]) }.gunlukle("depo.program_coz").getOrDefault(emptyList())
    private val programKilidi = Any()

    override suspend fun programOnbellegi(hafta: LocalDate): ProgramHaftasi? {
        val p = ProgramKurallari.pazartesi(hafta)
        // Bağlantısızken yapılan değişiklikler de görünsün (hatırlatmalar, Ana sayfa kartı); imza PC'ninki kalır.
        return programlar.lastOrNull { it.hafta == p }?.let { YerelProgram.uygula(it, kuyruk.bekleyen) }
    }

    override suspend fun programOnbellegiYaz(program: ProgramHaftasi) {
        synchronized(programKilidi) {                // yazım sırası = bellek sırası (eski metin yenisini ezmesin)
            val korunan = program.saatleriKoru(programlar.lastOrNull { it.hafta == program.hafta })
            programlar = ProgramBicimi.ekle(programlar, korunan)
            d.yaz(PROGRAM, ProgramBicimi.kodla(programlar))
        }
    }

    override suspend fun programOnbellegiSil() {
        synchronized(programKilidi) {
            programlar = emptyList(); d.yaz(PROGRAM, null)
            kuyruk = ProgramKuyrugu(); d.yaz(PROGRAM_KUYRUGU, null)
        }
    }

    // --- Bağlantısızken yapılan program değişiklikleri
    @Volatile private var kuyruk: ProgramKuyrugu = runCatching { YerelProgram.coz(ilk[PROGRAM_KUYRUGU]) }.gunlukle("depo.program_kuyrugu_coz").getOrDefault(ProgramKuyrugu())

    override suspend fun programKuyrugu(): ProgramKuyrugu = kuyruk

    override suspend fun programKuyruguDegistir(degis: (ProgramKuyrugu) -> ProgramKuyrugu?): Boolean =
        synchronized(programKilidi) {
            val yeni = degis(kuyruk) ?: return@synchronized false
            kuyruk = yeni
            d.yaz(PROGRAM_KUYRUGU, if (yeni.bekleyen.isEmpty() && yeni.notlar.isEmpty()) null else YerelProgram.kodla(yeni))
            true
        }

    // --- Telefonda eklenen dersin günü (geçici kimlik -> gün; PC kimliği gelince silinir)
    @Volatile private var yeniDersGunleri: Map<Long, LocalDate> = runCatching {
        ilk[YENI_DERS_GUNU].orEmpty().split(';').filter { it.isNotEmpty() }.associate { p ->
            val (k, g) = p.split('='); k.toLong() to LocalDate.parse(g)
        }
    }.gunlukle("depo.yeni_ders_gunleri_coz").getOrDefault(emptyMap())

    private fun yeniDersGunleriYaz(m: Map<Long, LocalDate>) {
        yeniDersGunleri = m
        d.yaz(YENI_DERS_GUNU, if (m.isEmpty()) null else m.entries.joinToString(";") { "${it.key}=${it.value}" })
    }

    override suspend fun yeniDersGunu(dersId: Long): LocalDate? = yeniDersGunleri[dersId]

    // --- Tercihler
    override val esitlemeAcik: StateFlow<Boolean> = _esitlemeAcik.asStateFlow()
    override fun esitlemeAcikYaz(acik: Boolean) {
        _esitlemeAcik.value = acik
        d.yaz(ESITLEME_ACIK, if (acik) "1" else "0")
    }
    override val hatirlatmaAcik: StateFlow<Boolean> = _hatirlatmaAcik.asStateFlow()
    override fun hatirlatmaAcikYaz(acik: Boolean) {
        _hatirlatmaAcik.value = acik
        d.yaz(HATIRLATMA_ACIK, if (acik) "1" else "0")
    }
    override val pcDersiGoster: StateFlow<Boolean> = _pcDersiGoster.asStateFlow()
    override fun pcDersiGosterYaz(acik: Boolean) {
        _pcDersiGoster.value = acik
        d.yaz(PC_DERSI_GOSTER, if (acik) "1" else "0")
    }

    // --- Site hedefleri
    override val siteHedefleri: Flow<List<SiteHedefi>> = _siteler.asStateFlow()
    override suspend fun siteHedefiYaz(hedef: SiteHedefi) {
        _siteler.update { l -> l.filterNot { it.alan == hedef.alan } + hedef }
        d.yaz(SITELER, kodla(_siteler.value) { siteKodla(it) })
    }
    override suspend fun siteHedefiSil(alan: String) {
        _siteler.update { l -> l.filterNot { it.alan == alan } }
        d.yaz(SITELER, kodla(_siteler.value) { siteKodla(it) })
    }

    internal companion object : DepoKayitlari() {
        const val DOSYA = "opus_depo"
        /** Süren oturumun ayrı tercih dosyası (bulgu 12). */
        const val SUREN_DOSYASI = "opus_suren"
        /** Oturum kuyruğu dosyası (`filesDir`; tur 2, B3). */
        const val OTURUM_DOSYASI = "oturumlar.txt"
        /** Oturum kuyruğunun ana kayıttaki anahtarı ([oturumDosyasi] verilmediğinde; testler). */
        const val OTURUM_KAYDI = "oturum_kuyrugu"
        /** Çözülemeyen kuyruk satırlarının karantina dosyası (`filesDir`; oturumlar.txt gibi cihaz aktarımında taşınır). */
        const val KARANTINA_DOSYASI = "oturumlar_karantina.txt"
        /** Karantinanın ana kayıttaki anahtarı ([karantinaDosyasi] verilmediğinde; testler). */
        const val KARANTINA_KAYDI = "oturum_karantinasi"
        const val KARANTINA_EN_COK = 200
        /** Kuyruk dosyasının ilk satırı (biçim sürümü). */
        const val KUYRUK_BASLIGI = "carbon-oturumlar 2"
        const val DERSLER = "dersler"
        const val SON_SECILEN = "son_secilen"
        const val SUREN = "suren_oturum"
        /** Eski sürümün (çift URL kodlu, tek dizge) kuyruk anahtarı: yalnız taşıma için okunur. */
        const val OTURUMLAR = "oturumlar"
        /** Günün molaları (B12): "bas~bit;..." */
        const val GUN_MOLALARI = "gun_molalari"
        const val GUN_MOLASI_EN_COK = 100
        const val SON_ESITLEME = "son_esitleme"
        const val ESITLEME_ACIK = "esitleme_acik"
        const val HATIRLATMA_ACIK = "hatirlatma_acik"
        const val PC_DERSI_GOSTER = "pc_dersi_goster"
        const val SITELER = "site_hedefleri"
        const val GECMIS_KAPSAM = "pc_gecmis_kapsam"
        const val PROGRAM = "program_onbellek"
        const val PROGRAM_KUYRUGU = "program_kuyrugu"
        const val YENI_DERS_GUNU = "yeni_ders_gunu"
        /** PC'nin son bildirdiği mola hakkı: "sn,alindi" (20 Aralık). */
        const val MOLA_BAKIYE = "mola_bakiye"
        /** Gönderilmiş ama PC mola bakiyesine henüz yansımamış oturumlar: "uuid@ms" noktalı virgülle (bulgu 2). */
        const val MOLA_BEKLEYEN = "mola_bekleyen"
        const val MOLA_BEKLEYEN_EN_COK = 500
        /** Telefonda eklenen derslerin PC kimlikleri: "eski:yeni" virgülle. */
        const val DERS_ESLESME = "ders_eslesme"
        const val ESLESME_EN_COK = 200
        /** Kurtarılan (adı kaybolmuş) dersin rengi: "+ Yeni ders" ile aynı yeşil. */
        const val KURTARILAN_RENK = "#35C987"
        /** "Geri al" bekletmesinin güvenlik sınırı (pencere 3 sn; kapsam iptal olsa da oturum en geç bu süre sonra gider). */
        const val BEKLETME_EN_COK_NS = 120_000_000_000L
        /** `filesDir` altında; data_extraction_rules.xml'de yedek/aktarma dışı. */
        const val GECMIS_DOSYASI = "pc_gecmis.txt"

        /** Gönderilmiş oturumların saklandığı gün sayısı (bugün dahil). */
        const val SAKLAMA_GUN = 35L
        /** Saklanan gönderilmiş oturum üst sınırı (depo boyutu; ~günde 28 oturum × 35 gün). */
        const val AZAMI_GONDERILMIS = 1000

        /**
         * PC'nin kalıcı reddettiği (PC'de OLMAYAN) oturumlar daha uzun saklanır: telefon istatistiğinde tek kayıtları
         * onlardır (20 Aralık). Süre ve sayı sınırı ayrı.
         */
        const val REDDEDILEN_SAKLAMA_GUN = 400L
        const val AZAMI_REDDEDILEN = 300
    }
}
