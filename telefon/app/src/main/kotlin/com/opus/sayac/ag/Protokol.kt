package com.opus.sayac.ag

import com.opus.sayac.veri.AktifDers
import com.opus.sayac.veri.AktifDersDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.DurtuGunOzeti
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelGrubu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.EngelSitesi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcDurumu
import java.math.BigInteger
import java.security.SecureRandom
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit

/*
 * Protokol v2 (docs/sozlesme-esitleme.md): istek hazırlama, cevap doğrulama, JSON <-> veri modeli. Saf Kotlin
 * (Android'e bağımlı değil). PC karşılığı: kimlik.py (istek_hazirla, cevap_ac, eslestirme_*), servis.py.
 */
internal object Protokol {
    const val BASLIK_ZAMAN = "X-Opus-Zaman"
    const val BASLIK_NONCE = "X-Opus-Nonce"
    const val BASLIK_IMZA = "X-Opus-Imza"
    const val BASLIK_MUHUR = "X-Opus-Muhur"
    /** "1": PC cevap AAD'sine dinlediği "ip:port"u ekler (sozlesme "Adres bağlama"). Her mühürlü istekte gönderilir. */
    const val BASLIK_ADRES = "X-Opus-Adres"
    const val ZAMAN_PAYI_SN = 60L

    const val YOL_ESLESTIR = "/v2/eslestir"
    const val YOL_DURUM = "/v2/durum"
    /** Onay yoklaması: /v2/durum ile aynı cevap; PC bunu kesinleşme için yoklama sayar, teyit saymaz (sozlesme "Kesinleşme"). */
    const val YOL_ESLESME_YOKLAMA = "/v2/durum?eslesme=1"
    /** Cevap 64 KiB sınırını aşınca PC'nin mühürlü 500 hatası; telefon da aşan gövdeyi bu ayrıntıyla bildirir. */
    const val HATA_CEVAP_BUYUK = "cevap_buyuk"
    /** Eşleştirmenin iki adımı (gövdedeki "adim"). Eski tek adımlı gövdeye yeni PC 400 surum_eski der. */
    const val ADIM_TAAHHUT = "taahhut"
    const val ADIM_AC = "ac"
    const val YOL_ENGEL = "/v2/engel"
    const val YOL_OTURUMLAR = "/v2/oturumlar"
    const val YOL_ELLE_ENGEL = "/v2/elle-engel"
    const val YOL_GECMIS = "/v2/gecmis"
    const val YOL_PROGRAM = "/v2/program"
    const val YOL_TAKVIM = "/v2/takvim-engel"
    /** Acil hak (Aşama 3 sözleşmesi docs/ASAMA3_SOZLESME.md §3). PC bu yolu tanımıyorsa (404) yedek yol bir kez denenir. */
    const val YOL_TAKVIM_ACIL = "/v2/takvim/acil"
    const val YOL_TAKVIM_ACIL_YEDEK = "/v2/takvim-engel/acil"
    const val YOL_DURTULER = "/v2/durtuler"
    /** Telefonda eklenen ders PC'de oluşturulur / bulunur (eski PC sürümü 404 verir). */
    const val YOL_DERSLER = "/v2/dersler"
    /** Telefondaki engel kırılmaları (veri/EngelOlayi.kt). Eski PC sürümü 404 verir: olaylar sırada kalır. */
    const val YOL_ENGEL_OLAYLARI = "/v2/engel-olaylari"
    /** Tek istekte en çok olay (PC eklentiler/telefon_esitleme/engel_olaylari.py EN_FAZLA ile aynı). */
    const val ENGEL_OLAY_EN_COK = 50

    /** `/v2/gecmis` sayfa boyu üst sınırı (sözleşme: adet 1..120). */
    const val GECMIS_EN_COK_ADET = 120

    /** PC'nin tek istekte kabul ettiği en çok oturum (servis.py EN_FAZLA_OTURUM). */
    const val ISTEK_BASINA_EN_COK_OTURUM = 50

