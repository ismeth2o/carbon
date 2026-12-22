package com.opus.sayac.ag

import android.content.Context
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.DurtuAyna
import com.opus.sayac.veri.DurtuGunOzeti
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumBolumu
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.oturumHatasi
import com.opus.sayac.veri.oturumlariBol
import com.opus.sayac.veri.oturumuBol
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.security.SecureRandom
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId

/**
 * [EsitlemeIstemcisi]'nin gerçek uygulaması (protokol: docs/sozlesme-esitleme.md): UDP keşif, kodla doğrulanan iki adımlı
 * hibrit eşleşme ([Eslestirici]), AES-256-GCM mühürlü istek/cevap ([MuhurluTasima]), K_kok Android Keystore ile sarılı.
 * Bu sınıf eşleşme kaydını, bağlantı durumunu, adres yeniden bulmayı ve uç noktaların veri modeline dönüşümünü yönetir.
 * Hiçbir çağrı istisna sızdırmaz; doğrulanmayan cevap kullanılmaz (`AgHatasi.IMZA_GECERSIZ`). Yalnız yerel ağ
 * (RFC 1918 / bağlantı yerel) adresleri.
 *
 * Bağlama (OpusUygulama): `esitleme = WifiEsitleme(this, depo)`.
 */
class WifiEsitleme internal constructor(
    private val kasa: AnahtarKasasi,
    private val depo: YerelDepo,
    private val http: HttpTasiyici = SoketHttp(),
    private val kesifci: PcKesifci = UdpKesif(),
    private val saatMs: () -> Long = System::currentTimeMillis,
    private val rastgele: SecureRandom = SecureRandom(),
    private val bekle: suspend (Long) -> Unit = { delay(it) },
    private val onayYoklamaMs: Long = 2_000,
    private val onaySuresiMs: Long = 305_000,
    /** Onay yoklamasında art arda bu kadar ŞİFRESİZ 400/401/413 gelirse eşleşme reddedildi sayılır (~30 sn). */
    private val redEsigi: Int = 15,
    /** Aşama 3 fikir 4: dürtü günlüğü (null: dürtü özeti gönderilmez). */
    private val durtuler: DurtuGunlugu? = null,
    /**
     * Telefonun tekdüze saati (ms; [PcDurumu.alindiMono]). Okunamazsa (JVM testinde taklit android.jar) null: PC mola
     * hatırlatması eski duvar saati yoluna düşer.
     */
    private val tekduzeMs: () -> Long? = { runCatching { android.os.SystemClock.elapsedRealtime() }.getOrNull() },
    /** Uygulamanın bu telefona ilk kurulduğu an (epoch ms; bilinmiyorsa null). Ondan önceki günlerin dürtü özeti
     *  gönderilmez: yeni kurulan uygulama (ör. yeni uygulama kimliği) PC'deki eski günleri sıfırlarla ezmesin. */
    private val kurulumMs: () -> Long? = { null },
) : EsitlemeIstemcisi {

    constructor(context: Context, depo: YerelDepo, durtuler: DurtuGunlugu? = null) :
        this(context, depo, AndroidAgBaglayici(context), durtuler)

    private constructor(context: Context, depo: YerelDepo, b: AgBaglayici, durtuler: DurtuGunlugu?) :
        this(KeystoreKasasi(context), depo, http = SoketHttp(b), kesifci = UdpKesif(baglayici = b), durtuler = durtuler,
            kurulumMs = { runCatching { context.packageManager.getPackageInfo(context.packageName, 0).firstInstallTime }.getOrNull() })

    private val _baglanti = MutableStateFlow(baslangicDurumu())
    override val baglanti: StateFlow<BaglantiDurumu> = _baglanti.asStateFlow()

    /** Son istekte PC'nin bildirdiği saat farkı (telefon - PC, sn; bkz. [SaatFarki]); doğrulanmış cevapta null olur. */
    private val _saatFarki = MutableStateFlow<Long?>(null)
    override val saatFarkiSn: StateFlow<Long?> = _saatFarki.asStateFlow()

    /** Son doğrulanmış cevabın X-Opus-Zaman'ından ölçülen fark (telefon - PC, sn); bkz. [EsitlemeIstemcisi]. */
    @Volatile private var olculenFark: Long? = null
    override val olculenSaatFarkiSn: Long? get() = olculenFark

    /** Eşleşme kaydı önbelleği (Keystore'a her istekte gidilmez; okuma hatası önbelleğe alınmaz). */
    private val kayitlar = EslesmeKaydiOnbellegi(kasa)

    /** Mühürlü istek taşıması (saat farkı ölçümleri bu sınıfın durumuna yazılır). */
    private val tasima = MuhurluTasima(http, saatMs, rastgele, { _saatFarki.value = it }, { olculenFark = it })
    private val eslestirici = Eslestirici(tasima, saatMs, rastgele, bekle, { _saatFarki.value = it })
    private val esitlemeKilidi = Mutex()

    /** Eşleştirme akışı, kesinleşme ve teyit (ayrı dosya: [EslestirmeAkisi]). */
    private val akis = EslestirmeAkisi(tasima, eslestirici, kayitlar, saatMs, bekle, onayYoklamaMs, onaySuresiMs, redEsigi,
        { k, durum -> eslesmeYazildi(k, durum) })

    /** PC'nin IP'si / kapısı değişince güvenli yeniden bulma (ayrı dosya: [AdresYenidenBulucu]). */
    private val adresBulucu = AdresYenidenBulucu(kayitlar, { k, sure -> esliKesfet(k, sure) },
        { k, aday -> muhurluIstek(k.kok, aday, "GET", Protokol.YOL_DURUM, null, k.adresBagli, zamanAsimiMs = ADAY_ZAMAN_ASIMI_MS) },
        saatMs)

    /** Yeni eşleşmeden sonra ilk eşitleme TÜM geçmişi çeker (başka PC'nin eski geçmişi kalmasın). */
    @Volatile private var tamGecmisGerek = false

    private fun baslangicDurumu(): BaglantiDurumu = try {
        kasa.ozet()?.let { BaglantiDurumu.Bagli(it.pcAdi ?: it.adres.ip, it.sonEsitlemeMs?.let(::zamandan)) }
            ?: BaglantiDurumu.Eslesmemis
    } catch (e: Exception) {
        BaglantiDurumu.Eslesmemis
    }

    private fun zamandan(ms: Long): OffsetDateTime = OffsetDateTime.ofInstant(Instant.ofEpochMilli(ms), ZoneId.systemDefault())
    private fun simdiSn(): Long = Math.floorDiv(saatMs(), 1000L)

    private suspend fun kayit(): EsKaydi? = kayitlar.oku()

    private fun bagliIsaretle(k: EsKaydi) {
        _baglanti.value = BaglantiDurumu.Bagli(esPcAdi(k), k.sonEsitlemeMs?.let(::zamandan))
    }

    private fun ulasilamadi(k: EsKaydi) {
        _baglanti.value = BaglantiDurumu.Ulasilamiyor(esPcAdi(k), k.sonEsitlemeMs?.let(::zamandan))
    }

    // ------------------------------------------------------------ keşif
    override suspend fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = withContext(Dispatchers.IO) {
        try {
            kesifci.kesfet(zamanAsimiMs.coerceIn(200L, 10_000L))
        } catch (e: Exception) {
            emptyList()
        }
    }

    /** Eşleşmiş PC'yi HMAC'li istekle arar (tur 3 B8); adaylar doğrulanmamıştır. */
    private suspend fun esliKesfet(k: EsKaydi, zamanAsimiMs: Long): List<PcAdresi> = withContext(Dispatchers.IO) {
        try {
            kesifci.kesfetEsli(k.kok, simdiSn(), zamanAsimiMs.coerceIn(200L, 10_000L))
        } catch (e: Exception) {
            emptyList()
        }
    }

    override suspend fun eslestirmeIcinKesfet(kod: String, zamanAsimiMs: Long): List<PcAdresi> = withContext(Dispatchers.IO) {
        val ka = KriptoV2.kodAnahtari(kod) ?: return@withContext kesfet(zamanAsimiMs)
        try {
            UdpKesif.etiketleSuz(kesifci.kesfetEtiketli(zamanAsimiMs.coerceIn(200L, 10_000L)), ka)
        } catch (e: Exception) {
            emptyList()
        } finally {
            ka.fill(0)
        }
    }

    // ------------------------------------------------------------ taşıma
    private suspend fun muhurluIstek(
        kok: ByteArray, adres: PcAdresi, metot: String, yol: String, duz: ByteArray?, adresBagli: Boolean,
        sikistirilmis: Boolean = false, zamanAsimiMs: Int = ISTEK_ZAMAN_ASIMI_MS, ayniTekrar: (suspend () -> Unit)? = null,
    ): AgSonucu<MuhurluTasima.Cevap> =
        tasima.istek(kok, adres, metot, yol, duz, adresBagli, sikistirilmis, zamanAsimiMs, ayniTekrar)

    /** Cevap PC'nin adresine bağlıydı ama kayıt bunu henüz bilmiyordu: kalıcı olarak öğrenilir (sonra bağsız reddedilir). */
    private suspend fun adresBaglamasiniOgren(k: EsKaydi) {
        val guncel = kayit() ?: return
        if (guncel.adresBagli || !guncel.kok.contentEquals(k.kok)) return
        kayitlar.yazYaDaBellekte(guncel.ile(adresBagli = true))
    }

    /**
     * Eşleşmiş PC'ye istek. [tekrarli]: idempotent istekler (GET, oturumlar, elle durdur) ulaşılamama / meşgul /
     * doğrulanamayan cevapta bir kez daha (YENİ zaman, nonce, GCM nonce'u ile) denenir.
     *
     * Kayıtlı adrese ulaşılamazsa (ev ağı PC'ye yeni IP verdi) [adresiYenidenBul] kısa bir keşifle PC'yi arar; yeni
     * adres yalnız eşleşme anahtarıyla mühürlü cevap verebilirse benimsenir. İstek yeni adrese yalnız [tekrarli] ise
     * bir kez daha gider; idempotent olmayan istek (ör. POST /v2/program) YENİ bir istek olarak gönderilmez (adres yine
     * güncellenir), yalnız cevabı kaybolduysa AYNI baytlarla bir kez tekrarlanır ([MuhurluTasima.istek] ayniTekrar).
     */
    private suspend fun istek(
        metot: String, yol: String, duz: ByteArray?, tekrarli: Boolean, sikistirilmis: Boolean = false,
    ): AgSonucu<MuhurluTasima.Cevap> {
        val k = kayit() ?: return AgSonucu.Hata(AgHatasi.ESLESMEMIS)
        val ayniTekrar: (suspend () -> Unit)? = if (tekrarli) null else ({ bekle(TEKRAR_BEKLEME_MS) })
        var sonuc = muhurluIstek(k.kok, k.adres, metot, yol, duz, k.adresBagli, sikistirilmis, ayniTekrar = ayniTekrar)
        if (tekrarli && sonuc is AgSonucu.Hata &&
            sonuc.tur in setOf(AgHatasi.ULASILAMIYOR, AgHatasi.MESGUL, AgHatasi.IMZA_GECERSIZ)) {
            bekle(TEKRAR_BEKLEME_MS)
            sonuc = muhurluIstek(k.kok, k.adres, metot, yol, duz, k.adresBagli, sikistirilmis)
        }
        if (sonuc is AgSonucu.Hata && sonuc.tur == AgHatasi.ULASILAMIYOR) {
            val yeni = adresiYenidenBul(k)
            if (yeni != null && tekrarli) sonuc = muhurluIstek(yeni.kok, yeni.adres, metot, yol, duz, yeni.adresBagli, sikistirilmis)
        }
        if (sonuc is AgSonucu.Basarili && sonuc.deger.bagli && !k.adresBagli) adresBaglamasiniOgren(k)
        // Yoklama dışı her doğrulanmış cevap PC'de teyittir: kalıcı "teyit gerekli" bayrağı silinir (tur 3 B1).
        if (sonuc is AgSonucu.Basarili && k.teyitGerek) akis.teyitGitti(k)
        when {
            sonuc is AgSonucu.Basarili -> if (_baglanti.value !is BaglantiDurumu.Esitleniyor) bagliIsaretle(kayitlar.guncel ?: k)
            sonuc is AgSonucu.Hata && sonuc.tur == AgHatasi.ULASILAMIYOR -> ulasilamadi(kayitlar.guncel ?: k)
        }
        return sonuc
    }

    /** PC'nin yeni adresi (doğrulanmış) | null; bkz. [AdresYenidenBulucu]. */
    private suspend fun adresiYenidenBul(eski: EsKaydi): EsKaydi? = adresBulucu.bul(eski)


    // ------------------------------------------------------------ eşleştirme
    override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> =
        akis.eslestir(adres, kod, cihazAdi)

    /** Bkz. [EslestirmeAkisi.onaylandiMi]. */
    override suspend fun eslesmeyiOnayla(): Boolean = akis.onaylandiMi()

    /** Bkz. [EslestirmeAkisi.iptal]. */
    override suspend fun eslesmeyiIptal() {
        akis.iptal()
    }

    /** PC'nin kesinleştirdiği eşleşme kasaya yazıldı: bağlantı durumu ve PC'ye bağlı önbellekler. */
    private suspend fun eslesmeYazildi(k: EsKaydi, durum: PcDurumu?) {
        bagliIsaretle(k)
        tamGecmisGerek = true
        sessizce { depo.programOnbellegiSil() }              // başka PC'nin programı kalmasın
        if (durum != null) {
            sessizce { depo.pcDurumOnbellegiYaz(durum) }
            sessizce { depo.sonEsitlemeYaz(zamandan(k.sonEsitlemeMs ?: saatMs())) }
        }
    }

    override suspend fun eslesmeyiKaldir() {
        eslestirici.birak()
        kayitlar.sil()
        _saatFarki.value = null
        sessizce { depo.pcDurumOnbellegiSil() }               // eski PC'nin dersi/molası bildirim/widget üretmesin
        _baglanti.value = BaglantiDurumu.Eslesmemis
        sessizce { depo.pcGecmisiSil() }
        sessizce { depo.programOnbellegiSil() }
    }

    // ------------------------------------------------------------ uç noktalar
    override suspend fun durumAl(): AgSonucu<PcDurumu> {
        val r = coz(istek("GET", Protokol.YOL_DURUM, null, tekrarli = true)) { Protokol.pcDurumuCoz(it) }
        if (r is AgSonucu.Basarili) {
            pcAdiGuncelle(r.deger.pcAdi)
            return AgSonucu.Basarili(r.deger.copy(alindi = zamandan(saatMs()), alindiMono = runCatching { tekduzeMs() }.getOrNull()))
        }
        return r
    }

    private suspend fun pcAdiGuncelle(ad: String) {
        val k = kayit() ?: return
        if (k.pcAdi == ad) return
        val yeni = k.ile(pcAdi = ad)
        kayitlar.yazYaDaBellekte(yeni)
        if (_baglanti.value is BaglantiDurumu.Bagli) bagliIsaretle(yeni)
    }

    override suspend fun engelAl(): AgSonucu<EngelBilgisi> =
        coz(istek("GET", Protokol.YOL_ENGEL, null, tekrarli = true)) { Protokol.engelBilgisiCoz(it) }

    override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> {
        if (kayit() == null) return AgSonucu.Hata(AgHatasi.ESLESMEMIS)
        var liste = oturumlar
        if (liste.any { it.dersId < 0 }) {
            // Telefonda eklenen ders önce PC'de oluşturulur; kuyruktaki oturumlar yeni kimliğe geçmiştir.
            yerelDersleriGonder()
            val guncel = sessizDeger { depo.gonderilmemisOturumlar() }?.associateBy { it.uuid } ?: emptyMap()
            liste = liste.map { guncel[it.uuid] ?: it }
        }
        // "Geri al" penceresindeki oturum hiçbir yoldan gitmez (pencere kapanınca gider; bkz. YerelDepo.gonderilecekOturumlar).
        val bekletilen = sessizDeger {
            depo.gonderilmemisOturumlar().map { it.uuid }.toSet() - depo.gonderilecekOturumlar().map { it.uuid }.toSet()
        } ?: emptySet()
        val gidecek = mutableListOf<Oturum>()
        val yerelRed = mutableListOf<OturumGonderimSonucu.Reddedilen>()
        for (o in liste) {
            if (o.uuid in bekletilen) continue
            if (o.dersId < 0) continue                             // ders PC'de oluşturulamadı: kuyrukta kalır
            // PC sınırını (48 sa baş-son / 16 sa net / 500 aralık) aşan oturum PC'nin "sure" reddini alırdı (ör. Cuma
            // duraklatılıp Pazartesi bitirilen ders). Önce depoda parçalarıyla değiştirilir
            // (kimlikler deterministik: yeniden gönderim güvenli), sonra parçalar gider. Depoya yazılamazsa oturum
            // kuyrukta kalır, sonraki eşitlemede yeniden denenir.
            val bolum: OturumBolumu? = oturumuBol(o)
            val adaylar: List<Oturum> = if (bolum == null) {
                listOf(o)
            } else if (sessizDeger { depo.oturumuParcala(o.uuid, bolum.parcalar, bolum.kirpilan) } == true) {
                bolum.parcalar
            } else {
                emptyList()
            }
            for (p in adaylar) {
                val h = oturumHatasi(p)
                if (h != null) yerelRed += OturumGonderimSonucu.Reddedilen(p.uuid, h) else gidecek += p
            }
        }
        // PC de aynı kuralla reddederdi; tek başına 500 aralığı aşan oturum isteği hep 400'e düşürüp kuyruğu kilitlerdi.
        // Silinmez: telefonda "reddedildi" olarak kalır (toplamlarda sayılır, eşitleme satırı bildirir).
        if (yerelRed.isNotEmpty()) sessizce { depo.reddedildiIsaretle(yerelRed.associate { it.uuid to it.neden }) }
        val alinan = mutableListOf<String>()
        val reddedilen = mutableListOf<OturumGonderimSonucu.Reddedilen>()
        val parcalar = oturumlariBol(gidecek).flatMap { it.chunked(Protokol.ISTEK_BASINA_EN_COK_OTURUM) }
        for (parca in parcalar) {
            val asil = parca.associateBy { it.uuid.lowercase(java.util.Locale.ROOT) }
            val r = coz(istek("POST", Protokol.YOL_OTURUMLAR, Protokol.oturumlarGovdesi(parca), tekrarli = true)) {
                Protokol.gonderimSonucuCoz(it)
            }
            when (r) {
                is AgSonucu.Hata -> return r                       // kalanlar kuyrukta kalır; sonra yeniden (uuid idempotent)
                is AgSonucu.Basarili -> {
                    val al = r.deger.alinan.map { asil[it.lowercase(java.util.Locale.ROOT)]?.uuid ?: it }
                    val red = r.deger.reddedilen.map {
                        OturumGonderimSonucu.Reddedilen(asil[it.uuid.lowercase(java.util.Locale.ROOT)]?.uuid ?: it.uuid, it.neden)
                    }
                    // Alınan ve "tekrar" (PC'de zaten var) gönderildi; diğer kalıcı redler SİLİNMEZ, "reddedildi" kalır.
                    val gitti = al + red.filter { Protokol.pcdeVar(it.neden) }.map { it.uuid }
                    val kalici = red.filter { Protokol.kaliciRed(it.neden) && !Protokol.pcdeVar(it.neden) }
                    if (gitti.isNotEmpty()) sessizce { depo.gonderildiIsaretle(gitti) }
                    if (kalici.isNotEmpty()) sessizce { depo.reddedildiIsaretle(kalici.associate { it.uuid to it.neden }) }
                    alinan += al
                    reddedilen += red
                }
            }
        }
        return AgSonucu.Basarili(OturumGonderimSonucu(alinan, reddedilen + yerelRed))
    }

    // ------------------------------------------------------------ telefonda eklenen ders (/v2/dersler)
    private val dersKilidi = Mutex()

    /**
     * Telefonda eklenen her ders (negatif geçici kimlik) PC'de oluşturulur ya da aynı adlı ders bulunur; depo ders
     * listesini, gönderilmemiş oturumları, süren oturumu ve son seçimi PC kimliğine geçirir. İstek idempotenttir (PC
     * adla bulur): cevap kaybolursa yeniden denenir. Hata eşitlemeyi bozmaz: ders telefonda kalır, sonraki eşitlemede
     * yeniden denenir (ör. eski PC sürümü 404). PC'ye ulaşılamazsa kalan dersler denenmez.
     */
    private suspend fun yerelDersleriGonder() {
        try {
            dersKilidi.withLock {
                val yereller = depo.dersler.first().filter { it.id < 0 }
                for (d in yereller) {
                    val r = coz(istek("POST", Protokol.YOL_DERSLER, Protokol.dersGovdesi(d, depo.yeniDersGunu(d.id)), tekrarli = true)) {
                        Protokol.dersCevabiCoz(it)
                    }
                    when (r) {
                        is AgSonucu.Basarili -> depo.dersKimligiDegistir(d.id, r.deger)
                        is AgSonucu.Hata -> if (r.tur != AgHatasi.GECERSIZ) return
                    }
                }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // yok sayılır: sonraki eşitlemede yeniden denenir
        }
    }

    override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> {
        val govde = Protokol.elleEngelGovdesi(istek)
        val idempotent = istek is ElleEngelIstegi.Durdur
        var r = istek("POST", Protokol.YOL_ELLE_ENGEL, govde, tekrarli = idempotent)
        if (!idempotent && r is AgSonucu.Hata && r.tur in setOf(AgHatasi.ULASILAMIYOR, AgHatasi.IMZA_GECERSIZ, AgHatasi.MESGUL)) {
            // "baslat" idempotent değil: istek PC'ye ulaşmış olabilir. Önce durumu sor, gerekirse bir kez yeniden gönder.
            when (val e = engelAl()) {
                is AgSonucu.Basarili -> {
                    if (e.deger.etkin && e.deger.neden == EngelNedeni.ELLE) {
                        sessizce { depo.engelOnbellegiYaz(e.deger) }
                        return AgSonucu.Basarili(Unit)
                    }
                    r = istek("POST", Protokol.YOL_ELLE_ENGEL, govde, tekrarli = false)
                }
                is AgSonucu.Hata -> return r
            }
        }
        return when (r) {
            is AgSonucu.Hata -> r
            is AgSonucu.Basarili -> {
                val m = r.deger.nesne as? Map<*, *>
                (m?.get("engel"))?.let { e -> sessizce { depo.engelOnbellegiYaz(Protokol.engelBilgisiCoz(e)) } }
                if (m?.get("tamam") == true) AgSonucu.Basarili(Unit)
                else AgSonucu.Hata(AgHatasi.GECERSIZ, m?.get("mesaj") as? String)
            }
        }
    }

    override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> = esitlemeKilidi.withLock {
        if (!depo.esitlemeAcik.value) return@withLock AgSonucu.Hata(AgHatasi.GECERSIZ, ESITLEME_KAPALI)
        val k = kayit() ?: return@withLock AgSonucu.Hata(AgHatasi.ESLESMEMIS)
        val oncekiDurum = _baglanti.value
        _baglanti.value = BaglantiDurumu.Esitleniyor(esPcAdi(k))
        // Yeni eşleşmenin teyidi PC'ye henüz ulaşmadıysa (ağda düştü, süreç öldü) eşitlemenin İLK işi odur (tur 3 B1).
        val sonuc = try {
            if (k.teyitGerek) akis.teyitEt(k)
            esitle()
        } catch (e: CancellationException) {
            // Yarıda kesildi (ekran kapandı, süre doldu): durum "eşitleniyor"da takılı kalmasın.
            if (oncekiDurum is BaglantiDurumu.Esitleniyor) bagliIsaretle(kayitlar.guncel ?: k)
            else _baglanti.value = oncekiDurum
            throw e
        } catch (e: Exception) {
            AgSonucu.Hata(AgHatasi.GECERSIZ, e.javaClass.simpleName)
        }
        val guncel = kayitlar.guncel ?: k
        when {
            sonuc is AgSonucu.Basarili -> {
                val simdi = saatMs()
                val yeni = guncel.ile(sonEsitlemeMs = simdi)
                kayitlar.yazYaDaBellekte(yeni)
                sessizce { depo.sonEsitlemeYaz(zamandan(simdi)) }
                bagliIsaretle(yeni)
            }
            sonuc is AgSonucu.Hata && sonuc.tur == AgHatasi.ULASILAMIYOR -> ulasilamadi(guncel)
            else -> bagliIsaretle(guncel)
        }
        sonuc
    }

    private suspend fun esitle(): AgSonucu<EsitlemeOzeti> {
        // Telefonda eklenen dersler önce: PC'de oluşur, ders listesi ve oturumlar PC kimliğine geçer.
        yerelDersleriGonder()
        // Önce kuyruk: durum SONRA alınır ki önbellekteki PC özeti az önce gönderilen oturumları içersin. "Geri al"
        // penceresindeki oturum burada gitmez (pencere kapanınca gönderilir).
        val kuyruk = try { depo.gonderilecekOturumlar() } catch (e: Exception) { emptyList() }
        if (kuyruk.isNotEmpty()) {
            val r = oturumlariGonder(kuyruk)
            if (r is AgSonucu.Hata) return r
        }
        val pc = when (val d = durumAl()) {
            is AgSonucu.Hata -> return d
            is AgSonucu.Basarili -> d.deger
        }
        sessizce { depo.pcDurumOnbellegiYaz(pc) }
        // PC ders listesinde hedef yok; hedef süreler bugünkü özetten gelir.
        val planlar = pc.bugun.dersler.associate { it.id to it.planSn }
        sessizce { depo.dersleriYaz(pc.dersler.map { it.copy(planSn = planlar[it.id] ?: it.planSn) }) }
        val engel = when (val e = engelAl()) {
            is AgSonucu.Basarili -> e.deger.also { sessizce { depo.engelOnbellegiYaz(it) } }
            // Site engeli kapalı (mühürlü 503): sürer. Yalnız MÜHÜRLÜ GECERSIZ "kapalı" sayılır;
            // araya giren cihazın şifresiz boş 400'ü ders engelini sessizce söndürüp eşitlemeyi başarılı göstermesin.
            is AgSonucu.Hata -> if (e.tur != AgHatasi.GECERSIZ || e.ayrinti?.startsWith(SIFRESIZ) == true) return e else null
        }
        gecmisiTazele(kuyruk)
        // Bu haftanın programı: ev dışında Program sekmesi son hâli göstersin. Hata eşitlemeyi bozmaz (ör. ucu olmayan
        // eski PC sürümü 404 verir).
        try {
            // Planlı saat hatırlatması yarını da bilsin: PC'de bugün haftanın son günüyse sonraki hafta da alınır.
            val bu = programAl(null)
            if (bu is AgSonucu.Basarili && bu.deger.gunler.lastOrNull()?.bugun == true) programAl(bu.deger.hafta.plusWeeks(1))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // yok sayılır
        }
        // Saatli engel takvimi: telefon PC'siz de uygulasın diye her eşitlemede (önbellek engel/'de; ui uygular).
        // Hata eşitlemeyi bozmaz (ucu olmayan eski PC sürümü 404 verir: önbellekteki takvim kalır).
        val takvim = try {
            (takvimAl() as? AgSonucu.Basarili)?.deger
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }
        durtuOzetiniGonder()                                // Aşama 3 fikir 4; hatası eşitlemeyi bozmaz
        return AgSonucu.Basarili(EsitlemeOzeti(pc, engel, takvim))
    }

    // ------------------------------------------------------------ dürtü özeti (/v2/durtuler, Aşama 3 fikir 4)
    /** Son gönderilen (ya da PC'nin kalıcı olarak reddettiği) gövdenin özeti; değişmediyse yeniden gönderilmez. */
    @Volatile private var sonDurtuOzeti: String? = null

    override suspend fun durtuleriGonder(gunler: List<DurtuGunOzeti>): AgSonucu<Unit> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, ESITLEME_KAPALI)
        // PC aynı tarihi üzerine yazar (idempotent): ulaşılamama / meşgulde bir kez yeniden denenebilir.
        return coz(istek("POST", Protokol.YOL_DURTULER, Protokol.durtulerGovdesi(gunler), tekrarli = true)) {
            Protokol.durtulerCevabiCoz(it)
            Unit
        }
    }

    /**
     * Engel kırılmalarını `POST /v2/engel-olaylari` ile gönderir (en eskiden, en çok bir istek kadar). PC
     * kimlikle idempotent: ulaşılamama / meşgulde bir kez yeniden denenebilir. Başarıda PC'nin aldığı kimlikler ile
     * PC'nin hiç kabul etmeyeceği biçimdeki (kimliği UUID olmayan, bozuk) kayıtların kimlikleri döner; çağıran ikisini de
     * defterden düşer (bozuk kayıt sırayı sonsuza dek tıkamasın). Hata (eski PC 404, ulaşılamama): olaylar sırada kalır.
     */
    override suspend fun engelOlaylariGonder(olaylar: List<EngelOlayi>): AgSonucu<List<String>> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, ESITLEME_KAPALI)
        val (gecerli, bozuk) = olaylar.partition { Protokol.engelOlayiGonderilebilir(it) }
        val bozukKimlikler = bozuk.map { it.kimlik }
        val parti = gecerli.distinctBy { it.kimlik }.sortedBy { it.an.toInstant() }.take(Protokol.ENGEL_OLAY_EN_COK)
        if (parti.isEmpty()) return AgSonucu.Basarili(bozukKimlikler)
        val gonderilen = parti.map { it.kimlik }.toSet()
        val govde = Protokol.engelOlaylariGovdesi(parti, olculenFark)
        return when (val r = coz(istek("POST", Protokol.YOL_ENGEL_OLAYLARI, govde, tekrarli = true)) {
            Protokol.engelOlaylariCevabiCoz(it, gonderilen)
        }) {
            is AgSonucu.Basarili -> AgSonucu.Basarili(r.deger + bozukKimlikler)
            is AgSonucu.Hata -> r
        }
    }

    /** Eşitleme adımı: hiçbir hata (eski PC 404, 400, ulaşılamama) dışarı çıkmaz, kullanıcıya gösterilmez. */
    private suspend fun durtuOzetiniGonder() {
        val g = durtuler ?: return
        try {
            val k = kayit() ?: return
            val ilkGun = kurulumMs()?.let { Instant.ofEpochMilli(it).atZone(ZoneId.systemDefault()).toLocalDate() }
            val gunler = DurtuAyna.gunluk(g.hepsi(), Instant.ofEpochMilli(saatMs()).atZone(ZoneId.systemDefault()).toLocalDate(),
                ZoneId.systemDefault()).filter { ilkGun == null || it.tarih.isAfter(ilkGun) }
            if (gunler.isEmpty()) return
            val ozet = DurtuGonderimi.ozet(k.kok, Protokol.durtulerGovdesi(gunler))
            if (ozet == sonDurtuOzeti) return
            if (DurtuGonderimi.hatirlanir(durtuleriGonder(gunler))) sonDurtuOzeti = ozet
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // yok sayılır: sonraki eşitlemede yeniden denenir
        }
    }

    // ------------------------------------------------------------ saatli engel ve haftalık program
    private val programTakvim = ProgramTakvimIstekleri(depo, { zamandan(saatMs()) }) { m, y, d, t -> istek(m, y, d, tekrarli = t) }
    override suspend fun takvimAl() = programTakvim.takvimAl()
    override suspend fun takvimDuzenle(pencereler: List<TakvimPenceresi>, imza: String) = programTakvim.takvimDuzenle(pencereler, imza)
    override suspend fun takvimAcil(gun: LocalDate) = programTakvim.takvimAcil(gun)
    override suspend fun programAl(hafta: LocalDate?) = programTakvim.programAl(hafta)
    override suspend fun programDuzenle(istek: ProgramIstegi) = programTakvim.programDuzenle(istek)

    // ------------------------------------------------------------ geçmiş (docs/sozlesme-esitleme.md §9)
    /**
     * Düzenli eşitlemenin geçmiş adımı: hiç çekilmediyse ya da yeni eşleşmeden sonra TÜMÜ, değilse son 7 gün (ve bu
     * eşitlemede gönderilen en eski oturumun günü: çevrimdışı biriken eski günler de tazelensin). Hata eşitlemeyi
     * bozmaz (ör. ucu olmayan eski PC sürümü 404 verir); sonraki eşitlemede yeniden denenir.
     */
    private suspend fun gecmisiTazele(gonderilen: List<Oturum>) {
        val g = depo.pcGecmisi.value
        val tum = tamGecmisGerek || g.bos || g.dersSaatiYenilenmeli
        val bas = if (tum) null else {
            val yedi = g.pcGunu(zamandan(saatMs())).minusDays(GECMIS_TAZE_GUN)
            (gonderilen.map { g.pcGunu(it.basladi) } + yedi).min()
        }
        val r = try {
            gecmisCekIc(bas)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            AgSonucu.Hata(AgHatasi.GECERSIZ, e.javaClass.simpleName)
        }
        if (tum && r is AgSonucu.Basarili) tamGecmisGerek = false
    }

    override suspend fun gecmisiCek(bas: LocalDate?): AgSonucu<Int> = esitlemeKilidi.withLock {
        if (!depo.esitlemeAcik.value) return@withLock AgSonucu.Hata(AgHatasi.GECERSIZ, ESITLEME_KAPALI)
        kayit() ?: return@withLock AgSonucu.Hata(AgHatasi.ESLESMEMIS)
        val r = try {
            gecmisCekIc(bas)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            AgSonucu.Hata(AgHatasi.GECERSIZ, e.javaClass.simpleName)
        }
        if (bas == null && r is AgSonucu.Basarili) tamGecmisGerek = false
        r
    }

    /**
     * [bas]'tan başlayıp `sonraki` null olana dek sayfaları çeker; her sayfa hemen depoya işlenir (kapsam: istenen
     * gün..sonraki-1). Kapsam anı çekişin BAŞLADIĞI an: çekiş sırasında gönderilen oturum "PC verisinde" sayılmaz.
     * Sayfa ilerlemiyorsa (sonraki <= bas) ya da [GECMIS_EN_COK_SAYFA] aşılırsa durur (sonsuz döngü yok).
     */
    private suspend fun gecmisCekIc(bas: LocalDate?): AgSonucu<Int> {
        val alindi = zamandan(saatMs())
        var imlec = bas
        var gun = 0
        repeat(GECMIS_EN_COK_SAYFA) {
            val r = coz(istek("GET", ProtokolGecmis.gecmisYolu(imlec), null, tekrarli = true, sikistirilmis = true)) {
                ProtokolGecmis.gecmisSayfasiCoz(it)
            }
            val sayfa = when (r) {
                is AgSonucu.Hata -> return r
                is AgSonucu.Basarili -> r.deger
            }
            val sonraki = sayfa.sonraki
            val once = imlec
            if (sonraki != null && once != null && !sonraki.isAfter(once)) return AgSonucu.Hata(AgHatasi.GECERSIZ, "sayfa ilerlemiyor")
            depo.pcGecmisiYaz(sayfa, imlec, sonraki?.minusDays(1), alindi)
            gun += sayfa.gunler.size
            imlec = sonraki ?: return AgSonucu.Basarili(gun)
        }
        return AgSonucu.Hata(AgHatasi.GECERSIZ, "çok sayfa")
    }

    /** Depo yazımı gibi yan işler: hata eşitlemeyi durdurmaz, ama iptal (CancellationException) yutulmaz. */
    private inline fun <T> sessizDeger(blok: () -> T): T? = try {
        blok()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        null
    }


    internal companion object {
        /** Şifresiz (doğrulanamayan, gövdesiz) cevap ayrıntısının öneki: durum yalnız buna göre DEĞİŞTİRİLMEZ. */
        const val SIFRESIZ = MuhurluTasima.SIFRESIZ
        /** simdiEsitle: kullanıcı eşitlemeyi kapattı (YerelDepo.esitlemeAcik). */
        const val ESITLEME_KAPALI = "esitleme_kapali"

        const val ISTEK_ZAMAN_ASIMI_MS = MuhurluTasima.ISTEK_ZAMAN_ASIMI_MS
        const val ESLESTIRME_ZAMAN_ASIMI_MS = 30_000
        /** Eşleştirme taslağının (aynı kodla yeniden gönderilecek geçici anahtarlar) ömrü: PC kodunun ömrü. */
        const val TASLAK_SURESI_MS = Eslestirici.TASLAK_SURESI_MS
        const val TEKRAR_BEKLEME_MS = 1_500L

        /** Kayıtlı adrese ulaşılamayınca yapılan kısa keşfin süresi. */
        const val YENIDEN_KESIF_SURESI_MS = 1_500L
        /** Yeniden keşif en çok bu aralıkla (PC kapalıyken her istek keşif yapmasın). */
        const val YENIDEN_KESIF_ARALIGI_MS = 60_000L
        /** Aday adrese mühürlü denemenin süresi (cevap vermeyen sahte aday keşfi uzun süre tutmasın). */
        const val ADAY_ZAMAN_ASIMI_MS = 3_000
        /** Yeniden keşifte adayların toplam deneme süresi (ağdaki çok sayıda sahte aday keşfi uzun tutmasın). */
        const val YENIDEN_KESIF_BUTCESI_MS = 20_000L

        /** Düzenli eşitlemede yeniden çekilen geçmiş: PC bugünü ve önceki 7 gün. */
        const val GECMIS_TAZE_GUN = 7L
        /** Tek çekişte en çok sayfa (120 gün × 400 ≈ 130 yıl; bozuk PC cevabına karşı). */
        const val GECMIS_EN_COK_SAYFA = 400
    }
}
