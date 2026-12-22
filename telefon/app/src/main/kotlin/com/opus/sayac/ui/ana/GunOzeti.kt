package com.opus.sayac.ui.ana

import com.opus.sayac.ag.SaatFarki
import com.opus.sayac.ui.dakikaPaylari
import com.opus.sayac.ui.kadarMetni
import com.opus.sayac.ui.saatMetni
import com.opus.sayac.ui.sureMetni
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.VARSAYILAN_GUN_BASLANGICI
import com.opus.sayac.veri.YerelProgram
import com.opus.sayac.veri.oturumGunu
import java.time.LocalDate
import java.time.OffsetDateTime

/*
 * Ana sayfa kartları için saf hesaplar (spec-T1 §5). Android'e bağımlı değil.
 *
 * Toplam kuralı: PC'nin bugünkü toplamı (önbellek) PC'ye ULAŞMIŞ telefon oturumlarını zaten içerir
 * (PC çakışmayı aralık bazında bir kez sayar). Bu yüzden toplam = PC toplamı + PC özetinde henüz olmayan telefon
 * oturumları ([pcOzetindeYok]) + süren oturum. "telefon" payı bugünkü tüm telefon çalışmasıdır; "PC" payı kalandır.
 *
 * Gün kuralı PC ile aynı (bulgu 9): "bugün" PC'nin mantıksal günüdür ([toplamGunu]; gün `gunBaslangicSaati`'nde,
 * varsayılan 04:00'te döner) ve oturum BAŞLADIĞI mantıksal güne sayılır ([oturumGunu]). Süren ders de başladığı güne
 * sayılır: 03:30'da başlayıp 04:00'ü geçen ders, PC'de olduğu gibi önceki günün toplamındadır.
 */

/** "Bugün" toplamlarının günü: [simdi]'nin PC mantıksal günü (core/gun.py; gün [gunBaslangicSaati]'nde döner). */
fun toplamGunu(simdi: OffsetDateTime, gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI): LocalDate =
    YerelProgram.mantiksalGun(simdi, gunBaslangicSaati)

/**
 * [simdi]'den SONRAKİ ilk gün başlangıcı ([gunBaslangicSaati]:00, [simdi]'nin ofsetiyle): mantıksal gün o anda döner
 * (widget ekleri o anda yeniden hesaplanır; B11).
 */
fun sonrakiGunBaslangici(simdi: OffsetDateTime, gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI): OffsetDateTime {
    val bas = toplamGunu(simdi, gunBaslangicSaati).plusDays(1).atTime(gunBaslangicSaati.coerceIn(0, 23), 0)
    return bas.atOffset(simdi.offset)
}

/** PC özeti [bugun] mantıksal gününe mi ait (gece 00:00-04:00 arası alınan özet önceki günündür). */
private fun pcGunu(pc: PcDurumu?, bugun: LocalDate, h: Int): PcDurumu? = pc?.takeIf { toplamGunu(it.simdi, h) == bugun }

/**
 * Telefon oturumu PC'nin önbellekteki özetinde henüz yok mu: gönderilmemiş ya da PC özeti alındıktan SONRA bitmiş
 * (gönderildi ama özet eski; bir sonraki eşitlemeye dek toplam düşmesin). [pc] null: PC özeti yok.
 *
 * Kıyas aynı saatle yapılır: oturumun bitişi (telefon saati) ile özetin telefonda alındığı an ([PcDurumu.alindi]).
 * Eşitleme oturumları durumdan ÖNCE gönderir; özetten önce biten oturum özete girmiştir. [PcDurumu.alindi] yoksa
 * (eski önbellek) PC saati [SAAT_FARKI_PAYI_SN] payla kullanılır: iki cihazın saat farkı çift sayım yapmasın.
 */
fun pcOzetindeYok(o: Oturum, gonderilmemisUuid: Set<String>, pc: PcDurumu?): Boolean {
    // PC'nin kalıcı reddettiği oturum PC'de hiç yok: telefon kendisi sayar (20 Aralık; sessizce kaybolmasın).
    if (o.uuid in gonderilmemisUuid || o.redNedeni != null) return true
    if (pc == null) return false
    val alindi = pc.alindi
    return if (alindi != null) o.bitti.isAfter(alindi) else o.bitti.isAfter(pc.simdi.plusSeconds(SAAT_FARKI_PAYI_SN))
}

/** PC özetinin telefondaki alınma anı bilinmezken telefon/PC saat farkı için pay (sn). */
const val SAAT_FARKI_PAYI_SN = 120L

data class GunOzeti(val toplamSn: Long, val pcSn: Long, val telefonSn: Long, val hedefSn: Long, val pcVar: Boolean)

/**
 * [bugun]: mantıksal gün ([toplamGunu]). [suremSn]: süren dersin net süresi; [surenBasladi] verilirse ders yalnız
 * [bugun]'de başladıysa sayılır (null: her zaman sayılır, eski çağıranlar).
 */
