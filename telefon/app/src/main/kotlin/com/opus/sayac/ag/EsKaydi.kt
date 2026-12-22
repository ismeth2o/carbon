package com.opus.sayac.ag

import com.opus.sayac.veri.PcAdresi

/**
 * Eşleşme kaydı: K_kok (48 bayt) + PC adresi + son bilinen PC adı / son eşitleme (epoch ms).
 * [adresBagli]: bu PC'nin cevap AAD'sine kendi "ip:port"unu bağladığı görüldü (docs/sozlesme-esitleme.md §6 "Adres
 * bağlama"). Bir kez true olunca adrese bağlı olmayan cevap kabul edilmez (aktarıcı ve sürüm düşürme kapanır).
 * [teyitGerek]: yeni eşleşmenin teyidi (yeni anahtarla yoklama dışı istek) PC'ye henüz ulaşmadı; ulaşana dek her
 * eşitlemede ilk iş olarak gönderilir (docs/sozlesme-esitleme.md §4; tur 3 B1).
 */
internal class EsKaydi(
    val kok: ByteArray, val adres: PcAdresi, val pcAdi: String?, val sonEsitlemeMs: Long?,
    val adresBagli: Boolean = false, val teyitGerek: Boolean = false,
) {
    /** Aynı anahtarla, verilen alanları değişmiş kopya (anahtar paylaşılır, kopyalanmaz). */
    fun ile(
        adres: PcAdresi = this.adres, pcAdi: String? = this.pcAdi, sonEsitlemeMs: Long? = this.sonEsitlemeMs,
        adresBagli: Boolean = this.adresBagli, teyitGerek: Boolean = this.teyitGerek,
    ): EsKaydi = EsKaydi(kok, adres, pcAdi, sonEsitlemeMs, adresBagli, teyitGerek)
}

/** Kartta / durumda gösterilen PC adı: bilinen ad, yoksa IP, kayıt yoksa "PC". */
internal fun esPcAdi(k: EsKaydi?): String = k?.pcAdi ?: k?.adres?.ip ?: "PC"

/** Eşleşme kaydının kalıcı deposu. Gerçeği [KeystoreKasasi]; testte bellekte tutan bir sahte verilir. */
internal interface AnahtarKasasi {
    /** Anahtarı ÇÖZMEDEN eşleşme özeti (açılışta rozet için; Keystore'a gitmez). Eşleşme yoksa null. */
    fun ozet(): EsKaydi?
    /** Kayıt | null (kayıt yok). Kayıt var ama çözülemiyorsa (Keystore geçici hatası) İSTİSNA: "kayıt yok" sayılmaz. */
    fun oku(): EsKaydi?
    fun yaz(kayit: EsKaydi)
    fun sil()
}
