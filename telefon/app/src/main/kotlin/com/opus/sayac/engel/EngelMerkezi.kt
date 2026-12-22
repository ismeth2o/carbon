package com.opus.sayac.engel

import android.content.BroadcastReceiver
import android.content.Context
import android.content.IntentFilter
import android.content.Intent
import android.os.Looper
import android.os.Handler
import android.content.SharedPreferences
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import com.opus.sayac.veri.AcilKurali
import com.opus.sayac.veri.BaglantiEngeli
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelOlayDefteri
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.EngelOlayiTuru
import com.opus.sayac.veri.OncekiAcilis
import com.opus.sayac.veri.PaylasimliDepolama
import com.opus.sayac.veri.androidKapanislari
import com.opus.sayac.veri.gunlukle
import com.opus.sayac.veri.durumKirilmasi
import com.opus.sayac.veri.CihazAni
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.YerelEk
import com.opus.sayac.veri.YerelTakvimKurali
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.time.Duration
import java.time.OffsetDateTime


/**
 * Süreç içi tek engel merkezi: kalıcı hâl (SharedPreferences), ağ bilgisi, servis durumu ve ui'ya giden durum satırı.
 * Denetleyici (ui tarafı), VPN servisi ve açılış alıcısı aynı merkezi kullanır; servis süreç ölüp yeniden
 * başlatıldığında (START_STICKY) da hâli buradan diskten okur.
 */
internal object EngelMerkezi {
    private const val ETIKET = "OpusEngel"
    private const val TERCIH_DOSYASI = "opus_engel"
    /** Bulgu 5: engel kırılma defteri (yedek/aktarma dışı: res/xml/data_extraction_rules.xml). */
    private const val OLAY_DOSYASI = "opus_engel_olay"

    private lateinit var uyg: Context
    private lateinit var tercihler: SharedPreferences
    @Volatile private var kuruldu = false

    private val _hali = MutableStateFlow(EngelHali())
    val hali: StateFlow<EngelHali> = _hali.asStateFlow()

    /** Saatli engel takvimi (hâlin parçası; ui ayrı izler). */
    private val _takvim = MutableStateFlow<TakvimCizelgesi?>(null)
    val takvim: StateFlow<TakvimCizelgesi?> = _takvim.asStateFlow()

    /** Telefondan eklenip PC'ye henüz ulaşmamış saatler (hâlin parçası; ui ayrı izler). */
    private val _yerelTakvim = MutableStateFlow<List<YerelEk>>(emptyList())
    val yerelTakvim: StateFlow<List<YerelEk>> = _yerelTakvim.asStateFlow()

    private val _ag = MutableStateFlow(AgBilgisi())
    val ag: StateFlow<AgBilgisi> = _ag.asStateFlow()

    /** Bulgu 5: engel etkinken olan kırılmaların defteri (PC'ye eşitlemede gider; veri/EngelOlayi.kt). */
    private lateinit var olayDefteri: EngelOlayDefteri
    /** Son hesaplanan durum satırı (kırılmaya GEÇİŞ için; süreç açılışında bilinmez). */
    @Volatile private var sonDurum: EngelDurumu? = null

    /** Bulgu 4: VPN'in arka plandan başlatılamaması (EngelBaslatma.kt). */
    private val baslatma = BaslatmaIzleyici()
    @Volatile private var baslatmaUyarisi = false

    private val _servisCalisiyor = MutableStateFlow(false)
    val servisCalisiyor: StateFlow<Boolean> = _servisCalisiyor.asStateFlow()

    private val _durum = MutableStateFlow<EngelDurumu>(EngelDurumu.Hazir(acik = false, bitis = null))
    val durum: StateFlow<EngelDurumu> = _durum.asStateFlow()

    /** A6: PC ders engelinin bağlantı görünümü (duvar saatinde; ui satırı). */
    private val _baglanti = MutableStateFlow<BaglantiEngeli?>(null)
    val baglanti: StateFlow<BaglantiEngeli?> = _baglanti.asStateFlow()

    /** Saat değişince artar; servis bunu izleyip kararı yeniler. */
    private val _saatOlayi = MutableStateFlow(0L)
    val saatOlayi: StateFlow<Long> = _saatOlayi.asStateFlow()