    private val ZAMAN_RE = Regex("[0-9]{1,12}")
    private val IMZA_RE = Regex("[0-9a-f]{96}")
    /** Yalnız dilimsiz eski zaman metinleri için (PC her zaman dilimli yazar); PC'de tek kaynak core/gun.py TR. */
    private val PC_SAAT_DILIMI: ZoneOffset = ZoneOffset.ofHours(3)
    private val ISO = DateTimeFormatter.ofPattern("uuuu-MM-dd'T'HH:mm:ssxxx")

    class Istek(val basliklar: Map<String, String>, val govde: ByteArray) {
        val nonce: String get() = basliklar.getValue(BASLIK_NONCE)
    }

    fun nonceUret(r: SecureRandom): String = KriptoV2.hex(ByteArray(16).also { r.nextBytes(it) })

    /** Mühürlü gövde dolgusu kovası (PC ag.DURUM_DOLGU_KOVA ile aynı). */
    const val DOLGU_KOVA = 512

    /**
     * POST gövdesinin boyu (ör. kaç oturum gönderildiği) ağdaki dinleyiciye görünmesin diye JSON
     * sonuna ASCII boşluk eklenip [kova] katına tamamlanır (mühürlemeden önce). JSON sondaki boşluğu yok sayar (PC
     * json.loads). Boş gövde dokunulmaz; dolgu PC'nin 64 KiB mühürlü gövde sınırını aşacaksa eklenmez.
     */
    fun dolgu(duz: ByteArray, kova: Int = DOLGU_KOVA, sinir: Int = 64 * 1024 - KriptoV2.MUHUR_EN_KISA): ByteArray {
        if (duz.isEmpty()) return duz
        val ek = Math.floorMod(-duz.size, kova)
        if (ek == 0 || duz.size + ek > sinir) return duz
        return duz + ByteArray(ek) { ' '.code.toByte() }
    }

    /** Eşleşmiş istemci: GET -> gövde yok, mühür `X-Opus-Muhur`'da; POST -> gövde = mühür(JSON). */
    fun istekHazirla(
        kok: ByteArray, metot: String, yol: String, duz: ByteArray?, zamanSn: Long, r: SecureRandom,
        nonce: String = nonceUret(r), gcmNonce: ByteArray? = null,
    ): Istek {
        val zaman = zamanSn.toString()
        val (t2p, _) = KriptoV2.yonAnahtarlari(kok)
        val muhur = KriptoV2.muhurle(t2p, duz ?: ByteArray(0), KriptoV2.istekAad(metot, yol, zaman, nonce), r, gcmNonce)
        t2p.fill(0)
        val b = linkedMapOf(BASLIK_ZAMAN to zaman, BASLIK_NONCE to nonce)
        if (metot == "GET") {
            b[BASLIK_MUHUR] = KriptoV2.hex(muhur)
            return Istek(b, ByteArray(0))
        }
        b["Content-Type"] = "application/octet-stream"
        return Istek(b, muhur)
    }

    /** POST /v2/eslestir: düz JSON gövde, kod anahtarıyla HMAC-SHA384 imzası. */
    fun eslestirmeIstegi(kodAnahtari: ByteArray, govde: ByteArray, zamanSn: Long, nonce: String): Istek {
        val zaman = zamanSn.toString()
        val imza = KriptoV2.eslestirmeImzasi(kodAnahtari, KriptoV2.istekAad("POST", YOL_ESLESTIR, zaman, nonce), govde)
        return Istek(
            linkedMapOf(BASLIK_ZAMAN to zaman, BASLIK_NONCE to nonce, "Content-Type" to "application/json; charset=utf-8",
                BASLIK_IMZA to imza),
            govde,
        )
    }

