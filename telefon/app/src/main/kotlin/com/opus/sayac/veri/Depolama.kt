package com.opus.sayac.veri

import android.content.Context
import android.util.AtomicFile
import java.io.File

/** Anahtar -> metin kalıcı saklama (Android'de SharedPreferences, testte bellek). */
interface AnahtarDeger {
    fun hepsi(): Map<String, String>
    /** [deger] null: anahtarı siler. Hemen döner (yazım arka planda olabilir). */
    fun yaz(anahtar: String, deger: String?)
    /**
     * Eşzamanlı, kalıcı yazım: döndüğünde değer diskte (Android'de `commit`). Sıra iddiası olan yazımlar içindir
     * ("önce şu diske, sonra bu"). Başarısızsa istisna atar. Ana iş parçacığında çağrılmaz. Bellek depoları zaten
     * eşzamanlı: varsayılan [yaz].
     */
    fun yazHemen(anahtar: String, deger: String?) = yaz(anahtar, deger)
}

class BellekDepolama(baslangic: Map<String, String> = emptyMap()) : AnahtarDeger {
    val icerik = LinkedHashMap(baslangic)
    override fun hepsi(): Map<String, String> = synchronized(icerik) { HashMap(icerik) }
    override fun yaz(anahtar: String, deger: String?) {
        synchronized(icerik) { if (deger == null) icerik.remove(anahtar) else icerik[anahtar] = deger }
    }
}

/**
 * SharedPreferences gövdesi. [hemen] true: yazım `commit` ile eşzamanlı (küçük, sık değişen ve kaybı pahalı kayıtlar:
 * süren oturum; MIUI süreci `apply`'dan hemen sonra öldürürse son değişiklik kaybolmasın). false: `apply`.
 */
class PaylasimliDepolama(baglam: Context, dosya: String, private val hemen: Boolean = false) : AnahtarDeger {
    private val sp = baglam.applicationContext.getSharedPreferences(dosya, Context.MODE_PRIVATE)
    override fun hepsi(): Map<String, String> = sp.all.mapNotNull { (k, v) -> (v as? String)?.let { k to it } }.toMap()
    override fun yaz(anahtar: String, deger: String?) {
        val ed = sp.edit().apply { if (deger == null) remove(anahtar) else putString(anahtar, deger) }
        if (hemen) ed.commit() else ed.apply()
    }
    override fun yazHemen(anahtar: String, deger: String?) {
        val ed = sp.edit().apply { if (deger == null) remove(anahtar) else putString(anahtar, deger) }
        if (!ed.commit()) throw java.io.IOException("$anahtar diske yazılamadı")
    }
}

/** Tek metin dosyası (PC geçmişi): Android'de uygulamaya özel dosya, testte bellek. */
interface MetinDosyasi {
    fun oku(): String?
    /** [metin] null: dosyayı siler. Çağıran IO iş parçacığındadır. */
    fun yaz(metin: String?)
}

class BellekMetinDosyasi(@Volatile var icerik: String? = null) : MetinDosyasi {
    override fun oku(): String? = icerik
    override fun yaz(metin: String?) { icerik = metin }
}

/** Anahtar-değer deposunda tek anahtar, metin dosyası gibi ([AnahtarDeger.yazHemen] ile eşzamanlı yazılır). Testler. */
class AnahtarMetni(private val d: AnahtarDeger, private val anahtar: String) : MetinDosyasi {
    override fun oku(): String? = d.hepsi()[anahtar]
    override fun yaz(metin: String?) = d.yazHemen(anahtar, metin)
}

/**
 * `filesDir` altında, yarım yazımı önleyen AtomicFile ile. [yaz] döndüğünde içerik diskte (AtomicFile `finishWrite`
 * dosyayı fsync eder, sonra yerine taşır): sıra iddiası olan yazımlarda güvenle kullanılır.
 *
 * [oku] "dosya yok" (null) ile "dosya var ama okunamadı" (istisna) durumlarını AYIRIR. Eskiden her hata null'a
 * çevriliyordu; geçici bir G/Ç hatasında oturum kuyruğu boş sanılıyor, sonraki yazım PC'ye gitmemiş oturumların
 * üzerine yazıyordu.
 */
class UygulamaDosyasi(private val dosya: File) : MetinDosyasi {
    private val a = AtomicFile(dosya)
    override fun oku(): String? = okuVeyaYok(dosya) { a.readFully() }
    override fun yaz(metin: String?) {
        if (metin == null) { a.delete(); return }
        val akis = a.startWrite()
        try {
            akis.write(metin.toByteArray(Charsets.UTF_8))
            a.finishWrite(akis)
        } catch (e: Exception) {
            a.failWrite(akis)
            throw e
        }
    }

    companion object {
        /**
         * [oku]'nun kararı (saf, birim testli): okuma `FileNotFoundException` verir ve [dosya] gerçekten yoksa null
         * (ilk açılış). Dosya varken gelen `FileNotFoundException` (ör. izin hatası) ve diğer bütün G/Ç hataları yukarı
         * çıkar. AtomicFile yarım kalmış bir yazımın `.new` dosyasını okumaz: yalnız asıl dosya esastır.
         */
        fun okuVeyaYok(dosya: File, oku: () -> ByteArray): String? = try {
            String(oku(), Charsets.UTF_8)
        } catch (e: java.io.FileNotFoundException) {
            if (dosya.exists()) throw e else null
        }
    }
}