    @Volatile private var taban: SaatTabani? = null
    /** Telefonun kendi tabanı (PC saatine çekilmez; saatli engel ikinci saatle de değerlendirilir, bkz. EngelHali.kaymaSn). */
    @Volatile private var kendiTaban: SaatTabani? = null
    /** Bu açılıştaki ilk PC tabanı: sonraki PC saatleri buna göre denetlenir (GuvenliSaat.pcSaatiKabul). */
    @Volatile private var pcIlk: SaatTabani? = null
    /** Süren saatli engelin açılıştan geçen süreyle ölçülen kalan süresi (kalıcı; saatlerden bağımsız). */
    @Volatile private var takvimKalan: KalanSure? = null
    /** A6: PC ders engelinin bağlantı koruması (kalan süre, açılıştan geçen süreyle; kalıcı). BaglantiKorumasi. */
    @Volatile private var dersKalan: KalanSure? = null
    /** G11-1: hiç geri gitmeyen "görülen en geç an" (yalnız acil gününün sonu görüldü işareti için; GorulenEnGec). */
    @Volatile private var enGec: SaatTabani? = null
    /** Bütün saat kavramlarının kalıcı kaydı ve açılış kuralları (bulgu 8; anahtar tablosu SaatKaydi.kt'de). */
    private lateinit var saatKaydi: SaatKaydi

    /** Kurcalamaya dayanıklı "şimdi" (GuvenliSaat). Tüm engel kararları bununla verilir. */
    fun simdi(): OffsetDateTime = GuvenliSaat.zaman(simdiMs())

    private fun simdiMs(): Long = simdiMs(SystemClock.elapsedRealtime())

    private fun simdiMs(gecenMs: Long): Long = taban?.simdiMs(gecenMs) ?: System.currentTimeMillis()

    /** G15 K11: ders sayacının çapa anı (SayacCapasi): karar saati, alt sınırı geri gitmeyen iki saatin erkeni. */
    fun sayacSimdi(): OffsetDateTime = GuvenliSaat.zaman(capaMs(SystemClock.elapsedRealtime()))

    private fun capaMs(g: Long): Long = SayacCapasi.capaMs(simdiMs(g), enGec?.simdiMs(g), kendiTaban?.simdiMs(g))

    /**
     * G15 K12: telefon yeniden başlatıldıysa önceki açılışta (henüz işlenmemiş en erken) son görülen sayaç anı
     * (epoch ms, [sayacSimdi] çerçevesi) ve kapanışın görülüp görülmediği. Okumak silmez (bulgu 13): ders sayacı kararı
     * uyguladıktan sonra [oncekiAcilisIslendi] çağırır; arada süreç ölürse sonraki açılışta yeniden değerlendirilir.
     */
    fun oncekiAcilis(): OncekiAcilis? {
        if (!kuruldu) return null
        return synchronized(this) { runCatching { saatKaydi.oncekiAcilis() }.gunlukle("engel.onceki_acilis").getOrNull() }
    }

    fun oncekiAcilisIslendi() {
        if (!kuruldu) return
        synchronized(this) { runCatching { saatKaydi.oncekiAcilisIslendi() }.gunlukle("engel.onceki_acilis_islendi") }
    }

    /** G15 K12: ders sürerken düzenli çağrılır: son görülen anlar (ve kalan süreler) kalıcı yazılır. */
    fun nabiz() {
        if (!kuruldu) return
        synchronized(this) { korumaYaz(_hali.value) }
    }

    /** [simdi] anına göre bir an, açılıştan geçen süre (elapsedRealtime) cinsinden. */
    fun gecenSureye(an: OffsetDateTime): Long =
        SystemClock.elapsedRealtime() + (an.toInstant().toEpochMilli() - simdiMs())

    /** Güvenli çerçevedeki bir anı ekranda gösterilecek duvar saatine çevirir. */
    fun duvaraCevir(an: OffsetDateTime?): OffsetDateTime? =
        an?.minus(Duration.ofMillis(simdiMs() - System.currentTimeMillis()))

    /** ui'nın duvar saatiyle hesapladığı bitişi güvenli çerçeveye çevirir. */
    fun cerceveye(bitis: OffsetDateTime?): OffsetDateTime? =
        GuvenliSaat.cerceveyeCevir(bitis, OffsetDateTime.now(), simdi())

    private fun acilisSayaci(): Int =
        runCatching { Settings.Global.getInt(uyg.contentResolver, Settings.Global.BOOT_COUNT) }.getOrDefault(-1)

