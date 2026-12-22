package com.opus.sayac.veri

import java.time.OffsetDateTime

/*
 * Ortak veri sınıfları (sahibi: iskelet / yönetici). ui/, ag/, engel/ bunları kullanır, DEĞİŞTİRMEZ;
 * değişiklik gerekirse yöneticiye bildirilir. Alan adları PC sözleşmesindeki JSON adlarının Kotlin karşılığıdır
 * (docs/sozlesme-esitleme.md §8). Zamanlar saat dilimli (ISO-8601 +03:00) -> OffsetDateTime.
 */

/** Ders (PC `dersler: [{id, ad, renk}]`; hedef `plan_sn`). [id] < 0: telefonda eklenmiş, PC'ye henüz gitmemiş. */
data class Ders(
    val id: Long,
    val ad: String,
    /** "#RRGGBB" — kullanıcı verisi, PC'den gelir. */
    val renk: String,
    /** Dersin hedef süresi (sn); bilinmiyorsa 0. */
    val planSn: Long = 0,
)

/** Çalışma aralığı: duraklama ve molalar HARİÇ. */
data class Aralik(val basladi: OffsetDateTime, val bitti: OffsetDateTime) {
    val sureSn: Long get() = java.time.Duration.between(basladi, bitti).seconds
}

/** Telefonda biten ders oturumu (`POST /v2/oturumlar` öğesi). */
data class Oturum(
    /** Tekrar gönderimde PC'nin atlaması için kalıcı kimlik (UUID metni). */
    val uuid: String,
    val dersId: Long,
    val basladi: OffsetDateTime,
    val bitti: OffsetDateTime,
    val netSn: Long,
    val araliklar: List<Aralik>,
    /**
     * Bu derste mola hakkından ("Mola kullan") harcanan süre (sn; 20 Aralık). > 0 ise `mola_sn` olarak gider, PC
     * bakiyeden düşer. Eski PC alanı yok sayar. Kısa (5 dk) mola buraya sayılmaz.
     */
    val molaSn: Long = 0,
    /**
     * Yalnız yerel kayıt (protokolde yok; 20 Aralık): PC bu oturumu KALICI reddetti ya da telefon gönderemedi (ör.
     * "eski", "ders_yok", "sure"). null: normal oturum. Reddedilen oturum silinmez: kuyruktan çıkar ama telefonun
     * toplamlarında ve istatistiğinde "PC'de yok" sayılarak kalır; eşitleme satırı kullanıcıya bildirir.
     */
    val redNedeni: String? = null,
)

/** `GET /v2/durum` içindeki etkin ders. */
data class AktifDers(
    val dersId: Long,
    val dersAdi: String,
    val basladi: OffsetDateTime,
    val durum: AktifDersDurumu,
)

enum class AktifDersDurumu { CALISIYOR, DURAKLATILDI, MOLA }

data class DersGunluk(val id: Long, val ad: String, val renk: String, val sn: Long, val planSn: Long)

data class BugunOzeti(val toplamSn: Long, val hedefSn: Long, val dersler: List<DersGunluk>)

/** `GET /v2/durum` cevabı. */
data class PcDurumu(
    val pcAdi: String,
    val simdi: OffsetDateTime,
    val dersAktif: AktifDers?,
    val bugun: BugunOzeti,
    val dersler: List<Ders>,
    val molaBakiyeSn: Long,
    /**
     * Cevabın TELEFON saatine göre alındığı an (ağ katmanı doldurur; protokolde yok). PC özetinin hangi telefon
     * oturumlarını içerdiğine aynı saatle karar verilir (telefon/PC saat farkı çift sayım yapmasın).
     */
    val alindi: OffsetDateTime? = null,
    /** Sözleşme (günlük kullanım): `seri`; yoksa ya da geçersizse null (telefon eski davranır). */
    val seri: PcSeri? = null,
    /** `mola`: PC'de süren mola; yoksa / `null` / geçersizse null. */
    val mola: PcMola? = null,
    /** `koc`: gün durumu (widget koç satırı); yoksa ya da geçersizse null. */
    val koc: PcKoc? = null,
    /**
     * Cevabın alındığı an, telefonun TEKDÜZE saatinde (SystemClock.elapsedRealtime, ms; ağ katmanı doldurur, protokolde
     * yok). PC mola hatırlatması bununla çevrilir: duvar saati ileri/geri alınsa da kaymaz. Önbellek yalnız bellekte
     * (aynı açılış), null: eski yol ([alindi], duvar saati).
     */
    val alindiMono: Long? = null,
    /** `mola_kurali` (20 Aralık): ders başına mola kuralı (telefonun tahmini molası); yoksa / geçersizse null. */
    val molaKurali: Map<Long, MolaKurali>? = null,
)