    /** Eşleştirme 1. adım: yalnız taahhüt C (A_ec/A_dh gizli). */
    fun taahhutGovdesi(cihazAdi: String, c: ByteArray): ByteArray =
        Json.yaz(linkedMapOf("surum" to KriptoV2.SURUM, "takim" to KriptoV2.TAKIM, "adim" to ADIM_TAAHHUT,
            "cihaz_adi" to cihazAdi, "C" to KriptoV2.hex(c))).toByteArray(Charsets.UTF_8)

    /** Eşleştirme 2. adım: A_ec, A_dh ve taahhüt sırrı r açılır (PC'nin B'si alındıktan sonra). */
    fun acmaGovdesi(cihazAdi: String, aEc: ByteArray, aDh: BigInteger, r: ByteArray): ByteArray =
        Json.yaz(linkedMapOf("surum" to KriptoV2.SURUM, "takim" to KriptoV2.TAKIM, "adim" to ADIM_AC,
            "cihaz_adi" to cihazAdi, "A_ec" to KriptoV2.hex(aEc), "A_dh" to KriptoV2.dhHex(aDh), "r" to KriptoV2.hex(r)))
            .toByteArray(Charsets.UTF_8)

    /** Cevabın zaman başlığı: biçim, nonce eşleşmesi (cevap başka isteğe takılamaz), ±60 sn. Uymazsa null. */
    private fun cevapZamani(basliklar: Map<String, String>, istekNonce: String, simdiSn: Long): String? {
        val z = basliklar[BASLIK_ZAMAN] ?: return null
        val n = basliklar[BASLIK_NONCE] ?: return null
        if (!ZAMAN_RE.matches(z) || n != istekNonce) return null
        return if (kotlin.math.abs(simdiSn - z.toLong()) > ZAMAN_PAYI_SN) null else z
    }

    /**
     * Eşleşmiş istemci: cevap mührünü açar. [adres] ("ip:port") verilirse yalnız o adrese bağlı cevap açılır.
     * -> düz bayt | null (doğrulanmadı: KULLANMA).
     */
    fun cevapAc(
        kok: ByteArray, metot: String, yol: String, durum: Int, istekNonce: String,
        basliklar: Map<String, String>, govde: ByteArray, simdiSn: Long, adres: String? = null,
    ): ByteArray? {
        val z = cevapZamani(basliklar, istekNonce, simdiSn) ?: return null
        val (_, p2t) = KriptoV2.yonAnahtarlari(kok)
        return try {
            KriptoV2.muhurAc(p2t, govde, KriptoV2.cevapAad(metot, yol, durum, z, istekNonce, adres))
        } finally {
            p2t.fill(0)
        }
    }

    fun eslestirmeCevabiDogru(
        kodAnahtari: ByteArray, durum: Int, istekNonce: String, basliklar: Map<String, String>, govde: ByteArray,
        simdiSn: Long,
    ): Boolean {
        val z = cevapZamani(basliklar, istekNonce, simdiSn) ?: return false
        val i = basliklar[BASLIK_IMZA] ?: return false
        if (!IMZA_RE.matches(i)) return false
        val beklenen = KriptoV2.eslestirmeImzasi(kodAnahtari, KriptoV2.cevapAad("POST", YOL_ESLESTIR, durum, z, istekNonce), govde)
        return KriptoV2.ayni(beklenen.toByteArray(Charsets.US_ASCII), i.toByteArray(Charsets.US_ASCII))
    }

    // ------------------------------------------------------------ zaman
    /** Doğrulanmış cevaptaki PC zamanından fark (telefon - PC, sn), kimlik penceresiyle (±60) sınırlı. */
    fun saatFarki(telefonSn: Long, pcSn: Long): Long =
        (telefonSn - pcSn).coerceIn(-ZAMAN_PAYI_SN.toLong(), ZAMAN_PAYI_SN.toLong())