    private fun tabaniKur() {
        saatKaydi = SaatKaydi(TercihSaatSaklama(uyg.getSharedPreferences(SaatKaydi.DOSYA, Context.MODE_PRIVATE)))
        // Açılış kuralları (aynı açılışta tabanlar korunur, yeniden başlatmada yeniden kurulur, önceki açılışın sayaç
        // son anı devralınır) SaatKaydi.acilistaKur'da; birim testli.
        val a = saatKaydi.acilistaKur(acilisSayaci(), SystemClock.elapsedRealtime(), System.currentTimeMillis())
        taban = a.taban
        kendiTaban = a.kendi
        enGec = a.enGec
        pcIlk = a.pcIlk
        takvimKalan = a.takvimKalan
        dersKalan = a.dersKalan
    }

    private fun kendiYaz(t: SaatTabani) {
        kendiTaban = t
        saatKaydi.kendiYaz(t)
    }

    /** Duvar saati ile karar saati uyuşuyorsa kendi taban duvar saatine çekilir (yalnız ikisi birlikte; aynı açılışta ileri değil). */
    private fun kendiniDogrula() {
        val k = kendiTaban ?: return
        val g = SystemClock.elapsedRealtime()
        val a = acilisSayaci()
        val y = GuvenliSaat.kendiTabanGuncelle(
            k, System.currentTimeMillis(), simdiMs(g), g, a,
            kararPcden = GuvenliSaat.ayniAcilis(pcIlk, a, g) && taban == pcIlk,    // karar = bu açılışın ilk PC tabanı
        )
        if (y != k) kendiYaz(y)
        // G11-1: duvar saati ile bu açılışın PC saati uyuşuyorsa görülen en geç an ileri çekilir (hiç geri gitmez)
        enGec?.let { e ->
            val pc = if (GuvenliSaat.ayniAcilis(pcIlk, a, g)) simdiMs(g) else null
            enGec = GorulenEnGec.uyusunca(e, System.currentTimeMillis(), pc, g, a)
        }
    }

    /** Hâle güvenli saat bilgilerini ekler: kendi saat kayması ve süren saatli engelin kalıcı kalan süresi. */
    private fun saatEkle(h: EngelHali): EngelHali {
        val g = SystemClock.elapsedRealtime()
        // G15 K13 (G05-2): açılış sayacına güvenmeden (ADB ile boot_count değiştirilse de kalan erken bitmez)
        val kalan = takvimKalan?.let { BaglantiKorumasi.kalanSikiMs(it, g) } ?: 0L
        val koruma = if (kalan > 0L) GuvenliSaat.zaman(simdiMs(g) + kalan) else null
        val dk = BaglantiKorumasi.guncel(dersKalan, g, acilisSayaci())?.kalanMs ?: 0L
        val dersKoruma = if (dk > 0L) GuvenliSaat.zaman(simdiMs(g) + dk) else null
        // G11-1: acil gününün sonu görülen en geç anla da işaretlenir (kendi saat geri çekilse de; yalnız büyür)
        val takvim = enGec?.let { e -> h.takvim?.let { AcilKurali.gecenGunuIsle(it, Math.floorDiv(e.simdiMs(g), 1000L)) } } ?: h.takvim
        // Telefondan eklenen saatler: süresi geçenler kalıcı kilitlenir; süresi açık olanlar koruma süresine yazılmaz.
        val a = cihazAni(g)
        val yerel = YerelTakvimKurali.suresiGecenleriKilitle(h.yerelEkler, a)
        val acik = yerel.filter { YerelTakvimKurali.duzenlenebilir(it, a) }.mapTo(HashSet()) { it.id }
        // Süre bitince alarm: kalan (açılıştan geçen süreyle) karar saatine eklenir; saat oynatılsa da kaymaz.
        val enAzKalan = yerel.filter { it.id in acik }.minOfOrNull { YerelTakvimKurali.kalanMs(it, a) }
        val ekSiniri = enAzKalan?.let { Math.floorDiv(simdiMs(g), 1000L) + (it + 999L) / 1000L + 1L }
        return h.copy(kaymaSn = kaymaSn(), takvimKoruma = koruma, dersKoruma = dersKoruma, takvim = takvim,
            yerelEkler = yerel, acikEkIdleri = acik, ekSiniri = ekSiniri)
    }

