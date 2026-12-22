package com.opus.sayac.veri

import android.content.Intent
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flowOf
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Paketler arası sözleşme (sahibi: iskelet / yönetici). Gerçek gövdeler:
 *   EsitlemeIstemcisi -> ag/WifiEsitleme     EngelDenetleyici -> engel/GercekEngelDenetleyici
 *   YerelDepo -> veri/KaliciYerelDepo (SharedPreferences; ileride SQLite)
 * ui/ yalnız bu arayüzleri kullanır; somut sınıfları OpusUygulama bağlar.
 *
 * Eşitleme rolleri:
 *  - EsitlemeIstemcisi.simdiEsitle: TEK eşitleme girişi. Ağ + önbellek yazımı (PC durumu, dersler, engel listesi,
 *    oturum gönderimi ve "gönderildi" işareti, son eşitleme) + bağlantı rozeti istemcinin işidir.
 *  - ui (Esitleyici): ne zaman eşitleneceğine karar verir (açılış, düzenli aralık, tercih) ve dönen taze PC
 *    cevaplarını telefondaki engele uygular (pcSaati, pcEngeliUygula, listeGuncelle). Önbelleğe YAZMAZ.
 */

/**
 * PC eşitleme istemcisi (docs/sozlesme-esitleme.md, protokol v2). Şifreleme/imza ayrıntısı uygulamanın içindedir.
 * Tüm askıya alınan çağrılar ana iş parçacığını bloklamaz ve istisna fırlatmaz.
 */
interface EsitlemeIstemcisi {
    /** Rozet/eşitleme satırı için canlı durum. */
    val baglanti: StateFlow<BaglantiDurumu>

    /**
     * PC'nin son bildirdiği saat farkı (telefon - PC, sn; artı: telefon ileride). İki cihazın saati 60 sn'den fazla
     * farklıyken PC istekleri reddeder; null: fark bildirilmedi / son cevap doğrulandı. Yalnız gösterim (20 Aralık).
     */
    val saatFarkiSn: StateFlow<Long?> get() = SAAT_FARKI_YOK

    /**
     * Son DOĞRULANMIŞ (mühürlü) cevabın PC zamanından ölçülen fark (telefon - PC, sn; kimlik ±60 sn'yi aştırmaz).
     * Bağlantısız yapılan değişikliklerin damgası PC saatine çevrilir (bulgu 8: "en yeni kazanır" iki saati düzeltmeden
     * karşılaştırıyordu). Bilinmiyorsa null (düzeltme yapılmaz).
     */
    val olculenSaatFarkiSn: Long? get() = null

    /** UDP yayınıyla ("OPUS?v2") yerel ağdaki PC'leri bulur; [zamanAsimiMs] sonunda bulunanları (en çok 8) döner. */
    suspend fun kesfet(zamanAsimiMs: Long = 2000): List<PcAdresi>

    /**
     * Eşleştirme ekranının keşfi (bulgu 9, 20 Aralık): eşleştirme kodu açıkken PC keşif cevabına kodla imzalı bir
     * etiket ekler; etiketi bu [kod]la doğrulanan PC'ler varsa yalnız onlar döner (ağdaki sahte "OPUS!v2" cevapları
     * listeden düşer). Etiketli cevap yoksa (eski PC) [kesfet] sonucu aynen döner.
     */
    suspend fun eslestirmeIcinKesfet(kod: String, zamanAsimiMs: Long = 2000): List<PcAdresi> = kesfet(zamanAsimiMs)

    /**
     * Eşleştirme akışı: [kod] PC'de gösterilen 20 karakterli kod (tire/boşluk serbest). Akış sırasıyla
     * Gonderiliyor -> DogrulamaKodu -> OnayBekleniyor -> Tamam | Basarisiz yayar ve biter.
     * `Tamam` = PC onayladı ve anahtar kalıcı olarak yazıldı (Keystore). PC yeni anahtarla mühürlü ilk 2xx cevabı
     * vermeden önce eşleşmeyi kesinleştirir; telefon o cevapta yazar (bulgu 2, 20 Aralık: iki taraf aynı anda geçer).
     * `/v2/eslestir` YENİDEN GÖNDERİLMEZ.
     */
    fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi>

    /**
     * Kullanıcı doğrulama kodunu bilgisayara yazdığını onayladı. Anahtarı bu çağrı yazmaz (akış PC onayında yazar).
     * Dönüş: eşleşme sürüyor ya da anahtar yazıldı (true); sürmekte olan eşleşme yoksa / vazgeçildiyse false.
     */
    suspend fun eslesmeyiOnayla(): Boolean

