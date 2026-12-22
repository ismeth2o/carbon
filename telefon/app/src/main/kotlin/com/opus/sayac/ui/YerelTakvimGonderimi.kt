package com.opus.sayac.ui

import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.YerelTakvimKurali

/**
 * Telefondan eklenen saatleri (5 dk değiştirme süresi bitmiş ya da "Şimdi gönder"le kilitlenmiş olanları) PC'ye EKLEME
 * olarak yollar (veri/YerelTakvim.kt). PC güncel takvimini verir, kuyruk ona eklenir, imzayla gönderilir; imza
 * değiştiyse bir kez yeniden denenir. PC kabul edip takvimi kapsayınca saat kuyruktan düşer (o ana dek telefonda
 * uygulanmaya devam eder). Hata dışarı çıkmaz: sonraki eşitlemede yeniden denenir.
 * @return true: gönderilecek bir şey kalmadı.
 */
suspend fun yerelKuyruguGonder(esitleme: EsitlemeIstemcisi, engel: EngelDenetleyici): Boolean {
    repeat(2) {
        val gid = YerelTakvimKurali.gonderilecekler(engel.yerelTakvim.value, engel.cihazAni())
        if (gid.isEmpty()) return true
        val idler = gid.mapTo(HashSet()) { it.id }
        val c = when (val r = esitleme.takvimAl()) {
            is AgSonucu.Basarili -> r.deger.also { engel.takvimUygula(it) }
            is AgSonucu.Hata -> return false
        }
        val yeni = YerelTakvimKurali.gonderimTakvimi(c, gid)
        if (yeni != null) {
            TakvimKurali.dogrula(yeni)?.let { m -> hataYaz(engel, idler, m); return false }
            val s = when (val r = esitleme.takvimDuzenle(yeni, c.imza)) {
                is AgSonucu.Basarili -> r.deger
                is AgSonucu.Hata -> return false
            }
            s.takvim?.let { engel.takvimUygula(it) }
            when (s.kod) {
                "hemen", "degisiklik_yok", "ertelendi" -> {}
                "degisti" -> return@repeat                       // imza eskidi: güncel takvimle yeniden
                else -> { hataYaz(engel, idler, s.mesaj ?: "Bilgisayar bu saati kabul etmedi."); return false }
            }
        }
        // PC artık kapsıyorsa düşer (karar saatine göre şimdiki ve istenen takvim)
        val an = engel.guvenliSimdi().toEpochSecond()
        engel.yerelTakvimDegistir { l, _ -> YerelTakvimKurali.pcKapsayanlariDus(l, engel.takvim.value, an, idler) }
        return YerelTakvimKurali.gonderilecekler(engel.yerelTakvim.value, engel.cihazAni()).none { it.id in idler }
    }
    return false
}

private fun hataYaz(engel: EngelDenetleyici, idler: Set<Long>, mesaj: String) {
    engel.yerelTakvimDegistir { l, _ -> l.map { if (it.id in idler) it.copy(hata = mesaj) else it } }
}