/** `/v2/durum` `seri`: `{gun: 0..3650, bugun_tuttu}`. Salt gösterim. */
data class PcSeri(val gun: Int, val bugunTuttu: Boolean)

/** `/v2/durum` `mola`: PC'de süren mola ([bitis] PC saatiyle; [sureSn] 1..6 sa). Salt hatırlatma. */
data class PcMola(val bitis: OffsetDateTime, val sureSn: Long)

/** `/v2/durum` `koc`: gün durumu ([durum] bilinen bir kod, [eksikDk] 0..1440). Salt gösterim. */
data class PcKoc(val durum: KocDurum, val eksikDk: Int)

/** Engel listesindeki site (`liste: [{ad, alanlar, grup}]`). */
data class EngelSitesi(val ad: String, val alanlar: List<String>, val grup: String?)

data class EngelGrubu(val kimlik: String, val ad: String)

/** TAKVIM: saatli engel penceresi (veri/TakvimEngel.kt); telefondan kapatılamaz, pencere bitince kendiliğinden kalkar. */
enum class EngelNedeni { DERS, ELLE, TAKVIM }

/**
 * `GET /v2/engel` cevabı (site_engeli `paylasim_ozeti()` + `{etkin, neden, bitis}`).
 * [bitis] geçmediyse ve [etkin] ise telefon engeli "kira" ile açık tutar.
 */
data class EngelBilgisi(
    val etkin: Boolean,
    val neden: EngelNedeni?,
    val bitis: OffsetDateTime?,
    val siteler: List<EngelSitesi>,
    val gruplar: List<EngelGrubu>,
    /** PC listesinin sürümü (`surum`); önbellek tazeliği için. */
    val surum: String,
    /** `nedenler` içindeki ders nedeninin bitişi (PC ders sonunu biliyorsa; A6). Yoksa null: üst `bitis` kısa kiradır. */
    val dersSonu: OffsetDateTime? = null,
)

/** Site başına cihaz bayrakları (spec-T2 kodcu notu): yerel liste ve kuyruk için. */
data class SiteHedefi(val alan: String, val grup: String?, val telefonda: Boolean, val bilgisayarda: Boolean)

/** `POST /v2/oturumlar` cevabı. */
data class OturumGonderimSonucu(val alinan: List<String>, val reddedilen: List<Reddedilen>) {
    data class Reddedilen(val uuid: String, val neden: String)
}

/** `POST /v2/elle-engel` gövdesi. */
sealed interface ElleEngelIstegi {
    /** [sureDk]: null = süresiz, ya da 25 / 50. */
    data class Baslat(val sureDk: Int?) : ElleEngelIstegi {
        init { require(sureDk == null || sureDk == 25 || sureDk == 50) { "sure_dk yalnız null|25|50" } }
    }
    data object Durdur : ElleEngelIstegi
}

/** Keşif (UDP "OPUS!v2 <port> ...") ya da elle girilen PC adresi. */
data class PcAdresi(val ip: String, val port: Int)

/** Ağ çağrısı sonucu; ağ hatası istisna olarak sızmaz. */
sealed interface AgSonucu<out T> {
    data class Basarili<T>(val deger: T) : AgSonucu<T>
    data class Hata(val tur: AgHatasi, val ayrinti: String? = null) : AgSonucu<Nothing>
}