    /** A6: kaydı şu anki kalanına çekip yazar (yeniden açılışta son görülen kalandan sürsün). */
    private fun dersKalanYaz(k: KalanSure?) {
        dersKalan = k
        saatKaydi.dersKalanYaz(k)
    }

    /**
     * A6: TAZE `/v2/engel` cevabı (yalnız eşitlemeden; önbellekten okunan cevap çağırmaz). PC'nin sözü geçerli:
     * ders engeli etkinse bağlantı koruması yeniden kurulur (en çok 90 dk), değilse silinir.
     */
    fun pcCevabiAlindi(b: EngelBilgisi) {
        if (!kuruldu) return
        synchronized(this) {
            val g = SystemClock.elapsedRealtime()
            dersKalanYaz(BaglantiKorumasi.tazeCevap(b, GuvenliSaat.zaman(simdiMs(g)), g, acilisSayaci()))
        }
    }

    /**
     * Süren saatli engel penceresinin kalan süresini (uzatarak, kısaltmadan) ve son görülen anı (kendi saat) kalıcı yazar.
     * [kapanis]: telefon kapanıyor (ACTION_SHUTDOWN): diske hemen yazılır ve sayaç son anı "kapanış görüldü" olarak
     * işaretlenir (bulgu 3: süreç kapanışta canlıydı; yeniden açılışta açık aralık bu anda kapanır).
     */
    private fun korumaYaz(h: EngelHali, kapanis: Boolean = false) {
        if (!::saatKaydi.isInitialized) return
        val g = SystemClock.elapsedRealtime()
        val a = acilisSayaci()
        val anMs = simdiMs(g)
        val pencereKalan = h.korumaPenceresi(GuvenliSaat.zaman(anMs))?.let { it.bitSn * 1000L - anMs } ?: 0L
        val k = GuvenliSaat.kalanUzat(takvimKalan, pencereKalan, g, a)
        takvimKalan = k
        val ders = BaglantiKorumasi.guncel(dersKalan, g, a)
        dersKalan = ders
        saatKaydi.korumaYaz(
            takvimKalan = k,
            sonAnMs = kendiTaban?.simdiMs(g),
            capaSonAnMs = if (taban != null) capaMs(g) else null,     // G15 K12: sayaç çerçevesinde son görülen an
            enGec = enGec?.let { GorulenEnGec.yazilacak(it, g, a) },
            dersKalan = ders,
            kapanis = kapanis, hemen = kapanis,
        )
    }

    /** Kendi saat eksi karar saati (sn). */
    private fun kaymaSn(): Long = GuvenliSaat.kaymaSn(kendiTaban, taban)

    private fun tabaniYaz(t: SaatTabani) {
        taban = t
        saatKaydi.tabanYaz(t)
    }

    /**
     * PC'nin bildirdiği an ([pcSimdi], cevap alınır alınmaz çağrılmalı): taban PC saatine çekilir. Aynı açılışta ilk
     * PC tabanından [GuvenliSaat.UYUSMA_MS]'den çok ileri giden PC saati yok sayılır (PC saati sonradan ileri alınmış).
     */
    fun pcSaati(pcSimdi: OffsetDateTime) {
        if (!kuruldu) return
        val g = SystemClock.elapsedRealtime()
        val a = acilisSayaci()
        val pcMs = pcSimdi.toInstant().toEpochMilli()
        if (GuvenliSaat.pcSaatiKabul(pcIlk, pcMs, g, a)) {
            val yeni = GuvenliSaat.pcTabani(pcMs, g, a)
            if (!GuvenliSaat.ayniAcilis(pcIlk, a, g)) {
                pcIlk = yeni
                saatKaydi.pcIlkYaz(yeni)
            }
            tabaniYaz(yeni)
        } else {
            Log.w(ETIKET, "PC saati bu açılıştaki ilk PC saatinden çok ileride; yok sayıldı")
        }
        saatDegisti()
    }

    private fun saatDegisti() {
        kendiniDogrula()
        _saatOlayi.value = _saatOlayi.value + 1
        guncelle { it }                                   // süresi dolanları güvenli saate göre at
    }