    /**
     * Telefonda yapılan değişikliğin damgası (telefon saati) PC saatine çevrilir; PC "en yeni
     * kazanır" kuralında kendi kayıtlarıyla aynı saate göre karşılaştırır. Fark bilinmiyorsa damga aynen kalır.
     */
    fun pcZamanina(telefonSn: Long, farkSn: Long?): Long =
        telefonSn - (farkSn ?: 0L).coerceIn(-ZAMAN_PAYI_SN.toLong(), ZAMAN_PAYI_SN.toLong())

    fun isoYaz(t: OffsetDateTime): String = t.truncatedTo(ChronoUnit.SECONDS).format(ISO)

    /** Saat dilimli ISO-8601; dilimsizse PC'nin dilimi (+03:00) varsayılır. Bozuksa Json.Hata. */
    fun isoOku(s: String): OffsetDateTime = try {
        OffsetDateTime.parse(s)
    } catch (e: Exception) {
        try {
            LocalDateTime.parse(s).atOffset(PC_SAAT_DILIMI)
        } catch (e2: Exception) {
            throw Json.Hata("zaman biçimi")
        }
    }

    // ------------------------------------------------------------ JSON -> model
    private val RENK_RE = Regex("#[0-9a-fA-F]{6}")

    /** Renk "#RRGGBB" değilse (PC'de boş olabilir) "" döner. */
    internal fun renk(v: Any?): String = (v as? String)?.takeIf { RENK_RE.matches(it) } ?: ""

    fun pcDurumuCoz(kok: Any?): PcDurumu {
        val m = kok.jNesne()
        val aktif = m["ders_aktif"]?.jNesne()?.let { a ->
            val basladi = a.metinYaDaNull("basladi")
            if (basladi == null) null else AktifDers(
                dersId = a.tamsayi("ders_id"),
                dersAdi = a.metinYaDaNull("ders_adi") ?: "",
                basladi = isoOku(basladi),
                durum = when (a.metin("durum")) {
                    "calisiyor" -> AktifDersDurumu.CALISIYOR
                    "duraklatildi" -> AktifDersDurumu.DURAKLATILDI
                    "mola" -> AktifDersDurumu.MOLA
                    else -> throw Json.Hata("ders durumu")
                },
            )
        }
        val b = m["bugun"]?.jNesne()
        val gunluk = b?.get("dersler")?.jDizi()?.map {
            val d = it.jNesne()
            DersGunluk(d.tamsayi("id"), d.metinYaDaNull("ad") ?: "", renk(d["renk"]), d.tamsayiYaDa("sn", 0),
                d.tamsayiYaDa("plan_sn", 0))
        } ?: emptyList()
        val plan = gunluk.associate { it.id to it.planSn }
        val dersler = m["dersler"]?.jDizi()?.map {
            val d = it.jNesne()
            val id = d.tamsayi("id")
            Ders(id, d.metinYaDaNull("ad") ?: "", renk(d["renk"]), plan[id] ?: 0)
        } ?: emptyList()
        val simdi = isoOku(m.metin("simdi"))
        return PcDurumu(
            pcAdi = m.metinYaDaNull("pc_adi") ?: "PC",
            simdi = simdi,
            dersAktif = aktif,
            bugun = BugunOzeti(b?.tamsayiYaDa("toplam_sn", 0) ?: 0, b?.tamsayiYaDa("hedef_sn", 0) ?: 0, gunluk),
            dersler = dersler,
            molaBakiyeSn = m.tamsayiYaDa("mola_bakiye_sn", 0),
            // Günlük kullanım ekleri: sıkı doğrulanır, geçersizse yalnız o alan yok sayılır (ag/DurumEkleri.kt).
            seri = DurumEkleri.seri(m["seri"]),
            mola = DurumEkleri.mola(m["mola"], simdi),
            koc = DurumEkleri.koc(m["koc"]),
            molaKurali = DurumEkleri.molaKurali(m["mola_kurali"]),
        )
    }

