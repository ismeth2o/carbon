package com.opus.sayac.ui.ana

import com.opus.sayac.veri.MolaHakki
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.gunlukle
import com.opus.sayac.veri.kural
import com.opus.sayac.veri.molaHakkiHesapla
import com.opus.sayac.veri.tahminiKazanc
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.time.OffsetDateTime

/**
 * Mola kartının hesabı (sayaç, kalıcılık ve Geri al'dan ayrı tutulur). Yalnız okur: PC'nin son bildirdiği mola bakiyesi, mola hesabındaki oturumlar ve süren sayaç. [sayac] AnaModel'in sayacıdır.
 */
class MolaHakkiModeli(
    private val depo: YerelDepo,
    private val kapsam: CoroutineScope,
    private val saat: () -> OffsetDateTime,
    private val sayac: StateFlow<Sayac>,
) {
    /**
     * PC'nin son bildirdiği mola hakkından, PC'ye henüz gitmemiş derslerde kullanılan mola düşülmüş hâli (sn). Süren
     * dersin kullandığı buna dahil DEĞİL ([kalan] düşer). null: PC'den hiç mola bilgisi gelmedi. [tazele] günceller
     * (açılış, Durdur, her eşitleme [AnaModel.esitlemeleriIzle], bildirim/widget Mola tuşu).
     */
    private val _hak = MutableStateFlow<MolaHakki?>(null)
    val hak: StateFlow<MolaHakki?> = _hak.asStateFlow()

    /**
     * Tazelemeler sırayla koşar: depo okumaları askıya alındığında, önce başlayıp eski bakiyeyi okumuş bir tazeleme
     * sonradan bitip yeni sonucu ezemez.
     */
    private val sira = Mutex()

    fun tazele(): Job = kapsam.launch {
        sira.withLock {
            val bakiye = runCatching { depo.molaBakiyesi() }.gunlukle("mola.bakiye").getOrNull()
            // Gönderilmiş ama bakiyesi henüz okunmamış oturumlar da (POST ile durum arasında kopan eşitleme).
            val bekleyen = runCatching { depo.molaHesabindakiOturumlar() }.gunlukle("mola.bekleyen")
                .getOrDefault(emptyList())
            _hak.value = molaHakkiHesapla(bakiye, bekleyen, saat())
        }
    }

    /**
     * Şu an kullanılabilecek mola hakkı (sn): [hak] − süren dersin kullandığı + süren dersin tahmini kazancı (PC
     * kuralıyla, bağlantı yokken). null: bilinmiyor.
     */
    fun kalan(simdi: OffsetDateTime = saat()): Long? =
        _hak.value?.let { it.sn - sayac.value.kullanilanMolaSn(simdi) + surenDersKazanci(it, simdi) }

    /** Gönderilmemiş dersler + süren dersin tahmini mola kazancı (sn; Mola kartı). null: bilinmiyor. */
    fun telefonKazanci(simdi: OffsetDateTime = saat()): Long? =
        _hak.value?.let { it.tahminiSn + surenDersKazanci(it, simdi) }

    private fun surenDersKazanci(h: MolaHakki, simdi: OffsetDateTime): Long {
        val s = sayac.value
        val d = s.ders ?: return 0
        val b = h.bakiye ?: return 0
        if (s.evre == Evre.DURUYOR) return 0
        return tahminiKazanc(s.calismaAraliklari(simdi), b.kural(d.id), simdi)
    }
}
