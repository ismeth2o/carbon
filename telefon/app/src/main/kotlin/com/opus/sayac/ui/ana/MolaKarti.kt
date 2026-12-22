package com.opus.sayac.ui.ana

import com.opus.sayac.veri.MolaHakki
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.VARSAYILAN_MOLA_KURALI
import com.opus.sayac.veri.kural
import com.opus.sayac.veri.molaHakkiMetni
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/*
 * Ana sayfadaki küçük Mola kartı (20 Aralık): kalan mola hakkı + "Mola kullan". Saf Kotlin (birim testli); çizim
 * AnaSayfa'daki NotKarti ile. "Mola kullan" sayacın Mola tuşuyla aynıdır ([AnaModel.molaVer]): hak varsa sayaç haktan
 * geriye sayar, kullanılan kısım haktan düşer.
 */

/** "Şu kadar daha çalış" hedefi: bu kadar mola hakkı. */
const val MOLA_HEDEFI_SN = 300L
/** Hedefe bundan uzun çalışma kaldıysa (büyük borç) süre yazılmaz: moral bozucu ve tahmini belirsiz. */
private const val MOLA_HEDEFI_EN_COK_DK = 240L

/** [kalanSn] hakkın [MOLA_HEDEFI_SN]'ye ulaşması için gereken çalışma (dk, yukarı); hedefteyse ya da kural vermiyorsa null. */
fun molayaKalanDk(kalanSn: Long, kural: MolaKurali): Long? {
    val oran = if (kural.gecerli()) kural.molaDk * kural.carpan / kural.calismaDk else 0.0
    if (kalanSn >= MOLA_HEDEFI_SN || oran <= 0.0) return null
    return kotlin.math.ceil((MOLA_HEDEFI_SN - kalanSn) / oran / 60 - 1e-6).toLong().takeIf { it <= MOLA_HEDEFI_EN_COK_DK }
}

/** [dugme] null: kartta düğme yok (dokunmak bir şey yapmaz). */
data class MolaKartiMetni(val baslik: String, val metin: String, val dugme: String?)

private val SAAT = DateTimeFormatter.ofPattern("HH:mm")
private val GUN_SAAT = DateTimeFormatter.ofPattern("dd.MM HH:mm")

/**
 * [hak]: [AnaModel.molaHakki] (null: henüz hesaplanmadı). [kalanSn]: süren dersin kullandığı düşülmüş, kazandığı
 * eklenmiş kalan ([AnaModel.kalanMolaHakki]). [telefonSn]: telefonda çalışarak kazanılan, PC'ye henüz gitmemiş
 * tahmini mola ([AnaModel.telefonKazanci]; 20 Aralık).
 */
fun molaKarti(hak: MolaHakki?, kalanSn: Long?, s: Sayac, simdi: OffsetDateTime, telefonSn: Long = 0): MolaKartiMetni {
    if (hak == null || kalanSn == null) {
        return MolaKartiMetni("Mola hakkı", "PC ile bir kez eşitleyince burada görünür.", null)
    }
    val baslik = "Mola hakkın · ${molaHakkiMetni(kalanSn)}"
    val nereden = when {
        // PC'den hiç gelmedi: yalnız telefonun tahmini (PC'deki birikmiş hak eşitleyince eklenir).
        hak.pcBilinmiyor -> "Telefondan tahmini; PC ile eşitleyince kesinleşir"
        telefonSn > 0 -> "telefondan +${molaHakkiMetni(telefonSn)} (tahmini)"
        else -> hak.alindi?.let { a ->
            val z = a.atZoneSameInstant(simdi.offset).toOffsetDateTime()
            "PC'den ${if (z.toLocalDate() == simdi.toLocalDate()) "bugün ${z.format(SAAT)}" else z.format(GUN_SAAT)}"
        }
    }
    val kullanilamaz = hak.pcBilinmiyor || kalanSn < EN_AZ_BAKIYE_MOLASI_SN
    if (s.evre != Evre.MOLA && kullanilamaz) {
        val kural = s.ders?.let { hak.bakiye?.kural(it.id) } ?: VARSAYILAN_MOLA_KURALI
        molayaKalanDk(kalanSn, kural)?.let { dk ->
            return MolaKartiMetni("$dk dk daha çalış, ${MOLA_HEDEFI_SN / 60} dk mola kazan",
                listOfNotNull("Şu an ${molaHakkiMetni(kalanSn)}", nereden?.replaceFirstChar { if (it == 'T') 't' else it }).joinToString(" · "), null)
        }
    }
    return when {
        s.evre == Evre.MOLA && s.bakiyeMolaSn != null ->
            MolaKartiMetni(baslik, "Moladasın; kullandığın kadar düşüyor.", null)
        s.evre == Evre.MOLA -> MolaKartiMetni(baslik, "Kısa moladasın; hakkından düşmüyor.", null)
        // PC'nin bakiyesi bilinmeden haktan mola verilmez (Mola tuşu kısa mola): yalnız bilgi.
        hak.pcBilinmiyor -> MolaKartiMetni(baslik, nereden.orEmpty(), null)
        kalanSn < EN_AZ_BAKIYE_MOLASI_SN ->
            MolaKartiMetni(baslik, listOfNotNull("Çalıştıkça birikir", nereden).joinToString(" · "), null)
        (s.evre == Evre.CALISIYOR || s.evre == Evre.DURAKLATILDI) && s.gecenSn(simdi) < 1 ->
            MolaKartiMetni(baslik, "Biraz çalışınca kullanabilirsin", null)
        s.evre == Evre.CALISIYOR || s.evre == Evre.DURAKLATILDI ->
            MolaKartiMetni(baslik, listOfNotNull("Sayaç haktan geriye sayar", nereden).joinToString(" · "), "Mola kullan")
        else -> MolaKartiMetni(baslik, listOfNotNull("Ders sürerken kullanabilirsin", nereden).joinToString(" · "), null)
    }
}
