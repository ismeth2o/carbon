package com.opus.sayac.ui.esle

import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.PcAdresi

/*
 * Eşleştirme ekranının durum makinesi (docs/sozlesme-esitleme.md §3-4). Saf Kotlin.
 *
 * Akış: kod gir -> PC ara (UDP keşif) -> [bulunamazsa adres gir | birden çoksa seç] -> gönder ->
 * doğrulama kodu (SAS) telefonda -> kullanıcı onu PC'ye yazıp Onayla'ya basar (PC kodu göstermez; yanlışı iptal
 * eder) -> eşleşti. Ağ katmanı (EsitlemeIstemcisi.eslestir) PC onayını kendisi yoklar ve onay gelince anahtarı
 * HEMEN yazar (bulgu 2, 20 Aralık: PC de tam o anda kesinleştirir; iki taraf hiç farklı anahtarla kalmaz), ekran
 * Tamam'a geçer. Telefondaki "Tamam" (yanit(true)) yalnız "bilgisayarda yazdım" der, bekleme metnine geçer. "Vazgeç"
 * (yanit(false)) PC onayından önce akışı keser; PC onaylamışsa bile yeni anahtar kullanılmadığından PC önceki
 * eşleşmeye döner.
 */

const val VARSAYILAN_PORT = 47815

/** PC kodunun alfabesi (I, O, 0, 1 yok). */
private const val KOD_ALFABESI = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
const val KOD_UZUNLUGU = 20

/** Tire/boşluk atılır, BÜYÜK harfe çevrilir; geçerli 20 karakter değilse null. */
fun kodNormal(girdi: String): String? {
    val k = girdi.filterNot { it == '-' || it.isWhitespace() }.uppercase()
    return k.takeIf { it.length == KOD_UZUNLUGU && it.all { c -> c in KOD_ALFABESI } }
}

/** "192.168.1.5" ya da "192.168.1.5:47816". Geçersizse null. */
fun adresCoz(girdi: String): PcAdresi? {
    val t = girdi.trim()
    val parcalar = t.split(':')
    if (parcalar.size > 2) return null
    val ip = parcalar[0]
    val okteler = ip.split('.')
    if (okteler.size != 4 || okteler.any { o -> o.isEmpty() || o.length > 3 || !o.all(Char::isDigit) || o.toInt() > 255 }) return null
    val port = if (parcalar.size == 2) parcalar[1].toIntOrNull()?.takeIf { it in 1..65535 } ?: return null else VARSAYILAN_PORT
    return PcAdresi(ip, port)
}

sealed interface EsleEvre {
    data object KodGir : EsleEvre
    data object Araniyor : EsleEvre
    /** Keşif PC bulamadı: adres elle girilir. */
    data object AdresGir : EsleEvre
    data class AdresSec(val adresler: List<PcAdresi>) : EsleEvre
    data object Gonderiliyor : EsleEvre
    /**
     * Doğrulama kodu gösteriliyor. [telefonOnayi] kullanıcı "Tamam" (kodu bilgisayara yazdım) dedi mi. [pcAdi]
     * artık kullanılmaz (PC onayı doğrudan [Tamam]'a geçer); eski çağıranlar için durur.
     */
    data class Karsilastir(val sas: String, val telefonOnayi: Boolean = false, val pcAdi: String? = null) : EsleEvre
    data class Tamam(val pcAdi: String) : EsleEvre
    data class Hata(val neden: EslestirmeHatasi) : EsleEvre
    /** Kullanıcı kodlar farklı dedi; eşleşme kesildi. */
    data object Vazgecildi : EsleEvre
}

/** Ağ adımını işler. Sonlanmış evrelerde (Tamam/Hata/Vazgeçildi) adım yok sayılır. */
fun EsleEvre.adim(a: EslestirmeAdimi): EsleEvre {
    if (this is EsleEvre.Tamam || this is EsleEvre.Hata || this is EsleEvre.Vazgecildi) return this
    return when (a) {
        EslestirmeAdimi.Gonderiliyor -> if (this is EsleEvre.Karsilastir) this else EsleEvre.Gonderiliyor
        is EslestirmeAdimi.DogrulamaKodu -> if (this is EsleEvre.Karsilastir) this else EsleEvre.Karsilastir(a.kod)
        EslestirmeAdimi.OnayBekleniyor -> this
        // PC onayladı ve anahtar yazıldı (bulgu 2): kullanıcının ayrıca "Tamam"ı beklenmez.
        is EslestirmeAdimi.Tamam -> when {
            this is EsleEvre.Karsilastir -> EsleEvre.Tamam(a.pcAdi)
            // Doğrulama kodu görülmeden eşleşme tamamlanmaz (ağ katmanı hatası): güvenli tarafta kal.
            else -> EsleEvre.Hata(EslestirmeHatasi.IMZA_GECERSIZ)
        }
        is EslestirmeAdimi.Basarisiz -> EsleEvre.Hata(a.neden)
    }
}

/** Doğrulama ekranındaki yanıt: Tamam ("bilgisayara yazdım") ya da Vazgeç. */
fun EsleEvre.yanit(ayni: Boolean): EsleEvre {
    if (this !is EsleEvre.Karsilastir) return this
    if (!ayni) return EsleEvre.Vazgecildi
    return pcAdi?.let { EsleEvre.Tamam(it) } ?: copy(telefonOnayi = true)
}

fun hataMetni(h: EslestirmeHatasi): String = when (h) {
    EslestirmeHatasi.KOD_GECERSIZ -> "Kod eşleşmedi. Bilgisayardaki kodu yeniden gir."
    EslestirmeHatasi.IPTAL -> "Eşleşme yarıda kaldı. Bilgisayarda yeni kod alıp yeniden dene."
    EslestirmeHatasi.ZATEN_ESLI -> "Bu telefon zaten eşli."
    EslestirmeHatasi.REDDEDILDI -> "Bilgisayarda onaylanmadı. İstersen yeniden dene."
    EslestirmeHatasi.ZAMAN_ASIMI -> "Süre doldu. Bilgisayarda yeni kod alıp yeniden dene."
    EslestirmeHatasi.ULASILAMIYOR -> "Bilgisayara ulaşılamadı. Aynı Wi-Fi'da olduğunu kontrol et."
    EslestirmeHatasi.IMZA_GECERSIZ -> "Bağlantı doğrulanamadı. Yeniden dene."
    EslestirmeHatasi.SAAT_FARKI ->
        "Kod doğru, ama telefonun saati bilgisayarınkinden farklı. İki cihazda da tarih ve saati otomatik ayara al, sonra yeniden dene."
    EslestirmeHatasi.SURUM_UYUMSUZ ->
        "Bilgisayardaki Carbon bu telefonla eşleşmek için eski. Önce bilgisayardaki uygulamayı güncelle, sonra yeniden dene."
}

/** PC'ye gönderilecek cihaz adı: yazdırılabilir, 1–40 karakter, başta/sonda boşluk yok. */
fun cihazAdi(uretici: String?, model: String?): String {
    val u = uretici?.trim().orEmpty()
    val m = model?.trim().orEmpty()
    val ham = if (u.isEmpty() || m.startsWith(u, ignoreCase = true)) m.ifEmpty { u } else "$u $m"
    val temiz = ham.filter { !it.isISOControl() && it.code in 0x20..0x7E }.trim().take(40).trim()
    return temiz.ifEmpty { "Android telefon" }
}
