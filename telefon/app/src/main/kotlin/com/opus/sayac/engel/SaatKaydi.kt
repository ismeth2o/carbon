package com.opus.sayac.engel

import android.content.SharedPreferences
import com.opus.sayac.veri.OncekiAcilis

/*
 * Engel ve ders sayacının kalıcı saat kaydı: TEK yer (bulgu 8, 20 Aralık). Önceden EngelMerkezi tercih dosyasını
 * (`opus_engel_saat`) iki harfli anahtarlarla doğrudan okuyup yazıyordu; açılıştaki kurallar ve kayıt biçimi dağınıktı.
 * Bu sınıf saf Kotlin'dir (Android'siz birim testli); Android'de [TercihSaatSaklama] ile SharedPreferences'a yazar.
 * Anahtar adları ESKİ sürümlerle aynıdır (kurulu telefonda kayıt aynen okunur; göç gerekmez). Değiştirme.
 *
 * Saat kavramları (hepsi epoch ms; "geçen" = açılıştan geçen süre, SystemClock.elapsedRealtime; "açılış" = BOOT_COUNT):
 *
 * | Kavram            | Anahtarlar                    | Ne işe yarar                                                    |
 * |-------------------|-------------------------------|-----------------------------------------------------------------|
 * | karar tabanı      | duvar, gecen, acilis          | Engel kararlarının "şimdi"si ([GuvenliSaat]); PC saatine çekilir |
 * | kendi taban       | k_duvar, k_gecen, k_acilis    | Telefonun kendi saati (PC'ye çekilmez; saatli engel ikinci saati)|
 * | görülen en geç an | e_duvar, e_gecen, e_acilis    | Hiç geri gitmeyen an ([GorulenEnGec]; acil günü sonu)           |
 * | ilk PC tabanı     | p_duvar, p_gecen, p_acilis    | Bu açılışın ilk PC saati ([GuvenliSaat.pcSaatiKabul])           |
 * | takvim kalanı     | t_kalan, t_gecen, t_acilis    | Süren saatli engel penceresinin kalan süresi ([KalanSure])      |
 * | ders kalanı       | d_kalan, d_gecen, d_acilis    | PC ders engelinin bağlantı koruması ([BaglantiKorumasi])        |
 * | son an            | son_an                        | Kendi saatte son görülen an (yeni açılışta kendi taban alt sınırı)|
 * | sayaç son anı     | c_son_an                      | Sayaç çerçevesinde son görülen an (nabız; [SayacCapasi])        |
 * | kapanış anı       | c_kapanis                     | ACTION_SHUTDOWN görüldü (süreç kapanışta canlıydı)              |
 * | önceki açılış     | o_son_an, o_kapanis           | Yeni açılışta devralınan sayaç son anı + kapanış görüldü mü     |
 *
 * Ders sayacının kendi çapası (MonotonSaat, `sayac_capasi`) ve Android kapanış geçmişi (`opus_kapanis`) ayrı
 * dosyalardadır: ilki ui/SayacSaati, ikincisi veri/AndroidKapanisGecmisi.
 */

/** Uzun / tam sayı anahtar-değer saklama (Android'de SharedPreferences, testte bellek). */
interface SaatSaklama {
    fun uzun(anahtar: String): Long?
    fun tam(anahtar: String): Int?
    /** Toplu yazım: değer Long, Int ya da null (siler). [hemen]: diske eşzamanlı yaz (kapanışta). */
    fun yaz(degisimler: Map<String, Number?>, hemen: Boolean = false)
}

class BellekSaatSaklama(baslangic: Map<String, Number> = emptyMap()) : SaatSaklama {
    val icerik = HashMap(baslangic)
    override fun uzun(anahtar: String): Long? = synchronized(icerik) { icerik[anahtar]?.toLong() }
    override fun tam(anahtar: String): Int? = synchronized(icerik) { icerik[anahtar]?.toInt() }
    override fun yaz(degisimler: Map<String, Number?>, hemen: Boolean) = synchronized(icerik) {
        degisimler.forEach { (k, v) -> if (v == null) icerik.remove(k) else icerik[k] = v }
    }
}

/**
 * SharedPreferences gövdesi. Değer öteki tamsayı türünde yazılmışsa o da okunur (getLong int kayıtta, getInt long
 * kayıtta ClassCastException atar); okunamayan değer yok sayılır.
 */