    @Synchronized
    fun kur(baglam: Context) {
        if (kuruldu) return
        uyg = baglam.applicationContext
        tabaniKur()
        tercihler = uyg.getSharedPreferences(TERCIH_DOSYASI, Context.MODE_PRIVATE)
        val kayit = runCatching { tercihler.all.mapValues { it.value as? String } }.gunlukle("engel.hal_oku").getOrNull()
        val okunan = kayit?.let { k -> runCatching { saatEkle(EngelHali.kayittan(k)).temizle(simdi()) }.gunlukle("engel.hal_coz").getOrNull() }
        _hali.value = okunan ?: EngelHali()
        korumaYaz(_hali.value)
        // G02 önerisi: açılış temizliği (süresi dolanlar, acil gününün sonu görüldü işareti) hâli değiştirdiyse diske
        // yazılır; yoksa işaret yalnız bellekte kalır, birkaç yeniden başlatmada kaybolabilirdi. Okunamayan kayda dokunulmaz.
        if (okunan != null && okunan.kayda() != kayit) haliYaz(okunan)
        _takvim.value = _hali.value.takvim
        _yerelTakvim.value = _hali.value.yerelEkler
        olayDefteri = EngelOlayDefteri(PaylasimliDepolama(uyg, OLAY_DOSYASI))
        zorlaDurdurmalariIsle()
        AgIzleyici(uyg, ::agDegisti).basla()
        saatIzle()
        kuruldu = true
        durumTazele()
    }

    /**
     * Bulgu 5: engel etkinken olan bir kırılmayı deftere yazar (zorla durdurma dışındakiler; onlar açılışta Android'in
     * kapanış geçmişinden okunur). Engel etkin değilse hiçbir şey yapmaz.
     */
    fun olayKaydet(tur: EngelOlayiTuru) {
        if (!kuruldu) return
        runCatching {
            val simdi = simdi()
            val h = _hali.value
            if (h.etkin(simdi)) olayDefteri.ekle(tur, simdi, h.gosterilenNeden(simdi))
        }.gunlukle("engel.olay_kaydet")
    }

    /** PC'ye gidecek kırılmalar (en eskiden; bir istek kadar). */
    fun engelOlaylari(): List<EngelOlayi> =
        if (!kuruldu) emptyList() else runCatching { olayDefteri.gonderilecek() }.gunlukle("engel.olaylar").getOrDefault(emptyList())

    fun engelOlaylariGonderildi(kimlikler: Collection<String>) {
        if (kuruldu) runCatching { olayDefteri.gonderildi(kimlikler) }.gunlukle("engel.olaylar_gonderildi")
    }

    /**
     * Süreç açılışında: Android'in kullanıcı kapanışlarından (Zorla durdur) engel etkinken olanlar deftere yazılır.
     * "Kullanıcı durdurdu" kararı ders sayacıyla aynı kuraldır ([androidKapanislari] / kullaniciKapanisiMi): paket
     * güncellemesi ve üretici temizleyicisi zorla durdurma sayılmaz. O anki engel hâli diskteki son hâldir (süreç
     * ölmeden önce yazılmış); duvar saatli kapanış anı güvenli çerçeveye şimdiki farkla çevrilir.
     */
    private fun zorlaDurdurmalariIsle() {
        runCatching {
            val kapanislar = androidKapanislari(uyg)
            val h = _hali.value
            val fark = simdiMs() - System.currentTimeMillis()
            fun an(ms: Long) = GuvenliSaat.zaman(ms + fark)
            val n = olayDefteri.zorlaDurdurmalariIsle(kapanislar, { h.etkin(an(it)) }, { an(it) to h.gosterilenNeden(an(it)) })
            if (n > 0) Log.w(ETIKET, "Engel etkinken uygulama durdurulmuş (deftere yazıldı)")
        }.gunlukle("engel.zorla_durdurma")
    }

    /** Hâli değiştirir, kaydeder, durumu tazeler. */
    fun guncelle(degistir: (EngelHali) -> EngelHali) {
        val yeni: EngelHali
        synchronized(this) {
            // saatEkle bilerek iki kez: ilki korumaYaz'ın süren pencereyi görmesi için, ikincisi korumaYaz'ın güncellediği
            // kalan sürelerin (takvim / ders koruması) hâle yansıması için (bulgu 8 notu: yineleme değil).
            val ham = saatEkle(degistir(_hali.value))
            korumaYaz(ham)                                // süren pencerenin kalanı: saat oynatılmadan önce kaydedilir
            yeni = saatEkle(ham).temizle(simdi())
            if (yeni != _hali.value) {
                _hali.value = yeni
                _takvim.value = yeni.takvim
                _yerelTakvim.value = yeni.yerelEkler
                haliYaz(yeni)
            }
        }
        durumTazele()
    }

