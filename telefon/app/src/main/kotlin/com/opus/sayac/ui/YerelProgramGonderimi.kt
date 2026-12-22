package com.opus.sayac.ui

import com.opus.sayac.ag.Protokol
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.YerelProgram
import java.time.LocalDate

/**
 * Bağlantısızken telefonda yapılan program değişikliklerini (veri/YerelProgram.kt) sırayla PC'ye yollar; her biri
 * yapıldığı anla gider (PC: en yeni kazanır). Aynı haftanın sonraki değişikliği, PC'nin az önce kabul ettiği hâlin
 * imzasıyla gider (kendi önceki değişikliğine takılmasın); PC reddederse imza değişmez (bilgisayardaki daha yeni
 * değişiklik, sonraki telefon değişikliklerini de zamana göre süzer). PC'ye ulaşılamazsa ya da program düzenleme izni
 * kapalıysa sıra olduğu gibi kalır (sonraki eşitlemede yeniden denenir; PC aynı değişikliği iki kez uygulamaz).
 * Yeni imza sonraki öğelere yalnız PC "imza tuttu" dediyse onaylarıyla gider; "zaten"/"zaman" ile kabulde PC'de
 * telefonun görmediği bir değişiklik olabilir: onaylar düşürülür, bugünü düşürmek yeniden sorulur (tarama 2026-12-17).
 * @return true: sırada bir şey kalmadı.
 */
suspend fun yerelProgramiGonder(esitleme: EsitlemeIstemcisi, depo: YerelDepo): Boolean {
    val imzalar = HashMap<LocalDate, String>()
    repeat(YerelProgram.EN_FAZLA + 1) {
        val b = depo.programKuyrugu().bekleyen.firstOrNull() ?: return true
        val imza = imzalar[b.hafta] ?: b.istek.imza
        // Damga PC saatine çevrilir (bulgu 8): PC kendi kayıtlarının zamanıyla karşılaştırır.
        val zaman = Protokol.pcZamanina(b.sn, esitleme.olculenSaatFarkiSn)
        val s = when (val r = esitleme.programDuzenle(b.istek.gonderimIcin(imza, zaman))) {
            is AgSonucu.Basarili -> r.deger
            is AgSonucu.Hata -> return false
        }
        val not: String? = when {
            s.tamam -> { s.hafta?.let { imzalar[it.hafta] = it.imza }; null }
            s.kod == "izin_yok" -> return false                  // izin açılınca gider
            s.kod == "pc_yeni" -> YerelProgram.PC_YENI_NOTU
            s.onayGerekli -> YerelProgram.ONAY_NOTU
            else -> "Telefondaki bir program değişikliği bilgisayarda uygulanmadı: " +
                (s.mesaj ?: "bilgisayar kabul etmedi.")
        }
        // Kabul edildiyse aynı haftanın sonraki değişiklikleri PC'nin yeni imzasını KALICI olarak alır: bağlantı şimdi
        // kopsa da sonraki eşitlemede kendi önceki değişikliğine (PC'deki kayıt anı daha yeni) takılıp düşmesin.
        val yeniImza = if (s.tamam) imzalar[b.hafta] else null
        // "imza": PC'deki hâl telefonun gördüğüyle aynıydı. "zaten": aynı değişiklik zaten uygulanmış (çoğunlukla kayıp
        // cevaptan sonra yeniden gönderim), arada başka bir PC değişikliği yok. İkisinde onay taşınır.
        val onayKalsin = s.sira == "imza" || s.sira == "zaten"
        depo.programKuyruguDegistir { k ->
            val kalan = k.bekleyen.filterNot { it.id == b.id }.map { x ->
                if (yeniImza != null && x.hafta == b.hafta) {
                    val g = x.istek.gonderimIcin(yeniImza, x.istek.zaman)
                    x.copy(istek = if (onayKalsin) g else g.onaysiz())
                } else x
            }
            val y = k.copy(bekleyen = kalan)
            if (not != null) YerelProgram.notEkle(y, not) else y
        }
    }
    return depo.programKuyrugu().bekleyen.isEmpty()
}