enum class AgHatasi {
    /** Ağda PC yok / zaman aşımı. */
    ULASILAMIYOR,
    /** 401: imza/anahtar geçersiz ya da eşleşme kaldırılmış. */
    YETKISIZ,
    /** 403 onay_bekliyor. */
    ONAY_BEKLIYOR,
    /** 503 mesgul / 429. Sonra yeniden denenir. */
    MESGUL,
    /** Cevap imzası doğrulanmadı — cevap KULLANILMAZ. */
    IMZA_GECERSIZ,
    /** 400 ve diğerleri. */
    GECERSIZ,
    ESLESMEMIS,
}

/** Bağlantı rozeti / eşitleme satırı için durum (spec-T2 §2). */
sealed interface BaglantiDurumu {
    data object Eslesmemis : BaglantiDurumu
    data class Bagli(val pcAdi: String, val sonEsitleme: OffsetDateTime?) : BaglantiDurumu
    data class Esitleniyor(val pcAdi: String) : BaglantiDurumu
    data class Ulasilamiyor(val pcAdi: String, val sonEsitleme: OffsetDateTime?) : BaglantiDurumu
}

/** Eşleştirme akışının adımları (docs/sozlesme-esitleme.md §3-4). */
sealed interface EslestirmeAdimi {
    data object Gonderiliyor : EslestirmeAdimi
    /** İki ekranda aynı görünmesi gereken kod, "123 456" biçiminde. */
    data class DogrulamaKodu(val kod: String) : EslestirmeAdimi
    /** PC'de Onayla bekleniyor (en çok 5 dk). */
    data object OnayBekleniyor : EslestirmeAdimi
    data class Tamam(val pcAdi: String) : EslestirmeAdimi
    data class Basarisiz(val neden: EslestirmeHatasi) : EslestirmeAdimi
}

enum class EslestirmeHatasi {
    KOD_GECERSIZ, IPTAL, ZATEN_ESLI, REDDEDILDI, ZAMAN_ASIMI, ULASILAMIYOR, IMZA_GECERSIZ,
    /** PC kodu doğruladı ama iki cihazın saati 60 sn'den fazla farklı (bkz. ag/SaatFarki). */
    SAAT_FARKI,
    /** Bilgisayardaki Carbon iki adımlı eşleştirmeyi bilmiyor (eski sürüm): önce bilgisayardaki uygulama güncellenmeli. */
    SURUM_UYUMSUZ,
}

/** Telefondaki engelin (VPN) durumu; Engel kartındaki tek durum satırının önceliği sırasıyla (spec-T2 §3). */
sealed interface EngelDurumu {
    data object VpnIzniYok : EngelDurumu
    data object OzelDnsAcik : EngelDurumu
    /** [engelBekliyor]: engel açık olmalı ama başka VPN yüzünden çalışmıyor; false: engel kapalı, izin de yok. */
    data class BaskaVpnAcik(val engelBekliyor: Boolean = false) : EngelDurumu
    /**
     * [acik] false: hazır ama kapalı. [bitis] null + acik: süresiz (en geç biten neden; duvar saati).
     * [neden]: açıkken DERS = bir ders nedeni sürüyor (telefonda ders ya da PC'nin ders/oturum kirası; telefondan
     * kapatılamaz), TAKVIM = saatli engel penceresi (ders yokken; telefondan kapatılamaz, pencere bitince kalkar),
     * ELLE = yalnız elle engel; kapalıyken null. [baskaVpn]: engel kapalı ve başka bir VPN açık (ona dokunulmaz).
     */
    data class Hazir(val acik: Boolean, val bitis: OffsetDateTime?, val neden: EngelNedeni? = null, val baskaVpn: Boolean = false) :
        EngelDurumu
}

/** Sürmekte olan (bitmemiş) telefon dersinin evresi. */
enum class SurenEvre { CALISIYOR, DURAKLATILDI, MOLA }