    fun engelBilgisiCoz(kok: Any?): EngelBilgisi {
        val m = kok.jNesne()
        val siteler = m["liste"]?.jDizi()?.map {
            val s = it.jNesne()
            EngelSitesi(s.metinYaDaNull("ad") ?: "", s["alanlar"]?.jDizi()?.mapNotNull { a -> a as? String } ?: emptyList(),
                s.metinYaDaNull("grup"))
        } ?: emptyList()
        val gruplar = m["gruplar"]?.jDizi()?.map {
            val g = it.jNesne()
            EngelGrubu(g.metin("kimlik"), g.metinYaDaNull("ad") ?: "")
        } ?: emptyList()
        val surum = when (val s = m["surum"]) {
            null -> ""
            is String -> s
            is Long -> s.toString()
            is Double -> if (s % 1.0 == 0.0) s.toLong().toString() else s.toString()
            else -> Json.yaz(s)
        }
        return EngelBilgisi(
            etkin = m["etkin"] as? Boolean ?: false,
            neden = when (m["neden"]) {
                "ders" -> EngelNedeni.DERS; "elle" -> EngelNedeni.ELLE; "takvim" -> EngelNedeni.TAKVIM; else -> null
            },
            bitis = m.metinYaDaNull("bitis")?.let { isoOku(it) },
            siteler = siteler,
            gruplar = gruplar,
            surum = surum,
            dersSonu = dersSonuOku(m["nedenler"]),      // A6: ag/DersSonu.kt
        )
    }

    fun gonderimSonucuCoz(kok: Any?): OturumGonderimSonucu {
        val m = kok.jNesne()
        val alinan = m["alinan"]?.jDizi()?.mapNotNull { it as? String } ?: emptyList()
        val red = m["reddedilen"]?.jDizi()?.map {
            val r = it.jNesne()
            OturumGonderimSonucu.Reddedilen(r.metinYaDaNull("uuid") ?: "", r.metinYaDaNull("neden") ?: "gecersiz")
        } ?: emptyList()
        return OturumGonderimSonucu(alinan, red)
    }

    internal fun tarih(v: Any?, ad: String): LocalDate =
        (v as? String)?.let { runCatching { LocalDate.parse(it) }.getOrNull() } ?: throw Json.Hata("$ad: tarih bekleniyor")

    internal fun negatifOlmayan(v: Any?, ad: String): Long {
        val n = mapOf("v" to v).tamsayi("v")
        if (n < 0) throw Json.Hata("$ad: negatif")
        return n
    }

    // ------------------------------------------------------------ model -> JSON
    fun oturumNesnesi(o: Oturum): Map<String, Any?> = linkedMapOf<String, Any?>(
        "uuid" to o.uuid.lowercase(java.util.Locale.ROOT),
        "ders_id" to o.dersId,
        "basladi" to isoYaz(o.basladi),
        "bitti" to isoYaz(o.bitti),
        "net_sn" to o.netSn,
        "araliklar" to o.araliklar.map { listOf(isoYaz(it.basladi), isoYaz(it.bitti)) },
    ).also {
        // Mola hakkından kullanılan süre; PC bakiyeden bir kez düşer. Yalnız > 0 iken (eski biçim aynen).
        if (o.molaSn > 0) it["mola_sn"] = o.molaSn
    }

    /** Telefondaki "Hedef (dk)" üst sınırı (PC `DIS_DERS_HEDEF_EN_COK`). */
    const val DERS_HEDEF_EN_COK_DK = 600

    /**
     * `POST /v2/dersler` gövdesi: `{"ad", "renk"}` (renk "#RRGGBB" değilse null: PC kendi paletinden verir). Dersin
     * "Hedef (dk)"si ve eklendiği gün [tarih] biliniyorsa `hedef_dk` + `tarih` de gider: PC o gün kendi bugünüyse dersin
     * bugünkü hedefini en az bu kadar yapar (yalnız artırır).
     */
    fun dersGovdesi(d: Ders, tarih: LocalDate? = null): ByteArray {
        val m = linkedMapOf<String, Any?>("ad" to d.ad, "renk" to d.renk.takeIf { RENK_RE.matches(it) })
        val dk = d.planSn / 60
        if (tarih != null && dk in 1L..DERS_HEDEF_EN_COK_DK.toLong()) {
            m["hedef_dk"] = dk
            m["tarih"] = tarih.toString()
        }
        return Json.yaz(m).toByteArray(Charsets.UTF_8)
    }