fun gunOzeti(
    bugun: LocalDate,
    pc: PcDurumu?,
    telefonOturumlari: List<Oturum>,
    gonderilmemisUuid: Set<String>,
    suremSn: Long,
    surenBasladi: OffsetDateTime? = null,
    gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI,
): GunOzeti {
    val h = gunBaslangicSaati
    val pcBugun = pcGunu(pc, bugun, h)
    val bugunku = telefonOturumlari.filter { oturumGunu(it, h) == bugun }
    val suren = if (surenBasladi == null || toplamGunu(surenBasladi, h) == bugun) suremSn else 0L
    val tel = bugunku.sumOf { it.netSn } + suren
    val gitmemis = bugunku.filter { pcOzetindeYok(it, gonderilmemisUuid, pcBugun) }.sumOf { it.netSn } + suren
    val toplam = if (pcBugun != null) pcBugun.bugun.toplamSn + gitmemis else tel
    return GunOzeti(
        toplamSn = toplam,
        pcSn = maxOf(0L, toplam - tel),
        telefonSn = tel,
        hedefSn = pcBugun?.bugun?.hedefSn ?: 0L,
        pcVar = pcBugun != null,
    )
}

/** Bir dersin bugünkü süresi (ders listesi ve teker bilgi satırı): aynı toplam kuralı, ders bazında. */
fun dersBugunSn(
    dersId: Long,
    bugun: LocalDate,
    pc: PcDurumu?,
    telefonOturumlari: List<Oturum>,
    gonderilmemisUuid: Set<String>,
    gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI,
): Long {
    val pcBugun = pcGunu(pc, bugun, gunBaslangicSaati)
    val tel = telefonOturumlari.filter { it.dersId == dersId && oturumGunu(it, gunBaslangicSaati) == bugun }
    return if (pcBugun != null) {
        (pcBugun.bugun.dersler.firstOrNull { it.id == dersId }?.sn ?: 0L) +
            tel.filter { pcOzetindeYok(it, gonderilmemisUuid, pcBugun) }.sumOf { it.netSn }
    } else tel.sumOf { it.netSn }
}

/**
 * Eşitleme satırı (spec-T1 §5.6). [kisa] true: dar ekranda yalnız "Bugün {toplam}".
 * Eşitleme yoksa ve hiç eşitlenmediyse yalnız toplam.
 */
fun esitlemeSatiri(
    oz: GunOzeti, baglanti: BaglantiDurumu, sonEsitleme: OffsetDateTime?, kisa: Boolean = false,
    /** [esitlemeUyarisi]: varsa satırın başında gösterilir (tek satır; sonu kırpılabilir). */
    uyari: String? = null,
): String {
    val bas = "Bugün ${sureMetni(oz.toplamSn)}"
    if (kisa) return bas
    if (uyari != null) return "$uyari · $bas"
    return when {
        baglanti is BaglantiDurumu.Bagli || baglanti is BaglantiDurumu.Esitleniyor ->
            if (oz.pcVar) {
                // Parçalar ekranda toplama eşit olsun: dakikalar birlikte yuvarlanır.
                val (pcDk, telDk) = dakikaPaylari(listOf(oz.pcSn, oz.telefonSn), oz.toplamSn)
                "$bas · PC ${sureMetni(pcDk * 60)} + telefon ${sureMetni(telDk * 60)}"
            } else bas
        sonEsitleme != null -> "$bas · son eşitleme ${saatMetni(sonEsitleme)}"
        else -> bas
    }
}

/** Reddedilen oturum bu kadar gün eşitleme satırında anılır (kayıt telefonda daha uzun kalır, toplamlarda sayılır). */
const val REDDEDILEN_UYARI_GUN = 7L

/**
 * Eşitleme satırının uyarısı (20 Aralık), yoksa null. Öncelik: saat farkı (eşitlemenin tamamı durur), sonra son
 * [REDDEDILEN_UYARI_GUN] günde biten ve bilgisayara aktarılamayan oturumlar (telefonda sayılmaya devam eder).
 * [saatFarkiSn]: EsitlemeIstemcisi.saatFarkiSn. [reddedilen]: YerelDepo.reddedilenOturumlar.
 */
fun esitlemeUyarisi(saatFarkiSn: Long?, reddedilen: List<Oturum>, simdi: OffsetDateTime): String? {
    if (saatFarkiSn != null) return SaatFarki.kisaMetin(saatFarkiSn)
    val sinir = simdi.minusDays(REDDEDILEN_UYARI_GUN)
    val n = reddedilen.count { it.redNedeni != null && it.bitti.isAfter(sinir) }
    return if (n > 0) "$n oturum bilgisayara aktarılamadı, telefonda sayılıyor" else null
}

/** "Site engeli" karosu: değer + alt satır. */
fun engelKarosu(d: EngelDurumu): Pair<String, String> = when (d) {
    is EngelDurumu.Hazir -> when {
        !d.acik -> "Kapalı" to if (d.baskaVpn) "Başka VPN açık" else "Dokunup açabilirsin"
        d.bitis != null -> "Açık" to kadarMetni(d.bitis)
        else -> "Açık" to com.opus.sayac.ui.engel.suresizMetni(d)
    }
    EngelDurumu.VpnIzniYok -> "Kapalı" to "VPN izni gerekli"
    EngelDurumu.OzelDnsAcik -> "Kapalı" to "Özel DNS açık"
    is EngelDurumu.BaskaVpnAcik -> (if (d.engelBekliyor) "Çalışmıyor" else "Kapalı") to "Başka VPN açık"
}
