package com.opus.sayac.ui.pencere

import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.GunOzeti
import com.opus.sayac.ui.ana.toplamGunu
import com.opus.sayac.veri.VARSAYILAN_GUN_BASLANGICI
import com.opus.sayac.veri.KocCumlesi
import com.opus.sayac.veri.KocDurum
import com.opus.sayac.veri.PcDurumu
import java.time.LocalDate

/*
 * Widget ekleri (sözleşme "3"; S1-02): günlük hedef çubuğu, seri ve tek satır koç cümlesi. Saf Kotlin (birim testli);
 * çizen PencereCizici. Yalnız OLAYDA hesaplanır (eşitleme sonucu, ders başla/bitir); periyodik güncelleme YOK.
 * Engel kaldıran, acil hak ya da Durdur düğmesi EKLENMEZ: yalnız metin ve çubuk.
 */

data class PencereEki(
    /** 0..100; null: hedef bilinmiyor (çubuk gizli). */
    val hedefYuzde: Int?,
    val hedefMetni: String?,
    /** "Seri 5 gün"; null: PC `seri` yok. */
    val seriMetni: String?,
    /** null: koç satırı gizli (ders sürüyor ya da durum bilinmiyor). */
    val kocSatiri: String?,
)

/**
 * [oz] günün özeti (gunOzeti), [pc] önbellekteki PC durumu, [evre] telefon sayacı. Koç cümlesi yalnız ders yokken.
 * K-TEL-4: özet varsa (PC toplamı + PC'ye henüz ulaşmamış telefon oturumları) koç satırı HER ZAMAN ondan, çubukla
 * aynı sayıdan; hedef bilinmiyorsa (0) satır gizli. PC'nin `koc`u (bugüne aitse) yalnız özet yokken yedek.
 * [gunlukSira] o durumun bugünkü sırası (artırmaz).
 *
 * B11 (tur 2): [bugun] MANTIKSAL gündür (gün [gunBaslangicSaati]'nde döner; toplamla aynı kaynak). PC özetinin günü
 * de aynı kuralla bulunur: eskiden takvim günüyle kıyaslanıyordu, 00:00-04:00 arası seri/koç yeni takvim gününe,
 * toplam önceki güne bakıyordu.
 */
fun pencereEki(oz: GunOzeti?, pc: PcDurumu?, evre: Evre, bugun: LocalDate,
               gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI, gunlukSira: (KocDurum) -> Int): PencereEki {
    val pcBugun = pc?.takeIf { toplamGunu(it.simdi, gunBaslangicSaati) == bugun }
    val hedef = oz?.hedefSn?.takeIf { it > 0 }
    val yuzde = hedef?.let { (oz.toplamSn * 100 / it).coerceIn(0L, 100L).toInt() }
    val hedefMetni = hedef?.let { "${oz.toplamSn / 60}/${it / 60} dk" }
    val seri = pcBugun?.seri?.let { "Seri ${it.gun} gün" }
    val koc = if (evre != Evre.DURUYOR) null else {
        val (durum, dk) = if (oz != null) KocCumlesi.gunDurumu(oz.toplamSn, oz.hedefSn) ?: (null to 0L)
        else pcBugun?.koc?.let { it.durum to it.eksikDk.toLong() } ?: (null to 0L)
        durum?.let { KocCumlesi.cumle(it, dk, null, bugun, gunlukSira(it)) }
    }
    return PencereEki(yuzde, hedefMetni, seri, koc)
}