    /** `POST /v2/dersler` cevabı `{"tamam": true, "ders": {id, ad, renk}}`: PC'deki ders (kimlik pozitif). */
    fun dersCevabiCoz(kok: Any?): Ders {
        val m = kok.jNesne()
        if (!m.mantiksal("tamam")) throw Json.Hata("tamam: false")
        val d = m["ders"].jNesne()
        val id = d.tamsayi("id")
        if (id <= 0 || id >= Int.MAX_VALUE) throw Json.Hata("ders id")
        val ad = d.metin("ad").takeIf { it.isNotBlank() } ?: throw Json.Hata("ders adı")
        return Ders(id, ad, renk(d["renk"]))
    }

    fun oturumlarGovdesi(oturumlar: List<Oturum>): ByteArray =
        Json.yaz(mapOf("oturumlar" to oturumlar.map { oturumNesnesi(it) })).toByteArray(Charsets.UTF_8)

    fun elleEngelGovdesi(istek: ElleEngelIstegi): ByteArray = Json.yaz(
        when (istek) {
            is ElleEngelIstegi.Baslat -> linkedMapOf("islem" to "baslat", "sure_dk" to istek.sureDk)
            ElleEngelIstegi.Durdur -> linkedMapOf("islem" to "durdur")
        },
    ).toByteArray(Charsets.UTF_8)

    /**
     * Kalıcı red mi? Kalıcıysa oturum kuyruktan çıkar. Yalnız oturumun KENDİSİNDEN kaynaklanan ve yeniden göndermekle
     * değişmeyecek nedenler kalıcıdır ([KALICI_REDLER]). `izin_yok` (PC'de eklenti izni sonradan verilebilir),
     * `gelecek` (saat farkı; zamanla geçerli olur), `ic_hata` (PC'de beklenmeyen hata, ör. veritabanı kilitli; 20 Aralık)
     * ve bilinmeyen her yeni neden GEÇİCİDİR: kuyrukta kalır, sonraki eşitlemede yeniden gider (uuid idempotent).
     * Kalıcı red oturumu SİLMEZ; [pcdeVar] değilse telefonda "reddedildi" olarak kalır.
     */
    fun kaliciRed(neden: String): Boolean = neden in KALICI_REDLER

    /** PC'nin (servis.RED_NEDENLERI) kalıcı red nedenleri. */
    val KALICI_REDLER: Set<String> = setOf("gecersiz", "ders", "ders_yok", "zaman", "sure", "eski", "tekrar")

    /** `tekrar`: PC'de aynı ders + başlangıç + bitişte kayıt zaten var; çalışma PC'dedir ("gönderildi" sayılır). */
    fun pcdeVar(neden: String): Boolean = neden == "tekrar"

    // ------------------------------------------------------------ dürtü özeti (Aşama 3 fikir 4, /v2/durtuler)
    /** PC'nin kabul ettiği en çok gün ve saat başı en çok sayı (docs/ASAMA3_SOZLESME.md). */
    const val DURTU_EN_COK_GUN = 8
    const val DURTU_SAAT_EN_COK = 500