/**
 * Süren ders oturumu: uygulama/süreç kapanıp açılınca sayaç kaldığı yerden sürsün diye YerelDepo'da kalıcı.
 * Sayaç zaman damgasıyla yürür; [araliklar] kapanmış çalışma aralıkları, [acikBasi] CALISIYOR'da açık aralığın başı,
 * [molaBasi] MOLA'da molanın başı.
 */
data class SurenOturum(
    val evre: SurenEvre,
    val ders: Ders,
    val uuid: String,
    val basladi: OffsetDateTime,
    val araliklar: List<Aralik>,
    val acikBasi: OffsetDateTime?,
    val molaBasi: OffsetDateTime?,
    /** MOLA'da mola hakkından kullanılan molanın uzunluğu (sn); null: kısa (5 dk) mola. */
    val bakiyeMolaSn: Long? = null,
    /** Bu derste mola hakkından şimdiye dek harcanan (kapanmış) süre (sn). */
    val harcananMolaSn: Long = 0,
    /** DURAKLATILDI: mola süresi dolunca kendiliğinden duraklatıldı ("Mola bitti · devam edelim mi?"; tur 2, B12). */
    val molaBitti: Boolean = false,
)

/**
 * PC'nin son bildirdiği mola hakkı ([sn]; borç varsa eksi) ve alındığı an (telefon saati). Kalıcı: telefon PC'den
 * uzaktayken (kütüphane) ve uygulama yeniden açılınca da mola hakkı görünsün diye (20 Aralık).
 */
data class MolaBakiyesi(
    val sn: Long,
    val alindi: OffsetDateTime?,
    /** PC'nin son bildirdiği ders başına mola kuralı (bağlantı yokken tahmini mola için); bilinmiyorsa boş. */
    val kurallar: Map<Long, MolaKurali> = emptyMap(),
)

/**
 * Android'in bildirdiği geçmiş bir süreç kapanışı (ApplicationExitInfo'nun gereken kısmı). [zamanMs]: kapanış anı,
 * duvar saati (epoch ms). [kullaniciDurdurdu]: kullanıcı durdurdu (Ayarlar'da "Zorla durdur" ya da son
 * uygulamalardan kaydırma; REASON_USER_REQUESTED). Bellek yetersizliği, çökme, üretici pil yöneticisi vb. false.
 */
data class SurecKapanisi(val zamanMs: Long, val kullaniciDurdurdu: Boolean)

/**
 * Önceki açılıştan devralınan sayaç anı (telefon yeniden başlatıldı). [sonAnMs]: önceki açılışta son görülen sayaç anı
 * (epoch ms, sayaç çerçevesi); açılış anı doğrulanamazsa açık aralık burada kapanır. [kapanisGoruldu]: telefon
 * kapanırken uygulama süreci canlıydı ve kapanışı gördü (ACTION_SHUTDOWN). Yalnız tanı bilgisidir: yeniden başlatma
 * kararı (ui/ana/AcilisKapanisi.kt) bilerek ona BAKMAZ, iki durumda da aynı kural geçerlidir.
 */
data class OncekiAcilis(val sonAnMs: Long, val kapanisGoruldu: Boolean)

/**
 * [EsitlemeIstemcisi.simdiEsitle] sonucu: bu eşitlemede doğrulanmış taze PC cevapları. Önbellek yazımı istemcide
 * yapılmıştır; çağıran yalnız telefondaki engele uygular ([durum] `simdi` -> pcSaati, [engel] -> pcEngeliUygula).
 * [engel] null: PC'de site engeli kapalı (503) — eşitleme yine başarılıdır.
 */
data class EsitlemeOzeti(
    val durum: PcDurumu,
    val engel: EngelBilgisi?,
    /** `GET /v2/takvim-engel` (saatli engel); null: PC desteklemiyor ya da okunamadı (önbellekteki takvim kalır). */
    val takvim: TakvimCizelgesi? = null,
)