class TercihSaatSaklama(private val t: SharedPreferences) : SaatSaklama {
    override fun uzun(anahtar: String): Long? {
        if (!runCatching { t.contains(anahtar) }.getOrDefault(false)) return null
        return runCatching { t.getLong(anahtar, 0) }.recoverCatching { t.getInt(anahtar, 0).toLong() }.getOrNull()
    }
    override fun tam(anahtar: String): Int? {
        if (!runCatching { t.contains(anahtar) }.getOrDefault(false)) return null
        return runCatching { t.getInt(anahtar, 0) }.recoverCatching { t.getLong(anahtar, 0).toInt() }.getOrNull()
    }
    override fun yaz(degisimler: Map<String, Number?>, hemen: Boolean) {
        val ed = t.edit()
        degisimler.forEach { (k, v) ->
            when (v) {
                null -> ed.remove(k)
                is Int -> ed.putInt(k, v)
                else -> ed.putLong(k, v.toLong())
            }
        }
        if (hemen) ed.commit() else ed.apply()
    }
}

/** Açılışta kurulan saatler ([SaatKaydi.acilistaKur]); EngelMerkezi bunları bellekte tutar. */
data class AcilisSaatleri(
    val taban: SaatTabani,
    val kendi: SaatTabani,
    val enGec: SaatTabani,
    val pcIlk: SaatTabani?,
    val takvimKalan: KalanSure?,
    val dersKalan: KalanSure?,
)

class SaatKaydi(private val s: SaatSaklama) {

    private fun uclu(d: String, g: String, a: String): SaatTabani? {
        val duvar = s.uzun(d) ?: return null
        return SaatTabani(duvar, s.uzun(g) ?: 0L, s.tam(a) ?: -2)
    }

    private fun kalan(k: String, g: String, a: String): KalanSure? {
        val kalan = s.uzun(k) ?: return null
        return KalanSure(kalan, s.uzun(g) ?: 0L, s.tam(a) ?: -2)
    }

    private fun ucluYaz(t: SaatTabani?, d: String, g: String, a: String): Map<String, Number?> =
        mapOf(d to t?.duvarMs, g to t?.gecenMs, a to t?.acilis)

    private fun kalanYaz(k: KalanSure?, kk: String, g: String, a: String): Map<String, Number?> =
        mapOf(kk to k?.kalanMs, g to k?.gecenMs, a to k?.acilis)

    fun taban(): SaatTabani? = uclu(TABAN_DUVAR, TABAN_GECEN, TABAN_ACILIS)
    fun tabanYaz(t: SaatTabani) = s.yaz(ucluYaz(t, TABAN_DUVAR, TABAN_GECEN, TABAN_ACILIS))
    fun kendi(): SaatTabani? = uclu(KENDI_DUVAR, KENDI_GECEN, KENDI_ACILIS)
    fun kendiYaz(t: SaatTabani) = s.yaz(ucluYaz(t, KENDI_DUVAR, KENDI_GECEN, KENDI_ACILIS))
    fun enGec(): SaatTabani? = uclu(ENGEC_DUVAR, ENGEC_GECEN, ENGEC_ACILIS)
    fun pcIlk(): SaatTabani? = uclu(PC_DUVAR, PC_GECEN, PC_ACILIS)
    fun pcIlkYaz(t: SaatTabani) = s.yaz(ucluYaz(t, PC_DUVAR, PC_GECEN, PC_ACILIS))
    fun takvimKalan(): KalanSure? = kalan(TAKVIM_KALAN, TAKVIM_GECEN, TAKVIM_ACILIS)
    fun dersKalan(): KalanSure? = kalan(DERS_KALAN, DERS_GECEN, DERS_ACILIS)
    fun dersKalanYaz(k: KalanSure?) = s.yaz(kalanYaz(k, DERS_KALAN, DERS_GECEN, DERS_ACILIS))
    fun sonAnMs(): Long? = s.uzun(SON_AN)
    fun capaSonAnMs(): Long? = s.uzun(CAPA_SON_AN)