    private fun haliYaz(h: EngelHali) {
        val ed = tercihler.edit().clear()
        h.kayda().forEach { (k, v) -> ed.putString(k, v) }
        ed.apply()
    }

    fun servisDurumu(calisiyor: Boolean) {
        _servisCalisiyor.value = calisiyor
        if (calisiyor) baslatma.basladi()
        durumTazele()
    }

    /** Bulgu 4: servis ön plana geçemedi (startForeground reddedildi; OpusVpnServisi). */
    fun servisBaslatilamadi() {
        baslatma.basarisiz(System.currentTimeMillis())
        Log.w(ETIKET, "VPN servisi ön plana alınamadı")
        durumTazele()
    }

    /** "Engel başlatılamadı" bildirimini hâle göre gösterir / kaldırır (yalnız değişince). */
    private fun baslatmaUyarisiniTazele() {
        val goster = runCatching { baslatma.uyari(_hali.value.etkin(simdi()), _servisCalisiyor.value) }.getOrDefault(false)
        if (goster == baslatmaUyarisi) return
        baslatmaUyarisi = goster
        runCatching { EngelBildirimi.baslatilamadi(uyg, goster) }.gunlukle("engel.baslatma_bildirimi")
    }

    /** Yalnız okur; başka bir VPN'e dokunmaz ([VpnIzni]). */
    fun izinVar(): Boolean = VpnIzni.verilmis(uyg)

    /**
     * Başka VPN engel etkinken kapandıysa süzgeç geri kurulur: yalnız durum tazelenseydi tünel yokken kart "engel açık"
     * derdi. Yalnız kapanışta ve kısa bir bekleme sonrası hâlâ hiç VPN yoksa: VPN'ler arası geçiş anında ya da açık
     * olan başka VPN'le çekişme olmaz.
     */
    private fun agDegisti(yeni: AgBilgisi) {
        _ag.value = yeni
        durumTazele()
        val baska = yeni.vpn && !_servisCalisiyor.value
        if (baskaVpnGoruldu && !baska) {
            anaIs.removeCallbacks(suzgeciGeriKur)
            anaIs.postDelayed(suzgeciGeriKur, VPN_KAPANIS_BEKLEME_MS)
        }
        baskaVpnGoruldu = baska
    }

    @Volatile private var baskaVpnGoruldu = false
    private val anaIs by lazy { Handler(Looper.getMainLooper()) }
    private val suzgeciGeriKur = Runnable { if (!_ag.value.vpn && !_servisCalisiyor.value) servisiEsitle() }
    private const val VPN_KAPANIS_BEKLEME_MS = 2_000L

    /**
     * Ağ geri çağrıları (binder iş parçacıkları) ve ana iş parçacığı aynı anda çağırabilir: hesap, [sonDurum]
     * karşılaştırması ve kırılma kaydı tek kilitte (aynı kırılma iki kez yazılmasın ya da hiç yazılmadan kalmasın;
     * eski hesap yeni durumun üzerine yazılmasın). Kilit [dersKalaniBuda]'nınkiyle aynıdır (yeniden girilebilir).
     */
    fun durumTazele() {
        if (!::uyg.isInitialized) return
        synchronized(this) { durumTazeleKilitli() }
    }

    private fun durumTazeleKilitli() {
        val a = _ag.value
        val yeni = durumHesapla(
            izinVar = izinVar(),
            baskaVpn = a.vpn && !_servisCalisiyor.value,
            ozelDns = a.ozelDns,
            hali = _hali.value,
            simdi = simdi(),
        ).let { d -> if (d is EngelDurumu.Hazir && d.bitis != null) d.copy(bitis = duvaraCevir(d.bitis)) else d }
        // Bulgu 5: engel etkinken durum Özel DNS / VPN izni yok / başka VPN'e geçtiyse kırılma olarak yazılır.
        if (kuruldu) {
            val onceki = sonDurum
            runCatching { durumKirilmasi(onceki, yeni, _hali.value.etkin(simdi()))?.let { olayKaydet(it) } }.gunlukle("engel.durum_kirilmasi")
            sonDurum = yeni
        }
        _durum.value = yeni
        _baglanti.value = _hali.value.baglantiGorunumu(simdi())?.let {
            BaglantiEngeli(duvaraCevir(it.korumaBitisi) ?: it.korumaBitisi, duvaraCevir(it.kiraBitisi), duvaraCevir(it.dersSonu))
        }
        dersKalaniBuda()
        baslatmaUyarisiniTazele()
    }

