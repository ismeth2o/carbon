package com.opus.sayac.ui.bildirim

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.KocSayaci
import com.opus.sayac.ui.ana.gunOzeti
import com.opus.sayac.ui.ana.sonrakiGunBaslangici
import com.opus.sayac.ui.ana.toplamGunu
import com.opus.sayac.ui.pencere.PencereCizici
import com.opus.sayac.ui.pencere.PencereEki
import com.opus.sayac.ui.pencere.pencereEki
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.OrtakBildirim
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * Sayacı ekran dışına yansıtır: kalıcı ders bildirimi + ana ekran widget'ı. Sayaç ya da engel durumu değişince
 * ikisi de yeniden çizilir (süre sistem kronometresiyle aktığı için saniyelik güncelleme yok). Mola sürerken
 * molanın bitiş anında sayaç kendiliğinden duraklatılır (süreç yaşıyorsa; yoksa açılışta AnaModel yapar).
 */
class SayacYansitici(
    private val uyg: Context,
    private val ana: AnaModel,
    private val engel: EngelDenetleyici,
    private val kapsam: CoroutineScope,
    /** Widget ekleri (hedef çubuğu, seri, koç satırı) için; null: ek çizilmez. */
    private val depo: YerelDepo? = null,
) {
    @Volatile var son: DersGosterimi? = null
        private set

    /** Bulgu 15: telefon saati / saat dilimi değişince artar; bildirim kronometresi yeni duvar saatiyle yeniden çizilir. */
    private val saatSurumu = MutableStateFlow(0)

    /**
     * Tur 3, B4/B12: tazeleme alarmı (SayacTazelemeAlicisi) gelince artar: bildirim ve widget eklerini yeniden hesaplar.
     * `delay` Doze'da / dondurulmuş süreçte ilerlemez; alarm süreci uyandırır.
     */
    private val tetik = MutableStateFlow(0)

    fun tazele() { tetik.update { it + 1 } }

    /** Son hesaplanan widget ekleri (sözleşme "3"). */
    @Volatile private var ek: PencereEki? = null

    @OptIn(ExperimentalCoroutinesApi::class)
    fun baslat() {
        depo?.let { d ->
            // Ekler OLAYDA hesaplanır: eşitleme sonucu, ders başla/duraklat/bitir, oturum kaydı ve (B11) gün dönümü.
            kapsam.launch {
                ana.geriYukleme.join()
                // K-TEL-5: oturum tetiği o anki günü izler (süreç açılış gününe çakılı kalmasın); gün her olayda
                // (eşitleme, sayaç değişimi) yeniden okunur. B11: mantıksal gün dönünce (04:00) tek bir yeniden hesap:
                // eskiden olay gelene dek widget dünkü toplamı/hedefi gösteriyordu. Periyodik yenileme yine yok.
                val gunDonumu = flow {
                    while (true) {
                        val simdi = ana.simdi()
                        emit(simdi)
                        val bekle = java.time.Duration.between(simdi,
                            sonrakiGunBaslangici(simdi, d.pcGecmisi.value.gunBaslangicSaati)).toMillis()
                        delay(bekle.coerceIn(1_000L, 25L * 3600 * 1000) + 1_000L)
                    }
                }
                val gununOturumlari = combine(d.sonEsitleme, ana.sayac, gunDonumu, tetik) { _, _, _, _ ->
                    toplamGunu(ana.simdi(), d.pcGecmisi.value.gunBaslangicSaati)
                }
                    .distinctUntilChanged()
                    .flatMapLatest { d.gununOturumlari(it) }
                combine(d.sonEsitleme, ana.sayac.map { it.evre }.distinctUntilChanged(),
                    gununOturumlari, tetik) { _, _, _, _ -> Unit }.collectLatest {
                    ek = runCatching { ekHesapla(d) }.getOrNull()
                    runCatching { PencereCizici.ciz(uyg, son, ek) }
                }
            }
        }
        kapsam.launch {
            // Önce süren oturum kayıttan geri gelsin: yoksa açılışta bildirim bir an kalkıp yeniden gelir.
            ana.geriYukleme.join()
            runCatching {
                uyg.registerReceiver(object : BroadcastReceiver() {
                    override fun onReceive(c: Context, i: Intent) { saatSurumu.update { it + 1 } }
                }, IntentFilter().apply {
                    addAction(Intent.ACTION_TIME_CHANGED)
                    addAction(Intent.ACTION_TIMEZONE_CHANGED)
                }, Context.RECEIVER_NOT_EXPORTED)
            }
            combine(ana.sayac, engel.durum, saatSurumu, tetik) { s, d, _, _ -> s to ((d as? EngelDurumu.Hazir)?.acik == true) }
                .collectLatest { (s, engelAcik) ->
                    val simdi = ana.simdi()
                    val g = dersGosterimi(s, simdi, engelAcik)
                    son = g
                    ciz(g)
                    // Aynı an alarmla da kurulur (aşağıdaki delay süreç uyanıkken; alarm Doze'da / donmuş süreçte).
                    runCatching {
                        val gunMs = java.time.Duration.between(simdi,
                            sonrakiGunBaslangici(simdi, depo?.pcGecmisi?.value?.gunBaslangicSaati ?: com.opus.sayac.veri.VARSAYILAN_GUN_BASLANGICI)).toMillis()
                        val hedefKalan = if (s.evre == Evre.CALISIYOR) s.hedefSn() - g.sureSn else null
                        SayacTazelemeAlicisi.kur(uyg, tazelemePlani(s.evre, s.molaKalanSn(simdi), hedefKalan, gunMs))
                    }
                    if (s.evre == Evre.MOLA) {
                        delay(s.molaKalanSn(ana.simdi()) * 1000 + 500)
                        ana.molaDenetle()
                    } else if (s.evre == Evre.CALISIYOR && g.sureSn < s.hedefSn()) {
                        // Hedef aşılınca metin değişsin ("Hedef aşıldı…").
                        delay((s.hedefSn() - g.sureSn) * 1000 + 500)
                        ciz(dersGosterimi(s, ana.simdi(), engelAcik).also { son = it })
                    }
                }
        }
    }

    /** Widget sistemden güncelleme isteyince (yeniden başlatma, yeni eklenen widget). */
    fun yenidenCiz() = ciz(son)

    private fun ciz(g: DersGosterimi?) {
        val bildirim = g?.takeIf { DersBildirimi.gerekli(it) }?.let { DersBildirimi.olustur(uyg, it, System.currentTimeMillis()) }
        runCatching { OrtakBildirim.dersYaz(uyg, bildirim) }
        runCatching { PencereCizici.ciz(uyg, g, ek) }
    }

    private suspend fun ekHesapla(d: YerelDepo): PencereEki {
        val simdi = ana.simdi()
        val s = ana.sayac.value
        val pc = d.pcDurumOnbellegi()
        // Bulgu 9: toplam PC'nin mantıksal günüyle (Ana sayfayla aynı kural).
        val h = d.pcGecmisi.value.gunBaslangicSaati
        val gun = toplamGunu(simdi, h)                     // B11: tek gün kaynağı (takvim günü kullanılmaz)
        val oturumlar = d.gununOturumlari(gun).first()
        val gonderilmemis = d.gonderilmemisOturumlar().map { it.uuid }.toSet()
        val oz = gunOzeti(gun, pc, oturumlar, gonderilmemis, if (s.calisiyor) s.gecenSn(simdi) else 0L, s.basladi, h)
        return pencereEki(oz, pc, s.evre, gun, h) { KocSayaci.oku(uyg, it, gun) }
    }
}