    /**
     * Açılışta (süreç başında) bir kez: kayıtlı tabanlar bu açılışta geçerliyse aynen, değilse yeniden kurulur
     * ([GuvenliSaat.tabanSec]; kendi taban en az son görülen andan). Açılış değiştiyse (telefon yeniden başlatıldı)
     * önceki açılışın sayaç son anı ve "kapanış görüldü" bilgisi [OncekiAcilis] olarak bir kez devralınır (işlenmemiş
     * daha eski bir değer varsa o kalır: en erken kapanış). Karar ve kendi taban kalıcı yazılır.
     */
    fun acilistaKur(acilis: Int, gecenMs: Long, duvarMs: Long): AcilisSaatleri {
        val kayitli = taban()
        val yeni = GuvenliSaat.tabanSec(kayitli, acilis, gecenMs, duvarMs)
        if (kayitli != null && !GuvenliSaat.ayniAcilis(kayitli, acilis, gecenMs)) {
            val sonAn = capaSonAnMs()
            val degisim = HashMap<String, Number?>()
            if (sonAn != null && s.uzun(ONCEKI_SON_AN) == null) {
                val kapanis = s.uzun(KAPANIS_AN)
                degisim[ONCEKI_SON_AN] = sonAn
                degisim[ONCEKI_KAPANIS] = if (kapanis != null && kapanis >= sonAn) 1 else 0
            }
            degisim[KAPANIS_AN] = null                     // kapanış işareti yalnız bir açılış için geçerli
            s.yaz(degisim)
        }
        tabanYaz(yeni)
        val kendi = GuvenliSaat.tabanSec(kendi(), acilis, gecenMs, duvarMs, sonAnMs())
        kendiYaz(kendi)
        val enGec = GorulenEnGec.acilista(enGec(), acilis, gecenMs, kendi.simdiMs(gecenMs))
        return AcilisSaatleri(yeni, kendi, enGec, pcIlk(), takvimKalan(), dersKalan())
    }

    /** Devralınmış önceki açılış anı (yoksa null). Silinmez: yalnız [oncekiAcilisIslendi] siler (bulgu 13). */
    fun oncekiAcilis(): OncekiAcilis? {
        val an = s.uzun(ONCEKI_SON_AN) ?: return null
        return OncekiAcilis(an, s.tam(ONCEKI_KAPANIS) == 1)
    }

    /** Ders sayacı önceki açılışın anını uyguladı (ya da uygulanacak süren ders yoktu): kayıt silinir. */
    fun oncekiAcilisIslendi() = s.yaz(mapOf(ONCEKI_SON_AN to null, ONCEKI_KAPANIS to null), hemen = true)

    /**
     * Düzenli koruma kaydı (nabız, hâl değişimi, kapanış): süren saatli engelin kalanı, son görülen anlar, görülen en
     * geç an ve ders kalanı tek yazımda. [kapanis]: telefon kapanıyor (ACTION_SHUTDOWN): sayaç son anı "kapanış
     * görüldü" olarak da işaretlenir ve [hemen] yazılır.
     */
    fun korumaYaz(
        takvimKalan: KalanSure?, sonAnMs: Long?, capaSonAnMs: Long?, enGec: SaatTabani?, dersKalan: KalanSure?,
        kapanis: Boolean = false, hemen: Boolean = false,
    ) {
        val d = HashMap<String, Number?>()
        d += kalanYaz(takvimKalan, TAKVIM_KALAN, TAKVIM_GECEN, TAKVIM_ACILIS)
        sonAnMs?.let { d[SON_AN] = it }
        capaSonAnMs?.let { d[CAPA_SON_AN] = it; if (kapanis) d[KAPANIS_AN] = it }
        enGec?.let { d += ucluYaz(it, ENGEC_DUVAR, ENGEC_GECEN, ENGEC_ACILIS) }
        d += kalanYaz(dersKalan, DERS_KALAN, DERS_GECEN, DERS_ACILIS)
        s.yaz(d, hemen)
    }

    companion object {
        const val DOSYA = "opus_engel_saat"
        const val TABAN_DUVAR = "duvar"
        const val TABAN_GECEN = "gecen"
        const val TABAN_ACILIS = "acilis"
        const val KENDI_DUVAR = "k_duvar"
        const val KENDI_GECEN = "k_gecen"
        const val KENDI_ACILIS = "k_acilis"
        const val ENGEC_DUVAR = "e_duvar"
        const val ENGEC_GECEN = "e_gecen"
        const val ENGEC_ACILIS = "e_acilis"
        const val PC_DUVAR = "p_duvar"
        const val PC_GECEN = "p_gecen"
        const val PC_ACILIS = "p_acilis"
        const val TAKVIM_KALAN = "t_kalan"
        const val TAKVIM_GECEN = "t_gecen"
        const val TAKVIM_ACILIS = "t_acilis"
        const val DERS_KALAN = "d_kalan"
        const val DERS_GECEN = "d_gecen"
        const val DERS_ACILIS = "d_acilis"
        const val SON_AN = "son_an"
        const val CAPA_SON_AN = "c_son_an"
        const val KAPANIS_AN = "c_kapanis"
        const val ONCEKI_SON_AN = "o_son_an"
        const val ONCEKI_KAPANIS = "o_kapanis"
    }
}