    /** Kullanıcı vazgeçti: süren eşleşme durur; önceki eşleşmeye dokunmaz. PC onayı alınıp yazıldıysa geri alınmaz. */
    suspend fun eslesmeyiIptal()

    /** Yerel anahtarı ve PC adresini siler. */
    suspend fun eslesmeyiKaldir()

    /** `GET /v2/durum`. */
    suspend fun durumAl(): AgSonucu<PcDurumu>

    /** `GET /v2/engel`. */
    suspend fun engelAl(): AgSonucu<EngelBilgisi>

    /**
     * `POST /v2/oturumlar`. Aralık toplamı 500'ü aşarsa istemci isteği kendisi böler (bkz. [oturumlariBol]);
     * sonuçlar birleştirilerek döner. Alınan ve KALICI reddedilen oturumları istemci kendisi
     * `YerelDepo.gonderildiIsaretle` ile işaretler (geçici redler kuyrukta kalır).
     */
    suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu>

    /** `POST /v2/elle-engel`. Ders engeli telefondan kapatılamaz (PC reddeder -> Hata(GECERSIZ)). */
    suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit>

    /**
     * Hepsini bir kez eşitler: durum + engel çek ve önbelleğe yaz, gönderilmemiş oturumları gönder, son eşitlemeyi
     * yaz, rozeti güncelle. Başarıda taze cevaplar döner (çağıran engele uygular).
     */
    suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti>