    /**
     * `POST /v2/durtuler` gövdesi: `{"gunler":[{"tarih","saatler":[24],"derse_donen"}]}`. Tarihe göre sıralı, her tarih
     * bir kez, en çok son [DURTU_EN_COK_GUN] gün; saatler tam 24 eleman ve 0..[DURTU_SAAT_EN_COK]'e kırpılır,
     * `derse_donen` 0..(kırpılmış toplam). Uygulama adı, an, içerik GİTMEZ.
     */
    fun durtulerGovdesi(gunler: List<DurtuGunOzeti>): ByteArray = Json.yaz(
        linkedMapOf(
            "gunler" to gunler.sortedBy { it.tarih }.distinctBy { it.tarih }.takeLast(DURTU_EN_COK_GUN).map { g ->
                val saatler = List(24) { h -> g.saatler.getOrElse(h) { 0 }.coerceIn(0, DURTU_SAAT_EN_COK).toLong() }
                linkedMapOf(
                    "tarih" to g.tarih.toString(),
                    "saatler" to saatler,
                    "derse_donen" to g.derseDonen.toLong().coerceIn(0L, saatler.sum()),
                )
            },
        ),
    ).toByteArray(Charsets.UTF_8)

    // ------------------------------------------------------------ engel kırılmaları (/v2/engel-olaylari)
    private val OLAY_KIMLIK_RE = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

    /** PC kimliği yalnız küçük harfli UUID olarak kabul eder; başka biçimdeki (bozuk) kayıt gönderilmez. */
    fun engelOlayiGonderilebilir(o: EngelOlayi): Boolean = OLAY_KIMLIK_RE.matches(o.kimlik)

    private fun nedenKodu(n: EngelNedeni): String = when (n) {
        EngelNedeni.DERS -> "ders"
        EngelNedeni.TAKVIM -> "takvim"
        EngelNedeni.ELLE -> "elle"
    }

    /**
     * `POST /v2/engel-olaylari` gövdesi `{olaylar: [{kimlik, tur, an, neden}]}` (en çok [ENGEL_OLAY_EN_COK], verilen
     * sırayla). [an] telefonun güvenli saatidir; ölçülmüş saat farkı ([farkSn], telefon - PC) varsa PC saatine çevrilir
     * (PC kartında saat doğru görünsün; bkz. [pcZamanina]).
     */
    fun engelOlaylariGovdesi(olaylar: List<EngelOlayi>, farkSn: Long?): ByteArray = Json.yaz(
        linkedMapOf(
            "olaylar" to olaylar.take(ENGEL_OLAY_EN_COK).map { o ->
                val an = o.an.plusSeconds(pcZamanina(0L, farkSn))
                linkedMapOf("kimlik" to o.kimlik, "tur" to o.tur.kod, "an" to isoYaz(an), "neden" to o.neden?.let { nedenKodu(it) })
            },
        ),
    ).toByteArray(Charsets.UTF_8)

    /**
     * `POST /v2/engel-olaylari` cevabı `{"tamam": true, "alinan": [kimlik, ...]}`: PC'nin aldığı (yeni ya da daha önce
     * alınmış) kimlikler. Yalnız [gonderilen] içindekiler döner (PC'nin bilmediğimiz bir kimliği defterden düşüremez);
     * başka biçim hata.
     */
    fun engelOlaylariCevabiCoz(kok: Any?, gonderilen: Set<String>): List<String> {
        val m = kok.jNesne()
        if (!m.mantiksal("tamam")) throw Json.Hata("tamam: false")
        val alinan = m["alinan"].jDizi().map { it as? String ?: throw Json.Hata("alinan: metin bekleniyor") }
        return alinan.filter { it in gonderilen }.distinct()
    }

    /** `POST /v2/durtuler` cevabı `{"tamam": true, "gun": n}`: PC'nin yazdığı gün sayısı (0..8); başka biçim hata. */
    fun durtulerCevabiCoz(kok: Any?): Int {
        val m = kok.jNesne()
        if (!m.mantiksal("tamam")) throw Json.Hata("tamam: false")
        val n = m["gun"] as? Long ?: throw Json.Hata("gun: tamsayı bekleniyor")
        if (n !in 0L..DURTU_EN_COK_GUN.toLong()) throw Json.Hata("gun: aralık dışı")
        return n.toInt()
    }
}
