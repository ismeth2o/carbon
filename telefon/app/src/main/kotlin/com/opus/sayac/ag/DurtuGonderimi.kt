package com.opus.sayac.ag

import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import java.security.MessageDigest

/*
 * Aşama 3 fikir 4 (haftalık ayna): `POST /v2/durtuler` gönderiminin saf yardımcıları. WifiEsitleme her eşitlemede son 7
 * günün dürtü özetini hazırlar; gövde (ve eşleşme anahtarı) değişmediyse yeniden göndermez. Özet yalnız bellekte tutulur
 * (süreç yeniden başlayınca bir kez yeniden gider; PC aynı tarihi üzerine yazdığından zararsız).
 */
internal object DurtuGonderimi {
    /** Gövdenin ve eşleşmenin özeti (başka PC ile eşleşince aynı gövde yeniden gider). Yalnız bellekte. */
    fun ozet(kok: ByteArray, govde: ByteArray): String {
        val md = MessageDigest.getInstance("SHA-256")
        md.update(kok)
        md.update(0.toByte())
        md.update(govde)
        return KriptoV2.hex(md.digest())
    }

    /**
     * Bu sonuçtan sonra aynı gövde yeniden gönderilmesin mi? Başarı ve kalıcı ret (eski PC 404 `bulunamadi`, okunamayan
     * cevap) evet: aynı gövde yine aynı cevabı alır; gün değişince ya da yeni dürtüde gövde değişir ve yeniden denenir.
     * Geçici hatalar (ulaşılamama, meşgul, imza, yetki) hayır: sonraki eşitlemede yeniden. PC'nin 400 `gecersiz`
     * cevabı da geçici sayılır: gövde kurgusu gereği geçerli olduğundan tek nedeni tarih penceresidir (gece yarısı
     * telefonla PC'nin günü birkaç dakika ayrışır); hatırlansaydı PC'nin günü yetişince aynı gövde ertesi güne dek gitmezdi.
     * Şifresiz 400/401/413 (mühür/saat) de geçicidir.
     */
    fun hatirlanir(sonuc: AgSonucu<Unit>): Boolean = when (sonuc) {
        is AgSonucu.Basarili -> true
        is AgSonucu.Hata -> sonuc.tur == AgHatasi.GECERSIZ && sonuc.ayrinti != WifiEsitleme.ESITLEME_KAPALI &&
            sonuc.ayrinti != PC_RET && sonuc.ayrinti?.startsWith(WifiEsitleme.SIFRESIZ) != true
    }

    /** PC'nin `{"hata": "gecersiz"}` (400) cevabının ayrıntısı. */
    private const val PC_RET = "gecersiz"
}
