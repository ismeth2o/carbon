package com.opus.sayac.ag

import com.opus.sayac.veri.KocDurum
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.PcKoc
import com.opus.sayac.veri.PcMola
import com.opus.sayac.veri.PcSeri
import java.time.Duration
import java.time.OffsetDateTime

/*
 * `GET /v2/durum`'a eklenen salt okunur alanlar (sözleşme "Günlük kullanım eklemeleri"): `seri`, `mola`, `koc`.
 * SIKI doğrulama: tip ve aralık tutmazsa alan YOK sayılır (null), durumun geri kalanı bozulmaz; alan hiç yoksa da
 * null (eski PC: telefon eski davranır). Hiçbiri engel, hedef, seviye, mola ya da acil hak üzerinde etki taşımaz.
 */
internal object DurumEkleri {
    const val EN_COK_SERI_GUN = 3650L
    const val EN_COK_MOLA_SN = 6L * 3600
    const val EN_COK_EKSIK_DK = 1440L
    /** `bitis` en çok bu kadar ileride olabilir (PC'nin `simdi`sine göre). */
    val EN_COK_ILERI: Duration = Duration.ofHours(6)
    /** Mola şimdiden sonra başlamış olamaz: bitis ≤ simdi + sure_sn + bu pay. */
    private const val BASLANGIC_PAYI_SN = 60L

    /** Yalnız gerçek JSON tamsayısı (kesirli/ metin / bool değil). */
    private fun tam(v: Any?): Long? = v as? Long

    @Suppress("UNCHECKED_CAST")
    private fun nesne(v: Any?): Map<String, Any?>? = v as? Map<String, Any?>

    fun seri(v: Any?): PcSeri? {
        val m = nesne(v) ?: return null
        val gun = tam(m["gun"])?.takeIf { it in 0..EN_COK_SERI_GUN } ?: return null
        val tuttu = m["bugun_tuttu"] as? Boolean ?: return null
        return PcSeri(gun.toInt(), tuttu)
    }

    /**
     * `null` ya da geçersiz: null. [simdi] aynı cevabın PC saati. Uç zamanlar (yıl ±999999999 gibi) hiçbir yerde taşma
     * istisnasına yol açmasın diye bitiş `simdi`nin ±6 saati dışındaysa yok sayılır; hesap istisnası da yalnız bu alanı
     * düşürür (durumun geri kalanı çözülür).
     */
    fun mola(v: Any?, simdi: OffsetDateTime): PcMola? = runCatching { molaKati(v, simdi) }.getOrNull()

    private fun molaKati(v: Any?, simdi: OffsetDateTime): PcMola? {
        val m = nesne(v) ?: return null
        val sure = tam(m["sure_sn"])?.takeIf { it in 1..EN_COK_MOLA_SN } ?: return null
        val metin = m["bitis"] as? String ?: return null
        if (metin.length > 40) return null
        // Saat dilimi ZORUNLU (dilimsiz zaman kabul edilmez).
        val bitis = runCatching { OffsetDateTime.parse(metin) }.getOrNull() ?: return null
        if (bitis.isAfter(simdi.plus(EN_COK_ILERI))) return null
        if (bitis.isBefore(simdi.minus(EN_COK_ILERI))) return null
        if (bitis.isAfter(simdi.plusSeconds(sure + BASLANGIC_PAYI_SN))) return null
        return PcMola(bitis, sure)
    }

    /**
     * `mola_kurali`: `{"<ders_id>": [calisma_dk, mola_dk, carpan]}`. Geçersiz öğe atlanır; nesne değilse
     * ya da en çok [EN_COK_KURAL] öğeyi aşarsa tamamı yok sayılır. Sınırlar [MolaKurali.gecerli]'de.
     */
    fun molaKurali(v: Any?): Map<Long, MolaKurali>? {
        val m = nesne(v) ?: return null
        if (m.size > EN_COK_KURAL) return null
        val sonuc = LinkedHashMap<Long, MolaKurali>()
        for ((k, d) in m) {
            val id = k.toLongOrNull()?.takeIf { it in 1 until (1L shl 31) } ?: continue
            val l = d as? List<*> ?: continue
            if (l.size != 3) continue
            val sayilar = l.map { (it as? Long)?.toDouble() ?: (it as? Double) }
            if (sayilar.any { it == null || !it.isFinite() }) continue
            val kural = MolaKurali(sayilar[0]!!, sayilar[1]!!, sayilar[2]!!)
            if (kural.gecerli()) sonuc[id] = kural
        }
        return sonuc
    }

    const val EN_COK_KURAL = 200

    fun koc(v: Any?): PcKoc? {
        val m = nesne(v) ?: return null
        // K-TEL-7: sözleşmedeki gün durumu kodları yalnız `geride` ve `hedef_tamam` (oturum sonu kodları kabul edilmez).
        val durum = (m["durum"] as? String)?.let { KocDurum.koddan(it) }
            ?.takeIf { it == KocDurum.HEDEF_TAMAM || it == KocDurum.GERIDE } ?: return null
        val eksik = tam(m["eksik_dk"])?.takeIf { it in 0..EN_COK_EKSIK_DK } ?: return null
        return PcKoc(durum, eksik.toInt())
    }
}