    /**
     * A6 (kontrol): süresi dolan bağlantı korumasının kaydı hemen silinir. Koruma bitince çoğu zaman `guncelle`
     * çağrılmaz (VPN servisi zamanlayıcıyla kapanır -> servisDurumu -> durumTazele); kayıt kalsaydı temiz kapanmayan
     * (ACTION_SHUTDOWN gelmeyen) bir yeniden başlatmada bayat kalan süre biten engeli bir kez daha açardı.
     */
    private fun dersKalaniBuda() {
        val k = dersKalan ?: return
        if (!::saatKaydi.isInitialized) return
        runCatching {
            synchronized(this) {
                if (dersKalan === k && BaglantiKorumasi.guncel(k, SystemClock.elapsedRealtime(), acilisSayaci()) == null) {
                    dersKalanYaz(null)
                }
            }
        }.gunlukle("engel.ders_kalani_buda")
    }

    /** Saat/saat dilimi değişince karar yeniden verilir (karar güvenli saatle; değişiklik süreyi kısaltmaz). */
    private fun saatIzle() {
        val alici = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                saatDegisti()
                // Kapanış: son an ve kalan süre yeniden açılışta kullanılır; diske hemen yazılsın
                if (i.action == Intent.ACTION_SHUTDOWN) synchronized(this@EngelMerkezi) { korumaYaz(_hali.value, kapanis = true) }
            }
        }
        val suzgec = IntentFilter().apply {
            addAction(Intent.ACTION_TIME_CHANGED)
            addAction(Intent.ACTION_TIMEZONE_CHANGED)
            addAction(Intent.ACTION_SHUTDOWN)
        }
        sessiz { uyg.registerReceiver(alici, suzgec, Context.RECEIVER_NOT_EXPORTED) }
    }

    /** Telefondan eklenen saatlerin 5 dk değiştirme süresi için cihaz ölçümü (açılıştan geçen süre, açılış, güvenli saat). */
    fun cihazAni(): CihazAni = cihazAni(SystemClock.elapsedRealtime())

    private fun cihazAni(g: Long): CihazAni = CihazAni(g, acilisSayaci(), Math.floorDiv(simdiMs(g), 1000L))

    /**
     * Telefondan eklenen saatleri değiştirir ([degis] null dönerse hiçbir şey olmaz; false). Ekleme hemen geçerli:
     * servis başlar, alarm kurulur.
     */
    fun yerelTakvimDegistir(degis: (List<YerelEk>, CihazAni) -> List<YerelEk>?): Boolean {
        if (!kuruldu) return false
        var oldu = false
        guncelle { h ->
            val y = degis(YerelTakvimKurali.suresiGecenleriKilitle(h.yerelEkler, cihazAni()), cihazAni())
            if (y == null) h else { oldu = true; h.copy(yerelEkler = y) }
        }
        servisiEsitle()
        return oldu
    }

    /** PC'den gelen saatli engel takvimini önbellekle birleştirerek uygular (artırma hemen, azaltma gece yarısında). */
    fun takvimUygula(c: TakvimCizelgesi) {
        if (!kuruldu) return
        guncelle { it.takvimUygula(c, simdi()) }
        servisiEsitle()
    }

    /**
     * Engel etkin ve izin varsa servisi başlatır. Durdurmayı servis kendisi yapar (hâli izler). Saatli engelin bir
     * sonraki sınırına alarm kurar (TakvimAlarmi).
     */
    fun servisiEsitle() {
        if (!kuruldu) return
        TakvimAlarmi.kur(uyg)
        if (_hali.value.etkin(simdi()) && !_servisCalisiyor.value && izinVar()) {
            try {
                uyg.startForegroundService(Intent(uyg, OpusVpnServisi::class.java))
            } catch (e: Exception) {
                // Arka plandan ön plan servisi başlatma kısıtı vb. (bulgu 4): kullanıcıya bildirim gösterilir
                // (durumTazele), uygulama öne gelince yeniden denenir.
                baslatma.basarisiz(System.currentTimeMillis())
                Log.w(ETIKET, "VPN servisi başlatılamadı: ${e.javaClass.simpleName}")
            }
        }
        durumTazele()
    }
}