    /**
     * `GET /v2/gecmis` (docs/sozlesme-esitleme.md §9): [bas] gününden (null: en eski veri) sonuna dek TÜM sayfaları çeker ve
     * `YerelDepo.pcGecmisiYaz` ile işler. Başarıda gelen gün sayısı. Düzenli eşitleme ([simdiEsitle]) son 7 günü
     * kendisi çeker (ilk kez / yeni eşleşmede tümünü); bu çağrı "Geçmişi yenile" içindir.
     */
    suspend fun gecmisiCek(bas: LocalDate?): AgSonucu<Int> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * `GET /v2/program?hafta=` (bkz. veri/Program.kt): [hafta] gününün haftası (null: PC'nin bu haftası). Başarıda
     * `YerelDepo.programOnbellegiYaz` ile önbelleğe yazar (ev dışında son hâl salt okunur gösterilir).
     */
    suspend fun programAl(hafta: LocalDate?): AgSonucu<ProgramHaftasi> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * `POST /v2/program`: PC Program sayfasının kurallarıyla yazar. PC'nin kural reddi de `Basarili` döner
     * (`tamam=false`, PC'nin Türkçe `mesaj`'ı; `onayGerekli` ise kullanıcı onaylarsa [ProgramIstegi.onayli] ile yeniden
     * gönderilir). Cevaptaki güncel hafta önbelleğe yazılır. İdempotent değildir: kendiliğinden yeniden GÖNDERİLMEZ.
     */
    suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * `GET /v2/takvim-engel` (saatli engel; bkz. veri/TakvimEngel.kt). Önbelleğe YAZMAZ: çağıran (ui) sonucu
     * [EngelDenetleyici.takvimUygula] ile engele verir (önbellek engel/'in kalıcı hâlindedir). [simdiEsitle] de çeker.
     */
    suspend fun takvimAl(): AgSonucu<TakvimCizelgesi> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * `POST /v2/takvim-engel`: istenen takvimin TAMAMI + son görülen [imza]. Ekleme hemen; kaldırma/kısaltma PC'de
     * ertelenir (yarından itibaren) ve yalnız PC'deki izinle. PC'nin reddi de `Basarili` döner (`tamam=false`).
     * Cevaptaki takvimi çağıran [EngelDenetleyici.takvimUygula] ile uygular. Kendiliğinden YENİDEN GÖNDERİLMEZ.
     */
    suspend fun takvimDuzenle(pencereler: List<TakvimPenceresi>, imza: String): AgSonucu<TakvimSonucu> =
        AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * `POST /v2/takvim/acil` (Aşama 3; bkz. veri/AcilHak.kt): [gun] (telefonun güvenli saatine göre bugün) için günün
     * tek acil hakkını ister. Başarıda PC'nin güncel takvimi (yeni `acil` alanıyla; çağıran engele uygular), 409
     * `hak_yok` ise [AcilSonucu.HakYok]. Çevrimdışıyken hak yoktur. Kendiliğinden YENİDEN GÖNDERİLMEZ.
     */
    suspend fun takvimAcil(gun: LocalDate): AgSonucu<AcilSonucu> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * Aşama 3 fikir 4: `POST /v2/durtuler` (son 7 günün [DurtuAyna.gunluk] özeti; yalnız saat başı sayılar). PC aynı
     * tarihi üzerine yazar (idempotent). [simdiEsitle] oturumlardan sonra gönderir; hatası (eski PC 404) eşitlemeyi bozmaz.
     */
    suspend fun durtuleriGonder(gunler: List<DurtuGunOzeti>): AgSonucu<Unit> = AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")

    /**
     * Bulgu 5: engel kırılmalarını PC'ye bildirir (`POST /v2/engel-olaylari`, bkz. veri/EngelOlayi.kt). Başarıda
     * PC'nin aldığı olay kimlikleri; çağıran ([com.opus.sayac.ui.Esitleyici]) onları defterden düşer. İsteğe bağlıdır:
     * desteklemeyen istemci / eski PC (404) Hata döner, olaylar telefonda sırada kalır. Kendiliğinden YENİDEN GÖNDERİLMEZ
     * (sonraki eşitlemede yeniden denenir; kimlikle idempotent).
     */
    suspend fun engelOlaylariGonder(olaylar: List<EngelOlayi>): AgSonucu<List<String>> =
        AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")
}

/** Telefonda DNS süzgeci (VpnService). engel/ paketi uygular. */
interface EngelDenetleyici {
    /** Engel kartının durum satırı (öncelikli uyarılar dahil). */
    val durum: StateFlow<EngelDurumu>

    /**
     * VPN izni gerekiyorsa `VpnService.prepare` niyetini döner (ui `startActivityForResult` ile açar);
     * izin zaten verilmişse null. Çağrı VPN hakkını bu uygulamaya geçirir (açık olan başka VPN kapanır): yalnız
     * kullanıcı izin tuşuna basınca çağrılır. Durum göstermek için [izinVar].
     */
    fun izinNiyeti(): Intent?

    /** VPN izni verilmiş mi (yalnız okur, başka VPN'e dokunmaz). */
    fun izinVar(): Boolean

    /** Engeli başlatır. [bitis] null: süresiz (ya da ders bitene dek). İzin yoksa durum VpnIzniYok olur. */
    fun baslat(neden: EngelNedeni, bitis: OffsetDateTime?)

    /**
     * Yalnız [neden]'i kaldırır. DERS: telefondaki ders bitti (elle engel ve PC kiraları kalır).
     * ELLE: Engel kartından kapatma (telefonun elle nedeni + PC'nin elle kirası). PC'nin ders kirası telefondan kapanmaz.
     */
    fun durdur(neden: EngelNedeni)

    /** Engellenecek alan adları (telefonda=true olanlar). Servis çalışıyorsa hemen uygulanır. */
    fun listeGuncelle(alanAdlari: Set<String>)

    /** Taze `/v2/durum` cevabındaki PC saati: kira kararları PC saatine göre verilir (telefon saati kurcalanırsa). */
    fun pcSaati(pcSimdi: OffsetDateTime)

    /** Taze (bu eşitlemede alınmış) `/v2/engel` cevabını uygular: PC kirası yenilenir, liste önbelleğe girer. */
    fun pcEngeliUygula(bilgi: EngelBilgisi)

    /** İzin ekranından dönünce / uygulama öne gelince: durum satırını ve servisi hâle göre tazeler. */
    fun durumuYenile()

    /**
     * Kurcalamaya dayanıklı "şimdi" (açılıştan geçen süreye bağlı taban; PC saati gelince ona çekilir). Ders sayacı
     * oturum etiketlerini bununla çapalar: telefon saati geri alınıp ders başlatılır ya da uygulama zorla durdurulup
     * saat değiştirilirse süre şişmez. Varsayılan (sahteler): duvar saati.
     */
    fun guvenliSimdi(): OffsetDateTime = OffsetDateTime.now()

    /**
     * Güvenlik G15 K11: ders sayacının çapa anı. [guvenliSimdi], alt sınırı PC saati ya da telefon saati geri alınınca
     * (yeniden başlatmayla da) geri gitmeyen saatlerle (engel/SayacCapasi). Varsayılan (sahteler): [guvenliSimdi].
     */
    fun sayacSimdi(): OffsetDateTime = guvenliSimdi()

    /**
     * G15 K12: telefon yeniden başlatıldıysa önceki açılışta son görülen sayaç anı ([sayacSimdi] çerçevesi) ve kapanışın
     * görülüp görülmediği; yoksa null. Okumak silmez (bulgu 13): karar uygulanınca [oncekiAcilisIslendi] çağrılır.
     * Varsayılan (sahteler): null.
     */
    fun oncekiAcilis(): OncekiAcilis? = null

    /** Önceki açılış anı ders sayacına uygulandı (ya da uygulanacak ders yoktu): kayıt silinir. Varsayılan: yok sayar. */
    fun oncekiAcilisIslendi() {}

    /** Bulgu 5: PC'ye henüz gitmemiş engel kırılmaları (zorla durdurma, VPN kesilmesi...). Varsayılan: yok. */
    fun engelOlaylari(): List<EngelOlayi> = emptyList()

    /** PC'nin aldığı kırılmalar defterden düşer. Varsayılan: yok sayar. */
    fun engelOlaylariGonderildi(kimlikler: Collection<String>) {}

    /** G15 K12: ders sürerken düzenli çağrılır; son görülen an kalıcı yazılır. Varsayılan: yok sayar. */
    fun nabiz() {}

    /**
     * Saatli engel takvimi (birleştirilmiş önbellek; PC'ye ulaşılamasa da kararı bu verir). Varsayılan (sahteler): yok.
     */
    val takvim: StateFlow<TakvimCizelgesi?> get() = TAKVIM_YOK

    /**
     * PC'den gelen takvimi uygular (eşitleme ya da düzenleme cevabı). Önbellekle birleştirilir: artırma hemen,
     * azaltma en erken telefonun hesapladığı gece yarısında (TakvimKurali.birlestir). Varsayılan: yok sayar.
     */
    fun takvimUygula(takvim: TakvimCizelgesi) {}

    /**
     * PC'den gelen ders engeli ve bağlantı kopunca süreceği an (A6, veri/BaglantiEngeli.kt); PC ders engeli yoksa null.
     * Varsayılan (sahteler): yok.
     */
    val baglantiEngeli: StateFlow<BaglantiEngeli?> get() = BAGLANTI_ENGELI_YOK

    /** Telefondan eklenip PC'ye henüz ulaşmamış saatli engel saatleri (veri/YerelTakvim.kt). Varsayılan: yok. */
    val yerelTakvim: StateFlow<List<YerelEk>> get() = YEREL_TAKVIM_YOK

    /** 5 dk değiştirme süresi için cihaz ölçümü. Varsayılan (sahteler): duvar saatinden. */
    fun cihazAni(): CihazAni = CihazAni(System.nanoTime() / 1_000_000L, 0, guvenliSimdi().toEpochSecond())

    /** Telefondan eklenen saatleri değiştirir; [degis] null dönerse değişmez (false). Varsayılan: desteklenmez. */
    fun yerelTakvimDegistir(degis: (List<YerelEk>, CihazAni) -> List<YerelEk>?): Boolean = false
}

private val TAKVIM_YOK: StateFlow<TakvimCizelgesi?> = MutableStateFlow(null)
private val SAAT_FARKI_YOK: StateFlow<Long?> = MutableStateFlow(null)
private val BAGLANTI_ENGELI_YOK: StateFlow<BaglantiEngeli?> = MutableStateFlow(null)
private val YEREL_TAKVIM_YOK: StateFlow<List<YerelEk>> = MutableStateFlow(emptyList())

/**
 * Uygulamanın geçmiş süreç kapanışları ve işlenmiş olanların kaydı. Ders sürerken uygulama zorla durdurulduysa
 * sayaç o anda duraklatılır (ui/ana/Kapanis.kt kararı; arada geçen süre çalışma sayılmaz). Gerçeği
 * veri/AndroidKapanisGecmisi (ActivityManager.getHistoricalProcessExitReasons, izin istemez); sahteler ve gösterim
 * [Yok] kullanır. Hiçbiri istisna fırlatmaz.
 */
interface KapanisGecmisi {
    /** Son kapanışlar (sıra önemsiz); okunamazsa boş. */
    suspend fun sonKapanislar(): List<SurecKapanisi>
    /** İşlenmiş kapanışların zamanları (epoch ms); null: hiç yazılmadı (ilk açılış: eski kapanışlar işlenmez). */
    suspend fun islenenler(): Set<Long>?
    suspend fun islenenleriYaz(zamanlar: Set<Long>)

    /** Kapanış bilgisi yok (sahte / gösterim): sayaca hiç dokunulmaz. */
    object Yok : KapanisGecmisi {
        override suspend fun sonKapanislar(): List<SurecKapanisi> = emptyList()
        override suspend fun islenenler(): Set<Long>? = emptySet()
        override suspend fun islenenleriYaz(zamanlar: Set<Long>) {}
    }
}

/**
 * Yerel kalıcı depo (Android yerleşik SharedPreferences / SQLite; dış kütüphane yok).
 * Akışlar veri değişince yeni değer yayar.
 */
interface YerelDepo {
    // --- Dersler
    val dersler: Flow<List<Ders>>
    /** PC'den gelen listeyle değiştirir (telefonda eklenmiş, henüz gönderilmemiş dersler korunur). */
    suspend fun dersleriYaz(dersler: List<Ders>)
    /** "+ Yeni ders": yerel ekler, negatif geçici kimlik döner (sonraki eşitlemede PC'de oluşturulur). */
    suspend fun dersEkle(ad: String, renk: String, planSn: Long): Ders
    /**
     * Telefonda eklenen dersin ([eski] negatif geçici kimlik) PC'deki karşılığı ([yeni]) geldi: ders listesi,
     * gönderilmemiş oturumlar, süren oturum ve son seçilen ders yeni kimliğe geçer. Eşleme kalıcı tutulur: bellekteki
     * sayaç eski kimliği taşıyorsa sonradan kaydedilen oturum / süren kayıt da çevrilir. Varsayılan: hiçbir şey.
     */
    suspend fun dersKimligiDegistir(eski: Long, yeni: Ders) {}
    suspend fun sonSecilenDers(): Long?
    suspend fun sonSecilenDersiYaz(dersId: Long)

    // --- Süren oturum (uygulama kapanıp açılınca sayaç kaybolmasın)
    suspend fun surenOturum(): SurenOturum?
    /** null: süren oturum yok (ders bitti / başlamadı). */
    suspend fun surenOturumYaz(oturum: SurenOturum?)
    /**
     * Süren kaydı yalnız hâlâ [uuid] dersine aitse siler (tur 3, B1: Durdur'un gecikmeli silmesi arada başlatılan
     * dersin kaydını silmesin). Sildiyse true. Varsayılan: oku-karşılaştır-yaz (tek yazıcılı depolar için yeterli).
     */
    suspend fun surenOturumSil(uuid: String): Boolean {
        if (surenOturum()?.uuid != uuid) return false
        surenOturumYaz(null); return true
    }
    /** Süren kayıt hâlâ [uuid] dersine aitse [yeni] ile değiştirir (B6: Durdur'un kuyruk yazımı başarısız). */
    suspend fun surenOturumDegistir(uuid: String, yeni: SurenOturum?): Boolean {
        if (surenOturum()?.uuid != uuid) return false
        surenOturumYaz(yeni); return true
    }

    /**
     * Günün verilen molaları ("Bugünün akışı" şeridi; tur 2, B12): süreç ölse de şerit kaybolmasın. Yalnız görünüm
     * içindir (PC'ye gitmez); depo son iki günü ve en çok 100 molayı tutar.
     */
    suspend fun gunMolalari(): List<Aralik> = emptyList()
    suspend fun gunMolalariYaz(molalar: List<Aralik>) {}

    // --- Oturumlar (+ aralıklar)
    suspend fun oturumKaydet(oturum: Oturum)
    /** "Geri al": henüz gönderilmemiş oturumu kuyruktan siler (gönderilmişe dokunmaz). */
    suspend fun oturumSil(uuid: String)
    /** Henüz PC'ye gönderilmemiş oturumlar (eskiden yeniye). */
    suspend fun gonderilmemisOturumlar(): List<Oturum>
    /**
     * PC'ye ŞİMDİ gönderilebilecekler: gönderilmemişler, "Geri al" penceresi açık olanlar ([gonderimiBeklet]) hariç.
     * Eşitleme yalnız bunları gönderir: Geri al ile arka plan eşitlemesi yarışıp aynı oturum kimliği PC'ye kısa hâliyle
     * gidince sayaç aynı kimlikle sürüyordu ve PC sonraki uzun hâli "zaten alındı" diye atlıyordu (çalışma kayboluyordu).
     */
    suspend fun gonderilecekOturumlar(): List<Oturum> = gonderilmemisOturumlar()
    /** Geri al penceresi açıldı: [uuid] gönderilmez. Bellekte tutulur (süreç ölünce kalkar, Geri al da kalmaz). */
    fun gonderimiBeklet(uuid: String) {}
    /** Geri al penceresi kapandı (ya da geri alındı): [uuid] yeniden gönderilebilir. */
    fun gonderimiSerbestBirak(uuid: String) {}
    /** PC'nin aldığı oturumları "gönderildi" işaretler. */
    suspend fun gonderildiIsaretle(uuidler: Collection<String>)
    /**
     * Mola hakkı hesabına ([molaHakkiHesapla]) girecek oturumlar: gönderilmemişler + PC'ye gönderilmiş ama PC'nin mola
     * bakiyesi o gönderimden SONRA henüz okunmamış olanlar (20 Aralık, bulgu 2). Oturum POST'u ile `/v2/durum` arasında
     * bağlantı koparsa önbellekteki bakiye bayattır: o oturumun kullandığı mola henüz düşülmemiş, kazancı henüz
     * eklenmemiştir. Bu oturumlar bayat bakiyeye karşı hâlâ yerelden sayılır; bakiye tazelenince ([pcDurumOnbellegiYaz])
     * hesaptan çıkar. Varsayılan (bekletme kaydı tutmayan depolar): yalnız gönderilmemişler.
     */
    suspend fun molaHesabindakiOturumlar(): List<Oturum> = gonderilmemisOturumlar()
    /**
     * PC'nin KALICI reddettiği (ya da telefonun gönderemeyeceği) oturumlar (uuid -> neden; 20 Aralık): kuyruktan çıkar
     * ama SİLİNMEZ. Kayıt [Oturum.redNedeni] ile kalır; telefonun toplamları onu "PC'de yok" sayar ve eşitleme satırı
     * bildirir. Varsayılan (eski sahteler): yalnız "gönderildi" işareti.
     */
    suspend fun reddedildiIsaretle(nedenler: Map<String, String>) { gonderildiIsaretle(nedenler.keys) }
    /**
     * PC sınırını aşan gönderilmemiş oturumu ([uuid]) parçalarıyla değiştirir ([oturumuBol]): [parcalar] gönderilmemiş,
     * [kirpilan] (varsa) reddedilmiş olarak aynı yere yazılır. Kayıt yoksa ya da gönderilmişse false (hiçbir şey
     * değişmez). Varsayılan: desteklenmez (false; oturum kuyrukta kalır).
     */
    suspend fun oturumuParcala(uuid: String, parcalar: List<Oturum>, kirpilan: Oturum?): Boolean = false
    /** Reddedilmiş olarak saklanan oturumlar ([reddedildiIsaretle]). Varsayılan: yok. */
    fun reddedilenOturumlar(): Flow<List<Oturum>> = flowOf(emptyList())
    /**
     * O mantıksal günün yerel oturumları (istatistik ve ana sayfa "telefon" payı). Gün = oturumun başladığı mantıksal
     * gün ([oturumGunu]; gün [pcGecmisi]'nin `gunBaslangicSaati`'nde döner, PC ile aynı).
     */
    fun gununOturumlari(gun: LocalDate): Flow<List<Oturum>>
    /**
     * [bas]..[bit] (dahil) günlerinin yerel oturumları, salt okunur (İstatistik). Gün = [oturumGunu].
     * Depo yalnız gönderilmemişleri ve son 35 günün gönderilmişlerini tutar; daha eskisi [pcGecmisi]'ndedir.
     */
    fun donemOturumlari(bas: LocalDate, bit: LocalDate): Flow<List<Oturum>> {
        val gunler = generateSequence(bas) { it.plusDays(1) }.takeWhile { !it.isAfter(bit) }.toList()
        if (gunler.isEmpty()) return flowOf(emptyList())
        return combine(gunler.map { gununOturumlari(it) }) { l -> l.flatMap { it } }
    }

    // --- Önbellek (ev dışında çalışmak için)
    suspend fun pcDurumOnbellegi(): PcDurumu?
    suspend fun pcDurumOnbellegiYaz(durum: PcDurumu)
    /** Eşleşme kaldırılınca (eski PC'nin dersi/molası bildirim, alarm ya da widget üretmesin). Varsayılan: hiçbir şey. */
    suspend fun pcDurumOnbellegiSil() {}
    /**
     * PC'nin son bildirdiği mola hakkı (Mola kartı, 20 Aralık). Kalıcı depoda uygulama yeniden açılınca da durur;
     * varsayılan: bellekteki PC durumundan. Eşleşme kaldırılınca ([pcDurumOnbellegiSil]) silinir.
     */
    suspend fun molaBakiyesi(): MolaBakiyesi? = pcDurumOnbellegi()?.let { MolaBakiyesi(it.molaBakiyeSn, it.alindi, it.molaKurali.orEmpty()) }
    suspend fun engelOnbellegi(): EngelBilgisi?
    suspend fun engelOnbellegiYaz(engel: EngelBilgisi)
    val sonEsitleme: Flow<OffsetDateTime?>
    suspend fun sonEsitlemeYaz(zaman: OffsetDateTime)

    // --- PC ders geçmişi (docs/sozlesme-esitleme.md §9): uygulamaya özel, yedek/aktarma dışı; 35 gün sınırı UYGULANMAZ.
    val pcGecmisi: StateFlow<PcGecmisi>
    /** Sayfayı işler (bkz. [sayfaEkle]): [kapsamBas]..[kapsamBit] arasındaki eski günler sayfadakilerle değişir. */
    suspend fun pcGecmisiYaz(sayfa: GecmisSayfasi, kapsamBas: LocalDate?, kapsamBit: LocalDate?, alindi: OffsetDateTime)
    /** Eşleşme kaldırılınca. */
    suspend fun pcGecmisiSil()

    // --- Haftalık program önbelleği (veri/Program.kt; son 8 hafta, kalıcı)
    /** [hafta] gününün haftası (Pazartesiye hizalanır) önbellekte varsa. */
    suspend fun programOnbellegi(hafta: LocalDate): ProgramHaftasi? = null
    suspend fun programOnbellegiYaz(program: ProgramHaftasi) {}
    /** Eşleşme kaldırılınca / yeni PC ile eşleşince (başka PC'nin programı gösterilmesin). Sıradaki değişiklikler de silinir. */
    suspend fun programOnbellegiSil() {}

    // --- Bağlantısızken yapılan program değişiklikleri (veri/YerelProgram.kt; kalıcı)
    suspend fun programKuyrugu(): ProgramKuyrugu = ProgramKuyrugu()
    /** [degis] null dönerse değişmez. true: yazıldı. */
    suspend fun programKuyruguDegistir(degis: (ProgramKuyrugu) -> ProgramKuyrugu?): Boolean = false

    /** Telefonda eklenen dersin eklendiği gün ("Hedef (dk)" PC'de o günün hedefi olur); bilinmiyorsa null. */
    suspend fun yeniDersGunu(dersId: Long): LocalDate? = null

    // --- Tercihler
    /** Wi-Fi eşitlemesi açık mı (Ayarlar anahtarı). Kapalıyken ne ui ne ag eşitleme isteği yapar. */
    val esitlemeAcik: StateFlow<Boolean>
    fun esitlemeAcikYaz(acik: Boolean)
    /** Planlı saat hatırlatmaları açık mı (Ayarlar anahtarı; varsayılan açık). Kapalıyken alarm kurulmaz. */
    val hatirlatmaAcik: StateFlow<Boolean> get() = HATIRLATMA_VARSAYILAN
    fun hatirlatmaAcikYaz(acik: Boolean) {}
    /** "PC dersini telefonda göster" (sözleşme "7"; varsayılan açık): PC'de ders sürerken salt okunur kalıcı bildirim. */
    val pcDersiGoster: StateFlow<Boolean> get() = HATIRLATMA_VARSAYILAN
    fun pcDersiGosterYaz(acik: Boolean) {}

    // --- Telefonda elle yönetilen site hedefleri
    val siteHedefleri: Flow<List<SiteHedefi>>
    suspend fun siteHedefiYaz(hedef: SiteHedefi)
    suspend fun siteHedefiSil(alan: String)
}

/** [YerelDepo.hatirlatmaAcik] varsayılanı (kalıcı tercihi olmayan depolar: hep açık). */
private val HATIRLATMA_VARSAYILAN: StateFlow<Boolean> = kotlinx.coroutines.flow.MutableStateFlow(true)
